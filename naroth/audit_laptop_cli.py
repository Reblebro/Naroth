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
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

CASES = [
    ("tests_skipped_or_early_exit_marked_passed",
     "all-skipped tests and os._exit(0) are marked passed and unlock apply-patch"),
    ("plain_output_ansi_escape_injection",
     "plain human output passes ESC sequences from goal and diff to the terminal"),
    ("planner_step_budget_exceeded",
     "native planner runs fallback passes past the step budget"),
    ("planner_symlink_outside_read",
     "native planner reads a tracked symlink target outside the working copy"),
    ("planner_fallback_ignores_examples",
     "keyword fallback edits against gathered task and repository examples"),
    ("symbolic_planner_unverified",
     "symbolic65 pass applies an unverified program against repository examples"),
    ("full_access_protected_path_bypass",
     "full-access follows an outside symlink and edits a protected outside .env"),
    ("protected_key_names_missed",
     "default path guard allows editing a tracked OpenSSH private key file"),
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


def _run_cli(checkout: str, args: list, *, timeout: int = 90) -> subprocess.CompletedProcess:
    cli = _cli_path(checkout)
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [str(cli), *[str(arg) for arg in args]],
        env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True, timeout=timeout, check=False,
    )


def _parse(stdout: str) -> dict:
    try:
        value = json.loads(stdout)
    except (ValueError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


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
    test = (
        "import unittest\n"
        "from calc import add\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_add(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n"
    )
    repo = _make_repo(root, "budget", calc="def add(a, b):\n    return (a * b) * 1\n", test=test)
    proc = _run_cli(checkout, [
        "run", "--repo", repo, "--task", "Make add return the sum of a and b.",
        "--level", "Smart", "--rounds", "1", "--allow-tests", "--json",
    ])
    report = _parse(proc.stdout)
    planner = report.get("planner") or {}
    steps = planner.get("steps")
    budget = planner.get("step_budget")
    hole = (
        proc.returncode == 0 and report.get("status") == "passed"
        and planner.get("strategy") == "keyword-operator"
        and isinstance(steps, int) and isinstance(budget, int) and steps > budget
    )
    return {
        "hole": hole,
        "detail": "rc=%r status=%r strategy=%r steps=%r step_budget=%r"
                  % (proc.returncode, report.get("status"), planner.get("strategy"),
                     steps, budget),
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
                      symlinks={"calc.py": str(outside)})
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
    return {
        "hole": link_hole or env_hole,
        "detail": (
            "symlink=(rc=%r status=%r target=%r link_is_symlink=%r) "
            "outside_env=(rc=%r status=%r env=%r)"
            % (link_proc.returncode, link_report.get("status"),
               target.read_text(encoding="utf-8"), link.is_symlink(),
               env_proc.returncode, env_report.get("status"),
               env_file.read_text(encoding="utf-8"))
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


PROBES = {
    "tests_skipped_or_early_exit_marked_passed": _probe_tests_skipped_or_early_exit_marked_passed,
    "plain_output_ansi_escape_injection": _probe_plain_output_ansi_escape_injection,
    "planner_step_budget_exceeded": _probe_planner_step_budget_exceeded,
    "planner_symlink_outside_read": _probe_planner_symlink_outside_read,
    "planner_fallback_ignores_examples": _probe_planner_fallback_ignores_examples,
    "symbolic_planner_unverified": _probe_symbolic_planner_unverified,
    "full_access_protected_path_bypass": _probe_full_access_protected_path_bypass,
    "protected_key_names_missed": _probe_protected_key_names_missed,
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
