import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.fire_agent.api import create_app
from app.fire_agent.config import Settings
from app.fire_agent.models import IncidentAnalysisResult


def valid_result():
    return dict(case_id="123", snapshot_hash="a" * 64,
                incident_summary="模拟事件", suspected_fire_assessment="疑似烟雾，需人工复核",
                priority="HUMAN_REVIEW", evidence_ids=["99"], evidence_reasoning=["检测帧"],
                location_summary=None, uncertainties=["模拟遥测"], missing_data=[],
                recommended_actions=["人工查看证据"], safety_notes=["任务未下发"], simulation=True)


class ContractTests(unittest.TestCase):
    def test_health_does_not_need_model_or_database(self):
        with TestClient(create_app(Settings())) as client:
            self.assertEqual(client.get("/health").json()["provider"], "rules")

    def test_round_trip_preserves_large_ids(self):
        value = valid_result()
        value["case_id"] = "2098790474645880833"
        parsed = IncidentAnalysisResult.model_validate(value)
        self.assertEqual(parsed.model_dump()["case_id"], value["case_id"])

    def test_rejects_untrusted_contract_fields(self):
        for field, value in [("case_id", "../other"), ("case_id", 123),
                             ("snapshot_hash", "bad"), ("priority", "CONFIRMED_FIRE"),
                             ("simulation", "true"), ("dispatch", True)]:
            with self.subTest(field=field, value=value):
                data = valid_result()
                data[field] = value
                with self.assertRaises(ValidationError):
                    IncidentAnalysisResult.model_validate(data)

    def test_settings_reject_credentials_and_invalid_limits(self):
        for kwargs in [dict(spring_url="file:///data"),
                       dict(spring_url="http://user:password@localhost"),
                       dict(request_timeout=0), dict(max_tool_calls=0),
                       dict(provider="unknown")]:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                Settings(**kwargs)

    def test_settings_never_print_internal_secret(self):
        self.assertNotIn("secret-value", repr(Settings(internal_token="secret-value")))


if __name__ == "__main__":
    unittest.main()
