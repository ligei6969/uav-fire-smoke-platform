"""Opt-in model comparison; synthetic by default, explicit frozen-event export only."""

import asyncio
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.fire_agent.models import AnalyzeRequest
from app.fire_agent.orchestrator import IncidentAnalysisAgent
from app.fire_agent.providers.anthropic_provider import AnthropicProvider
from app.fire_agent.tools.client import Snapshot, IncidentClient
from app.fire_agent.config import Settings
from app.fire_agent.rules import baseline


class StatusTransport(httpx.AsyncHTTPTransport):
    """Record only status codes, never headers or response bodies."""

    def __init__(self):
        super().__init__()
        self.status_codes = []

    async def handle_async_request(self, request):
        response = await super().handle_async_request(request)
        self.status_codes.append(response.status_code)
        return response


class RecordingProvider:
    """Capture structured output before business validation, never headers or credentials."""

    def __init__(self, provider):
        self.provider = provider
        self.name, self.model = provider.name, provider.model
        self.output = None
        self.interpretation = None
        self.calls = 0

    async def generate_structured(self, context):
        self.calls += 1
        result = await self.provider.generate_structured(context)
        self.output = result.output.model_dump() if result.output is not None else None
        self.interpretation = result.interpretation.model_dump() if result.interpretation is not None else None
        return result


def synthetic_snapshot(scenario):
    data = dict(
        id="1", analysisTaskId="2", snapshotHash="a" * 64, snapshotVersion=1,
        status="INCOMPLETE", simulation=True, smokeDetected=True,
        fps=10.0, frameCount=600, positiveFrameCount=2, positiveFrameRatio=2/600,
        firstDetectionSec=1.0, lastDetectionSec=5.0, maxConfidence=0.91, meanConfidence=0.88,
        missingDataCodes=["TARGET_LOCATION_MISSING", "WAYPOINTS_MISSING"],
        evidence=[dict(id="3", frameId=10, videoTimeSec=1.0, confidence=0.85, firstDetection=True),
                  dict(id="4", frameId=50, videoTimeSec=5.0, confidence=0.91, lastDetection=True)],
        location=None, waypoints=[])
    if scenario in ("complete", "missing_waypoints"):
        # Deliberately invented coordinates, unrelated to any local event or UAV.
        data.update(status="READY", missingDataCodes=[], location=dict(
            geolocated=True, simulation=True, telemetrySequence=1,
            droneLatitude=0.0, droneLongitude=0.0, droneAltitudeM=100.0,
            targetLatitude=0.001, targetLongitude=0.001,
            horizontalDistanceM=157.0, referenceErrorM=20.0),
            waypoints=[dict(id="6", label="模拟复查草案", latitude=0.002,
                            longitude=0.001, altitudeM=100.0, simulation=True)])
    if scenario == "missing_waypoints":
        data.update(status="INCOMPLETE", missingDataCodes=["WAYPOINTS_MISSING"], waypoints=[])
    if scenario == "no_evidence":
        data.update(smokeDetected=False, evidence=[], positiveFrameCount=0, positiveFrameRatio=0.0,
                    firstDetectionSec=None, lastDetectionSec=None, maxConfidence=None, meanConfidence=None)
    return Snapshot.model_validate(data)


async def compare(scenario, provider, client=None, request=None, case_id="1"):
    synthetic_only = client is None
    if synthetic_only:
        client = AsyncMock()
        client.read.return_value = synthetic_snapshot(scenario)
    request = request or AnalyzeRequest(run_id="5", analysis_task_id="2", snapshot_hash="a" * 64, snapshot_version=1)
    recording = RecordingProvider(provider)
    agent = IncidentAnalysisAgent(client, recording, model_timeout=45)
    result = await agent.run(case_id, request)
    metrics = {key: result[key] for key in (
        "status", "degraded", "model_provider", "model_name", "error_message",
        "latency_ms", "input_tokens", "output_tokens", "prompt_version", "agent_version")}
    rules = baseline(result["input_json"]).model_dump() if result["input_json"] else None
    expected_status = "PARTIAL_COMPLETED" if rules and rules["missing_data"] else "COMPLETED"
    return dict(scenario=scenario, synthetic_only=synthetic_only, metrics=metrics,
                identity=dict(case_id=case_id, **request.model_dump()),
                audit_persistence="local_diagnostic_only_not_business_run",
                tool_call_count=len(result["tool_calls"]),
                fact_snapshot=result["input_json"]["summary"].get("fact_snapshot") if result["input_json"] else None,
                model_calls=recording.calls,
                model_validation="NOT_CALLED" if not recording.calls else
                    "NO_MODEL_OUTPUT" if recording.output is None and recording.interpretation is None else
                    "REJECTED" if result["degraded"] or not result["output_json"] else "ACCEPTED",
                rules_report=rules,
                model_report_before_grounding=recording.output,
                model_interpretation_before_grounding=recording.interpretation,
                validation_result=result["validation_result"],
                adopted_report=result["output_json"],
                expected_status=expected_status,
                passed=bool(result["status"] == expected_status and result["output_json"] and not result["degraded"] and
                            (scenario == "no_evidence" or recording.calls == 1)))


def serialize_report(report):
    encoded = json.dumps(report, ensure_ascii=False, indent=2)
    for name in ("DEEPSEEK_API_KEY", "FIRE_AGENT_INTERNAL_TOKEN"):
        secret = os.getenv(name)
        if secret:
            encoded = encoded.replace(secret, "[REDACTED]")
    return encoded


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=("missing_location", "complete", "missing_waypoints", "no_evidence", "all"),
                        default="missing_location")
    parser.add_argument("--output", type=Path, help="Optional local redacted comparison report")
    parser.add_argument("--case-id")
    parser.add_argument("--analysis-task-id")
    parser.add_argument("--snapshot-hash")
    parser.add_argument("--snapshot-version", type=int, default=1)
    parser.add_argument("--allow-event-export", action="store_true", help="Requires prior user authorization for event summary export")
    args = parser.parse_args()
    if args.case_id and (not args.allow_event_export or not args.analysis_task_id or not args.snapshot_hash):
        parser.error("Real event comparison requires explicit export permission and frozen identity")
    if not args.case_id and (args.allow_event_export or args.analysis_task_id or args.snapshot_hash):
        parser.error("Event export arguments require --case-id")
    scenarios = ("missing_location", "complete", "missing_waypoints", "no_evidence") if args.scenario == "all" else (args.scenario,)
    if args.case_id:
        scenarios = ("frozen_event",)
    results = []
    for scenario in scenarios:
        transport = StatusTransport()
        if args.case_id:
            request = AnalyzeRequest(run_id=str(int(datetime.now(timezone.utc).timestamp() * 1_000_000)),
                analysis_task_id=args.analysis_task_id, snapshot_hash=args.snapshot_hash, snapshot_version=args.snapshot_version)
            result = await compare(scenario, AnthropicProvider(transport=transport), IncidentClient(Settings.from_env()), request, args.case_id)
        else:
            result = await compare(scenario, AnthropicProvider(transport=transport))
        result["http_status_codes"] = transport.status_codes
        await transport.aclose()
        results.append(result)
        # Authentication failure cannot improve on another synthetic case.
        if any(code in (401, 403) for code in transport.status_codes):
            break
    report = dict(tested_at=datetime.now(timezone.utc).isoformat(), synthetic_only=not bool(args.case_id),
                  total=len(results), planned_total=len(scenarios),
                  passed=sum(result["passed"] for result in results), results=results)
    encoded = serialize_report(report)
    print(encoded)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded + "\n", encoding="utf-8")
    return 0 if all(result["passed"] for result in results) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(asyncio.run(main()))
