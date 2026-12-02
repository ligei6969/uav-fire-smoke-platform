"""Versioned clip/event evaluation. Ground truth is human supplied, never inferred from scores."""

import hashlib
import json
import math
import re
from collections import Counter, defaultdict

TAGS = {"smoke", "clear", "cloud", "fog", "reflection", "blur", "camera_motion"}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_dataset(data):
    _require(type(data.get("schema_version")) is int and data["schema_version"] == 1
             and _text(data.get("dataset_id")), "Dataset version/id is required")
    _require(type(data.get("synthetic")) is bool, "Dataset must explicitly mark synthetic")
    sources, clips = data.get("sources"), data.get("clips")
    _require(isinstance(sources, list) and isinstance(clips, list), "Sources/clips must be lists")
    by_source, hashes = {}, set()
    for source in sources:
        source_id = source.get("source_id")
        _require(_text(source_id) and source_id not in by_source, "Source IDs must be unique")
        digest = source.get("sha256")
        _require(isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest), "Source SHA-256 is required")
        _require(digest not in hashes, "Duplicate source video, including across tune/test splits")
        _require(source.get("split") in ("TUNE", "TEST"), "Split must be TUNE or TEST, assigned per source video")
        _require(_text(source.get("permission_note")), "Source permission note is required")
        hashes.add(digest)
        by_source[source_id] = source
    ids, grouped = set(), defaultdict(list)
    for clip in clips:
        clip_id = clip.get("clip_id")
        _require(_text(clip_id) and clip_id not in ids, "Clip IDs must be unique")
        source_id = clip.get("source_id")
        _require(source_id in by_source, "Clip source is unknown")
        start, end = clip.get("start_sec"), clip.get("end_sec")
        _require(_number(start) and _number(end) and 0 <= start < end, "Clip interval must be finite [start,end)")
        _require(clip.get("label") in ("SMOKE", "NO_SMOKE"), "Human label must be SMOKE or NO_SMOKE")
        _require(_text(clip.get("reviewer")) and _text(clip.get("annotation_note")), "Human reviewer/note is required")
        tags = clip.get("tags")
        _require(isinstance(tags, list) and tags and all(isinstance(t, str) and t in TAGS for t in tags), "Clip tags are missing/unknown")
        onset = clip.get("smoke_onset_sec")
        if clip["label"] == "SMOKE":
            _require(_number(onset) and start <= onset < end, "Smoke onset must be human labeled inside clip")
        else:
            _require(onset is None, "Negative clip must not have smoke onset")
        ids.add(clip_id)
        grouped[source_id].append((start, end))
    for source_id, intervals in grouped.items():
        ordered = sorted(intervals)
        _require(all(left[1] <= right[0] for left, right in zip(ordered, ordered[1:])),
                 "Overlapping clips would duplicate source frames")
    used = {clip["source_id"] for clip in clips}
    reasons = []
    if data["synthetic"]:
        reasons.append("SYNTHETIC_NOT_REAL_BENCHMARK")
    if len(clips) < 30:
        reasons.append("FEWER_THAN_30_CLIPS")
    if {by_source[key]["split"] for key in used} != {"TUNE", "TEST"}:
        reasons.append("TUNE_OR_HELD_OUT_TEST_MISSING")
    test = [clip for clip in clips if by_source[clip["source_id"]]["split"] == "TEST"]
    if {clip["label"] for clip in test} != {"SMOKE", "NO_SMOKE"}:
        reasons.append("TEST_POSITIVE_OR_NEGATIVE_MISSING")
    negative_tags = {tag for clip in test if clip["label"] == "NO_SMOKE" for tag in clip["tags"]}
    if not negative_tags & {"cloud", "fog", "reflection"}:
        reasons.append("TEST_HARD_NEGATIVE_MISSING")
    if not {tag for clip in test for tag in clip["tags"]} & {"blur", "camera_motion"}:
        reasons.append("TEST_IMAGE_QUALITY_CHALLENGE_MISSING")
    return dict(dataset_id=data["dataset_id"], clip_count=len(clips), source_video_count=len(used),
                split_clip_counts=dict(Counter(by_source[c["source_id"]]["split"] for c in clips)),
                split_source_counts=dict(Counter(by_source[key]["split"] for key in used)),
                real_dataset_ready=not reasons, readiness_reasons=reasons)


def validate_prediction(artifact):
    fps, count = artifact.get("fps"), artifact.get("frame_count")
    _require(_number(fps) and fps > 0 and type(count) is int and count > 0, "Prediction FPS/frame count invalid")
    _require(isinstance(artifact.get("evidence_filter"), dict)
             and _text(artifact["evidence_filter"].get("version")), "Versioned evidence filter required")
    rows = {}
    for field in ("detections", "evidence_detections"):
        frames = artifact.get(field)
        _require(isinstance(frames, list), "Raw and effective detections both required; no legacy fallback")
        times = {}
        for frame in frames:
            index, time_sec = frame.get("frame_id"), frame.get("timestamp_sec")
            _require(type(index) is int and 0 <= index < count and index not in times, "Detection frame ID invalid/duplicate")
            _require(_number(time_sec) and math.isclose(time_sec, index/fps, abs_tol=1e-6, rel_tol=1e-9),
                     "Detection timestamp disagrees with frame/FPS")
            _require(isinstance(frame.get("boxes"), list) and frame["boxes"], "Positive frame must contain detections")
            times[index] = time_sec
        rows[field] = times
    raw, accepted = rows["detections"], rows["evidence_detections"]
    _require(set(accepted) <= set(raw), "Effective evidence must be a subset of raw candidates")
    return dict(raw=sorted(raw.values()), accepted=sorted(accepted.values()), duration_sec=count/fps,
                filter_version=artifact["evidence_filter"]["version"])


def _ratio(numerator, denominator):
    return numerator/denominator if denominator else None


def _metrics(rows, method):
    counts = Counter(row[method]["outcome"] for row in rows)
    positive = sum(row["label"] == "SMOKE" for row in rows)
    delays = [row[method]["onset_delay_sec"] for row in rows if row[method]["onset_delay_sec"] is not None]
    return dict(clip_count=len(rows), tp=counts["TP"], fp=counts["FP"], tn=counts["TN"], fn=counts["FN"],
                false_positive_rate=_ratio(counts["FP"], counts["FP"]+counts["TN"]),
                false_negative_rate=_ratio(counts["FN"], positive),
                clip_recall=_ratio(counts["TP"], positive), event_count=positive,
                events_detected=len(delays), events_missed=positive-len(delays),
                event_recall=_ratio(len(delays), positive),
                mean_first_detection_delay_sec=_ratio(sum(delays), len(delays)),
                delay_sample_count=len(delays))


def evaluate(data, artifacts):
    manifest = validate_dataset(data)
    _require(data["clips"], "No labeled clips; validation only, no performance report")
    sources = {source["source_id"]: source for source in data["sources"]}
    used = {clip["source_id"] for clip in data["clips"]}
    _require(set(artifacts) == used, "Predictions must cover exactly the labeled source videos")
    predictions = {source: validate_prediction(artifact) for source, artifact in artifacts.items()}
    rows = []
    for clip in data["clips"]:
        source = clip["source_id"]
        prediction = predictions[source]
        _require(clip["end_sec"] <= prediction["duration_sec"]+1e-9, "Clip extends beyond analyzed video coverage")
        row = dict(clip_id=clip["clip_id"], source_id=source, split=sources[source]["split"],
                   label=clip["label"], tags=clip["tags"], start_sec=clip["start_sec"], end_sec=clip["end_sec"])
        for method in ("raw", "accepted"):
            observed = [time for time in prediction[method] if clip["start_sec"] <= time < clip["end_sec"]]
            positive = clip["label"] == "SMOKE"
            eligible = [time for time in observed if positive and time >= clip["smoke_onset_sec"]]
            row[method] = dict(outcome=("TP" if positive else "FP") if observed else ("FN" if positive else "TN"),
                               first_detection_sec=observed[0] if observed else None,
                               onset_delay_sec=eligible[0]-clip["smoke_onset_sec"] if eligible else None)
        rows.append(row)
    splits = {}
    for split in ("TUNE", "TEST"):
        selected = [row for row in rows if row["split"] == split]
        raw, accepted = _metrics(selected, "raw"), _metrics(selected, "accepted")
        splits[split] = dict(raw=raw, accepted=accepted, filtering_delta=dict(
            false_positives=accepted["fp"]-raw["fp"], false_negatives=accepted["fn"]-raw["fn"],
            missed_events=accepted["events_missed"]-raw["events_missed"]))
    digest = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()
    return dict(schema_version=1, mode="synthetic_contract_test" if data["synthetic"] else "human_labeled_offline",
                dataset=manifest, manifest_sha256=digest, splits=splits, clips=rows,
                limitations=["SMOKE/NO_SMOKE labels refer to visible smoke, not confirmed fire.",
                    "Each positive clip represents one human-labeled event; intervals are [start,end).",
                    "Clip recall counts any candidate in the clip; event recall requires detection at/after onset.",
                    "Missed events have null delay, never zero; mean delay covers detected events only.",
                    "Tune and held-out test are reported separately; no model-score accuracy claim."])
