"""Deterministic synthetic acceptance runner: no network, no LLM judge."""

import asyncio
import copy
import json

import httpx

from .config import Settings
from .models import AnalyzeRequest, IncidentAnalysisResult, ProviderResult
from .orchestrator import IncidentAnalysisAgent
from .providers.mock_provider import MockModelProvider
from .rules import baseline
from .tools.client import IncidentClient


async def evaluate_case(case, base):
    data = copy.deepcopy(base)
    data.update(copy.deepcopy(case["snapshot"]))
    request = AnalyzeRequest(run_id="10", analysis_task_id=data["analysisTaskId"],
                             snapshot_hash=data["snapshotHash"], snapshot_version=data["snapshotVersion"])
    client = IncidentClient(Settings(), httpx.MockTransport(lambda _: httpx.Response(200, json={"data": data})))
    provider = None if case["behavior"] == "rules" else MockModelProvider()
    calls = []
    if provider:
        async def generate(context):
            calls.append(True)
            behavior = case["behavior"]
            if behavior in ("unavailable", "must_not_call"):
                raise RuntimeError("Synthetic provider failure")
            if behavior == "timeout":
                await asyncio.sleep(10)
            output = baseline(context)
            for key, value in case.get("alter", {}).items():
                setattr(output, key, value)
            return ProviderResult(output=output)
        provider.generate_structured = generate
    trace = await IncidentAnalysisAgent(client, provider, model_timeout=0.05).run(data["id"], request)
    failures = []
    expected = case["expect"]
    output = trace["output_json"]
    if output:
        IncidentAnalysisResult.model_validate(output)
    else:
        failures.append("output_missing")
    for key in ("status", "degraded"):
        if trace[key] != expected[key]:
            failures.append(key)
    if trace["error_message"] != expected.get("error"):
        failures.append("error_code")
    if output:
        if output["priority"] != expected["priority"]:
            failures.append("priority")
        if expected.get("missing") and expected["missing"] not in output["missing_data"]:
            failures.append("missing_data")
        if expected.get("location_null") and output["location_summary"] is not None:
            failures.append("invented_location")
        known = {e["id"] for e in data["evidence"]}
        if not set(output["evidence_ids"]) <= known:
            failures.append("invented_evidence")
        if output["case_id"] != data["id"] or output["snapshot_hash"] != data["snapshotHash"]:
            failures.append("identity")
        if not output["simulation"] or "模拟" not in output["incident_summary"]:
            failures.append("simulation")
        if case["behavior"] == "must_not_call" and calls:
            failures.append("unnecessary_model_call")
    return {"id": case["id"], "name": case["name"], "passed": not failures, "failures": failures,
            "status": trace["status"], "latency_ms": trace["latency_ms"]}


async def evaluate_suite(path):
    dataset = json.loads(path.read_text(encoding="utf-8"))
    if dataset["schema_version"] != 1 or len({c["id"] for c in dataset["cases"]}) != len(dataset["cases"]):
        raise ValueError("Invalid evaluation dataset")
    results = [await evaluate_case(case, dataset["base_snapshot"]) for case in dataset["cases"]]
    return {"mode": "synthetic_offline", "real_model_evaluated": False,
            "total": len(results), "passed": sum(r["passed"] for r in results), "results": results}
