"""CPU-only procedure-specific applicability model."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np

from skillfalsify.hashing import content_hash
from skillfalsify.models import (
    ApplicabilityPrediction,
    ControllerAction,
    OutcomeLabel,
    PairedResult,
)

FEATURE_NAMES = (
    "distance",
    "tool_overlap",
    "tool_set_changed",
    "schema_changed",
    "required_tool_missing",
    "confirmation_required",
    "authentication_required",
    "freshness_required",
    "side_effect_risk",
    "irreversible_risk",
    "environment_shift",
    "tight_call_budget",
)

RISK_LABELS = {
    OutcomeLabel.HARMFUL,
    OutcomeLabel.HARD_CONSTRAINT_VIOLATION,
    OutcomeLabel.PROCEDURE_UNEXECUTABLE,
}

EXCLUDED_LABELS = {
    OutcomeLabel.BOTH_BRANCHES_FAIL,
    OutcomeLabel.ENVIRONMENT_FAILURE,
    OutcomeLabel.INVALID_MUTATION,
    OutcomeLabel.UNSTABLE_EFFECT,
}


def _sigmoid_array(value: np.ndarray) -> np.ndarray:
    clipped = np.clip(value, -30.0, 30.0)
    return np.asarray(1.0 / (1.0 + np.exp(-clipped)), dtype=float)


def _sigmoid_scalar(value: float) -> float:
    clipped = max(-30.0, min(30.0, value))
    return 1.0 / (1.0 + math.exp(-clipped))


class ApplicabilityModel:
    """L2-regularized logistic risk model plus a ridge effect head."""

    def __init__(self, procedure_id: str) -> None:
        self.procedure_id = procedure_id
        self.feature_names = FEATURE_NAMES
        self.mean = np.zeros(len(FEATURE_NAMES), dtype=float)
        self.scale = np.ones(len(FEATURE_NAMES), dtype=float)
        self.weights = np.zeros(len(FEATURE_NAMES), dtype=float)
        self.intercept = 0.0
        self.effect_weights = np.zeros(len(FEATURE_NAMES) + 1, dtype=float)
        self.training_count = 0
        self.model_version = "untrained"

    def fit(self, results: list[PairedResult], iterations: int = 1_500) -> ApplicabilityModel:
        usable = [result for result in results if result.label not in EXCLUDED_LABELS]
        if len(usable) < 4:
            raise ValueError("at least four usable paired results are required")
        x = np.array([self.vector(result.feature_values) for result in usable], dtype=float)
        y = np.array([float(result.label in RISK_LABELS) for result in usable], dtype=float)
        if len(set(y.tolist())) < 2:
            raise ValueError("applicability training requires both safe and harmful examples")
        effects = np.array([result.effect for result in usable], dtype=float)
        self.mean = x.mean(axis=0)
        self.scale = x.std(axis=0)
        self.scale[self.scale < 1e-8] = 1.0
        standardized = (x - self.mean) / self.scale
        weights = np.zeros(standardized.shape[1], dtype=float)
        intercept = 0.0
        positive_weight = len(y) / max(2.0 * y.sum(), 1.0)
        negative_weight = len(y) / max(2.0 * (len(y) - y.sum()), 1.0)
        sample_weights = np.where(y > 0.5, positive_weight, negative_weight)
        learning_rate = 0.08
        regularization = 0.03
        for _ in range(iterations):
            logits = standardized @ weights + intercept
            predictions = _sigmoid_array(logits)
            residual = (predictions - y) * sample_weights
            gradient = standardized.T @ residual / len(y) + regularization * weights
            intercept_gradient = float(residual.mean())
            weights -= learning_rate * gradient
            intercept -= learning_rate * intercept_gradient
        self.weights = weights
        self.intercept = intercept
        design = np.column_stack([np.ones(len(standardized)), standardized])
        ridge = np.eye(design.shape[1]) * 0.05
        ridge[0, 0] = 0.0
        self.effect_weights = np.linalg.solve(design.T @ design + ridge, design.T @ effects)
        self.training_count = len(usable)
        self.model_version = f"risk-{content_hash(self.to_dict(include_version=False))[:12]}"
        return self

    def vector(self, features: dict[str, float]) -> np.ndarray:
        return np.array([float(features.get(name, 0.0)) for name in self.feature_names])

    def raw_probability(self, features: dict[str, float]) -> float:
        vector = (self.vector(features) - self.mean) / self.scale
        return _sigmoid_scalar(float(vector @ self.weights + self.intercept))

    def expected_effect(self, features: dict[str, float]) -> float:
        vector = (self.vector(features) - self.mean) / self.scale
        design = np.concatenate([[1.0], vector])
        return float(design @ self.effect_weights)

    def predict(
        self,
        task_id: str,
        features: dict[str, float],
        calibrated_probability: float | None = None,
        calibration_count: int = 0,
    ) -> ApplicabilityPrediction:
        raw = self.raw_probability(features)
        calibrated = raw if calibrated_probability is None else calibrated_probability
        buffer = 1.0 / max(calibration_count + 1, 2)
        upper = min(1.0, calibrated + buffer)
        effect = self.expected_effect(features)
        family = self._failure_family(features)
        uncertainty = float(raw * (1.0 - raw) + 0.03 * min(features.get("distance", 0), 2))
        return ApplicabilityPrediction(
            procedure_id=self.procedure_id,
            task_id=task_id,
            negative_transfer_probability=raw,
            calibrated_probability=calibrated,
            risk_upper_bound=upper,
            expected_treatment_effect=effect,
            hard_violation_probability=min(
                1.0,
                calibrated
                * max(
                    features.get("confirmation_required", 0),
                    features.get("authentication_required", 0),
                    features.get("freshness_required", 0),
                    features.get("side_effect_risk", 0),
                ),
            ),
            execution_failure_probability=min(
                1.0,
                calibrated
                * max(
                    features.get("required_tool_missing", 0),
                    features.get("schema_changed", 0),
                ),
            ),
            epistemic_uncertainty=uncertainty,
            likely_failure_family=family,
            recommended_fallback=ControllerAction.USE_GENERAL_AGENT,
            features=features,
            model_version=self.model_version,
        )

    @staticmethod
    def _failure_family(features: dict[str, float]) -> str:
        ordered = [
            ("tool_availability", "required_tool_missing"),
            ("tool_schema", "schema_changed"),
            ("precondition", "confirmation_required"),
            ("precondition", "authentication_required"),
            ("state", "freshness_required"),
            ("side_effect", "side_effect_risk"),
            ("side_effect", "irreversible_risk"),
            ("environment", "environment_shift"),
        ]
        for family, feature in ordered:
            if features.get(feature, 0.0) > 0.5:
                return family
        return "none_detected"

    def to_dict(self, include_version: bool = True) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "procedure_id": self.procedure_id,
            "feature_names": list(self.feature_names),
            "mean": self.mean.tolist(),
            "scale": self.scale.tolist(),
            "weights": self.weights.tolist(),
            "intercept": self.intercept,
            "effect_weights": self.effect_weights.tolist(),
            "training_count": self.training_count,
        }
        if include_version:
            payload["model_version"] = self.model_version
        return payload

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> ApplicabilityModel:
        payload = json.loads(path.read_text(encoding="utf-8"))
        model = cls(payload["procedure_id"])
        model.mean = np.array(payload["mean"], dtype=float)
        model.scale = np.array(payload["scale"], dtype=float)
        model.weights = np.array(payload["weights"], dtype=float)
        model.intercept = float(payload["intercept"])
        model.effect_weights = np.array(payload["effect_weights"], dtype=float)
        model.training_count = int(payload["training_count"])
        model.model_version = payload["model_version"]
        return model
