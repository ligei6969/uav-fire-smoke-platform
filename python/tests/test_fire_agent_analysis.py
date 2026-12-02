import asyncio
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.fire_agent.models import AgentError, AnalyzeRequest, ProviderResult
from app.fire_agent.orchestrator import IncidentAnalysisAgent
from app.fire_agent.providers.mock_provider import MockModelProvider
from app.fire_agent.rules import baseline
from app.fire_agent.tools.client import Snapshot
from test_fire_agent_tools import snapshot_data


class AnalysisTests(unittest.IsolatedAsyncioTestCase):
    async def run_case(self, data=None, provider=None, **kwargs):
        client = AsyncMock()
        client.read.return_value = Snapshot.model_validate(data or snapshot_data())
        request = AnalyzeRequest(run_id="10", snapshot_hash="a" * 64,
                                 analysis_task_id="456", snapshot_version=1)
        return await IncidentAnalysisAgent(client, provider, **kwargs).run("123", request)

    async def test_rules_preserve_snapshot_and_record_six_tools(self):
        result = await self.run_case()
        self.assertEqual(result["output_json"]["snapshot_hash"], "a" * 64)
        self.assertEqual(len(result["tool_calls"]), 6)
        self.assertEqual(result["model_provider"], "rules")
        self.assertIsNone(result["input_tokens"])

    async def test_mock_explicitly_marked(self):
        result = await self.run_case(provider=MockModelProvider())
        self.assertEqual(result["model_provider"], "mock")
        self.assertIn("Mock", " ".join(result["output_json"]["safety_notes"]))

    async def test_negative_case_skips_model(self):
        data = snapshot_data()
        data.update(evidence=[], smokeDetected=False)
        provider = MockModelProvider()
        provider.generate_structured = AsyncMock(side_effect=AssertionError("should not call"))
        result = await self.run_case(data, provider)
        self.assertEqual(result["output_json"]["priority"], "LOW")
        provider.generate_structured.assert_not_called()

    async def test_unknown_smoke_is_not_reported_as_absence(self):
        data = snapshot_data()
        data.update(evidence=[], smokeDetected=None)
        result = await self.run_case(data)
        self.assertEqual(result["output_json"]["priority"], "HUMAN_REVIEW")

    async def test_no_location_does_not_invent_coordinates(self):
        data = snapshot_data()
        data.update(location=None, waypoints=[], status="INCOMPLETE")
        result = await self.run_case(data)
        self.assertIsNone(result["output_json"]["location_summary"])
        self.assertEqual(result["status"], "PARTIAL_COMPLETED")
        self.assertIn("TARGET_LOCATION_MISSING", result["output_json"]["missing_data"])

    async def test_provider_timeout_falls_back(self):
        provider = MockModelProvider()
        async def slow(context):
            await asyncio.sleep(1)
        provider.generate_structured = slow
        result = await self.run_case(provider=provider, model_timeout=0.001)
        self.assertEqual(result["error_message"], "MODEL_TIMEOUT")
        self.assertTrue(result["degraded"])
        self.assertIsNotNone(result["output_json"])

    async def test_unavailable_location_requires_actual_null_and_preserves_fallback(self):
        for location in (None, {"geolocated": False}):
            for text in (None, "", "null", "定位缺失，无法判断。", "目标位于北纬31度。"):
                data = snapshot_data()
                data.update(location=location, waypoints=[], status="INCOMPLETE")
                provider = MockModelProvider()
                async def generated(context):
                    output = baseline(context)
                    output.location_summary = text
                    return ProviderResult(output=output, input_tokens=12, output_tokens=34)
                provider.generate_structured = generated
                with self.subTest(location=location, text=text):
                    result = await self.run_case(data, provider)
                    self.assertIsNone(result["output_json"]["location_summary"])
                    self.assertEqual(result["degraded"], text is not None)
                    self.assertEqual(result["error_message"], "LLM_REPORT_INVALID" if text is not None else None)
                    self.assertEqual(result["status"], "PARTIAL_COMPLETED")
                    self.assertIn("TARGET_LOCATION_MISSING", result["output_json"]["missing_data"])
                    self.assertEqual(result["output_tokens"], 34)

    async def test_provider_error_is_redacted(self):
        provider = MockModelProvider()
        provider.generate_structured = AsyncMock(side_effect=RuntimeError("sk-private-secret"))
        result = await self.run_case(provider=provider)
        self.assertNotIn("sk-private-secret", str(result))
        self.assertEqual(result["error_message"], "MODEL_UNAVAILABLE")

    async def test_model_hallucinations_are_rejected(self):
        cases = [("evidence_ids", ["999"]), ("simulation", False),
                 ("snapshot_hash", "b" * 64), ("case_id", "999"),
                 ("incident_summary", "真实事件"), ("evidence_ids", [])]
        for field, value in cases:
            provider = MockModelProvider()
            async def altered(context):
                result = baseline(context)
                setattr(result, field, value)
                return ProviderResult(output=result)
            provider.generate_structured = altered
            with self.subTest(field=field, value=value):
                result = await self.run_case(provider=provider)
                self.assertTrue(result["degraded"])

    async def test_invalid_structure_falls_back(self):
        provider = MockModelProvider()
        provider.generate_structured = AsyncMock(return_value={"markdown": "wrong"})
        result = await self.run_case(provider=provider)
        self.assertEqual(result["error_message"], "STRUCTURED_OUTPUT_INVALID")

    async def test_extra_missing_codes_are_rejected(self):
        provider = MockModelProvider()
        async def altered(context):
            output = baseline(context)
            output.missing_data = ["EVIDENCE_MISSING", "TARGET_LOCATION_MISSING"]
            return ProviderResult(output=output)
        provider.generate_structured = altered
        result = await self.run_case(provider=provider)
        self.assertTrue(result["degraded"])
        self.assertEqual(result["error_message"], "LLM_REPORT_INVALID")
        self.assertEqual(result["output_json"]["missing_data"], [])

    async def test_simulation_must_also_appear_in_actions(self):
        provider = MockModelProvider()
        async def altered(context):
            output = baseline(context)
            output.recommended_actions = ["由人工复核视频。"]
            return ProviderResult(output=output)
        provider.generate_structured = altered
        result = await self.run_case(provider=provider)
        self.assertTrue(result["degraded"])
        self.assertEqual(result["error_message"], "LLM_REPORT_INVALID")

    async def test_budget_failure_is_terminal_and_auditable(self):
        result = await self.run_case(max_calls=2)
        self.assertEqual(result["status"], "FAILED")
        self.assertEqual(result["error_message"], "RUN_BUDGET_EXCEEDED")
        self.assertEqual(len(result["tool_calls"]), 3)

    async def test_snapshot_failure_never_calls_provider(self):
        client = AsyncMock()
        client.read.side_effect = AgentError("SNAPSHOT_HASH_MISMATCH", "mismatch")
        provider = MockModelProvider()
        provider.generate_structured = AsyncMock()
        request = AnalyzeRequest(run_id="10", snapshot_hash="a" * 64,
                                 analysis_task_id="456", snapshot_version=1)
        result = await IncidentAnalysisAgent(client, provider).run("123", request)
        self.assertEqual(result["status"], "FAILED")
        provider.generate_structured.assert_not_called()


if __name__ == "__main__":
    unittest.main()
