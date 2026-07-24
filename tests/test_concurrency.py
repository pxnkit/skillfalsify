from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from skillfalsify.contracts.compiler import ContractCompiler
from skillfalsify.effects.paired import AdaptiveAgent
from skillfalsify.sandbox.runtime import DeterministicSandbox


def test_concurrent_runs_do_not_share_mutable_state(base_task):
    compiled = ContractCompiler().compile(base_task, seed=17)
    actions = AdaptiveAgent().plan(compiled)
    sandbox = DeterministicSandbox()

    def execute(_: int):
        return sandbox.run(compiled, actions, branch="control", seed=17)

    with ThreadPoolExecutor(max_workers=8) as executor:
        traces = list(executor.map(execute, range(32)))
    assert len({trace.initial_state_hash for trace in traces}) == 1
    assert len({trace.final_state_hash for trace in traces}) == 1
    assert len({trace.replay_fingerprint for trace in traces}) == 1
    assert all(trace.success for trace in traces)
