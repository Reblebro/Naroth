"""Command line entry point for the Naroth local coding CLI."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import stat
import sys
from pathlib import Path

from . import __version__, chat, levels, release_startup_sigint_guard, repo_answers, runner, selfdev, session_resume, talk, theme, voice
from . import startup_interrupt_level, startup_interrupt_reply
from .config import CliError, config_missing
from .core import TaskConfirmationRequired, TaskPathRefused, run_task
from .selftest import run_self_test


def _print_error(exc) -> None:
    print("naroth: error: " + theme.sanitize_text(str(exc)), file=sys.stderr)


def _planner_event_line(event):
    if not isinstance(event, dict):
        return None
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
    return " ".join(parts)


def _emit(event) -> None:
    line = _planner_event_line(event)
    if line is None:
        return
    theme.clear_active_spinner()
    for part in theme._wrap_plain_hanging(line, theme._terminal_width(), 0):
        print(part, file=sys.stderr, flush=True)


def _emit_chat(session, event) -> None:
    line = _planner_event_line(event)
    if line is None:
        return
    width = session.presenter.width if session.presenter.width is not None else theme._terminal_width()
    for part in theme._wrap_plain_hanging(line, width, 0):
        session.presenter.write(part + "\n")


def _add_chat_options(parser: argparse.ArgumentParser, prefix: str) -> None:
    parser.add_argument(
        "--repo", type=Path, default=None, dest=prefix + "repo", metavar="PATH",
        help="chat target Git repository (default: nearest repo from cwd upward, cwd/home children, or bounded auto-scan)",
    )
    parser.add_argument(
        "--level", choices=levels.LEVEL_NAMES, default=None, dest=prefix + "level",
        help="initial chat level Simple, Smart, Super, Ultra, MAX (default: saved level, else Smart)",
    )
    parser.add_argument(
        "--continue", nargs="?", const="last", default=None, dest=prefix + "continue_session",
        metavar="N",
        help="chat: resume the last saved session, or session N, from ~/Naroth/sessions/ (same as /resume or /sessions <n>; default: start fresh)",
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
        help="chat: apply changes.patch to the original checkout after the tests report a pass (verified or unverified); an applied patch is not proof tests passed; off by default",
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
            "Local Naroth coding CLI. With no subcommand it opens the Omnivareth chat prompt, "
            "or use -p/--prompt for one task and exit. No API key, cloud service, or external "
            "model service is used."
        ),
    )
    parser.add_argument("--version", action="version", version="naroth coding CLI " + __version__)
    _add_chat_options(parser, "chat_top_")
    parser.add_argument(
        "-p", "--prompt", dest="prompt", metavar="TASK", default=None,
        help="run one task and exit; use -p - to read the task from standard input",
    )
    parser.add_argument(
        "--json", action="store_true", dest="prompt_json",
        help="with --prompt, print one JSON object to stdout and no other stdout text",
    )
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
        help="after the tests report a pass (verified or unverified), apply changes.patch to the original checkout; no commit or push; an applied patch is not proof tests passed",
    )
    run.add_argument(
        "--hide-pinned-test", action="store_true", dest="hide_pinned_test",
        help="hide the pinned test file from the planner; planner sees only failing test output text",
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
    run.add_argument("--timing", action="store_true", help="print per-stage timing lines to stderr")

    chat_parser = sub.add_parser("chat", help="start the interactive Omnivareth chat (same as no subcommand)")
    _add_chat_options(chat_parser, "chat_sub_")

    selftest = sub.add_parser("self-test", help="run a real CLI smoke test in a temporary toy repository")
    selftest.add_argument("--keep", action="store_true", help="keep the temporary toy repository for inspection")
    selfcheck = sub.add_parser(
        "self-check",
        help="inspect Naroth CLI code and tests, report gaps and skills, and optionally run its own tests",
    )
    selfcheck.add_argument(
        "--run-tests", action="store_true", dest="self_check_run_tests",
        help="run the real Naroth CLI test suite; a skill counts only when the real run passes",
    )
    selfcheck.add_argument(
        "--fix", action="store_true", dest="self_check_fix",
        help="find one open known gap from the fixed list, plan and apply a real fix to Naroth's own file, run the real tests, and record the skill only on a real pass",
    )
    selfcheck.add_argument(
        "--level", choices=levels.LEVEL_NAMES, default=levels.DEFAULT_LEVEL,
        dest="self_check_level", help="level voice for the self-check summary",
    )
    verify_ci = sub.add_parser(
        "verify-ci",
        help="inspect caller-supplied CI runs JSON for one exact commit; never verified and no skill",
    )
    verify_ci.add_argument(
        "--commit", required=True,
        help="full 40-character commit SHA; the run head commit must match exactly",
    )
    verify_ci.add_argument(
        "--workflow", required=True,
        help="exact workflow path such as .github/workflows/naroth-cli.yml, or an exact workflow name with no slash and no .yml/.yaml suffix; a basename-only argument is refused and no basename match is accepted",
    )
    verify_ci.add_argument(
        "--runs-json", required=True, metavar="PATH",
        help="caller-supplied workflow-runs JSON file, or - for stdin; untrusted, no token is read and no network call is made, never passed_verified",
    )
    verify_ci.add_argument(
        "--json", action="store_true", dest="verify_ci_json",
        help="print one JSON verify-ci receipt to stdout",
    )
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


def _prompt_level(level_arg=None) -> str:
    if level_arg:
        try:
            return levels.get_level(level_arg).name
        except (ValueError, TypeError):
            return str(level_arg)
    try:
        saved = chat.load_user_state().get("level", levels.DEFAULT_LEVEL)
        return levels.get_level(saved).name
    except (ValueError, TypeError, OSError, RuntimeError):
        return levels.DEFAULT_LEVEL


def _prompt_clean_text(value, limit: int = 4000) -> str:
    text = session_resume.scrub_text("" if value is None else str(value))
    text = theme.sanitize_text(text)
    if len(text) > limit:
        text = text[:limit]
    return text


def _prompt_message(value, limit: int = 240) -> str:
    text = _prompt_clean_text(value, 4000)
    text = " ".join(text.split())
    if len(text) > limit:
        if limit <= 3:
            return text[:limit]
        text = text[:limit - 3].rstrip() + "..."
    return text


def _prompt_record(*, level, repo, status, exit_code, message,
                   changed_files=None, tests_run: int = 0,
                   tests_passed: int = 0, tests_failed: int = 0,
                   failed_tests=None, evidence=None) -> dict:
    changed = []
    if isinstance(changed_files, (list, tuple)):
        changed = [_prompt_clean_text(item, 500) for item in changed_files
                   if str(item).strip()]
    failed_names = []
    if isinstance(failed_tests, (list, tuple)):
        failed_names = [_prompt_clean_text(item, 500) for item in failed_tests
                        if str(item).strip()]
    label = evidence if isinstance(evidence, str) and evidence.strip() else status
    return {
        "level": _prompt_clean_text(level, 80),
        "repo": _prompt_clean_text(repo, 4096),
        "status": _prompt_clean_text(status, 120),
        "evidence": _prompt_clean_text(label, 120),
        "changed_files": changed,
        "tests_run": max(0, int(tests_run)),
        "tests_passed": max(0, int(tests_passed)),
        "tests_failed": max(0, int(tests_failed)),
        "failed_tests": failed_names,
        "exit_code": int(exit_code),
        "message": _prompt_message(message),
    }


def _prompt_fail(level, repo, status, exit_code, message, json_mode: bool) -> int:
    record = _prompt_record(
        level=level, repo=repo, status=status, exit_code=exit_code, message=message,
    )
    print("naroth: error: " + record["message"], file=sys.stderr)
    if json_mode:
        print(json.dumps(record, indent=2, ensure_ascii=False))
    return exit_code


def _prompt_counts(report: dict) -> tuple[int, int, int]:
    tests = report.get("tests") if isinstance(report.get("tests"), dict) else {}
    after = tests.get("after") if isinstance(tests.get("after"), dict) else {}
    counts = after.get("unittest") if isinstance(after.get("unittest"), dict) else {}
    def number(name: str) -> int:
        value = counts.get(name)
        return value if type(value) is int and value >= 0 else 0
    ran = number("ran")
    failed = number("failures") + number("errors")
    passed = max(0, ran - failed - number("skipped"))
    return ran, passed, failed


_UNITTEST_FAILURE_HEADER = re.compile(
    r"^(FAIL|ERROR):\s+(.+?)\s+\(([^()\n]+)\)\s*$"
)


def _failed_test_details(output) -> list[dict]:
    if not isinstance(output, str) or not output:
        return []
    lines = output.splitlines()
    details = []
    seen = set()
    index = 0
    while index < len(lines):
        match = _UNITTEST_FAILURE_HEADER.match(lines[index].strip())
        if not match:
            index += 1
            continue
        short_name = match.group(2).strip()
        full_name = match.group(3).strip()
        name = full_name or short_name
        failure = ""
        cursor = index + 1
        while cursor < len(lines):
            raw = lines[cursor]
            stripped = raw.strip()
            if _UNITTEST_FAILURE_HEADER.match(stripped):
                break
            if (not stripped or stripped.startswith("======")
                    or stripped.startswith("------")):
                cursor += 1
                continue
            if (stripped.startswith("Traceback (most recent call last):")
                    or stripped.startswith(("File \"", "File '"))):
                cursor += 1
                continue
            if raw.startswith((" ", "\t")):
                cursor += 1
                continue
            failure = stripped
            break
        if name and name not in seen:
            seen.add(name)
            details.append({"name": name, "failure": failure})
        index = max(index + 1, cursor)
    return details


def _run_one_shot(args) -> int:
    json_mode = bool(getattr(args, "prompt_json", False))
    level_guess = _prompt_level(args.chat_top_level)

    def usage(message: str) -> int:
        return _prompt_fail(level_guess, "", "usage_error", 2, message, json_mode)

    if args.command is not None:
        return usage("--prompt cannot be combined with a subcommand")
    if args.chat_top_continue_session is not None:
        return usage("--prompt cannot be combined with --continue")
    if args.chat_top_root and not args.chat_top_full_access:
        return usage("--root requires --full-access; default mode stays limited")
    if args.chat_top_test_timeout is not None and not 1 <= args.chat_top_test_timeout <= 900:
        return usage("--test-timeout must be from 1 to 900")
    if args.chat_top_rounds is not None and not 1 <= args.chat_top_rounds <= 80:
        return usage("--rounds must be from 1 to 80")
    task = args.prompt
    if task == "-":
        try:
            task = sys.stdin.read(4001)
        except (OSError, UnicodeError) as exc:
            return usage("could not read task from stdin: " + str(exc))
    if not isinstance(task, str):
        task = "" if task is None else str(task)
    if len(task) > 4000 or "\0" in task:
        return usage("--prompt must be at most 4000 characters without NUL")
    task = task.strip()
    if not task:
        source = " on stdin" if args.prompt == "-" else ""
        return usage("--prompt needs nonempty task text" + source)

    sink = io.StringIO()
    try:
        session = chat.ChatSession(
            repo=args.chat_top_repo,
            level=None,
            continue_session=False,
            allow_tests=bool(args.chat_top_allow_tests),
            full_access=bool(args.chat_top_full_access),
            root=bool(args.chat_top_root),
            apply_patch=bool(args.chat_top_apply_patch),
            test_timeout=args.chat_top_test_timeout,
            rounds=args.chat_top_rounds,
            plain=True,
            color=False,
            stream=sink,
            err=sink,
            emit=_emit,
        )
    except (CliError, ValueError, RuntimeError, OSError, TypeError) as exc:
        message = "blocked path: " + str(exc)
        record = _prompt_record(
            level=level_guess, repo=str(args.chat_top_repo or ""),
            status="blocked_path", exit_code=4, message=message,
        )
        print("naroth: error: " + record["message"], file=sys.stderr)
        if json_mode:
            print(json.dumps(record, indent=2, ensure_ascii=False))
        return 4

    if args.chat_top_level is not None:
        try:
            session.level = levels.get_level(args.chat_top_level).name
        except (ValueError, TypeError):
            return usage("level must be one of: " + ", ".join(levels.LEVEL_NAMES))
        session.presenter.set_level(session.level)

    goal = session_resume.scrub_text(task).strip()
    session._select_repo_for_task(goal)
    intent = talk.classify_intent(goal, repo=session.repo)
    run_task_now = False
    if intent == "general_question":
        reply = theme.sanitize_text(voice.general_question_reply(session.level))
        outcome = {
            "status": "answered", "exit_code": 0, "message": reply,
            "repo": str(session.repo or ""), "changed_files": [],
            "tests_run": 0, "tests_passed": 0, "tests_failed": 0,
            "has_report": False, "reply": reply,
        }
    elif session.repo is None:
        outcome = {
            "status": "no_repo", "exit_code": 4,
            "message": "no repository found; use --repo PATH or run inside a Git repository",
            "repo": "", "changed_files": [],
            "tests_run": 0, "tests_passed": 0, "tests_failed": 0,
            "has_report": False,
        }
    else:
        session._remember(last_repo=str(session.repo))
        if intent == "repo_question":
            answer = repo_answers.answer_question(session.repo, goal, session.level)
            reply = theme.sanitize_text(session_resume.scrub_text(answer))
            outcome = {
                "status": "answered", "exit_code": 0, "message": reply,
                "repo": str(session.repo), "changed_files": [],
                "tests_run": 0, "tests_passed": 0, "tests_failed": 0,
                "has_report": False, "reply": reply,
            }
        else:
            state, error = session._config_state()
            if error is not None:
                session.state = state
                if config_missing(session.repo):
                    message = voice.config_required_reply(
                        session.level, session.repo / ".naroth.json")
                else:
                    message = "blocked repository: " + str(error)
                outcome = {
                    "status": "blocked_path", "exit_code": 4,
                    "message": message,
                    "repo": str(session.repo), "changed_files": [],
                    "tests_run": 0, "tests_passed": 0, "tests_failed": 0,
                    "has_report": False,
                }
            else:
                run_task_now = True
    if run_task_now:
        session.state = "ready"
        session.approve = False
        sink.seek(0)
        sink.truncate(0)
        capture = io.StringIO()
        report = None
        run_error = None
        try:
            with contextlib.redirect_stderr(capture):
                report = session._run_task(goal)
        except KeyboardInterrupt:
            run_error = ("interrupted", "task interrupted")
        except (CliError, ValueError, RuntimeError, OSError, TypeError) as exc:
            run_error = ("incomplete", "task run failed: " + str(exc))
        finally:
            captured = capture.getvalue()
            if captured:
                cleaned = session_resume.scrub_text(captured)
                sys.stderr.write(cleaned)
                if not cleaned.endswith("\n"):
                    sys.stderr.write("\n")
                sys.stderr.flush()
        if run_error is not None:
            status, message = run_error
            outcome = {
                "status": status, "exit_code": 4, "message": message,
                "repo": str(session.repo or ""), "changed_files": [],
                "tests_run": 0, "tests_passed": 0, "tests_failed": 0,
                "has_report": False,
            }
        elif getattr(session, "last_refusal", None):
            refusal = str(session.last_refusal)
            outcome = {
                "status": "task_rejected", "exit_code": 4, "message": refusal,
                "repo": str(session.repo or ""), "changed_files": [],
                "tests_run": 0, "tests_passed": 0, "tests_failed": 0,
                "has_report": False, "reply": refusal,
            }
        elif not isinstance(report, dict):
            lines = [line.strip() for line in sink.getvalue().splitlines() if line.strip()]
            message = ""
            for line in reversed(lines):
                if line.lower().startswith("naroth: error: "):
                    message = line.split(":", 2)[2].strip()
                    break
            if not message:
                for line in reversed(lines):
                    if line.lower().startswith("naroth: task interrupted"):
                        message = line
                        break
            if not message and lines:
                message = lines[-1]
            outcome = {
                "status": "incomplete", "exit_code": 4,
                "message": message or "task run did not finish",
                "repo": str(session.repo or ""), "changed_files": [],
                "tests_run": 0, "tests_passed": 0, "tests_failed": 0,
                "has_report": False,
            }
        else:
            status = str(report.get("status") or "unknown")
            tests = report.get("tests") if isinstance(report.get("tests"), dict) else {}
            after_info = tests.get("after") if isinstance(tests.get("after"), dict) else {}
            after_status = str(after_info.get("status") or "not_run")
            ran, passed, failed = _prompt_counts(report)
            failed_details = []
            if status == "tests_failed" or failed > 0:
                failed_details = _failed_test_details(after_info.get("output"))
            failed_names = [item["name"] for item in failed_details]
            if runner.is_verified_evidence(report) and runner.is_verified_evidence(after_info):
                exit_code = 0
                message = "task passed and verified tests passed"
            elif status == runner.PASS_UNVERIFIED:
                exit_code = 0
                message = report.get("error") or runner.IN_BAND_NO_SKILL_LINE
            elif status == "passed_unverified" or after_status == "passed_unverified":
                exit_code = 0
                message = runner.IN_BAND_NO_SKILL_LINE
            elif status == "passed_untrusted":
                exit_code = 1
                passed = 0
                failed = 0
                message = report.get("error") or (
                    "the tests reported a pass, but the run is not verified"
                )
            elif status == "tests_failed":
                exit_code = 1
                message = "task ran but tests failed"
            elif status in ("tests_not_run", "planner_failed", "no_patch",
                            "task_error", "error"):
                exit_code = 1
                message = report.get("error") or ("task failed: " + status)
            else:
                exit_code = 4
                message = report.get("error") or ("task could not finish: " + status)
            changed = report.get("changed_files")
            if not isinstance(changed, (list, tuple)):
                changed = []
            repo_out = (report.get("repo") if isinstance(report.get("repo"), str)
                        and report.get("repo") else session.repo)
            report_evidence = report.get("evidence")
            if not isinstance(report_evidence, str) or not report_evidence.strip():
                report_evidence = runner.PASS_UNVERIFIED
            outcome = {
                "status": status, "evidence": report_evidence,
                "exit_code": exit_code, "message": message,
                "repo": repo_out, "changed_files": changed,
                "tests_run": ran, "tests_passed": passed, "tests_failed": failed,
                "failed_tests": failed_names, "failed_details": failed_details,
                "has_report": True,
            }
            session_resume.finish_session(session, 0)
    record = _prompt_record(
        level=session.level,
        repo=outcome.get("repo", str(session.repo or "")),
        status=outcome.get("status", "unknown"),
        evidence=outcome.get("evidence"),
        changed_files=outcome.get("changed_files", []),
        tests_run=outcome.get("tests_run", 0),
        tests_passed=outcome.get("tests_passed", 0),
        tests_failed=outcome.get("tests_failed", 0),
        failed_tests=outcome.get("failed_tests", []),
        exit_code=outcome.get("exit_code", 4),
        message=outcome.get("message", ""),
    )
    if json_mode:
        print(json.dumps(record, indent=2, ensure_ascii=False))
    elif outcome.get("reply"):
        print(outcome["reply"])
    elif outcome.get("has_report"):
        summary_message = record["message"]
        if record["failed_tests"]:
            summary_message += ": " + ", ".join(record["failed_tests"])
        print(voice.one_shot_summary_line(
            record["level"], status=record["status"],
            changed_files=record["changed_files"],
            tests_run=record["tests_run"], tests_passed=record["tests_passed"],
            tests_failed=record["tests_failed"], message=summary_message,
        ))
        if record["exit_code"] == 1:
            details = outcome.get("failed_details", [])
            if isinstance(details, list):
                for detail in details:
                    if not isinstance(detail, dict):
                        continue
                    name = _prompt_message(detail.get("name", ""), 500)
                    failure = _prompt_message(detail.get("failure", ""), 4000)
                    if not name:
                        continue
                    print(name + (": " + failure if failure else ""))
    if record["exit_code"] != 0:
        details = outcome.get("failed_details", [])
        if isinstance(details, list):
            for detail in details:
                if not isinstance(detail, dict):
                    continue
                name = _prompt_clean_text(detail.get("name", ""), 500)
                failure = _prompt_message(detail.get("failure", ""), 240)
                if not name:
                    continue
                line = "naroth: failed test: " + name
                if failure:
                    line += ": " + failure
                print(line, file=sys.stderr)
        print("naroth: error: " + record["message"], file=sys.stderr)
    return record["exit_code"]


_MAX_CI_JSON_BYTES = 4 * 1024 * 1024


def _read_ci_runs_document(value):
    """Read a workflow-runs JSON document without network or token access."""
    if value == "-":
        raw = sys.stdin.read(_MAX_CI_JSON_BYTES + 1)
    else:
        path = Path(value)
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > _MAX_CI_JSON_BYTES:
            raise ValueError("runs JSON must be a regular file of at most 4 MiB")
        raw = path.read_text(encoding="utf-8")
    if len(raw) > _MAX_CI_JSON_BYTES:
        raise ValueError("runs JSON is larger than 4 MiB")
    return json.loads(raw)


def _run_verify_ci(args) -> int:
    json_mode = bool(getattr(args, "verify_ci_json", False))
    try:
        document = _read_ci_runs_document(args.runs_json)
        receipt = runner.verify_ci(args.commit, args.workflow, runner.JsonCiClient(document))
    except (OSError, ValueError, RuntimeError, TypeError, runner.CiUnavailable) as exc:
        receipt = runner.verify_ci(args.commit, args.workflow, None)
        receipt["reason"] = "could not read CI runs JSON: " + theme.sanitize_text(str(exc))[:300]
        receipt["evidence"] = receipt["status"]
        receipt["verified"] = False
    try:
        selfdev.record_ci_verification(None, receipt)
    except (OSError, ValueError, RuntimeError, TypeError):
        pass
    if json_mode:
        print(json.dumps(receipt, indent=2, ensure_ascii=False, sort_keys=True))
    else:
        print("verify-ci: " + str(receipt.get("status") or "incomplete_tests"))
        print("  evidence: " + str(receipt.get("evidence") or receipt.get("status") or ""))
        print("  verified: " + ("yes" if receipt.get("verified") else "no"))
        print("  authenticated: " + ("yes" if receipt.get("authenticated") else "no"))
        print("  commit: " + str(receipt.get("commit") or ""))
        print("  workflow: " + str(receipt.get("workflow") or ""))
        run_id = receipt.get("run_id")
        print("  run id: " + (str(run_id) if run_id is not None else "(none)"))
        print("  run commit: " + str(receipt.get("run_commit") or "(none)"))
        print("  run status: " + str(receipt.get("run_status") or "(none)"))
        print("  conclusion: " + str(receipt.get("conclusion") or "(none)"))
        print("  note: " + theme.sanitize_text(str(receipt.get("note") or runner.CI_UNTRUSTED_NOTE)))
        if receipt.get("reason"):
            print("  reason: " + theme.sanitize_text(str(receipt.get("reason"))))
    return 0 if runner.ci_receipt_verified(receipt) else 1


def main(argv=None) -> int:
    release_startup_sigint_guard()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.prompt is not None:
        return _run_one_shot(args)
    if getattr(args, "prompt_json", False):
        return _prompt_fail(
            _prompt_level(), "", "usage_error", 2, "--json requires --prompt", True,
        )
    if args.command == "self-test":
        return run_self_test(keep=args.keep)
    if args.command == "self-check":
        return selfdev.run_self_check_cli(
            run_tests=bool(args.self_check_run_tests), level=args.self_check_level,
            fix=bool(getattr(args, "self_check_fix", False)),
        )
    if args.command == "verify-ci":
        return _run_verify_ci(args)
    if args.command in (None, "chat"):
        repo_arg = _chat_arg(args, "repo")
        level_arg = _chat_arg(args, "level")
        continue_session = _chat_arg(args, "continue_session", False)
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
                continue_session=continue_session,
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
            session.emit = lambda event: _emit_chat(session, event)
            return session.run()
        except (CliError, ValueError, RuntimeError, OSError, TypeError) as exc:
            _print_error(exc)
            return 1
        except KeyboardInterrupt as exc:
            level_name = level_arg if isinstance(level_arg, str) else startup_interrupt_level()
            line = "naroth: " + startup_interrupt_reply(level_name)
            detail = str(exc).strip()
            if detail:
                line += " " + detail
            try:
                print(line)
            except OSError:
                pass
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
            hide_pinned_test=getattr(args, "hide_pinned_test", False),
            test_timeout=args.test_timeout,
            rounds=args.rounds,
            level=args.level,
            full_access=args.full_access,
            root=args.root,
            apply_patch=args.apply_patch,
            emit=_emit,
            timing=args.timing,
        )

    try:
        plain_mode = theme.plain_fallback(sys.stdout, force_color=args.color, plain=args.plain)
        color = not plain_mode
        if not args.json and theme.spinner_enabled(sys.stdout, color=color, plain=plain_mode):
            with theme.Spinner(sys.stdout, f"running task at level {args.level}", color=True,
                               level=args.level):
                report = _execute_run()
        else:
            report = _execute_run()
    except TaskConfirmationRequired as exc:
        print(exc.reply)
        return 4
    except TaskPathRefused as exc:
        print(exc.reply)
        return 4
    except (CliError, ValueError, RuntimeError, OSError, TypeError) as exc:
        _print_error(exc)
        message = str(exc)
        if ".naroth.json" in message:
            return 4
        return 1
    except KeyboardInterrupt as exc:
        detail = str(exc).strip()
        print("naroth: interrupted" + (": " + detail if detail else ""), file=sys.stderr)
        return 130
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        theme.emit_human(report, sys.stdout, force_color=args.color, plain=args.plain)
    return int(report.get("exit_code", 1))


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        try:
            print("naroth: " + startup_interrupt_reply(startup_interrupt_level()))
        except OSError:
            pass
        raise SystemExit(130)
