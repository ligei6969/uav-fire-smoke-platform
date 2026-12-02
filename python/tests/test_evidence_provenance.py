import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ai_service.analyze_video import build_video_summary
from ai_service.api import _summary_payload
from app.fire_agent.facts import build_fact_snapshot
from app.fire_agent.tools.client import Snapshot
from pydantic import ValidationError

FIXTURE = Path(__file__).resolve().parents[2] / "configs/contracts/evidence-v1.json"


def summary_for(case):
    artifact = case["artifact"]
    return build_video_summary("synthetic.mp4", artifact["fps"], case["frame_count"],
                               artifact["width"], artifact["height"],
                               artifact["evidence_detections"], artifact["detections"],
                               artifact["evidence_filter"])


def snapshot_for(case):
    evidence = case["artifact"]["evidence_detections"]
    return dict(id="1", analysisTaskId="2", snapshotHash="a"*64, snapshotVersion=2,
                status="READY", simulation=True, frameCount=case["frame_count"],
                positiveFrameCount=len(evidence), positiveFrameRatio=len(evidence)/case["frame_count"],
                meanConfidence=case["expected_mean_confidence"], smokeDetected=bool(evidence),
                missingDataCodes=[], location=None, waypoints=[],
                evidenceProvenance=copy.deepcopy(case["expected_provenance"]),
                evidence=[dict(id=str(f["frame_id"]+10), frameId=f["frame_id"],
                               videoTimeSec=f["timestamp_sec"],
                               confidence=max(b["confidence"] for b in f["boxes"]))
                          for f in evidence])


class EvidenceProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.case = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_filtered_mean_and_frame_classes_survive_http_contract(self):
        summary = summary_for(self.case)
        self.assertEqual(summary["evidence_provenance"], self.case["expected_provenance"])
        self.assertAlmostEqual(summary["mean_confidence"], 0.6)
        api = _summary_payload(summary)
        self.assertEqual(api["evidenceProvenance"], self.case["expected_provenance"])
        self.assertEqual(api["positiveFrameCount"], 6)

    def test_all_filtered_is_not_the_same_as_no_raw_detections(self):
        self.case["artifact"]["evidence_detections"] = []
        summary = summary_for(self.case)
        self.assertFalse(summary["smoke_detected"])
        provenance = summary["evidence_provenance"]
        self.assertEqual(provenance["suppressedDetectionFrameCount"], 10)
        self.assertEqual(provenance["noRawDetectionFrameCount"], 10)
        self.assertEqual(provenance["acceptedEvidenceFrameCount"], 0)

    def test_invalid_frame_sets_are_rejected(self):
        base = self.case
        for frames in ([base["artifact"]["evidence_detections"][0]]*2,
                       [dict(frame_id=19, timestamp_sec=1.9, boxes=[dict(confidence=0.5)])]):
            case = copy.deepcopy(base)
            case["artifact"]["evidence_detections"] = frames
            with self.subTest(frames=frames), self.assertRaises(ValueError):
                summary_for(case)

    def test_fact_counts_do_not_label_filtered_frames_as_negative(self):
        facts = build_fact_snapshot(Snapshot.model_validate(snapshot_for(self.case)))
        stats = facts["detection_statistics"]
        self.assertEqual(stats["negative_frames"], 10)
        self.assertEqual(stats["non_evidence_frames"], 14)
        self.assertEqual(stats["suppressed_frames"], 4)
        self.assertEqual(stats["confidence_basis"], "ACCEPTED_ALL_BOXES")

    def test_inconsistent_provenance_cannot_enter_agent(self):
        value = snapshot_for(self.case)
        value["evidenceProvenance"]["rawDetectionFrameCount"] = 9
        with self.assertRaises(ValidationError):
            Snapshot.model_validate(value)

    def test_legacy_origin_is_unknown_and_not_backfilled(self):
        value = snapshot_for(self.case)
        value.pop("evidenceProvenance")
        original = copy.deepcopy(value)
        facts = build_fact_snapshot(Snapshot.model_validate(value))
        self.assertEqual(facts["detection_statistics"]["confidence_basis"], "LEGACY_UNKNOWN")
        self.assertIsNone(facts["detection_statistics"]["negative_frames"])
        self.assertEqual(facts["detection_statistics"]["non_evidence_frames"], 14)
        self.assertEqual(value, original)
