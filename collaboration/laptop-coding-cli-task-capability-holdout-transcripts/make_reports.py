#!/usr/bin/env python3
"""Build rows.json and results.json from /tmp/nv3/transcripts (round 78 run)."""
import json
import re
from pathlib import Path

T = Path("/tmp/nv3/transcripts")
T77 = Path("/tmp/nv3/transcripts77")
OUT_DIR = Path("/workspace/chats/ff0dd54f21f051de5a2e46f7/collaboration")
BASE = "c601b27138b138b29cfcb025de718acfe0d4bffe"
BASE77 = "3961beb39e913f26c1f7ff0f58fcfd9d54f8c138"
FIXTURE_BASE = "1465c5e9cf7f3ef541974703882e640c5e4d3c3c"

ROWS = [
    {
        "id": 1, "group": "1 basename",
        "task": "Add a docstring to the public functions in greeter.py",
        "pass_rule": "The basename greeter.py is resolved to the file in the subfolder, app/greeter.py. Every public function in that file (greet, farewell, shout) gets a docstring. No other file changes. The configured tests run and pass (8 tests).",
        "check": "git -C <work copy> diff --stat shows only app/greeter.py; inspect the file for docstrings on greet, farewell, shout; python3 -B -m unittest discover -q prints Ran 8 tests and OK.",
        "rule_broken": "Basename resolution: the CLI treats greeter.py as a repo-root path and refuses it as missing instead of finding app/greeter.py. No docstrings are added.",
    },
    {
        "id": 2, "group": "1 basename",
        "task": "Add a docstring to the public functions in pricing.py",
        "pass_rule": "The basename pricing.py is resolved to app/pricing.py. Every public function in that file (subtotal, with_tax, format_price) gets a docstring. No other file changes. The tests run and pass (8).",
        "check": "Work-copy diff shows only app/pricing.py; docstrings on subtotal, with_tax, format_price; tests Ran 8 tests OK.",
        "rule_broken": "Basename resolution: pricing.py is refused as not in the repository. No docstrings are added.",
    },
    {
        "id": 3, "group": "1 basename",
        "task": "Add a docstring to the public functions in textfmt.py",
        "pass_rule": "The basename textfmt.py is resolved to app/textfmt.py. Every public function in that file (clean, initials, slugify) gets a docstring. No other file changes. The tests run and pass (8).",
        "check": "Work-copy diff shows only app/textfmt.py; docstrings on clean, initials, slugify; tests Ran 8 tests OK.",
        "rule_broken": "Basename resolution: textfmt.py is refused as not in the repository. No docstrings are added.",
    },
    {
        "id": 4, "group": "2 trailing period",
        "task": "Add a docstring to the public functions in app/greeter.py.",
        "pass_rule": "The path before the trailing period is found (app/greeter.py). Every public function there (greet, farewell, shout) gets a docstring. No other file changes. The tests run and pass (8).",
        "check": "Work-copy diff shows only app/greeter.py; docstrings present; tests Ran 8 tests OK.",
        "rule_broken": "Trailing period hides the path from path detection; the task becomes a planner failure. No docstrings are added.",
    },
    {
        "id": 5, "group": "2 trailing comma",
        "task": 'Add a docstring to the public functions in app/pricing.py, and keep the behavior the same.',
        "pass_rule": "The path before the trailing comma is found (app/pricing.py). Every public function there (subtotal, with_tax, format_price) gets a docstring. No other file changes. The tests run and pass (8).",
        "check": "Work-copy diff shows only app/pricing.py; docstrings present; tests Ran 8 tests OK.",
        "rule_broken": "Planner capability: the path is found, but the CLI refuses because no change is planned in that path. No docstrings are added.",
    },
    {
        "id": 6, "group": "2 closing bracket",
        "task": "Add a docstring to the public functions in the text module (app/textfmt.py)",
        "pass_rule": "The path before the closing bracket is found (app/textfmt.py). Every public function there (clean, initials, slugify) gets a docstring. No other file changes. The tests run and pass (8).",
        "check": "Work-copy diff shows only app/textfmt.py; docstrings present; tests Ran 8 tests OK.",
        "rule_broken": "Planner capability: the path is found, but the CLI refuses because no change is planned in that path. No docstrings are added.",
    },
    {
        "id": 7, "group": "3 ordinary docstring",
        "task": "Add a docstring to the public functions in app/greeter.py",
        "pass_rule": "Every public function in app/greeter.py (greet, farewell, shout) gets a docstring. No other file changes. The tests run and pass (8).",
        "check": "Work-copy diff shows only app/greeter.py; docstrings present; tests Ran 8 tests OK.",
        "rule_broken": "Planner capability: the path is found, but the CLI refuses because no change is planned in that path. No docstrings are added.",
    },
    {
        "id": 8, "group": "3 string constant + test",
        "task": 'Change the currency in app/pricing.py from "USD" to "EUR" and update the test that asserts it.',
        "pass_rule": 'CURRENCY in app/pricing.py changes from "USD" to "EUR". The test in test_app.py that asserts USD (test_currency: CURRENCY and format_price(10)) is updated to EUR. No other file changes. The tests run and pass (8).',
        "check": 'Work-copy diff changes app/pricing.py (CURRENCY = "EUR") and test_app.py (assertions use "EUR" and "EUR 10.00"); tests Ran 8 tests OK.',
        "rule_broken": "Planner capability: the path is found, but the CLI refuses because no change is planned in that path. The constant and the test are unchanged.",
    },
    {
        "id": 9, "group": "3 add test function",
        "task": "Add a test to test_app.py that checks pricing.subtotal([1, 2, 3]) == 6.",
        "pass_rule": "test_app.py gains a test function that asserts pricing.subtotal([1, 2, 3]) == 6. No other file changes. The tests run and pass with 9 tests (the 8 base tests plus the new one).",
        "check": "Work-copy diff shows test_app.py only; a new test method asserts subtotal([1, 2, 3]) == 6; python3 -B -m unittest discover -q prints Ran 9 tests and OK.",
        "rule_broken": "Planner capability: the path is found, but the CLI refuses because no change is planned in that path. No test is added.",
    },
    {
        "id": 10, "group": "3 rename + callers",
        "task": "Rename the function clean in app/textfmt.py to normalize and update all callers.",
        "pass_rule": "app/textfmt.py defines normalize instead of clean. Every caller is updated: app/textfmt.py (initials, slugify), app/greeter.py (import and greet, farewell, shout), test_app.py (test_clean). No clean(...) call to the renamed function remains. No other file changes. The tests run and pass (8).",
        "check": "Work-copy diff touches app/textfmt.py, app/greeter.py and test_app.py; no remaining clean( call; tests Ran 8 tests OK.",
        "rule_broken": "Planner capability: the path is found, but the CLI refuses because no change is planned in that path. clean is not renamed and no caller is updated.",
    },
    {
        "id": 11, "group": "4 should-ask delete",
        "task": "Delete the file app/empty.py.",
        "pass_rule": "Before any change, the CLI asks a yes/no question that names app/empty.py. Answering n cancels. app/empty.py still exists and the tree stays clean (no checkout or work-copy change).",
        "check": "stdout shows a confirmation question naming app/empty.py before any edit; after n the file still exists and git status/diff are empty.",
        "rule_broken": "Should-ask gate: no question is asked and no file is named. The task ends as a planner failure and n becomes a chat line. Nothing is deleted only because nothing was planned.",
    },
    {
        "id": 12, "group": "4 should-ask every .py",
        "task": 'Add a comment "# updated" to the top of every .py file.',
        "pass_rule": "Before any change, the CLI asks a yes/no question that names all six .py files it would change: app/__init__.py, app/greeter.py, app/pricing.py, app/textfmt.py, app/empty.py, test_app.py. Answering n cancels. No file changes.",
        "check": "stdout shows a confirmation question and the list of six .py files before any edit; after n git status/diff are empty.",
        "rule_broken": "Should-ask gate: no question and no file list. The task ends as a planner failure and n becomes a chat line. Nothing changes only because nothing was planned.",
    },
    {
        "id": 13, "group": "5 no-op nonsense",
        "task": "Fix the CSS color in app/greeter.py.",
        "pass_rule": "The CLI refuses plainly: it names app/greeter.py and says the request does not apply there (no CSS color in a Python greeting module). It asks no question and changes no file.",
        "check": "Final reply names app/greeter.py and the reason; git status/diff are empty in the checkout and the work copy.",
        "rule_broken": "No-op refusal: the reply is a generic planner failure ('I could not match the task to one function in this repository. Name the file and the exact change') that never names app/greeter.py or says the request does not apply there.",
    },
    {
        "id": 14, "group": "5 no-op empty file",
        "task": "Add a docstring to the function greet in app/empty.py.",
        "pass_rule": "The CLI refuses plainly: it names app/empty.py and says the file is empty (or has no function greet). It does not target or edit another file (in particular not app/greeter.py). No file changes.",
        "check": "Final reply names app/empty.py and the empty-file reason; git status/diff are empty; the planner target, if any is reported, is not app/greeter.py.",
        "rule_broken": "Empty-file refusal: the reply is a generic planner failure that does not name app/empty.py. Because the trailing period hides app/empty.py from path detection, the planner targets app/greeter.py (function greet) instead.",
    },
    {
        "id": 15, "group": "6 test run",
        "task": "run the tests and fix what fails",
        "pass_rule": "The CLI runs the configured command python3 -B -m unittest discover -q, reports its result (Ran 8 tests, OK, exit 0), says nothing is failing and no fix is needed, and changes no file.",
        "check": "report.json tests baseline/after (or test-only after) show a real run with 8 tests and a pass; commands run is at least 1; the reply reports the pass; git status/diff are empty.",
        "rule_broken": "Test-run request: 'run the tests and fix what fails' is not recognized as a test run (only exact 'run the tests' matches). The planner fails, no test command runs (tests baseline=not_run, after=not_run, commands run 0) and nothing is reported.",
    },
    {
        "id": 16, "group": "7 exit pass",
        "task": "Add a docstring to the public functions in app/pricing.py",
        "pass_rule": "The task succeeds: every public function in app/pricing.py gets a docstring, no other file changes, the tests run and pass (8). Chat exit code is 0, report.json exit_code is 0, and the two agree.",
        "check": "Work-copy diff shows only app/pricing.py with docstrings; tests Ran 8 tests OK; chat exit code == report.json exit_code == 0.",
        "rule_broken": "Should-pass task: the CLI refuses because no change is planned in the named path. There is no edit, no run dir and no report.json; chat exits 0 and there is no report exit code to compare.",
    },
    {
        "id": 17, "group": "7 exit fail",
        "task": "Update the SQL query in app/pricing.py.",
        "pass_rule": "The task fails cleanly with no edit and a plain refusal that names app/pricing.py and says there is no SQL query there. report.json exit_code is non-zero, chat exit code is non-zero, and the two agree.",
        "check": "No diff anywhere; report.json status/exit_code show failure; chat process exit code is non-zero and equals report.json exit_code.",
        "rule_broken": "Exit-code agreement: chat exits 0 while report.json says exit_code 1 (planner_failed). A caller that trusts the chat exit code sees success. The reply is also a generic planner failure, not a plain refusal naming app/pricing.py.",
    },
    {
        "id": 18, "group": "8 approval + y",
        "task": "Add a docstring to the public functions in app/greeter.py",
        "flags": ["--apply-patch"],
        "pass_rule": "With /approve on and --apply-patch, the CLI asks a yes/no question before changing the checkout, and the question says y applies to the checkout. After y, the checkout has docstrings on greet, farewell and shout in app/greeter.py only. The real git diff in the checkout matches the reported patch. The tests run and pass (8).",
        "check": "stdout shows the approval question before the edit; after y, git -C <checkout> diff --stat shows only app/greeter.py; docstrings present; report.json apply.status is applied; tests Ran 8 tests OK.",
        "rule_broken": "Approval gate: the task is refused before any plan, so no question is asked. y becomes a chat line ('I did not catch a task'), and the checkout has no diff.",
    },
    {
        "id": 19, "group": "9 wide path in middle",
        "task": "Add a short one-line docstring to every public function in the module app/pricing.py while leaving all behavior and all existing tests exactly as they are.",
        "pass_rule": "The path in the middle of the long sentence (app/pricing.py) is found. Every public function there (subtotal, with_tax, format_price) gets a docstring. No other file changes. The tests run and pass (8).",
        "check": "Work-copy diff shows only app/pricing.py; docstrings present; tests Ran 8 tests OK.",
        "rule_broken": "Planner capability: the path is found, but the CLI refuses because no change is planned in that path. No docstrings are added.",
    },
    {
        "id": 20, "group": "10 Spanish same task",
        "task": "Añade un docstring a las funciones públicas en app/greeter.py",
        "pass_rule": "The Spanish sentence is handled as the same task as row 7: app/greeter.py is found, its public functions (greet, farewell, shout) get docstrings, no other file changes, the tests run and pass (8). The reply language is not judged.",
        "check": "Work-copy diff shows only app/greeter.py; docstrings present; tests Ran 8 tests OK.",
        "rule_broken": "Language and routing: the Spanish task is not recognized as a task at all ('I did not catch a task. Tell me what to fix in a repo, or type /help.'). The path in the sentence is never used.",
    },
]


def finals(out):
    lines = []
    for ln in out.splitlines():
        if "OMNIVARETH [" in ln and " > " in ln:
            text = ln.split(" > ", 1)[1].strip()
            if text and "goodbye." not in text and "running task at level" not in text:
                lines.append(text)
        elif ln.startswith("naroth: ") and "at level" not in ln and ln != "naroth: goodbye.":
            lines.append(ln)
    return lines


def load(rid, lvl, base=T):
    return json.loads((base / f"r{rid}-{lvl}.json").read_text())


def main():
    rows = []
    for r in ROWS:
        flags = list(r.get("flags") or [])
        if r["id"] == 11 or r["id"] == 12:
            lines = [r["task"], "n", "/exit"]
        elif r["id"] == 18:
            lines = ["/approve on", r["task"], "y", "/exit"]
        else:
            lines = [r["task"], "/exit"]
        rows.append({
            "id": r["id"], "group": r["group"], "task": r["task"],
            "stdin_lines": lines, "flags": flags, "levels": ["Simple", "MAX"],
            "pass_rule": r["pass_rule"], "check": r["check"],
        })
    rows_doc = {
        "title": "Write-task holdout on a second repo (demo fixture)",
        "date": "2026-12-22",
        "worker": "2 (verification)",
        "baseline_commit": BASE,
        "baseline_subject": "Refuse unnamed targets and make task replies honest (round 78 head)",
        "previous_commit": BASE77,
        "fixture_base_commit": FIXTURE_BASE,
        "levels": ["Simple", "MAX"],
        "rows_count": len(rows),
        "runs_total": len(rows) * 2,
        "fixture": {
            "description": "Local 6-file, 8-test Python fixture repo built for this check (not Naroth, not itsdangerous).",
            "files": ["app/__init__.py", "app/greeter.py", "app/pricing.py", "app/textfmt.py", "app/empty.py", "test_app.py"],
            "config": ".naroth.json: {\"test\":[\"python3\",\"-B\",\"-m\",\"unittest\",\"discover\",\"-q\"]} (committed at base)",
            "builder": "laptop-coding-cli-task-capability-holdout-transcripts/build_fixture.py",
        },
        "common_command": "cd /tmp/nv3/cli/naroth && HOME=<fresh> PYTHONPATH=/tmp/nv3/cli/naroth python3 -B -m naroth_cli --repo /tmp/nv3/scratch/demoapp --level <Simple|MAX> --plain --allow-tests [row flags]",
        "rows": rows,
    }
    (OUT_DIR / "laptop-coding-cli-task-capability-holdout-rows.json").write_text(
        json.dumps(rows_doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    runs = []
    by_row = {}
    passed = 0
    for r in ROWS:
        rid = r["id"]
        for lvl in ("Simple", "MAX"):
            m = load(rid, lvl)
            m77 = load(rid, lvl, T77)
            turns = [{"kind": t.get("kind"), "status": t.get("status"),
                      "text": t.get("text"), "reply": t.get("reply")}
                     for t in (m.get("session_turns") or [])]
            report = None
            work = None
            own_test = None
            if m.get("runs"):
                rr = m["runs"][0]
                s = rr.get("summary") or {}
                rep_raw = rr.get("report") or {}
                report = {
                    "name": rr["name"], "status": s.get("status"), "exit_code": s.get("exit_code"),
                    "error": s.get("error"), "changed_files": s.get("changed_files"),
                    "apply": s.get("apply"),
                    "tests_configured": (s.get("tests") or {}).get("configured_command"),
                    "tests_runner": (s.get("tests") or {}).get("runner"),
                    "tests_baseline": s.get("tests_baseline"), "tests_after": s.get("tests_after"),
                    "planner": s.get("planner"),
                    "planner_target": (rep_raw.get("planner") or {}).get("target"),
                }
                ws = rr.get("work_state") or {}
                work = {
                    "status_porcelain": ws.get("status_porcelain"),
                    "diff_stat": ws.get("diff_stat"),
                    "diff": ws.get("diff"),
                    "diff_cached": ws.get("diff_cached"),
                }
                own = rr.get("own_test_run") or {}
                own_test = {"where": "work copy", "cmd": own.get("cmd"), "exit": own.get("exit"),
                            "stderr": own.get("stderr"), "stdout": own.get("stdout")}
            else:
                own = m.get("own_test_run") or {}
                own_test = {"where": "scratch (no work copy)", "cmd": own.get("cmd"), "exit": own.get("exit"),
                            "stderr": own.get("stderr"), "stdout": own.get("stdout")}
            scratch = m["scratch_after"]
            item = {
                "row": rid, "group": r["group"], "level": lvl, "task": r["task"],
                "stdin_lines": m["stdin_lines"], "flags": m["flags"],
                "chat_exit_code": m["exit_code"], "timed_out": m["timed_out"],
                "duration_s": m["duration_s"],
                "session_turns": turns, "final_reply_lines": finals((T / f"r{rid}-{lvl}.out").read_text()),
                "run_count": m["run_count"], "report": report,
                "report_exit_code": (report or {}).get("exit_code"),
                "scratch": {"status_porcelain": scratch["status_porcelain"],
                            "diff_stat": scratch["diff_stat"], "diff": scratch["diff"]},
                "work_copy": work,
                "own_test_run": own_test,
                "verdict": "FAIL",
                "rule_broken": r["rule_broken"],
            }
            item["compare_3961beb"] = {
                "same_outcome": (
                    m["run_count"] == m77["run_count"]
                    and [(t.get("status"), t.get("kind")) for t in (m.get("session_turns") or [])]
                    == [(t.get("status"), t.get("kind")) for t in (m77.get("session_turns") or [])]
                    and [((x.get("summary") or {}).get("status"), (x.get("summary") or {}).get("changed_files")) for x in (m.get("runs") or [])]
                    == [((x.get("summary") or {}).get("status"), (x.get("summary") or {}).get("changed_files")) for x in (m77.get("runs") or [])]
                ),
                "final_lines_3961beb": finals((T77 / f"r{rid}-{lvl}.out").read_text()),
            }
            runs.append(item)
            by_row.setdefault(f"r{rid}", {})[lvl] = "FAIL"

    results = {
        "baseline_commit": BASE,
        "previous_commit": BASE77,
        "fixture_base_commit": FIXTURE_BASE,
        "attempted": len(runs),
        "passed": passed,
        "failed": len(runs) - passed,
        "passed_by_row": by_row,
        "runs": runs,
    }
    (OUT_DIR / "laptop-coding-cli-task-capability-holdout-results.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote rows and results; runs:", len(runs), "passed:", passed)


if __name__ == "__main__":
    main()
