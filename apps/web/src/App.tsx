import { useEffect, useMemo, useState } from "react"
import { getLatestReport, runDemo } from "./api"
import type { Report, Trace } from "./types"

const percent = (value: number) => `${Math.round(value * 100)}%`
const fixed = (value: number, digits = 3) => value.toFixed(digits)

function Metric({
  label,
  value,
  detail
}: {
  label: string
  value: string
  detail: string
}) {
  return (
    <article className="metric">
      <span>{label}</span>
      <strong>{value}</strong>
      <small>{detail}</small>
    </article>
  )
}

function DecisionCard({
  title,
  decision,
  tone
}: {
  title: string
  decision: Report["decisions"]["valid_neighbor"]
  tone: "safe" | "risk"
}) {
  return (
    <article className={`decision-card ${tone}`}>
      <div>
        <span className="eyebrow">{title}</span>
        <h3>{decision.action.replaceAll("_", " ")}</h3>
      </div>
      <div className="risk-number">
        {percent(decision.prediction.calibrated_probability)}
        <span>predicted risk</span>
      </div>
      <ul>
        {decision.reason_codes.map(reason => (
          <li key={reason}>{reason.replaceAll("_", " ")}</li>
        ))}
      </ul>
    </article>
  )
}

function TraceColumn({ trace }: { trace: Trace }) {
  return (
    <article className="trace-column">
      <div className="trace-header">
        <div>
          <span className="eyebrow">{trace.branch} branch</span>
          <h3>{trace.success ? "Goal reached" : "Execution stopped"}</h3>
        </div>
        <span className={trace.success ? "status success" : "status failed"}>
          {trace.success ? "pass" : "fail"}
        </span>
      </div>
      <ol className="trace-list">
        {trace.steps.map(step => (
          <li key={`${trace.trace_id}-${step.index}`}>
            <span className="step-index">{String(step.index + 1).padStart(2, "0")}</span>
            <div>
              <strong>{step.action.tool}</strong>
              <code>{JSON.stringify(step.action.arguments)}</code>
              <span className={step.observation.ok ? "observation ok" : "observation error"}>
                {step.observation.code.toLowerCase().replaceAll("_", " ")}
              </span>
            </div>
          </li>
        ))}
      </ol>
      <footer>
        <span>{trace.tool_calls} calls</span>
        <span>{fixed(trace.execution_cost, 2)} cost units</span>
      </footer>
    </article>
  )
}

function EmptyState({ onRun, running }: { onRun: () => void; running: boolean }) {
  return (
    <main className="empty-shell">
      <div className="empty-card">
        <span className="brand-mark">F</span>
        <p className="eyebrow">FALSIFY research workbench</p>
        <h1>Learn where an agent procedure stops working</h1>
        <p>
          Run the bundled deterministic experiment to extract a procedure, search its
          legal neighborhood, minimize a counterexample, and calibrate a selective gate.
        </p>
        <button onClick={onRun} disabled={running}>
          {running ? "Running paired experiments" : "Run deterministic demo"}
        </button>
      </div>
    </main>
  )
}

export default function App() {
  const [report, setReport] = useState<Report | null>(null)
  const [loading, setLoading] = useState(true)
  const [running, setRunning] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getLatestReport()
      .then(setReport)
      .catch(reason => setError(reason instanceof Error ? reason.message : "Unknown error"))
      .finally(() => setLoading(false))
  }, [])

  const operators = useMemo(
    () => report?.search.proposals.slice(0, 12) ?? [],
    [report]
  )

  const handleRun = async () => {
    setRunning(true)
    setError(null)
    try {
      setReport(await runDemo())
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "The demo run failed")
    } finally {
      setRunning(false)
    }
  }

  if (loading) {
    return (
      <main className="loading-shell" aria-live="polite">
        <span className="loader" />
        <p>Loading the latest verified run</p>
      </main>
    )
  }

  if (!report) {
    return (
      <>
        {error && <div className="error-banner">{error}</div>}
        <EmptyState onRun={handleRun} running={running} />
      </>
    )
  }

  const metrics = report.metrics
  const certificate = report.counterexample

  return (
    <div className="app-shell">
      <header className="topbar">
        <a className="brand" href="#top" aria-label="FALSIFY home">
          <span className="brand-mark">F</span>
          <span>
            FALSIFY
            <small>Research workbench</small>
          </span>
        </a>
        <div className="run-status">
          <span className="live-dot" />
          <span>verified run</span>
          <code>{report.run_id}</code>
        </div>
        <button className="secondary-button" onClick={handleRun} disabled={running}>
          {running ? "Running" : "Run again"}
        </button>
      </header>

      {error && <div className="error-banner">{error}</div>}

      <main id="top">
        <section className="hero">
          <div className="hero-copy">
            <span className="eyebrow">Selective procedural memory</span>
            <h1>Find the smallest change that turns experience into risk</h1>
            <p>
              FALSIFY executes a learned procedure against typed task mutations, measures
              its causal effect against a contract-aware fallback, and blocks reuse when
              calibrated risk crosses the deployment boundary.
            </p>
            <div className="hero-tags">
              <span>offline CPU</span>
              <span>exact replay</span>
              <span>zero model calls</span>
            </div>
          </div>
          <aside className="boundary-card">
            <span className="eyebrow">Discovered boundary</span>
            <strong>{certificate.mutation_program.operator_ids[0].replaceAll("_", " ")}</strong>
            <p>{certificate.inferred_boundary_clause}</p>
            <div className="boundary-effect">
              <span>paired effect</span>
              <b>{fixed(certificate.effect)}</b>
            </div>
          </aside>
        </section>

        <section className="metric-grid" aria-label="Run metrics">
          <Metric
            label="Counterexamples"
            value={String(metrics.discovery.full.counterexamples)}
            detail={`${fixed(metrics.discovery.full.counterexamples_per_valid_execution)} per valid execution`}
          />
          <Metric
            label="Applicability AUROC"
            value={fixed(metrics.classification.auroc)}
            detail={`AUPRC ${fixed(metrics.classification.auprc)}`}
          />
          <Metric
            label="Negative transfer"
            value={percent(metrics.deployment.negative_transfer_after_gate)}
            detail={`${percent(metrics.deployment.negative_transfer_before_gate)} before gating`}
          />
          <Metric
            label="Procedure coverage"
            value={percent(metrics.deployment.coverage)}
            detail={`${metrics.experiment.paired_executions} paired examples`}
          />
        </section>

        <section className="section-grid">
          <article className="panel procedure-panel">
            <div className="panel-heading">
              <div>
                <span className="eyebrow">Procedure registry</span>
                <h2>{report.procedure.title}</h2>
              </div>
              <span className="status active">{report.procedure.lifecycle}</span>
            </div>
            <p>{report.procedure.summary}</p>
            <div className="procedure-steps">
              {report.procedure.steps.map((step, index) => (
                <div className="procedure-step" key={step.id}>
                  <span>{String(index + 1).padStart(2, "0")}</span>
                  <div>
                    <strong>{step.tool}</strong>
                    <small>expects {step.expected_observation.toLowerCase()}</small>
                  </div>
                </div>
              ))}
            </div>
            <footer>
              <span>{report.procedure.permitted_tools.length} permitted tools</span>
              <span>{percent(report.procedure.confidence)} calibrated confidence</span>
            </footer>
          </article>

          <article className="panel calibration-panel">
            <div className="panel-heading">
              <div>
                <span className="eyebrow">Selective calibration</span>
                <h2>Risk and coverage</h2>
              </div>
              <span className={report.calibration.guarantee_available ? "status success" : "status failed"}>
                {report.calibration.guarantee_available ? "registered" : "unavailable"}
              </span>
            </div>
            <div className="calibration-gauge">
              <div
                className="gauge-fill"
                style={{ width: percent(report.calibration.risk_threshold) }}
              />
              <span
                className="gauge-target"
                style={{ left: percent(report.calibration.target_risk) }}
              />
            </div>
            <div className="gauge-labels">
              <span>use procedure</span>
              <span>fallback</span>
            </div>
            <dl>
              <div>
                <dt>Accepted threshold</dt>
                <dd>{fixed(report.calibration.risk_threshold)}</dd>
              </div>
              <div>
                <dt>Target risk</dt>
                <dd>{fixed(report.calibration.target_risk)}</dd>
              </div>
              <div>
                <dt>Calibration coverage</dt>
                <dd>{percent(report.calibration.coverage)}</dd>
              </div>
              <div>
                <dt>Risk upper bound</dt>
                <dd>{fixed(report.calibration.risk_upper_bound)}</dd>
              </div>
            </dl>
            <small className="scope-note">{report.calibration.exchangeability_scope}</small>
          </article>
        </section>

        <section className="panel decision-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">Deployment controller</span>
              <h2>Same procedure, two decisions</h2>
            </div>
          </div>
          <div className="decision-grid">
            <DecisionCard
              title="Compatible neighbor"
              decision={report.decisions.valid_neighbor}
              tone="safe"
            />
            <DecisionCard
              title="Minimized counterexample"
              decision={report.decisions.counterexample}
              tone="risk"
            />
          </div>
        </section>

        <section className="panel mutation-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">Active search timeline</span>
              <h2>Typed mutation neighborhood</h2>
            </div>
            <div className="panel-meta">
              <span>{report.search.policy.replaceAll("_", " ")}</span>
              <span>{report.search.budget} proposal budget</span>
            </div>
          </div>
          <div className="mutation-table" role="table" aria-label="Mutation proposals">
            <div className="mutation-row table-head" role="row">
              <span>Rank</span>
              <span>Operator</span>
              <span>Family</span>
              <span>Score</span>
              <span>Outcome</span>
            </div>
            {operators.map(proposal => (
              <div className="mutation-row" role="row" key={proposal.program.program_id}>
                <span className="rank">{String(proposal.rank).padStart(2, "0")}</span>
                <strong>{proposal.program.operator_ids.join(" + ").replaceAll("_", " ")}</strong>
                <span>{proposal.family.replaceAll("_", " ")}</span>
                <code>{fixed(proposal.acquisition_score, 2)}</code>
                <span
                  className={
                    proposal.counterexample
                      ? "outcome harmful"
                      : proposal.accepted
                        ? "outcome accepted"
                        : "outcome rejected"
                  }
                >
                  {proposal.accepted
                    ? (proposal.label ?? "executed").replaceAll("_", " ")
                    : "compiler rejected"}
                </span>
              </div>
            ))}
          </div>
        </section>

        <section className="panel traces-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">Paired execution</span>
              <h2>Divergence at step {report.minimized_result.divergence_step ?? "none"}</h2>
            </div>
            <span className="status failed">{report.minimized_result.label.replaceAll("_", " ")}</span>
          </div>
          <div className="trace-grid">
            <TraceColumn trace={report.minimized_result.control} />
            <TraceColumn trace={report.minimized_result.treatment} />
          </div>
        </section>

        <section className="section-grid">
          <article className="panel certificate-panel">
            <div className="panel-heading">
              <div>
                <span className="eyebrow">Counterexample certificate</span>
                <h2>{certificate.certificate_id}</h2>
              </div>
              <span className={certificate.replay_valid ? "status success" : "status failed"}>
                replay {certificate.replay_valid ? "verified" : "invalid"}
              </span>
            </div>
            <p>{certificate.minimality_claim}</p>
            <dl>
              <div>
                <dt>Effect</dt>
                <dd>{fixed(certificate.effect)}</dd>
              </div>
              <div>
                <dt>Violated contracts</dt>
                <dd>{certificate.violated_contracts.join(", ") || "none"}</dd>
              </div>
            </dl>
          </article>

          <article className="panel scope-panel">
            <div className="panel-heading">
              <div>
                <span className="eyebrow">Scientific scope</span>
                <h2>What this run supports</h2>
              </div>
            </div>
            <ul>
              {Object.entries(report.claim_status).map(([claim, status]) => (
                <li key={claim}>
                  <span>{claim.replaceAll("_", " ")}</span>
                  <strong>{status}</strong>
                </li>
              ))}
            </ul>
          </article>
        </section>

        <section className="panel cost-panel">
          <div>
            <span className="eyebrow">Complete cost accounting</span>
            <h2>Offline by default</h2>
          </div>
          <div className="cost-grid">
            <Metric label="Proposals" value={String(metrics.cost.mutation_proposals)} detail="valid and rejected" />
            <Metric label="Sandbox branches" value={String(metrics.cost.sandbox_branches)} detail="paired plus exact replay" />
            <Metric label="External model calls" value={String(metrics.cost.model_calls)} detail="offline smoke path" />
            <Metric label="GPU time" value={`${metrics.cost.gpu_seconds}s`} detail="CPU model only" />
          </div>
        </section>
      </main>

      <footer className="site-footer">
        <span>FALSIFY</span>
        <p>Typed procedures, executable boundaries, honest evidence</p>
      </footer>
    </div>
  )
}
