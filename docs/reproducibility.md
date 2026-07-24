# Reproducibility protocol

## Deterministic path

Run:

```bash
python scripts/task.py reproduce-mini
```

This regenerates the smoke run, policy comparison, calibration artifacts, plots, certificate, report, and paper table with seed 17.

## Expected outputs

`reports/generated` contains:

- `latest.json`
- `metrics.json`
- `predictions.jsonl`
- `predictions.csv`
- `counterexample-certificate.json`
- `applicability-model.json`
- `calibration.json`
- `risk-coverage.svg`
- `applicability-map.svg`
- `architecture.svg`
- `reproducibility-manifest.json`
- `report.md`
- `mini-results.tex`

## Split discipline

MiniSkillFalsify uses six independent source-task instances. Instances 0 through 3 train the model. Instances 4 and 5 form the calibration group. All descendants of one source task remain in the same group.

The committed smoke run does not use the registered operator holdout as evidence for a conformal guarantee. Held-out operators must be reported as empirical OOD performance.

## Cost accounting

The manifest counts:

- All proposed mutations
- Invalid compiler rejections
- Valid paired executions
- Replay branches
- Model calls
- GPU time

The default path records zero model calls and zero GPU time.

## Clean verification

```bash
python scripts/task.py lint
python scripts/task.py typecheck
python scripts/task.py test
python scripts/task.py reproduce-mini
```

The run ID is content-derived from the seed, procedure, certificate, and trained model.
