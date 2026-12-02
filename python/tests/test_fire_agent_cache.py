import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.fire_agent.cache import AnalysisCacheKey, AnalysisResultCache
from app.fire_agent.config import Settings
from app.fire_agent.models import AgentError, AnalyzeRequest
from app.fire_agent.orchestrator import IncidentAnalysisAgent
from app.fire_agent.providers.mock_provider import MockModelProvider
from app.fire_agent.tools.client import Snapshot
from test_fire_agent_tools import snapshot_data


class CacheTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.client = AsyncMock()
        self.client.read.return_value = Snapshot.model_validate(snapshot_data())
        self.provider = MockModelProvider()
        self.provider.generate_structured = AsyncMock(wraps=self.provider.generate_structured)
        self.cache = AnalysisResultCache()
        self.agent = IncidentAnalysisAgent(self.client, self.provider, cache=self.cache)
        self.request = AnalyzeRequest(run_id="10", snapshot_hash="a" * 64,
                                      analysis_task_id="456", snapshot_version=1)

    async def run_agent(self, run_id="10"):
        return await self.agent.run("123", self.request.model_copy(update={"run_id": run_id}))

    async def test_hit_skips_model_but_preserves_new_run_and_tool_audit(self):
        first = await self.run_agent()
        second = await self.run_agent("11")
        self.assertFalse(first["cache_hit"])
        self.assertTrue(second["cache_hit"])
        self.assertEqual(second["run_id"], "11")
        self.assertEqual(second["cache_source_run_id"], "10")
        self.assertEqual(second["input_tokens"], 0)
        self.assertEqual(len(second["tool_calls"]), 6)
        self.assertEqual(self.client.read.await_count, 2)
        self.provider.generate_structured.assert_awaited_once()

    async def test_snapshot_failure_cannot_read_cache(self):
        await self.run_agent()
        self.client.read.side_effect = AgentError("SNAPSHOT_HASH_MISMATCH", "changed")
        result = await self.run_agent("11")
        self.assertEqual(result["status"], "FAILED")
        self.assertFalse(result["cache_hit"])
        self.provider.generate_structured.assert_awaited_once()

    async def test_failed_model_not_cached(self):
        self.provider.generate_structured.side_effect = RuntimeError("unavailable")
        await self.run_agent()
        second = await self.run_agent("11")
        self.assertFalse(second["cache_hit"])
        self.assertEqual(self.provider.generate_structured.await_count, 2)

    async def test_all_identity_fields_isolate_entries(self):
        await self.run_agent()
        key = next(iter(self.cache.entries))
        for field in key.__dataclass_fields__:
            changed = 99 if field == "snapshot_version" else "different"
            with self.subTest(field=field):
                self.assertIsNone(self.cache.get(replace(key, **{field: changed})))

    async def test_mutation_cannot_poison_cached_report(self):
        first = await self.run_agent()
        first["output_json"]["safety_notes"].append("corrupt")
        second = await self.run_agent("11")
        self.assertNotIn("corrupt", second["output_json"]["safety_notes"])

    async def test_ttl_expiration_and_zero_disable(self):
        now = [0.0]
        self.agent.cache = AnalysisResultCache(ttl=10, clock=lambda: now[0])
        await self.run_agent()
        now[0] = 11
        self.assertFalse((await self.run_agent("11"))["cache_hit"])
        self.agent.cache = AnalysisResultCache(ttl=0)
        await self.run_agent("12")
        self.assertFalse((await self.run_agent("13"))["cache_hit"])

    async def test_lru_and_byte_bounds(self):
        await self.run_agent()
        key = next(iter(self.cache.entries))
        output, _ = self.cache.get(key)
        cache = AnalysisResultCache(max_entries=2)
        cache.put(key, output, "10")
        cache.put(replace(key, model="two"), output, "11")
        cache.get(key)
        cache.put(replace(key, model="three"), output, "12")
        self.assertIsNone(cache.get(replace(key, model="two")))
        self.assertIsNotNone(cache.get(key))
        tiny = AnalysisResultCache(max_bytes=1)
        tiny.put(key, output, "10")
        self.assertEqual(tiny.size, 0)

    async def test_model_change_invalidates_cache(self):
        await self.run_agent()
        self.provider.model = "new-model"
        self.assertFalse((await self.run_agent("11"))["cache_hit"])

    def test_invalid_ttl_is_rejected(self):
        for value in (-1, float("nan"), float("inf")):
            with self.assertRaises(ValueError):
                Settings(cache_ttl=value)


if __name__ == "__main__":
    unittest.main()
