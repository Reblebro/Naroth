"""Natural terminal intent handling for Naroth CLI.

Classifies input as a test run, repository question, change request, general
question, small talk, or unclear text. Repository answers use real inspected
files. Unanswerable general questions get one clear line and no invented facts.
"""
from __future__ import annotations

import copy
from pathlib import Path
import re

from . import core, repo_answers, runner, session_resume, selfdev, theme, voice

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


def classify_intent(text: str, *, repo=None, context=None) -> str:
    """Classify chat input into one of the natural terminal intents."""
    if not isinstance(text, str) or not text.strip():
        return "unclear"
    value = repo_answers.normalize_question_text(text).strip()
    if not value:
        return "unclear"
    if follow_up_kind(value) is not None:
        return "follow_up"
    if is_test_run_request(value):
        return "test_run"
    category = voice.classify_small_talk(value)
    if category is not None and category != "question":
        return "small_talk"
    if repo_answers.is_repo_question(value, repo=repo, context=context):
        return "repo_question"
    if voice.is_task_request(value) or core.is_secret_task_request(value):
        return "change_request"
    if category is not None:
        return "general_question"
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


def _plain_planner_reason(error: str) -> tuple[str, str]:
    """Return a plain planner reason and next step without internal names."""
    text = " ".join(str(error or "").split())
    lower = text.lower()
    if "more than one repository function" in lower:
        found = ""
        match = re.search(r"more than one repository function:\s*([^.\n]+)", text, re.I)
        if match is not None:
            found = " ".join(match.group(1).split()).strip(" ,;:")
        detail = f": {found}" if found else ""
        return (f"The task matches more than one function{detail}.",
                "Name one file and one function, or use /help.")
    if ("explicit function reference" in lower
            or "top-level python function" in lower
            or "could not match" in lower):
        return ("I could not match the task to one function in this repository.",
                "Name the file and the exact change, or use /help.")
    if "no file change" in lower or "produced no" in lower:
        return ("The planner found no file change to make.",
                "Name the file and the exact change, or use /help.")
    if ".naroth.json" in lower:
        return ("The task tried to change .naroth.json.",
                "Leave .naroth.json alone and name the file to change, or use /help.")
    return ("The planner could not make a plan for this task.",
            "Name the file and the exact change, or use /help.")


def task_explanation(level: str, report: dict) -> str:
    """Explain a finished task or test run in plain level-voice words."""
    data = report if isinstance(report, dict) else {}
    planner = data.get("planner") if isinstance(data.get("planner"), dict) else {}
    tests = data.get("tests") if isinstance(data.get("tests"), dict) else {}
    after = tests.get("after") if isinstance(tests.get("after"), dict) else {}
    baseline = tests.get("baseline") if isinstance(tests.get("baseline"), dict) else {}
    status = str(data.get("status") or "unknown")
    if status == runner.PASS_VERIFIED and not (
            runner.is_verified_evidence(data) and runner.is_verified_evidence(after)):
        status = runner.PASS_UNVERIFIED
    test_only = bool(data.get("test_only")) or planner.get("kind") == "test-run"
    files = _files_text(data)
    after_status = str(after.get("status") or "not_run")
    baseline_status = str(baseline.get("status") or "not_run")
    apply_info = data.get("apply") if isinstance(data.get("apply"), dict) else {}
    applied = str(apply_info.get("status") or "") == "applied"
    unverified = runner.IN_BAND_NO_SKILL_LINE
    is_max = str(level) == "MAX"
    caveat = {
        "Simple": "in a work copy; your checkout is unchanged",
        "Smart": "in a work copy; your checkout is unchanged",
        "Super": "in a work copy; your checkout stays unchanged",
        "Ultra": "in a work copy; your checkout remains unchanged",
        "MAX": "IN A WORK COPY; YOUR CHECKOUT IS UNCHANGED",
    }.get(str(level), "in a work copy; your checkout is unchanged")
    next_apply = {
        "Simple": "Use /help to see how to apply the change.",
        "Smart": "Use /help to see how to apply the change.",
        "Super": "Use /help to see how to apply the change.",
        "Ultra": "Use /help to see how to apply the change.",
        "MAX": "USE /HELP TO SEE HOW TO APPLY THE CHANGE.",
    }.get(str(level), "Use /help to see how to apply the change.")

    if test_only:
        if status == runner.PASS_VERIFIED:
            line = {
                "Simple": "The isolated test run passed and the result is verified. Use /help for the next step.",
                "Smart": "I ran the configured tests in isolation and they passed; the result is verified. Use /help for the next step.",
                "Super": "Ran the tests in isolation. They passed; the result is verified. Use /help for the next step.",
                "Ultra": "The configured tests ran in isolation and passed; the result is verified. Use /help for the next step.",
                "MAX": "MAX RAN THE CONFIGURED TESTS IN ISOLATION. THEY PASSED AND THE RESULT IS VERIFIED. USE /HELP FOR THE NEXT STEP.",
            }.get(str(level), "The isolated test run passed and the result is verified. Use /help for the next step.")
        elif status == runner.PASS_UNVERIFIED:
            line = unverified + " Use /help for the next step."
        elif status == "passed_untrusted":
            line = "The tests reported a pass, but this run is not verified. Use /help for the next step."
        elif status == "tests_not_run":
            line = "I did not run the tests. Use /help for the next step."
        elif status == "tests_failed":
            line = "I ran the configured tests, and they failed. Use /help for the next step."
        else:
            line = "The test run did not finish as expected. Use /help for the next step."
        if is_max:
            line = line.upper() if unverified not in line else line
        return theme.sanitize_text("naroth: " + line)

    if status == runner.PASS_VERIFIED:
        if applied:
            line = {
                "Simple": "I changed {files}; the isolated tests passed and the result is verified. Use /help for the next step.",
                "Smart": "I changed {files}; the isolated tests passed and the result is verified. Use /help for the next step.",
                "Super": "Changed {files}; isolated tests passed and the result is verified. Use /help for the next step.",
                "Ultra": "Changed {files}; the isolated tests passed and the result is verified. Use /help for the next step.",
                "MAX": "MAX CHANGED {files}; ISOLATED TESTS PASSED AND THE RESULT IS VERIFIED. USE /HELP FOR THE NEXT STEP.",
            }.get(str(level), "I changed {files}; the isolated tests passed and the result is verified. Use /help for the next step.").format(files=files)
        else:
            line = {
                "Simple": "I edited {files} {caveat}. The isolated tests passed and the result is verified. {next}",
                "Smart": "I edited {files} {caveat}. The isolated tests passed and the result is verified. {next}",
                "Super": "Edited {files} {caveat}. Isolated tests passed; the result is verified. {next}",
                "Ultra": "Edited {files} {caveat}. The isolated tests passed and the result is verified. {next}",
                "MAX": "MAX EDITED {files} {CAVEAT}. ISOLATED TESTS PASSED; THE RESULT IS VERIFIED. {NEXT}",
            }.get(str(level), "I edited {files} {caveat}. The isolated tests passed and the result is verified. {next}").format(files=files, caveat=caveat, CAVEAT=caveat.upper(), next=next_apply, NEXT=next_apply.upper())
        return theme.sanitize_text("naroth: " + line)

    if status == runner.PASS_UNVERIFIED:
        if applied:
            line = {
                "Simple": "I changed {files}. {unverified} Use /help for the next step.",
                "Smart": "I changed {files}. {unverified} Use /help for the next step.",
                "Super": "Changed {files}. {unverified} Use /help for the next step.",
                "Ultra": "Changed {files}. {unverified} Use /help for the next step.",
                "MAX": "MAX CHANGED {files}. {unverified} USE /HELP FOR THE NEXT STEP.",
            }.get(str(level), "I changed {files}. {unverified} Use /help for the next step.").format(files=files, unverified=unverified)
        else:
            line = {
                "Simple": "I edited {files} {caveat}. {unverified} {next}",
                "Smart": "I edited {files} {caveat}. {unverified} {next}",
                "Super": "Edited {files} {caveat}. {unverified} {next}",
                "Ultra": "Edited {files} {caveat}. {unverified} {next}",
                "MAX": "MAX EDITED {files} {CAVEAT}. {unverified} {NEXT}",
            }.get(str(level), "I edited {files} {caveat}. {unverified} {next}").format(files=files, caveat=caveat, CAVEAT=caveat.upper(), unverified=unverified, next=next_apply, NEXT=next_apply.upper())
        memory = planner.get("memory") if isinstance(planner.get("memory"), dict) else {}
        skipped = memory.get("skipped")
        if isinstance(skipped, list) and skipped:
            skipped_text = ", ".join(str(item) for item in skipped if str(item))
            if skipped_text:
                if is_max:
                    line += " MEMORY SKIPPED PREVIOUS FAILED STRATEGY: " + skipped_text.upper() + "."
                else:
                    line += f" Memory skipped the earlier failed strategy: {skipped_text}."
        return theme.sanitize_text("naroth: " + line)

    if status == "passed_untrusted":
        line = {
            "Simple": "I edited {files} {caveat}. The tests reported a pass, but this run is not verified. {next}",
            "Smart": "I edited {files} {caveat}. The tests reported a pass, but this run is not verified. {next}",
            "Super": "Edited {files} {caveat}. Tests reported a pass, but the run is not verified. {next}",
            "Ultra": "Edited {files} {caveat}. The tests reported a pass, but the run is not verified. {next}",
            "MAX": "MAX EDITED {files} {CAVEAT}. TESTS REPORTED A PASS, BUT THE RUN IS NOT VERIFIED. {NEXT}",
        }.get(str(level), "I edited {files} {caveat}. The tests reported a pass, but this run is not verified. {next}").format(files=files, caveat=caveat, CAVEAT=caveat.upper(), next=next_apply, NEXT=next_apply.upper())
        return theme.sanitize_text("naroth: " + line)

    if status == "tests_failed":
        if applied:
            base = "I changed {files}, but the tests still failed.".format(files=files)
        else:
            base = "I edited {files} {caveat}; the tests still failed.".format(files=files, caveat=caveat)
        line = base + (" USE /HELP FOR THE NEXT STEP." if is_max else " Use /diff to review the change, or use /help.")
        if is_max and not applied:
            line = line.replace(caveat, caveat.upper())
        return theme.sanitize_text("naroth: " + line)

    if status in ("planner_failed", "task_rejected", "no_patch", "task_error", "error"):
        reason, next_step = _plain_planner_reason(str(data.get("error") or ""))
        if is_max:
            line = "MAX CHANGED NO FILES. " + reason.upper() + " " + next_step.upper()
        elif str(level) == "Super":
            line = "No files changed. " + reason + " " + next_step
        elif str(level) == "Ultra":
            line = "No files were changed. " + reason + " " + next_step
        else:
            line = "I did not change any files. " + reason + " " + next_step
        return theme.sanitize_text("naroth: " + line)

    if status == "tests_not_run":
        if applied:
            base = "I changed {files}, but the tests did not run.".format(files=files)
        else:
            base = "I edited {files} {caveat}, but the tests did not run.".format(files=files, caveat=caveat)
        line = base + (" USE /HELP FOR THE NEXT STEP." if is_max else " Use /help for the next step.")
        if is_max and not applied:
            line = line.replace(caveat, caveat.upper())
        return theme.sanitize_text("naroth: " + line)

    reason, next_step = _plain_planner_reason(str(data.get("error") or ""))
    if is_max:
        line = "MAX CHANGED NO FILES. " + reason.upper() + " " + next_step.upper()
    else:
        line = "I did not change any files. " + reason + " " + next_step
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
            "Simple": "The last run is not verified: the tests reported a pass, but this run is not verified. Use /help for the next step.",
            "Smart": "The last run has status passed_untrusted: the tests reported a pass, but the run is not verified. Use /help for the next step.",
            "Super": "Last run is not verified ({status}): the tests reported a pass, but the run is not verified. Use /help for the next step.",
            "Ultra": "The last run has status {status}: the tests reported a pass, but the run is not verified. Use /help for the next step.",
            "MAX": "MAX READ THE LAST RUN: IT IS NOT VERIFIED. THE TESTS REPORTED A PASS, BUT THE RUN IS NOT VERIFIED. USE /HELP FOR THE NEXT STEP.",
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


def _topic_epoch(session) -> int:
    try:
        return int(getattr(session, "_repo_topic_epoch", 0) or 0)
    except (TypeError, ValueError):
        return 0


def _set_pending_choice(session, pending) -> None:
    if isinstance(pending, dict):
        session.pending_choice = copy.deepcopy(pending)
        turns = getattr(session, "turns", None)
        session._pending_choice_turn = turns[-1] if isinstance(turns, list) and turns else None
        repo = getattr(session, "repo", None)
        session._pending_choice_repo = str(repo) if repo is not None else None
        session._pending_choice_epoch = _topic_epoch(session)
    else:
        session.pending_choice = None
        session._pending_choice_turn = None
        session._pending_choice_repo = None
        session._pending_choice_epoch = None


def _pending_choice_for(session):
    pending = getattr(session, "pending_choice", None)
    if not isinstance(pending, dict):
        return None
    turns = getattr(session, "turns", None)
    if not isinstance(turns, list) or not turns:
        return None
    if turns[-1] is not getattr(session, "_pending_choice_turn", None):
        return None
    repo = getattr(session, "repo", None)
    current_repo = str(repo) if repo is not None else None
    if current_repo != getattr(session, "_pending_choice_repo", None):
        return None
    return copy.deepcopy(pending)


def _answer_context(session) -> dict:
    """Build the real conversation context for one repo answer call."""
    turns = []
    raw_turns = getattr(session, "turns", None)
    if isinstance(raw_turns, list):
        for turn in raw_turns[-6:]:
            if not isinstance(turn, dict):
                continue
            item = {
                "kind": turn.get("kind"),
                "text": turn.get("text"),
                "reply": turn.get("reply"),
            }
            if turn.get("resolved_question"):
                item["resolved_question"] = turn["resolved_question"]
            if turn.get("level"):
                item["level"] = turn["level"]
            if turn.get("repo"):
                item["repo"] = turn["repo"]
            item["epoch"] = turn.get("epoch")
            turns.append(item)
    level = getattr(session, "level", None)
    repo = getattr(session, "repo", None)
    return {
        "turns": turns,
        "pending_choice": _pending_choice_for(session),
        "pending_epoch": getattr(session, "_pending_choice_epoch", None),
        "topic_reset": bool(getattr(session, "_repo_topic_reset", False)),
        "epoch": _topic_epoch(session),
        "level": str(level) if level is not None else "",
        "repo": str(repo) if repo is not None else "",
    }


def _mark_turn_topic(session) -> None:
    turns = getattr(session, "turns", None)
    if not isinstance(turns, list) or not turns or not isinstance(turns[-1], dict):
        return
    level = getattr(session, "level", None)
    if level is not None:
        turns[-1]["level"] = str(level)
    repo = getattr(session, "repo", None)
    if repo is not None:
        turns[-1]["repo"] = str(repo)
    turns[-1]["epoch"] = _topic_epoch(session)


def route_chat(session, raw_text: str, routed: str) -> str:
    """Route one non-command chat line through real talk/task handling."""
    if getattr(session, "_repo_topic_reset", False):
        try:
            session._repo_topic_reset = False
            session._repo_topic_epoch = _topic_epoch(session) + 1
        except (AttributeError, TypeError):
            pass
    context = _answer_context(session)
    if repo_answers._is_pronoun_call_site_question(routed):
        epoch = _topic_epoch(session)
        context["turns"] = [
            turn for turn in (context.get("turns") or [])
            if isinstance(turn, dict)
            and int(turn.get("epoch") or 0) == epoch
        ]
        if (isinstance(context.get("pending_choice"), dict)
                and context.get("pending_epoch") != context.get("epoch")):
            context["pending_choice"] = None
            _set_pending_choice(session, None)
    intent = classify_intent(routed, repo=session.repo, context=context)
    if intent == "follow_up":
        _set_pending_choice(session, None)
        handle_follow_up(session, raw_text, follow_up_kind(routed))
        return "follow_up"
    if intent == "test_run":
        _set_pending_choice(session, None)
        session._handle_task(routed, test_only=True)
        return "test_run"
    if intent == "repo_question":
        if session.repo is None:
            _set_pending_choice(session, None)
            session._missing_repo_reply()
            return "repo_question"
        answer = session_resume.scrub_text(
            repo_answers.answer_question(
                session.repo, routed, session.level, context=context,
            )
        )
        resolved = context.get("resolved_question")
        session._say(answer)
        session._record_turn("chat", raw_text, answer)
        _mark_turn_topic(session)
        if resolved and session.turns and isinstance(session.turns[-1], dict):
            session.turns[-1]["resolved_question"] = str(resolved).strip()
        _set_pending_choice(session, context.get("pending_choice"))
        return "repo_question"
    _set_pending_choice(session, None)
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
    _mark_turn_topic(session)
    return intent
