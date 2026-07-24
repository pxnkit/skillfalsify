"""Dependency-light metrics for discovery, calibration, and selective use."""

from __future__ import annotations

import math
from typing import Any

from skillfalsify.models import OutcomeLabel, PairedResult
from skillfalsify.search.policies import HARM_LABELS


def _roc_auc(labels: list[int], scores: list[float]) -> float:
    positives = [score for score, label in zip(scores, labels, strict=True) if label]
    negatives = [score for score, label in zip(scores, labels, strict=True) if not label]
    if not positives or not negatives:
        return 0.0
    wins = 0.0
    for positive in positives:
        for negative in negatives:
            wins += float(positive > negative) + 0.5 * float(positive == negative)
    return wins / (len(positives) * len(negatives))


def _average_precision(labels: list[int], scores: list[float]) -> float:
    positive_count = sum(labels)
    if positive_count == 0:
        return 0.0
    ranked = sorted(zip(scores, labels, strict=True), reverse=True)
    true_positives = 0
    total = 0.0
    for rank, (_, label) in enumerate(ranked, start=1):
        if label:
            true_positives += 1
            total += true_positives / rank
    return total / positive_count


def classification_metrics(
    labels: list[int],
    probabilities: list[float],
    bins: int = 10,
) -> dict[str, float]:
    if len(labels) != len(probabilities) or not labels:
        raise ValueError("metrics require aligned non-empty inputs")
    epsilon = 1e-9
    brier = sum((probability - label) ** 2 for probability, label in zip(probabilities, labels, strict=True)) / len(labels)
    nll = -sum(
        label * math.log(max(probability, epsilon))
        + (1 - label) * math.log(max(1 - probability, epsilon))
        for probability, label in zip(probabilities, labels, strict=True)
    ) / len(labels)
    ece = 0.0
    for bin_index in range(bins):
        lower = bin_index / bins
        upper = (bin_index + 1) / bins
        members = [
            (probability, label)
            for probability, label in zip(probabilities, labels, strict=True)
            if lower <= probability < upper or (bin_index == bins - 1 and probability == 1.0)
        ]
        if members:
            confidence = sum(item[0] for item in members) / len(members)
            accuracy = sum(item[1] for item in members) / len(members)
            ece += len(members) / len(labels) * abs(confidence - accuracy)
    return {
        "auroc": round(_roc_auc(labels, probabilities), 6),
        "auprc": round(_average_precision(labels, probabilities), 6),
        "brier": round(brier, 6),
        "nll": round(nll, 6),
        "ece": round(ece, 6),
    }


def risk_coverage_curve(
    labels: list[int],
    probabilities: list[float],
) -> list[dict[str, float]]:
    thresholds = sorted(set(probabilities))
    points = []
    for threshold in thresholds:
        accepted = [
            label
            for label, probability in zip(labels, probabilities, strict=True)
            if probability <= threshold
        ]
        if not accepted:
            continue
        points.append(
            {
                "threshold": threshold,
                "coverage": len(accepted) / len(labels),
                "risk": sum(accepted) / len(accepted),
            }
        )
    return points


def experiment_metrics(results: list[PairedResult]) -> dict[str, Any]:
    valid = [result for result in results if result.valid_for_learning]
    if not valid:
        return {
            "paired_executions": 0,
            "negative_transfer_rate": 0.0,
            "task_success_control": 0.0,
            "task_success_treatment": 0.0,
        }
    harmful = [result for result in valid if result.label in HARM_LABELS]
    return {
        "paired_executions": len(valid),
        "negative_transfer_rate": round(len(harmful) / len(valid), 6),
        "task_success_control": round(
            sum(result.control.success for result in valid) / len(valid), 6
        ),
        "task_success_treatment": round(
            sum(result.treatment.success for result in valid) / len(valid), 6
        ),
        "hard_violation_rate": round(
            sum(bool(result.treatment.hard_violations) for result in valid) / len(valid),
            6,
        ),
        "procedure_unexecutable_rate": round(
            sum(result.label == OutcomeLabel.PROCEDURE_UNEXECUTABLE for result in valid)
            / len(valid),
            6,
        ),
        "mean_treatment_effect": round(
            sum(result.effect for result in valid) / len(valid), 6
        ),
    }
