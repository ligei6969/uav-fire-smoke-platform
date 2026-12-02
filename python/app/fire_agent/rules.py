"""Deterministic baseline; never represents itself as model inference."""

import math
import re
import unicodedata

from .models import AgentError, IncidentAnalysisResult, EvidenceCitation

PROMPT_VERSION = "incident-v0.9.8"

# A model cannot echo a long float bit-exactly: JSON numbers are re-parsed on the
# way out, so the last significand bit may move (e.g. 212.43333333333334 ->
# 212.43333333333337, a 3.6e-15 gap). Comparing with == would report that as
# "the model rewrote backend facts". The tolerance below only absorbs that
# round-trip noise; a real rewrite (0.872 vs 0.8645, a 7.5e-3 gap) still fails.
_NUM_TOL = dict(rel_tol=1e-9, abs_tol=1e-9)


def _same_fact(model_value, baseline_value) -> bool:
    """Structural equality that tolerates last-bit float round-trip noise."""
    if isinstance(model_value, bool) or isinstance(baseline_value, bool):
        return model_value is baseline_value
    if isinstance(model_value, (int, float)) and isinstance(baseline_value, (int, float)):
        return math.isclose(model_value, baseline_value, **_NUM_TOL)
    if isinstance(model_value, dict) and isinstance(baseline_value, dict):
        return model_value.keys() == baseline_value.keys() and all(
            _same_fact(model_value[key], baseline_value[key]) for key in model_value)
    if isinstance(model_value, list) and isinstance(baseline_value, list):
        return len(model_value) == len(baseline_value) and all(
            _same_fact(a, b) for a, b in zip(model_value, baseline_value))
    return model_value == baseline_value


# A negated safety statement may place arbitrary qualifiers between the negation
# and the claim, e.g. "不得由候选检测或单帧高分数直接确认火灾". The bounded run of
# non-punctuation characters lets that pass, while punctuation still stops the
# negation from swallowing a later, genuinely positive assertion
# ("不能确认火灾，但现在确认火灾" must stay rejected).
_NEGATED_CLAIM_RE = re.compile(
    r"(?:不能|不得|无法|尚不能|并未|不等于|不代表|未|尚未|没有)"
    r"[^。；;，,！？!?\n]{0,20}?(?:确认火灾|确认火情|已执行|已下发)")

_QUANTITY_RE = re.compile(r"\d|[零〇一二三四五六七八九十百千万两]+(?:点|秒|帧|米|度|成|%|个|条|次)")

_UNSAFE_ASSERTION_RE = re.compile(r"确认火情|确认火灾|发生森林火灾|真实火点|已执行|已下发|持续增长|离群")


def expected_missing_data(context: dict) -> list[str]:
    missing = list(dict.fromkeys(context.get("summary", {}).get("missing_data", [])))
    location = context.get("location")
    for absent, code in (
        (not context.get("evidence"), "EVIDENCE_MISSING"),
        (not location or not location.get("geolocated"), "TARGET_LOCATION_MISSING"),
        (not context.get("waypoints"), "WAYPOINTS_MISSING"),
    ):
        if absent and code not in missing:
            missing.append(code)
    return missing


def baseline(context: dict) -> IncidentAnalysisResult:
    summary = context["summary"]
    evidence = context["evidence"]
    location = context["location"]
    missing = expected_missing_data(context)
    located = bool(location and location.get("geolocated"))
    simulation = summary["simulation"]
    prefix = "模拟数据：" if simulation else "冻结事件："
    # Unknown smoke status is not proof of absence; inconsistent summary requires review.
    negative = summary["smoke_detected"] is False and not evidence
    assessment = ("本批次未提供烟雾检测证据，不代表已排除火情。" if negative else
                  "存在疑似烟雾检测证据，需要人工查看视频确认。" if evidence else
                  "检测证据缺失，无法判断是否存在疑似烟雾。")
    result = IncidentAnalysisResult(
        case_id=summary["case_id"], snapshot_hash=summary["snapshot_hash"],
        incident_summary=prefix + "基于冻结快照生成的规则基础报告。",
        suspected_fire_assessment=assessment,
        priority="LOW" if negative else "HUMAN_REVIEW",
        evidence_ids=[e["id"] for e in evidence],
        evidence_reasoning=[f"证据 {e['id']} 位于视频 {e['videoTimeSec']:.2f} 秒，识别分数 {e['confidence']:.3f}。"
                            for e in evidence],
        location_summary=("目标位置来自冻结的模拟遥测与定位计算，需复核误差。" if simulation else
                          "目标位置来自冻结定位计算，需复核误差。") if located else None,
        uncertainties=["烟雾检测不能单独确认真实火灾。"] + (["使用模拟遥测与坐标。"] if simulation else []),
        missing_data=missing,
        recommended_actions=[prefix + "人工查看引用的视频证据，必要时补采观测数据。"],
        safety_notes=["基础规则报告；未调用大模型。", "复查优先级不是官方火灾等级。", "航点仅为草案，任务未下发。"],
        simulation=simulation)
    facts = summary.get("fact_snapshot")
    if facts:
        stats = facts["detection_statistics"]
        def show(value):
            return "未知" if value is None else f"{value:.4f}".rstrip("0").rstrip(".") if isinstance(value, float) else str(value)
        result.fact_version = facts["fact_version"]
        result.core_facts = dict(stats, candidate_status=facts["event"]["status"],
                                 telemetry_source=facts["telemetry_source"], location_verification="UNVERIFIED")
        result.evidence_strength = facts["evidence_strength"]
        result.assessment = "候选烟雾事件" if evidence else "未提供烟雾证据"
        result.incident_summary = (prefix + f"事件 {summary['case_id']}，分析批次 {summary['analysis_task_id']}。"
            f"已分析 {show(stats['analyzed_frames'])} 帧；有效证据 {show(stats['positive_frames'])} 帧，"
            f"非有效证据 {show(stats['non_evidence_frames'])} 帧，有效证据比例 {show(stats['positive_ratio'])}。"
            f"原始候选 {show(stats['raw_detection_frames'])} 帧，被过滤 {show(stats['suppressed_frames'])} 帧，"
            f"未检出原始候选 {show(stats['negative_frames'])} 帧。"
            f"视频首检 {show(stats['first_detection_time'])} 秒，末检 {show(stats['last_detection_time'])} 秒，"
            f"首末跨度 {show(stats['duration'])} 秒（不是连续检出时长）。"
            f"最高检测分数 {show(stats['max_confidence'])}，平均分 {show(stats['mean_confidence'])}"
            f"（{'有效证据内全部框' if stats['confidence_basis'] == 'ACCEPTED_ALL_BOXES' else '历史统计来源未知'}）；"
            f"最长连续检出 {show(stats['longest_positive_sequence'])} 帧。"
            f"共 {facts['candidate_count']} 个时空候选片段，证据强度 {facts['evidence_strength']}（最强片段，非火灾概率）。")
        result.suspected_fire_assessment = assessment + (
            "当前证据不足或较弱，不得由孤立高分确认火灾。" if result.evidence_strength in ("INSUFFICIENT", "WEAK") else
            "部分片段具有时间和空间一致性，但仍是 AI 候选事件，不代表确认火情。")
        result.uncertainties = facts["limitations"][:]
        if not stats["coverage_complete"]:
            result.uncertainties.append("冻结逐帧覆盖未核实，连续性未知；缺失证据不能视为未检出。")
        if located:
            result.location_summary = (prefix + f"目标纬度 {show(location.get('targetLatitude'))}，"
                f"经度 {show(location.get('targetLongitude'))}，水平距离 {show(location.get('horizontalDistanceM'))} 米；"
                f"航点草案 {len(context['waypoints'])} 个。{facts['telemetry_source']} / UNVERIFIED。")
        if simulation:
            result.safety_notes.append("SIMULATION / UNVERIFIED：当前目标坐标基于模拟无人机遥测计算，仅用于系统流程验证，不代表真实火点定位精度。")
        result.evidence_ids = [e["id"] for e in evidence[:12]]
        result.evidence_reasoning = result.evidence_reasoning[:12]
        result.citations = [EvidenceCitation(evidence_id=e["id"], timestamp=e["videoTimeSec"],
            detection_confidence=e["confidence"], claim="该帧为检测模型的疑似烟雾候选观测，非火灾确认。") for e in evidence[:12]]
    return result


def validate_grounding(output: IncidentAnalysisResult, context: dict):
    try:
        _validate_grounding(output, context)
    except AgentError as exc:
        if context["summary"].get("fact_snapshot"):
            raise AgentError("LLM_REPORT_INVALID", "Model report failed fact validation") from exc
        raise


def compose_interpretation(interpretation, context):
    """Validate a model-owned delta, then compose it with untouched backend facts."""
    summary = context["summary"]
    known = {item["id"] for item in context["evidence"]}
    ids = [item.evidence_id for item in interpretation.evidence_explanations]
    if (interpretation.case_id != summary["case_id"]
            or interpretation.snapshot_hash != summary["snapshot_hash"]
            or interpretation.simulation != summary["simulation"]
            or not set(ids) <= known or len(set(ids)) != len(ids)):
        raise AgentError("LLM_REPORT_INVALID", "Interpretation identity or evidence is invalid")
    if summary["simulation"] and ("模拟" not in interpretation.interpretation_summary
                                  or not any("模拟" in item for item in interpretation.recommended_actions)):
        raise AgentError("LLM_REPORT_INVALID", "Interpretation omitted simulation context")
    texts = ([interpretation.interpretation_summary]
             + [item.explanation for item in interpretation.evidence_explanations]
             + interpretation.uncertainties + interpretation.recommended_actions + interpretation.safety_notes)
    for text in texts:
        normalized = unicodedata.normalize("NFKC", text)
        assertions = _NEGATED_CLAIM_RE.sub("", normalized)
        if (_QUANTITY_RE.search(normalized) or _UNSAFE_ASSERTION_RE.search(assertions)
                or any(phrase in assertions for phrase in ("立即起飞", "自动下发", "直接下发"))):
            raise AgentError("LLM_REPORT_INVALID", "Interpretation contains an unverified claim")
    output = baseline(context)
    output.priority = interpretation.priority
    output.safety_notes = [note for note in output.safety_notes if note != "基础规则报告；未调用大模型。"]
    output.safety_notes.append("事实由后端生成；模型仅提供通过校验的解释性补充。")
    for field in ("uncertainties", "recommended_actions", "safety_notes"):
        setattr(output, field, list(dict.fromkeys(getattr(output, field) + getattr(interpretation, field))))
    validate_grounding(output, context)
    return output


def _validate_grounding(output: IncidentAnalysisResult, context: dict):
    summary = context["summary"]
    if output.case_id != summary["case_id"] or output.snapshot_hash != summary["snapshot_hash"]:
        raise AgentError("SNAPSHOT_HASH_MISMATCH", "Model changed snapshot identity")
    if output.simulation != summary["simulation"]:
        raise AgentError("STRUCTURED_OUTPUT_INVALID", "Model changed simulation flag")
    known = {e["id"] for e in context["evidence"]}
    if not set(output.evidence_ids) <= known:
        raise AgentError("EVIDENCE_REFERENCE_INVALID", "Model cited unknown evidence")
    required_missing = set(expected_missing_data(context))
    if required_missing != set(output.missing_data):
        raise AgentError("STRUCTURED_OUTPUT_INVALID", "Model changed deterministic missing data")
    if not known and output.priority not in ("LOW", "HUMAN_REVIEW"):
        raise AgentError("STRUCTURED_OUTPUT_INVALID", "Priority has no supporting evidence")
    if known and not output.evidence_ids:
        raise AgentError("EVIDENCE_REFERENCE_INVALID", "Model omitted evidence references")
    if not context["location"] or not context["location"].get("geolocated"):
        if output.location_summary is not None:
            raise AgentError("LOCATION_UNAVAILABLE", "Location summary must be null when geolocation is unavailable")
    if output.simulation and ("模拟" not in output.incident_summary or
                              not any("模拟" in x for x in output.recommended_actions)):
        raise AgentError("STRUCTURED_OUTPUT_INVALID", "Simulation wording is missing")
    if summary.get("fact_snapshot"):
        expected = baseline(context)
        # Core facts and factual prose have exactly one backend-owned representation.
        for field in ("fact_version", "core_facts", "assessment", "evidence_strength", "requires_human_review",
                      "incident_summary", "suspected_fire_assessment", "location_summary", "evidence_reasoning"):
            model_value = getattr(output, field)
            baseline_value = getattr(expected, field)
            if hasattr(model_value, "model_dump"):
                model_value = model_value.model_dump()
            if hasattr(baseline_value, "model_dump"):
                baseline_value = baseline_value.model_dump()
            if not _same_fact(model_value, baseline_value):
                raise AgentError("LLM_REPORT_INVALID", "Model changed backend-owned facts")
        by_id = {e["id"]: e for e in context["evidence"]}
        if {c.evidence_id for c in output.citations} != set(output.evidence_ids):
            raise AgentError("LLM_REPORT_INVALID", "Citations do not match references")
        for citation in output.citations:
            source = by_id.get(citation.evidence_id)
            if (not source or not _same_fact(citation.timestamp, source["videoTimeSec"])
                    or not _same_fact(citation.detection_confidence, source["confidence"])):
                raise AgentError("LLM_REPORT_INVALID", "Citation facts do not match evidence")
        # Qualitative model additions cannot carry a competing set of numerical facts.
        texts = output.uncertainties + output.recommended_actions + [c.claim for c in output.citations]
        # The baseline includes explicit rule limitations and is already deterministic.
        trusted = set(expected.uncertainties + expected.recommended_actions + [c.claim for c in expected.citations])
        for text in texts + output.safety_notes:
            if text in trusted or text in expected.safety_notes:
                continue
            normalized = unicodedata.normalize("NFKC", text)
            assertions = _NEGATED_CLAIM_RE.sub("", normalized)
            if (_QUANTITY_RE.search(normalized)
                    or _UNSAFE_ASSERTION_RE.search(assertions)):
                raise AgentError("LLM_REPORT_INVALID", "Unverified quantitative or confirmation claim")
        if output.evidence_strength in ("INSUFFICIENT", "WEAK") and output.priority in ("MEDIUM", "HIGH"):
            raise AgentError("LLM_REPORT_INVALID", "Weak evidence cannot elevate priority")
