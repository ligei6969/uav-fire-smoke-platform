"""Shared provenance contract for inference summaries and frozen incident readers."""

import math
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class InferenceMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    implementationVersion: str = Field(min_length=1, max_length=100)
    weightsSha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    detectorVersion: str = Field(min_length=1, max_length=100)
    pythonVersion: str = Field(min_length=1, max_length=100)
    torchVersion: str = Field(min_length=1, max_length=100)
    openCvVersion: str = Field(min_length=1, max_length=100)
    requestedDevice: str = Field(min_length=1, max_length=100)
    actualDevice: str = Field(min_length=1, max_length=100)
    confidenceThreshold: float = Field(ge=0, le=1, allow_inf_nan=False)
    detectorClasses: list[str] = Field(min_length=1, max_length=256)
    timingsMs: dict[str, float] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def valid_timings(self):
        if any(not math.isfinite(value) or value < 0 for value in self.timingsMs.values()):
            raise ValueError("Timings must be finite non-negative milliseconds")
        return self


class EvidenceProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    schemaVersion: Literal[1]
    filterVersion: str = Field(min_length=1, max_length=100)
    rawDetectionFrameCount: int = Field(ge=0)
    acceptedEvidenceFrameCount: int = Field(ge=0)
    suppressedDetectionFrameCount: int = Field(ge=0)
    noRawDetectionFrameCount: int = Field(ge=0)
    confidenceBasis: Literal["ACCEPTED_ALL_BOXES"]
    inference: Optional[InferenceMetadata] = None

    @model_validator(mode="after")
    def counts_are_consistent(self):
        if self.rawDetectionFrameCount != self.acceptedEvidenceFrameCount + self.suppressedDetectionFrameCount:
            raise ValueError("Raw frames must equal accepted plus suppressed frames")
        return self

    def validate_totals(self, frame_count, positive_frame_count):
        if (frame_count != self.rawDetectionFrameCount + self.noRawDetectionFrameCount
                or positive_frame_count != self.acceptedEvidenceFrameCount):
            raise ValueError("Provenance counts do not match the summary")
