"""Command line entry point for the Naroth local coding CLI."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .config import CliError
from .core import DEFAULT_MODEL, format_human, run_task
from .selftest import run_self_test


def _emit(event) -> None:
    if not isinstance(event, dict):
        return
    parts = [
        "naroth planner",
        "round " + str(event.get("round", "?")),
        str(event.get("status", "?")),
    ]
    if event.get("tool"):
        parts.append("tool=" + str(event.get("tool")))
    if event.get("path"):
        parts.append("path=" + str(event.get("path")))
    if event.get("reason"):
        parts.append("reason=" + str(event.get("reason"))[:300])
    print(" ".join(parts), file=sys.stderr, flush=True)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="naroth",
        description="Local coding CLI for real Git repositories. No API key or cloud service is used.",
    )
    parser.add_argument("--version", action="version", version="naroth coding CLI " + __version__)
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run one coding task in an isolated working copy")
    run.add_argument("--repo", type=Path, required=True, help="target Git repository (or a directory inside it)")
    source = run.add_mutually_exclusive_group(required=True)
    source.add_argument("--task-file", type=Path, help="JSON edit plan; uses no model or network")
    source.add_argument("--task", help="free-text task; uses optional local Ollama on 127.0.0.1:11434")
    run.add_argument(
        "--allow-tests", action="store_true",
        help="explicitly allow the configured test command to run directly on the host if Docker is unavailable; Docker is used when usable",
    )
    run.add_argument("--test-timeout", type=int, default=120, help="test timeout in seconds (1-900, default 120)")
    run.add_argument("--model", default=DEFAULT_MODEL, help="local Ollama model for --task")
    run.add_argument("--rounds", type=int, default=30, help="model round budget for --task (1-80)")
    run.add_argument("--json", action="store_true", help="print only the JSON report to stdout")

    selftest = sub.add_parser("self-test", help="run a real CLI smoke test in a temporary toy repository")
    selftest.add_argument("--keep", action="store_true", help="keep the temporary toy repository for inspection")
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "self-test":
        return run_self_test(keep=args.keep)
    if not 1 <= args.test_timeout <= 900:
        parser.error("--test-timeout must be from 1 to 900")
    if not 1 <= args.rounds <= 80:
        parser.error("--rounds must be from 1 to 80")
    try:
        report = run_task(
            args.repo,
            task_file=args.task_file,
            task=args.task,
            allow_tests=args.allow_tests,
            test_timeout=args.test_timeout,
            model=args.model,
            rounds=args.rounds,
            emit=_emit,
        )
    except CliError as exc:
        print("naroth: error: " + str(exc), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("naroth: interrupted", file=sys.stderr)
        return 130
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_human(report))
    return int(report.get("exit_code", 1))


if __name__ == "__main__":
    raise SystemExit(main())
