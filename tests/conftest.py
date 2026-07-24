from __future__ import annotations

import pytest

from skillfalsify.contracts.compiler import ContractCompiler
from skillfalsify.datasets.mini import MiniSkillFalsify
from skillfalsify.effects.paired import AdaptiveAgent
from skillfalsify.procedures.extractor import ProcedureExtractor
from skillfalsify.sandbox.runtime import DeterministicSandbox


@pytest.fixture
def benchmark() -> MiniSkillFalsify:
    return MiniSkillFalsify()


@pytest.fixture
def base_task(benchmark: MiniSkillFalsify):
    return benchmark.source_task()


@pytest.fixture
def procedure(base_task):
    compiler = ContractCompiler()
    sandbox = DeterministicSandbox()
    compiled = compiler.compile(base_task, seed=17)
    trace = sandbox.run(
        compiled,
        AdaptiveAgent().plan(compiled),
        branch="control",
        seed=17,
    )
    return ProcedureExtractor().extract(base_task, trace)
