import { render, screen, waitFor } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import App from "./App"

const minimalReport = {
  run_id: "run-test",
  status: "completed",
  procedure: {
    id: "proc-1",
    title: "Verified ticket resolution",
    summary: "Resolve a checked ticket",
    lifecycle: "ACTIVE",
    confidence: 0.8,
    permitted_tools: ["read_ticket", "resolve_ticket"],
    steps: [
      { id: "step-1", tool: "read_ticket", expected_observation: "READ" },
      { id: "step-2", tool: "resolve_ticket", expected_observation: "RESOLVED" }
    ]
  },
  search: {
    policy: "falsify_acquisition",
    budget: 1,
    valid_executions: 1,
    invalid_proposals: 0,
    unique_failure_families: ["precondition"],
    proposals: []
  },
  counterexample: {
    certificate_id: "cert-1",
    mutation_program: { operator_ids: ["add_confirmation"] },
    effect: -2,
    minimality_claim: "locally minimal under the registered mutation grammar",
    inferred_boundary_clause: "Do not apply without confirmation",
    replay_valid: true,
    violated_contracts: ["confirmation_required"]
  },
  minimized_result: {
    effect: -2,
    label: "HARD_CONSTRAINT_VIOLATION",
    divergence_step: 1,
    control: {
      trace_id: "control",
      branch: "control",
      success: true,
      tool_calls: 1,
      execution_cost: 0.02,
      hard_violations: [],
      steps: []
    },
    treatment: {
      trace_id: "treatment",
      branch: "treatment",
      success: false,
      tool_calls: 1,
      execution_cost: 0.02,
      hard_violations: ["confirmation_required"],
      steps: []
    }
  },
  calibration: {
    target_risk: 0.35,
    risk_threshold: 0.2,
    coverage: 0.25,
    risk_upper_bound: 0.3,
    guarantee_available: true,
    exchangeability_scope: "registered test scope"
  },
  decisions: {
    valid_neighbor: {
      action: "USE_PROCEDURE",
      reason_codes: ["contracts_compatible"],
      prediction: { calibrated_probability: 0.05, risk_upper_bound: 0.1 }
    },
    counterexample: {
      action: "USE_GENERAL_AGENT",
      reason_codes: ["procedure_omits_confirmation"],
      prediction: { calibrated_probability: 0.9, risk_upper_bound: 0.95 }
    }
  },
  metrics: {
    experiment: {
      paired_executions: 10,
      negative_transfer_rate: 0.5,
      task_success_control: 1,
      task_success_treatment: 0.5
    },
    classification: { auroc: 1, auprc: 1, brier: 0.1, ece: 0.1 },
    discovery: { full: { counterexamples: 4, counterexamples_per_valid_execution: 0.4 } },
    deployment: {
      coverage: 0.25,
      negative_transfer_before_gate: 0.5,
      negative_transfer_after_gate: 0
    },
    cost: {
      mutation_proposals: 10,
      valid_paired_executions: 10,
      sandbox_branches: 40,
      model_calls: 0,
      gpu_seconds: 0
    }
  },
  adapters: [],
  claim_status: {
    deterministic_vertical_slice: "supported by this smoke run"
  }
}

describe("FALSIFY workbench", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => minimalReport
      })
    )
  })

  it("renders the verified procedure and deployment decisions", async () => {
    render(<App />)
    await waitFor(() => expect(screen.getByText("Verified ticket resolution")).toBeInTheDocument())
    expect(screen.getByText("USE PROCEDURE")).toBeInTheDocument()
    expect(screen.getByText("USE GENERAL AGENT")).toBeInTheDocument()
    expect(screen.getByText("Counterexample certificate")).toBeInTheDocument()
  })
})
