"""Cross-platform task entrypoint behind Makefile and make.cmd."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "apps" / "web"


def run(command: list[str], cwd: Path = ROOT) -> None:
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(ROOT / "src")
    subprocess.run(command, cwd=cwd, env=environment, check=True)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python scripts/task.py <task>")
        return 2
    task = sys.argv[1]
    python = sys.executable
    npm = "npm.cmd" if os.name == "nt" else "npm"
    commands: dict[str, list[tuple[list[str], Path]]] = {
        "setup": [
            (
                [
                    python,
                    "-m",
                    "pip",
                    "install",
                    "-e",
                    ".[dev]",
                    "--no-build-isolation",
                ],
                ROOT,
            ),
            ([npm, "install", "--prefer-offline"], WEB),
        ],
        "lint": [([python, "-m", "ruff", "check", "src", "tests", "scripts"], ROOT)],
        "typecheck": [
            ([python, "-m", "mypy", "src/skillfalsify"], ROOT),
            ([npm, "run", "typecheck"], WEB),
        ],
        "test": [
            ([python, "-m", "pytest"], ROOT),
            ([npm, "test"], WEB),
        ],
        "test-mutations": [
            ([python, "-m", "pytest", "tests/test_mutations.py"], ROOT)
        ],
        "test-sandbox": [
            ([python, "-m", "pytest", "tests/test_sandbox.py"], ROOT)
        ],
        "test-replay": [
            ([python, "-m", "pytest", "tests/test_effects_replay.py"], ROOT)
        ],
        "test-calibration": [
            ([python, "-m", "pytest", "tests/test_applicability.py"], ROOT)
        ],
        "test-concurrency": [
            ([python, "-m", "pytest", "tests/test_concurrency.py"], ROOT)
        ],
        "smoke": [([python, "-m", "skillfalsify", "smoke", "--seed", "17"], ROOT)],
        "benchmark-small": [
            ([python, "-m", "skillfalsify", "benchmark-small", "--seed", "17"], ROOT)
        ],
        "paper-smoke": [
            ([python, "-m", "skillfalsify", "paper-smoke", "--seed", "17"], ROOT)
        ],
        "demo": [([python, "-m", "skillfalsify", "demo", "--seed", "17"], ROOT)],
        "docker-up": [(["docker", "compose", "up", "--build"], ROOT)],
        "docker-test": [
            (["docker", "compose", "run", "--rm", "api", "pytest", "-q"], ROOT)
        ],
        "reproduce-mini": [
            ([python, "-m", "skillfalsify", "smoke", "--seed", "17"], ROOT),
            (
                [
                    python,
                    "-m",
                    "skillfalsify",
                    "benchmark-small",
                    "--seed",
                    "17",
                ],
                ROOT,
            ),
            ([python, "-m", "skillfalsify", "paper-smoke", "--seed", "17"], ROOT),
        ],
    }
    if task not in commands:
        print(f"unknown task: {task}")
        return 2
    for command, cwd in commands[task]:
        run(command, cwd)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
