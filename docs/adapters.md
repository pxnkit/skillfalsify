# Public benchmark adapters

External adapters are optional and do not alter installed benchmark files.

| Adapter | Default state | Transformation boundary |
|---|---|---|
| AppWorld | Unavailable until installed and pinned | API availability, schemas, initial state, permissions, prerequisites, and side effects |
| BFCL v3 | Unavailable until installed and pinned | Function sets, schemas, serial order, multi-turn state, and responses |
| BFCL v4 | Unavailable until installed and pinned | Reported separately from v3 |
| ALFWorld | Unavailable until installed and pinned | Object state, receptacles, prerequisites, observability, and action order |
| EvoAgentBench | Optional | Cross-domain procedural transfer |

Each adapter produces a transformation manifest with the source contract hash, adapter version, mutation program, and non-destructive status.

Configured does not mean executed. The API and smoke report state the exact status and reason.
