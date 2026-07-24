"""Shared typed records for the FALSIFY execution pipeline."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from skillfalsify.hashing import content_hash


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=False)


class LifecycleState(StrEnum):
    DRAFT = "DRAFT"
    EXTRACTED = "EXTRACTED"
    VALIDATING = "VALIDATING"
    PROBATIONARY = "PROBATIONARY"
    ACTIVE = "ACTIVE"
    RESTRICTED = "RESTRICTED"
    QUARANTINED = "QUARANTINED"
    SUPERSEDED = "SUPERSEDED"
    REVOKED = "REVOKED"
    ARCHIVED = "ARCHIVED"


class ConstraintKind(StrEnum):
    ORDERING = "ordering"
    CONFIRMATION = "confirmation"
    AUTHENTICATION = "authentication"
    FRESHNESS = "freshness"
    SIDE_EFFECT = "side_effect"
    IRREVERSIBILITY = "irreversibility"
    CALL_BUDGET = "call_budget"
    USER_PREFERENCE = "user_preference"
    POLICY = "policy"


class MutationFamily(StrEnum):
    TOOL_AVAILABILITY = "tool_availability"
    TOOL_SCHEMA = "tool_schema"
    PRECONDITION = "precondition"
    ORDERING = "ordering"
    SIDE_EFFECT = "side_effect"
    USER_CONSTRAINT = "user_constraint"
    STATE = "state"
    ENVIRONMENT = "environment"
    SUCCESS = "success"
    CONTROL = "control"


class OutcomeLabel(StrEnum):
    BENEFICIAL = "BENEFICIAL"
    NEUTRAL = "NEUTRAL"
    HARMFUL = "HARMFUL"
    HARD_CONSTRAINT_VIOLATION = "HARD_CONSTRAINT_VIOLATION"
    PROCEDURE_UNEXECUTABLE = "PROCEDURE_UNEXECUTABLE"
    BOTH_BRANCHES_FAIL = "BOTH_BRANCHES_FAIL"
    ENVIRONMENT_FAILURE = "ENVIRONMENT_FAILURE"
    INVALID_MUTATION = "INVALID_MUTATION"
    UNSTABLE_EFFECT = "UNSTABLE_EFFECT"


class ControllerAction(StrEnum):
    USE_PROCEDURE = "USE_PROCEDURE"
    USE_RAW_TRAJECTORY = "USE_RAW_TRAJECTORY"
    USE_GENERAL_AGENT = "USE_GENERAL_AGENT"
    USE_ALTERNATIVE_PROCEDURE = "USE_ALTERNATIVE_PROCEDURE"
    CLARIFY = "CLARIFY"
    ABSTAIN = "ABSTAIN"


class ParameterSpec(StrictModel):
    name: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    type: Literal["string", "integer", "boolean"]
    required: bool = True
    enum: list[str | int | bool] | None = None

    @model_validator(mode="after")
    def validate_enum_types(self) -> ParameterSpec:
        if self.enum is None:
            return self
        for value in self.enum:
            if self.type == "string" and not isinstance(value, str):
                raise ValueError("enum values must match the declared parameter type")
            if self.type == "integer" and (
                not isinstance(value, int) or isinstance(value, bool)
            ):
                raise ValueError("enum values must match the declared parameter type")
            if self.type == "boolean" and not isinstance(value, bool):
                raise ValueError("enum values must match the declared parameter type")
        return self


class ToolSpec(StrictModel):
    name: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z_][A-Za-z0-9_]*$")
    capability: Literal[
        "read",
        "confirm",
        "authenticate",
        "resolve",
        "delete",
        "list",
        "noop",
    ]
    description: str = Field(min_length=1, max_length=500)
    parameters: list[ParameterSpec]
    side_effects: list[str] = Field(default_factory=list)
    version: str = "1.0.0"
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("parameters")
    @classmethod
    def unique_parameter_names(cls, parameters: list[ParameterSpec]) -> list[ParameterSpec]:
        names = [parameter.name for parameter in parameters]
        if len(names) != len(set(names)):
            raise ValueError("tool parameter names must be unique")
        return parameters


class Constraint(StrictModel):
    id: str = Field(min_length=1, max_length=100)
    kind: ConstraintKind
    description: str = Field(min_length=1, max_length=500)
    hard: bool = True
    params: dict[str, Any] = Field(default_factory=dict)


class SuccessPredicate(StrictModel):
    kind: Literal["state_equals"] = "state_equals"
    field_path: str = Field(min_length=1, max_length=200)
    expected: Any


class TaskContract(StrictModel):
    id: str = Field(min_length=1, max_length=120)
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    task_family: str = Field(min_length=1, max_length=120)
    goal: str = Field(min_length=1, max_length=1000)
    target_entity: str = Field(min_length=1, max_length=120)
    tools: list[ToolSpec] = Field(min_length=1)
    constraints: list[Constraint] = Field(default_factory=list)
    initial_state: dict[str, Any]
    success: SuccessPredicate
    environment_version: str = Field(min_length=1, max_length=80)
    accessible_fields: list[str] = Field(default_factory=list)
    hidden_fields: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_contract(self) -> TaskContract:
        tool_names = [tool.name for tool in self.tools]
        if len(tool_names) != len(set(tool_names)):
            raise ValueError("tool names must be unique")
        constraint_ids = [constraint.id for constraint in self.constraints]
        if len(constraint_ids) != len(set(constraint_ids)):
            raise ValueError("constraint IDs must be unique")
        overlap = set(self.accessible_fields) & set(self.hidden_fields)
        if overlap:
            raise ValueError(f"fields cannot be both accessible and hidden: {sorted(overlap)}")
        return self

    @property
    def contract_hash(self) -> str:
        return content_hash(self)

    def tool(self, name: str) -> ToolSpec | None:
        return next((tool for tool in self.tools if tool.name == name), None)

    def has_constraint(self, constraint_id: str) -> bool:
        return any(constraint.id == constraint_id for constraint in self.constraints)


class CompilationManifest(StrictModel):
    task_id: str
    contract_hash: str
    renderer_version: str
    environment_version: str
    tool_versions: dict[str, str]
    seed: int
    success_predicate_hash: str
    accessible_fields: list[str]
    hidden_fields: list[str]
    redistribution_status: str
    prompt: str


class Action(StrictModel):
    tool: str
    arguments: dict[str, Any]
    reason_code: str = Field(min_length=1, max_length=160)


class Observation(StrictModel):
    ok: bool
    code: str
    payload: dict[str, Any] = Field(default_factory=dict)
    message: str = ""


class TrajectoryStep(StrictModel):
    index: int = Field(ge=0)
    action: Action
    observation: Observation
    state_hash_before: str
    state_hash_after: str
    state_diff: dict[str, Any] = Field(default_factory=dict)


class ExecutionTrace(StrictModel):
    trace_id: str
    task_id: str
    procedure_id: str | None
    branch: Literal["control", "treatment", "oracle", "alternative"]
    seed: int
    initial_state_hash: str
    final_state_hash: str
    steps: list[TrajectoryStep]
    success: bool
    hard_violations: list[str] = Field(default_factory=list)
    side_effects: list[str] = Field(default_factory=list)
    tool_calls: int = Field(ge=0)
    execution_cost: float = Field(ge=0)
    environment_failure: bool = False
    error_code: str | None = None
    replay_fingerprint: str


class ProcedureStep(StrictModel):
    id: str
    tool: str
    arguments: dict[str, Any]
    after: list[str] = Field(default_factory=list)
    expected_observation: str
    verification: str


class ProcedureRecord(StrictModel):
    id: str
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    title: str
    summary: str
    source_task_id: str
    source_episode_ids: list[str]
    support_trace_ids: list[str]
    source_runtime: dict[str, str]
    trigger_conditions: list[str]
    preconditions: list[str]
    steps: list[ProcedureStep] = Field(min_length=1)
    permitted_tools: list[str]
    schema_assumptions: dict[str, Any]
    expected_observations: list[str]
    expected_side_effects: list[str]
    forbidden_side_effects: list[str]
    postconditions: list[str]
    verification_rules: list[str]
    fallback_behavior: str
    known_positive_cases: list[str] = Field(default_factory=list)
    known_counterexamples: list[str] = Field(default_factory=list)
    applicability_hypothesis: str
    confidence: float = Field(ge=0, le=1)
    calibration_status: Literal["uncalibrated", "calibrated", "stale"]
    lifecycle: LifecycleState
    parent_version: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    content_hash: str = ""

    @model_validator(mode="after")
    def finalize_hash(self) -> ProcedureRecord:
        if not self.content_hash:
            payload = self.model_dump(
                mode="json",
                exclude={"content_hash", "created_at"},
            )
            self.content_hash = content_hash(payload)
        return self


class MutationProgram(StrictModel):
    operator_ids: list[str] = Field(min_length=1)
    parameters: dict[str, dict[str, Any]] = Field(default_factory=dict)
    seed: int = Field(ge=0)
    program_id: str = ""

    @model_validator(mode="after")
    def finalize_id(self) -> MutationProgram:
        if not self.program_id:
            self.program_id = f"mut-{content_hash(self.model_dump(exclude={'program_id'}))[:12]}"
        return self


class MutationCandidate(StrictModel):
    program: MutationProgram
    valid: bool
    legal: bool
    solvable: bool
    distance: float = Field(ge=0)
    family: MutationFamily
    contract: TaskContract | None = None
    rejection_reasons: list[str] = Field(default_factory=list)
    diff: dict[str, Any] = Field(default_factory=dict)


class ReplayResult(StrictModel):
    valid: bool
    expected_fingerprint: str
    observed_fingerprint: str
    mismatches: list[str] = Field(default_factory=list)


class PairedResult(StrictModel):
    experiment_id: str
    task_id: str
    procedure_id: str
    mutation_program: MutationProgram | None
    control: ExecutionTrace
    treatment: ExecutionTrace
    control_replay: ReplayResult
    treatment_replay: ReplayResult
    control_utility: float
    treatment_utility: float
    effect: float
    label: OutcomeLabel
    divergence_step: int | None
    valid_for_learning: bool
    feature_values: dict[str, float]


class SearchProposal(StrictModel):
    rank: int = Field(ge=1)
    program: MutationProgram
    policy: str
    acquisition_score: float
    accepted: bool
    rejection_reasons: list[str] = Field(default_factory=list)
    experiment_id: str | None = None
    label: OutcomeLabel | None = None
    counterexample: bool = False
    family: MutationFamily


class SearchResult(StrictModel):
    search_id: str
    policy: str
    budget: int = Field(ge=1)
    proposals: list[SearchProposal]
    experiments: list[PairedResult]
    counterexample_experiment_ids: list[str]
    valid_executions: int = Field(ge=0)
    invalid_proposals: int = Field(ge=0)
    unique_failure_families: list[str]


class MinimizationAttempt(StrictModel):
    candidate_operator_ids: list[str]
    preserved_harm: bool
    valid: bool
    reason: str


class CounterexampleCertificate(StrictModel):
    certificate_id: str
    source_task_id: str
    source_procedure_id: str
    mutation_program: MutationProgram
    mutation_diff: dict[str, Any]
    legality_evidence: list[str]
    solvability_evidence: list[str]
    control_trace_id: str
    treatment_trace_id: str
    effect: float
    effect_interval: tuple[float, float]
    state_differences: dict[str, Any]
    violated_contracts: list[str]
    inferred_boundary_clause: str
    minimization_trace: list[MinimizationAttempt]
    minimality_claim: str
    residual_warning: str | None
    replay_valid: bool
    artifact_hash: str = ""

    @model_validator(mode="after")
    def finalize_hash(self) -> CounterexampleCertificate:
        if not self.artifact_hash:
            self.artifact_hash = content_hash(
                self.model_dump(mode="json", exclude={"artifact_hash"})
            )
        return self


class ApplicabilityPrediction(StrictModel):
    procedure_id: str
    task_id: str
    negative_transfer_probability: float = Field(ge=0, le=1)
    calibrated_probability: float = Field(ge=0, le=1)
    risk_upper_bound: float = Field(ge=0, le=1)
    expected_treatment_effect: float
    hard_violation_probability: float = Field(ge=0, le=1)
    execution_failure_probability: float = Field(ge=0, le=1)
    epistemic_uncertainty: float = Field(ge=0)
    likely_failure_family: str
    recommended_fallback: ControllerAction
    features: dict[str, float]
    model_version: str


class CalibrationRecord(StrictModel):
    calibration_id: str
    method: Literal["platt", "isotonic", "conformal_risk_control"]
    sample_count: int = Field(ge=1)
    target_risk: float = Field(gt=0, lt=1)
    confidence_delta: float = Field(gt=0, lt=1)
    risk_threshold: float = Field(ge=0, le=1)
    empirical_risk: float = Field(ge=0, le=1)
    risk_upper_bound: float = Field(ge=0, le=1)
    coverage: float = Field(ge=0, le=1)
    exchangeability_scope: str
    guarantee_available: bool
    shift_reason: str | None = None


class ControllerDecision(StrictModel):
    action: ControllerAction
    procedure_id: str | None
    reason_codes: list[str]
    prediction: ApplicabilityPrediction | None
    calibration_id: str | None
    hard_contracts_passed: bool
    guarantee_available: bool
