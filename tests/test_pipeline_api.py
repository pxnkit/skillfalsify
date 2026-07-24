from __future__ import annotations

from fastapi.testclient import TestClient

from skillfalsify.api.app import create_app
from skillfalsify.pipeline import FalsifyPipeline


def test_end_to_end_smoke_emits_real_artifacts(tmp_path):
    pipeline = FalsifyPipeline(tmp_path)
    latest = pipeline.run_smoke(seed=17)
    assert latest["status"] == "completed"
    assert latest["counterexample"]["replay_valid"]
    assert latest["decisions"]["valid_neighbor"]["action"] == "USE_PROCEDURE"
    assert latest["decisions"]["counterexample"]["action"] != "USE_PROCEDURE"
    required = [
        "latest.json",
        "metrics.json",
        "counterexample-certificate.json",
        "applicability-model.json",
        "predictions.csv",
        "risk-coverage.svg",
        "applicability-map.svg",
        "reproducibility-manifest.json",
        "report.md",
    ]
    assert all((pipeline.output_dir / name).exists() for name in required)


def test_api_health_operator_list_and_idempotency(tmp_path):
    client = TestClient(create_app(tmp_path))
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["sandbox_network_enabled"] is False
    operators = client.get("/api/v1/mutations/operators")
    assert operators.status_code == 200
    assert len(operators.json()) >= 18
    payload = {
        "operator_ids": ["add_confirmation"],
        "seed": 17,
        "idempotency_key": "test-key-0001",
    }
    first = client.post("/api/v1/mutations/propose", json=payload)
    second = client.post("/api/v1/mutations/propose", json=payload)
    assert first.status_code == 200
    assert first.json() == second.json()


def test_api_paired_run_returns_observable_trace(tmp_path):
    client = TestClient(create_app(tmp_path))
    response = client.post(
        "/api/v1/experiments/paired-run",
        json={"operator_ids": ["add_confirmation"], "seed": 17},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["control"]["success"]
    assert not payload["treatment"]["success"]
    assert "confirmation_required" in payload["treatment"]["hard_violations"]
