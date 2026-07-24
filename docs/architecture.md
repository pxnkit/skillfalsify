# Architecture

FALSIFY is an offline-first research system for finding where a learned tool-use procedure becomes harmful.

## Execution boundary

The trusted runtime contains the contract compiler, registered mutation operators, deterministic fixture tools, outcome checks, and artifact writers. Model text, trajectories, procedure records, task contracts, and imported manifests are untrusted inputs.

The sandbox accepts structured actions only. A call names a registered tool and supplies arguments that must pass its current schema. No input can inject source code into the runtime.

## Main data flow

1. A successful observable trajectory is converted into a typed procedure
2. The source task is compiled into tools, state, constraints, and exact checks
3. A search policy selects typed mutation programs
4. The compiler rejects invalid or unsatisfiable descendants
5. Legal descendants run through matched control and treatment branches
6. Exact replay validates that the intervention label is stable
7. Harmful cases enter the minimizer
8. Safe and harmful examples train a procedure-specific risk model
9. A held-out calibration group defines the selective threshold
10. The controller requires contract compatibility and acceptable risk

## State and replay

Each branch starts from an independent deep copy of the compiled initial state. Every tool call produces:

- Action and validated arguments
- Observation code and bounded payload
- State hash before the call
- State hash after the call
- Top-level state diff
- Recorded side effects
- Hard constraint violations

No-op replay executes the same action list from the same initial state and seed. The run is valid only when the trace fingerprint, initial hash, final hash, outcome, and cost match.

## Append-only ledger

Experiment events are stored in SQLite. Update and delete triggers reject mutation of existing rows. Every event includes the previous event hash, which creates a verifiable chain over ordered canonical JSON records.

## Deployment controller

The controller fails closed. It blocks procedure use when:

- A permitted tool is missing
- A used schema changed
- The procedure omits a new confirmation or authentication step
- The procedure can act on stale state
- A used tool has a forbidden side effect
- The environment version shifted
- A known counterexample dominates the task
- Calibration support is insufficient
- Predicted risk exceeds the registered threshold

An environment shift disables the old calibration guarantee. The default response is abstention.
