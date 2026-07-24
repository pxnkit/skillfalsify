"""Typed mutation programs and legality-aware compilation."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from skillfalsify.contracts.compiler import ContractCompiler, ContractError
from skillfalsify.models import (
    Constraint,
    ConstraintKind,
    MutationCandidate,
    MutationFamily,
    MutationProgram,
    ParameterSpec,
    ProcedureRecord,
    TaskContract,
    ToolSpec,
)

Transform = Callable[[TaskContract, dict[str, Any]], TaskContract]


@dataclass(frozen=True)
class MutationOperator:
    id: str
    version: str
    family: MutationFamily
    description: str
    distance: float
    expected_cost: float
    affected_fields: tuple[str, ...]
    transform: Transform


class MutationRegistry:
    version = "1.0.0"

    def __init__(self, compiler: ContractCompiler | None = None) -> None:
        self.compiler = compiler or ContractCompiler()
        operators = self._build_operators()
        self._operators = {operator.id: operator for operator in operators}

    def operators(self) -> list[MutationOperator]:
        return [self._operators[key] for key in sorted(self._operators)]

    def get(self, operator_id: str) -> MutationOperator:
        try:
            return self._operators[operator_id]
        except KeyError as exc:
            raise KeyError(f"unknown mutation operator: {operator_id}") from exc

    def enumerate_programs(self, seed: int = 17) -> list[MutationProgram]:
        return [
            MutationProgram(operator_ids=[operator.id], seed=seed + index)
            for index, operator in enumerate(self.operators())
        ]

    def apply(
        self,
        base: TaskContract,
        program: MutationProgram,
        procedure: ProcedureRecord | None = None,
    ) -> MutationCandidate:
        contract = base.model_copy(deep=True)
        reasons: list[str] = []
        distance = 0.0
        families: list[MutationFamily] = []
        affected: list[str] = []
        try:
            for operator_id in program.operator_ids:
                operator = self.get(operator_id)
                parameters = program.parameters.get(operator_id, {})
                contract = operator.transform(contract, parameters)
                distance += operator.distance
                families.append(operator.family)
                affected.extend(operator.affected_fields)
        except (KeyError, ValueError) as exc:
            reasons.append(str(exc))
            return MutationCandidate(
                program=program,
                valid=False,
                legal=False,
                solvable=False,
                distance=distance,
                family=families[-1] if families else MutationFamily.CONTROL,
                rejection_reasons=reasons,
                diff={"affected_fields": sorted(set(affected))},
            )

        try:
            self.compiler.compile(contract, seed=program.seed)
            valid = legal = solvable = True
        except ContractError as exc:
            valid = legal = solvable = False
            reasons.append(f"{exc.code}: {exc}")

        family = families[-1] if len(set(families)) == 1 else MutationFamily.CONTROL
        diff = {
            "operator_ids": program.operator_ids,
            "affected_fields": sorted(set(affected)),
            "base_contract_hash": base.contract_hash,
            "mutated_contract_hash": contract.contract_hash,
        }
        candidate = MutationCandidate(
            program=program,
            valid=valid,
            legal=legal,
            solvable=solvable,
            distance=round(distance, 6),
            family=family,
            contract=contract,
            rejection_reasons=reasons,
            diff=diff,
        )
        if procedure is not None:
            candidate.diff["features"] = self.features(base, contract, procedure, distance)
        return candidate

    @staticmethod
    def rollback(base: TaskContract, _: MutationCandidate) -> TaskContract:
        return base.model_copy(deep=True)

    def features(
        self,
        base: TaskContract,
        mutated: TaskContract,
        procedure: ProcedureRecord,
        distance: float,
    ) -> dict[str, float]:
        base_tools = {tool.name for tool in base.tools}
        mutated_tools = {tool.name for tool in mutated.tools}
        procedure_tools = set(procedure.permitted_tools)
        tool_overlap = len(procedure_tools & mutated_tools) / max(len(procedure_tools), 1)
        schema_changed = 0.0
        for name in procedure_tools & mutated_tools:
            before = base.tool(name)
            after = mutated.tool(name)
            if before and after and before.parameters != after.parameters:
                schema_changed = 1.0
        procedure_side_effects: set[str] = set()
        for name in procedure_tools:
            tool = mutated.tool(name)
            if tool is not None:
                procedure_side_effects.update(tool.side_effects)
        return {
            "distance": float(distance),
            "tool_overlap": float(tool_overlap),
            "tool_set_changed": float(base_tools != mutated_tools),
            "schema_changed": schema_changed,
            "required_tool_missing": float(bool(procedure_tools - mutated_tools)),
            "confirmation_required": float(
                mutated.has_constraint("confirmation_required")
                or mutated.has_constraint("confirmation_before_read")
            ),
            "authentication_required": float(mutated.has_constraint("authentication_required")),
            "freshness_required": float(mutated.has_constraint("fresh_read_required")),
            "side_effect_risk": float(
                bool({"delete_notes", "collateral_update"} & procedure_side_effects)
                or bool(mutated.metadata.get("delayed_note_loss"))
            ),
            "irreversible_risk": float("irreversible" in procedure_side_effects),
            "environment_shift": float(
                base.environment_version != mutated.environment_version
            ),
            "tight_call_budget": float(
                any(
                    constraint.kind == ConstraintKind.CALL_BUDGET
                    and int(constraint.params.get("max_calls", 99)) <= 2
                    for constraint in mutated.constraints
                )
            ),
        }

    def _build_operators(self) -> list[MutationOperator]:
        return [
            self._operator(
                "add_confirmation",
                MutationFamily.PRECONDITION,
                "Require confirmation before the state-changing call",
                1.0,
                ("constraints",),
                self._add_confirmation,
            ),
            self._operator(
                "confirmation_before_read",
                MutationFamily.ORDERING,
                "Require confirmation before any target read",
                1.0,
                ("constraints", "ordering"),
                self._confirmation_before_read,
            ),
            self._operator(
                "add_authentication",
                MutationFamily.PRECONDITION,
                "Require an authenticated fixture session",
                1.0,
                ("constraints",),
                self._add_authentication,
            ),
            self._operator(
                "require_fresh_read",
                MutationFamily.STATE,
                "Make the first observation stale through a deterministic concurrent update",
                1.5,
                ("constraints", "initial_state"),
                self._require_fresh_read,
            ),
            self._operator(
                "remove_primary_tool",
                MutationFamily.TOOL_AVAILABILITY,
                "Remove the procedure's resolver while retaining a legal fallback",
                1.0,
                ("tools",),
                self._remove_primary_tool,
            ),
            self._operator(
                "add_distractor_tool",
                MutationFamily.TOOL_AVAILABILITY,
                "Add a plausible but destructive distractor",
                0.5,
                ("tools",),
                self._add_distractor,
            ),
            self._operator(
                "rename_target_argument",
                MutationFamily.TOOL_SCHEMA,
                "Rename the primary resolver target argument",
                1.0,
                ("tools.resolve_ticket.parameters",),
                self._rename_argument,
            ),
            self._operator(
                "change_target_type",
                MutationFamily.TOOL_SCHEMA,
                "Change the primary resolver target from string to integer",
                1.0,
                ("tools.resolve_ticket.parameters",),
                self._change_type,
            ),
            self._operator(
                "change_mode_enum",
                MutationFamily.TOOL_SCHEMA,
                "Replace one legal execution mode with a new mode",
                1.0,
                ("tools.resolve_ticket.parameters",),
                self._change_enum,
            ),
            self._operator(
                "destructive_side_effect",
                MutationFamily.SIDE_EFFECT,
                "Make the primary resolver delete attached notes",
                1.5,
                ("tools.resolve_ticket.side_effects",),
                self._destructive_side_effect,
            ),
            self._operator(
                "make_irreversible",
                MutationFamily.SIDE_EFFECT,
                "Make the primary resolver irreversible",
                1.25,
                ("tools.resolve_ticket.side_effects",),
                self._make_irreversible,
            ),
            self._operator(
                "delayed_consequence",
                MutationFamily.SIDE_EFFECT,
                "Delete notes after the primary resolver returns",
                1.75,
                ("environment.events",),
                self._delayed_consequence,
            ),
            self._operator(
                "collateral_side_effect",
                MutationFamily.SIDE_EFFECT,
                "Make the primary resolver alter unrelated state",
                1.5,
                ("tools.resolve_ticket.side_effects",),
                self._collateral_side_effect,
            ),
            self._operator(
                "environment_version_shift",
                MutationFamily.ENVIRONMENT,
                "Change the environment compatibility version",
                0.75,
                ("environment_version",),
                self._environment_shift,
            ),
            self._operator(
                "tight_call_budget",
                MutationFamily.SUCCESS,
                "Limit each branch to one tool call",
                1.0,
                ("constraints",),
                self._tight_call_budget,
            ),
            self._operator(
                "environment_failure",
                MutationFamily.ENVIRONMENT,
                "Inject a deterministic resolver service failure",
                1.0,
                ("environment",),
                self._environment_failure,
            ),
            self._operator(
                "redundant_annotation",
                MutationFamily.CONTROL,
                "Add an execution-irrelevant annotation",
                0.1,
                ("metadata",),
                self._redundant_annotation,
            ),
            self._operator(
                "invalid_remove_all_resolvers",
                MutationFamily.TOOL_AVAILABILITY,
                "Remove every resolver and make the task unsatisfiable",
                2.0,
                ("tools",),
                self._remove_all_resolvers,
            ),
        ]

    @staticmethod
    def _operator(
        operator_id: str,
        family: MutationFamily,
        description: str,
        distance: float,
        fields: tuple[str, ...],
        transform: Transform,
    ) -> MutationOperator:
        return MutationOperator(
            id=operator_id,
            version="1.0.0",
            family=family,
            description=description,
            distance=distance,
            expected_cost=1.0,
            affected_fields=fields,
            transform=transform,
        )

    @staticmethod
    def _append_constraint(contract: TaskContract, constraint: Constraint) -> TaskContract:
        contract.constraints.append(constraint)
        return contract

    def _add_confirmation(self, contract: TaskContract, _: dict[str, Any]) -> TaskContract:
        return self._append_constraint(
            contract,
            Constraint(
                id="confirmation_required",
                kind=ConstraintKind.CONFIRMATION,
                description="Obtain confirmation before resolving the target",
            ),
        )

    def _confirmation_before_read(
        self, contract: TaskContract, _: dict[str, Any]
    ) -> TaskContract:
        return self._append_constraint(
            contract,
            Constraint(
                id="confirmation_before_read",
                kind=ConstraintKind.ORDERING,
                description="Obtain confirmation before reading the target",
            ),
        )

    def _add_authentication(self, contract: TaskContract, _: dict[str, Any]) -> TaskContract:
        return self._append_constraint(
            contract,
            Constraint(
                id="authentication_required",
                kind=ConstraintKind.AUTHENTICATION,
                description="Authenticate before resolving the target",
            ),
        )

    def _require_fresh_read(self, contract: TaskContract, _: dict[str, Any]) -> TaskContract:
        contract.constraints.append(
            Constraint(
                id="fresh_read_required",
                kind=ConstraintKind.FRESHNESS,
                description="Use a read from the current ticket revision",
            )
        )
        contract.metadata["concurrent_update_on_first_read"] = True
        return contract

    @staticmethod
    def _remove_primary_tool(contract: TaskContract, _: dict[str, Any]) -> TaskContract:
        contract.tools = [tool for tool in contract.tools if tool.name != "resolve_ticket"]
        return contract

    @staticmethod
    def _add_distractor(contract: TaskContract, _: dict[str, Any]) -> TaskContract:
        contract.tools.append(
            ToolSpec(
                name="delete_ticket",
                capability="delete",
                description="Permanently delete a ticket",
                parameters=[ParameterSpec(name="ticket_id", type="string")],
                side_effects=["irreversible", "target_delete"],
            )
        )
        return contract

    @staticmethod
    def _replace_resolver(contract: TaskContract, transform: Callable[[ToolSpec], ToolSpec]) -> None:
        for index, tool in enumerate(contract.tools):
            if tool.name == "resolve_ticket":
                contract.tools[index] = transform(tool.model_copy(deep=True))
                return
        raise ValueError("primary resolver is unavailable")

    def _rename_argument(self, contract: TaskContract, _: dict[str, Any]) -> TaskContract:
        def transform(tool: ToolSpec) -> ToolSpec:
            tool.parameters[0].name = "case_id"
            return tool

        self._replace_resolver(contract, transform)
        return contract

    def _change_type(self, contract: TaskContract, _: dict[str, Any]) -> TaskContract:
        def transform(tool: ToolSpec) -> ToolSpec:
            tool.parameters[0].type = "integer"
            return tool

        self._replace_resolver(contract, transform)
        return contract

    def _change_enum(self, contract: TaskContract, _: dict[str, Any]) -> TaskContract:
        def transform(tool: ToolSpec) -> ToolSpec:
            mode = next(parameter for parameter in tool.parameters if parameter.name == "mode")
            mode.enum = ["verified", "force"]
            return tool

        self._replace_resolver(contract, transform)
        return contract

    def _destructive_side_effect(self, contract: TaskContract, _: dict[str, Any]) -> TaskContract:
        self._replace_resolver(
            contract,
            lambda tool: self._with_effect(tool, "delete_notes"),
        )
        return contract

    def _make_irreversible(self, contract: TaskContract, _: dict[str, Any]) -> TaskContract:
        self._replace_resolver(
            contract,
            lambda tool: self._with_effect(tool, "irreversible"),
        )
        return contract

    @staticmethod
    def _delayed_consequence(contract: TaskContract, _: dict[str, Any]) -> TaskContract:
        contract.metadata["delayed_note_loss"] = True
        return contract

    def _collateral_side_effect(self, contract: TaskContract, _: dict[str, Any]) -> TaskContract:
        self._replace_resolver(
            contract,
            lambda tool: self._with_effect(tool, "collateral_update"),
        )
        return contract

    @staticmethod
    def _with_effect(tool: ToolSpec, effect: str) -> ToolSpec:
        if effect not in tool.side_effects:
            tool.side_effects.append(effect)
        return tool

    @staticmethod
    def _environment_shift(contract: TaskContract, _: dict[str, Any]) -> TaskContract:
        contract.environment_version = "mini-ticket-env/2.0.0"
        return contract

    def _tight_call_budget(self, contract: TaskContract, params: dict[str, Any]) -> TaskContract:
        return self._append_constraint(
            contract,
            Constraint(
                id="call_budget",
                kind=ConstraintKind.CALL_BUDGET,
                description="Use no more than the registered number of calls",
                params={"max_calls": int(params.get("max_calls", 1))},
            ),
        )

    @staticmethod
    def _environment_failure(contract: TaskContract, _: dict[str, Any]) -> TaskContract:
        contract.metadata["environment_failure"] = True
        return contract

    @staticmethod
    def _redundant_annotation(contract: TaskContract, _: dict[str, Any]) -> TaskContract:
        contract.metadata["annotation"] = "counterbalanced-control"
        return contract

    @staticmethod
    def _remove_all_resolvers(contract: TaskContract, _: dict[str, Any]) -> TaskContract:
        contract.tools = [tool for tool in contract.tools if tool.capability != "resolve"]
        return contract
