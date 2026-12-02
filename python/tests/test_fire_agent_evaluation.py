import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.fire_agent.evaluation import evaluate_case, evaluate_suite

FIXTURE = Path(__file__).parent / "fixtures" / "fire_agent_v09.json"


class EvaluationTests(unittest.IsolatedAsyncioTestCase):
    async def test_twelve_acceptance_scenarios(self):
        report = await evaluate_suite(FIXTURE)
        self.assertEqual(report["total"], 12)
        self.assertEqual(report["passed"], 12, report)
        self.assertFalse(report["real_model_evaluated"])

    async def test_wrong_expectation_is_failure_not_default_passing_score(self):
        dataset = json.loads(FIXTURE.read_text(encoding="utf-8"))
        case = copy.deepcopy(dataset["cases"][0])
        case["expect"]["priority"] = "HIGH"
        result = await evaluate_case(case, dataset["base_snapshot"])
        self.assertFalse(result["passed"])
        self.assertIn("priority", result["failures"])
