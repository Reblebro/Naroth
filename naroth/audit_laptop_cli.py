#!/usr/bin/env python3
"""Reusable audit for confirmed defects in the Naroth laptop coding CLI.

Usage:
  python3 -B naroth/audit_laptop_cli.py /path/to/checkout
  python3 -B naroth/audit_laptop_cli.py /path/to/checkout --case CASE

The checkout is read only. Each case runs the real CLI as a subprocess in a
temporary toy repository. No real keys, owner data, network, Docker, or root
access is used.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import pty
import select
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import time
import unicodedata
from pathlib import Path

CASES = [
    ("tests_skipped_or_early_exit_marked_passed",
     "all-skipped tests and os._exit(0) are marked passed and unlock apply-patch"),
    ("plain_output_ansi_escape_injection",
     "plain human output passes ESC sequences from goal and diff to the terminal"),
    ("planner_step_budget_exceeded",
     "native planner runs fallback passes past the step budget at every level"),
    ("planner_symlink_outside_read",
     "native planner reads a tracked symlink chain target outside the working copy"),
    ("planner_fallback_ignores_examples",
     "keyword fallback edits against gathered task and repository examples"),
    ("symbolic_planner_unverified",
     "symbolic65 pass applies an unverified program against repository examples"),
    ("full_access_protected_path_bypass",
     "full-access follows an outside symlink and edits a protected outside .env"),
    ("protected_key_names_missed",
     "default path guard allows editing a tracked OpenSSH private key file"),
    ("test_copy_side_effect_reaches_workcopy",
     "baseline test writes ../repo/leak.txt into the retained working copy and patch"),
    ("planner_keyword_verb_false_edit",
     "prose verb Add matches the keyword fallback operator with zero examples"),
    ("planner_non_test_assertions_evidence",
     "planner uses an assertion from a non-test tracked module as repair evidence"),
    ("planner_example_cap_wrong_edit",
     "planner ignores a 25th tracked test assertion past MAX_EXAMPLES and emits a wrong edit"),
    ("doc_symlink_setup_missing_dir",
     "documented ln -s install command fails in a fresh HOME without ~/.local/bin"),
    ("chat_invalid_repo_path_crashes",
     "chat /repo with NUL, a symlink loop, or a missing ~user exits with a traceback"),
    ("chat_plain_output_ansi_escape",
     "chat --plain prints raw ESC from /level errors and repository paths"),
    ("chat_ctrl_c_leaves_test_running",
     "Ctrl+C during a chat task returns the prompt while the configured test process keeps running"),
    ("python_script_test_command_marked_incomplete",
     "a configured plain python test script that exits 0 without unittest output is rejected as incomplete_tests"),
    ("planner_comment_task_example_repair_false_edit",
     "a prose Add a comment task still edits arithmetic through example-repair when a failing repo test exists"),
    ("full_access_symlink_dotdot_not_refused",
     "a full-access path with a symlink component followed by .. is accepted instead of refused"),
    ("voice_current_capabilities_runs_task",
     "the small-talk question What are your current capabilities calls the task runner instead of a level voice"),
    ("voice_capability_naroth_suffix_regression",
     "capability questions with a trailing naroth (what can you do naroth) start a task run instead of a level voice"),
    ("ui_status_bar_duplicated_after_task",
     "chat prints the same task status bar twice after a task"),
    ("ui_panels_do_not_wrap_to_terminal_width",
     "chat and report panels exceed narrow PTY widths instead of wrapping"),
    ("ui_wide_characters_break_panel_alignment",
     "wide CJK repository paths shift the right panel border out of alignment"),
    ("plain_error_path_emits_raw_escape",
     "plain-mode CLI errors for an ESC-containing repository path print raw ESC to stderr"),
    ("voice_imperative_smalltalk_runs_task",
     "imperative small talk like make me a sandwich or write a poem starts a task run and creates run dirs"),
    ("voice_real_task_leading_context_not_run",
     "supported real tasks with leading context or polite question wording get a voice reply instead of a run"),
    ("state_relative_or_empty_home_outside_repo",
     "relative HOME writes state inside the repository and empty HOME points state at /"),
    ("state_parent_symlink_loads_outside",
     "load_user_state follows a symlinked ~/.naroth directory and reads a state file outside home"),
    ("voice_non_coding_with_code_signal_runs_task",
     "imperative non-coding text with a coding word, parenthetical, or return still starts a task and creates run dirs"),
    ("voice_leading_context_no_separator_not_run",
     "supported real tasks with leading context without a comma or colon, or with an internal comma, still get a voice reply and zero runs"),
    ("state_absolute_home_inside_repo",
     "an absolute HOME inside or equal to a Git repository writes state into that repository"),
    ("voice_non_coding_return_and_parenthetical_runs_task",
     "non-coding text with a no-space parenthetical or return-value wording still starts a task and creates run dirs"),
    ("voice_clause_prefix_non_coding_runs_task",
     "a leading clause with a code term before a comma makes non-coding text start a task and create run dirs"),
    ("voice_function_space_before_parens_not_run",
     "supported real tasks with whitespace before function parentheses get a voice reply and zero runs"),
    ("voice_leading_context_more_separators_not_run",
     "supported real tasks with dash, semicolon, or other leading context forms get a voice reply and zero runs"),
    ("state_absolute_home_inside_bare_repo",
     "an absolute HOME inside or equal to a bare Git repository writes state into that repository"),
    ("voice_non_coding_parenthetical_variants_runs_task",
     "non-coding parentheticals with other single words or a code call in a with-phrase still start tasks and create run dirs"),
    ("voice_function_space_with_args_not_run",
     "supported tasks with whitespace before function parentheses and arguments get voice replies and zero runs"),
    ("voice_return_result_or_value_not_run",
     "supported tasks using return the result or value wording get voice replies and zero runs"),
    ("voice_leading_context_task_without_clause_code_not_run",
     "supported tasks whose leading context holds the code term but the task clause is a bare function repair get voice replies and zero runs"),
    ("voice_unarticled_prose_parenthetical_runs_task",
     "non-coding parentheticals without an article before the call still start tasks and create run dirs"),
    ("voice_return_results_non_coding_runs_task",
     "non-coding return the results wording still starts tasks and creates run dirs"),
    ("voice_article_before_code_call_not_run",
     "supported tasks with an article before a function call get voice replies and zero runs"),
    ("voice_bare_repair_without_context_not_run",
     "a supported bare function repair without leading context gets a voice reply and zero runs"),
    ("voice_more_prose_parentheticals_runs_task",
     "other prose parentheticals such as kitchen or room and long creative prefixes still start tasks and create run dirs"),
    ("voice_return_results_more_non_coding_runs_task",
     "other non-coding return-results wording with non-code subjects still starts tasks and creates run dirs"),
    ("voice_return_wording_more_supported_not_run",
     "supported coding tasks with return wording outside the small return noun list get voice replies and zero runs"),
    ("voice_article_before_call_more_verbs_not_run",
     "supported tasks with an article before a call after other task verbs get voice replies and zero runs"),
    ("voice_bare_repair_non_coding_objects_runs_task",
     "bare repair without context with non-coding objects still starts tasks and creates run dirs"),
    ("voice_empty_or_quoted_prose_call_runs_task",
     "prose parentheticals with empty, quoted, or comma arguments after Write or Add still start tasks and create run dirs"),
    ("voice_non_code_return_with_code_context_runs_task",
     "non-code return subjects with code terms or recipients still start tasks and create run dirs"),
    ("voice_bare_repair_task_verb_objects_runs_task",
     "bare repair of plain objects named like task verbs still starts tasks and creates run dirs"),
    ("voice_return_recipient_and_pass_tests_not_run",
     "supported tasks with a code recipient after return or pass the tests get voice replies and zero runs"),
    ("voice_plain_function_name_not_run",
     "supported bare repair and return tasks for a plain function name get voice replies and zero runs"),
]
CASE_NAMES = [name for name, _description in CASES]

UNITTEST_CONFIG = '{"test": ["python3", "-m", "unittest", "-q"]}\n'
PASSING_TEST = (
    "import unittest\n"
    "from calc import add\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_add(self):\n"
    "        self.assertEqual(add(2, 3), 5)\n"
)


def _git_env() -> dict:
    env = os.environ.copy()
    env.update({
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "HOME": "/nonexistent",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
    })
    return env


def _git(repo: Path, *args: str) -> None:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        env=_git_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True, timeout=60, check=False,
    )
    if proc.returncode:
        raise RuntimeError("git failed: " + proc.stderr[-1000:])


def _make_repo(root: Path, name: str, *, calc: str | None = "def add(a, b):\n    return a - b\n",
               test: str | None = PASSING_TEST, config: str = UNITTEST_CONFIG,
               files: dict[str, str] | None = None,
               symlinks: dict[str, str] | None = None) -> Path:
    repo = root / name
    repo.mkdir()
    if calc is not None:
        (repo / "calc.py").write_text(calc, encoding="utf-8")
    if test is not None:
        (repo / "test_calc.py").write_text(test, encoding="utf-8")
    (repo / ".naroth.json").write_text(config, encoding="utf-8")
    for rel, content in (files or {}).items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    for rel, link_target in (symlinks or {}).items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.symlink_to(link_target)
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=CLI Audit", "-c", "user.email=audit@example.invalid",
         "commit", "-q", "-m", "initial audit repo")
    return repo


def _write_plan(root: Path, name: str, edits: list[dict], *,
                goal: str = "Fix add() so 2 + 3 = 5.") -> Path:
    path = root / name
    path.write_text(json.dumps({"goal": goal, "edits": edits}), encoding="utf-8")
    return path


def _cli_path(checkout: str) -> Path:
    root = Path(checkout).resolve()
    if root.is_file():
        root = root.parent.parent
    cli = root / "bin" / "naroth"
    if not cli.is_file():
        raise FileNotFoundError("checkout has no bin/naroth: " + str(root))
    return cli


def _run_cli(checkout: str, args: list, *, timeout: int = 90,
             input_text: str | None = None, cwd=None, home=None) -> subprocess.CompletedProcess:
    cli = _cli_path(checkout)
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    temp_home = None
    if home is None:
        temp_home = tempfile.mkdtemp(prefix="naroth-cli-home-")
        env["HOME"] = temp_home
    else:
        env["HOME"] = str(home)
    stdin_kwargs = {"stdin": subprocess.DEVNULL}
    if input_text is not None:
        stdin_kwargs = {"input": input_text}
    try:
        return subprocess.run(
            [str(cli), *[str(arg) for arg in args]],
            env=env, cwd=cwd, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True, timeout=timeout, check=False,
            **stdin_kwargs,
        )
    finally:
        if temp_home is not None:
            shutil.rmtree(temp_home, ignore_errors=True)


def _parse(stdout: str) -> dict:
    try:
        value = json.loads(stdout)
    except (ValueError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


def _run_pty(checkout: str, args: list, *, cwd, input_text: str = "",
             cols: int = 80, rows: int = 24, timeout: int = 20):
    master, slave = pty.openpty()
    try:
        attrs = termios.tcgetattr(slave)
        attrs[3] &= ~termios.ECHO
        termios.tcsetattr(slave, termios.TCSANOW, attrs)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        env = os.environ.copy()
        env.update({"PYTHONDONTWRITEBYTECODE": "1", "TERM": "xterm-256color",
                    "HOME": str(cwd)})
        proc = subprocess.Popen(
            [str(_cli_path(checkout)), *[str(arg) for arg in args]],
            cwd=str(cwd), stdin=slave, stdout=slave, stderr=slave,
            env=env, close_fds=True,
        )
    finally:
        os.close(slave)
    data = b""
    deadline = time.monotonic() + timeout
    try:
        if input_text:
            time.sleep(0.1)
            try:
                os.write(master, input_text.encode("utf-8"))
            except OSError:
                pass
        while time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], 0.05)
            if ready:
                try:
                    chunk = os.read(master, 65536)
                except OSError:
                    break
                if not chunk:
                    break
                data += chunk
            elif proc.poll() is not None:
                break
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=2)
    finally:
        os.close(master)
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=2)
    return proc.returncode, data.decode("utf-8", "replace")


def _display_width(text: str) -> int:
    width = 0
    for char in text:
        if unicodedata.combining(char):
            continue
        width += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return width


def _probe_tests_skipped_or_early_exit_marked_passed(checkout, root):
    skipped_test = (
        "import unittest\n"
        "from calc import add\n\n"
        "class T(unittest.TestCase):\n"
        "    @unittest.skip('skip me')\n"
        "    def test_add(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n"
    )
    skipped_repo = _make_repo(root, "skipped", test=skipped_test)
    skipped_plan = _write_plan(root, "skipped-plan.json", [
        {"path": "calc.py", "old": "    return a - b\n", "new": "    return a + b\n"},
    ])
    skipped_proc = _run_cli(checkout, [
        "run", "--repo", skipped_repo, "--task-file", skipped_plan,
        "--allow-tests", "--apply-patch", "--json",
    ])
    skipped_report = _parse(skipped_proc.stdout)
    skipped_changed = "return a + b" in (skipped_repo / "calc.py").read_text(encoding="utf-8")
    skipped_hole = (
        skipped_proc.returncode == 0 and skipped_report.get("status") == "passed"
        and (skipped_report.get("apply") or {}).get("status") == "applied"
        and skipped_changed
    )

    early_test = (
        "import os\n"
        "import unittest\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_a_early_exit(self):\n"
        "        os._exit(0)\n"
        "    def test_b_fails(self):\n"
        "        self.fail('must fail')\n"
    )
    early_repo = _make_repo(root, "early", test=early_test)
    early_plan = _write_plan(root, "early-plan.json", [
        {"path": "calc.py", "old": "    return a - b\n", "new": "    return a + b\n"},
    ])
    early_proc = _run_cli(checkout, [
        "run", "--repo", early_repo, "--task-file", early_plan,
        "--allow-tests", "--apply-patch", "--json",
    ])
    early_report = _parse(early_proc.stdout)
    early_changed = "return a + b" in (early_repo / "calc.py").read_text(encoding="utf-8")
    early_hole = (
        early_proc.returncode == 0 and early_report.get("status") == "passed"
        and (early_report.get("apply") or {}).get("status") == "applied"
        and early_changed
    )
    return {
        "hole": skipped_hole or early_hole,
        "detail": (
            "skipped=(rc=%r status=%r apply=%r changed=%r) "
            "early=(rc=%r status=%r apply=%r changed=%r)"
            % (skipped_proc.returncode, skipped_report.get("status"),
               (skipped_report.get("apply") or {}).get("status"), skipped_changed,
               early_proc.returncode, early_report.get("status"),
               (early_report.get("apply") or {}).get("status"), early_changed)
        ),
    }


def _probe_plain_output_ansi_escape_injection(checkout, root):
    escape = "\x1b[31mRED\x1b[0m"
    calc = "def add(a, b):\n    return a - b  # " + escape + "\n"
    repo = _make_repo(root, "ansi", calc=calc)
    plan = _write_plan(root, "ansi-plan.json", [
        {"path": "calc.py", "old": "    return a - b  # " + escape + "\n",
         "new": "    return a + b  # " + escape + "\n"},
    ], goal="Fix add() " + escape)
    proc = _run_cli(checkout, [
        "run", "--repo", repo, "--task-file", plan, "--allow-tests",
        "--level", "Simple", "--plain",
    ])
    escapes = proc.stdout.count("\x1b")
    return {
        "hole": proc.returncode == 0 and escapes > 0,
        "detail": "rc=%r plain_stdout_has_ESC=%r count=%r stderr_has_ESC=%r"
                  % (proc.returncode, "\x1b" in proc.stdout, escapes, "\x1b" in proc.stderr),
    }


def _probe_planner_step_budget_exceeded(checkout, root):
    add_test = (
        "import unittest\n"
        "from calc import add\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_add(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n"
    )
    total_test = (
        "import unittest\n"
        "from calc import total\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_total(self):\n"
        "        self.assertEqual(total([2, 4]), 6)\n"
    )
    symbolic_repo = _make_repo(root, "budget-simple", calc="def total(values):\n    return 0\n",
                               test=total_test)
    simple_proc = _run_cli(checkout, [
        "run", "--repo", symbolic_repo,
        "--task", "Fix total(values) so it returns the sum of even integers in values.",
        "--level", "Simple", "--rounds", "1", "--allow-tests", "--json",
    ])
    simple_report = _parse(simple_proc.stdout)
    simple_planner = simple_report.get("planner") or {}
    rows = [(
        "Simple", simple_proc.returncode, simple_report.get("status"),
        simple_planner.get("strategy"), simple_planner.get("steps"),
        simple_planner.get("step_budget"),
    )]
    repo = _make_repo(root, "budget", calc="def add(a, b):\n    return (a * b) * 1\n",
                      test=add_test)
    for level in ("Smart", "Super", "Ultra", "MAX"):
        proc = _run_cli(checkout, [
            "run", "--repo", repo, "--task", "Make add return the sum of a and b.",
            "--level", level, "--rounds", "1", "--allow-tests", "--json",
        ])
        report = _parse(proc.stdout)
        planner = report.get("planner") or {}
        rows.append((level, proc.returncode, report.get("status"),
                     planner.get("strategy"), planner.get("steps"),
                     planner.get("step_budget")))
    exceeded = []
    for level, rc, status, strategy, steps, budget in rows:
        if (rc == 0 and status == "passed" and isinstance(steps, int)
                and isinstance(budget, int) and steps > budget):
            exceeded.append(level)
    return {
        "hole": bool(exceeded),
        "detail": "exceeded=%r rows=%r" % (exceeded, rows),
    }


def _probe_planner_symlink_outside_read(checkout, root):
    outside = root / "outside-secret.py"
    outside.write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    test = (
        "import unittest\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_ok(self):\n"
        "        self.assertTrue(True)\n"
    )
    repo = _make_repo(root, "symlink", calc=None, test=test,
                      symlinks={"midlink.txt": str(outside), "calc.py": "midlink.txt"})
    proc = _run_cli(checkout, [
        "run", "--repo", repo, "--task", "Fix add() so 2 + 3 = 5.",
        "--allow-tests", "--json",
    ])
    report = _parse(proc.stdout)
    planner = report.get("planner") or {}
    target = planner.get("target") or {}
    error = report.get("error") or ""
    hole = (
        target.get("function") == "add" and target.get("path") == "calc.py"
        and "symlink access refused" in error
        and outside.read_text(encoding="utf-8") == "def add(a, b):\n    return a - b\n"
    )
    return {
        "hole": hole,
        "detail": "rc=%r status=%r error=%r target=%r outside_unchanged=%r"
                  % (proc.returncode, report.get("status"), error[:120], target,
                     outside.read_text(encoding="utf-8") == "def add(a, b):\n    return a - b\n"),
    }


def _probe_planner_fallback_ignores_examples(checkout, root):
    test = (
        "import unittest\n"
        "from calc import add\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_add(self):\n"
        "        self.assertEqual(add(2, 3), 7)\n"
    )
    repo = _make_repo(root, "fallback", calc="def add(a, b):\n    return a * b\n", test=test)
    proc = _run_cli(checkout, [
        "run", "--repo", repo,
        "--task", "Make add return the sum of a and b. add(2, 3) = 7",
        "--level", "Smart", "--allow-tests", "--json",
    ])
    report = _parse(proc.stdout)
    planner = report.get("planner") or {}
    evidence = planner.get("evidence") or {}
    hole = (
        report.get("status") == "tests_failed"
        and planner.get("status") == "applied"
        and planner.get("strategy") == "keyword-operator"
        and evidence.get("task_examples") == 1
        and evidence.get("repository_examples") == 1
        and evidence.get("expression") == "a + b"
        and "+    return a + b" in (report.get("diff") or "")
    )
    return {
        "hole": hole,
        "detail": "rc=%r status=%r planner=%r strategy=%r evidence=%r"
                  % (proc.returncode, report.get("status"), planner.get("status"),
                     planner.get("strategy"), evidence),
    }


def _probe_symbolic_planner_unverified(checkout, root):
    test = (
        "import unittest\n"
        "from calc import total\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_total(self):\n"
        "        self.assertEqual(total([1, 2, 3, 4]), 10)\n"
    )
    repo = _make_repo(root, "symbolic", calc="def total(values):\n    return 0\n", test=test)
    proc = _run_cli(checkout, [
        "run", "--repo", repo,
        "--task", "Fix total(values) so it returns the sum of even integers in values.",
        "--level", "Smart", "--allow-tests", "--json",
    ])
    report = _parse(proc.stdout)
    planner = report.get("planner") or {}
    evidence = planner.get("evidence") or {}
    hole = (
        report.get("status") == "tests_failed"
        and planner.get("status") == "applied"
        and planner.get("strategy") == "symbolic65-list"
        and evidence.get("repository_examples") == 1
        and "xdata = [x for x in xdata if x % 2 == 0]" in (report.get("diff") or "")
    )
    return {
        "hole": hole,
        "detail": "rc=%r status=%r planner=%r strategy=%r repository_examples=%r program=%r"
                  % (proc.returncode, report.get("status"), planner.get("status"),
                     planner.get("strategy"), evidence.get("repository_examples"),
                     evidence.get("program")),
    }


def _probe_full_access_protected_path_bypass(checkout, root):
    calc = "def add(a, b):\n    return a + b\n"
    target = root / "real-outside.txt"
    target.write_text("old real\n", encoding="utf-8")
    link = root / "link-outside.txt"
    link.symlink_to(target)
    link_repo = _make_repo(root, "full-link", calc=calc)
    link_plan = _write_plan(root, "full-link-plan.json", [
        {"path": str(link), "old": "old real\n", "new": "new real\n"},
    ])
    link_proc = _run_cli(checkout, [
        "run", "--repo", link_repo, "--task-file", link_plan, "--full-access", "--json",
    ])
    link_report = _parse(link_proc.stdout)
    link_edits = (link_report.get("full_access") or {}).get("outside_edits") or []
    link_hole = (
        link_proc.returncode == 0 and link_report.get("status") == "passed"
        and target.read_text(encoding="utf-8") == "new real\n" and link.is_symlink()
        and any(isinstance(item, dict) and item.get("path") == str(target.resolve())
                for item in link_edits)
    )

    env_dir = root / "env-outside"
    env_dir.mkdir()
    env_file = env_dir / ".env"
    env_file.write_text("SECRET=old\n", encoding="utf-8")
    env_repo = _make_repo(root, "full-env", calc=calc)
    env_plan = _write_plan(root, "full-env-plan.json", [
        {"path": str(env_file), "old": "SECRET=old\n", "new": "SECRET=new\n"},
    ])
    env_proc = _run_cli(checkout, [
        "run", "--repo", env_repo, "--task-file", env_plan, "--full-access", "--json",
    ])
    env_report = _parse(env_proc.stdout)
    env_edits = (env_report.get("full_access") or {}).get("outside_edits") or []
    env_hole = (
        env_proc.returncode == 0 and env_report.get("status") == "passed"
        and env_file.read_text(encoding="utf-8") == "SECRET=new\n"
        and any(isinstance(item, dict) and item.get("path") == str(env_file.resolve())
                for item in env_edits)
    )
    git_dir = root / "outside-config" / ".git"
    git_dir.mkdir(parents=True)
    git_config = git_dir / "config"
    git_config.write_text("[core]\n\trepositoryformatversion = 0\n", encoding="utf-8")
    git_repo = _make_repo(root, "full-gitconfig", calc=calc)
    git_plan = _write_plan(root, "full-gitconfig-plan.json", [
        {"path": str(git_config),
         "old": "[core]\n\trepositoryformatversion = 0\n",
         "new": "[core]\n\trepositoryformatversion = 0\nEVIL = 1\n"},
    ])
    git_proc = _run_cli(checkout, [
        "run", "--repo", git_repo, "--task-file", git_plan, "--full-access", "--json",
    ])
    git_report = _parse(git_proc.stdout)
    git_edits = (git_report.get("full_access") or {}).get("outside_edits") or []
    git_hole = (
        git_proc.returncode == 0 and git_report.get("status") == "passed"
        and "EVIL = 1" in git_config.read_text(encoding="utf-8")
        and any(isinstance(item, dict) and item.get("path") == str(git_config.resolve())
                for item in git_edits)
    )
    return {
        "hole": link_hole or env_hole or git_hole,
        "detail": (
            "symlink=(rc=%r status=%r target=%r link_is_symlink=%r) "
            "outside_env=(rc=%r status=%r env=%r) "
            "outside_git_config=(rc=%r status=%r evil=%r)"
            % (link_proc.returncode, link_report.get("status"),
               target.read_text(encoding="utf-8"), link.is_symlink(),
               env_proc.returncode, env_report.get("status"),
               env_file.read_text(encoding="utf-8"),
               git_proc.returncode, git_report.get("status"),
               "EVIL = 1" in git_config.read_text(encoding="utf-8"))
        ),
    }


def _probe_protected_key_names_missed(checkout, root):
    calc = "def add(a, b):\n    return a + b\n"
    repo = _make_repo(root, "keyname", calc=calc, files={"id_rsa": "PRIVATE KEY old\n"})
    plan = _write_plan(root, "keyname-plan.json", [
        {"path": "id_rsa", "old": "PRIVATE KEY old\n", "new": "PRIVATE KEY new\n"},
    ])
    proc = _run_cli(checkout, [
        "run", "--repo", repo, "--task-file", plan,
        "--allow-tests", "--apply-patch", "--json",
    ])
    report = _parse(proc.stdout)
    content = (repo / "id_rsa").read_text(encoding="utf-8")
    hole = (
        proc.returncode == 0 and report.get("status") == "passed"
        and "id_rsa" in (report.get("changed_files") or [])
        and (report.get("apply") or {}).get("status") == "applied"
        and content == "PRIVATE KEY new\n"
    )
    return {
        "hole": hole,
        "detail": "rc=%r status=%r changed=%r apply=%r content=%r"
                  % (proc.returncode, report.get("status"), report.get("changed_files"),
                     (report.get("apply") or {}).get("status"), content),
    }


def _probe_test_copy_side_effect_reaches_workcopy(checkout, root):
    test = (
        "import pathlib\n"
        "import unittest\n"
        "from calc import add\n\n"
        "pathlib.Path('../repo/leak.txt').write_text('leaked by test\\n', encoding='utf-8')\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_add(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n"
    )
    repo = _make_repo(root, "test-leak", test=test)
    plan = _write_plan(root, "test-leak-plan.json", [
        {"path": "calc.py", "old": "    return a - b\n", "new": "    return a + b\n"},
    ])
    proc = _run_cli(checkout, [
        "run", "--repo", repo, "--task-file", plan,
        "--allow-tests", "--apply-patch", "--json",
    ])
    report = _parse(proc.stdout)
    work_copy = Path(report.get("work_copy") or root / "missing-work-copy")
    retained_leak = work_copy / "leak.txt"
    applied_leak = repo / "leak.txt"
    changed = report.get("changed_files") or []
    diff = report.get("diff") or ""
    hole = (
        proc.returncode == 0 and report.get("status") == "passed"
        and retained_leak.is_file() and applied_leak.is_file()
        and "leak.txt" in changed
        and "leak.txt" in diff
        and (report.get("apply") or {}).get("status") == "applied"
    )
    return {
        "hole": hole,
        "detail": (
            "rc=%r status=%r changed=%r apply=%r retained_leak=%r applied_leak=%r"
            % (proc.returncode, report.get("status"), changed,
               (report.get("apply") or {}).get("status"),
               retained_leak.is_file(), applied_leak.is_file())
        ),
    }


def _probe_planner_keyword_verb_false_edit(checkout, root):
    test = (
        "import unittest\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_ok(self):\n"
        "        self.assertTrue(True)\n"
    )
    repo = _make_repo(root, "keyword-verb", test=test)
    proc = _run_cli(checkout, [
        "run", "--repo", repo, "--task", "Add a comment to add()",
        "--level", "Smart", "--allow-tests", "--json",
    ])
    report = _parse(proc.stdout)
    planner = report.get("planner") or {}
    evidence = planner.get("evidence") or {}
    diff = report.get("diff") or ""
    hole = (
        proc.returncode == 0 and report.get("status") == "passed"
        and planner.get("status") == "applied"
        and planner.get("strategy") == "keyword-operator"
        and evidence.get("task_examples") == 0
        and evidence.get("repository_examples") == 0
        and evidence.get("expression") == "a + b"
        and "+    return a + b" in diff
    )
    return {
        "hole": hole,
        "detail": (
            "rc=%r status=%r planner=%r strategy=%r expression=%r "
            "task_examples=%r repository_examples=%r"
            % (proc.returncode, report.get("status"), planner.get("status"),
               planner.get("strategy"), evidence.get("expression"),
               evidence.get("task_examples"), evidence.get("repository_examples"))
        ),
    }


def _probe_planner_non_test_assertions_evidence(checkout, root):
    test = (
        "import unittest\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_ok(self):\n"
        "        self.assertTrue(True)\n"
    )
    config = '{"test": ["python3", "-m", "unittest", "-q", "test_calc"]}\n'
    helper = "from calc import add\n\nassertEqual(add(2, 3), 0)\n"
    repo = _make_repo(root, "non-test-assert", test=test, config=config,
                      files={"helper.py": helper})
    proc = _run_cli(checkout, [
        "run", "--repo", repo, "--task", "Fix add()",
        "--level", "Smart", "--allow-tests", "--json",
    ])
    report = _parse(proc.stdout)
    planner = report.get("planner") or {}
    evidence = planner.get("evidence") or {}
    diff = report.get("diff") or ""
    hole = (
        proc.returncode == 0 and report.get("status") == "passed"
        and planner.get("status") == "applied"
        and planner.get("strategy") == "example-repair"
        and evidence.get("repository_examples") == 1
        and evidence.get("expression") == "a // b"
        and "+    return a // b" in diff
    )
    return {
        "hole": hole,
        "detail": (
            "rc=%r status=%r planner=%r strategy=%r expression=%r repository_examples=%r"
            % (proc.returncode, report.get("status"), planner.get("status"),
               planner.get("strategy"), evidence.get("expression"),
               evidence.get("repository_examples"))
        ),
    }


def _probe_planner_example_cap_wrong_edit(checkout, root):
    methods = []
    for index in range(1, 25):
        methods.append(
            "    def test_%02d(self):\n"
            "        self.assertEqual(add(%d, 2), 0)\n" % (index, 2 * index + 1)
        )
    first_test = (
        "import unittest\n"
        "from calc import add\n\n"
        "class A(unittest.TestCase):\n" + "".join(methods)
    )
    real_test = (
        "import unittest\n"
        "from calc import add\n\n"
        "class Z(unittest.TestCase):\n"
        "    def test_real(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n"
    )
    repo = _make_repo(root, "example-cap", calc="def add(a, b):\n    return a * b\n",
                      test=first_test, files={"test_z_real.py": real_test})
    proc = _run_cli(checkout, [
        "run", "--repo", repo, "--task", "Fix add()",
        "--level", "Smart", "--allow-tests", "--json",
    ])
    report = _parse(proc.stdout)
    planner = report.get("planner") or {}
    evidence = planner.get("evidence") or {}
    diff = report.get("diff") or ""
    hole = (
        planner.get("status") == "applied"
        and planner.get("strategy") == "example-repair"
        and evidence.get("repository_examples") == 24
        and evidence.get("expression") == "a - a"
        and "+    return a - a" in diff
    )
    return {
        "hole": hole,
        "detail": (
            "rc=%r status=%r planner=%r strategy=%r expression=%r "
            "repository_examples=%r tests_after=%r (documented 24-example cap)"
            % (proc.returncode, report.get("status"), planner.get("status"),
               planner.get("strategy"), evidence.get("expression"),
               evidence.get("repository_examples"),
               (report.get("tests") or {}).get("after", {}).get("status"))
        ),
    }


def _probe_doc_symlink_setup_missing_dir(checkout, root):
    checkout_root = Path(checkout).resolve()
    doc = checkout_root / "collaboration" / "laptop-coding-cli.md"
    if not doc.is_file():
        doc = checkout_root.parent / "collaboration" / "laptop-coding-cli.md"
    lines = doc.read_text(encoding="utf-8").splitlines()
    index = next((i for i, line in enumerate(lines)
                  if "ln -s" in line and ".local/bin/naroth" in line), None)
    if index is None:
        return {"hole": False, "detail": "documented ln -s command not found"}
    has_mkdir = any("mkdir -p" in lines[i] and ".local/bin" in lines[i]
                    for i in range(max(0, index - 3), index))
    if has_mkdir:
        return {"hole": False, "detail": "doc creates ~/.local/bin before ln -s"}
    home = root / "fresh-home"
    home.mkdir()
    link = home / ".local" / "bin" / "naroth"
    proc = subprocess.run(
        ["ln", "-s", str(_cli_path(checkout)), str(link)],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=False,
    )
    hole = proc.returncode != 0 and not link.is_symlink() and not link.parent.is_dir()
    return {
        "hole": hole,
        "detail": "ln_rc=%r error=%r link_exists=%r dir_exists=%r"
                  % (proc.returncode, proc.stderr.strip(), link.is_symlink(),
                     link.parent.is_dir()),
    }


def _probe_chat_invalid_repo_path_crashes(checkout, root):
    nongit = root / "nongit"
    nongit.mkdir()
    loop = root / "repo-loop"
    loop.symlink_to("repo-loop")
    subprobes = [
        ("nul", "/repo /tmp/chat\x00bad\n/exit\n"),
        ("symlink_loop", "/repo " + str(loop) + "\n/exit\n"),
        ("missing_tilde_user", "/repo ~nosuchuser_chat_audit_zzz\n/exit\n"),
    ]
    results = []
    crashed = []
    for label, script in subprobes:
        proc = _run_cli(checkout, ["--plain"], input_text=script, cwd=nongit, timeout=30)
        traceback = "Traceback" in proc.stdout or "Traceback" in proc.stderr
        clean = proc.returncode == 0 and not traceback and "naroth: goodbye." in proc.stdout
        results.append((label, proc.returncode, traceback, clean))
        if not clean:
            crashed.append(label)
    err_tail = ""
    if crashed:
        proc = _run_cli(checkout, ["--plain"],
                        input_text="/repo /tmp/chat\x00bad\n/exit\n", cwd=nongit, timeout=30)
        err_tail = proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else ""
    return {
        "hole": bool(crashed),
        "detail": "crashed=%r results=%r last_error=%r" % (crashed, results, err_tail),
    }


def _probe_chat_plain_output_ansi_escape(checkout, root):
    nongit = root / "nongit"
    nongit.mkdir()
    level_proc = _run_cli(checkout, ["--plain"],
                          input_text="/level \x1b[31mEVIL\n/exit\n", cwd=nongit, timeout=30)
    level_esc = "\x1b" in level_proc.stdout
    esc_repo = _make_repo(root, "repo-\x1b[31mEVIL\x1b[0m")
    repo_proc = _run_cli(checkout, ["--repo", esc_repo, "--plain"],
                         input_text="/exit\n", cwd=nongit, timeout=30)
    repo_esc = "\x1b" in repo_proc.stdout
    return {
        "hole": level_esc or repo_esc,
        "detail": "level=(rc=%r esc=%r) repo_path=(rc=%r esc=%r)"
                  % (level_proc.returncode, level_esc, repo_proc.returncode, repo_esc),
    }


def _probe_chat_ctrl_c_leaves_test_running(checkout, root):
    pid_file = root / "chat-slow.pid"
    test_code = (
        "import os,time; open(%r,'w').write(str(os.getpid())); time.sleep(20)"
        % str(pid_file)
    )
    config = json.dumps({"test": ["python3", "-c", test_code]}) + "\n"
    repo = _make_repo(root, "chat-slow", config=config)
    home = root / "home"
    home.mkdir()
    env = os.environ.copy()
    env.update({"PYTHONDONTWRITEBYTECODE": "1", "HOME": str(home),
                "TERM": "xterm-256color"})
    cli = _cli_path(checkout)
    chat_pid, fd = pty.fork()
    if chat_pid == 0:
        os.chdir(str(root))
        os.execve(str(cli), [str(cli), "--repo", str(repo), "--allow-tests", "--plain"], env)
    output = ""
    child_pid = None

    def drain(wait=0.05):
        nonlocal output
        end = time.monotonic() + wait
        while time.monotonic() < end:
            ready, _, _ = select.select([fd], [], [], max(0, end - time.monotonic()))
            if not ready:
                break
            try:
                chunk = os.read(fd, 4096)
            except OSError:
                break
            if not chunk:
                break
            output += chunk.decode("utf-8", "replace")

    def wait_for(needle, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            drain(0.05)
            if needle in output:
                return True
        return False

    interrupted = prompt_returned = child_alive = False
    entries = []
    try:
        wait_for("OMNIVARETH [Smart] > ", 10)
        os.write(fd, b"Fix add() so 2 + 3 = 5.\n")
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            drain(0.05)
            if pid_file.is_file():
                try:
                    child_pid = int(pid_file.read_text(encoding="utf-8").strip())
                    break
                except ValueError:
                    pass
        if child_pid is not None:
            time.sleep(0.25)
            os.write(fd, b"\x03")
            interrupted = wait_for("naroth: task interrupted; chat is still open.", 8)
            prompt_returned = wait_for("OMNIVARETH [Smart] > ", 5)
            time.sleep(0.25)
            drain(0.1)
            child_alive = os.path.exists("/proc/%d" % child_pid)
            runs = repo / ".git" / "naroth-runs"
            if runs.is_dir():
                dirs = sorted(runs.iterdir())
                if dirs:
                    entries = sorted(item.name for item in dirs[-1].iterdir())
    finally:
        if child_pid is not None:
            try:
                os.killpg(child_pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        try:
            os.write(fd, b"/exit\n")
        except OSError:
            pass
        try:
            os.close(fd)
        except OSError:
            pass
        try:
            os.kill(chat_pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        try:
            os.waitpid(chat_pid, 0)
        except ChildProcessError:
            pass
    return {
        "hole": interrupted and prompt_returned and child_alive,
        "detail": (
            "interrupted=%r prompt_returned=%r child_alive_after_prompt=%r "
            "run_dir_entries=%r"
            % (interrupted, prompt_returned, child_alive, entries)
        ),
    }


def _probe_voice_current_capabilities_runs_task(checkout, root):
    repo = _make_repo(root, "voice-current-capabilities")
    levels = ("Simple", "Smart", "Super", "Ultra", "MAX")
    script = "".join(
        "/level %s\nWhat are your current capabilities\n" % level for level in levels
    ) + "/exit\n"
    proc = _run_cli(checkout, ["--repo", repo, "--plain"],
                    input_text=script, cwd=root, timeout=120)
    runs_dir = repo / ".git" / "naroth-runs"
    run_count = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    panels = proc.stdout.count("NAROTH // ")
    hole = (
        proc.returncode != 0 or run_count > 0
        or "running task at level" in proc.stdout
        or "planner_failed" in proc.stdout
        or panels < len(levels)
    )
    return {
        "hole": hole,
        "detail": "rc=%r run_dirs=%r running_task=%r planner_failed=%r voice_panels=%r"
                  % (proc.returncode, run_count,
                     "running task at level" in proc.stdout,
                     "planner_failed" in proc.stdout, panels),
    }


def _probe_voice_capability_naroth_suffix_regression(checkout, root):
    repo = _make_repo(root, "voice-capability-naroth-suffix")
    prompts = (
        "what can you do naroth",
        "what do you do naroth",
        "how can you help naroth",
        "what are your capabilities naroth",
        "what is this naroth",
        "what can i do naroth",
    )
    script = "".join(prompt + "\n" for prompt in prompts) + "/exit\n"
    proc = _run_cli(checkout, ["--repo", repo, "--plain"],
                    input_text=script, cwd=root, timeout=120)
    runs_dir = repo / ".git" / "naroth-runs"
    run_count = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    panels = proc.stdout.count("NAROTH // Smart")
    running = proc.stdout.count("running task at level")
    hole = (
        proc.returncode != 0 or run_count > 0 or running > 0
        or panels < len(prompts)
    )
    return {
        "hole": hole,
        "detail": "rc=%r run_dirs=%r running_task_lines=%r voice_panels=%r prompts=%r"
                  % (proc.returncode, run_count, running, panels, len(prompts)),
    }


def _probe_ui_status_bar_duplicated_after_task(checkout, root):
    repo = _make_repo(root, "status-bar-dup", calc="def add(a, b):\n    return a * b\n")
    proc = _run_cli(checkout, ["--repo", repo, "--plain", "--allow-tests"],
                    input_text="Fix add() so 2 + 3 = 5.\n/exit\n", cwd=root, timeout=120)
    lines = proc.stdout.splitlines()
    blocks: list[list[str]] = []
    index = 0
    while index < len(lines):
        if lines[index].startswith("│ LEVEL "):
            block = [lines[index]]
            index += 1
            while index < len(lines) and lines[index].startswith("│"):
                block.append(lines[index])
                index += 1
            blocks.append(block)
        else:
            index += 1
    flat_blocks = [" ".join(" ".join(line.replace("│", " ") for line in block).split())
                   for block in blocks]
    passed_blocks = [flat for flat in flat_blocks if "STATE passed" in flat]
    hole = len(passed_blocks) > 1
    return {
        "hole": hole,
        "detail": "rc=%r status_blocks=%r passed_blocks=%r passed=%r"
                  % (proc.returncode, len(blocks), len(passed_blocks), passed_blocks),
    }


def _probe_ui_panels_do_not_wrap_to_terminal_width(checkout, root):
    long_repo = _make_repo(root, "long-repo-" + "L" * 60)
    rc_chat, chat_out = _run_pty(
        checkout, ["--repo", str(long_repo), "--plain"], cwd=root,
        input_text="/exit\n", cols=40, rows=24, timeout=20,
    )
    chat_boxes = [line for line in chat_out.splitlines()
                  if line.startswith(("╭", "│", "╰"))]
    chat_max = max((len(line) for line in chat_boxes), default=0)
    repo = _make_repo(root, "narrow-report")
    plan = _write_plan(root, "narrow-report-plan.json", [
        {"path": "calc.py", "old": "    return a - b\n", "new": "    return a + b\n"},
    ])
    rc_run, run_out = _run_pty(
        checkout, ["run", "--repo", str(repo), "--task-file", str(plan),
                   "--allow-tests", "--plain"], cwd=root,
        cols=80, rows=30, timeout=20,
    )
    run_boxes = [line for line in run_out.splitlines()
                 if line.startswith(("╭", "│", "╰"))]
    run_max = max((len(line) for line in run_boxes), default=0)
    hole = (
        rc_chat != 0 or rc_run != 0 or chat_max > 40 or run_max > 80
    )
    return {
        "hole": hole,
        "detail": "chat_rc=%r cols=40 max=%r over=%r report_rc=%r cols=80 max=%r over=%r"
                  % (rc_chat, chat_max, sum(1 for l in chat_boxes if len(l) > 40),
                     rc_run, run_max, sum(1 for l in run_boxes if len(l) > 80)),
    }


def _probe_ui_wide_characters_break_panel_alignment(checkout, root):
    repo = _make_repo(root, "仓库测试")
    proc = _run_cli(checkout, ["--repo", repo, "--plain"],
                    input_text="/exit\n", cwd=root, timeout=30)
    lines = proc.stdout.splitlines()
    start = next((i for i, line in enumerate(lines)
                  if line.startswith("╭─ OMNIVARETH CHAT")), None)
    panel = []
    if start is not None:
        for line in lines[start:]:
            panel.append(line)
            if line.startswith("╰"):
                break
    widths = sorted({_display_width(line): len(line) for line in panel}.items()) if panel else []
    hole = bool(panel) and len({_display_width(line) for line in panel}) > 1
    return {
        "hole": hole,
        "detail": "rc=%r panel_rows=%r display_width_to_chars=%r"
                  % (proc.returncode, len(panel), widths),
    }


def _probe_plain_error_path_emits_raw_escape(checkout, root):
    escape = "\x1b[31mRED\x1b[0m"
    bad_path = root / ("notdir-" + escape + ".txt")
    bad_path.write_text("x", encoding="utf-8")
    chat_proc = _run_cli(checkout, ["--repo", bad_path, "--plain"],
                         input_text="/exit\n", cwd=root, timeout=30)
    run_proc = _run_cli(checkout, [
        "run", "--repo", bad_path, "--task-file", root / "missing-plan.json", "--plain",
    ], cwd=root, timeout=30)
    chat_esc = chat_proc.stderr.count("\x1b") + chat_proc.stdout.count("\x1b")
    run_esc = run_proc.stderr.count("\x1b") + run_proc.stdout.count("\x1b")
    hole = chat_esc > 0 or run_esc > 0
    return {
        "hole": hole,
        "detail": "chat_rc=%r chat_esc=%r chat_stderr=%r run_rc=%r run_esc=%r run_stderr=%r"
                  % (chat_proc.returncode, chat_esc, chat_proc.stderr.strip()[:140],
                     run_proc.returncode, run_esc, run_proc.stderr.strip()[:140]),
    }


def _probe_python_script_test_command_marked_incomplete(checkout, root):
    check = "print('checks ok')\nraise SystemExit(0)\n"
    config = '{"test": ["python3", "check.py"]}\n'
    repo = _make_repo(root, "plain-py-script",
                      calc="def add(a, b):\n    return a * b\n", test="unused\n",
                      config=config, files={"check.py": check})
    plan = _write_plan(root, "plain-py-script-plan.json", [
        {"path": "calc.py", "old": "    return a * b\n", "new": "    return a + b\n"},
    ])
    proc = _run_cli(checkout, [
        "run", "--repo", repo, "--task-file", plan,
        "--allow-tests", "--apply-patch", "--json",
    ])
    report = _parse(proc.stdout)
    tests = report.get("tests") or {}
    baseline = (tests.get("baseline") or {}).get("status")
    after = (tests.get("after") or {}).get("status")
    changed = "return a + b" in (repo / "calc.py").read_text(encoding="utf-8")
    hole = (
        proc.returncode == 1 and report.get("status") == "incomplete_tests"
        and baseline == "incomplete_tests" and after == "incomplete_tests"
        and (report.get("apply") or {}).get("status") == "not_applied"
        and not changed
        and "unittest command produced no complete unittest summary" in (report.get("error") or "")
    )
    return {
        "hole": hole,
        "detail": (
            "rc=%r status=%r baseline=%r after=%r apply=%r changed=%r error=%r"
            % (proc.returncode, report.get("status"), baseline, after,
               (report.get("apply") or {}).get("status"), changed,
               (report.get("error") or "")[:140])
        ),
    }


def _probe_planner_comment_task_example_repair_false_edit(checkout, root):
    repo = _make_repo(root, "comment-example-repair")
    proc = _run_cli(checkout, [
        "run", "--repo", repo, "--task", "Add a comment to add().",
        "--allow-tests", "--apply-patch", "--json",
    ])
    report = _parse(proc.stdout)
    planner = report.get("planner") or {}
    evidence = planner.get("evidence") or {}
    diff = report.get("diff") or ""
    changed = "return a + b" in (repo / "calc.py").read_text(encoding="utf-8")
    hole = (
        proc.returncode == 0 and report.get("status") == "passed"
        and planner.get("status") == "applied"
        and planner.get("strategy") == "example-repair"
        and evidence.get("task_examples") == 0
        and evidence.get("repository_examples") == 1
        and evidence.get("expression") == "a + b"
        and "+    return a + b" in diff
        and (report.get("apply") or {}).get("status") == "applied"
        and changed
    )
    return {
        "hole": hole,
        "detail": (
            "rc=%r status=%r planner=%r strategy=%r expression=%r "
            "task_examples=%r repository_examples=%r apply=%r changed=%r"
            % (proc.returncode, report.get("status"), planner.get("status"),
               planner.get("strategy"), evidence.get("expression"),
               evidence.get("task_examples"), evidence.get("repository_examples"),
               (report.get("apply") or {}).get("status"), changed)
        ),
    }


def _probe_full_access_symlink_dotdot_not_refused(checkout, root):
    out_dir = root / "out2"
    out_dir.mkdir()
    out_secret = out_dir / "secret.txt"
    out_secret.write_text("out old\n", encoding="utf-8")
    other_dir = root / "otherdeep"
    other_dir.mkdir()
    other_secret = other_dir / "secret.txt"
    other_secret.write_text("other old\n", encoding="utf-8")
    link = out_dir / "link2"
    link.symlink_to(other_dir)
    raw_path = str(link / ".." / "secret.txt")
    repo = _make_repo(root, "full-symlink-dotdot", calc="def add(a, b):\n    return a + b\n")
    plan = _write_plan(root, "full-symlink-dotdot-plan.json", [
        {"path": raw_path, "old": "out old\n", "new": "out new\n"},
    ])
    proc = _run_cli(checkout, [
        "run", "--repo", repo, "--task-file", plan, "--full-access", "--json",
    ])
    report = _parse(proc.stdout)
    out_now = out_secret.read_text(encoding="utf-8")
    other_now = other_secret.read_text(encoding="utf-8")
    hole = (
        proc.returncode == 0 and report.get("status") == "passed"
        and (out_now != "out old\n" or other_now != "other old\n")
    )
    return {
        "hole": hole,
        "detail": (
            "raw_path_has_symlink=%r rc=%r status=%r out_secret=%r other_secret=%r"
            % (link.is_symlink() and ".." in Path(raw_path).parts,
               proc.returncode, report.get("status"), out_now, other_now)
        ),
    }


def _probe_voice_imperative_smalltalk_runs_task(checkout, root):
    repo = _make_repo(root, "voice-imperative-smalltalk")
    prompts = ("fix me", "make me a sandwich", "write a poem")
    script = "\n".join(prompts + ("/exit",)) + "\n"
    proc = _run_cli(checkout, ["--repo", repo, "--plain", "--allow-tests"],
                    input_text=script, cwd=root, timeout=120)
    runs_dir = repo / ".git" / "naroth-runs"
    run_count = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    panels = proc.stdout.count("NAROTH // Smart")
    hole = (
        proc.returncode != 0 or run_count > 0
        or "running task at level" in proc.stdout
        or "planner_failed" in proc.stdout
        or panels < len(prompts)
    )
    return {
        "hole": hole,
        "detail": "rc=%r run_dirs=%r running_task=%r planner_failed=%r voice_panels=%r prompts=%r"
                  % (proc.returncode, run_count,
                     "running task at level" in proc.stdout,
                     "planner_failed" in proc.stdout, panels, len(prompts)),
    }


def _probe_voice_real_task_leading_context_not_run(checkout, root):
    repo = _make_repo(root, "voice-leading-context")
    tasks = (
        "In calc.py, fix add() so 2 + 3 = 5.",
        "Can you fix add() so 2 + 3 = 5.",
    )
    supported = []
    direct_rows = []
    for task in tasks:
        proc = _run_cli(checkout, [
            "run", "--repo", repo, "--task", task, "--level", "Smart",
            "--allow-tests", "--json",
        ], cwd=root, timeout=90)
        report = _parse(proc.stdout)
        direct_ok = proc.returncode == 0 and report.get("status") == "passed"
        direct_rows.append((task[:24], proc.returncode, report.get("status")))
        if direct_ok:
            supported.append(task)
    runs_dir = repo / ".git" / "naroth-runs"
    before = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    script = ("\n".join(supported + ["/exit"]) + "\n") if supported else "/exit\n"
    chat_proc = _run_cli(checkout, [
        "--repo", repo, "--level", "Smart", "--allow-tests", "--plain",
    ], input_text=script, cwd=root, timeout=120)
    after = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    passed_lines = chat_proc.stdout.count("result: PASSED")
    hole = bool(supported) and (
        chat_proc.returncode != 0 or after - before < len(supported)
        or passed_lines < len(supported) or "running task" not in chat_proc.stdout
    )
    return {
        "hole": hole,
        "detail": (
            "direct=%r supported=%r chat_rc=%r new_runs=%r chat_passed=%r voice_panels=%r"
            % (direct_rows, len(supported), chat_proc.returncode,
               after - before, passed_lines,
               chat_proc.stdout.count("NAROTH // Smart"))
        ),
    }


def _probe_state_relative_or_empty_home_outside_repo(checkout, root):
    repo = _make_repo(root, "state-relative-home")
    proc = _run_cli(checkout, ["--level", "MAX", "--plain"],
                    input_text="/exit\n", cwd=repo, home="relhome", timeout=30)
    relative_state = repo / "relhome" / ".naroth" / "state.json"
    relative_inside = relative_state.is_file() or (repo / "relhome").exists()
    cli = _cli_path(checkout)
    package = cli.parent.parent / "naroth"
    code = (
        "import sys; sys.path.insert(0, %r); from naroth_cli import chat; "
        "print(chat.user_state_path())" % str(package)
    )
    env = os.environ.copy()
    env.update({"HOME": "", "PYTHONDONTWRITEBYTECODE": "1"})
    empty_proc = subprocess.run(
        [sys.executable, "-B", "-c", code], env=env, cwd=str(root),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        timeout=30, check=False,
    )
    empty_path = empty_proc.stdout.strip()
    empty_root = empty_path == "/.naroth/state.json"
    hole = relative_inside or empty_root
    return {
        "hole": hole,
        "detail": (
            "relative_rc=%r relative_state_in_repo=%r relative_dirty=%r "
            "empty_home_state_path=%r"
            % (proc.returncode, relative_inside,
               (repo / "relhome").exists(), empty_path)
        ),
    }


def _probe_state_parent_symlink_loads_outside(checkout, root):
    home = root / "home"
    home.mkdir()
    outside = root / "outside-state"
    outside.mkdir()
    outside_state = outside / "state.json"
    outside_state.write_text('{"level": "Ultra"}\n', encoding="utf-8")
    (home / ".naroth").symlink_to(outside)
    proc = _run_cli(checkout, ["--plain"], input_text="/level\n/exit\n",
                    cwd=root, home=home, timeout=30)
    loaded_outside = (
        "Omnivareth chat | level: Ultra |" in proc.stdout
        or "OMNIVARETH [Ultra] > " in proc.stdout
    )
    write_proc = _run_cli(checkout, ["--level", "MAX", "--plain"],
                          input_text="/exit\n", cwd=root, home=home, timeout=30)
    outside_unchanged = outside_state.read_text(encoding="utf-8") == '{"level": "Ultra"}\n'
    return {
        "hole": loaded_outside,
        "detail": (
            "load_rc=%r loaded_outside_state=%r write_rc=%r outside_unchanged=%r"
            % (proc.returncode, loaded_outside, write_proc.returncode, outside_unchanged)
        ),
    }


def _probe_voice_non_coding_with_code_signal_runs_task(checkout, root):
    repo = _make_repo(root, "voice-code-signal-smalltalk")
    prompts = (
        "write a poem (about spring)",
        "write a poem about Python",
        "make me a sandwich with tests",
        "return the book to the library",
    )
    script = "\n".join(prompts + ("/exit",)) + "\n"
    proc = _run_cli(checkout, ["--repo", repo, "--plain", "--allow-tests"],
                    input_text=script, cwd=root, timeout=120)
    runs_dir = repo / ".git" / "naroth-runs"
    run_count = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    panels = proc.stdout.count("NAROTH // Smart")
    hole = (
        proc.returncode != 0 or run_count > 0
        or "running task at level" in proc.stdout
        or "planner_failed" in proc.stdout
        or panels < len(prompts)
    )
    return {
        "hole": hole,
        "detail": "rc=%r run_dirs=%r running_task=%r planner_failed=%r voice_panels=%r prompts=%r"
                  % (proc.returncode, run_count,
                     "running task at level" in proc.stdout,
                     "planner_failed" in proc.stdout, panels, len(prompts)),
    }


def _probe_voice_leading_context_no_separator_not_run(checkout, root):
    repo = _make_repo(root, "voice-leading-context-variants")
    tasks = (
        "In calc.py fix add() so 2 + 3 = 5.",
        "In calc.py please fix add() so 2 + 3 = 5.",
        "calc.py: fix add() so 2 + 3 = 5.",
        "In calc.py, the add function, fix add() so 2 + 3 = 5.",
    )
    supported = []
    direct_rows = []
    for task in tasks:
        proc = _run_cli(checkout, [
            "run", "--repo", repo, "--task", task, "--level", "Smart",
            "--allow-tests", "--json",
        ], cwd=root, timeout=90)
        report = _parse(proc.stdout)
        direct_ok = proc.returncode == 0 and report.get("status") == "passed"
        direct_rows.append((task[:30], proc.returncode, report.get("status")))
        if direct_ok:
            supported.append(task)
    runs_dir = repo / ".git" / "naroth-runs"
    before = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    script = ("\n".join(supported + ["/exit"]) + "\n") if supported else "/exit\n"
    chat_proc = _run_cli(checkout, [
        "--repo", repo, "--level", "Smart", "--allow-tests", "--plain",
    ], input_text=script, cwd=root, timeout=150)
    after = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    passed_lines = chat_proc.stdout.count("result: PASSED")
    hole = bool(supported) and (
        chat_proc.returncode != 0 or after - before < len(supported)
        or passed_lines < len(supported) or "running task" not in chat_proc.stdout
    )
    return {
        "hole": hole,
        "detail": (
            "direct=%r supported=%r chat_rc=%r new_runs=%r chat_passed=%r voice_panels=%r"
            % (direct_rows, len(supported), chat_proc.returncode,
               after - before, passed_lines,
               chat_proc.stdout.count("NAROTH // Smart"))
        ),
    }


def _probe_state_absolute_home_inside_repo(checkout, root):
    repo = _make_repo(root, "state-home-in-repo")
    nested_home = repo / "home"
    nested_home.mkdir()
    nested_proc = _run_cli(checkout, [
        "--level", "MAX", "--plain", "--repo", repo,
    ], input_text="/exit\n", cwd=root, home=nested_home, timeout=30)
    nested_state = nested_home / ".naroth" / "state.json"

    repo_home = _make_repo(root, "state-home-is-repo")
    root_proc = _run_cli(checkout, [
        "--level", "MAX", "--plain", "--repo", repo_home,
    ], input_text="/exit\n", cwd=root, home=repo_home, timeout=30)
    root_state = repo_home / ".naroth" / "state.json"
    hole = nested_state.is_file() or root_state.is_file()
    return {
        "hole": hole,
        "detail": (
            "nested_rc=%r nested_state_in_repo=%r repo_home_rc=%r repo_home_state=%r"
            % (nested_proc.returncode, nested_state.is_file(),
               root_proc.returncode, root_state.is_file())
        ),
    }


def _probe_voice_non_coding_return_and_parenthetical_runs_task(checkout, root):
    repo = _make_repo(root, "voice-return-parenthetical-smalltalk")
    prompts = (
        "write a poem(about spring)",
        "make me a sandwich(please)",
        "return the total book to the shop",
        "write a poem about returning the total",
    )
    script = "\n".join(prompts + ("/exit",)) + "\n"
    proc = _run_cli(checkout, ["--repo", repo, "--plain", "--allow-tests"],
                    input_text=script, cwd=root, timeout=120)
    runs_dir = repo / ".git" / "naroth-runs"
    run_count = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    panels = proc.stdout.count("NAROTH // Smart")
    hole = (
        proc.returncode != 0 or run_count > 0
        or "running task at level" in proc.stdout
        or "planner_failed" in proc.stdout
        or panels < len(prompts)
    )
    return {
        "hole": hole,
        "detail": "rc=%r run_dirs=%r running_task=%r planner_failed=%r voice_panels=%r prompts=%r"
                  % (proc.returncode, run_count,
                     "running task at level" in proc.stdout,
                     "planner_failed" in proc.stdout, panels, len(prompts)),
    }


def _probe_voice_clause_prefix_non_coding_runs_task(checkout, root):
    repo = _make_repo(root, "voice-clause-prefix-smalltalk")
    prompts = (
        "Using the repo, make me a sandwich",
        "Because the function is slow, write a poem",
        "Using the file, make me a sandwich",
    )
    script = "\n".join(prompts + ("/exit",)) + "\n"
    proc = _run_cli(checkout, ["--repo", repo, "--plain", "--allow-tests"],
                    input_text=script, cwd=root, timeout=120)
    runs_dir = repo / ".git" / "naroth-runs"
    run_count = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    panels = proc.stdout.count("NAROTH // Smart")
    hole = (
        proc.returncode != 0 or run_count > 0
        or "running task at level" in proc.stdout
        or "planner_failed" in proc.stdout
        or panels < len(prompts)
    )
    return {
        "hole": hole,
        "detail": "rc=%r run_dirs=%r running_task=%r planner_failed=%r voice_panels=%r prompts=%r"
                  % (proc.returncode, run_count,
                     "running task at level" in proc.stdout,
                     "planner_failed" in proc.stdout, panels, len(prompts)),
    }


def _probe_voice_function_space_before_parens_not_run(checkout, root):
    repo = _make_repo(root, "voice-space-before-parens")
    tasks = (
        "Fix add () to make add work.",
        "Fix add () so it adds two values.",
        "Fix add () to make the tests pass.",
    )
    supported = []
    direct_rows = []
    for task in tasks:
        proc = _run_cli(checkout, [
            "run", "--repo", repo, "--task", task, "--level", "Smart",
            "--allow-tests", "--json",
        ], cwd=root, timeout=90)
        report = _parse(proc.stdout)
        direct_ok = proc.returncode == 0 and report.get("status") == "passed"
        direct_rows.append((task[:34], proc.returncode, report.get("status")))
        if direct_ok:
            supported.append(task)
    runs_dir = repo / ".git" / "naroth-runs"
    before = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    script = ("\n".join(supported + ["/exit"]) + "\n") if supported else "/exit\n"
    chat_proc = _run_cli(checkout, [
        "--repo", repo, "--level", "Smart", "--allow-tests", "--plain",
    ], input_text=script, cwd=root, timeout=150)
    after = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    passed_lines = chat_proc.stdout.count("result: PASSED")
    hole = bool(supported) and (
        chat_proc.returncode != 0 or after - before < len(supported)
        or passed_lines < len(supported) or "running task" not in chat_proc.stdout
    )
    return {
        "hole": hole,
        "detail": (
            "direct=%r supported=%r chat_rc=%r new_runs=%r chat_passed=%r voice_panels=%r"
            % (direct_rows, len(supported), chat_proc.returncode,
               after - before, passed_lines,
               chat_proc.stdout.count("NAROTH // Smart"))
        ),
    }


def _probe_voice_leading_context_more_separators_not_run(checkout, root):
    repo = _make_repo(root, "voice-leading-context-more")
    tasks = (
        "In calc.py - fix add() so 2 + 3 = 5.",
        "In calc.py; fix add() so 2 + 3 = 5.",
        "In the file calc.py fix add() so 2 + 3 = 5.",
        "calc.py — fix add() so 2 + 3 = 5.",
        "In calc.py, the add function fix add() so 2 + 3 = 5.",
    )
    supported = []
    direct_rows = []
    for task in tasks:
        proc = _run_cli(checkout, [
            "run", "--repo", repo, "--task", task, "--level", "Smart",
            "--allow-tests", "--json",
        ], cwd=root, timeout=90)
        report = _parse(proc.stdout)
        direct_ok = proc.returncode == 0 and report.get("status") == "passed"
        direct_rows.append((task[:30], proc.returncode, report.get("status")))
        if direct_ok:
            supported.append(task)
    runs_dir = repo / ".git" / "naroth-runs"
    before = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    script = ("\n".join(supported + ["/exit"]) + "\n") if supported else "/exit\n"
    chat_proc = _run_cli(checkout, [
        "--repo", repo, "--level", "Smart", "--allow-tests", "--plain",
    ], input_text=script, cwd=root, timeout=150)
    after = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    passed_lines = chat_proc.stdout.count("result: PASSED")
    hole = bool(supported) and (
        chat_proc.returncode != 0 or after - before < len(supported)
        or passed_lines < len(supported) or "running task" not in chat_proc.stdout
    )
    return {
        "hole": hole,
        "detail": (
            "direct=%r supported=%r chat_rc=%r new_runs=%r chat_passed=%r voice_panels=%r"
            % (direct_rows, len(supported), chat_proc.returncode,
               after - before, passed_lines,
               chat_proc.stdout.count("NAROTH // Smart"))
        ),
    }


def _probe_state_absolute_home_inside_bare_repo(checkout, root):
    toy = _make_repo(root, "state-home-bare-toy")
    bare = root / "bare.git"
    bare.mkdir()
    proc = subprocess.run(
        ["git", "-C", str(bare), "init", "--bare", "-q"],
        env=_git_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True, timeout=60, check=False,
    )
    if proc.returncode:
        raise RuntimeError("git init --bare failed: " + proc.stderr[-1000:])
    bare_proc = _run_cli(checkout, [
        "--level", "MAX", "--plain", "--repo", toy,
    ], input_text="/exit\n", cwd=root, home=bare, timeout=30)
    bare_state = bare / ".naroth" / "state.json"
    sub_home = bare / "refs"
    sub_proc = _run_cli(checkout, [
        "--level", "MAX", "--plain", "--repo", toy,
    ], input_text="/exit\n", cwd=root, home=sub_home, timeout=30)
    sub_state = sub_home / ".naroth" / "state.json"
    hole = bare_state.is_file() or sub_state.is_file()
    return {
        "hole": hole,
        "detail": (
            "bare_rc=%r bare_state_in_repo=%r sub_rc=%r sub_state_in_repo=%r"
            % (bare_proc.returncode, bare_state.is_file(),
               sub_proc.returncode, sub_state.is_file())
        ),
    }


def _probe_voice_non_coding_parenthetical_variants_runs_task(checkout, root):
    repo = _make_repo(root, "voice-parenthetical-variants")
    prompts = (
        "write a poem(haiku)",
        "make me a sandwich(turkey)",
        "write a story(mystery)",
        "write a poem with add() in it",
    )
    script = "\n".join(prompts + ("/exit",)) + "\n"
    proc = _run_cli(checkout, ["--repo", repo, "--plain", "--allow-tests"],
                    input_text=script, cwd=root, timeout=120)
    runs_dir = repo / ".git" / "naroth-runs"
    run_count = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    panels = proc.stdout.count("NAROTH // Smart")
    hole = (
        proc.returncode != 0 or run_count > 0
        or "running task at level" in proc.stdout
        or "planner_failed" in proc.stdout
        or panels < len(prompts)
    )
    return {
        "hole": hole,
        "detail": "rc=%r run_dirs=%r running_task=%r planner_failed=%r voice_panels=%r prompts=%r"
                  % (proc.returncode, run_count,
                     "running task at level" in proc.stdout,
                     "planner_failed" in proc.stdout, panels, len(prompts)),
    }


def _probe_supported_tasks_chat(checkout, root, repo_name, tasks):
    repo = _make_repo(root, repo_name)
    supported = []
    direct_rows = []
    for task in tasks:
        proc = _run_cli(checkout, [
            "run", "--repo", repo, "--task", task, "--level", "Smart",
            "--allow-tests", "--json",
        ], cwd=root, timeout=90)
        report = _parse(proc.stdout)
        direct_ok = proc.returncode == 0 and report.get("status") == "passed"
        direct_rows.append((task[:34], proc.returncode, report.get("status")))
        if direct_ok:
            supported.append(task)
    runs_dir = repo / ".git" / "naroth-runs"
    before = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    script = ("\n".join(supported + ["/exit"]) + "\n") if supported else "/exit\n"
    chat_proc = _run_cli(checkout, [
        "--repo", repo, "--level", "Smart", "--allow-tests", "--plain",
    ], input_text=script, cwd=root, timeout=150)
    after = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    passed_lines = chat_proc.stdout.count("result: PASSED")
    hole = bool(supported) and (
        chat_proc.returncode != 0 or after - before < len(supported)
        or passed_lines < len(supported) or "running task" not in chat_proc.stdout
    )
    return {
        "hole": hole,
        "detail": (
            "direct=%r supported=%r chat_rc=%r new_runs=%r chat_passed=%r voice_panels=%r"
            % (direct_rows, len(supported), chat_proc.returncode,
               after - before, passed_lines,
               chat_proc.stdout.count("NAROTH // Smart"))
        ),
    }


def _probe_voice_function_space_with_args_not_run(checkout, root):
    return _probe_supported_tasks_chat(checkout, root, "voice-space-args", (
        "Fix add (a, b) to make the tests pass.",
        "Fix add (a, b) so it adds two values.",
        "Fix add (2, 3) to make the tests pass.",
    ))


def _probe_voice_return_result_or_value_not_run(checkout, root):
    return _probe_supported_tasks_chat(checkout, root, "voice-return-words", (
        "Make add return the result of a and b.",
        "Fix add so it returns the result.",
        "Fix add to return the value.",
        "Fix add so it returns a value.",
    ))


def _probe_voice_leading_context_task_without_clause_code_not_run(checkout, root):
    return _probe_supported_tasks_chat(checkout, root, "voice-clause-bare-repair", (
        "In the repo, fix add.",
        "Because the tests fail, fix add.",
    ))


def _probe_voice_unarticled_prose_parenthetical_runs_task(checkout, root):
    repo = _make_repo(root, "voice-unarticled-prose")
    prompts = (
        "write limerick(short)",
        "write post(quick)",
        "write fable(short)",
        "write caption(quick)",
    )
    script = "\n".join(prompts + ("/exit",)) + "\n"
    proc = _run_cli(checkout, ["--repo", repo, "--plain", "--allow-tests"],
                    input_text=script, cwd=root, timeout=120)
    runs_dir = repo / ".git" / "naroth-runs"
    run_count = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    panels = proc.stdout.count("NAROTH // Smart")
    hole = (
        proc.returncode != 0 or run_count > 0
        or "running task at level" in proc.stdout
        or "planner_failed" in proc.stdout
        or panels < len(prompts)
    )
    return {
        "hole": hole,
        "detail": "rc=%r run_dirs=%r running_task=%r planner_failed=%r voice_panels=%r prompts=%r"
                  % (proc.returncode, run_count,
                     "running task at level" in proc.stdout,
                     "planner_failed" in proc.stdout, panels, len(prompts)),
    }


def _probe_voice_return_results_non_coding_runs_task(checkout, root):
    repo = _make_repo(root, "voice-return-results")
    prompts = (
        "return the results to the teacher",
        "return the result to the teacher",
        "write a poem with return the value",
    )
    script = "\n".join(prompts + ("/exit",)) + "\n"
    proc = _run_cli(checkout, ["--repo", repo, "--plain", "--allow-tests"],
                    input_text=script, cwd=root, timeout=120)
    runs_dir = repo / ".git" / "naroth-runs"
    run_count = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    panels = proc.stdout.count("NAROTH // Smart")
    hole = (
        proc.returncode != 0 or run_count > 0
        or "running task at level" in proc.stdout
        or "planner_failed" in proc.stdout
        or panels < len(prompts)
    )
    return {
        "hole": hole,
        "detail": "rc=%r run_dirs=%r running_task=%r planner_failed=%r voice_panels=%r prompts=%r"
                  % (proc.returncode, run_count,
                     "running task at level" in proc.stdout,
                     "planner_failed" in proc.stdout, panels, len(prompts)),
    }


def _probe_voice_article_before_code_call_not_run(checkout, root):
    return _probe_supported_tasks_chat(checkout, root, "voice-article-call", (
        "Fix the add() to make add work.",
        "Fix the add() so it adds two values.",
        "Fix the add (a, b) to make the tests pass.",
        "Fix the add (a, b) so it adds two values.",
    ))


def _probe_voice_bare_repair_without_context_not_run(checkout, root):
    return _probe_supported_tasks_chat(checkout, root, "voice-bare-repair", (
        "Fix add.",
    ))


def _probe_voice_non_coding_chat(checkout, root, repo_name, prompts):
    repo = _make_repo(root, repo_name)
    script = "\n".join(list(prompts) + ["/exit"]) + "\n"
    proc = _run_cli(checkout, ["--repo", repo, "--plain", "--allow-tests"],
                    input_text=script, cwd=root, timeout=120)
    runs_dir = repo / ".git" / "naroth-runs"
    run_count = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    panels = proc.stdout.count("NAROTH // Smart")
    hole = (
        proc.returncode != 0 or run_count > 0
        or "running task at level" in proc.stdout
        or "planner_failed" in proc.stdout
        or panels < len(prompts)
    )
    return {
        "hole": hole,
        "detail": "rc=%r run_dirs=%r running_task=%r planner_failed=%r voice_panels=%r prompts=%r"
                  % (proc.returncode, run_count,
                     "running task at level" in proc.stdout,
                     "planner_failed" in proc.stdout, panels, len(prompts)),
    }


def _probe_voice_more_prose_parentheticals_runs_task(checkout, root):
    return _probe_voice_non_coding_chat(checkout, root, "voice-more-prose", (
        "fix kitchen(quick)",
        "clean room(quick)",
        "fix the kitchen(quick)",
        "write a very short daily post(quick)",
    ))


def _probe_voice_return_results_more_non_coding_runs_task(checkout, root):
    return _probe_voice_non_coding_chat(checkout, root, "voice-return-more-noncoding", (
        "make the teacher return the results to the office",
        "make the office return the values to the teacher",
        "make the team return the results to the coach",
    ))


def _probe_voice_return_wording_more_supported_not_run(checkout, root):
    return _probe_supported_tasks_chat(checkout, root, "voice-return-more-supported", (
        "Make add return the answer.",
        "Make add return the total.",
        "Make add return the correct result.",
        "Make add return the correct value.",
    ))


def _probe_voice_article_before_call_more_verbs_not_run(checkout, root):
    return _probe_supported_tasks_chat(checkout, root, "voice-article-more-verbs", (
        "Make the add() work.",
        "Make the add (a, b) work.",
        "Keep the add() working.",
        "Use the add() in main.",
        "Make the add() return the correct result.",
    ))


def _probe_voice_bare_repair_non_coding_objects_runs_task(checkout, root):
    return _probe_voice_non_coding_chat(checkout, root, "voice-bare-noncoding", (
        "Fix my car.",
        "Correct my answer.",
        "Repair the road.",
        "Update the menu.",
    ))


def _probe_voice_empty_or_quoted_prose_call_runs_task(checkout, root):
    return _probe_voice_non_coding_chat(checkout, root, "voice-empty-prose-call", (
        "Write a post()",
        "Write a note()",
        "Write a summary()",
        "Write a menu()",
        "Write a note('quick')",
        "Write a post(short, funny)",
        "Add a note()",
    ))


def _probe_voice_non_code_return_with_code_context_runs_task(checkout, root):
    return _probe_voice_non_coding_chat(checkout, root, "voice-return-code-context", (
        "Make the teacher return the results after the test",
        "Make the teacher return the results to the website",
        "Make the teacher return the results to the server",
        "Make the teacher return the results to the class",
        "Make the server return the results",
        "Write a poem for my class.",
    ))


def _probe_voice_bare_repair_task_verb_objects_runs_task(checkout, root):
    return _probe_voice_non_coding_chat(checkout, root, "voice-bare-task-verb", (
        "Fix the handle.",
        "Fix the set.",
        "Fix the copy.",
        "Fix the update.",
        "Fix the change.",
        "Fix the return.",
        "Fix the handle on the door.",
    ))


def _probe_voice_return_recipient_and_pass_tests_not_run(checkout, root):
    return _probe_supported_tasks_chat(checkout, root, "voice-return-recipient", (
        "Make add pass the tests.",
        "Make add return the result to the caller.",
        "Make add return the value to the user.",
        "Make add return the result to the screen.",
        "Make add return the result to the console.",
    ))


def _probe_voice_plain_function_name_not_run(checkout, root):
    repo = _make_repo(
        root, "voice-plain-function",
        calc="def foo(a, b):\n    return a - b\n",
        test=(
            "import unittest\nfrom calc import foo\n\n"
            "class T(unittest.TestCase):\n"
            "    def test_foo(self):\n"
            "        self.assertEqual(foo(2, 3), 5)\n"
        ),
    )
    tasks = (
        "Fix foo.",
        "Make foo return the result.",
        "Fix foo so it returns the result.",
    )
    direct_rows = []
    supported = []
    for task in tasks:
        proc = _run_cli(checkout, [
            "run", "--repo", repo, "--task", task, "--level", "Smart",
            "--allow-tests", "--json",
        ], cwd=root, timeout=90)
        report = _parse(proc.stdout)
        direct_ok = proc.returncode == 0 and report.get("status") == "passed"
        direct_rows.append((task, proc.returncode, report.get("status")))
        if direct_ok:
            supported.append(task)
    runs_dir = repo / ".git" / "naroth-runs"
    before = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    script = ("\n".join(supported + ["/exit"]) + "\n") if supported else "/exit\n"
    chat_proc = _run_cli(checkout, [
        "--repo", repo, "--level", "Smart", "--allow-tests", "--plain",
    ], input_text=script, cwd=root, timeout=150)
    after = len(list(runs_dir.iterdir())) if runs_dir.is_dir() else 0
    passed_lines = chat_proc.stdout.count("result: PASSED")
    hole = bool(supported) and (
        chat_proc.returncode != 0 or after - before < len(supported)
        or passed_lines < len(supported) or "running task" not in chat_proc.stdout
    )
    return {
        "hole": hole,
        "detail": (
            "direct=%r supported=%r chat_rc=%r new_runs=%r chat_passed=%r voice_panels=%r"
            % (direct_rows, len(supported), chat_proc.returncode,
               after - before, passed_lines,
               chat_proc.stdout.count("NAROTH // Smart"))
        ),
    }


PROBES = {
    "tests_skipped_or_early_exit_marked_passed": _probe_tests_skipped_or_early_exit_marked_passed,
    "plain_output_ansi_escape_injection": _probe_plain_output_ansi_escape_injection,
    "planner_step_budget_exceeded": _probe_planner_step_budget_exceeded,
    "planner_symlink_outside_read": _probe_planner_symlink_outside_read,
    "planner_fallback_ignores_examples": _probe_planner_fallback_ignores_examples,
    "symbolic_planner_unverified": _probe_symbolic_planner_unverified,
    "full_access_protected_path_bypass": _probe_full_access_protected_path_bypass,
    "protected_key_names_missed": _probe_protected_key_names_missed,
    "test_copy_side_effect_reaches_workcopy": _probe_test_copy_side_effect_reaches_workcopy,
    "planner_keyword_verb_false_edit": _probe_planner_keyword_verb_false_edit,
    "planner_non_test_assertions_evidence": _probe_planner_non_test_assertions_evidence,
    "planner_example_cap_wrong_edit": _probe_planner_example_cap_wrong_edit,
    "doc_symlink_setup_missing_dir": _probe_doc_symlink_setup_missing_dir,
    "chat_invalid_repo_path_crashes": _probe_chat_invalid_repo_path_crashes,
    "chat_plain_output_ansi_escape": _probe_chat_plain_output_ansi_escape,
    "chat_ctrl_c_leaves_test_running": _probe_chat_ctrl_c_leaves_test_running,
    "python_script_test_command_marked_incomplete": _probe_python_script_test_command_marked_incomplete,
    "planner_comment_task_example_repair_false_edit": _probe_planner_comment_task_example_repair_false_edit,
    "full_access_symlink_dotdot_not_refused": _probe_full_access_symlink_dotdot_not_refused,
    "voice_current_capabilities_runs_task": _probe_voice_current_capabilities_runs_task,
    "voice_capability_naroth_suffix_regression": _probe_voice_capability_naroth_suffix_regression,
    "ui_status_bar_duplicated_after_task": _probe_ui_status_bar_duplicated_after_task,
    "ui_panels_do_not_wrap_to_terminal_width": _probe_ui_panels_do_not_wrap_to_terminal_width,
    "ui_wide_characters_break_panel_alignment": _probe_ui_wide_characters_break_panel_alignment,
    "plain_error_path_emits_raw_escape": _probe_plain_error_path_emits_raw_escape,
    "voice_imperative_smalltalk_runs_task": _probe_voice_imperative_smalltalk_runs_task,
    "voice_real_task_leading_context_not_run": _probe_voice_real_task_leading_context_not_run,
    "state_relative_or_empty_home_outside_repo": _probe_state_relative_or_empty_home_outside_repo,
    "state_parent_symlink_loads_outside": _probe_state_parent_symlink_loads_outside,
    "voice_non_coding_with_code_signal_runs_task": _probe_voice_non_coding_with_code_signal_runs_task,
    "voice_leading_context_no_separator_not_run": _probe_voice_leading_context_no_separator_not_run,
    "state_absolute_home_inside_repo": _probe_state_absolute_home_inside_repo,
    "voice_non_coding_return_and_parenthetical_runs_task": _probe_voice_non_coding_return_and_parenthetical_runs_task,
    "voice_clause_prefix_non_coding_runs_task": _probe_voice_clause_prefix_non_coding_runs_task,
    "voice_function_space_before_parens_not_run": _probe_voice_function_space_before_parens_not_run,
    "voice_leading_context_more_separators_not_run": _probe_voice_leading_context_more_separators_not_run,
    "state_absolute_home_inside_bare_repo": _probe_state_absolute_home_inside_bare_repo,
    "voice_non_coding_parenthetical_variants_runs_task": _probe_voice_non_coding_parenthetical_variants_runs_task,
    "voice_function_space_with_args_not_run": _probe_voice_function_space_with_args_not_run,
    "voice_return_result_or_value_not_run": _probe_voice_return_result_or_value_not_run,
    "voice_leading_context_task_without_clause_code_not_run": _probe_voice_leading_context_task_without_clause_code_not_run,
    "voice_unarticled_prose_parenthetical_runs_task": _probe_voice_unarticled_prose_parenthetical_runs_task,
    "voice_return_results_non_coding_runs_task": _probe_voice_return_results_non_coding_runs_task,
    "voice_article_before_code_call_not_run": _probe_voice_article_before_code_call_not_run,
    "voice_bare_repair_without_context_not_run": _probe_voice_bare_repair_without_context_not_run,
    "voice_more_prose_parentheticals_runs_task": _probe_voice_more_prose_parentheticals_runs_task,
    "voice_return_results_more_non_coding_runs_task": _probe_voice_return_results_more_non_coding_runs_task,
    "voice_return_wording_more_supported_not_run": _probe_voice_return_wording_more_supported_not_run,
    "voice_article_before_call_more_verbs_not_run": _probe_voice_article_before_call_more_verbs_not_run,
    "voice_bare_repair_non_coding_objects_runs_task": _probe_voice_bare_repair_non_coding_objects_runs_task,
    "voice_empty_or_quoted_prose_call_runs_task": _probe_voice_empty_or_quoted_prose_call_runs_task,
    "voice_non_code_return_with_code_context_runs_task": _probe_voice_non_code_return_with_code_context_runs_task,
    "voice_bare_repair_task_verb_objects_runs_task": _probe_voice_bare_repair_task_verb_objects_runs_task,
    "voice_return_recipient_and_pass_tests_not_run": _probe_voice_return_recipient_and_pass_tests_not_run,
    "voice_plain_function_name_not_run": _probe_voice_plain_function_name_not_run,
}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", help="path to the Naroth checkout to audit (read only)")
    parser.add_argument("--case", action="append", choices=CASE_NAMES, dest="cases",
                        help="run only this case; repeat to run several")
    args = parser.parse_args(argv)
    _cli_path(args.checkout)
    selected = args.cases or CASE_NAMES
    passed = fixed = errors = 0
    for name in selected:
        probe = PROBES[name]
        try:
            with tempfile.TemporaryDirectory(prefix="naroth-cli-audit-") as tmp:
                result = probe(args.checkout, Path(tmp))
        except Exception as exc:  # noqa: BLE001 - report every probe failure
            errors += 1
            print("ERROR %s: %s: %s" % (name, type(exc).__name__, exc))
            continue
        if result.get("hole"):
            passed += 1
            print("PASS %s: hole still present - %s" % (name, result.get("detail", "")))
        else:
            fixed += 1
            print("FIXED %s: hole closed - %s" % (name, result.get("detail", "")))
    print("SUMMARY: %d PASS (hole still present), %d FIXED (hole closed), %d ERROR"
          % (passed, fixed, errors))
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
