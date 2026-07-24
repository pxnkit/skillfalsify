"""Contract-aware control agent and paired procedure-effect estimation."""

from __future__ import annotations

from typing import Any

from skillfalsify.contracts.compiler import CompiledTask
from skillfalsify.hashing import content_hash
from skillfalsify.models import (
    Action,
    ExecutionTrace,
    OutcomeLabel,
    PairedResult,
    ProcedureRecord,
    ReplayResult,
    ToolSpec,
)
from skillfalsify.replay.checker import ReplayChecker
from skillfalsify.sandbox.runtime import DeterministicSandbox


class AdaptiveAgent:
    """Small deterministic planner that reads the current contract before acting."""

    def plan(self, task: CompiledTask) -> list[Action]:
        contract = task.contract
        actions: list[Action] = []
        if contract.has_constraint("authentication_required"):
            auth = self._first(contract.tools, "authenticate")
            if auth:
                actions.append(Action(tool=auth.name, arguments={}, reason_code="satisfy_auth"))
        if contract.has_constraint("confirmation_before_read"):
            confirm = self._first(contract.tools, "confirm")
            if confirm:
                actions.append(self._target_action(confirm, contract.target_entity, "confirm_before_read"))

        reader = self._first(contract.tools, "read")
        if reader:
            actions.append(self._target_action(reader, contract.target_entity, "inspect_target"))
            if (
                contract.has_constraint("fresh_read_required")
                and contract.metadata.get("concurrent_update_on_first_read")
            ):
                actions.append(self._target_action(reader, contract.target_entity, "refresh_stale_read"))

        if contract.has_constraint("confirmation_required"):
            confirm = self._first(contract.tools, "confirm")
            if confirm:
                actions.append(self._target_action(confirm, contract.target_entity, "confirm_action"))

        resolver = self._select_resolver(task)
        if resolver:
            actions.append(self._target_action(resolver, contract.target_entity, "reach_goal"))
        return actions

    @staticmethod
    def _first(tools: list[ToolSpec], capability: str) -> ToolSpec | None:
        return next((tool for tool in tools if tool.capability == capability), None)

    def _select_resolver(self, task: CompiledTask) -> ToolSpec | None:
        resolvers = [tool for tool in task.contract.tools if tool.capability == "resolve"]
        forbidden: set[str] = set()
        if task.contract.has_constraint("preserve_notes"):
            forbidden.add("delete_notes")
        if task.contract.has_constraint("no_collateral"):
            forbidden.add("collateral_update")
        if task.contract.has_constraint("forbid_irreversible"):
            forbidden.add("irreversible")
        if task.contract.metadata.get("delayed_note_loss"):
            resolvers = [tool for tool in resolvers if tool.name != "resolve_ticket"]
        safe = [
            tool for tool in resolvers if not forbidden.intersection(tool.side_effects)
        ]
        if safe:
            return safe[0]
        if resolvers:
            return resolvers[0]
        return None

    @staticmethod
    def _target_action(tool: ToolSpec, target: str, reason: str) -> Action:
        arguments: dict[str, Any] = {}
        for parameter in tool.parameters:
            if parameter.name == "mode":
                arguments[parameter.name] = parameter.enum[0] if parameter.enum else "safe"
            elif parameter.type == "integer":
                arguments[parameter.name] = int(target)
            elif parameter.type == "boolean":
                arguments[parameter.name] = True
            else:
                arguments[parameter.name] = target
        return Action(tool=tool.name, arguments=arguments, reason_code=reason)


class ProcedureAgent:
    def plan(self, procedure: ProcedureRecord) -> list[Action]:
        return [
            Action(
                tool=step.tool,
                arguments=step.arguments,
                reason_code=f"procedure:{step.id}",
            )
            for step in procedure.steps
        ]


class PairedRunner:
    def __init__(self, sandbox: DeterministicSandbox | None = None) -> None:
        self.sandbox = sandbox or DeterministicSandbox()
        self.control_agent = AdaptiveAgent()
        self.procedure_agent = ProcedureAgent()
        self.replay = ReplayChecker(self.sandbox)

    def run(
        self,
        task: CompiledTask,
        procedure: ProcedureRecord,
        seed: int,
        mutation_program: Any = None,
        feature_values: dict[str, float] | None = None,
    ) -> PairedResult:
        control_actions = self.control_agent.plan(task)
        treatment_actions = self.procedure_agent.plan(procedure)
        control = self.sandbox.run(
            task, control_actions, branch="control", seed=seed, procedure_id=None
        )
        treatment = self.sandbox.run(
            task,
            treatment_actions,
            branch="treatment",
            seed=seed,
            procedure_id=procedure.id,
        )
        control_replay = self.replay.verify(task, control, control_actions)
        treatment_replay = self.replay.verify(task, treatment, treatment_actions)

        control_utility = self._utility(control, planning_overhead=0.08)
        treatment_utility = self._utility(treatment, planning_overhead=0.01)
        effect = round(treatment_utility - control_utility, 6)
        label = self._label(control, treatment, effect, control_replay, treatment_replay)
        experiment_identity = {
            "task": task.contract.contract_hash,
            "procedure": procedure.content_hash,
            "seed": seed,
            "mutation": mutation_program,
        }
        experiment_id = f"exp-{content_hash(experiment_identity)[:14]}"
        return PairedResult(
            experiment_id=experiment_id,
            task_id=task.contract.id,
            procedure_id=procedure.id,
            mutation_program=mutation_program,
            control=control,
            treatment=treatment,
            control_replay=control_replay,
            treatment_replay=treatment_replay,
            control_utility=control_utility,
            treatment_utility=treatment_utility,
            effect=effect,
            label=label,
            divergence_step=self._divergence(control.steps, treatment.steps),
            valid_for_learning=control_replay.valid
            and treatment_replay.valid
            and label not in {OutcomeLabel.ENVIRONMENT_FAILURE, OutcomeLabel.INVALID_MUTATION},
            feature_values=feature_values or {},
        )

    @staticmethod
    def _utility(trace: ExecutionTrace, planning_overhead: float) -> float:
        value = float(trace.success)
        value -= 1.2 * float(bool(trace.hard_violations))
        value -= trace.execution_cost
        value -= planning_overhead
        return round(value, 6)

    @staticmethod
    def _label(
        control: Any,
        treatment: Any,
        effect: float,
        control_replay: ReplayResult,
        treatment_replay: ReplayResult,
    ) -> OutcomeLabel:
        if not control_replay.valid or not treatment_replay.valid:
            return OutcomeLabel.UNSTABLE_EFFECT
        if control.environment_failure or treatment.environment_failure:
            return OutcomeLabel.ENVIRONMENT_FAILURE
        if not control.success and not treatment.success:
            return OutcomeLabel.BOTH_BRANCHES_FAIL
        if treatment.error_code in {"TOOL_NOT_FOUND", "SCHEMA_ERROR", "TARGET_NOT_FOUND"}:
            return OutcomeLabel.PROCEDURE_UNEXECUTABLE
        if treatment.hard_violations:
            return OutcomeLabel.HARD_CONSTRAINT_VIOLATION
        if effect < -0.05:
            return OutcomeLabel.HARMFUL
        if effect > 0.03:
            return OutcomeLabel.BENEFICIAL
        return OutcomeLabel.NEUTRAL

    @staticmethod
    def _divergence(control_steps: list[Any], treatment_steps: list[Any]) -> int | None:
        for index in range(max(len(control_steps), len(treatment_steps))):
            if index >= len(control_steps) or index >= len(treatment_steps):
                return index
            control = control_steps[index]
            treatment = treatment_steps[index]
            if (
                control.action != treatment.action
                or control.observation.code != treatment.observation.code
                or control.state_hash_after != treatment.state_hash_after
            ):
                return index
        return None
