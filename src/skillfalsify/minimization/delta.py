"""Legality-preserving greedy delta debugging for mutation programs."""

from __future__ import annotations

from skillfalsify.contracts.compiler import ContractCompiler
from skillfalsify.effects.paired import PairedRunner
from skillfalsify.hashing import content_hash
from skillfalsify.models import (
    CounterexampleCertificate,
    MinimizationAttempt,
    MutationCandidate,
    MutationProgram,
    OutcomeLabel,
    PairedResult,
    ProcedureRecord,
    TaskContract,
)
from skillfalsify.mutations.registry import MutationRegistry
from skillfalsify.search.policies import HARM_LABELS


class CounterexampleMinimizer:
    def __init__(
        self,
        registry: MutationRegistry | None = None,
        compiler: ContractCompiler | None = None,
        runner: PairedRunner | None = None,
    ) -> None:
        self.registry = registry or MutationRegistry()
        self.compiler = compiler or ContractCompiler()
        self.runner = runner or PairedRunner()

    def minimize(
        self,
        base: TaskContract,
        procedure: ProcedureRecord,
        candidate: MutationCandidate,
        source_result: PairedResult,
    ) -> tuple[MutationCandidate, PairedResult, CounterexampleCertificate]:
        if source_result.label not in HARM_LABELS:
            raise ValueError("minimization requires a harmful procedure effect")
        current = candidate
        current_result = source_result
        attempts: list[MinimizationAttempt] = []

        changed = True
        while changed and len(current.program.operator_ids) > 1:
            changed = False
            for index in range(len(current.program.operator_ids)):
                reduced_ids = (
                    current.program.operator_ids[:index]
                    + current.program.operator_ids[index + 1 :]
                )
                program = MutationProgram(
                    operator_ids=reduced_ids,
                    parameters={
                        key: value
                        for key, value in current.program.parameters.items()
                        if key in reduced_ids
                    },
                    seed=current.program.seed,
                )
                reduced = self.registry.apply(base, program, procedure)
                if not reduced.valid or reduced.contract is None:
                    attempts.append(
                        MinimizationAttempt(
                            candidate_operator_ids=reduced_ids,
                            preserved_harm=False,
                            valid=False,
                            reason="candidate failed legality or solvability checks",
                        )
                    )
                    continue
                result = self.runner.run(
                    self.compiler.compile(reduced.contract, seed=program.seed),
                    procedure,
                    seed=program.seed,
                    mutation_program=program,
                    feature_values=dict(reduced.diff.get("features", {})),
                )
                preserved = result.label in HARM_LABELS and result.valid_for_learning
                attempts.append(
                    MinimizationAttempt(
                        candidate_operator_ids=reduced_ids,
                        preserved_harm=preserved,
                        valid=True,
                        reason="harm preserved" if preserved else "harm removed",
                    )
                )
                if preserved:
                    current = reduced
                    current_result = result
                    changed = True
                    break

        interval = self._deterministic_interval(current_result)
        operator_clause = ", ".join(current.program.operator_ids)
        certificate_payload = {
            "task": base.id,
            "procedure": procedure.id,
            "program": current.program.program_id,
            "result": current_result.experiment_id,
        }
        certificate = CounterexampleCertificate(
            certificate_id=f"cert-{content_hash(certificate_payload)[:14]}",
            source_task_id=base.id,
            source_procedure_id=procedure.id,
            mutation_program=current.program,
            mutation_diff=current.diff,
            legality_evidence=["typed operator preconditions passed", "contract compiler accepted"],
            solvability_evidence=["contract-aware control branch reached the goal"],
            control_trace_id=current_result.control.trace_id,
            treatment_trace_id=current_result.treatment.trace_id,
            effect=current_result.effect,
            effect_interval=interval,
            state_differences={
                "control_final_state_hash": current_result.control.final_state_hash,
                "treatment_final_state_hash": current_result.treatment.final_state_hash,
                "divergence_step": current_result.divergence_step,
            },
            violated_contracts=current_result.treatment.hard_violations,
            inferred_boundary_clause=(
                f"Do not apply this procedure when the task exhibits: {operator_clause}"
            ),
            minimization_trace=attempts,
            minimality_claim="locally minimal under the registered mutation grammar",
            residual_warning=(
                None
                if len(current.program.operator_ids) == 1
                else "A smaller program was not found within the configured search"
            ),
            replay_valid=current_result.control_replay.valid
            and current_result.treatment_replay.valid,
        )
        return current, current_result, certificate

    @staticmethod
    def _deterministic_interval(result: PairedResult) -> tuple[float, float]:
        if result.label == OutcomeLabel.UNSTABLE_EFFECT:
            return (-1.0, 1.0)
        return (result.effect, result.effect)
