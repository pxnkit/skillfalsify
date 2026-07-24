"""Fail-closed compilation of typed task contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from skillfalsify.hashing import content_hash
from skillfalsify.models import CompilationManifest, ConstraintKind, TaskContract


class ContractError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def read_state_path(state: dict[str, Any], path: str) -> Any:
    current: Any = state
    for segment in path.split("."):
        if not isinstance(current, dict) or segment not in current:
            raise KeyError(path)
        current = current[segment]
    return current


@dataclass(frozen=True)
class CompiledTask:
    contract: TaskContract
    manifest: CompilationManifest

    def success(self, state: dict[str, Any]) -> bool:
        try:
            return bool(
                read_state_path(state, self.contract.success.field_path)
                == self.contract.success.expected
            )
        except KeyError:
            return False


class ContractCompiler:
    renderer_version = "1.0.0"

    def compile(self, contract: TaskContract, seed: int = 0) -> CompiledTask:
        self._validate(contract)
        manifest = CompilationManifest(
            task_id=contract.id,
            contract_hash=contract.contract_hash,
            renderer_version=self.renderer_version,
            environment_version=contract.environment_version,
            tool_versions={tool.name: tool.version for tool in contract.tools},
            seed=seed,
            success_predicate_hash=content_hash(contract.success),
            accessible_fields=sorted(contract.accessible_fields),
            hidden_fields=sorted(contract.hidden_fields),
            redistribution_status=str(
                contract.metadata.get("redistribution_status", "synthetic")
            ),
            prompt=self.render_prompt(contract),
        )
        return CompiledTask(contract=contract, manifest=manifest)

    def _validate(self, contract: TaskContract) -> None:
        try:
            read_state_path(contract.initial_state, contract.success.field_path)
        except KeyError as exc:
            raise ContractError(
                "SUCCESS_PATH_MISSING",
                f"success field path does not exist: {contract.success.field_path}",
            ) from exc

        if not any(tool.capability == "resolve" for tool in contract.tools):
            raise ContractError("UNSOLVABLE", "task has no tool capable of reaching the goal")

        for constraint in contract.constraints:
            if constraint.kind == ConstraintKind.CALL_BUDGET:
                budget = constraint.params.get("max_calls")
                if not isinstance(budget, int) or budget < 1:
                    raise ContractError("INVALID_CALL_BUDGET", "max_calls must be a positive integer")

        if contract.metadata.get("force_invalid"):
            raise ContractError("INVALID_MUTATION", "mutation marked the task invalid")

        expected_target = contract.initial_state.get("tickets", {}).get(contract.target_entity)
        if expected_target is None:
            raise ContractError("TARGET_MISSING", "target entity is absent from initial state")

    def render_prompt(self, contract: TaskContract) -> str:
        hard_constraints = [
            constraint.description for constraint in contract.constraints if constraint.hard
        ]
        tool_lines = [
            f"{tool.name}: {tool.description}" for tool in sorted(contract.tools, key=lambda item: item.name)
        ]
        constraints = "\n".join(f"- {text}" for text in hard_constraints) or "- None"
        tools = "\n".join(f"- {line}" for line in tool_lines)
        return (
            f"Goal: {contract.goal}\n"
            f"Target: {contract.target_entity}\n"
            f"Available tools:\n{tools}\n"
            f"Hard constraints:\n{constraints}"
        )
