"""Exact no-op replay validation."""

from __future__ import annotations

from skillfalsify.contracts.compiler import CompiledTask
from skillfalsify.models import Action, ExecutionTrace, ReplayResult
from skillfalsify.sandbox.runtime import DeterministicSandbox


class ReplayChecker:
    def __init__(self, sandbox: DeterministicSandbox) -> None:
        self.sandbox = sandbox

    def verify(
        self,
        task: CompiledTask,
        expected: ExecutionTrace,
        actions: list[Action],
    ) -> ReplayResult:
        observed = self.sandbox.run(
            task,
            actions,
            branch=expected.branch,
            seed=expected.seed,
            procedure_id=expected.procedure_id,
        )
        mismatches: list[str] = []
        if expected.initial_state_hash != observed.initial_state_hash:
            mismatches.append("initial_state_hash")
        if expected.final_state_hash != observed.final_state_hash:
            mismatches.append("final_state_hash")
        if expected.replay_fingerprint != observed.replay_fingerprint:
            mismatches.append("replay_fingerprint")
        if expected.success != observed.success:
            mismatches.append("outcome")
        if expected.execution_cost != observed.execution_cost:
            mismatches.append("cost")
        return ReplayResult(
            valid=not mismatches,
            expected_fingerprint=expected.replay_fingerprint,
            observed_fingerprint=observed.replay_fingerprint,
            mismatches=mismatches,
        )
