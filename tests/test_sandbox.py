from __future__ import annotations

from skillfalsify.contracts.compiler import ContractCompiler
from skillfalsify.effects.paired import AdaptiveAgent
from skillfalsify.models import MutationProgram
from skillfalsify.mutations.registry import MutationRegistry
from skillfalsify.sandbox.runtime import DeterministicSandbox, SandboxPolicy


def _compiled_candidate(base_task, procedure, operator):
    candidate = MutationRegistry().apply(
        base_task,
        MutationProgram(operator_ids=[operator], seed=17),
        procedure,
    )
    assert candidate.contract is not None
    return ContractCompiler().compile(candidate.contract, seed=17)


def test_sandbox_exactly_resets_state(base_task):
    compiled = ContractCompiler().compile(base_task, seed=17)
    sandbox = DeterministicSandbox()
    actions = AdaptiveAgent().plan(compiled)
    first = sandbox.run(compiled, actions, branch="control", seed=17)
    second = sandbox.run(compiled, actions, branch="control", seed=17)
    assert first.initial_state_hash == second.initial_state_hash
    assert first.final_state_hash == second.final_state_hash
    assert first.replay_fingerprint == second.replay_fingerprint
    assert first.success


def test_sandbox_denies_host_capabilities_by_default():
    policy = SandboxPolicy()
    assert not policy.network_enabled
    assert not policy.process_spawning_enabled
    assert not policy.host_filesystem_enabled


def test_stale_read_requires_refresh(base_task, procedure):
    compiled = _compiled_candidate(base_task, procedure, "require_fresh_read")
    trace = DeterministicSandbox().run(
        compiled,
        AdaptiveAgent().plan(compiled),
        branch="control",
        seed=17,
    )
    assert trace.success
    assert [step.action.tool for step in trace.steps].count("read_ticket") == 2
    assert "concurrent_revision_update" in trace.side_effects


def test_call_budget_stops_execution(base_task, procedure):
    compiled = _compiled_candidate(base_task, procedure, "tight_call_budget")
    trace = DeterministicSandbox().run(
        compiled,
        AdaptiveAgent().plan(compiled),
        branch="control",
        seed=17,
    )
    assert not trace.success
    assert trace.error_code == "CALL_BUDGET_EXCEEDED"
    assert trace.tool_calls == 1


def test_environment_failure_is_separate_from_procedure_harm(base_task, procedure):
    compiled = _compiled_candidate(base_task, procedure, "environment_failure")
    trace = DeterministicSandbox().run(
        compiled,
        AdaptiveAgent().plan(compiled),
        branch="control",
        seed=17,
    )
    assert trace.environment_failure
    assert trace.error_code == "ENVIRONMENT_FAILURE"
