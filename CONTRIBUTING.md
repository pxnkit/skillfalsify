# Contributing

Contributions should preserve deterministic execution, typed contracts, and honest result reporting.

## Before opening a pull request

```bash
python scripts/task.py lint
python scripts/task.py typecheck
python scripts/task.py test
python scripts/task.py smoke
```

Add tests for every new mutation operator. A mutation must define its family, preconditions, deterministic transform, legality behavior, distance, affected fields, and rollback expectations.

Do not add generated benchmark scores without the command, configuration, seed, manifest, and per-instance outputs needed to reproduce them.

Do not vendor private data or copy external benchmark repositories into this project.
