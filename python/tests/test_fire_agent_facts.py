import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.fire_agent.facts import build_fact_snapshot
from app.fire_agent.tools.client import Snapshot


def data(frames, confidence=0.7):
    return dict(id="1", videoId="9", analysisTaskId="2", snapshotHash="a" * 64,
                snapshotVersion=1, status="READY", simulation=True, smokeDetected=bool(frames),
                fps=10.0, frameCount=600, durationSec=60.0, positiveFrameCount=len(frames),
                positiveFrameRatio=len(frames)/600, firstDetectionSec=frames[0]/10 if frames else None,
                lastDetectionSec=frames[-1]/10 if frames else None,
                maxConfidence=confidence if frames else None, meanConfidence=confidence if frames else None,
                missingDataCodes=[], location=None, waypoints=[], evidence=[
                    dict(id=str(i+10), frameId=f, videoTimeSec=f/10, confidence=confidence,
                         detectionBox=dict(left=10, top=10, right=30, bottom=30, imageWidth=100, imageHeight=100))
                    for i, f in enumerate(frames)])


class FactTests(unittest.TestCase):
    def facts(self, value):
        return build_fact_snapshot(Snapshot.model_validate(value))

    def test_continuous_sequence_is_one_candidate(self):
        facts = self.facts(data(list(range(40))))
        self.assertEqual(len(facts["event_candidates"]), 1)
        self.assertEqual(facts["detection_statistics"]["longest_positive_sequence"], 40)
        self.assertEqual(facts["evidence_strength"], "STRONG")

    def test_isolated_high_score_is_weaker_than_stable_lower_scores(self):
        self.assertEqual(self.facts(data([1], 0.94))["evidence_strength"], "INSUFFICIENT")
        self.assertEqual(self.facts(data([1, 2, 3, 4, 5], 0.65))["evidence_strength"], "MODERATE")

    def test_negative_frames_and_gaps_are_preserved(self):
        facts = self.facts(data([1, 5, 9], 0.92))
        stats = facts["detection_statistics"]
        self.assertEqual((stats["positive_frames"], stats["non_evidence_frames"], stats["positive_ratio"]), (3, 597, 0.005))
        self.assertIsNone(stats["negative_frames"])
        self.assertEqual(stats["longest_positive_sequence"], 1)
        self.assertEqual(facts["evidence_strength"], "WEAK")

    def test_time_gap_and_spatial_jump_split(self):
        self.assertEqual(len(self.facts(data([1, 2, 100, 101]))["event_candidates"]), 2)
        value = data([1, 2])
        value["evidence"][1]["detectionBox"].update(left=70, right=90)
        self.assertEqual(len(self.facts(value)["event_candidates"]), 2)

    def test_no_boxes_or_partial_evidence_cannot_be_strong(self):
        value = data(list(range(40)))
        for evidence in value["evidence"]:
            evidence["detectionBox"] = None
        self.assertEqual(self.facts(value)["evidence_strength"], "WEAK")
        value = data(list(range(40)))
        value["evidence"].pop()
        facts = self.facts(value)
        self.assertEqual(facts["evidence_strength"], "WEAK")
        self.assertIsNone(facts["detection_statistics"]["longest_positive_sequence"])
        self.assertIsNone(facts["event_candidates"][0]["negative_frames"])

    def test_original_mean_is_not_recomputed_from_strongest_boxes(self):
        value = data([1, 2, 3], 0.9)
        value["meanConfidence"] = 0.6
        facts = self.facts(value)
        self.assertEqual(facts["detection_statistics"]["mean_confidence"], 0.6)
        self.assertEqual(round(facts["event_candidates"][0]["mean_confidence"], 4), 0.9)

    def test_missing_counts_are_unknown_not_negative_evidence(self):
        value = data([1])
        del value["frameCount"]
        self.assertIsNone(self.facts(value)["detection_statistics"]["negative_frames"])

    def test_no_detections_and_input_immutability(self):
        snapshot = Snapshot.model_validate(data([]))
        before = snapshot.model_dump()
        facts = build_fact_snapshot(snapshot)
        self.assertEqual(facts["detection_statistics"]["non_evidence_frames"], 600)
        self.assertIsNone(facts["detection_statistics"]["negative_frames"])
        self.assertEqual(facts["event_candidates"], [])
        self.assertEqual(before, snapshot.model_dump())
