import copy
import sys
import unittest
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.fire_agent.config import Settings
from app.fire_agent.models import AgentError
from app.fire_agent.tools.client import IncidentClient, Snapshot
from app.fire_agent.tools.registry import ToolSession


def snapshot_data():
    return dict(id="123", analysisTaskId="456", snapshotHash="a" * 64,
                snapshotVersion=1, status="READY", simulation=True, smokeDetected=True,
                fps=10.0, frameCount=100, positiveFrameCount=2, positiveFrameRatio=0.02,
                firstDetectionSec=1.0, lastDetectionSec=5.0, maxConfidence=0.9, meanConfidence=0.85,
                missingDataCodes=[], evidence=[
                    dict(id="1", videoTimeSec=5.0, confidence=0.8, lastDetection=True),
                    dict(id="2", videoTimeSec=1.0, confidence=0.9, firstDetection=True)],
                location=dict(geolocated=True, targetLatitude=31.2, telemetrySequence=99),
                waypoints=[dict(id="8", latitude=31.2)])


class ClientTests(unittest.IsolatedAsyncioTestCase):
    async def read(self, handler, settings=None):
        return await IncidentClient(settings or Settings(), httpx.MockTransport(handler)).read(
            "123", "a" * 64, "456", 1)

    async def test_reads_only_frozen_case(self):
        def handler(request):
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.url.path, "/api/fire-incidents/123")
            return httpx.Response(200, json={"data": snapshot_data()})
        self.assertEqual((await self.read(handler)).analysisTaskId, "456")

    async def test_rejects_every_identity_mismatch(self):
        for key, value in [("id", "124"), ("snapshotHash", "b" * 64),
                           ("analysisTaskId", "457"), ("snapshotVersion", 2)]:
            data = snapshot_data()
            data[key] = value
            with self.subTest(key=key), self.assertRaises(AgentError) as err:
                await self.read(lambda r: httpx.Response(200, json={"data": data}))
            self.assertEqual(err.exception.code, "SNAPSHOT_HASH_MISMATCH")

    async def test_missing_and_redirect_are_not_followed(self):
        for code in [404, 302, 500]:
            with self.subTest(code=code), self.assertRaises(AgentError):
                await self.read(lambda r: httpx.Response(code, headers={"Location": "http://other/"}))

    async def test_timeout_is_explicit(self):
        def handler(request):
            raise httpx.ReadTimeout("secret upstream message", request=request)
        with self.assertRaises(AgentError) as err:
            await self.read(handler)
        self.assertEqual(err.exception.code, "TOOL_TIMEOUT")
        self.assertNotIn("secret", str(err.exception))

    async def test_response_limit(self):
        with self.assertRaises(AgentError):
            await self.read(lambda r: httpx.Response(200, content=b"x" * 2048),
                            Settings(max_response_bytes=1024))

    async def test_missing_simulation_and_unfrozen_are_rejected(self):
        for change in ["simulation", "status"]:
            data = snapshot_data()
            if change == "simulation":
                del data[change]
            else:
                data[change] = "CREATED"
            with self.subTest(change=change), self.assertRaises(AgentError):
                await self.read(lambda r: httpx.Response(200, json={"data": data}))


class ToolTests(unittest.TestCase):
    def session(self, **kwargs):
        return ToolSession(Snapshot.model_validate(snapshot_data()), **kwargs)

    def test_timeline_calculation_sorted_and_exact(self):
        result = self.session().call("get_detection_timeline", {"case_id": "123"})
        self.assertEqual(result["span_sec"], 4.0)
        self.assertAlmostEqual(result["mean_confidence"], 0.85)
        self.assertEqual(result["samples"][0]["id"], "2")

    def test_other_case_denied_and_logged(self):
        session = self.session()
        with self.assertRaises(AgentError):
            session.call("get_incident_summary", {"case_id": "124"})
        self.assertEqual(session.calls[0]["error_message"], "TOOL_NOT_ALLOWED")

    def test_permissions_budget_and_unknown_tool(self):
        session = self.session(allowed={"get_incident_summary"}, max_calls=1)
        with self.assertRaises(AgentError):
            session.call("get_recheck_waypoints", {"case_id": "123"})
        with self.assertRaises(AgentError) as err:
            session.call("get_incident_summary", {"case_id": "123"})
        self.assertEqual(err.exception.code, "RUN_BUDGET_EXCEEDED")
        with self.assertRaises(AgentError):
            self.session().call("dispatch", {"case_id": "123"})

    def test_missing_evidence_not_silently_dropped(self):
        with self.assertRaises(AgentError) as err:
            self.session().call("get_detection_evidence", {"case_id": "123", "evidence_ids": ["9"]})
        self.assertEqual(err.exception.code, "EVIDENCE_NOT_FOUND")

    def test_tool_results_cannot_modify_snapshot(self):
        session = self.session()
        result = session.call("get_target_geolocation", {"case_id": "123"})
        result["targetLatitude"] = 0
        self.assertEqual(session.snapshot.location["targetLatitude"], 31.2)
        self.assertEqual(session.calls[0]["result_json"]["targetLatitude"], 31.2)

    def test_empty_evidence_and_missing_location_are_explicit(self):
        data = snapshot_data()
        data.update(evidence=[], positiveFrameCount=0, location=None, waypoints=[], status="INCOMPLETE")
        session = ToolSession(Snapshot.model_validate(data))
        self.assertEqual(session.call("get_detection_timeline", {"case_id": "123"})["count"], 0)
        self.assertIsNone(session.call("get_telemetry_snapshot", {"case_id": "123"}))
        self.assertEqual(session.call("get_recheck_waypoints", {"case_id": "123"}), [])


if __name__ == "__main__":
    unittest.main()
