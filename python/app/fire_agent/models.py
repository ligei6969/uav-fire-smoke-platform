"""Versioned, strictly validated analysis contracts."""

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from typing_extensions import Annotated

Identifier = Annotated[str, StringConstraints(pattern=r"^[1-9][0-9]{0,19}$")]
SnapshotHash = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class EvidenceCitation(Contract):
    evidence_id: Identifier
    timestamp: float = Field(ge=0, allow_inf_nan=False)
    detection_confidence: float = Field(ge=0, le=1, allow_inf_nan=False)
    claim: str = Field(min_length=1, max_length=500)


class IncidentAnalysisResult(Contract):
    case_id: Identifier
    snapshot_hash: SnapshotHash
    incident_summary: str = Field(min_length=1, max_length=2000)
    suspected_fire_assessment: str = Field(min_length=1, max_length=2000)
    priority: Literal["LOW", "MEDIUM", "HIGH", "HUMAN_REVIEW"]
    evidence_ids: list[Identifier] = Field(max_length=50)
    evidence_reasoning: list[str] = Field(max_length=50)
    location_summary: Optional[str] = Field(description=(
        "仅在输入 location.geolocated=true 时解释已有定位；其余情况必须为 JSON null。"
        "定位缺失说明写入 uncertainties，缺失代码写入 missing_data，不在本字段填写说明或空字符串。"))
    uncertainties: list[str] = Field(max_length=30)
    missing_data: list[str] = Field(max_length=30)
    recommended_actions: list[str] = Field(max_length=30)
    safety_notes: list[str] = Field(max_length=30)
    simulation: bool
    fact_version: Optional[str] = None
    core_facts: Optional[dict] = None
    assessment: Literal["候选烟雾事件", "未提供烟雾证据"] = "候选烟雾事件"
    evidence_strength: Literal["INSUFFICIENT", "WEAK", "MODERATE", "STRONG"] = "INSUFFICIENT"
    requires_human_review: bool = True
    citations: list[EvidenceCitation] = Field(default_factory=list, max_length=50)


class AgentError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class ErrorResponse(Contract):
    code: str
    message: str


class AnalyzeRequest(Contract):
    run_id: Identifier
    snapshot_hash: SnapshotHash
    analysis_task_id: Identifier
    snapshot_version: int = Field(ge=1)


class EvidenceExplanation(Contract):
    evidence_id: Identifier
    explanation: str = Field(min_length=1, max_length=500)


class IncidentInterpretation(Contract):
    case_id: Identifier
    snapshot_hash: SnapshotHash
    interpretation_summary: str = Field(min_length=1, max_length=1000)
    priority: Literal["LOW", "MEDIUM", "HIGH", "HUMAN_REVIEW"]
    evidence_explanations: list[EvidenceExplanation] = Field(min_length=1, max_length=12)
    uncertainties: list[str] = Field(max_length=12)
    recommended_actions: list[str] = Field(min_length=1, max_length=12)
    safety_notes: list[str] = Field(max_length=12)
    simulation: bool
    requires_human_review: Literal[True]


class ProviderResult(Contract):
    output: Optional[IncidentAnalysisResult] = None
    interpretation: Optional[IncidentInterpretation] = None
    input_tokens: Optional[int] = Field(default=None, ge=0)
    output_tokens: Optional[int] = Field(default=None, ge=0)

    @model_validator(mode="after")
    def exactly_one_output_contract(self):
        if (self.output is None) == (self.interpretation is None):
            raise ValueError("Provider must return exactly one output contract")
        return self
