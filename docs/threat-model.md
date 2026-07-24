# Threat model

## Protected assets

- Host files and credentials
- Experiment integrity
- Procedure namespaces
- Benchmark and user data
- Outcome labels and replay evidence
- Exported certificates and reports

## Untrusted inputs

- Trajectory text
- Procedure titles, summaries, and arguments
- Task contracts
- Mutation parameters
- Archive contents
- API request bodies
- Displayed observations

## Controls

| Threat | Control |
|---|---|
| Generated code execution | Registered tool interpreter with no evaluation primitive |
| Host file access | Sandbox has no filesystem tool |
| Network and SSRF | Network-off default and outbound URL validation |
| Process spawning | No process tool and non-root container |
| Path traversal | Resolved namespace containment checks |
| Archive escape | Absolute path, parent traversal, symlink, entry count, and size checks |
| Secret leakage | Pattern-based redaction before display and export |
| HTML injection | Escaped bounded display text |
| SQL injection | Parameterized ledger queries |
| Event tampering | Update and delete triggers plus hash-chain verification |
| Oversized payload | API and sandbox payload limits |
| Cross-run state race | Per-run copy-on-write state |
| Hidden-state leakage | Accessible and hidden field sets must be disjoint |

## Residual risk

The fixture sandbox is designed for registered local tools. It is not a general operating-system sandbox for arbitrary binaries. External benchmark integrations must use their own isolation boundary and must not route untrusted source code into this interpreter.
