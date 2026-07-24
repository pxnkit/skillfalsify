"""Command line interface for reproducible local runs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from skillfalsify.pipeline import FalsifyPipeline


def _print(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="skillfalsify",
        description="Active counterexample discovery for selective procedural memory",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    for name in ("smoke", "paper-smoke"):
        command = subparsers.add_parser(name)
        command.add_argument("--seed", type=int, default=17)
    benchmark = subparsers.add_parser("benchmark-small")
    benchmark.add_argument("--seed", type=int, default=17)
    benchmark.add_argument("--budget", type=int, default=8)
    demo = subparsers.add_parser("demo")
    demo.add_argument("--seed", type=int, default=17)
    demo.add_argument("--serve", action="store_true")
    api = subparsers.add_parser("api")
    api.add_argument("--host", default="127.0.0.1")
    api.add_argument("--port", type=int, default=8000)
    subparsers.add_parser("operators")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    pipeline = FalsifyPipeline(Path.cwd())
    if args.command == "smoke":
        latest = pipeline.run_smoke(args.seed)
        _print(
            {
                "run_id": latest["run_id"],
                "status": latest["status"],
                "metrics": latest["metrics"],
                "report": str(pipeline.output_dir / "report.md"),
            }
        )
        return 0
    if args.command == "benchmark-small":
        _print(pipeline.benchmark_small(args.seed, args.budget))
        return 0
    if args.command == "paper-smoke":
        _print(pipeline.paper_smoke(args.seed))
        return 0
    if args.command == "operators":
        _print(
            {
                "operators": [
                    {
                        "id": operator.id,
                        "family": operator.family.value,
                        "description": operator.description,
                    }
                    for operator in pipeline.registry.operators()
                ]
            }
        )
        return 0
    if args.command == "demo":
        latest = pipeline.run_smoke(args.seed)
        if not args.serve:
            _print(
                {
                    "run_id": latest["run_id"],
                    "status": "demo data generated",
                    "next": "skillfalsify api",
                }
            )
            return 0
        args.command = "api"
        args.host = "127.0.0.1"
        args.port = 8000
    if args.command == "api":
        import uvicorn

        uvicorn.run(
            "skillfalsify.api.app:app",
            host=args.host,
            port=args.port,
            reload=False,
        )
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
