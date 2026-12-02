"""Evaluate human-labeled clips against completed, source-bound inference tasks. No inference/network."""

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.evidence_evaluation import evaluate, validate_dataset, validate_prediction


def read_json(path, limit=8_000_000):
    if path.stat().st_size > limit:
        raise ValueError("Evaluation input exceeds size budget")
    return json.loads(path.read_text(encoding="utf-8"))


def load_tasks(dataset, mapping_path):
    mapping = read_json(mapping_path)
    if mapping.get("schema_version") != 1 or not isinstance(mapping.get("tasks"), dict):
        raise ValueError("Prediction mapping must have schema_version=1 and tasks")
    sources = {source["source_id"]: source for source in dataset["sources"]}
    used = {clip["source_id"] for clip in dataset["clips"]}
    if set(mapping["tasks"]) != used:
        raise ValueError("Task mapping must cover exactly the labeled source videos")
    artifacts, provenance, signatures = {}, {}, set()
    for source_id, value in mapping["tasks"].items():
        if not isinstance(value, dict) or not isinstance(value.get("task_dir"), str):
            raise ValueError("Each prediction needs a local task_dir")
        folder = (mapping_path.parent / value["task_dir"]).resolve()
        task = read_json(folder / "task.json")
        if task.get("status") != "COMPLETED" or task.get("input_sha256") != sources[source_id]["sha256"]:
            raise ValueError("Task is incomplete or source video hash does not match annotation")
        summary = read_json(folder / "video_summary.json")
        if summary != task.get("summary"):
            raise ValueError("Task summary differs from saved summary")
        artifact_path = folder / "detection_results.json"
        artifact = read_json(artifact_path, 128_000_000)
        parsed = validate_prediction(artifact)
        metadata = summary.get("evidence_provenance") or {}
        inference = metadata.get("inference") or {}
        if (metadata != artifact.get("evidence_provenance") or not inference.get("weightsSha256")
                or metadata.get("filterVersion") != parsed["filter_version"]
                or summary.get("fps") != artifact.get("fps") or summary.get("frame_count") != artifact.get("frame_count")
                or summary.get("positive_frame_count") != len(parsed["accepted"])
                or metadata.get("rawDetectionFrameCount") != len(parsed["raw"])
                or metadata.get("acceptedEvidenceFrameCount") != len(parsed["accepted"])
                or metadata.get("suppressedDetectionFrameCount") != len(parsed["raw"])-len(parsed["accepted"])
                or metadata.get("noRawDetectionFrameCount") != artifact["frame_count"]-len(parsed["raw"])):
            raise ValueError("Task lacks consistent reproducible inference provenance")
        signature = {key: inference.get(key) for key in (
            "weightsSha256", "implementationVersion", "detectorVersion", "confidenceThreshold", "detectorClasses",
            "pythonVersion", "torchVersion", "openCvVersion", "actualDevice")}
        if any(value is None for value in signature.values()):
            raise ValueError("Incomplete inference version/parameter snapshot")
        threshold = signature["confidenceThreshold"]
        if (not isinstance(signature["weightsSha256"], str)
                or not re.fullmatch(r"[a-f0-9]{64}", signature["weightsSha256"])
                or type(threshold) not in (int, float) or not math.isfinite(threshold) or not 0 <= threshold <= 1
                or not isinstance(signature["detectorClasses"], list) or not signature["detectorClasses"]
                or not all(isinstance(item, str) and item.strip() for item in signature["detectorClasses"])):
            raise ValueError("Invalid inference weights/threshold/classes")
        signature["filter_version"] = parsed["filter_version"]
        signatures.add(json.dumps(signature, sort_keys=True))
        artifacts[source_id] = artifact
        provenance[source_id] = dict(task_id=task.get("task_id"), input_sha256=task["input_sha256"],
            artifact_sha256=hashlib.sha256(artifact_path.read_bytes()).hexdigest(), inference=signature)
    if len(signatures) > 1:
        raise ValueError("Mixed model/filter/runtime parameters: evaluate each fixed configuration separately")
    return artifacts, provenance


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--allow-incomplete", action="store_true", help="Development only; never changes real_dataset_ready")
    parser.add_argument("--output", type=Path, help="New report only; refuses overwrite")
    args = parser.parse_args(argv)
    if args.validate_only == bool(args.predictions):
        parser.error("Choose --validate-only or --predictions, not both")
    try:
        dataset = read_json(args.manifest)
        state = validate_dataset(dataset)
        if args.validate_only:
            report = dict(mode="annotation_validation_only", dataset=state, performance_evaluated=False)
        else:
            artifacts, provenance = load_tasks(dataset, args.predictions.resolve())
            report = evaluate(dataset, artifacts)
            report["prediction_provenance"] = provenance
        encoded = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("x", encoding="utf-8") as handle:
                handle.write(encoded + "\n")
        print(encoded)
        return 0 if state["real_dataset_ready"] or args.allow_incomplete else 2
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
