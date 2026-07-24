from __future__ import annotations

import pytest
from pydantic import ValidationError

from skillfalsify.contracts.compiler import ContractCompiler, ContractError


def test_contract_hash_and_rendering_are_stable(base_task):
    compiler = ContractCompiler()
    first = compiler.compile(base_task, seed=17)
    second = compiler.compile(base_task.model_copy(deep=True), seed=17)
    assert first.manifest.contract_hash == second.manifest.contract_hash
    assert first.manifest.prompt == second.manifest.prompt
    assert first.manifest.success_predicate_hash == second.manifest.success_predicate_hash


def test_compiler_rejects_task_without_resolver(base_task):
    invalid = base_task.model_copy(deep=True)
    invalid.tools = [tool for tool in invalid.tools if tool.capability != "resolve"]
    with pytest.raises(ContractError, match="no tool capable"):
        ContractCompiler().compile(invalid)


def test_compiler_rejects_missing_success_path(base_task):
    invalid = base_task.model_copy(deep=True)
    invalid.success.field_path = "tickets.999.status"
    with pytest.raises(ContractError) as error:
        ContractCompiler().compile(invalid)
    assert error.value.code == "SUCCESS_PATH_MISSING"


def test_contract_rejects_hidden_state_leakage(base_task):
    payload = base_task.model_dump(mode="python")
    payload["accessible_fields"] = ["clock"]
    payload["hidden_fields"] = ["clock"]
    with pytest.raises(ValidationError, match="both accessible and hidden"):
        type(base_task).model_validate(payload)


def test_compiler_rejects_invalid_call_budget(base_task):
    invalid = base_task.model_copy(deep=True)
    invalid.constraints.append(
        {
            "id": "bad_budget",
            "kind": "call_budget",
            "description": "Invalid budget",
            "params": {"max_calls": 0},
        }
    )
    with pytest.raises((ContractError, AttributeError)):
        ContractCompiler().compile(invalid)
