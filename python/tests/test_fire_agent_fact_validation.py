import copy
import json
import math
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.fire_agent.models import AnalyzeRequest, ProviderResult
from app.fire_agent.orchestrator import IncidentAnalysisAgent
from app.fire_agent.rules import baseline
from app.fire_agent.providers.anthropic_provider import AnthropicProvider, AnthropicSettings
from app.fire_agent.tools.client import Snapshot
from app.fire_agent.tools.registry import ToolSession
from test_fire_agent_facts import data
from test_fire_agent_provider import valid_interpretation


class FactValidationTests(unittest.IsolatedAsyncioTestCase):
    async def run_altered(self, alter):
        snapshot = Snapshot.model_validate(data(list(range(40))))
        client = AsyncMock()
        client.read.return_value = snapshot
        provider = AsyncMock(name="provider")
        provider.name, provider.model = "test", "test"
        async def generate(context):
            output = baseline(context)
            alter(output)
            return ProviderResult(output=output, input_tokens=5, output_tokens=10)
        provider.generate_structured = generate
        request = AnalyzeRequest(run_id="3", analysis_task_id="2", snapshot_hash="a"*64, snapshot_version=1)
        return await IncidentAnalysisAgent(client, provider).run("1", request)

    async def test_wrong_core_statistics_are_rejected_and_fallback_unchanged(self):
        changes = {"mean_confidence": 0.872, "last_detection_time": 211.1, "first_detection_time": 1.0,
                   "max_confidence": 0.99, "positive_frames": 1, "smoke_detected": False,
                   "candidate_status": "CONFIRMED", "telemetry_source": "REAL"}
        for field, value in changes.items():
            with self.subTest(field=field):
                result = await self.run_altered(lambda output: output.core_facts.update({field: value}))
                self.assertEqual(result["error_message"], "LLM_REPORT_INVALID")
                self.assertTrue(result["degraded"])
                self.assertEqual(result["output_json"]["core_facts"]["mean_confidence"], 0.7)
                self.assertEqual(result["output_json"]["core_facts"]["last_detection_time"], 3.9)
                self.assertEqual(result["output_tokens"], 10)

    async def test_bad_citation_id_timestamp_and_score_are_rejected(self):
        for field, value in (("evidence_id", "999"), ("timestamp", 123.0), ("detection_confidence", 0.99)):
            result = await self.run_altered(lambda output: setattr(output.citations[0], field, value))
            self.assertEqual(result["error_message"], "LLM_REPORT_INVALID")

    async def test_changed_prose_or_false_confirmation_is_not_displayed(self):
        for field, value in (("incident_summary", "模拟：均值为0.872"), ("requires_human_review", False),
                             ("recommended_actions", ["模拟：发生森林火灾"]),
                             ("uncertainties", ["末次为２１１秒"]), ("uncertainties", ["共三帧"]),
                             ("evidence_strength", "WEAK")):
                result = await self.run_altered(lambda output: setattr(output, field, value))
                self.assertEqual(result["error_message"], "LLM_REPORT_INVALID")

    async def test_qualitative_additions_cannot_smuggle_counts_or_evidence_numbers(self):
        for text in ("证据3支持复查。", "存在两个候选片段。", "模型发现两次异常。"):
            with self.subTest(text=text):
                result = await self.run_altered(
                    lambda output: output.uncertainties.append(text))
                self.assertEqual(result["error_message"], "LLM_REPORT_INVALID")

    async def test_valid_fact_report_and_qualitative_advice_pass(self):
        result = await self.run_altered(lambda output: output.recommended_actions.append("模拟：由人工检查视频中的云雾干扰。"))
        self.assertFalse(result["degraded"])
        self.assertIn("非有效证据 560 帧", result["output_json"]["incident_summary"])
        self.assertEqual(result["output_json"]["core_facts"]["mean_confidence"],
                         result["input_json"]["summary"]["fact_snapshot"]["detection_statistics"]["mean_confidence"])

    async def test_negative_confirmation_wording_is_not_a_positive_claim(self):
        result = await self.run_altered(lambda output: output.uncertainties.append("识别分数不能用于确认火灾。"))
        self.assertFalse(result["degraded"])
        result = await self.run_altered(lambda output: output.uncertainties.append("不能确认火灾，但现在确认火灾。"))
        self.assertEqual(result["error_message"], "LLM_REPORT_INVALID")

    async def test_qualified_negation_is_not_a_positive_claim(self):
        # Observed in a real DeepSeek run: the qualifiers between the negation and
        # the claim used to be read as a positive confirmation.
        result = await self.run_altered(
            lambda output: output.safety_notes.append("不得由候选检测或单帧高分数直接确认火灾。"))
        self.assertFalse(result["degraded"])
        self.assertIsNone(result["error_message"])

    async def test_negation_does_not_swallow_a_following_assertion(self):
        result = await self.run_altered(
            lambda output: output.uncertainties.append("不得据此判断，任务已下发。"))
        self.assertEqual(result["error_message"], "LLM_REPORT_INVALID")

    async def test_last_bit_float_round_trip_is_not_a_rewrite(self):
        # JSON re-parsing moves the last significand bit of a long float
        # (212.43333333333334 -> ...337). That is transport noise, not the model
        # rewriting backend facts, so it must not trigger a fallback.
        nudged = {}

        def nudge(output):
            for key in ("last_detection_time", "duration", "max_confidence", "mean_confidence"):
                original = output.core_facts[key]
                output.core_facts[key] = math.nextafter(original, math.inf)
                nudged[key] = (original, output.core_facts[key])
            output.citations[0].timestamp = math.nextafter(output.citations[0].timestamp, math.inf)

        result = await self.run_altered(nudge)
        for key, (before, after) in nudged.items():
            with self.subTest(field=key):
                self.assertNotEqual(before, after)
        self.assertFalse(result["degraded"])
        self.assertIsNone(result["error_message"])

    def test_timeline_ids_share_the_same_citable_set(self):
        session = ToolSession(Snapshot.model_validate(data(list(range(300)))))
        evidence = session.call("get_detection_evidence", {"case_id": "1"})
        timeline = session.call("get_detection_timeline", {"case_id": "1"})
        self.assertEqual({e["id"] for e in evidence}, {e["id"] for e in timeline["samples"]})

    async def test_wire_schema_locks_facts_and_removes_media_and_boxes(self):
        session = ToolSession(Snapshot.model_validate(data(list(range(10)))))
        context = {field: session.call(tool, {"case_id": "1"}) for field, tool in (
            ("summary", "get_incident_summary"), ("evidence", "get_detection_evidence"),
            ("timeline", "get_detection_timeline"), ("location", "get_target_geolocation"),
            ("telemetry", "get_telemetry_snapshot"), ("waypoints", "get_recheck_waypoints"))}
        before = copy.deepcopy(context)
        def handler(request):
            payload = json.loads(request.content)
            wire = json.loads(payload["messages"][0]["content"])
            self.assertNotIn("detectionBox", wire["evidence"][0])
            self.assertNotIn("videoEvidenceUrl", wire["evidence"][0])
            schema = payload["tools"][0]["input_schema"]
            self.assertNotIn("core_facts", schema["properties"])
            self.assertEqual(wire["summary"]["fact_snapshot"]["detection_statistics"]["mean_confidence"], 0.7)
            return httpx.Response(200, json=dict(stop_reason="tool_use", content=[dict(
                type="tool_use", name="submit_incident_analysis", input=valid_interpretation())]))
        provider = AnthropicProvider(AnthropicSettings(api_key="test", allow_remote=True), httpx.MockTransport(handler))
        await provider.generate_structured(context)
        self.assertEqual(before, context)
