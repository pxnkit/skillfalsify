"""Non-destructive adapter manifests for optional public benchmarks."""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from typing import Any

from skillfalsify.hashing import content_hash
from skillfalsify.models import MutationProgram, TaskContract


@dataclass(frozen=True)
class AdapterStatus:
    name: str
    version: str
    installed: bool
    execution_status: str
    reason: str


class PublicBenchmarkAdapter:
    name = "unknown"
    module_name = "unknown"
    version = "unconfigured"

    def status(self) -> AdapterStatus:
        installed = importlib.util.find_spec(self.module_name) is not None
        return AdapterStatus(
            name=self.name,
            version=self.version,
            installed=installed,
            execution_status="configured_not_executed" if installed else "unavailable",
            reason=(
                "adapter dependency is installed but no benchmark run was requested"
                if installed
                else f"optional dependency {self.module_name} is not installed"
            ),
        )

    def transformation_manifest(
        self,
        source_contract: TaskContract,
        program: MutationProgram,
    ) -> dict[str, Any]:
        payload = {
            "adapter": self.name,
            "adapter_version": self.version,
            "source_contract_hash": source_contract.contract_hash,
            "mutation_program": program.model_dump(mode="json"),
            "in_place": False,
            "state_evaluation": True,
        }
        return {**payload, "manifest_hash": content_hash(payload)}


class AppWorldAdapter(PublicBenchmarkAdapter):
    name = "AppWorld"
    module_name = "appworld"
    version = "pin-required"


class BFCLAdapter(PublicBenchmarkAdapter):
    name = "BFCL"
    module_name = "gorilla"

    def __init__(self, version: str = "v3") -> None:
        if version not in {"v3", "v4"}:
            raise ValueError("BFCL version must be v3 or v4")
        self.version = version


class ALFWorldAdapter(PublicBenchmarkAdapter):
    name = "ALFWorld"
    module_name = "alfworld"
    version = "pin-required"


class EvoAgentBenchAdapter(PublicBenchmarkAdapter):
    name = "EvoAgentBench"
    module_name = "evoagentbench"
    version = "optional"
