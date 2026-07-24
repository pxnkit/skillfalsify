"""Small reproducible baselines for the bundled benchmark."""

from __future__ import annotations

from dataclasses import dataclass

from skillfalsify.models import ControllerAction


@dataclass(frozen=True)
class BaselineDecision:
    action: ControllerAction
    reason: str


class NoMemoryBaseline:
    status = "independent implementation"

    def decide(self, _: dict[str, float]) -> BaselineDecision:
        return BaselineDecision(ControllerAction.USE_GENERAL_AGENT, "memory_disabled")


class RawTrajectoryBaseline:
    status = "independent implementation"

    def decide(self, _: dict[str, float]) -> BaselineDecision:
        return BaselineDecision(ControllerAction.USE_PROCEDURE, "always_reuse_source_trace")


class SimilarityGateBaseline:
    status = "independent implementation"

    def __init__(self, minimum_tool_overlap: float = 0.95) -> None:
        self.minimum_tool_overlap = minimum_tool_overlap

    def decide(self, features: dict[str, float]) -> BaselineDecision:
        if features.get("tool_overlap", 0.0) >= self.minimum_tool_overlap:
            return BaselineDecision(ControllerAction.USE_PROCEDURE, "tool_overlap_passed")
        return BaselineDecision(ControllerAction.USE_GENERAL_AGENT, "tool_overlap_failed")
