# Applicability model card

## Model

The default applicability model is a procedure-specific L2-regularized logistic regression implemented with NumPy. A ridge regression head estimates expected treatment effect.

## Inputs

The model receives structured features that are available before execution:

- Typed mutation distance
- Procedure tool overlap
- Tool-set change
- Schema change
- Missing procedure tool
- New confirmation requirement
- New authentication requirement
- Freshness requirement
- Side-effect risk
- Irreversibility risk
- Environment shift
- Tight call budget

## Outputs

- Negative-transfer probability
- Calibrated probability
- One-sided risk upper estimate
- Expected treatment effect
- Hard-violation probability
- Execution-failure probability
- Epistemic uncertainty heuristic
- Likely failure family
- Recommended fallback

## Training data

The bundled model trains on synthetic MiniSkillFalsify descendants. It is not trained on user trajectories or external benchmark data.

## Intended use

The model supports software validation and small-scale research experiments. It is not a general safety classifier and must not replace deterministic hard contract checks.

## Limitations

The feature space is compact and deliberately separable. Reported mini-benchmark ranking does not imply external validity. Environment shifts and held-out mutation families disable the registered calibration guarantee.
