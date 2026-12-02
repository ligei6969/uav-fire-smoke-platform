import copy
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.evidence_evaluation import evaluate, validate_dataset, validate_prediction
from tools.evaluate_evidence import main, load_tasks


def dataset():
    clips = []
    for index, label in enumerate(("SMOKE", "NO_SMOKE", "SMOKE", "NO_SMOKE")):
        clips.append(dict(clip_id=str(index), source_id="source", start_sec=index*2, end_sec=index*2+2,
            label=label, smoke_onset_sec=(1 if index == 0 else 4) if label == "SMOKE" else None,
            reviewer="synthetic-test", annotation_note="Synthetic contract, not real labels",
            tags=["smoke"] if label == "SMOKE" else ["cloud", "blur"]))
    return dict(schema_version=1, dataset_id="synthetic-v1", synthetic=True,
                sources=[dict(source_id="source", sha256="a"*64, split="TEST", permission_note="Invented fixture")], clips=clips)


def artifact(raw=(11, 12, 25, 44), accepted=(12,)):
    def frames(indices):
        return [dict(frame_id=index, timestamp_sec=index/10, boxes=[dict(confidence=.8)]) for index in indices]
    return dict(fps=10.0, frame_count=100, evidence_filter=dict(version="test-filter"),
                detections=frames(raw), evidence_detections=frames(accepted))


class EvidenceEvaluationTests(unittest.TestCase):
    def test_metrics_keep_reduced_false_positives_and_increased_misses_visible(self):
        result = evaluate(dataset(), {"source": artifact()})
        test = result["splits"]["TEST"]
        for field, expected in (("tp", 2), ("fp", 1), ("tn", 1), ("fn", 0)):
            self.assertEqual(test["raw"][field], expected)
        for field, expected in (("tp", 1), ("fp", 0), ("tn", 2), ("fn", 1)):
            self.assertEqual(test["accepted"][field], expected)
        self.assertEqual(test["filtering_delta"], dict(false_positives=-1, false_negatives=1, missed_events=1))
        self.assertEqual(test["accepted"]["event_recall"], .5)
        self.assertAlmostEqual(test["accepted"]["mean_first_detection_delay_sec"], .2)
        self.assertEqual(test["accepted"]["delay_sample_count"], 1)
        self.assertIsNone(result["clips"][2]["accepted"]["onset_delay_sec"])
        self.assertFalse(result["dataset"]["real_dataset_ready"])

    def test_clip_hit_before_onset_is_not_event_success(self):
        report = evaluate(dataset(), {"source": artifact((5,), (5,))})
        self.assertEqual(report["clips"][0]["accepted"]["outcome"], "TP")
        self.assertIsNone(report["clips"][0]["accepted"]["onset_delay_sec"])
        self.assertEqual(report["splits"]["TEST"]["accepted"]["event_recall"], 0)

    def test_intervals_are_half_open_and_zero_denominators_are_null(self):
        data = dataset()
        data["clips"] = [data["clips"][1]]
        result = evaluate(data, {"source": artifact((40,), (40,))})
        metrics = result["splits"]["TEST"]["accepted"]
        self.assertEqual(metrics["tn"], 1)
        self.assertIsNone(metrics["event_recall"])
        self.assertIsNone(metrics["false_negative_rate"])
        self.assertIsNone(metrics["mean_first_detection_delay_sec"])

    def test_duplicate_sources_overlap_or_invalid_labels_are_rejected(self):
        for change in ("source", "overlap", "label", "reviewer", "onset"):
            data = dataset()
            if change == "source":
                data["sources"].append({**data["sources"][0], "source_id": "alias", "split": "TUNE"})
            elif change == "overlap":
                data["clips"][1]["start_sec"] = 1
            elif change == "label":
                data["clips"][0]["label"] = "PROBABLY"
            elif change == "reviewer":
                data["clips"][0]["reviewer"] = ""
            else:
                data["clips"][0]["smoke_onset_sec"] = False
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_dataset(data)

    def test_missing_predictions_coverage_or_frame_provenance_are_not_negatives(self):
        for value in ({}, {"source": {**artifact(), "evidence_detections": None}},
                      {"source": artifact((11,), (12,))}, {"source": {**artifact(), "frame_count": 20}}):
            with self.subTest(value=value), self.assertRaises(ValueError):
                evaluate(dataset(), value)
        value = artifact()
        value["detections"][0]["timestamp_sec"] = 99
        with self.assertRaises(ValueError):
            validate_prediction(value)
        self.assertEqual(validate_prediction(artifact((), ()))['accepted'], [])

    def test_empty_template_validates_but_has_no_performance(self):
        path = Path(__file__).resolve().parents[2]/"configs/evaluation/dataset.template.json"
        value = json.loads(path.read_text(encoding="utf-8"))
        self.assertFalse(validate_dataset(value)["real_dataset_ready"])
        with self.assertRaises(ValueError):
            evaluate(value, {})
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["--manifest", str(path), "--validate-only"]), 2)
        self.assertFalse(json.loads(output.getvalue())["performance_evaluated"])

    def test_task_binding_requires_source_hash_and_consistent_frozen_summary(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            prediction = artifact()
            inference = dict(weightsSha256="b"*64, implementationVersion="test", detectorVersion="test",
                confidenceThreshold=.25, detectorClasses=["smoke"], pythonVersion="test", torchVersion="test",
                openCvVersion="test", actualDevice="cpu")
            metadata = dict(filterVersion="test-filter", rawDetectionFrameCount=4, acceptedEvidenceFrameCount=1,
                suppressedDetectionFrameCount=3, noRawDetectionFrameCount=96, inference=inference)
            summary = dict(fps=10.0, frame_count=100, positive_frame_count=1, evidence_provenance=metadata)
            prediction["evidence_provenance"] = metadata
            task = dict(task_id="test", status="COMPLETED", input_sha256="a"*64, summary=summary)
            (folder/"task.json").write_text(json.dumps(task))
            (folder/"video_summary.json").write_text(json.dumps(summary))
            (folder/"detection_results.json").write_text(json.dumps(prediction))
            mapping = folder/"tasks.json"
            mapping.write_text(json.dumps(dict(schema_version=1, tasks={"source": dict(task_dir=".")})))
            artifacts, provenance = load_tasks(dataset(), mapping)
            self.assertEqual(len(artifacts), 1)
            self.assertEqual(provenance["source"]["input_sha256"], "a"*64)
            second = folder/"other"
            second.mkdir()
            other_task = copy.deepcopy(task)
            other_task["input_sha256"] = "c"*64
            other_task["summary"]["evidence_provenance"]["inference"]["weightsSha256"] = "d"*64
            other_artifact = copy.deepcopy(prediction)
            other_artifact["evidence_provenance"] = other_task["summary"]["evidence_provenance"]
            for name, value in (("task.json", other_task), ("video_summary.json", other_task["summary"]),
                                ("detection_results.json", other_artifact)):
                (second/name).write_text(json.dumps(value))
            two = dataset()
            two["sources"].append({**two["sources"][0], "source_id": "other", "sha256": "c"*64})
            two["clips"].append({**two["clips"][0], "clip_id": "extra", "source_id": "other"})
            mapping.write_text(json.dumps(dict(schema_version=1, tasks={
                "source": dict(task_dir="."), "other": dict(task_dir="other")})))
            with self.assertRaisesRegex(ValueError, "Mixed model/filter/runtime"):
                load_tasks(two, mapping)
            mapping.write_text(json.dumps(dict(schema_version=1, tasks={"source": dict(task_dir=".")})))
            task["input_sha256"] = "c"*64
            (folder/"task.json").write_text(json.dumps(task))
            with self.assertRaisesRegex(ValueError, "source video hash"):
                load_tasks(dataset(), mapping)

    def test_validation_fingerprint_changes_with_human_correction(self):
        data = dataset()
        first = evaluate(data, {"source": artifact()})
        data["clips"][1]["annotation_note"] = "Corrected human note"
        self.assertNotEqual(first["manifest_sha256"], evaluate(data, {"source": artifact()})["manifest_sha256"])

    def test_cli_does_not_overwrite_existing_report(self):
        manifest = Path(__file__).resolve().parents[2]/"configs/evaluation/dataset.template.json"
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory)/"report.json"
            report.write_text("retained-report")
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                main(["--manifest", str(manifest), "--validate-only", "--allow-incomplete", "--output", str(report)])
            self.assertEqual(error.exception.code, 2)
            self.assertEqual(report.read_text(), "retained-report")
