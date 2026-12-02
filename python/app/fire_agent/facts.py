"""Versioned, deterministic facts derived ONLY from a frozen incident.

The legacy snapshot stores the strongest box per positive frame, not all objects.
Candidates therefore group those observations, not physical smoke-source tracks.
"""

import math

FACT_VERSION = "fire-facts-v2"
GROUP_MAX_GAP_SEC = 1.0
MAX_CENTER_DISTANCE = 0.20  # fraction of image diagonal in normalized coordinates
MAX_AREA_RATIO = 4.0
STRENGTH_ORDER = ("INSUFFICIENT", "WEAK", "MODERATE", "STRONG")


def box_geometry(evidence):
    box = evidence.detectionBox or {}
    try:
        left, top, right, bottom = [float(box[k]) for k in ("left", "top", "right", "bottom")]
        width, height = float(box["imageWidth"]), float(box["imageHeight"])
        if not all(math.isfinite(v) for v in (left, top, right, bottom, width, height)):
            return None
        if not (0 <= left < right <= width and 0 <= top < bottom <= height):
            return None
        return ((left + right) / (2 * width), (top + bottom) / (2 * height),
                (right - left) * (bottom - top) / (width * height))
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None


def spatial_match(left, right):
    a, b = box_geometry(left), box_geometry(right)
    if a is None or b is None:
        return None
    return (math.hypot(a[0] - b[0], a[1] - b[1]) <= MAX_CENTER_DISTANCE
            and max(a[2], b[2]) / min(a[2], b[2]) <= MAX_AREA_RATIO)


def longest_sequence(items):
    if any(e.frameId is None for e in items):
        return None
    best = current = 0
    previous = None
    for frame in sorted({e.frameId for e in items}):
        current = current + 1 if previous is not None and frame == previous + 1 else 1
        best = max(best, current)
        previous = frame
    return best


def group_candidates(snapshot):
    """One candidate per nearby sequence; no new DB incidents are created."""
    ordered = sorted(snapshot.evidence, key=lambda e: (e.videoTimeSec, e.id))
    groups = []
    for item in ordered:
        if (not groups or item.videoTimeSec - groups[-1][-1].videoTimeSec > GROUP_MAX_GAP_SEC
                or spatial_match(groups[-1][-1], item) is False):
            groups.append([])
        groups[-1].append(item)
    result = []
    for index, group in enumerate(groups, 1):
        frames = [e.frameId for e in group]
        frame_ids_known = all(f is not None for f in frames) and len(set(frames)) == len(frames)
        count = len(group) if frame_ids_known else None
        window = max(frames) - min(frames) + 1 if frame_ids_known else None
        sequence = longest_sequence(group) if frame_ids_known else None
        duration = group[-1].videoTimeSec - group[0].videoTimeSec
        result.append(dict(
            candidate_id=f"{snapshot.id}:C{index}", status="CANDIDATE",
            first_detection_time=group[0].videoTimeSec, last_detection_time=group[-1].videoTimeSec,
            duration=duration, positive_frames=count, analyzed_frames=window,
            negative_frames=window - count if window is not None else None,
            positive_ratio=count / window if window else None,
            longest_positive_sequence=sequence,
            max_confidence=max(e.confidence for e in group),
            mean_confidence=sum(e.confidence for e in group) / len(group),
            confidence_basis="strongest_box_per_positive_frame",
            evidence_ids=[e.id for e in group],
            spatial_consistency=("UNKNOWN" if len(group) < 2 or any(
                spatial_match(a, b) is None for a, b in zip(group, group[1:])) else "CONSISTENT")))
    return result


def evaluate_candidate(candidate, coverage_complete):
    """Conservative heuristic, not a calibrated fire probability."""
    count, sequence = candidate["positive_frames"], candidate["longest_positive_sequence"]
    strength = "INSUFFICIENT"
    reasons = ["孤立或不足的检测观测，不能确认火灾。"]
    if count is not None and count >= 2:
        strength, reasons = "WEAK", ["存在多帧观测，但持续性或空间证据不足。"]
        if (coverage_complete and candidate["spatial_consistency"] == "CONSISTENT"
                and sequence >= 5 and candidate["duration"] >= 0.1 and candidate["positive_ratio"] >= 0.6):
            strength, reasons = "MODERATE", ["至少连续五帧，时间与图像区域基本连续。"]
            if sequence >= 30 and candidate["duration"] >= 3 and candidate["positive_ratio"] >= 0.8:
                strength, reasons = "STRONG", ["较长连续序列且窗口内检出比例较高。"]
    if not coverage_complete:
        reasons.append("完整逐帧覆盖未核实，不能把证据缺失当作未检出。")
    return dict(evidence_strength=strength, temporal_consistency=candidate["positive_ratio"] if coverage_complete else None,
                persistence=candidate["longest_positive_sequence"] if coverage_complete else None,
                spatial_consistency=candidate["spatial_consistency"], image_quality="UNKNOWN", reasons=reasons)


def build_fact_snapshot(snapshot):
    provenance = snapshot.evidenceProvenance
    frame_ids = [e.frameId for e in snapshot.evidence]
    complete = (snapshot.frameCount is not None and snapshot.positiveFrameCount is not None
                and 0 <= snapshot.positiveFrameCount <= snapshot.frameCount
                and len(frame_ids) == snapshot.positiveFrameCount and len(set(frame_ids)) == len(frame_ids)
                and all(f is not None and f < snapshot.frameCount for f in frame_ids)
                and "DETECTION_ARTIFACT_UNAVAILABLE" not in snapshot.missingDataCodes)
    stats = dict(smoke_detected=snapshot.smokeDetected,
                 analyzed_frames=snapshot.frameCount, positive_frames=snapshot.positiveFrameCount,
                 non_evidence_frames=(snapshot.frameCount - snapshot.positiveFrameCount
                                  if snapshot.frameCount is not None and snapshot.positiveFrameCount is not None
                                  and snapshot.positiveFrameCount <= snapshot.frameCount else None),
                 positive_ratio=snapshot.positiveFrameRatio,
                 first_detection_time=snapshot.firstDetectionSec, last_detection_time=snapshot.lastDetectionSec,
                 duration=(snapshot.lastDetectionSec - snapshot.firstDetectionSec
                           if snapshot.firstDetectionSec is not None and snapshot.lastDetectionSec is not None else None),
                 max_confidence=snapshot.maxConfidence, mean_confidence=snapshot.meanConfidence,
                 longest_positive_sequence=longest_sequence(snapshot.evidence) if complete else None,
                 negative_frames=provenance.noRawDetectionFrameCount if provenance else None,
                 raw_detection_frames=provenance.rawDetectionFrameCount if provenance else None,
                 suppressed_frames=provenance.suppressedDetectionFrameCount if provenance else None,
                 confidence_basis=provenance.confidenceBasis if provenance else "LEGACY_UNKNOWN",
                 filter_version=provenance.filterVersion if provenance else "LEGACY_UNKNOWN",
                 coverage_complete=complete)
    candidates = group_candidates(snapshot)
    reliability = {}
    for candidate in candidates:
        assessment = evaluate_candidate(candidate, complete)
        candidate["evidence_reliability"] = assessment
        candidate["non_evidence_frames"] = candidate["negative_frames"] if complete else None
        # A gap in accepted evidence is not proof of absence of raw detections.
        candidate["negative_frames"] = None
        # Coverage only establishes gaps in effective evidence, not raw negatives.
        if not complete:
            for field in ("analyzed_frames", "negative_frames", "positive_ratio", "longest_positive_sequence"):
                candidate[field] = None
        reliability[candidate["candidate_id"]] = assessment
    strongest = max((c["evidence_reliability"]["evidence_strength"] for c in candidates),
                    key=STRENGTH_ORDER.index, default="INSUFFICIENT")
    # Bound the report independently of video length. Full frozen evidence stays in Spring.
    candidate_count = len(candidates)
    candidates = sorted(candidates, key=lambda c: (
        -STRENGTH_ORDER.index(c["evidence_reliability"]["evidence_strength"]),
        -c["duration"], c["first_detection_time"]))[:50]
    for candidate in candidates:
        candidate["evidence_count"] = len(candidate["evidence_ids"])
        ids = candidate["evidence_ids"]
        candidate["evidence_ids"] = list(dict.fromkeys(ids[:2] + ids[-2:]))
    reliability = {c["candidate_id"]: reliability[c["candidate_id"]] for c in candidates}
    return dict(fact_version=FACT_VERSION,
                event=dict(case_id=snapshot.id, snapshot_hash=snapshot.snapshotHash, status="CANDIDATE"),
                analysis=dict(analysis_task_id=snapshot.analysisTaskId, snapshot_version=snapshot.snapshotVersion),
                video=dict(video_id=snapshot.videoId, fps=snapshot.fps, duration_sec=snapshot.durationSec),
                detection_statistics=stats, event_candidates=candidates,
                candidate_count=candidate_count, omitted_candidates=candidate_count-len(candidates),
                evidence_reliability=reliability, evidence_strength=strongest,
                telemetry_source="SIMULATION" if snapshot.simulation else "UNVERIFIED",
                location_verification="UNVERIFIED", location=snapshot.location, waypoints=snapshot.waypoints,
                missing_information=snapshot.missingDataCodes[:],
                limitations=["检测框是候选观测，不是火灾事实；证据强度不是火灾概率。",
                             "候选按每帧最高分检测框聚合，不代表多目标跟踪或独立火源。",
                             "图像质量尚未标定；未检出原始候选不等于已排除火情。",
                             ("统计均值采用有效证据内全部框口径；候选均值采用每帧最高分口径。" if provenance else
                              "历史统计来源未知；候选均值采用每帧最高分口径，不能据此重算批次均值。")])
