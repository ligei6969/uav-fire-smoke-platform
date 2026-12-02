import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.fire_agent.api import create_app
from app.fire_agent.config import Settings


class AgentApiTests(unittest.TestCase):
    def setUp(self):
        self.agent = AsyncMock()
        self.agent.run.return_value = {"run_id": "7", "case_id": "1", "status": "COMPLETED"}
        self.client = TestClient(create_app(Settings(internal_token="test-service-token"), self.agent))
        self.headers = {"x-fire-agent-token": "test-service-token"}
        self.body = dict(run_id="7", analysis_task_id="2", snapshot_hash="a" * 64, snapshot_version=1)

    def test_authentication_before_execution(self):
        for headers in ({}, {"x-fire-agent-token": "wrong"}):
            self.assertEqual(self.client.post("/internal/v1/incidents/1/analyze", json=self.body, headers=headers).status_code, 401)
        self.agent.run.assert_not_called()

    def test_missing_token_configuration_fails_closed(self):
        client = TestClient(create_app(Settings(), self.agent))
        self.assertEqual(client.post("/internal/v1/incidents/1/analyze", json=self.body).status_code, 503)

    def test_repeated_run_and_cross_case_access(self):
        for _ in range(2):
            response = self.client.post("/internal/v1/incidents/1/analyze", json=self.body, headers=self.headers)
            self.assertEqual(response.status_code, 200)
        self.agent.run.assert_awaited_once()
        self.assertEqual(self.client.get("/internal/v1/runs/7?case_id=1", headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get("/internal/v1/runs/7?case_id=2", headers=self.headers).status_code, 404)
        self.assertEqual(self.client.post("/internal/v1/incidents/2/analyze", json=self.body, headers=self.headers).status_code, 409)

    def test_invalid_request_not_sent_to_engine(self):
        invalid = dict(self.body, snapshot_hash="bad")
        self.assertEqual(self.client.post("/internal/v1/incidents/1/analyze", json=invalid, headers=self.headers).status_code, 422)
        self.agent.run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
