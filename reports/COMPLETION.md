# FALSIFY Completion Report

This report records what the repository implements and what was verified on the final local build.

## Delivered system

FALSIFY is an offline-first research system for discovering when a stored procedure causes negative transfer. It compiles a task contract, extracts a versioned procedure, proposes legal task mutations, runs paired control and treatment branches, minimizes hard counterexamples, trains an applicability model, calibrates a risk gate, and writes auditable artifacts.

The implementation includes:

- Strict Pydantic contracts for tasks, procedures, mutations, traces, paired outcomes, certificates, predictions, calibration records, and controller decisions
- A deterministic task compiler with canonical content hashes
- An append-only SQLite ledger with hash-chain validation
- A procedure extractor with provenance and explicit tool permissions
- A legality-aware registry of 18 mutation operators across precondition, ordering, state, tool availability, tool schema, side effect, environment, success, and control families
- Copy-on-write paired execution with identical starting state
- Control and procedure agents with classified outcomes
- Exact replay checks and counterexample delta minimization
- Nine search policies, including random, uniform, uncertainty, expected harm, bandit, coverage-guided, and FALSIFY acquisition policies
- A pure NumPy applicability classifier and treatment-effect head
- Platt, isotonic, and conformal-style finite-sample calibration
- A fail-closed selective controller
- FastAPI endpoints, a command line interface, and a React research dashboard
- Docker, Compose, continuous integration, paper, model card, data statement, ethics, security, and contribution documentation

## Primary schemas

The public record types are defined in `src/skillfalsify/models.py`.

| Record | Purpose |
| --- | --- |
| `TaskContract` | Goals, constraints, tools, state, ordering, success predicates, and environment version |
| `ProcedureRecord` | Ordered reusable actions, provenance, permitted tools, and applicability metadata |
| `MutationProgram` | Versioned operator sequence, parameters, and seed |
| `MutationCandidate` | Legality, solvability, distance, family, contract, and structural diff |
| `ExecutionTrace` | Actions, observations, outcome, side effects, state hashes, and costs |
| `PairedResult` | Control and treatment traces from the same initial state |
| `CounterexampleCertificate` | Minimal mutation, replay evidence, hard violation, and provenance |
| `ApplicabilityPrediction` | Predicted failure risk and feature values |
| `CalibrationRecord` | Threshold, target risk, calibration method, and guarantee scope |
| `ControllerDecision` | Procedure use, fallback, or abstention with the recorded reason |

## Verified commands

The following commands completed successfully on Windows with Python 3.11 and Node.js 22.

| Command | Result |
| --- | --- |
| `python scripts/task.py setup` | Editable Python install and web dependencies installed |
| `python scripts/task.py lint` | Ruff passed |
| `python scripts/task.py typecheck` | Strict mypy passed for 43 source files and TypeScript passed |
| `python scripts/task.py test` | 33 Python tests and 1 web test passed |
| `python scripts/task.py reproduce-mini` | Smoke run, policy benchmark, report generation, and paper table generation passed |
| `npm run build` in `apps/web` | Production dashboard bundle built |
| FastAPI health request | Returned healthy status with a valid ledger chain |
| FastAPI root request | Served the production dashboard |
| In-app browser route check | Loaded `FALSIFY Research Workbench` with no captured console errors |

Docker and LaTeX executables were not installed in the verification environment. Their configuration and source files are included, but an image build and PDF paper compile were not claimed as executed.

## Reproduction result

The final deterministic mini run used seed 17 and produced run ID `run-d27584c2f8d33c`.

| Metric | Value |
| --- | ---: |
| Valid paired executions | 102 |
| Sandbox branches | 408 |
| Mutation proposals | 18 |
| Model calls | 0 |
| GPU seconds | 0 |
| Applicability AUROC | 1.000000 |
| Applicability AUPRC | 1.000000 |
| Brier score | 0.011152 |
| Expected calibration error | 0.074862 |
| Negative transfer before the gate | 0.800000 |
| Negative transfer after the gate | 0.000000 |
| Selective coverage | 0.200000 |

These values come from the deterministic synthetic `MiniSkillFalsify` fixture. Its mutation families are deliberately separable, so perfect ranking is evidence that the pipeline is wired correctly, not evidence of general performance.

## Generated artifacts

`python scripts/task.py reproduce-mini` writes:

- `reports/generated/latest.json`
- `reports/generated/metrics.json`
- `reports/generated/report.md`
- `reports/generated/counterexample-certificate.json`
- `reports/generated/search-results.json`
- `reports/generated/policy-benchmark.json`
- `reports/generated/mini-results.tex`
- `reports/generated/ledger.sqlite3`

The ledger file is intentionally ignored by Git because it is a local run database. The JSON, Markdown, and LaTeX outputs are suitable for inspection and regression review.

## Security posture

The deterministic sandbox denies network access, subprocess creation, and unrestricted filesystem access. Execution uses declared in-memory tools and copy-on-write state. The archive guard rejects traversal paths, absolute paths, links, and oversized entries. Secrets are neither required nor stored by the default workflow.

This is a research sandbox, not an operating system isolation boundary. Untrusted native code must run inside a separate container or virtual machine.

## External evaluation status

Adapter manifests are present for AppWorld, BFCL v3 and v4, ALFWorld, and EvoAgentBench. Those datasets are optional and were not downloaded or executed in this build.

The repository does not claim:

- Performance on an external benchmark
- Superiority over a published baseline
- Robustness to mutation families that are absent from training
- A distribution-free guarantee outside the registered synthetic operator mixture
- Production safety for arbitrary third-party code

The strongest defensible result is that the repository provides a complete, deterministic, tested reference pipeline for active procedure falsification on its included synthetic benchmark. It discovers replayable hard counterexamples, produces calibrated selective decisions within the declared scope, and exposes the full evidence trail through files, an API, and a dashboard.

## Next experiment

The highest-value next experiment is a preregistered held-out-operator evaluation on one external task environment. Train the applicability model without one complete mutation family, match execution cost across search methods, and compare negative transfer after gating against an LLM applicability judge. The project kill criterion should be evaluated on that experiment, not on the synthetic smoke benchmark.
