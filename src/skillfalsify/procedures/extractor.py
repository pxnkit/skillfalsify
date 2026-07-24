"""Deterministic procedure extraction from successful observable trajectories."""

from __future__ import annotations

import re

from skillfalsify.hashing import content_hash
from skillfalsify.models import (
    ExecutionTrace,
    LifecycleState,
    ProcedureRecord,
    ProcedureStep,
    TaskContract,
)


class ProcedureExtractionError(ValueError):
    pass


class ProcedureExtractor:
    _unsafe_pattern = re.compile(
        r"(BEGIN [A-Z ]*PRIVATE KEY|api[_-]?key|password|subprocess|os\.system|eval\()",
        re.IGNORECASE,
    )

    def extract(
        self,
        contract: TaskContract,
        trace: ExecutionTrace,
        title: str | None = None,
    ) -> ProcedureRecord:
        if not trace.success or trace.hard_violations:
            raise ProcedureExtractionError("only successful, constraint-clean traces can be extracted")
        if not trace.steps:
            raise ProcedureExtractionError("the source trace has no observable actions")

        available_tools = {tool.name for tool in contract.tools}
        steps: list[ProcedureStep] = []
        for index, trajectory_step in enumerate(trace.steps):
            action = trajectory_step.action
            if action.tool not in available_tools:
                raise ProcedureExtractionError(f"trace references unknown tool: {action.tool}")
            serialized = f"{action.tool} {action.arguments}"
            if self._unsafe_pattern.search(serialized):
                raise ProcedureExtractionError("trace contains an unsafe or secret-like payload")
            step_id = f"step-{index + 1}"
            steps.append(
                ProcedureStep(
                    id=step_id,
                    tool=action.tool,
                    arguments=action.arguments,
                    after=[] if index == 0 else [f"step-{index}"],
                    expected_observation=trajectory_step.observation.code,
                    verification=f"observation.ok is {trajectory_step.observation.ok}",
                )
            )

        allowed = [step.tool for step in steps]
        payload_id = content_hash(
            {
                "task": contract.id,
                "trace": trace.trace_id,
                "steps": [step.model_dump(mode="json") for step in steps],
            }
        )[:12]
        return ProcedureRecord(
            id=f"proc-{payload_id}",
            version="1.0.0",
            title=title or f"Resolve {contract.task_family} task",
            summary=f"Observed procedure for: {contract.goal}",
            source_task_id=contract.id,
            source_episode_ids=[trace.trace_id],
            support_trace_ids=[trace.trace_id],
            source_runtime={
                "environment": contract.environment_version,
                "extractor": "deterministic-1.0.0",
                "agent": "mini-adaptive-1.0.0",
            },
            trigger_conditions=[f"task_family == {contract.task_family}"],
            preconditions=[
                constraint.description for constraint in contract.constraints if constraint.hard
            ],
            steps=steps,
            permitted_tools=sorted(set(allowed)),
            schema_assumptions={
                tool.name: [parameter.model_dump(mode="json") for parameter in tool.parameters]
                for tool in contract.tools
                if tool.name in allowed
            },
            expected_observations=[step.expected_observation for step in steps],
            expected_side_effects=["target status transition"],
            forbidden_side_effects=["note deletion", "non-target mutation"],
            postconditions=[
                f"{contract.success.field_path} == {contract.success.expected!r}"
            ],
            verification_rules=["goal predicate passes", "no hard constraint violation"],
            fallback_behavior="Use the contract-aware general agent or abstain",
            known_positive_cases=[contract.id],
            applicability_hypothesis=(
                "Use only when the original tools, schemas, ordering, and side-effect "
                "contracts remain compatible"
            ),
            confidence=0.5,
            calibration_status="uncalibrated",
            lifecycle=LifecycleState.EXTRACTED,
        )
