"""Command line entry point for the Naroth local coding CLI."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, levels, theme
from .config import CliError
from .core import DEFAULT_MODEL, run_task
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
        "--level", choices=levels.LEVEL_NAMES, default=levels.DEFAULT_LEVEL,
        help="level in order Simple, Smart, Super, Ultra, MAX; each has real budgets and Omnivareth effects",
    )
    run.add_argument(
        "--allow-tests", action="store_true",
        help="explicitly allow the configured test command to run directly on the host if Docker is unavailable; Docker is used when usable",
    )
    run.add_argument(
        "--full-access", action="store_true",
        help="opt in to full host access: edits outside the target repo and direct host tests with a plain warning; default stays limited",
    )
    run.add_argument(
        "--root", action="store_true",
        help="run configured tests as root via a normal sudo prompt (requires --full-access); never stores a password",
    )
    run.add_argument(
        "--apply-patch", action="store_true",
        help="after tests pass, apply changes.patch to the original checkout; no commit or push",
    )
    run.add_argument("--test-timeout", type=int, default=None,
                      help="test timeout in seconds; default and cap depend on --level (MAX cap 900)")
    run.add_argument("--model", default=DEFAULT_MODEL, help="local Ollama model for --task (optional external tool)")
    run.add_argument("--rounds", type=int, default=None,
                      help="model round budget for --task; default and cap depend on --level (MAX cap 80)")
    output = run.add_mutually_exclusive_group()
    output.add_argument("--plain", action="store_true", help="plain terminal output with no color or animation")
    output.add_argument("--color", action="store_true",
                        help="force ANSI color output; animation still needs a TTY and level MAX")
    run.add_argument("--json", action="store_true", help="print only the JSON report to stdout")

    selftest = sub.add_parser("self-test", help="run a real CLI smoke test in a temporary toy repository")
    selftest.add_argument("--keep", action="store_true", help="keep the temporary toy repository for inspection")
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "self-test":
        return run_self_test(keep=args.keep)
    if not args.full_access:
        if args.root:
            parser.error("--root requires --full-access; default mode stays limited")
    if args.test_timeout is not None and not 1 <= args.test_timeout <= 900:
        parser.error("--test-timeout must be from 1 to 900")
    if args.rounds is not None and not 1 <= args.rounds <= 80:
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
            level=args.level,
            full_access=args.full_access,
            root=args.root,
            apply_patch=args.apply_patch,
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
        theme.emit_human(report, sys.stdout, force_color=args.color, plain=args.plain)
    return int(report.get("exit_code", 1))


if __name__ == "__main__":
    raise SystemExit(main())
