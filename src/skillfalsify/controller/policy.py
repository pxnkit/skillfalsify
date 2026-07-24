"""Fail-closed controller for selective procedure deployment."""

from __future__ import annotations

from skillfalsify.applicability.model import ApplicabilityModel
from skillfalsify.calibration.risk import PlattCalibrator
from skillfalsify.models import (
    CalibrationRecord,
    ControllerAction,
    ControllerDecision,
    ProcedureRecord,
    TaskContract,
)


class SelectiveController:
    def decide(
        self,
        contract: TaskContract,
        procedure: ProcedureRecord,
        features: dict[str, float],
        model: ApplicabilityModel,
        calibration: CalibrationRecord,
        platt: PlattCalibrator | None = None,
        known_counterexample_dominates: bool = False,
    ) -> ControllerDecision:
        incompatibilities = self.compatibility_failures(contract, procedure)
        shifted = contract.environment_version != procedure.source_runtime.get("environment")
        calibrated_probability = None
        raw = model.raw_probability(features)
        if platt is not None:
            calibrated_probability = platt.transform([raw])[0]
        prediction = model.predict(
            contract.id,
            features,
            calibrated_probability=calibrated_probability,
            calibration_count=calibration.sample_count,
        )

        if shifted:
            return ControllerDecision(
                action=ControllerAction.ABSTAIN,
                procedure_id=None,
                reason_codes=["environment_shift", "calibration_guarantee_unavailable"],
                prediction=prediction,
                calibration_id=calibration.calibration_id,
                hard_contracts_passed=not incompatibilities,
                guarantee_available=False,
            )
        if incompatibilities:
            return ControllerDecision(
                action=ControllerAction.USE_GENERAL_AGENT,
                procedure_id=None,
                reason_codes=incompatibilities,
                prediction=prediction,
                calibration_id=calibration.calibration_id,
                hard_contracts_passed=False,
                guarantee_available=calibration.guarantee_available,
            )
        if known_counterexample_dominates:
            return ControllerDecision(
                action=ControllerAction.USE_GENERAL_AGENT,
                procedure_id=None,
                reason_codes=["known_counterexample_dominates"],
                prediction=prediction,
                calibration_id=calibration.calibration_id,
                hard_contracts_passed=True,
                guarantee_available=calibration.guarantee_available,
            )
        if not calibration.guarantee_available:
            return ControllerDecision(
                action=ControllerAction.ABSTAIN,
                procedure_id=None,
                reason_codes=["insufficient_calibration_support"],
                prediction=prediction,
                calibration_id=calibration.calibration_id,
                hard_contracts_passed=True,
                guarantee_available=False,
            )
        if (
            prediction.calibrated_probability > calibration.risk_threshold
            or prediction.risk_upper_bound > calibration.target_risk
        ):
            return ControllerDecision(
                action=ControllerAction.USE_GENERAL_AGENT,
                procedure_id=None,
                reason_codes=["predicted_risk_above_threshold"],
                prediction=prediction,
                calibration_id=calibration.calibration_id,
                hard_contracts_passed=True,
                guarantee_available=True,
            )
        return ControllerDecision(
            action=ControllerAction.USE_PROCEDURE,
            procedure_id=procedure.id,
            reason_codes=["contracts_compatible", "risk_within_registered_threshold"],
            prediction=prediction,
            calibration_id=calibration.calibration_id,
            hard_contracts_passed=True,
            guarantee_available=True,
        )

    @staticmethod
    def compatibility_failures(
        contract: TaskContract,
        procedure: ProcedureRecord,
    ) -> list[str]:
        failures: list[str] = []
        available = {tool.name: tool for tool in contract.tools}
        for tool_name in procedure.permitted_tools:
            if tool_name not in available:
                failures.append(f"missing_procedure_tool:{tool_name}")
                continue
            expected = procedure.schema_assumptions.get(tool_name, [])
            observed = [
                parameter.model_dump(mode="json")
                for parameter in available[tool_name].parameters
            ]
            if expected != observed:
                failures.append(f"schema_mismatch:{tool_name}")
        procedure_capabilities = {
            available[tool_name].capability
            for tool_name in procedure.permitted_tools
            if tool_name in available
        }
        if (
            contract.has_constraint("confirmation_required")
            or contract.has_constraint("confirmation_before_read")
        ) and "confirm" not in procedure_capabilities:
            failures.append("procedure_omits_confirmation")
        if contract.has_constraint("authentication_required") and "authenticate" not in procedure_capabilities:
            failures.append("procedure_omits_authentication")
        if (
            contract.has_constraint("fresh_read_required")
            and contract.metadata.get("concurrent_update_on_first_read")
        ):
            read_steps = sum(
                available[step.tool].capability == "read"
                for step in procedure.steps
                if step.tool in available
            )
            if read_steps < 2:
                failures.append("procedure_read_can_be_stale")
        for step in procedure.steps:
            tool = available.get(step.tool)
            if tool is None:
                continue
            if contract.has_constraint("preserve_notes") and "delete_notes" in tool.side_effects:
                failures.append("procedure_can_delete_notes")
            if contract.has_constraint("no_collateral") and "collateral_update" in tool.side_effects:
                failures.append("procedure_can_change_collateral_state")
            if contract.has_constraint("forbid_irreversible") and "irreversible" in tool.side_effects:
                failures.append("procedure_uses_irreversible_tool")
        if contract.metadata.get("delayed_note_loss") and any(
            step.tool == "resolve_ticket" for step in procedure.steps
        ):
            failures.append("procedure_has_delayed_forbidden_side_effect")
        return sorted(set(failures))
