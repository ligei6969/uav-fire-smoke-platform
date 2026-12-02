"""Allowlisted tools, deterministic summaries, and auditable invocations."""

import copy
import time
from datetime import datetime, timezone
from typing import Optional

from pydantic import Field, ValidationError

from ..models import AgentError, Contract, Identifier
from .client import Snapshot
from ..facts import build_fact_snapshot

ALL_TOOLS = frozenset({"get_incident_summary", "get_detection_evidence",
                       "get_detection_timeline", "get_target_geolocation",
                       "get_telemetry_snapshot", "get_recheck_waypoints"})


class ToolArguments(Contract):
    case_id: Identifier
    evidence_ids: Optional[list[Identifier]] = Field(default=None, max_length=50)


class ToolSession:
    def __init__(self, snapshot: Snapshot, allowed=ALL_TOOLS, max_calls: int = 8):
        self.snapshot = snapshot.model_copy(deep=True)
        self.allowed = frozenset(allowed) & ALL_TOOLS
        self.max_calls = max_calls
        self.calls = []
        self.facts = build_fact_snapshot(self.snapshot)

    def call(self, name: str, arguments: dict):
        started = time.monotonic()
        record = dict(tool_name=name if name in ALL_TOOLS else "unknown",
                      arguments_json={}, result_json=None, status="FAILED", error_message=None,
                      created_at=datetime.now(timezone.utc).isoformat())
        try:
            if len(self.calls) >= self.max_calls:
                raise AgentError("RUN_BUDGET_EXCEEDED", "Tool budget exhausted")
            if name not in self.allowed:
                raise AgentError("TOOL_NOT_ALLOWED", "Tool is not allowed")
            try:
                params = ToolArguments.model_validate(arguments)
            except ValidationError as exc:
                raise AgentError("TOOL_RESULT_INVALID", "Invalid tool arguments") from exc
            record["arguments_json"] = params.model_dump()
            if params.case_id != self.snapshot.id:
                raise AgentError("TOOL_NOT_ALLOWED", "Cross-incident access is forbidden")
            if name != "get_detection_evidence" and params.evidence_ids is not None:
                raise AgentError("TOOL_RESULT_INVALID", "Evidence filter is not supported here")
            result = self._execute(name, params)
            record.update(status="SUCCESS", result_json=copy.deepcopy(result))
            return result
        except AgentError as exc:
            record["error_message"] = exc.code
            raise
        finally:
            record["latency_ms"] = int((time.monotonic() - started) * 1000)
            # Bound diagnostics even when an adversarial caller ignores budget errors.
            if len(self.calls) <= self.max_calls:
                self.calls.append(record)

    def _execute(self, name, params):
        snap = self.snapshot
        if name == "get_incident_summary":
            return dict(case_id=snap.id, analysis_task_id=snap.analysisTaskId,
                        snapshot_hash=snap.snapshotHash, snapshot_version=snap.snapshotVersion,
                        status=snap.status, simulation=snap.simulation,
                        smoke_detected=snap.smokeDetected, missing_data=snap.missingDataCodes[:],
                        evidence_count=len(snap.evidence), fact_snapshot=copy.deepcopy(self.facts))
        if name == "get_detection_evidence":
            by_id = {e.id: e for e in snap.evidence}
            if params.evidence_ids is not None:
                if not set(params.evidence_ids) <= set(by_id):
                    raise AgentError("EVIDENCE_NOT_FOUND", "Evidence is not in this snapshot")
                selected = [by_id[eid] for eid in params.evidence_ids]
            else:
                ordered = sorted(snap.evidence, key=lambda e: e.videoTimeSec)
                important = [e for e in ordered if e.firstDetection or e.maxConfidenceDetection or e.lastDetection]
                sampled = ordered[::max(1, (len(ordered) + 39) // 40)]
                selected = list({e.id: e for e in important + sampled + ordered}.values())[:50]
            return [e.model_dump() for e in selected]
        if name == "get_detection_timeline":
            stats = self.facts["detection_statistics"]
            selected = self._execute("get_detection_evidence", ToolArguments(case_id=snap.id))
            return dict(count=stats["positive_frames"], first_sec=stats["first_detection_time"],
                        last_sec=stats["last_detection_time"], span_sec=stats["duration"],
                        max_confidence=stats["max_confidence"], mean_confidence=stats["mean_confidence"],
                        samples=[dict(id=e["id"], time_sec=e["videoTimeSec"], confidence=e["confidence"])
                                 for e in selected])
        if name == "get_target_geolocation":
            return copy.deepcopy(snap.location)
        if name == "get_telemetry_snapshot":
            if not snap.location:
                return None
            fields = ("telemetrySequence", "telemetryTimestamp", "droneLatitude", "droneLongitude",
                      "droneAltitudeM", "headingDeg", "gimbalPitchDeg", "speedMps", "simulation")
            return {key: copy.deepcopy(snap.location.get(key)) for key in fields}
        if name == "get_recheck_waypoints":
            return copy.deepcopy(snap.waypoints)
        raise AgentError("TOOL_NOT_ALLOWED", "Unknown tool")
