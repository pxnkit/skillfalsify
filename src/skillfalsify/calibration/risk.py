"""Probability calibration and finite-sample selective risk control."""

from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np

from skillfalsify.hashing import content_hash
from skillfalsify.models import CalibrationRecord


def _sigmoid(value: np.ndarray) -> np.ndarray:
    clipped = np.clip(value, -30.0, 30.0)
    return np.asarray(1.0 / (1.0 + np.exp(-clipped)), dtype=float)


class PlattCalibrator:
    def __init__(self) -> None:
        self.slope = 1.0
        self.intercept = 0.0

    def fit(self, scores: list[float], labels: list[int]) -> PlattCalibrator:
        if len(scores) != len(labels) or len(scores) < 4:
            raise ValueError("Platt calibration requires aligned samples")
        x = np.array(scores, dtype=float)
        y = np.array(labels, dtype=float)
        slope = 1.0
        intercept = 0.0
        for _ in range(1_000):
            prediction = _sigmoid(slope * x + intercept)
            residual = prediction - y
            slope -= 0.08 * float(np.mean(residual * x))
            intercept -= 0.08 * float(np.mean(residual))
        self.slope = slope
        self.intercept = intercept
        return self

    def transform(self, scores: list[float] | np.ndarray) -> list[float]:
        values = np.array(scores, dtype=float)
        return [float(value) for value in _sigmoid(self.slope * values + self.intercept)]


class IsotonicCalibrator:
    """Monotone probability calibration using the pool-adjacent-violators algorithm."""

    def __init__(self) -> None:
        self.boundaries: list[float] = []
        self.values: list[float] = []

    def fit(self, scores: list[float], labels: list[int]) -> IsotonicCalibrator:
        if len(scores) != len(labels) or not scores:
            raise ValueError("isotonic calibration requires aligned samples")
        pairs = sorted(zip(scores, labels, strict=True))
        blocks: list[list[float]] = []
        for score, label in pairs:
            blocks.append([score, score, float(label), 1.0])
            while len(blocks) >= 2 and blocks[-2][2] / blocks[-2][3] > blocks[-1][2] / blocks[-1][3]:
                right = blocks.pop()
                left = blocks.pop()
                blocks.append(
                    [
                        left[0],
                        right[1],
                        left[2] + right[2],
                        left[3] + right[3],
                    ]
                )
        self.boundaries = [block[1] for block in blocks]
        self.values = [block[2] / block[3] for block in blocks]
        return self

    def transform(self, scores: list[float]) -> list[float]:
        transformed: list[float] = []
        for score in scores:
            index = next(
                (index for index, boundary in enumerate(self.boundaries) if score <= boundary),
                len(self.boundaries) - 1,
            )
            transformed.append(self.values[index])
        return transformed


def wilson_upper(errors: int, total: int, delta: float) -> float:
    if total == 0:
        return 1.0
    z = NormalDist().inv_cdf(1.0 - delta)
    proportion = errors / total
    denominator = 1.0 + z * z / total
    center = proportion + z * z / (2.0 * total)
    spread = z * math.sqrt(
        proportion * (1.0 - proportion) / total + z * z / (4.0 * total * total)
    )
    return min(1.0, (center + spread) / denominator)


class ConformalRiskCalibrator:
    """Chooses the largest accepted risk threshold with a one-sided risk bound.

    The registered guarantee applies only to exchangeable samples from the same
    MiniSkillFalsify operator mixture. Operator holdout and environment shift are
    reported as empirical OOD evaluations without this guarantee.
    """

    def fit(
        self,
        scores: list[float],
        labels: list[int],
        target_risk: float = 0.25,
        delta: float = 0.1,
        exchangeability_scope: str = "mini_skillfalsify/v1 registered operator mixture",
    ) -> CalibrationRecord:
        if len(scores) != len(labels) or len(scores) < 4:
            raise ValueError("risk calibration requires at least four aligned samples")
        candidates = sorted(set(float(score) for score in scores))
        best = (-1.0, 0, 0, 1.0)
        for threshold in candidates:
            accepted = [label for score, label in zip(scores, labels, strict=True) if score <= threshold]
            errors = sum(accepted)
            upper = wilson_upper(errors, len(accepted), delta)
            if accepted and upper <= target_risk and len(accepted) > best[1]:
                best = (threshold, len(accepted), errors, upper)
        if best[0] < 0:
            threshold = max(0.0, min(scores) - 1e-6)
            accepted_count = error_count = 0
            upper = 1.0
        else:
            threshold, accepted_count, error_count, upper = best
        coverage = accepted_count / len(scores)
        empirical = error_count / accepted_count if accepted_count else 0.0
        payload = {
            "scores": [round(score, 10) for score in scores],
            "labels": labels,
            "target": target_risk,
            "delta": delta,
            "scope": exchangeability_scope,
        }
        return CalibrationRecord(
            calibration_id=f"cal-{content_hash(payload)[:12]}",
            method="conformal_risk_control",
            sample_count=len(scores),
            target_risk=target_risk,
            confidence_delta=delta,
            risk_threshold=threshold,
            empirical_risk=empirical,
            risk_upper_bound=upper,
            coverage=coverage,
            exchangeability_scope=exchangeability_scope,
            guarantee_available=accepted_count > 0,
        )

    @staticmethod
    def mark_shift(record: CalibrationRecord, reason: str) -> CalibrationRecord:
        shifted = record.model_copy(deep=True)
        shifted.guarantee_available = False
        shifted.shift_reason = reason
        return shifted
