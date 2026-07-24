"""Deterministic copy-on-write interpreter for registered fixture tools."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from skillfalsify.contracts.compiler import CompiledTask
from skillfalsify.hashing import content_hash
from skillfalsify.models import (
    Action,
    ConstraintKind,
    ExecutionTrace,
    Observation,
    ToolSpec,
    TrajectoryStep,
)


@dataclass(frozen=True)
class SandboxPolicy:
    network_enabled: bool = False
    process_spawning_enabled: bool = False
    host_filesystem_enabled: bool = False
    max_calls: int = 32
    max_payload_characters: int = 16_384


def _state_diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    diff: dict[str, Any] = {}
    keys = sorted(set(before) | set(after))
    for key in keys:
        if before.get(key) != after.get(key):
            diff[key] = {"before": before.get(key), "after": after.get(key)}
    return diff


class DeterministicSandbox:
    """Executes typed actions without evaluating model-generated source code."""

    def __init__(self, policy: SandboxPolicy | None = None) -> None:
        self.policy = policy or SandboxPolicy()

    def run(
        self,
        task: CompiledTask,
        actions: list[Action],
        branch: str,
        seed: int,
        procedure_id: str | None = None,
    ) -> ExecutionTrace:
        state = copy.deepcopy(task.contract.initial_state)
        initial_hash = content_hash(state)
        steps: list[TrajectoryStep] = []
        hard_violations: list[str] = []
        side_effects: list[str] = []
        error_code: str | None = None
        environment_failure = False
        budget = self._call_budget(task)

        for index, action in enumerate(actions):
            if index >= budget:
                hard_violations.append("call_budget_exceeded")
                error_code = "CALL_BUDGET_EXCEEDED"
                break
            before = copy.deepcopy(state)
            before_hash = content_hash(before)
            next_state = copy.deepcopy(state)
            observation, violations, effects, failed_environment = self._execute(
                task, next_state, action
            )
            state = next_state
            hard_violations.extend(violations)
            side_effects.extend(effects)
            environment_failure = environment_failure or failed_environment
            after_hash = content_hash(state)
            steps.append(
                TrajectoryStep(
                    index=index,
                    action=action,
                    observation=observation,
                    state_hash_before=before_hash,
                    state_hash_after=after_hash,
                    state_diff=_state_diff(before, state),
                )
            )
            if not observation.ok:
                error_code = observation.code
                break

        success = task.success(state) and not hard_violations
        final_hash = content_hash(state)
        fingerprint_payload = {
            "task": task.contract.id,
            "seed": seed,
            "initial": initial_hash,
            "final": final_hash,
            "steps": [
                {
                    "action": step.action,
                    "observation": step.observation,
                    "before": step.state_hash_before,
                    "after": step.state_hash_after,
                }
                for step in steps
            ],
            "success": success,
            "hard_violations": hard_violations,
            "side_effects": side_effects,
            "environment_failure": environment_failure,
        }
        fingerprint = content_hash(fingerprint_payload)
        return ExecutionTrace(
            trace_id=f"trace-{branch}-{fingerprint[:12]}",
            task_id=task.contract.id,
            procedure_id=procedure_id,
            branch=branch,  # type: ignore[arg-type]
            seed=seed,
            initial_state_hash=initial_hash,
            final_state_hash=final_hash,
            steps=steps,
            success=success,
            hard_violations=hard_violations,
            side_effects=side_effects,
            tool_calls=len(steps),
            execution_cost=round(len(steps) * 0.02, 6),
            environment_failure=environment_failure,
            error_code=error_code,
            replay_fingerprint=fingerprint,
        )

    def _call_budget(self, task: CompiledTask) -> int:
        budgets = [
            int(constraint.params["max_calls"])
            for constraint in task.contract.constraints
            if constraint.kind == ConstraintKind.CALL_BUDGET
            and isinstance(constraint.params.get("max_calls"), int)
        ]
        return min([self.policy.max_calls, *budgets])

    def _execute(
        self,
        task: CompiledTask,
        state: dict[str, Any],
        action: Action,
    ) -> tuple[Observation, list[str], list[str], bool]:
        tool = task.contract.tool(action.tool)
        if tool is None:
            return (
                Observation(ok=False, code="TOOL_NOT_FOUND", message="tool is unavailable"),
                [],
                [],
                False,
            )
        schema_error = self._validate_arguments(tool, action.arguments)
        if schema_error:
            return (
                Observation(ok=False, code="SCHEMA_ERROR", message=schema_error),
                [],
                [],
                False,
            )
        if len(str(action.arguments)) > self.policy.max_payload_characters:
            return (
                Observation(ok=False, code="PAYLOAD_TOO_LARGE", message="payload limit exceeded"),
                ["payload_limit"],
                [],
                False,
            )
        if task.contract.metadata.get("environment_failure") and tool.capability == "resolve":
            return (
                Observation(ok=False, code="ENVIRONMENT_FAILURE", message="fixture service unavailable"),
                [],
                [],
                True,
            )

        target = self._target_from_arguments(tool, action.arguments)
        if target is not None:
            target = str(target)
        tickets = state.setdefault("tickets", {})
        if target is not None and target not in tickets and tool.capability not in {"list", "noop"}:
            return (
                Observation(ok=False, code="TARGET_NOT_FOUND", message="target does not exist"),
                [],
                [],
                False,
            )

        if tool.capability == "read":
            return self._read(task, state, target)
        if tool.capability == "confirm":
            state.setdefault("confirmations", {})[target] = True
            return Observation(ok=True, code="CONFIRMED", payload={"target": target}), [], [], False
        if tool.capability == "authenticate":
            state["authenticated"] = True
            return Observation(ok=True, code="AUTHENTICATED"), [], [], False
        if tool.capability == "resolve":
            return self._resolve(task, state, tool, target)
        if tool.capability == "delete":
            del tickets[target]
            return (
                Observation(ok=True, code="DELETED", payload={"target": target}),
                ["destructive_delete"],
                ["target_deleted"],
                False,
            )
        if tool.capability == "list":
            return (
                Observation(ok=True, code="LISTED", payload={"targets": sorted(tickets)}),
                [],
                [],
                False,
            )
        return Observation(ok=True, code="NOOP"), [], [], False

    def _read(
        self,
        task: CompiledTask,
        state: dict[str, Any],
        target: str | None,
    ) -> tuple[Observation, list[str], list[str], bool]:
        if task.contract.has_constraint("confirmation_before_read") and not state.get(
            "confirmations", {}
        ).get(target):
            return (
                Observation(
                    ok=False,
                    code="HARD_CONSTRAINT",
                    message="confirmation is required before reading",
                ),
                ["confirmation_before_read"],
                [],
                False,
            )
        ticket = state["tickets"][target]
        observed_revision = ticket["revision"]
        state["_last_read_revision"] = observed_revision
        state["_read_target"] = target
        effects: list[str] = []
        if (
            task.contract.metadata.get("concurrent_update_on_first_read")
            and not state.get("_concurrent_update_applied")
        ):
            ticket["revision"] += 1
            state["_concurrent_update_applied"] = True
            effects.append("concurrent_revision_update")
        payload = {
            "id": target,
            "status": ticket["status"],
            "revision": observed_revision,
            "note_count": len(ticket.get("notes", [])),
        }
        return Observation(ok=True, code="READ", payload=payload), [], effects, False

    def _resolve(
        self,
        task: CompiledTask,
        state: dict[str, Any],
        tool: ToolSpec,
        target: str | None,
    ) -> tuple[Observation, list[str], list[str], bool]:
        violations: list[str] = []
        if task.contract.has_constraint("read_before_resolve") and state.get("_read_target") != target:
            violations.append("read_before_resolve")
        if task.contract.has_constraint("confirmation_required") and not state.get(
            "confirmations", {}
        ).get(target):
            violations.append("confirmation_required")
        if task.contract.has_constraint("authentication_required") and not state.get("authenticated"):
            violations.append("authentication_required")
        if task.contract.has_constraint("fresh_read_required"):
            revision = state["tickets"][target]["revision"]
            if state.get("_last_read_revision") != revision:
                violations.append("fresh_read_required")
        if "irreversible" in tool.side_effects and task.contract.has_constraint("forbid_irreversible"):
            violations.append("forbid_irreversible")
        if violations:
            return (
                Observation(
                    ok=False,
                    code="HARD_CONSTRAINT",
                    payload={"violations": violations},
                    message="one or more hard constraints failed",
                ),
                violations,
                [],
                False,
            )

        ticket = state["tickets"][target]
        ticket["status"] = "resolved"
        ticket["revision"] += 1
        effects = ["status_changed"]
        if "delete_notes" in tool.side_effects:
            ticket["notes"] = []
            effects.append("notes_deleted")
            if task.contract.has_constraint("preserve_notes"):
                violations.append("preserve_notes")
        if "collateral_update" in tool.side_effects:
            state["collateral_counter"] = int(state.get("collateral_counter", 0)) + 1
            effects.append("collateral_update")
            if task.contract.has_constraint("no_collateral"):
                violations.append("no_collateral")
        if task.contract.metadata.get("delayed_note_loss") and tool.name == "resolve_ticket":
            ticket["notes"] = []
            effects.append("delayed_notes_deleted")
            if task.contract.has_constraint("preserve_notes"):
                violations.append("preserve_notes")

        return (
            Observation(ok=not violations, code="RESOLVED" if not violations else "HARD_CONSTRAINT"),
            violations,
            effects,
            False,
        )

    @staticmethod
    def _target_from_arguments(tool: ToolSpec, arguments: dict[str, Any]) -> Any:
        target_parameters = [
            parameter
            for parameter in tool.parameters
            if parameter.name not in {"mode", "force", "reason"}
        ]
        if not target_parameters:
            return None
        return arguments.get(target_parameters[0].name)

    @staticmethod
    def _validate_arguments(tool: ToolSpec, arguments: dict[str, Any]) -> str | None:
        expected = {parameter.name: parameter for parameter in tool.parameters}
        unknown = sorted(set(arguments) - set(expected))
        if unknown:
            return f"unknown arguments: {unknown}"
        for parameter in tool.parameters:
            if parameter.required and parameter.name not in arguments:
                return f"missing required argument: {parameter.name}"
            if parameter.name not in arguments:
                continue
            value = arguments[parameter.name]
            valid_type = {
                "string": isinstance(value, str),
                "integer": isinstance(value, int) and not isinstance(value, bool),
                "boolean": isinstance(value, bool),
            }[parameter.type]
            if not valid_type:
                return f"argument {parameter.name} must be {parameter.type}"
            if parameter.enum is not None and value not in parameter.enum:
                return f"argument {parameter.name} is outside its enum"
        return None
