export type Step = {
  index: number
  action: {
    tool: string
    arguments: Record<string, unknown>
    reason_code: string
  }
  observation: {
    ok: boolean
    code: string
    message: string
  }
}

export type Trace = {
  trace_id: string
  branch: "control" | "treatment"
  success: boolean
  tool_calls: number
  execution_cost: number
  hard_violations: string[]
  steps: Step[]
}

export type SearchProposal = {
  rank: number
  program: {
    program_id: string
    operator_ids: string[]
  }
  acquisition_score: number
  accepted: boolean
  label: string | null
  counterexample: boolean
  family: string
}

export type Report = {
  run_id: string
  status: string
  procedure: {
    id: string
    title: string
    summary: string
    lifecycle: string
    confidence: number
    permitted_tools: string[]
    steps: Array<{
      id: string
      tool: string
      expected_observation: string
    }>
  }
  search: {
    policy: string
    budget: number
    valid_executions: number
    invalid_proposals: number
    unique_failure_families: string[]
    proposals: SearchProposal[]
  }
  counterexample: {
    certificate_id: string
    mutation_program: {
      operator_ids: string[]
    }
    effect: number
    minimality_claim: string
    inferred_boundary_clause: string
    replay_valid: boolean
    violated_contracts: string[]
  }
  minimized_result: {
    effect: number
    label: string
    divergence_step: number | null
    control: Trace
    treatment: Trace
  }
  calibration: {
    target_risk: number
    risk_threshold: number
    coverage: number
    risk_upper_bound: number
    guarantee_available: boolean
    exchangeability_scope: string
  }
  decisions: {
    valid_neighbor: {
      action: string
      reason_codes: string[]
      prediction: {
        calibrated_probability: number
        risk_upper_bound: number
      }
    }
    counterexample: {
      action: string
      reason_codes: string[]
      prediction: {
        calibrated_probability: number
        risk_upper_bound: number
      }
    }
  }
  metrics: {
    experiment: {
      paired_executions: number
      negative_transfer_rate: number
      task_success_control: number
      task_success_treatment: number
    }
    classification: {
      auroc: number
      auprc: number
      brier: number
      ece: number
    }
    discovery: {
      full: {
        counterexamples: number
        counterexamples_per_valid_execution: number
      }
    }
    deployment: {
      coverage: number
      negative_transfer_before_gate: number
      negative_transfer_after_gate: number
    }
    cost: {
      mutation_proposals: number
      valid_paired_executions: number
      sandbox_branches: number
      model_calls: number
      gpu_seconds: number
    }
  }
  adapters: Array<{
    name: string
    version: string
    installed: boolean
    execution_status: string
    reason: string
  }>
  claim_status: Record<string, string>
}
