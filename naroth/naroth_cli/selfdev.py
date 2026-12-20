"""Small readable self-development memory and self-check for Naroth CLI.

The memory is a bounded owner-only JSON file at ~/Naroth/self-development.json.
It records real task/test outcomes, failures, lessons, and skills. A skill is
marked known only after at least two real passes. A failed task type supplies
an avoid-strategy lesson to the next native planner run. No progress is faked.
"""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import time

from . import levels, runner, session_resume, theme

DATA_DIR = "Naroth"
MEMORY_FILE = "self-development.json"
MEMORY_VERSION = 1
MAX_MEMORY_BYTES = 64 * 1024
MAX_RUNS = 40
MAX_SKILLS = 40
MAX_FAILURES = 40
KNOWN_SKILL_THRESHOLD = 2
MAX_GOAL_CHARS = 200
MAX_LESSON_CHARS = 240
_STRATEGY_TYPES = {
    "rename-function": "rename-function",
    "add-helper": "add-helper",
    "add-guard": "guard-branch",
    "missing-branch": "guard-branch",
    "missing-import": "missing-import",
    "default-value": "default-value",
    "exception-type": "exception-type",
    "argument-handling": "argument-handling",
    "explicit-return": "explicit-return",
    "example-repair": "expression-repair",
    "boundary-repair": "expression-repair",
    "symbolic65-list": "expression-repair",
    "keyword-operator": "expression-repair",
    "keyword-absolute-difference": "expression-repair",
    "keyword-average": "expression-repair",
    "keyword-double": "expression-repair",
    "keyword-negated": "expression-repair",
}


def _clean_text(value, limit: int) -> str:
    text = session_resume.scrub_text("" if value is None else str(value))
    text = theme.sanitize_text(text)
    text = "".join(ch if ch >= " " and ch != "\x7f" else " " for ch in text)
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[: limit - 3].rstrip() + "..." if limit > 3 else text[:limit]
    return text


def memory_path(home=None) -> Path:
    """Return ~/Naroth/self-development.json for a safe home directory."""
    base = session_resume._safe_home(home)
    if base is None:
        raise ValueError(
            "HOME must be an absolute directory other than / and outside any Git repository"
        )
    return base / DATA_DIR / MEMORY_FILE


def _empty_state() -> dict:
    return {"version": MEMORY_VERSION, "runs": [], "skills": {}, "failures": {}}


def _normalize_state(data) -> dict | None:
    if type(data) is not dict or data.get("version") != MEMORY_VERSION:
        return None
    state = _empty_state()
    runs = data.get("runs")
    if isinstance(runs, list):
        for item in runs[-MAX_RUNS:]:
            if type(item) is not dict:
                continue
            kind = item.get("kind")
            task_type = item.get("type")
            if not isinstance(kind, str) or not isinstance(task_type, str):
                continue
            passed = item.get("passed")
            state["runs"].append({
                "kind": _clean_text(kind, 30),
                "type": _clean_text(task_type, 60),
                "goal": _clean_text(item.get("goal"), MAX_GOAL_CHARS),
                "status": _clean_text(item.get("status"), 60),
                "strategy": _clean_text(item.get("strategy"), 60),
                "tests": _clean_text(item.get("tests"), 60),
                "passed": bool(passed),
                "lesson": _clean_text(item.get("lesson"), MAX_LESSON_CHARS),
            })
    skills = data.get("skills")
    if isinstance(skills, dict):
        for name, item in list(skills.items())[:MAX_SKILLS]:
            if not isinstance(name, str) or type(item) is not dict:
                continue
            successes = item.get("successes")
            if type(successes) is not int or successes < 0:
                continue
            state["skills"][_clean_text(name, 60)] = {
                "successes": min(successes, 1_000_000),
                "known": successes >= KNOWN_SKILL_THRESHOLD,
                "last_success": _clean_text(item.get("last_success"), MAX_GOAL_CHARS),
            }
    failures = data.get("failures")
    if isinstance(failures, dict):
        for name, item in list(failures.items())[:MAX_FAILURES]:
            if not isinstance(name, str) or type(item) is not dict:
                continue
            count = item.get("count")
            if type(count) is not int or count < 0:
                count = 0
            state["failures"][_clean_text(name, 60)] = {
                "count": min(count, 1_000_000),
                "avoid_strategy": _clean_text(item.get("avoid_strategy"), 60) or None,
                "lesson": _clean_text(item.get("lesson"), MAX_LESSON_CHARS),
                "last_status": _clean_text(item.get("last_status"), 60),
                "resolved": bool(item.get("resolved")),
            }
    return state


def load_memory(home=None) -> dict:
    """Load the small memory state; return empty state for absent/bad files."""
    try:
        path = memory_path(home)
    except (ValueError, OSError, TypeError):
        return _empty_state()
    try:
        base = path.parents[1]
        folder_status = session_resume._folder_status(base, path.parent)
        if folder_status != "ok":
            return _empty_state()
        status, raw = session_resume._read_bounded_file(path, MAX_MEMORY_BYTES)
        if status != "ok" or raw is None:
            return _empty_state()
        data = json.loads(raw.decode("utf-8"))
    except (OSError, RuntimeError, ValueError, TypeError, UnicodeError, RecursionError):
        return _empty_state()
    normalized = _normalize_state(data)
    return normalized if normalized is not None else _empty_state()


def save_memory(state: dict, home=None) -> bool:
    """Atomically write the bounded memory JSON with owner-only permissions."""
    clean = _normalize_state(state) if isinstance(state, dict) else None
    if clean is None:
        return False
    try:
        path = memory_path(home)
        base = path.parents[1]
        if session_resume._folder_status(base, path.parent, create=True) != "ok":
            return False
        encoded = json.dumps(clean, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        raw = encoded.encode("utf-8")
        if len(raw) > MAX_MEMORY_BYTES:
            return False
        try:
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
                return False
        except FileNotFoundError:
            pass
        fd, tmp = tempfile.mkstemp(prefix=".selfdev-", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(encoded)
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        return True
    except (OSError, RuntimeError, ValueError, TypeError):
        return False


def classify_task_type(text: str, strategy: str | None = None) -> str:
    """Return a stable task type used to group lessons and skills."""
    if strategy and strategy in _STRATEGY_TYPES:
        return _STRATEGY_TYPES[strategy]
    value = " ".join(str(text or "").casefold().split())
    if re.search(r"\brename\b", value):
        return "rename-function"
    if re.search(r"\b(?:helper|extract|factor out)\b", value):
        return "add-helper"
    if re.search(r"\b(?:guard|divide|division|modulo|zero)\b", value):
        return "guard-branch"
    if re.search(r"\bimport\b", value):
        return "missing-import"
    if re.search(r"\bdefault\b", value):
        return "default-value"
    if re.search(r"\b(?:raise|exception|error type)\b", value):
        return "exception-type"
    if re.search(r"\b(?:branch|condition|when .* is|missing case)\b", value):
        return "guard-branch"
    if re.search(r"\b(?:argument|parameter|swap)\b", value):
        return "argument-handling"
    if re.search(r"\breturn\b", value) and not re.search(r"\b(?:test|tests)\b", value):
        return "explicit-return"
    if re.search(r"\b(?:run|start|execute)\b.*\btests?\b", value):
        return "tests"
    if re.search(
            r"\b(?:compute\w*|calculat\w*|sum|product|difference|quotient|average|mean|"
            r"double|twice|negat\w*|operator|expression|add|adds|adding|subtract\w*|"
            r"multipl\w*|divid\w*)\b|[+\-*/%]", value):
        return "expression-repair"
    return "unknown"


def _apply_outcome(state: dict, *, kind: str, task_type: str, strategy: str | None,
                   success: bool, status: str, goal: str, tests_status: str,
                   lesson: str, failure: bool = True) -> None:
    run = {
        "kind": _clean_text(kind, 30),
        "type": _clean_text(task_type, 60),
        "goal": _clean_text(goal, MAX_GOAL_CHARS),
        "status": _clean_text(status, 60),
        "strategy": _clean_text(strategy or "", 60),
        "tests": _clean_text(tests_status, 60),
        "passed": bool(success),
        "lesson": _clean_text(lesson, MAX_LESSON_CHARS) if not success else "",
    }
    state["runs"].append(run)
    state["runs"] = state["runs"][-MAX_RUNS:]
    name = run["type"]
    if success:
        previous = state["skills"].get(name) if isinstance(state["skills"].get(name), dict) else {}
        successes = int(previous.get("successes", 0)) + 1
        state["skills"][name] = {
            "successes": successes,
            "known": successes >= KNOWN_SKILL_THRESHOLD,
            "last_success": run["goal"],
        }
        if len(state["skills"]) > MAX_SKILLS:
            drop = sorted(state["skills"].items(), key=lambda item: item[1].get("successes", 0))[0][0]
            state["skills"].pop(drop, None)
        failure = state["failures"].get(name)
        if isinstance(failure, dict):
            avoid = failure.get("avoid_strategy")
            if avoid and strategy and strategy != avoid:
                failure["resolved"] = True
    elif failure:
        failure = state["failures"].get(name) if isinstance(state["failures"].get(name), dict) else {}
        avoid = strategy or failure.get("avoid_strategy")
        state["failures"][name] = {
            "count": int(failure.get("count", 0)) + 1,
            "avoid_strategy": _clean_text(avoid, 60) if avoid else None,
            "lesson": run["lesson"],
            "last_status": run["status"],
            "resolved": False,
        }
        if len(state["failures"]) > MAX_FAILURES:
            drop = sorted(state["failures"].items(), key=lambda item: item[1].get("count", 0))[0][0]
            state["failures"].pop(drop, None)


def _lesson(task_type: str, status: str, strategy: str | None, error: str) -> str:
    subject = task_type or "task"
    why = _clean_text(error, 120)
    if status == "planner_failed" and not strategy:
        base = f"{subject} could not be planned; next time use a backup plan with a different strategy."
    elif strategy:
        base = f"{subject} failed with {strategy}; next time avoid {strategy} and try a different plan."
    else:
        base = f"{subject} failed with status {status}; next time try a different plan."
    return base + (f" Last error: {why}" if why else "")


def _real_test_pass(phase: dict) -> bool:
    """Return True only when a phase shows a real unittest run with tests."""
    if not isinstance(phase, dict) or phase.get("status") != "passed":
        return False
    command = phase.get("command")
    if not isinstance(command, (list, tuple)) or not command:
        return False
    if not runner._is_unittest_command([str(part) for part in command]):
        return False
    counts = phase.get("unittest")
    if not isinstance(counts, dict):
        return False
    ran = counts.get("ran")
    if type(ran) is not int or ran < 1:
        return False
    for key in ("failures", "errors", "skipped"):
        value = counts.get(key, 0)
        if type(value) is not int or value != 0:
            return False
    return True


def record_report(home, repo, goal: str, report: dict, kind: str | None = None) -> bool:
    """Record one real task or test-run report and update skills/lessons."""
    if not isinstance(report, dict):
        return False
    status = str(report.get("status") or "")
    if not status or status == "running":
        return False
    planner = report.get("planner") if isinstance(report.get("planner"), dict) else {}
    tests = report.get("tests") if isinstance(report.get("tests"), dict) else {}
    test_only = bool(report.get("test_only")) or planner.get("kind") == "test-run"
    chosen_kind = kind or ("test-run" if test_only else "task")
    strategy = planner.get("strategy")
    if strategy is not None:
        strategy = str(strategy)
    if test_only:
        task_type = "tests"
        after = tests.get("after") if isinstance(tests.get("after"), dict) else {}
        phase = after or (tests.get("baseline") if isinstance(tests.get("baseline"), dict) else {})
        tests_status = str(phase.get("status") or "not_run")
        success = status == "passed" and tests_status == "passed" and _real_test_pass(after)
        strategy = strategy or "test-run"
    else:
        task_type = classify_task_type(goal, strategy)
        after = tests.get("after") if isinstance(tests.get("after"), dict) else {}
        tests_status = str(after.get("status") or "not_run")
        success = status == "passed" and tests_status == "passed" and _real_test_pass(after)
    recorded_status = status
    if success:
        lesson = ""
    elif status == "passed_untrusted":
        lesson = (
            f"{task_type} tests reported a pass, but the run is not verified; "
            "test code can forge an in-band proof, so do not count this as a verified pass."
        )
    elif status == "passed":
        recorded_status = "tests_unverified"
        lesson = (
            f"{task_type} claimed a pass without real unittest output with at least one test; "
            "next time run a real unittest command."
        )
    else:
        lesson = _lesson(task_type, status, strategy, str(report.get("error") or ""))
    state = load_memory(home)
    _apply_outcome(
        state, kind=chosen_kind, task_type=task_type, strategy=strategy,
        success=success, status=recorded_status, goal=goal, tests_status=tests_status, lesson=lesson,
        failure=status != "passed_untrusted",
    )
    return save_memory(state, home)


_GOAL_REQUEST_VERBS = frozenset({
    "fix", "make", "change", "update", "modify", "repair", "correct", "ensure",
    "get", "have", "let", "help", "please", "rewrite", "implement", "set", "turn",
})
_GOAL_FILLER = frozenset({
    "to", "so", "that", "it", "please", "now", "from", "the", "a", "an", "of", "in",
})
_GOAL_WORDS = {
    "returns": "return", "returning": "return", "returned": "return",
    "computes": "compute", "computing": "compute", "computed": "compute",
    "calculate": "compute", "calculates": "compute", "calculating": "compute",
    "calculated": "compute",
}


def _goal_key(goal: str) -> str:
    """Normalize a goal so reworded prompts for the same change share a task."""
    text = str(goal or "").casefold().replace("()", " ")
    tokens = re.findall(r"[a-z0-9_]+", text)
    while tokens and tokens[0] in _GOAL_REQUEST_VERBS:
        tokens.pop(0)
    kept = []
    for token in tokens:
        if token in _GOAL_FILLER:
            continue
        kept.append(_GOAL_WORDS.get(token, token))
    return " ".join(sorted(kept))


def _hint_task_type(state: dict, goal: str, kind: str) -> str:
    """Use the recorded type for this goal so hints match recorded lessons."""
    if kind == "test-run":
        return "tests"
    wanted = _clean_text(goal, MAX_GOAL_CHARS).casefold()
    if wanted:
        for run in reversed(state.get("runs", [])):
            if not isinstance(run, dict) or run.get("kind") != "task":
                continue
            run_goal = _clean_text(run.get("goal"), MAX_GOAL_CHARS).casefold()
            run_type = run.get("type")
            if run_goal == wanted and isinstance(run_type, str) and run_type:
                return run_type
        wanted_key = _goal_key(goal)
        if wanted_key:
            for run in reversed(state.get("runs", [])):
                if not isinstance(run, dict) or run.get("kind") != "task":
                    continue
                run_type = run.get("type")
                if (isinstance(run_type, str) and run_type
                        and _goal_key(run.get("goal")) == wanted_key):
                    return run_type
    return classify_task_type(goal)


def plan_hint(home, goal: str, kind: str = "task") -> dict:
    """Return a memory hint for the next planner run of the same task type."""
    state = load_memory(home)
    task_type = _hint_task_type(state, goal, kind)
    failure = state["failures"].get(task_type)
    if isinstance(failure, dict) and not failure.get("resolved"):
        avoid = failure.get("avoid_strategy")
        hint = {
            "task_type": task_type,
            "lesson": failure.get("lesson") or "",
            "previous_status": failure.get("last_status") or "",
            "retry_floor": 0 if avoid else 1,
        }
        if avoid:
            hint["avoid_strategy"] = avoid
            hint["avoid_strategies"] = [avoid]
        return hint
    skill = state["skills"].get(task_type)
    if isinstance(skill, dict) and skill.get("successes", 0) >= KNOWN_SKILL_THRESHOLD:
        return {
            "task_type": task_type,
            "known_skill": True,
            "successes": skill["successes"],
            "lesson": f"Known skill from {skill['successes']} real passes.",
        }
    return {}


def record_self_check(home, outcome: dict, *, goal: str = "naroth self-check --run-tests") -> bool:
    """Record a real self-check test run; count the skill only on a real pass."""
    if not isinstance(outcome, dict):
        return False
    ran = outcome.get("ran")
    if type(ran) is not int or ran < 0:
        ran = 0
    ok = bool(outcome.get("ok")) and ran > 0 and outcome.get("returncode") == 0
    status = "passed" if ok else "tests_failed"
    lesson = "" if ok else (
        f"self-check test run failed (exit {outcome.get('returncode')}, {ran} tests); "
        "next time inspect the failure before claiming a pass."
    )
    state = load_memory(home)
    _apply_outcome(
        state, kind="self-check", task_type="self-check", strategy="self-check-tests",
        success=ok, status=status, goal=goal, tests_status=status, lesson=lesson,
    )
    return save_memory(state, home)


def _skill_lists(state: dict) -> tuple[list[str], list[str]]:
    known: list[str] = []
    pending: list[str] = []
    for name, item in sorted(state.get("skills", {}).items()):
        if not isinstance(item, dict):
            continue
        successes = item.get("successes", 0)
        if type(successes) is not int:
            continue
        if successes >= KNOWN_SKILL_THRESHOLD:
            known.append(f"{name} ({successes} passes)")
        elif successes > 0:
            pending.append(f"{name} ({successes}/{KNOWN_SKILL_THRESHOLD} passes)")
    return known, pending


def _lesson_lines(state: dict) -> list[str]:
    lines: list[str] = []
    for name, item in sorted(state.get("failures", {}).items()):
        if not isinstance(item, dict):
            continue
        lesson = _clean_text(item.get("lesson"), MAX_LESSON_CHARS)
        if lesson:
            state_text = "resolved" if item.get("resolved") else "active"
            lines.append(f"{name} [{state_text}]: {lesson}")
    return lines[:5]


def _inspect_code(naroth_dir: Path) -> dict:
    package_dir = naroth_dir / "naroth_cli"
    test_file = naroth_dir / "tests" / "test_naroth_cli.py"
    modules: list[Path] = []
    code_lines = 0
    defined: list[tuple[str, str]] = []
    parse_errors: list[str] = []
    for path in sorted(package_dir.glob("*.py")):
        try:
            info = path.lstat()
        except OSError:
            continue
        if not stat.S_ISREG(info.st_mode) or path.is_symlink():
            continue
        text = _safe_read(path)
        if text is None:
            parse_errors.append(f"{path.name}: unreadable source")
            continue
        modules.append(path)
        code_lines += len(text.splitlines())
        try:
            tree = ast.parse(text, filename=path.name)
        except (SyntaxError, ValueError, RecursionError) as exc:
            parse_errors.append(f"{path.name}: {type(exc).__name__}")
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("__"):
                defined.append((path.name, node.name))
    test_text = _safe_read(test_file) if test_file.is_file() else None
    test_lines = len(test_text.splitlines()) if test_text is not None else 0
    test_cases = 0
    test_parse_error = False
    if test_text is not None:
        try:
            test_tree = ast.parse(test_text, filename=test_file.name)
            test_cases = sum(
                1 for node in ast.walk(test_tree)
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name.startswith("test_")
            )
        except (SyntaxError, ValueError, RecursionError):
            test_parse_error = True
    untested: list[str] = []
    if test_text is not None:
        test_words = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", test_text))
        for module_name, function_name in defined:
            if function_name not in test_words:
                label = f"{module_name}.{function_name}"
                if label not in untested:
                    untested.append(label)
    return {
        "module_count": len(modules),
        "code_lines": code_lines,
        "test_file": test_file,
        "test_file_exists": test_text is not None,
        "test_lines": test_lines,
        "test_cases": test_cases,
        "parse_errors": parse_errors,
        "test_parse_error": test_parse_error,
        "untested": untested,
    }


def _safe_read(path: Path) -> str | None:
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or path.is_symlink() or info.st_size > 1024 * 1024:
            return None
        raw = path.read_bytes()
    except OSError:
        return None
    if b"\x00" in raw:
        return None
    return raw.decode("utf-8", "replace")


def _run_own_tests(naroth_dir: Path, test_file: Path) -> dict:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(naroth_dir) + (
        os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
    )
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    started = time.monotonic()
    try:
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "-q", "tests.test_naroth_cli"],
            cwd=str(naroth_dir), env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, timeout=1200, check=False,
        )
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return {
            "ok": False, "ran": 0, "returncode": 1, "seconds": time.monotonic() - started,
            "summary": f"could not run own tests: {_clean_text(exc, 140)}",
        }
    output = proc.stdout or ""
    match = re.search(r"Ran (\d+) tests?", output)
    ran = int(match.group(1)) if match else 0
    ok = proc.returncode == 0 and ran > 0 and re.search(r"(?m)^OK(?:\s|$)", output) is not None
    summary = f"Ran {ran} test(s), exit {proc.returncode}"
    if not ok:
        failed = re.search(r"(?m)^FAILED \(([^)]*)\)", output)
        if failed:
            summary += f", {failed.group(1)}"
    return {
        "ok": bool(ok), "ran": ran, "returncode": proc.returncode,
        "seconds": time.monotonic() - started, "summary": summary,
    }


def self_check(*, naroth_dir=None, home=None, run_tests: bool = False,
               test_runner=None, level: str = "Smart") -> dict:
    """Inspect Naroth CLI source/tests, memory skills, gaps, and optionally run tests."""
    base = Path(naroth_dir) if naroth_dir is not None else Path(__file__).resolve().parent.parent
    code = _inspect_code(base)
    state = load_memory(home)
    known, pending = _skill_lists(state)
    lessons = _lesson_lines(state)
    try:
        path = memory_path(home)
        display_path = "~/" + str(path.relative_to(path.parents[1]))
    except (ValueError, OSError, TypeError):
        display_path = "(unavailable; HOME is not safe)"
    gaps: list[str] = []
    if code["parse_errors"]:
        gaps.extend("parse error: " + item for item in code["parse_errors"][:5])
    if not code["test_file_exists"]:
        gaps.append("own test file naroth/tests/test_naroth_cli.py is missing")
    elif code["test_parse_error"]:
        gaps.append("own test file has a Python syntax error")
    if code["untested"]:
        shown = ", ".join(code["untested"][:8])
        if len(code["untested"]) > 8:
            shown += f", +{len(code['untested']) - 8} more"
        gaps.append(f"{len(code['untested'])} function(s) are not named in tests: {shown}")
    if not state.get("runs"):
        gaps.append("memory has no recorded real task or test runs yet")
    if not known:
        gaps.append(
            "no known skills yet; a skill becomes known only after "
            f"{KNOWN_SKILL_THRESHOLD} real task or test passes"
        )
    test_result = None
    if run_tests:
        if code["test_file_exists"]:
            runner = test_runner if callable(test_runner) else _run_own_tests
            try:
                raw = runner(base, code["test_file"])
            except Exception as exc:  # keep self-check free of raw tracebacks
                raw = {
                    "ok": False, "ran": 0, "returncode": 1, "seconds": 0.0,
                    "summary": "own test runner failed: " + _clean_text(exc, 140),
                }
            if isinstance(raw, dict):
                ran = raw.get("ran")
                if type(ran) is not int or ran < 0:
                    ran = 0
                returncode = raw.get("returncode")
                if type(returncode) is not int:
                    returncode = 1
                test_result = {
                    "ok": bool(raw.get("ok")) and ran > 0 and returncode == 0,
                    "ran": ran, "returncode": returncode,
                    "seconds": float(raw.get("seconds", 0.0) or 0.0),
                    "summary": _clean_text(raw.get("summary"), 200),
                }
            else:
                test_result = {
                    "ok": False, "ran": 0, "returncode": 1, "seconds": 0.0,
                    "summary": "own test runner returned no result",
                }
            record_self_check(home, test_result)
            if not test_result["ok"]:
                gaps.append("own test run failed: " + (test_result["summary"] or "no summary"))
            state = load_memory(home)
            known, pending = _skill_lists(state)
            lessons = _lesson_lines(state)
            if state.get("runs"):
                gaps = [gap for gap in gaps if not gap.startswith("memory has no recorded")]
            if known:
                gaps = [gap for gap in gaps if not gap.startswith("no known skills yet")]
        else:
            test_result = {
                "ok": False, "ran": 0, "returncode": 1, "seconds": 0.0,
                "summary": "own test file is missing",
            }
            gaps.append("own test run skipped: own test file is missing")
    return {
        "level": levels.get_level(level).name if level in levels.LEVEL_NAMES else "Smart",
        "modules": code["module_count"],
        "code_lines": code["code_lines"],
        "test_lines": code["test_lines"],
        "test_cases": code["test_cases"],
        "memory_path": display_path,
        "known_skills": known,
        "pending_skills": pending,
        "lessons": lessons,
        "gaps": gaps,
        "tests": test_result,
        "run_count": len(state.get("runs", [])),
    }


def _voice_result(level: str, result: dict) -> str:
    tests = result.get("tests")
    if tests is not None:
        passed = bool(tests.get("ok"))
        templates = {
            "Simple": "Self-check done: real tests passed and recorded." if passed else "Self-check done: the real tests failed; no skill was recorded.",
            "Smart": "Self-check done. The real test run passed, so the pass was recorded." if passed else "Self-check done. The real test run failed, so no skill was recorded.",
            "Super": "Self-check finished. Real suite passed and counted." if passed else "Self-check finished. Real suite failed; nothing counted.",
            "Ultra": "Self-check complete: real suite passed; skill count updated." if passed else "Self-check complete: real suite failed; skill count unchanged.",
            "MAX": "MAX SELF-CHECK COMPLETE: REAL TESTS PASSED AND WERE RECORDED." if passed else "MAX SELF-CHECK COMPLETE: REAL TESTS FAILED. NO SKILL RECORDED.",
        }
        return templates[levels.get_level(level).name]
    templates = {
        "Simple": "Self-check inspected real code and tests. Use --run-tests to execute them.",
        "Smart": "Self-check inspected real code and tests; no test pass is recorded until --run-tests passes.",
        "Super": "Self-check read the real code and tests. Run --run-tests to execute the suite for real.",
        "Ultra": "Self-check inspection complete from source and tests; --run-tests executes the real suite.",
        "MAX": "MAX INSPECTED THE REAL CODE AND TESTS. USE --RUN-TESTS TO RUN THE SUITE FOR REAL.",
    }
    return templates[levels.get_level(level).name]


def format_self_check(result: dict, level: str = "Smart") -> str:
    """Return clean aligned text for naroth self-check."""
    chosen = levels.get_level(level).name if level in levels.LEVEL_NAMES else "Smart"
    known = ", ".join(result.get("known_skills", [])) or "none"
    pending = ", ".join(result.get("pending_skills", [])) or "none"
    lessons = result.get("lessons", [])
    lines = [
        f"SELF-CHECK // {chosen}",
        f"  {'code:':<14} {result.get('modules', 0)} modules, {result.get('code_lines', 0)} lines",
        f"  {'tests:':<14} {result.get('test_cases', 0)} test cases in {result.get('test_lines', 0)} lines",
        f"  {'memory:':<14} {result.get('memory_path', '(unavailable)')} ({result.get('run_count', 0)} runs)",
        f"  {'known skills:':<14} {known}",
        f"  {'pending:':<14} {pending}",
        f"  {'lessons:':<14} {len(lessons)} recorded",
    ]
    for lesson in lessons:
        lines.append("    - " + _clean_text(lesson, 200))
    gaps = result.get("gaps", [])
    lines.append(f"  {'gaps:':<14} {len(gaps)}")
    if gaps:
        for gap in gaps[:10]:
            lines.append("    - " + _clean_text(gap, 200))
    else:
        lines.append("    - none found in the inspected code and tests")
    tests = result.get("tests")
    if tests is None:
        lines.append(f"  {'test run:':<14} not run (add --run-tests to execute the real CLI test suite)")
    else:
        state = "PASSED" if tests.get("ok") else "FAILED"
        lines.append(
            f"  {'test run:':<14} {state} ({tests.get('ran', 0)} tests, exit {tests.get('returncode', 1)}, "
            f"{tests.get('seconds', 0.0):.1f}s)"
        )
        if tests.get("summary"):
            lines.append(f"  {'run detail:':<14} {_clean_text(tests.get('summary'), 180)}")
    lines.append(f"  {'result:':<14} {_voice_result(chosen, result)}")
    return "\n".join(theme.sanitize_text(line) for line in lines) + "\n"


def run_self_check_cli(*, run_tests: bool = False, level: str = "Smart", home=None) -> int:
    """Run self-check for the CLI and print aligned plain text."""
    result = self_check(home=home, run_tests=run_tests, level=level)
    sys.stdout.write(format_self_check(result, level=level))
    sys.stdout.flush()
    tests = result.get("tests")
    if tests is not None and not tests.get("ok"):
        return 1
    return 0
