import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.fire_agent.models import ProviderResult, IncidentInterpretation
from app.fire_agent.rules import baseline
from tools.verify_fire_agent_provider import compare, serialize_report


class SyntheticProvider:
    name, model = "test", "synthetic"

    async def generate_structured(self, context):
        output = baseline(context)
        output.safety_notes = ["测试模型输出，未下发任务。"]
        return ProviderResult(output=output, input_tokens=10, output_tokens=20)


class LiveCheckTests(unittest.IsolatedAsyncioTestCase):
    async def test_interpretation_is_recorded_separately_from_adopted_facts(self):
        provider = SyntheticProvider()
        async def interpret(context):
            return ProviderResult(interpretation=IncidentInterpretation(
                case_id="1", snapshot_hash="a"*64, simulation=True, requires_human_review=True,
                interpretation_summary="模拟：孤立观测不能替代人工回看。", priority="HUMAN_REVIEW",
                evidence_explanations=[dict(evidence_id="3", explanation="应回看候选片段及周边画面。")],
                uncertainties=["现场状态未知。"], recommended_actions=["模拟：由人工回看冻结证据。"], safety_notes=[]))
        provider.generate_structured = interpret
        result = await compare("missing_location", provider)
        self.assertTrue(result["passed"])
        self.assertEqual(result["model_validation"], "ACCEPTED")
        self.assertEqual(result["validation_result"]["status"], "ACCEPTED")
        self.assertIsNone(result["model_report_before_grounding"])
        self.assertIsNotNone(result["model_interpretation_before_grounding"])
        self.assertEqual(result["rules_report"]["core_facts"], result["adopted_report"]["core_facts"])

    async def test_rejected_model_remains_visible_but_not_adopted(self):
        provider = SyntheticProvider()
        async def invalid(context):
            output = baseline(context)
            output.location_summary = "定位缺失，无法解释位置。"
            return ProviderResult(output=output)
        provider.generate_structured = invalid
        result = await compare("missing_location", provider)
        self.assertFalse(result["passed"])
        self.assertEqual(result["metrics"]["error_message"], "LLM_REPORT_INVALID")
        self.assertEqual(result["model_validation"], "REJECTED")
        self.assertIsNotNone(result["model_report_before_grounding"]["location_summary"])
        self.assertIsNone(result["adopted_report"]["location_summary"])

    async def test_valid_reports_and_missing_status_are_distinct_from_degradation(self):
        for scenario, status in (("complete", "COMPLETED"), ("missing_location", "PARTIAL_COMPLETED"),
                                 ("missing_waypoints", "PARTIAL_COMPLETED")):
            with self.subTest(scenario=scenario):
                result = await compare(scenario, SyntheticProvider())
                self.assertTrue(result["passed"])
                self.assertEqual(result["metrics"]["status"], status)
                self.assertEqual(result["model_validation"], "ACCEPTED")
                self.assertEqual(result["model_report_before_grounding"], result["adopted_report"])

    async def test_no_evidence_skips_model(self):
        result = await compare("no_evidence", SyntheticProvider())
        self.assertTrue(result["passed"])
        self.assertEqual(result["model_calls"], 0)
        self.assertEqual(result["model_validation"], "NOT_CALLED")
        self.assertIsNone(result["model_report_before_grounding"])

    async def test_provider_failure_has_no_model_report_or_raw_error(self):
        provider = SyntheticProvider()
        async def unavailable(context):
            raise RuntimeError("test-private-secret")
        provider.generate_structured = unavailable
        result = await compare("missing_location", provider)
        self.assertFalse(result["passed"])
        self.assertEqual(result["model_validation"], "NO_MODEL_OUTPUT")
        self.assertIsNone(result["model_report_before_grounding"])
        self.assertIsNotNone(result["adopted_report"])
        self.assertNotIn("test-private-secret", serialize_report(result))

    def test_report_redacts_configured_secrets(self):
        with patch.dict("os.environ", {"DEEPSEEK_API_KEY": "test-secret", "FIRE_AGENT_INTERNAL_TOKEN": "internal-secret"}):
            encoded = serialize_report({"text": "test-secret internal-secret"})
        self.assertNotIn("test-secret", encoded)
        self.assertNotIn("internal-secret", encoded)


if __name__ == "__main__":
    unittest.main()
