"""Bounded HTTP reads of a single frozen incident through Spring Boot."""

import json
from typing import Optional

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.evidence_contract import EvidenceProvenance

from ..config import Settings
from ..models import AgentError, Identifier, SnapshotHash


class Evidence(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)
    id: Identifier
    frameId: Optional[int] = Field(default=None, ge=0)
    videoTimeSec: float = Field(ge=0, allow_inf_nan=False)
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False)
    firstDetection: bool = False
    maxConfidenceDetection: bool = False
    lastDetection: bool = False
    detectionBox: Optional[dict] = None
    videoEvidenceUrl: Optional[str] = None


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)
    id: Identifier
    analysisTaskId: Identifier
    snapshotHash: SnapshotHash
    snapshotVersion: int = Field(ge=1)
    status: str
    simulation: bool
    smokeDetected: Optional[bool] = None
    videoId: Optional[Identifier] = None
    fps: Optional[float] = Field(default=None, gt=0, allow_inf_nan=False)
    frameCount: Optional[int] = Field(default=None, ge=0)
    durationSec: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    positiveFrameCount: Optional[int] = Field(default=None, ge=0)
    positiveFrameRatio: Optional[float] = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    firstDetectionSec: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    lastDetectionSec: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    maxConfidence: Optional[float] = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    meanConfidence: Optional[float] = Field(default=None, ge=0, le=1, allow_inf_nan=False)
    missingDataCodes: list[str]
    evidence: list[Evidence]
    location: Optional[dict] = None
    waypoints: list[dict]
    evidenceProvenance: Optional[EvidenceProvenance] = None

    @model_validator(mode="after")
    def provenance_matches_summary(self):
        if self.evidenceProvenance:
            self.evidenceProvenance.validate_totals(self.frameCount, self.positiveFrameCount)
        return self


class IncidentClient:
    def __init__(self, settings: Settings, transport=None):
        self.settings = settings
        self.transport = transport

    async def read(self, case_id: str, snapshot_hash: str,
                   analysis_task_id: str, snapshot_version: int) -> Snapshot:
        # Validate before URL interpolation, including direct non-tool callers.
        from ..models import AnalyzeRequest
        try:
            AnalyzeRequest(run_id=case_id, snapshot_hash=snapshot_hash,
                           analysis_task_id=analysis_task_id, snapshot_version=snapshot_version)
        except ValidationError as exc:
            raise AgentError("TOOL_RESULT_INVALID", "Invalid snapshot identity") from exc
        url = f"{self.settings.spring_url}/api/fire-incidents/{case_id}"
        try:
            async with httpx.AsyncClient(timeout=self.settings.request_timeout,
                                         transport=self.transport, follow_redirects=False,
                                         trust_env=False) as client:
                async with client.stream("GET", url) as response:
                    if response.status_code == 404:
                        raise AgentError("INCIDENT_NOT_FOUND", "Incident does not exist")
                    if response.status_code != 200:
                        raise AgentError("TOOL_RESULT_INVALID", "Incident API returned an error")
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > self.settings.max_response_bytes:
                            raise AgentError("TOOL_RESULT_INVALID", "Incident exceeds response budget")
            value = json.loads(body)
            snapshot = Snapshot.model_validate(value["data"])
        except httpx.TimeoutException as exc:
            raise AgentError("TOOL_TIMEOUT", "Incident read timed out") from exc
        except httpx.HTTPError as exc:
            raise AgentError("TOOL_RESULT_INVALID", "Incident API is unavailable") from exc
        except (ValueError, TypeError, KeyError) as exc:
            raise AgentError("TOOL_RESULT_INVALID", "Invalid incident response") from exc
        if (snapshot.id, snapshot.snapshotHash, snapshot.analysisTaskId, snapshot.snapshotVersion) != (
                case_id, snapshot_hash, analysis_task_id, snapshot_version):
            raise AgentError("SNAPSHOT_HASH_MISMATCH", "Frozen snapshot identity mismatch")
        if snapshot.status not in ("READY", "INCOMPLETE"):
            raise AgentError("INCIDENT_NOT_FROZEN", "Incident is not frozen")
        ids = [item.id for item in snapshot.evidence]
        if len(set(ids)) != len(ids):
            raise AgentError("TOOL_RESULT_INVALID", "Duplicate evidence identity")
        return snapshot
