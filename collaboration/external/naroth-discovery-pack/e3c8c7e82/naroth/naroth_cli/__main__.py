"""Command line entry point for the Naroth local coding CLI."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__, chat, levels, selfdev, theme
from .config import CliError
from .core import run_task
from .selftest import run_self_test


def _print_error(exc) -> None:
    print("naroth: error: " + theme.sanitize_text(str(exc)), file=sys.stderr)


def _emit(event) -> None:
    if not isinstance(event, dict):
        return
    parts = [
        "naroth planner",
        "round " + theme.sanitize_text(event.get("round", "?")),
        theme.sanitize_text(event.get("status", "?")),
    ]
    if event.get("tool"):
        parts.append("tool=" + theme.sanitize_text(event.get("tool")))
    if event.get("path"):
        parts.append("path=" + theme.sanitize_text(event.get("path")))
    if event.get("reason"):
        parts.append("reason=" + theme.sanitize_text(str(event.get("reason"))[:300]))
    print(" ".join(parts), file=sys.stderr, flush=True)


def _add_chat_options(parser: argparse.ArgumentParser, prefix: str) -> None:
    parser.add_argument(
        "--repo", type=Path, default=None, dest=prefix + "repo", metavar="PATH",
        help="chat target Git repository (default: current directory if it is a Git repository)",
    )
    parser.add_argument(
        "--level", choices=levels.LEVEL_NAMES, default=None, dest=prefix + "level",
        help="initial chat level in order Simple, Smart, Super, Ultra, MAX (default Smart)",
    )
    parser.add_argument(
        "--allow-tests", action="store_true", dest=prefix + "allow_tests",
        help="chat: explicitly allow the configured test command to run directly on the host if Docker is unavailable",
    )
    parser.add_argument(
        "--full-access", action="store_true", dest=prefix + "full_access",
        help="chat: opt in to full host access for task runs; off by default",
    )
    parser.add_argument(
        "--root", action="store_true", dest=prefix + "root",
        help="chat: run configured tests as root via a normal sudo prompt (requires --full-access); off by default",
    )
    parser.add_argument(
        "--apply-patch", action="store_true", dest=prefix + "apply_patch",
        help="chat: apply changes.patch to the original checkout after tests pass; off by default",
    )
    parser.add_argument(
        "--test-timeout", type=int, default=None, dest=prefix + "test_timeout", metavar="SECONDS",
        help="chat test timeout in seconds; default and cap depend on the level (MAX cap 900)",
    )
    parser.add_argument(
        "--rounds", type=int, default=None, dest=prefix + "rounds", metavar="N",
        help="chat native planner step budget for free-text tasks; default and cap depend on the level (MAX cap 80)",
    )
    output = parser.add_mutually_exclusive_group()
    output.add_argument(
        "--plain", action="store_true", dest=prefix + "plain",
        help="chat plain terminal output with no color or animation",
    )
    output.add_argument(
        "--color", action="store_true", dest=prefix + "color",
        help="chat force ANSI color output; animation still needs a TTY and level MAX",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="naroth",
        description=(
            "Local interactive Naroth terminal chat. With no subcommand it opens the "
            "Omnivareth chat prompt. No API key, cloud service, or external model service is used."
        ),
    )
    parser.add_argument("--version", action="version", version="naroth coding CLI " + __version__)
    _add_chat_options(parser, "chat_top_")
    sub = parser.add_subparsers(dest="command")

    run = sub.add_parser("run", help="run one coding task in an isolated working copy")
    run.add_argument("--repo", type=Path, required=True, help="target Git repository (or a directory inside it)")
    source = run.add_mutually_exclusive_group(required=True)
    source.add_argument("--task-file", type=Path, help="JSON edit plan; uses no planner or network")
    source.add_argument("--task", help="free-text task; uses Naroth's deterministic native planner, no network or external service")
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
    run.add_argument("--rounds", type=int, default=None,
                      help="native planner step budget for --task; default and cap depend on --level (MAX cap 80)")
    output = run.add_mutually_exclusive_group()
    output.add_argument("--plain", action="store_true", help="plain terminal output with no color or animation")
    output.add_argument("--color", action="store_true",
                        help="force ANSI color output; animation still needs a TTY and level MAX")
    run.add_argument("--json", action="store_true", help="print only the JSON report to stdout")

    chat_parser = sub.add_parser("chat", help="start the interactive Omnivareth chat (same as no subcommand)")
    _add_chat_options(chat_parser, "chat_sub_")

    selftest = sub.add_parser("self-test", help="run a real CLI smoke test in a temporary toy repository")
    selftest.add_argument("--keep", action="store_true", help="keep the temporary toy repository for inspection")

    selfdev_parser = sub.add_parser(
        "selfdev",
        help="discover defects, plan fixes, and verify them in isolated working copies without editing the original checkout",
    )
    selfdev_parser.add_argument("--repo", type=Path, required=True, help="target Git repository to inspect and run self-development on")
    selfdev_parser.add_argument("--level", choices=levels.LEVEL_NAMES, default="MAX",
                                help="level for every self-development task run (default MAX)")
    selfdev_parser.add_argument("--full-access", action="store_true",
                                help="opt in to full host access for task runs; off by default")
    selfdev_parser.add_argument("--allow-tests", action="store_true",
                                help="explicitly allow configured tests to run directly on the host if needed")
    selfdev_parser.add_argument("--test-timeout", type=int, default=None,
                                help="test timeout in seconds; default and cap depend on the level")
    selfdev_parser.add_argument("--rounds", type=int, default=None,
                                help="planner step budget for every task; default and cap depend on the level")
    selfdev_parser.add_argument("--max-tasks", type=int, default=None,
                                help="limit how many discovered defects are attempted")
    selfdev_parser.add_argument("--json", action="store_true", help="print only the JSON self-development summary")
    return parser


def _chat_arg(args, name: str, default=None):
    sub_value = getattr(args, "chat_sub_" + name, None)
    top_value = getattr(args, "chat_top_" + name, None)
    if isinstance(sub_value, bool):
        return bool(sub_value or top_value)
    if sub_value is not None:
        return sub_value
    if top_value is not None:
        return top_value
    return default


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "self-test":
        try:
            return run_self_test(keep=args.keep)
        except (CliError, ValueError, RuntimeError, OSError, TypeError) as exc:
            _print_error(exc)
            return 1
    if args.command == "selfdev":
        if args.test_timeout is not None and not 1 <= args.test_timeout <= 900:
            parser.error("--test-timeout must be from 1 to 900")
        if args.rounds is not None and not 1 <= args.rounds <= 80:
            parser.error("--rounds must be from 1 to 80")
        if args.max_tasks is not None and not 1 <= args.max_tasks <= selfdev.MAX_SELFTASKS:
            parser.error(f"--max-tasks must be from 1 to {selfdev.MAX_SELFTASKS}")
        try:
            summary = selfdev.run_selfdev(
                args.repo,
                level=args.level,
                full_access=args.full_access,
                allow_tests=args.allow_tests,
                test_timeout=args.test_timeout,
                rounds=args.rounds,
                max_tasks=args.max_tasks,
                emit=_emit,
            )
        except (CliError, ValueError, RuntimeError, OSError, TypeError) as exc:
            _print_error(exc)
            return 1
        except KeyboardInterrupt:
            print("naroth: interrupted", file=sys.stderr)
            return 130
        if args.json:
            print(json.dumps(summary, indent=2, ensure_ascii=False))
        else:
            print(selfdev.format_human(summary))
        return 0 if summary.get("status") == "ok" else 1
    if args.command in (None, "chat"):
        repo_arg = _chat_arg(args, "repo")
        level_arg = _chat_arg(args, "level", levels.DEFAULT_LEVEL)
        allow_tests = _chat_arg(args, "allow_tests", False)
        full_access = _chat_arg(args, "full_access", False)
        root = _chat_arg(args, "root", False)
        apply_patch = _chat_arg(args, "apply_patch", False)
        test_timeout = _chat_arg(args, "test_timeout")
        rounds = _chat_arg(args, "rounds")
        plain = _chat_arg(args, "plain", False)
        color = _chat_arg(args, "color", False)
        if root and not full_access:
            parser.error("--root requires --full-access; default mode stays limited")
        if test_timeout is not None and not 1 <= test_timeout <= 900:
            parser.error("--test-timeout must be from 1 to 900")
        if rounds is not None and not 1 <= rounds <= 80:
            parser.error("--rounds must be from 1 to 80")
        try:
            session = chat.ChatSession(
                repo=repo_arg,
                level=level_arg,
                allow_tests=allow_tests,
                full_access=full_access,
                root=root,
                apply_patch=apply_patch,
                test_timeout=test_timeout,
                rounds=rounds,
                plain=plain,
                color=color,
                emit=_emit,
            )
            return session.run()
        except (CliError, ValueError, RuntimeError, OSError, TypeError) as exc:
            _print_error(exc)
            return 1
        except KeyboardInterrupt:
            print("naroth: interrupted", file=sys.stderr)
            return 130
    if not args.full_access:
        if args.root:
            parser.error("--root requires --full-access; default mode stays limited")
    if args.test_timeout is not None and not 1 <= args.test_timeout <= 900:
        parser.error("--test-timeout must be from 1 to 900")
    if args.rounds is not None and not 1 <= args.rounds <= 80:
        parser.error("--rounds must be from 1 to 80")
    def _execute_run():
        return run_task(
            args.repo,
            task_file=args.task_file,
            task=args.task,
            allow_tests=args.allow_tests,
            test_timeout=args.test_timeout,
            rounds=args.rounds,
            level=args.level,
            full_access=args.full_access,
            root=args.root,
            apply_patch=args.apply_patch,
            emit=_emit,
        )

    try:
        color = theme.color_enabled(sys.stdout, force_color=args.color, plain=args.plain)
        if not args.json and theme.spinner_enabled(sys.stdout, color=color, plain=args.plain):
            with theme.Spinner(sys.stdout, f"running task at level {args.level}", color=True):
                report = _execute_run()
        else:
            report = _execute_run()
    except (CliError, ValueError, RuntimeError, OSError, TypeError) as exc:
        _print_error(exc)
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
