from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


MemoryCategory = Literal["preference", "constraint", "goal", "stack", "budget"]
MemoryStatus = Literal["active", "superseded"]
ToolStatus = Literal["PASS", "REPAIRED", "BLOCKED", "FAILED"]
ContractName = Literal[
    "ActionPlanContract",
    "ComparisonMatrixContract",
    "TechnicalBriefContract",
]


# ---------------------------------------------------------------------------
# Strict Tool Input / Output Schemas
# ---------------------------------------------------------------------------


class MemoryFactRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    session_id: str
    category: MemoryCategory
    fact_key: str
    fact_value: str
    confidence: float = Field(ge=0.0, le=1.0)
    status: MemoryStatus
    source_turn: int = Field(ge=1)
    updated_at: str


class MemoryRecallInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1)
    category: Optional[MemoryCategory] = None
    query: Optional[str] = None
    include_superseded: bool = False


class MemoryRecallOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str
    active_count: int = Field(ge=0)
    superseded_count: int = Field(ge=0)
    facts: list[MemoryFactRecord]


class MemoryUpsertInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str = Field(min_length=1)
    category: MemoryCategory
    fact_key: str = Field(min_length=1, max_length=80)
    fact_value: str = Field(min_length=1, max_length=320)
    confidence: float = Field(default=0.92, ge=0.0, le=1.0)
    source_turn: int = Field(default=1, ge=1)


class MemoryUpsertOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["inserted", "superseded_and_inserted", "unchanged"]
    fact: MemoryFactRecord
    superseded_ids: list[int] = Field(default_factory=list)
    previous_value: Optional[str] = None


class RagSearchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=2, max_length=500)
    top_k: int = Field(default=4, ge=1, le=12)


class RagCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chunk_id: str
    doc_id: str
    doc_title: str
    section: str
    score: float
    dense_score: float
    bm25_score: float
    excerpt: str


class RagSearchOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str
    total_corpus_chunks: int = Field(ge=0)
    citations: list[RagCitation]


class SqlInspectInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sql: str = Field(min_length=4, max_length=1000)


class SqlInspectOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed: bool
    status: Literal["PASS", "BLOCKED"]
    sanitized_sql: Optional[str] = None
    row_count: int = Field(default=0, ge=0)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    block_reason: Optional[str] = None


class SafeMathInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expression: str = Field(min_length=1, max_length=240)


class SafeMathOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    allowed: bool
    status: Literal["PASS", "BLOCKED"]
    expression: str
    result: Optional[float] = None
    error: Optional[str] = None


# ---------------------------------------------------------------------------
# Selectable Agent Structured Output Contracts (Pydantic v2)
# ---------------------------------------------------------------------------


class ActionPhase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phase_name: str = Field(min_length=3, max_length=120)
    priority: Literal["P0", "P1", "P2"]
    steps: list[str] = Field(min_length=1, max_length=8)
    owner_component: str = Field(min_length=2, max_length=80)
    verification_gate: str = Field(min_length=5, max_length=220)


class RiskItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    risk: str = Field(min_length=5, max_length=220)
    severity: Literal["high", "medium", "low"]
    mitigation: str = Field(min_length=5, max_length=260)


class ActionPlanContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract_type: Literal["ActionPlanContract"] = "ActionPlanContract"
    objective: str = Field(min_length=10, max_length=320)
    architecture_summary: str = Field(min_length=20, max_length=700)
    phases: list[ActionPhase] = Field(min_length=2, max_length=6)
    risks_and_mitigations: list[RiskItem] = Field(min_length=1, max_length=6)
    memory_updates_applied: list[str] = Field(default_factory=list)
    grounded_citations: list[str] = Field(default_factory=list)
    estimated_latency_budget_ms: Optional[int] = Field(default=None, ge=1, le=600000)


class MatrixOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=100)
    category: str = Field(min_length=2, max_length=60)
    p99_latency_ms: float = Field(ge=0.0, le=60000.0)
    throughput_rps: int = Field(ge=1)
    pros: list[str] = Field(min_length=1, max_length=5)
    tradeoffs: list[str] = Field(min_length=1, max_length=5)
    fit_score: float = Field(ge=0.0, le=10.0)


class ComparisonMatrixContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract_type: Literal["ComparisonMatrixContract"] = "ComparisonMatrixContract"
    decision_question: str = Field(min_length=10, max_length=320)
    evaluation_criteria: list[str] = Field(min_length=2, max_length=8)
    options: list[MatrixOption] = Field(min_length=2, max_length=6)
    recommended_option: str = Field(min_length=2, max_length=120)
    rationale: str = Field(min_length=20, max_length=800)
    grounded_citations: list[str] = Field(default_factory=list)


class KeyFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim: str = Field(min_length=8, max_length=300)
    evidence_source: str = Field(min_length=3, max_length=120)
    confidence: float = Field(ge=0.0, le=1.0)


class QuantitativeCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=2, max_length=100)
    expression: str = Field(min_length=1, max_length=160)
    result: float


class TechnicalBriefContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract_type: Literal["TechnicalBriefContract"] = "TechnicalBriefContract"
    headline: str = Field(min_length=8, max_length=180)
    executive_summary: str = Field(min_length=25, max_length=900)
    key_findings: list[KeyFinding] = Field(min_length=2, max_length=8)
    constraints_respected: list[str] = Field(default_factory=list)
    quantitative_checks: list[QuantitativeCheck] = Field(default_factory=list)
    recommended_next_steps: list[str] = Field(min_length=1, max_length=6)
    grounded_citations: list[str] = Field(default_factory=list)


CONTRACT_MODELS: dict[str, type[BaseModel]] = {
    "ActionPlanContract": ActionPlanContract,
    "ComparisonMatrixContract": ComparisonMatrixContract,
    "TechnicalBriefContract": TechnicalBriefContract,
}


class EmitStructuredInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract_name: ContractName
    candidate_payload: dict[str, Any]
    allow_repair: bool = True


class EmitStructuredOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract_name: ContractName
    schema_status: Literal["PASS", "REPAIRED", "FAILED"]
    validation_attempts: int = Field(ge=1)
    repaired: bool
    initial_errors: list[str] = Field(default_factory=list)
    validated_payload: Optional[dict[str, Any]] = None


# ---------------------------------------------------------------------------
# API Request / Response Models
# ---------------------------------------------------------------------------


class ToolTraceStep(BaseModel):
    step_index: int
    tool_name: str
    status: ToolStatus
    duration_ms: float
    input_payload: dict[str, Any]
    output_payload: dict[str, Any]
    summary: str


class StructuredOutcomeRecord(BaseModel):
    contract_name: ContractName
    schema_status: Literal["PASS", "REPAIRED", "FAILED"]
    validation_attempts: int
    repaired: bool
    initial_errors: list[str] = Field(default_factory=list)
    payload: dict[str, Any]


class MessageRecord(BaseModel):
    id: int
    session_id: str
    role: Literal["user", "assistant", "system"]
    content: str
    trace: list[ToolTraceStep] = Field(default_factory=list)
    structured_output: Optional[StructuredOutcomeRecord] = None
    citations: list[RagCitation] = Field(default_factory=list)
    runtime_mode: str
    latency_ms: float
    created_at: str


class SessionCreateRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=140)
    active_schema: ContractName = "ActionPlanContract"


class SessionSummary(BaseModel):
    session_id: str
    title: str
    active_schema: ContractName
    total_tokens: int
    created_at: str
    message_count: int
    active_memory_count: int


class SessionDetail(BaseModel):
    session: SessionSummary
    messages: list[MessageRecord]
    memory_facts: list[MemoryFactRecord]


class AgentRunRequest(BaseModel):
    session_id: Optional[str] = None
    message: str = Field(min_length=1, max_length=4000)
    active_schema: Optional[ContractName] = None


class AgentRunResponse(BaseModel):
    session: SessionSummary
    user_message: MessageRecord
    assistant_message: MessageRecord
    memory_facts: list[MemoryFactRecord]


class MemoryCreateRequest(BaseModel):
    category: MemoryCategory
    fact_key: str = Field(min_length=1, max_length=80)
    fact_value: str = Field(min_length=1, max_length=320)
    confidence: float = Field(default=0.95, ge=0.0, le=1.0)


class SchemaContractInfo(BaseModel):
    name: ContractName
    description: str
    required_fields: list[str]
    json_schema: dict[str, Any]


class RagChunkSummary(BaseModel):
    chunk_id: str
    doc_id: str
    doc_title: str
    section: str
    chunk_index: int
    token_estimate: int
    content: str


class RagDocumentGroup(BaseModel):
    doc_id: str
    doc_title: str
    chunk_count: int
    chunks: list[RagChunkSummary]


class RagCorpusResponse(BaseModel):
    total_documents: int
    total_chunks: int
    query: Optional[str] = None
    documents: list[RagDocumentGroup]
    search_hits: list[RagCitation] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: Literal["ok"]
    runtime_mode: str
    db_path: str
    storage_ephemeral: bool
    corpus_documents: int
    corpus_chunks: int
    catalog_records: int
    supported_contracts: list[ContractName]
