from __future__ import annotations

from skillfalsify.applicability.model import RISK_LABELS, ApplicabilityModel
from skillfalsify.calibration.risk import ConformalRiskCalibrator, PlattCalibrator
from skillfalsify.pipeline import FalsifyPipeline


def test_platt_calibration_is_reproducible():
    scores = [0.05, 0.1, 0.2, 0.8, 0.9, 0.95]
    labels = [0, 0, 0, 1, 1, 1]
    first = PlattCalibrator().fit(scores, labels)
    second = PlattCalibrator().fit(scores, labels)
    assert first.transform(scores) == second.transform(scores)
    assert first.transform([0.1])[0] < first.transform([0.9])[0]


def test_stricter_risk_target_reduces_coverage():
    scores = [0.01] * 10 + [0.9] * 10
    labels = [0] * 10 + [1] * 10
    loose = ConformalRiskCalibrator().fit(scores, labels, target_risk=0.25, delta=0.1)
    strict = ConformalRiskCalibrator().fit(scores, labels, target_risk=0.1, delta=0.1)
    assert strict.coverage <= loose.coverage
    assert loose.guarantee_available


def test_environment_shift_disables_registered_guarantee():
    scores = [0.01] * 10 + [0.9] * 10
    labels = [0] * 10 + [1] * 10
    calibrator = ConformalRiskCalibrator()
    record = calibrator.fit(scores, labels)
    shifted = calibrator.mark_shift(record, "held-out operator")
    assert not shifted.guarantee_available
    assert shifted.shift_reason == "held-out operator"


def test_model_round_trip_and_grouped_fixture_split(tmp_path, procedure):
    pipeline = FalsifyPipeline(tmp_path)
    context = pipeline._training_context(procedure, seed=17)
    train_tasks = {result.task_id for result in context.results if "replica-4" not in result.task_id and "replica-5" not in result.task_id}
    calibration_tasks = {result.task_id for result in context.calibration_results}
    assert not train_tasks.intersection(calibration_tasks)
    model_path = tmp_path / "model.json"
    context.model.save(model_path)
    loaded = ApplicabilityModel.load(model_path)
    example = context.calibration_results[0]
    assert loaded.raw_probability(example.feature_values) == context.model.raw_probability(
        example.feature_values
    )
    assert any(result.label in RISK_LABELS for result in context.results)
