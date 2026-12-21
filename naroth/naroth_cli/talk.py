"""Natural terminal intent handling for Naroth CLI.

Classifies input as a test run, repository question, change request, general
question, small talk, or unclear text. Repository answers use real inspected
files. Unanswerable general questions get one clear line and no invented facts.
"""
from __future__ import annotations

from pathlib import Path
import re

from . import repo_answers, runner, session_resume, selfdev, theme, voice

SHOW_FILE_MAX_LINES = 80
SHOW_FILE_MAX_BYTES = 64 * 1024
_FILE_MENTION_RE = re.compile(
    r"(?<![A-Za-z0-9_./-])((?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.[A-Za-z0-9]{1,12})(?![A-Za-z0-9_./-])"
)

_TEST_RUN_RE = re.compile(
    r"^(?:(?:hey|hi|hello|naroth|please|pls)[,\s]+)*"
    r"(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?"
    r"(?:run|start|execute|do)\s+"
    r"(?:(?:the|all|my|our|this|repo|repository|project|configured)\s+)*"
    r"tests?(?:\s+(?:now|please|for me|in (?:this|the) (?:repo|repository|project)))*"
    r"[.!?]?$",
    re.I,
)
_TEST_SUITE_RE = re.compile(
    r"^(?:(?:hey|hi|hello|naroth|please|pls)[,\s]+)*"
    r"(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?"
    r"(?:run|start|execute)\s+(?:the\s+)?test\s+suite(?:\s+(?:now|please|for me))?[.!?]?$",
    re.I,
)
_QUESTION_START = re.compile(
    r"^(?:what|which|where|who|how|when|why|is|are|does|do|did|can|could|"
    r"should|would|will)\b",
    re.I,
)
_FOLLOW_PREFIX = (
    r"^(?:(?:hey|hi|hello|naroth|please|pls)\b[\s,]*)*"
    r"(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?"
)
_WHY_FAILED_RE = re.compile(
    _FOLLOW_PREFIX +
    r"(?:why\s+did\s+(?:that|it|this|the\s+(?:last\s+)?(?:run|task|test\s+run)|the\s+tests?)\s+fail"
    r"|why\s+(?:did|does)\s+(?:that|it|this)\s+not\s+(?:work|pass)"
    r"|what\s+went\s+wrong(?:\s+with\s+(?:that|it|the\s+last\s+run))?"
    r"|what\s+was\s+the\s+error(?:\s+message)?(?:\s+from\s+(?:that|it|the\s+last\s+run))?"
    r"|what\s+error\s+did\s+(?:that|it)\s+give"
    r"|what\s+did\s+(?:that|it)\s+fail\s+with"
    r"|explain\s+(?:that|the\s+last\s+run)\s+failure"
    r")[.!?]*$",
    re.I,
)
_RERUN_TESTS_RE = re.compile(
    _FOLLOW_PREFIX +
    r"(?:"
    r"(?:run|rerun|re-?run|start|execute|do|try)\s+"
    r"(?:them|it|that|the\s+tests?|tests|the\s+test\s+suite|the\s+test\s+run)\s+"
    r"(?:again|once\s+more|one\s+more\s+time)"
    r"|(?:rerun|re-?run)\s+(?:the\s+)?(?:tests?|test\s+suite|test\s+run|them|it|that)"
    r")[.!?]*$",
    re.I,
)
_CHANGED_FILES_RE = re.compile(
    _FOLLOW_PREFIX +
    r"(?:"
    r"what\s+(?:did|have)\s+you\s+(?:change[ds]?|edit(?:ed)?|modif(?:y|ied)|fix(?:ed)?|touch(?:ed)?)"
    r"|what\s+(?:file|files)\s+(?:did|have)\s+you\s+(?:change[ds]?|edit(?:ed)?|modif(?:y|ied)|fix(?:ed)?)"
    r"|which\s+(?:file|files)\s+(?:did|have)\s+you\s+(?:change[ds]?|edit(?:ed)?|modif(?:y|ied)|fix(?:ed)?)"
    r"|what\s+(?:file|files)\s+(?:changed|was\s+changed|were\s+changed)"
    r"|which\s+(?:file|files)\s+(?:changed|was\s+changed|were\s+changed)"
    r"|what\s+(?:changed|was\s+changed|were\s+changed)"
    r"|what\s+did\s+(?:that|it)\s+change"
    r"|show\s+(?:me\s+)?(?:the\s+(?:last\s+)?changed\s+files?|the\s+files?\s+changed|changed\s+files?)"
    r"|show\s+(?:me\s+)?what\s+(?:you\s+)?changed"
    r"|list\s+(?:the\s+)?(?:changed\s+)?files?"
    r"|list\s+(?:what|which)\s+(?:changed|files?\s+changed)"
    r")[.!?]*$",
    re.I,
)
_SHOW_FILE_RE = re.compile(
    _FOLLOW_PREFIX +
    r"(?:show|print|display|open)\s+(?:me\s+)?(?:"
    r"(?:that|this)\s+file"
    r"|the\s+(?:last\s+)?(?:changed\s+|named\s+|just\s+)?file"
    r"|the\s+file\s+(?:you\s+)?(?:just\s+)?(?:changed|named)"
    r")"
    r"[.!?]*$",
    re.I,
)
_NAMED_SHOW_FILE_RE = re.compile(
    _FOLLOW_PREFIX +
    r"(?:show|print|display|open)\s+(?:me\s+)?"
    r"(?P<file>(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.[A-Za-z0-9]{1,12})"
    r"[.!?]*$",
    re.I,
)
_PHASE_TEXT = {
    "thinking": "thinking",
    "reading": "reading repository",
    "editing": "editing files",
    "running tests": "running tests",
    "tests": "running tests",
}


def is_test_run_request(text: str) -> bool:
    """Return True only for a clear request to run the configured tests."""
    if not isinstance(text, str):
        return False
    value = " ".join(text.strip().split())
    if not value:
        return False
    return bool(_TEST_RUN_RE.fullmatch(value) or _TEST_SUITE_RE.fullmatch(value))


def is_general_question(text: str) -> bool:
    """Return True for a question-shaped line that is not a small-talk category."""
    if not isinstance(text, str):
        return False
    value = text.strip()
    if not value:
        return False
    return value.endswith("?") or bool(_QUESTION_START.match(value))


def follow_up_kind(text: str) -> str | None:
    """Return the follow-up kind for a line about the last run, or None."""
    if not isinstance(text, str):
        return None
    value = " ".join(text.strip().split())
    if not value:
        return None
    if _WHY_FAILED_RE.fullmatch(value):
        return "why_failed"
    if _RERUN_TESTS_RE.fullmatch(value):
        return "rerun_tests"
    if _SHOW_FILE_RE.fullmatch(value) or _NAMED_SHOW_FILE_RE.fullmatch(value):
        return "show_file"
    if _CHANGED_FILES_RE.fullmatch(value):
        return "changed_files"
    return None


def classify_intent(text: str, *, repo=None) -> str:
    """Classify chat input into one of the natural terminal intents."""
    if not isinstance(text, str) or not text.strip():
        return "unclear"
    value = text.strip()
    if follow_up_kind(value) is not None:
        return "follow_up"
    if is_test_run_request(value):
        return "test_run"
    if voice.is_task_request(value):
        return "change_request"
    if repo_answers.is_repo_question(value, repo=repo):
        return "repo_question"
    category = voice.classify_small_talk(value)
    if category is not None:
        return "general_question" if category == "question" else "small_talk"
    if is_general_question(value):
        return "general_question"
    return "unclear"


def progress_label(level: str, phase: str) -> str:
    """Return a clear live-status label for one real work phase."""
    key = " ".join(str(phase or "").strip().casefold().split())
    label = _PHASE_TEXT.get(key, key or "working")
    return f"{label} at level {level}"


def make_progress(session):
    """Return a small callback that updates the live presenter phase."""
    def update(phase):
        session.presenter.update_work(progress_label(session.level, phase))
    return update


def task_hooks(session, goal: str, test_only: bool = False) -> dict:
    """Return additive run_task hooks for memory reuse and live phases."""
    kind = "test-run" if test_only else "task"
    hint = selfdev.plan_hint(session.home, goal, kind=kind)
    hooks = {"progress": make_progress(session), "memory_hint": hint}
    if test_only:
        hooks["test_only"] = True
    return hooks


def record_task(session, goal: str, report: dict, test_only: bool = False) -> None:
    """Record a real finished report in Naroth's self-development memory."""
    kind = "test-run" if test_only else "task"
    selfdev.record_report(session.home, session.repo, goal, report, kind=kind)


def _files_text(report: dict) -> str:
    changed_raw = report.get("changed_files")
    changed = []
    if isinstance(changed_raw, (list, tuple)):
        changed = [str(item) for item in changed_raw if str(item).strip()]
    if not changed:
        return "no files"
    shown = ", ".join(changed[:3])
    if len(changed) > 3:
        shown += f" +{len(changed) - 3} more"
    return shown


def _short_error(report: dict, limit: int = 120) -> str:
    text = session_resume.scrub_text(str(report.get("error") or ""))
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[: limit - 3].rstrip() + "..."
    return theme.sanitize_text(text)


def task_explanation(level: str, report: dict) -> str:
    """Explain a finished task or test run in plain level-voice words."""
    data = report if isinstance(report, dict) else {}
    planner = data.get("planner") if isinstance(data.get("planner"), dict) else {}
    tests = data.get("tests") if isinstance(data.get("tests"), dict) else {}
    after = tests.get("after") if isinstance(tests.get("after"), dict) else {}
    baseline = tests.get("baseline") if isinstance(tests.get("baseline"), dict) else {}
    status = str(data.get("status") or "unknown")
    # Missing evidence labels are treated as unverified.
    if status == runner.PASS_VERIFIED and not (
            runner.is_verified_evidence(data) and runner.is_verified_evidence(after)):
        status = runner.PASS_UNVERIFIED
    test_only = bool(data.get("test_only")) or planner.get("kind") == "test-run"
    files = _files_text(data)
    error = _short_error(data)
    after_status = str(after.get("status") or "not_run")
    baseline_status = str(baseline.get("status") or "not_run")
    reason = session_resume.scrub_text(str(tests.get("reason") or ""))
    reason = theme.sanitize_text(" ".join(reason.split())[:120])

    if test_only:
        if status == runner.PASS_VERIFIED:
            key = "test_passed_verified"
        elif status == runner.PASS_UNVERIFIED:
            key = "test_passed_unverified"
        elif status == "passed_untrusted":
            key = "test_passed_untrusted"
        elif status == "tests_not_run":
            key = "test_not_run"
        elif status == "tests_failed":
            key = "test_failed"
        else:
            key = "test_error"
    elif status == runner.PASS_VERIFIED:
        key = "task_passed_verified_fixed" if baseline_status == "failed" else "task_passed_verified"
    elif status == runner.PASS_UNVERIFIED:
        key = "task_passed_unverified"
    elif status == "passed_untrusted":
        key = "task_passed_untrusted"
    elif status == "tests_failed":
        key = "task_tests_failed"
    elif status == "planner_failed":
        key = "planner_failed"
    elif status == "tests_not_run":
        key = "tests_not_run"
    else:
        key = "task_error"

    values = {"files": files, "error": error or reason or status, "status": status.upper()}
    unverified = runner.IN_BAND_NO_SKILL_LINE
    templates = {
        "Simple": {
            "test_passed_verified": "The isolated test run passed and the result is verified.",
            "test_passed_unverified": unverified,
            "test_passed_untrusted": "The tests reported a pass, but the run is not verified and no test skill is awarded.",
            "test_failed": "I ran the tests and they failed.",
            "test_not_run": "I did not run the tests: " + "{error}",
            "test_error": "The test run did not pass: " + "{error}",
            "task_passed_verified_fixed": "I changed {files}; the isolated tests failed before and passed after, and the result is verified.",
            "task_passed_verified": "I changed {files}; the isolated tests passed and the result is verified.",
            "task_passed_unverified": "I changed {files}. " + unverified,
            "task_passed_untrusted": "I changed {files}; the tests reported a pass, but the run is not verified and no test skill is awarded.",
            "task_tests_failed": "I changed {files}, but the tests still failed.",
            "planner_failed": "I did not change any files: " + "{error}",
            "tests_not_run": "I changed {files}, but the tests did not run: " + "{error}",
            "task_error": "The task did not finish: " + "{error}",
        },
        "Smart": {
            "test_passed_verified": "I ran the configured tests in isolation and they passed; the result is verified.",
            "test_passed_unverified": unverified,
            "test_passed_untrusted": "The configured tests reported a pass, but the run is not verified and no test skill is awarded.",
            "test_failed": "I ran the configured tests, and they failed.",
            "test_not_run": "I did not run the tests: " + "{error}",
            "test_error": "The test run did not pass: " + "{error}",
            "task_passed_verified_fixed": "I changed {files}; the isolated tests failed before and passed after, and the result is verified.",
            "task_passed_verified": "I changed {files}; the isolated tests passed and the result is verified.",
            "task_passed_unverified": "I changed {files}. " + unverified,
            "task_passed_untrusted": "I changed {files}; the tests reported a pass, but the run is not verified and no test skill is awarded.",
            "task_tests_failed": "I changed {files}, but the tests still failed.",
            "planner_failed": "I did not change any files: " + "{error}",
            "tests_not_run": "I changed {files}, but the tests did not run: " + "{error}",
            "task_error": "The task did not finish: " + "{error}",
        },
        "Super": {
            "test_passed_verified": "Ran the tests in isolation. They passed; the result is verified.",
            "test_passed_unverified": unverified,
            "test_passed_untrusted": "Tests reported a pass, but the run is not verified and no test skill is awarded.",
            "test_failed": "Ran the tests. They failed.",
            "test_not_run": "Tests did not run: " + "{error}",
            "test_error": "Test run stopped short: " + "{error}",
            "task_passed_verified_fixed": "Changed {files}; isolated tests were red, now green and verified.",
            "task_passed_verified": "Changed {files}; isolated tests passed and the result is verified.",
            "task_passed_unverified": "Changed {files}. " + unverified,
            "task_passed_untrusted": "Changed {files}; tests reported a pass, but the run is not verified and no test skill is awarded.",
            "task_tests_failed": "Changed {files}, but tests still fail.",
            "planner_failed": "No files changed: " + "{error}",
            "tests_not_run": "Changed {files}, but tests did not run: " + "{error}",
            "task_error": "Task stopped: " + "{error}",
        },
        "Ultra": {
            "test_passed_verified": "The configured tests ran in isolation and passed; the result is verified.",
            "test_passed_unverified": unverified,
            "test_passed_untrusted": "The configured tests reported a pass, but the run is not verified and no test skill is awarded.",
            "test_failed": "The configured tests ran and failed.",
            "test_not_run": "The tests were not run: " + "{error}",
            "test_error": "The test run did not pass: " + "{error}",
            "task_passed_verified_fixed": "Changed {files}; isolated tests failed before the edit and passed after it, verified.",
            "task_passed_verified": "Changed {files}; the isolated tests passed and the result is verified.",
            "task_passed_unverified": "Changed {files}. " + unverified,
            "task_passed_untrusted": "Changed {files}; the tests reported a pass, but the run is not verified and no test skill is awarded.",
            "task_tests_failed": "Changed {files}; the tests still failed.",
            "planner_failed": "No files were changed: " + "{error}",
            "tests_not_run": "Changed {files}; the tests did not run: " + "{error}",
            "task_error": "The task did not finish: " + "{error}",
        },
        "MAX": {
            "test_passed_verified": "MAX RAN THE CONFIGURED TESTS IN ISOLATION. THEY PASSED AND THE RESULT IS VERIFIED.",
            "test_passed_unverified": unverified,
            "test_passed_untrusted": "MAX: THE TESTS REPORTED A PASS, BUT THE RUN IS NOT VERIFIED AND NO TEST SKILL IS AWARDED.",
            "test_failed": "MAX RAN THE CONFIGURED TESTS. THEY FAILED.",
            "test_not_run": "MAX DID NOT RUN THE TESTS: " + "{error}",
            "test_error": "MAX TEST RUN STOPPED: " + "{error}",
            "task_passed_verified_fixed": "MAX CHANGED {files}; ISOLATED TESTS FAILED BEFORE AND PASSED AFTER; VERIFIED.",
            "task_passed_verified": "MAX CHANGED {files}; ISOLATED TESTS PASSED AND THE RESULT IS VERIFIED.",
            "task_passed_unverified": "MAX CHANGED {files}. " + unverified,
            "task_passed_untrusted": "MAX CHANGED {files}; THE TESTS REPORTED A PASS, BUT THE RUN IS NOT VERIFIED AND NO TEST SKILL IS AWARDED.",
            "task_tests_failed": "MAX CHANGED {files}, BUT TESTS STILL FAILED.",
            "planner_failed": "MAX CHANGED NO FILES: " + "{error}",
            "tests_not_run": "MAX CHANGED {files}, BUT TESTS DID NOT RUN: " + "{error}",
            "task_error": "MAX TASK STOPPED: " + "{error}",
        },
    }
    template = templates[level][key] if level in templates else templates["Smart"][key]
    line = template.format(**values)
    memory = planner.get("memory") if isinstance(planner.get("memory"), dict) else {}
    skipped = memory.get("skipped")
    if isinstance(skipped, list) and skipped:
        skipped_text = ", ".join(str(item) for item in skipped if str(item))
        if skipped_text:
            if level == "MAX":
                line += " MEMORY SKIPPED PREVIOUS FAILED STRATEGY: " + skipped_text.upper() + "."
            else:
                line += f" Memory skipped the earlier failed strategy: {skipped_text}."
    return theme.sanitize_text("naroth: " + line)


def _no_last_run_line(level: str) -> str:
    templates = {
        "Simple": "I have no last run yet. There is no run in this repo yet. Give me a task or run the tests first.",
        "Smart": "I have no last run in this chat yet. There is no run in this repo yet. Give me a task or run the tests first, then ask again.",
        "Super": "No last run yet. There is no run in this repo yet. Give me a task or run the tests first.",
        "Ultra": "I have no last run in context yet. There is no run in this repo yet. Start a task or test run first.",
        "MAX": "MAX HAS NO LAST RUN YET. THERE IS NO RUN IN THIS REPO YET. GIVE MAX A TASK OR RUN THE TESTS FIRST.",
    }
    return templates.get(level, templates["Smart"])


def _why_failed_line(level: str, report: dict) -> str:
    status = str(report.get("status") or "unknown")
    tests = report.get("tests") if isinstance(report.get("tests"), dict) else {}
    after = tests.get("after") if isinstance(tests.get("after"), dict) else {}
    planner = report.get("planner") if isinstance(report.get("planner"), dict) else {}
    detail = _short_error(report, 400)
    if not detail:
        for candidate in (after.get("reason"), tests.get("reason"), planner.get("summary")):
            text = session_resume.scrub_text(str(candidate or ""))
            text = theme.sanitize_text(" ".join(text.split()))
            if text:
                detail = text[:400]
                break
    if status == runner.PASS_VERIFIED and not (
            runner.is_verified_evidence(report) and runner.is_verified_evidence(after)):
        return runner.IN_BAND_NO_SKILL_LINE
    if status == runner.PASS_VERIFIED:
        templates = {
            "Simple": "The last run passed in isolation and the result is verified.",
            "Smart": "The last run passed in isolation; the result is verified.",
            "Super": "Last run passed in isolation and is verified; there is no failure to explain.",
            "Ultra": "The last run passed in isolation and the result is verified.",
            "MAX": "MAX READ THE LAST RUN: IT PASSED IN ISOLATION AND THE RESULT IS VERIFIED.",
        }
        return templates.get(level, templates["Smart"])
    if status == runner.PASS_UNVERIFIED:
        return runner.IN_BAND_NO_SKILL_LINE
    if status == "passed_untrusted":
        templates = {
            "Simple": "The last run is not verified: the tests reported a pass, but no test skill is awarded.",
            "Smart": "The last run has status passed_untrusted: the tests reported a pass, but the run is not verified and no test skill is awarded.",
            "Super": "Last run is not verified ({status}): the tests reported a pass, but no test skill is awarded.",
            "Ultra": "The last run has status {status}: the tests reported a pass, but the run is not verified.",
            "MAX": "MAX READ THE LAST RUN: IT IS NOT VERIFIED. THE TESTS REPORTED A PASS, BUT NO TEST SKILL IS AWARDED.",
        }
        return templates.get(level, templates["Smart"])
    detail = detail or ("status " + status)
    templates = {
        "Simple": "The last run failed: {detail}",
        "Smart": "The last run failed with status {status}: {detail}",
        "Super": "Last run failed ({status}): {detail}",
        "Ultra": "The last run failed with status {status}. Error: {detail}",
        "MAX": "MAX READ THE LAST RUN: IT FAILED WITH STATUS {STATUS}: {DETAIL}",
    }
    line = templates.get(level, templates["Smart"]).format(
        status=status, STATUS=status.upper(), detail=detail, DETAIL=detail.upper(),
    )
    return line.upper() if level == "MAX" else theme.sanitize_text(line)


def _changed_files_line(level: str, report: dict) -> str:
    raw = report.get("changed_files")
    files = []
    if isinstance(raw, (list, tuple)):
        files = [str(item) for item in raw if str(item).strip()]
    if not files:
        templates = {
            "Simple": "The last run did not change any files.",
            "Smart": "The last run changed no files.",
            "Super": "No files changed in the last run.",
            "Ultra": "The last run changed no files.",
            "MAX": "MAX READ THE LAST RUN: IT CHANGED NO FILES.",
        }
        return templates.get(level, templates["Smart"])
    shown = ", ".join(files[:10])
    if len(files) > 10:
        shown += f" +{len(files) - 10} more"
    templates = {
        "Simple": "The last run changed: {files}.",
        "Smart": "The last run changed: {files}.",
        "Super": "Last run changed: {files}.",
        "Ultra": "Files changed in the last run: {files}.",
        "MAX": "MAX READ THE LAST RUN: IT CHANGED {files}.",
    }
    line = templates.get(level, templates["Smart"]).format(files=shown)
    return line.upper() if level == "MAX" else theme.sanitize_text(line)


def _show_target(session, report: dict, raw_text: str) -> tuple[str | None, Path | None]:
    """Return the last changed or named repo file for a show-file request."""
    repo = getattr(session, "repo", None)
    if repo is None:
        return None, None
    try:
        root = Path(repo).resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return None, None
    candidates: list[str] = []
    named = _NAMED_SHOW_FILE_RE.fullmatch(" ".join(str(raw_text or "").strip().split()))
    if named is not None:
        candidates.append(named.group("file"))
    changed = report.get("changed_files") if isinstance(report, dict) else None
    if isinstance(changed, (list, tuple)):
        candidates.extend(str(item) for item in changed if str(item).strip())
    goal = str(report.get("goal") or "") if isinstance(report, dict) else ""
    for match in _FILE_MENTION_RE.finditer(goal):
        candidates.append(match.group(1))
    for match in _FILE_MENTION_RE.finditer(str(raw_text or "")):
        candidates.append(match.group(1))
    seen = set()
    for item in candidates:
        value = str(item).strip().replace("\\", "/")
        if not value or value in seen:
            continue
        seen.add(value)
        if value.startswith("/") or ".." in value.split("/"):
            continue
        current = root
        safe = True
        for part in value.split("/"):
            if part in ("", "."):
                continue
            current = current / part
            if current.is_symlink():
                safe = False
                break
        if not safe:
            continue
        try:
            resolved = current.resolve(strict=True)
            if not resolved.is_relative_to(root) or not resolved.is_file():
                continue
        except (OSError, RuntimeError, ValueError):
            continue
        return value, resolved
    return None, None


def _show_file_cut_line(level: str, shown: int, total: int, byte_cut: bool) -> str:
    templates = {
        "Simple": "Only the first {shown} lines are shown; the file has {total} lines. The rest is not shown.",
        "Smart": "Showing the first {shown} of {total} lines; the rest is not shown.",
        "Super": "First {shown} lines shown of {total}; the rest stays hidden.",
        "Ultra": "Bounded to the first {shown} lines of {total}.",
        "MAX": "MAX SHOWED ONLY THE FIRST {shown} OF {total} LINES. THE REST IS NOT SHOWN.",
    }
    line = templates.get(level, templates["Smart"]).format(shown=shown, total=total)
    if byte_cut:
        line += " The file is larger than 64 KiB; only the first part was read."
    return line.upper() if level == "MAX" else line


def _show_file_content(session, raw_text: str, report: dict) -> None:
    name, path = _show_target(session, report, raw_text)
    if path is None:
        templates = {
            "Simple": "The last run did not change or name a file I can show.",
            "Smart": "The last run did not change or name a file I can show.",
            "Super": "No changed or named file from the last run to show.",
            "Ultra": "The last run has no changed or named file to show.",
            "MAX": "MAX FOUND NO CHANGED OR NAMED FILE FROM THE LAST RUN TO SHOW.",
        }
        reply = theme.sanitize_text(templates.get(session.level, templates["Smart"]))
        session._say(reply)
        session._record_turn("chat", raw_text, reply)
        return
    try:
        with path.open("rb") as stream:
            raw = stream.read(SHOW_FILE_MAX_BYTES + 1)
    except OSError:
        reply = theme.sanitize_text("I could not read " + name + ".")
        session._say(reply)
        session._record_turn("chat", raw_text, reply)
        return
    byte_cut = len(raw) > SHOW_FILE_MAX_BYTES
    raw = raw[:SHOW_FILE_MAX_BYTES]
    text = raw.decode("utf-8", "replace")
    lines = text.splitlines()
    total = len(lines)
    shown = lines[:SHOW_FILE_MAX_LINES]
    line_cut = total > len(shown)
    panel_title = f"NAROTH // {session.level} // file {name}"
    panel_lines = [theme.sanitize_text(line) for line in shown]
    if line_cut or byte_cut:
        panel_lines.append(theme.sanitize_text(_show_file_cut_line(
            session.level, len(shown), max(total, len(shown)), byte_cut,
        )))
    if not panel_lines:
        panel_lines = ["(empty file)"]
    session._out_panel(panel_title, panel_lines)
    reply = f"showed {name} ({len(shown)} of {total} line(s))"
    session._record_turn("chat", raw_text, reply)


def handle_follow_up(session, raw_text: str, kind: str | None = None) -> None:
    """Answer or rerun from the last run without planning a new task."""
    kind = kind or follow_up_kind(raw_text)
    report = getattr(session, "last_report", None)
    if not isinstance(report, dict):
        report = None
    if kind == "rerun_tests":
        if report is None:
            reply = theme.sanitize_text(_no_last_run_line(session.level))
            session._say(reply)
            session._record_turn("chat", raw_text, reply)
            return
        session._run_task("Run the tests.", test_only=True)
        return
    if report is None:
        reply = _no_last_run_line(session.level)
    elif kind == "why_failed":
        reply = _why_failed_line(session.level, report)
    elif kind == "changed_files":
        reply = _changed_files_line(session.level, report)
    elif kind == "show_file":
        _show_file_content(session, raw_text, report)
        return
    else:
        reply = _no_last_run_line(session.level)
    reply = theme.sanitize_text(reply)
    session._say(reply)
    session._record_turn("chat", raw_text, reply)


def route_chat(session, raw_text: str, routed: str) -> str:
    """Route one non-command chat line through real talk/task handling."""
    intent = classify_intent(routed, repo=session.repo)
    if intent == "follow_up":
        handle_follow_up(session, raw_text, follow_up_kind(routed))
        return "follow_up"
    if intent == "test_run":
        session._handle_task(routed, test_only=True)
        return "test_run"
    if intent == "repo_question":
        if session.repo is None:
            session._missing_repo_reply()
            return "repo_question"
        answer = session_resume.scrub_text(
            repo_answers.answer_question(session.repo, routed, session.level)
        )
        session._say(answer)
        session._record_turn("chat", raw_text, answer)
        return "repo_question"
    if intent == "change_request" or session._repo_defines_named_target(routed):
        session._handle_task(routed)
        return "change_request"
    if intent == "general_question":
        reply = voice.general_question_reply(session.level)
    else:
        reply = voice.reply(routed, session.level)
        if reply is None:
            reply = voice.reply("unclear", session.level)
    session._say(reply)
    session._record_turn("chat", raw_text, reply)
    return intent
