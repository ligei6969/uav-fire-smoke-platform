import sys
import unittest
from pathlib import Path


PYTHON_DIR = Path(__file__).resolve().parents[1]
if str(PYTHON_DIR) not in sys.path:
    sys.path.insert(0, str(PYTHON_DIR))

from ai_service.analyze_video import (
    assess_temporal_evidence,
    browser_transcode_command,
    build_video_summary,
    select_keyframes,
)


def detection_frame(frame_id, fps, confidences, bbox=None):
    bbox = bbox or [10.0, 20.0, 30.0, 40.0]
    return {
        "frame_id": frame_id,
        "timestamp_sec": frame_id / fps,
        "boxes": [
            {
                "bbox": bbox,
                "confidence": confidence,
                "class_id": 0,
                "class_name": "smoke",
            }
            for confidence in confidences
        ],
    }


class AnalyzeVideoTests(unittest.TestCase):
    def test_annotated_video_transcode_is_browser_compatible(self):
        command = browser_transcode_command(
            "ffmpeg",
            Path("source.mp4"),
            Path("annotated.mp4"),
        )

        self.assertIn("libx264", command)
        self.assertIn("yuv420p", command)
        self.assertIn("+faststart", command)
        self.assertEqual(command[-1], "annotated.mp4")

    def test_summary_without_detections(self):
        summary = build_video_summary(
            "empty.mp4",
            fps=25.0,
            frame_count=100,
            width=1920,
            height=1080,
            detection_frames=[],
        )
        self.assertFalse(summary["smoke_detected"])
        self.assertEqual(summary["positive_frame_count"], 0)
        self.assertEqual(summary["positive_frame_ratio"], 0.0)
        self.assertIsNone(summary["first_detection_sec"])
        self.assertIsNone(summary["last_detection_sec"])
        self.assertIsNone(summary["max_confidence"])
        self.assertIsNone(summary["mean_confidence"])
        self.assertEqual(summary["keyframes"], [])

    def test_max_and_mean_confidence(self):
        frames = [
            detection_frame(10, 10.0, [0.4, 0.8]),
            detection_frame(20, 10.0, [0.6]),
        ]
        summary = build_video_summary(
            "detections.mp4",
            fps=10.0,
            frame_count=30,
            width=640,
            height=480,
            detection_frames=frames,
        )
        self.assertAlmostEqual(summary["max_confidence"], 0.8)
        self.assertAlmostEqual(summary["mean_confidence"], 0.6)

    def test_positive_frame_ratio_counts_frames_not_boxes(self):
        frames = [
            detection_frame(1, 30.0, [0.5, 0.6]),
            detection_frame(8, 30.0, [0.7]),
        ]
        summary = build_video_summary(
            "ratio.mp4",
            fps=30.0,
            frame_count=10,
            width=640,
            height=480,
            detection_frames=frames,
        )
        self.assertEqual(summary["positive_frame_count"], 2)
        self.assertAlmostEqual(summary["positive_frame_ratio"], 0.2)

    def test_blurred_panning_candidate_is_rejected(self):
        scores = [100.0] * 50
        for frame_id in range(10, 16):
            scores[frame_id] = 2.0
        frames = [
            detection_frame(frame_id, 10.0, [0.9])
            for frame_id in (10, 11, 12, 13, 14, 15)
        ]

        result = assess_temporal_evidence(frames, scores, fps=10.0)

        self.assertEqual(result["evidence_detections"], [])
        self.assertEqual(result["assessment"]["status"], "REJECTED")
        self.assertEqual(
            result["assessment"]["candidates"][0]["status"],
            "REJECTED_LOW_IMAGE_QUALITY",
        )
        self.assertTrue(all(
            item["image_quality"]["status"] == "LOW_QUALITY"
            for item in result["raw_detections"]
        ))

    def test_clear_detections_need_temporal_support(self):
        scores = [100.0] * 50
        supported = assess_temporal_evidence(
            [
                detection_frame(frame_id, 10.0, [0.7])
                for frame_id in (10, 12, 14)
            ],
            scores,
            fps=10.0,
        )
        isolated = assess_temporal_evidence(
            [detection_frame(10, 10.0, [0.95])],
            scores,
            fps=10.0,
        )

        self.assertEqual(len(supported["evidence_detections"]), 3)
        self.assertEqual(supported["assessment"]["status"], "SUPPORTED")
        self.assertEqual(isolated["evidence_detections"], [])
        self.assertEqual(
            isolated["assessment"]["candidates"][0]["status"],
            "INSUFFICIENT_TEMPORAL_SUPPORT",
        )

    def test_supported_cluster_does_not_pull_in_isolated_tail_frame(self):
        scores = [100.0] * 50
        result = assess_temporal_evidence(
            [
                detection_frame(frame_id, 10.0, [0.7])
                for frame_id in (10, 11, 12, 22)
            ],
            scores,
            fps=10.0,
        )

        self.assertEqual(
            [item["frame_id"] for item in result["evidence_detections"]],
            [10, 11, 12],
        )
        candidate = result["assessment"]["candidates"][0]
        self.assertEqual(candidate["usable_detection_frame_count"], 4)
        self.assertEqual(candidate["supporting_detection_frame_count"], 3)

    def test_large_spatial_jump_splits_temporal_candidate(self):
        scores = [100.0] * 50
        frames = [
            detection_frame(frame_id, 10.0, [0.7], [10.0, 10.0, 50.0, 50.0])
            for frame_id in (10, 11, 12)
        ] + [
            detection_frame(frame_id, 10.0, [0.7], [500.0, 400.0, 540.0, 440.0])
            for frame_id in (13, 14, 15)
        ]

        result = assess_temporal_evidence(
            frames,
            scores,
            fps=10.0,
            frame_width=640,
            frame_height=480,
        )

        self.assertEqual(result["assessment"]["candidate_count"], 2)
        self.assertEqual(len(result["evidence_detections"]), 6)
        self.assertTrue(all(
            item["status"] == "SUPPORTED"
            for item in result["assessment"]["candidates"]
        ))

    def test_spatial_split_reuses_whole_temporal_episode_quality_context(self):
        scores = [2.0] * 56 + [100.0] * 24
        frames = [
            detection_frame(frame_id, 10.0, [0.7], [10.0, 10.0, 50.0, 50.0])
            for frame_id in (10, 11, 12)
        ] + [
            detection_frame(frame_id, 10.0, [0.7], [500.0, 400.0, 540.0, 440.0])
            for frame_id in (20, 21, 22, 30, 40, 50)
        ]

        result = assess_temporal_evidence(
            frames,
            scores,
            fps=10.0,
            frame_width=640,
            frame_height=480,
        )

        self.assertEqual(result["assessment"]["candidate_count"], 2)
        self.assertEqual(result["evidence_detections"], [])
        self.assertTrue(all(
            item["status"] == "REJECTED_LOW_IMAGE_QUALITY"
            for item in result["assessment"]["candidates"]
        ))

    def test_summary_separates_raw_and_evidence_counts(self):
        raw_frames = [
            detection_frame(frame_id, 10.0, [0.8])
            for frame_id in (1, 2, 3, 4)
        ]
        summary = build_video_summary(
            "filtered.mp4",
            fps=10.0,
            frame_count=20,
            width=640,
            height=480,
            detection_frames=raw_frames[:3],
            raw_detection_frames=raw_frames,
            evidence_filter={"status": "SUPPORTED"},
        )

        self.assertTrue(summary["smoke_detected"])
        self.assertEqual(summary["positive_frame_count"], 3)
        self.assertEqual(summary["raw_positive_frame_count"], 4)
        self.assertEqual(summary["evidence_filter"]["status"], "SUPPORTED")

    def test_keyframe_selection_removes_duplicate_frames(self):
        only = [detection_frame(4, 10.0, [0.9])]
        selected = select_keyframes(only)
        self.assertEqual(
            [(role, item["frame_id"]) for role, item in selected],
            [("first_detection", 4)],
        )

        two = [
            detection_frame(4, 10.0, [0.9]),
            detection_frame(8, 10.0, [0.2]),
        ]
        selected = select_keyframes(two)
        self.assertEqual(
            [(role, item["frame_id"]) for role, item in selected],
            [
                ("first_detection", 4),
                ("last_detection", 8),
            ],
        )


if __name__ == "__main__":
    unittest.main()
