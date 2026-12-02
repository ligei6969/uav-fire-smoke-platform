import json
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.fire_agent.cache import AnalysisResultCache
from app.fire_agent.models import AnalyzeRequest
from app.fire_agent.orchestrator import IncidentAnalysisAgent
from app.fire_agent.providers.anthropic_provider import AnthropicProvider, AnthropicSettings
from app.fire_agent.rules import baseline
from app.fire_agent.tools.client import Snapshot
from test_fire_agent_facts import data
from test_fire_agent_provider import valid_interpretation


class InterpretationTests(unittest.IsolatedAsyncioTestCase):
    async def analyze(self, interpretation, frames=None, cache=None, request_id="3", calls=None):
        snapshot = Snapshot.model_validate(data(list(range(40)) if frames is None else frames))
        client = AsyncMock()
        client.read.return_value = snapshot
        def handler(request):
            if calls is not None:
                calls.append(request)
            return httpx.Response(200, json=dict(stop_reason="tool_use",
                content=[dict(type="tool_use", name="submit_incident_analysis", input=interpretation)],
                usage=dict(input_tokens=10, output_tokens=20)))
        provider = AnthropicProvider(AnthropicSettings(api_key="unit-test", allow_remote=True),
                                     httpx.MockTransport(handler))
        request = AnalyzeRequest(run_id=request_id, analysis_task_id="2", snapshot_hash="a"*64, snapshot_version=1)
        return await IncidentAnalysisAgent(client, provider, cache=cache).run("1", request)

    async def test_model_adds_explanation_without_rewriting_backend_facts(self):
        result = await self.analyze(valid_interpretation())
        rules = baseline(result["input_json"]).model_dump()
        self.assertFalse(result["degraded"])
        self.assertEqual(result["validation_result"]["status"], "ACCEPTED")
        self.assertEqual(result["model_interpretation"], valid_interpretation())
        for field in ("core_facts", "incident_summary", "suspected_fire_assessment",
                      "location_summary", "evidence_reasoning", "missing_data", "citations"):
            self.assertEqual(result["output_json"][field], rules[field], field)
        self.assertNotIn("基础规则报告；未调用大模型。", result["output_json"]["safety_notes"])

    async def test_unverified_model_text_is_kept_for_audit_but_not_adopted(self):
        for text in ("模拟：置信度为0.99。", "模拟：现已确认火灾。", "模拟：建议立即起飞。"):
            value = valid_interpretation()
            value["interpretation_summary"] = text
            result = await self.analyze(value)
            self.assertTrue(result["degraded"])
            self.assertEqual(result["error_message"], "LLM_REPORT_INVALID")
            self.assertEqual(result["validation_result"]["status"], "REJECTED")
            self.assertEqual(result["model_interpretation"]["interpretation_summary"], text)
            self.assertNotIn(text, json.dumps(result["output_json"], ensure_ascii=False))

    async def test_identity_and_unknown_evidence_cannot_be_accepted(self):
        for field, changed in (("case_id", "2"), ("snapshot_hash", "b"*64), ("simulation", False)):
            value = valid_interpretation()
            value[field] = changed
            result = await self.analyze(value)
            self.assertTrue(result["degraded"])
        value = valid_interpretation()
        value["evidence_explanations"][0]["evidence_id"] = "999"
        self.assertTrue((await self.analyze(value))["degraded"])

    async def test_fact_fields_and_bypassing_human_review_are_structurally_rejected(self):
        for changes in (dict(core_facts={"mean_confidence": 0.99}),
                        dict(location_summary="invented"), dict(requires_human_review=False)):
            value = valid_interpretation()
            value.update(changes)
            result = await self.analyze(value)
            self.assertTrue(result["degraded"])
            self.assertEqual(result["error_message"], "STRUCTURED_OUTPUT_INVALID")
            self.assertTrue(result["output_json"]["requires_human_review"])

    async def test_weak_evidence_cannot_raise_priority(self):
        value = valid_interpretation()
        value["priority"] = "HIGH"
        result = await self.analyze(value, frames=[1])
        self.assertTrue(result["degraded"])
        self.assertEqual(result["output_json"]["priority"], "HUMAN_REVIEW")

    async def test_composed_report_cache_has_no_additional_model_call(self):
        calls = []
        cache = AnalysisResultCache()
        first = await self.analyze(valid_interpretation(), cache=cache, calls=calls)
        second = await self.analyze(valid_interpretation(), cache=cache, request_id="4", calls=calls)
        self.assertEqual(len(calls), 1)
        self.assertTrue(second["cache_hit"])
        self.assertEqual(second["cache_source_run_id"], "3")
        self.assertEqual(second["validation_result"]["status"], "REUSED")
        self.assertEqual(second["output_json"], first["output_json"])
        self.assertEqual(second["output_tokens"], 0)
