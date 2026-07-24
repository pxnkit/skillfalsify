<div align="center">
  <img src="apps/web/public/og.png" alt="FALSIFY, learning where agent experience stops working" width="100%">

  <h1>FALSIFY</h1>
  <p><strong>Active minimal-counterexample discovery for selective procedural memory</strong></p>
  <p>
    <a href="#quick-start">Quick start</a> ·
    <a href="#what-runs">What runs</a> ·
    <a href="#architecture">Architecture</a> ·
    <a href="#originality-and-research-boundaries">Originality</a> ·
    <a href="#api">API</a> ·
    <a href="#research-status">Research status</a>
  </p>
</div>

FALSIFY tests a learned agent procedure before trusting it on a similar task. It searches a typed neighborhood around the source task, executes each legal mutation in a deterministic sandbox, measures the procedure against a contract-aware fallback, minimizes harmful cases, and learns a calibrated deployment gate.

The default path runs offline on CPU. It does not need an API key, a GPU, a model server, a live database, or a private benchmark.

## Why this project exists

Successful experience is useful evidence, but it is not a general safety argument. A procedure that worked yesterday may fail after a tool disappears, an argument changes, confirmation becomes mandatory, a read turns stale, or a side effect becomes destructive.

FALSIFY treats procedural memory as a policy with a measurable boundary. The system asks three practical questions:

1. Does the procedure help compared with the same agent without that procedure
2. What is the smallest legal task change that makes reuse harmful
3. Is the estimated negative-transfer risk low enough to use the procedure now

## Quick start

Requirements:

- Python 3.11 or newer
- Node.js 22 or newer
- Docker is optional

```bash
python -m venv .venv
source .venv/bin/activate
python scripts/task.py setup
python scripts/task.py smoke
```

On Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python scripts\task.py setup
python scripts\task.py smoke
```

Build the dashboard and start the combined application:

```bash
cd apps/web
npm run build
cd ../..
python -m skillfalsify api
```

Open `http://127.0.0.1:8000`.

## What runs

`make smoke` or `python scripts/task.py smoke` performs a genuine vertical slice:

1. Compile a typed synthetic task contract
2. Execute a successful source trajectory
3. Extract a versioned procedure from observable actions
4. Generate legal and invalid mutation programs
5. Reject unsatisfiable tasks before execution
6. Run paired control and treatment branches with matched seeds
7. Replay both branches and compare exact fingerprints
8. Discover harmful procedure reuse
9. Reduce one failure to a locally minimal counterexample
10. Train a CPU applicability model
11. Calibrate a finite-sample selective threshold
12. Use the procedure on a compatible neighbor
13. Fall back on the minimized counterexample
14. Export metrics, traces, plots, a certificate, and a run manifest

The demo never returns a stored trace in place of execution.

## Architecture

![FALSIFY execution loop](reports/generated/architecture.svg)

| Layer | Responsibility |
|---|---|
| Procedure registry | Versioned procedure steps, schemas, evidence links, lifecycle, and known failures |
| Contract compiler | Tool schemas, state, constraints, success checks, hidden fields, and fail-closed validation |
| Mutation registry | Typed transforms with preconditions, legality checks, distance, cost, and rollback |
| Deterministic sandbox | Copy-on-write state, registered fixture tools, state hashes, call logs, and exact resets |
| Paired effects | Matched control and treatment execution with explicit direct-effect labels |
| Active search | Random, coverage, uncertainty, bandit, evolutionary, and combined acquisition policies |
| Minimization | Greedy delta debugging with legality, solvability, replay, and stable-harm checks |
| Applicability | Procedure-specific logistic risk model and expected-effect head |
| Calibration | Platt scaling, isotonic calibration, and registered finite-sample risk control |
| Controller | Hard contract checks, shift detection, risk gating, fallback, and abstention |
| Ledger | Append-only SQLite events protected by a verifiable SHA-256 hash chain |

The sandbox is an interpreter for registered tools. It does not evaluate generated Python, spawn processes, read host files, or enable network access.

## MiniSkillFalsify

The bundled benchmark is synthetic and deterministic. Its source task resolves a ticket while preserving notes and unrelated state. Registered mutations cover:

- Missing and distractor tools
- Renamed arguments, changed types, and changed enums
- New confirmation and authentication requirements
- Ordering changes and stale reads
- Destructive, collateral, irreversible, and delayed side effects
- Environment version changes
- Tight execution budgets
- Both-branches-fail cases
- Invalid unsatisfiable tasks

Every descendant of a source task stays in its assigned train or calibration group.

## Commands

| Command | Purpose |
|---|---|
| `make setup` | Install Python and web dependencies |
| `make lint` | Run Ruff |
| `make typecheck` | Run mypy and TypeScript checks |
| `make test` | Run Python and web tests |
| `make test-mutations` | Verify mutation legality and reproducibility |
| `make test-sandbox` | Verify reset, limits, failures, and isolation |
| `make test-replay` | Verify paired effects and exact replay |
| `make test-calibration` | Verify model and calibration behavior |
| `make test-concurrency` | Verify state isolation under concurrent runs |
| `make smoke` | Execute the complete offline vertical slice |
| `make benchmark-small` | Compare search policies under one budget |
| `make paper-smoke` | Regenerate paper inputs from a completed run |
| `make demo` | Generate verified demo data |
| `make docker-up` | Build and run the production container |
| `make docker-test` | Run tests inside the container |
| `make reproduce-mini` | Rebuild all bundled benchmark artifacts |

Use `make.cmd <task>` on Windows if GNU Make is unavailable.

## API

The same routes are available at the root and under `/api/v1`.

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/procedures/extract` | Extract a procedure from a clean trace |
| `GET` | `/procedures` | List registered procedures |
| `GET` | `/procedures/{id}` | Inspect procedure evidence and contracts |
| `POST` | `/tasks/compile` | Validate and compile a task |
| `GET` | `/mutations/operators` | Inspect the mutation registry |
| `POST` | `/mutations/propose` | Produce an idempotent typed mutation |
| `POST` | `/experiments/paired-run` | Run matched control and treatment branches |
| `POST` | `/counterexamples/minimize` | Reduce a harmful mutation program |
| `GET` | `/counterexamples` | List certified counterexamples |
| `POST` | `/models/train-applicability` | Train the CPU risk model |
| `POST` | `/models/calibrate` | Fit the registered selective threshold |
| `POST` | `/controller/decide` | Use, fall back, clarify, or abstain |
| `GET` | `/experiments/{id}` | Inspect observable traces and state changes |
| `GET` | `/reports/latest` | Read the latest completed run |
| `GET` | `/health` | Check API, ledger, and sandbox status |

Mutation writes require an idempotency key. Request bodies are bounded to 1 MB. Error responses carry stable machine-readable codes.

## Verified mini run

The committed report was produced by `python -m skillfalsify smoke --seed 17`.

| Metric | Observed value |
|---|---:|
| Valid paired executions | 96 |
| Valid full-search executions | 17 |
| Full-search counterexamples | 12 |
| Unique full-search failure families | 6 |
| Applicability AUROC | 1.000 |
| Applicability AUPRC | 1.000 |
| Brier score | 0.011 |
| Negative transfer before gating | 0.800 |
| Negative transfer after gating | 0.000 |
| Procedure-use coverage | 0.200 |
| External model calls | 0 |
| GPU seconds | 0 |

These values describe one small synthetic benchmark. The perfect ranking score is not evidence of broad generalization. The benchmark is deliberately separable so the repository can verify the entire execution and calibration path offline.

## Originality and research boundaries

The implementation, synthetic benchmark, dashboard, tests, documentation, and generated experiment artifacts were created for this repository.

Background reading helped define the broad research question. Supplied reference files are not included, quoted, reproduced, summarized as original work, or used as experimental evidence. No external repository code, private benchmark records, published result tables, or paper figures are redistributed here.

External benchmark names describe optional adapter boundaries only. The repository reports no results for an external benchmark and makes no comparison claim against published work.

See [docs/originality-and-source-boundaries.md](docs/originality-and-source-boundaries.md) for the full public boundary statement.

## Research status

Implemented and exercised:

- Typed contracts and procedures
- Eighteen mutation operators
- Deterministic paired execution and exact replay
- Active search and bounded neighborhood enumeration
- Counterexample certification and local minimization
- CPU risk learning and calibration
- Selective deployment decisions
- FastAPI and React applications
- Security guards, CI, Docker, and reproducibility artifacts

Configured but not executed:

- AppWorld
- BFCL v3
- BFCL v4
- ALFWorld
- EvoAgentBench
- Open-model applicability judges
- GPU experiments

The repository does not claim that active search beats a strong judge on unseen operator families. That claim remains behind the registered kill criterion and needs matched-cost experiments on public environments.

## Repository layout

```text
apps/api                 deployment entrypoint
apps/web                 React and TypeScript workbench
src/skillfalsify         research and runtime package
data/mini_skillfalsify   synthetic offline benchmark
configs                  versioned experiment and policy settings
tests                    unit, integration, security, and concurrency tests
docs                     architecture, estimands, threat model, and protocol
paper                    publication skeleton
reports/generated        artifacts produced by verified runs
third_party              adapter boundary and dependency policy
```

## Security and privacy

Trajectories and procedure text are treated as untrusted data. The project includes secret redaction, display escaping, scoped path resolution, archive traversal checks, request limits, append-only provenance, network-off sandbox defaults, non-root containers, and no-new-privileges runtime settings.

Only observable messages, actions, tool calls, observations, state changes, and structured reason codes are stored. Hidden model reasoning is not collected.

See [SECURITY.md](SECURITY.md) and [docs/threat-model.md](docs/threat-model.md).

## Reproducibility

Each run writes:

- Contract, procedure, model, registry, and certificate hashes
- Python and platform versions
- Seed and benchmark version
- Accepted and rejected proposals
- Control and treatment traces
- Replay fingerprints
- Calibration scope and availability
- Complete branch, model-call, and GPU cost counts

Start with [docs/reproducibility.md](docs/reproducibility.md).

## License

Code is released under the MIT License. The synthetic MiniSkillFalsify data is released under CC0-1.0.
