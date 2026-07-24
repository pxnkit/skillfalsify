# Ethics and limitations

FALSIFY is designed to reduce unsafe reuse of learned agent procedures. It does not make a procedure safe by itself.

## Appropriate use

- Testing tool-use procedures before deployment
- Measuring negative transfer under registered task changes
- Auditing hard preconditions and side effects
- Comparing search and gating policies on controlled environments

## Inappropriate use

- Treating a low model score as permission to bypass access control
- Claiming guarantees under an unregistered environment shift
- Executing generated code in place of registered tools
- Publishing private trajectories or credentials as procedure evidence
- Presenting synthetic results as public benchmark performance

## Main limitations

- The bundled environment is small and synthetic
- The control agent is deterministic and contract-aware
- The current model uses structured features rather than task text
- Local minimization is relative to the registered mutation grammar
- Statistical intervals are degenerate in the deterministic smoke path
- External adapters are configured but not executed
- The central kill criterion is not evaluated

If the method fails on public environments, the failure report should separate invalid mutations, task hardness, procedure harm, search collapse, model overfitting, operator shift, calibration failure, sandbox nondeterminism, insufficient counterexamples, and cost mismatch.
