# Estimands and labels

## Direct procedure effect

For task contract `x`, procedure `p`, and matched seed `u`, define:

```text
effect(p, x, u) = utility(treatment) - utility(control)
```

The control branch uses the contract-aware general agent. The treatment branch executes the frozen procedure. Both branches use the same compiled task, initial state, environment version, seed, and resource limits.

Utility combines exact task success, hard violations, execution cost, and a fixed planning overhead. The overhead is versioned and identical across runs in one experiment.

## Negative transfer

A procedure causes negative transfer when the control branch reaches the goal and treatment either:

- Lowers utility beyond the registered margin
- Violates a hard contract
- Becomes unexecutable because a required tool or schema changed

Both-branches-fail and environment-failure cases are not procedure counterexamples.

## Minimum counterexample

A certified counterexample must be legal, solvable, replay-valid, and harmful. Minimization removes registered operators while preserving those conditions.

The implementation claims local minimality under the registered mutation grammar. It does not claim global minimality over natural-language tasks.

## Selective deployment

Coverage is the fraction of evaluated descendants on which the gate uses the procedure. Selective risk is the negative-transfer rate among those accepted descendants.

The finite-sample risk bound applies only to the registered exchangeable operator mixture. Operator holdout and environment shift are empirical OOD evaluations without the same guarantee.
