import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ai_service.inference_metrics import file_sha256
from app.evidence_contract import InferenceMetadata
from ai_service.api import _summary_payload
from test_evidence_provenance import summary_for

ROOT = Path(__file__).resolve().parents[2]


class InferenceMetadataTests(unittest.TestCase):
    def setUp(self):
        self.value = json.loads((ROOT / "configs/contracts/inference-v1.json").read_text(encoding="utf-8"))

    def test_weight_hash_changes_when_file_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "weights.pt"
            path.write_bytes(b"version-a")
            first = file_sha256(path)
            self.assertEqual(first, hashlib.sha256(b"version-a").hexdigest())
            path.write_bytes(b"version-b")
            self.assertNotEqual(first, file_sha256(path))

    def test_runtime_metadata_survives_summary_http_projection(self):
        case = json.loads((ROOT / "configs/contracts/evidence-v1.json").read_text(encoding="utf-8"))
        summary = summary_for(case)
        summary["evidence_provenance"]["inference"] = self.value
        actual = _summary_payload(summary)["evidenceProvenance"]["inference"]
        self.assertEqual(actual, self.value)
        self.assertNotIn("model_path", actual)

    def test_invalid_metadata_is_rejected(self):
        invalid = [
            {"weightsSha256": "../model.pt"},
            {"confidenceThreshold": 1.1},
            {"timingsMs": {"inference": -1.0}},
            {"timingsMs": {"inference": float("nan")}},
            {"detectorClasses": []},
        ]
        for changes in invalid:
            value = copy.deepcopy(self.value)
            value.update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                InferenceMetadata.model_validate(value)
