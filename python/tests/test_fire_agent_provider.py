import json
import sys
import unittest
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.fire_agent.models import AgentError
from app.fire_agent.providers.anthropic_provider import AnthropicProvider, AnthropicSettings
from support.anthropic_fixture import _message_from_turn


def valid_interpretation():
    return dict(case_id="1", snapshot_hash="a"*64, simulation=True, requires_human_review=True,
                interpretation_summary="模拟：候选观测需要结合原视频人工复核。",
                priority="HUMAN_REVIEW", evidence_explanations=[dict(
                    evidence_id="10", explanation="所列观测只能支持候选复核，不能单独判断现场情况。")],
                uncertainties=["现场情况尚未核实。"],
                recommended_actions=["模拟：由人工回看引用片段，必要时补采观察。"], safety_notes=[])


def response_body():
    return _message_from_turn(
        {"tools": [{"name": "submit_incident_analysis", "input": valid_interpretation()}],
         "usage": {"input_tokens": 123, "output_tokens": 45}}, "deepseek-flash", 0)


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    def provider(self, handler, **kwargs):
        config = AnthropicSettings(api_key="unit-test-secret", allow_remote=True, **kwargs)
        return AnthropicProvider(config, httpx.MockTransport(handler))

    async def test_anthropic_protocol_and_real_usage_fields(self):
        def handler(request):
            self.assertEqual(str(request.url), "https://api.deepseek.com/anthropic/v1/messages")
            self.assertEqual(request.headers["x-api-key"], "unit-test-secret")
            payload = json.loads(request.content)
            self.assertEqual(payload["model"], "deepseek-flash")
            self.assertEqual(payload["tool_choice"]["name"], "submit_incident_analysis")
            self.assertNotIn("/videos/", payload["messages"][0]["content"])
            return httpx.Response(200, json=response_body())
        result = await self.provider(handler).generate_structured({"evidence": [{"videoEvidenceUrl": "/videos/1"}]})
        self.assertEqual(result.input_tokens, 123)
        self.assertEqual(result.output_tokens, 45)

    async def test_disabled_remote_makes_no_request(self):
        def handler(request):
            self.fail("network must not be called")
        provider = AnthropicProvider(AnthropicSettings(), httpx.MockTransport(handler))
        with self.assertRaises(AgentError):
            await provider.generate_structured({})

    async def test_model_schema_has_no_location_or_backend_fact_fields(self):
        for location in (None, {"geolocated": False}, {"geolocated": True}):
            def handler(request):
                payload = json.loads(request.content)
                fields = payload["tools"][0]["input_schema"]["properties"]
                for field in ("location_summary", "core_facts", "missing_data", "evidence_strength"):
                    self.assertNotIn(field, fields)
                return httpx.Response(200, json=response_body())
            with self.subTest(location=location):
                await self.provider(handler).generate_structured({"location": location})

    async def test_auth_failures_not_retried_or_echoed(self):
        calls = []
        def handler(request):
            calls.append(request)
            return httpx.Response(401, text="unit-test-secret")
        with self.assertRaises(AgentError) as err:
            await self.provider(handler).generate_structured({})
        self.assertEqual(len(calls), 1)
        self.assertNotIn("unit-test-secret", str(err.exception))

    async def test_missing_data_is_input_only_and_remains_backend_owned(self):
        for context, expected in (
            ({"summary": {"missing_data": []}, "evidence": [{"id": "1"}],
              "location": {"geolocated": True}, "waypoints": [{"id": "2"}]}, []),
            ({"summary": {"missing_data": ["SOURCE_MISSING"]}, "evidence": [{"id": "1"}],
              "location": {"geolocated": True}, "waypoints": []}, ["SOURCE_MISSING", "WAYPOINTS_MISSING"]),
        ):
            def handler(request):
                payload = json.loads(request.content)
                self.assertNotIn("missing_data", payload["tools"][0]["input_schema"]["properties"])
                wire = json.loads(payload["messages"][0]["content"])
                self.assertEqual(wire["summary"]["missing_data"], context["summary"]["missing_data"])
                return httpx.Response(200, json=response_body())
            with self.subTest(expected=expected):
                await self.provider(handler).generate_structured(context)

    async def test_rate_limit_retry_is_bounded(self):
        calls = []
        def handler(request):
            calls.append(request)
            return httpx.Response(429)
        with self.assertRaises(AgentError):
            await self.provider(handler).generate_structured({})
        self.assertEqual(len(calls), 2)

    async def test_truncation_unknown_tool_and_invalid_output_rejected(self):
        for variant in ("truncated", "tool", "contract"):
            body = response_body()
            if variant == "truncated":
                body["stop_reason"] = "max_tokens"
            elif variant == "tool":
                body["content"][0]["name"] = "dispatch"
            else:
                body["content"][0]["input"] = {"bad": True}
            with self.subTest(variant=variant), self.assertRaises(AgentError):
                await self.provider(lambda r: httpx.Response(200, json=body)).generate_structured({})

    async def test_payload_size_and_timeout(self):
        with self.assertRaises(AgentError):
            await self.provider(lambda r: self.fail("oversize request sent"), max_input_chars=1024).generate_structured({"x": "a" * 2048})
        def handler(request):
            raise httpx.ReadTimeout("timeout")
        with self.assertRaises(AgentError) as err:
            await self.provider(handler, retries=0).generate_structured({})
        self.assertEqual(err.exception.code, "MODEL_TIMEOUT")

    async def test_secrets_not_in_settings_repr(self):
        self.assertNotIn("unit-test-secret", repr(AnthropicSettings(api_key="unit-test-secret")))


if __name__ == "__main__":
    unittest.main()
