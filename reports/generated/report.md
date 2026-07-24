# FALSIFY deterministic smoke report

Run ID: `run-d27584c2f8d33c`

## What ran

The smoke pipeline compiled a synthetic stateful task, executed a clean source trajectory, extracted a versioned procedure, proposed typed mutations, rejected invalid tasks, ran paired control and treatment branches, checked exact replay, minimized a harmful near-neighbor, trained a CPU risk model, calibrated a selective threshold, and evaluated two deployment decisions.

## Observed results

| Metric | Value |
|---|---:|
| Valid paired executions | 96 |
| Full-search counterexamples | 12 |
| Counterexamples per valid execution | 0.706 |
| Applicability AUROC | 1.000 |
| Applicability AUPRC | 1.000 |
| Negative transfer before gating | 0.800 |
| Negative transfer after gating | 0.000 |
| Procedure-use coverage | 0.200 |

The valid neighbor decision was `USE_PROCEDURE`. The minimized counterexample decision was `USE_GENERAL_AGENT`.

## Scope

These numbers describe the bundled deterministic benchmark only. They do not establish transfer to external agent environments, unseen mutation families, or other model scaffolds. The central research kill criterion remains unevaluated until matched-cost external experiments are complete.
