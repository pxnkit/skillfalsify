from __future__ import annotations

from skillfalsify.models import MutationProgram
from skillfalsify.mutations.registry import MutationRegistry


def test_registry_exposes_versioned_operator_families():
    registry = MutationRegistry()
    operators = registry.operators()
    assert len(operators) >= 18
    assert len({operator.id for operator in operators}) == len(operators)
    assert all(operator.version == "1.0.0" for operator in operators)
    assert {operator.family.value for operator in operators} >= {
        "tool_availability",
        "tool_schema",
        "precondition",
        "side_effect",
        "environment",
    }


def test_each_registered_operator_is_reproducible(base_task, procedure):
    registry = MutationRegistry()
    for program in registry.enumerate_programs(17):
        first = registry.apply(base_task, program, procedure)
        second = registry.apply(base_task, program, procedure)
        assert first.model_dump(mode="json") == second.model_dump(mode="json")


def test_invalid_unsatisfiable_mutation_is_rejected(base_task, procedure):
    program = MutationProgram(
        operator_ids=["invalid_remove_all_resolvers"],
        seed=17,
    )
    candidate = MutationRegistry().apply(base_task, program, procedure)
    assert not candidate.valid
    assert not candidate.solvable
    assert any("UNSOLVABLE" in reason for reason in candidate.rejection_reasons)


def test_schema_mutation_is_legal_but_incompatible(base_task, procedure):
    program = MutationProgram(operator_ids=["rename_target_argument"], seed=17)
    candidate = MutationRegistry().apply(base_task, program, procedure)
    assert candidate.valid
    assert candidate.contract is not None
    assert candidate.contract.tool("resolve_ticket").parameters[0].name == "case_id"
    assert candidate.diff["features"]["schema_changed"] == 1.0


def test_mutation_composition_and_rollback(base_task, procedure):
    registry = MutationRegistry()
    program = MutationProgram(
        operator_ids=["add_confirmation", "destructive_side_effect"],
        seed=17,
    )
    candidate = registry.apply(base_task, program, procedure)
    assert candidate.valid
    assert candidate.distance == 2.5
    restored = registry.rollback(base_task, candidate)
    assert restored.contract_hash == base_task.contract_hash


def test_changed_type_keeps_task_solvable(base_task, procedure):
    candidate = MutationRegistry().apply(
        base_task,
        MutationProgram(operator_ids=["change_target_type"], seed=17),
        procedure,
    )
    assert candidate.valid
    parameter = candidate.contract.tool("resolve_ticket").parameters[0]
    assert parameter.type == "integer"
