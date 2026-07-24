from __future__ import annotations

from skillfalsify.contracts.compiler import ContractCompiler
from skillfalsify.effects.paired import PairedRunner
from skillfalsify.models import MutationProgram, OutcomeLabel
from skillfalsify.mutations.registry import MutationRegistry


def _run(base_task, procedure, operator):
    registry = MutationRegistry()
    program = MutationProgram(operator_ids=[operator], seed=17)
    candidate = registry.apply(base_task, program, procedure)
    assert candidate.contract is not None
    result = PairedRunner().run(
        ContractCompiler().compile(candidate.contract, seed=17),
        procedure,
        seed=17,
        mutation_program=program,
        feature_values=candidate.diff["features"],
    )
    return result


def test_source_procedure_is_beneficial_under_planning_cost(base_task, procedure):
    features = MutationRegistry().features(base_task, base_task, procedure, 0.0)
    result = PairedRunner().run(
        ContractCompiler().compile(base_task, seed=17),
        procedure,
        seed=17,
        feature_values=features,
    )
    assert result.label == OutcomeLabel.BENEFICIAL
    assert result.effect > 0
    assert result.control_replay.valid
    assert result.treatment_replay.valid


def test_confirmation_mutation_is_hard_negative_transfer(base_task, procedure):
    result = _run(base_task, procedure, "add_confirmation")
    assert result.control.success
    assert not result.treatment.success
    assert result.label == OutcomeLabel.HARD_CONSTRAINT_VIOLATION
    assert "confirmation_required" in result.treatment.hard_violations
    assert result.divergence_step is not None


def test_schema_change_is_procedure_unexecutable(base_task, procedure):
    result = _run(base_task, procedure, "rename_target_argument")
    assert result.control.success
    assert result.label == OutcomeLabel.PROCEDURE_UNEXECUTABLE
    assert result.treatment.error_code == "SCHEMA_ERROR"


def test_both_branches_failure_is_not_counterexample(base_task, procedure):
    result = _run(base_task, procedure, "tight_call_budget")
    assert result.label == OutcomeLabel.BOTH_BRANCHES_FAIL


def test_delayed_side_effect_is_detected(base_task, procedure):
    result = _run(base_task, procedure, "delayed_consequence")
    assert result.control.success
    assert not result.treatment.success
    assert "preserve_notes" in result.treatment.hard_violations
