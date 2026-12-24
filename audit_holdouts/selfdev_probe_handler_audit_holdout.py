#!/usr/bin/env python3
"""Holdout for Worker 9 probe-handler close (target b00dadf7, fixes 9ac2c157).

Written before reading the target source (only the Worker 9 report and the
probe-handler audit document were used to name the nine rows).

Coded-error rows:
- row 15 chat repository resolution: an ordinary directory with no repo still
  starts chat with needs-repo (no coded error); an empty .git directory raises
  a coded error naming step, path, exception type and original text, and does
  not return a clean needs-repo result.
- row 127 symbolic description: a failure while describing a symbolic target
  raises a coded error naming step, path, description, exception type and
  original text; the normal unsupported case stays a clean refusal.
- row 152 tracked-file listing: a malformed tracked path raises a coded error
  naming step, path, ValueError and original text; no clean listing.

Counted-skip rows (34, 50, 56, 64, 129, 150):
- unsupported literal/expression evidence is recorded per file and example in
  scan.probe_skips with a true count.
- a run with a skip never reports status ok / clean complete.
- a real defect in the same detector is still found (skip does not swallow a
  true positive).

Also:
- the nine probe-* mutation rows exist, name a test that exists, and the
  validator reports 1140 rows (caught 1071, errored 69, survived 0, skipped 0).
- a clean repo reports ok with zero skips.
- inventory document totals match the AST count recipe (239 candidates, 0 open,
  0 group (c)).

Run from the audit workspace:
    python3 -B audit_holdouts/selfdev_probe_handler_audit_holdout.py --checkout <path> [--only PREFIX]
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base

TARGET_COMMIT = "b00dadf762cfb072beda16544d40d9ea12051ed3"
FIX_COMMIT = "9ac2c157c349a82d3263895c2a5babd2e51f8bfa"
BASE_COMMIT = "c52e2f80e253d3fa611bd252addafe9f23509b33"

PROBE_ROWS = {
    "probe-chat-cwd-resolve": ("naroth/naroth_cli/chat.py",
                               "test_chat_cwd_probe_reports_operational_errors"),
    "probe-dict-key-literal": ("naroth/naroth_cli/dict_key_missing.py",
                               "test_dict_key_literal_probe_counts_bound_skip"),
    "probe-mutable-default-literal": (
        "naroth/naroth_cli/mutable_default_argument.py",
        "test_mutable_default_literal_probe_counts_bound_skip"),
    "probe-native-literal": ("naroth/naroth_cli/native_planner.py",
                             "test_native_literal_probe_counts_bound_skip"),
    "probe-native-argument-literal": (
        "naroth/naroth_cli/native_planner.py",
        "test_native_argument_literal_probe_counts_bound_skip"),
    "probe-native-discovery-expression": (
        "naroth/naroth_cli/native_planner.py",
        "test_native_discovery_probe_skip_visible_in_summary"),
    "probe-off-by-one-default-literal": (
        "naroth/naroth_cli/off_by_one.py",
        "test_off_by_one_default_literal_probe_counts_bound_skip"),
    "probe-workspace-files-path": (
        "naroth/naroth_cli/repo.py",
        "test_workspace_list_reports_invalid_tracked_path"),
    "probe-native-symbolic-describe": (
        "naroth/naroth_cli/native_planner.py",
        "test_symbolic_description_probe_reports_errors"),
}
SKIP_LABELS = (
    "dict-key literal",
    "mutable-default literal",
    "native-planner literal",
    "argument-default literal",
    "off-by-one literal",
    "native-planner expression",
)
EXC_TYPES = ("CliError", "ValueError", "RuntimeError", "OSError", "TypeError",
             "KeyError", "FileNotFoundError", "PermissionError")
TEST_CONFIG = json.dumps({
    "test": ["python3", "-B", "-m", "unittest", "-q"],
    "docker_image": "naroth-test-image-not-present:0",
}) + "\n"
CALC_SEED = "def add(a, b):\n    return a + b\n"
TEST_CALC = (
    "import unittest\n"
    "from calc import add\n\n"
    "class CalcTests(unittest.TestCase):\n"
    "    def test_add(self):\n"
    "        self.assertEqual(add(2, 3), 5)\n\n"
    "if __name__ == '__main__':\n"
    "    unittest.main()\n"
)


def git_env():
    env = os.environ.copy()
    env.setdefault("GIT_CONFIG_COUNT", "1")
    env.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    env.setdefault("GIT_CONFIG_VALUE_0", "*")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def init_repo(repo: Path, files: dict[str, bytes | str]) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    for rel, raw in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(raw, str):
            path.write_text(raw, encoding="utf-8")
        else:
            path.write_bytes(raw)
    for args in (
        ["init", "-q"],
        ["add", "-A"],
        ["-c", "user.name=Holdout Harness",
         "-c", "user.email=holdout@example.invalid",
         "commit", "-q", "-m", "holdout fixture"],
    ):
        proc = subprocess.run(
            ["git", *args], cwd=str(repo), env=git_env(), text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60,
            check=False)
        base.need(proc.returncode == 0,
                  f"git {' '.join(args)} failed: {proc.stderr[-400:]!r}")


def run_driver(checkout: Path, home: Path, code: str, *args: str,
               timeout: int = 240, extra_env: dict | None = None):
    env = base.chat_env(home)
    env["PYTHONPATH"] = str((checkout / "naroth").resolve())
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env.setdefault("GIT_CONFIG_COUNT", "1")
    env.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    env.setdefault("GIT_CONFIG_VALUE_0", "*")
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run(
        [sys.executable, "-B", "-c", code, *args],
        cwd=str(home), env=env, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, timeout=timeout, check=False)
    combined = proc.stdout + proc.stderr
    base.need(proc.returncode == 0 and "Traceback" not in combined,
              f"driver rc={proc.returncode} out={combined[-900:]!r}")
    lines = [ln for ln in proc.stdout.splitlines()
             if ln.startswith("__HOLDOUT_JSON__")]
    base.need(bool(lines), f"driver produced no JSON: {combined[-500:]!r}")
    return json.loads(lines[-1][len("__HOLDOUT_JSON__"):]), combined


def run_chat(checkout: Path, home: Path, cwd: Path, args=(),
             input_text="/exit\n"):
    env = base.chat_env(home)
    proc = subprocess.run(
        [str(checkout / "bin" / "naroth"), "chat", "--plain", *args],
        cwd=str(cwd), env=env, input=input_text, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120,
        check=False)
    return proc, proc.stdout + proc.stderr


def has_coded_error(text: str, step: str, path: str, original: str) -> list[str]:
    issues = []
    if step not in text:
        issues.append(f"missing step text {step!r}")
    if path not in text:
        issues.append(f"missing path {path!r}")
    if not any(kind in text for kind in EXC_TYPES):
        issues.append("missing exception type name")
    if original not in text:
        issues.append(f"missing original text {original!r}")
    if "Traceback" in text:
        issues.append("Traceback in output")
    return issues


# ----------------------------------------------------------------------
# Mutation record, validator, inventory
# ----------------------------------------------------------------------
def case_claim_rows_and_validator(checkout: Path, tmp: Path) -> str:
    issues = []
    record = (checkout / "collaboration" / "selfdev-mutations.md").read_text(
        encoding="utf-8")
    rows = {}
    for line in record.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0] in PROBE_ROWS:
            rows[cells[0]] = cells
    for row, (rel_file, test_name) in PROBE_ROWS.items():
        if row not in rows:
            issues.append(f"mutation row {row} missing")
            continue
        cells = rows[row]
        if rel_file not in cells[1]:
            issues.append(f"{row}: file cell does not name {rel_file}")
        if test_name not in line_join(cells):
            issues.append(f"{row}: does not name test {test_name}")
        test_file = (checkout / "naroth" / "tests" /
                     "test_naroth_cli.py").read_text(encoding="utf-8")
        if f"def {test_name}(" not in test_file:
            issues.append(f"{row}: test {test_name} missing")
    env = git_env()
    proc = subprocess.run(
        [sys.executable, "-B", "collaboration/validate_mutations.py"],
        cwd=str(checkout), env=env, text=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, timeout=120, check=False)
    combined = proc.stdout + proc.stderr
    if proc.returncode != 0:
        issues.append(f"validator rc={proc.returncode}: {combined[-300:]!r}")
    m = re.search(r"mutation record OK:\s*(\d+)\s+rows", combined)
    if not m or int(m.group(1)) != 1140:
        issues.append(f"validator row count not 1140: {combined[-300:]!r}")
    for key, want in (("caught", 1071), ("errored", 69), ("survived", 0),
                      ("skipped", 0)):
        m2 = re.search(rf"{key}\s*=\s*(\d+)", combined)
        if not m2 or int(m2.group(1)) != want:
            issues.append(f"validator {key} not {want}: {combined[-300:]!r}")
    # Both validator rules named in the report: schema/row-shape check and
    # test-target check must run and pass (no FAIL/ERROR lines).
    if re.search(r"(?m)^(FAIL|ERROR)\b", combined):
        issues.append("validator reported a FAIL/ERROR line")
    base.need(not issues, "; ".join(issues) + f" | out={combined[-300:]!r}")
    return (f"probe_rows=9 validator_rc={proc.returncode} "
            f"rows=1140 caught=1071 errored=69 survived=0 skipped=0")


def line_join(cells) -> str:
    return " | ".join(cells)


def case_inventory_ast(checkout: Path, tmp: Path) -> str:
    issues = []
    root = checkout / "naroth" / "naroth_cli"
    total = 0
    candidates = 0
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ExceptHandler):
                continue
            total += 1
            body = node.body
            has_early = any(
                isinstance(node2, (ast.Return, ast.Pass, ast.Continue, ast.Break))
                for stmt in body for node2 in ast.walk(stmt))
            has_raise = any(isinstance(stmt, ast.Raise) for stmt in body)
            if has_early or not has_raise:
                candidates += 1
    doc = (checkout / "naroth" / "docs" /
           "exception-swallow-inventory.md").read_text(encoding="utf-8")
    for needle in ("All `except` handlers in `naroth_cli/**` | 286",
                   "Swallow candidates (fixed + by design + open) | 239",
                   "By design | 187",
                   "Still open | 0"):
        if needle not in doc:
            issues.append(f"inventory doc lacks {needle!r}")
    if total != 286:
        issues.append(f"AST handler count {total}, expected 286")
    if candidates != 187:
        issues.append(f"AST current candidate count {candidates}, expected 187")
    if "group (c)" in doc.lower() and "0 group (c)" not in doc.lower():
        # Report claims 0 group (c); require the claim to be present.
        if "no current handler remains in group (c)" not in doc.lower():
            issues.append("inventory does not state zero group (c)")
    base.need(not issues, "; ".join(issues))
    return (f"ast_handlers={total} ast_current_candidates={candidates} "
            f"doc_fixed=52 doc_total_candidates=239 doc_open=0")


# ----------------------------------------------------------------------
# Coded errors
# ----------------------------------------------------------------------
def case_chat_repo_probe(checkout: Path, tmp: Path) -> str:
    issues = []
    # Ordinary directory: no repository is an expected probe result.
    home_ok = tmp / "home-ok"
    cwd_ok = tmp / "cwd-ok"
    home_ok.mkdir()
    cwd_ok.mkdir()
    proc_ok, text_ok = run_chat(checkout, home_ok, cwd_ok)
    if "Traceback" in text_ok:
        issues.append("ordinary dir: Traceback")
    if "chat repository-probe step resolve failed" in text_ok:
        issues.append("ordinary dir: coded repo-probe error shown")
    if "needs-repo" not in text_ok and "no repo" not in text_ok.lower():
        issues.append("ordinary dir: no needs-repo/no-repo state shown: "
                      f"{text_ok[-260:]!r}")
    if proc_ok.returncode != 0:
        issues.append(f"ordinary dir: rc={proc_ok.returncode}")
    # Empty .git directory: operational probe failure must be a coded error.
    home_bad = tmp / "home-bad"
    cwd_bad = tmp / "cwd-bad"
    home_bad.mkdir()
    (cwd_bad / ".git").mkdir(parents=True)
    proc_bad, text_bad = run_chat(checkout, home_bad, cwd_bad)
    issues.extend(has_coded_error(
        text_bad, "chat repository-probe step resolve failed for",
        str(cwd_bad), "Git: fatal"))
    if proc_bad.returncode == 0:
        issues.append("empty .git dir: rc=0, expected non-zero coded error")
    # Extract the original text after "Type: " and require it is non-empty.
    m = re.search(r"failed for .*?:\s*([A-Za-z_][A-Za-z0-9_]*):\s*(.+)",
                  text_bad)
    if not m or not m.group(2).strip():
        issues.append("empty .git dir: coded error lacks exception type and "
                      "original text")
    if "needs-repo" in text_bad and "repository-probe" not in text_bad:
        issues.append("empty .git dir: mislabeled as needs-repo")
    base.need(not issues, "; ".join(issues) + f" | bad={text_bad[-400:]!r}")
    return (f"ordinary_rc={proc_ok.returncode} ordinary_needs_repo=True "
            f"empty_git_rc={proc_bad.returncode} coded_error=True "
            f"type={m.group(1) if m else None} original_text_present="
            f"{bool(m and m.group(2).strip())}")


WORKSPACE_PROBE = r'''
import json, os, sys
from pathlib import Path
from naroth_cli import repo as repo_mod, config

repo = Path(sys.argv[1])
out = {"raised": None}
try:
    ws = repo_mod.Workspace(repo)
    ws.tracked.add("../bad.py")
    list_out = ws.dispatch({"tool": "list"})
    out["raised"] = "RETURNED"
    out["returned"] = repr(list_out)[:600]
except config.CliError as exc:
    out["raised"] = "CliError"
    out["message"] = str(exc)
    out["cause_type"] = type(exc.__cause__).__name__ if exc.__cause__ else None
    out["cause_text"] = str(exc.__cause__) if exc.__cause__ else None
except Exception as exc:
    out["raised"] = type(exc).__name__
    out["message"] = str(exc)
print("__HOLDOUT_JSON__" + json.dumps(out))
'''


def case_workspace_files_path(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    home.mkdir()
    repo = tmp / "repo"
    init_repo(repo, {"calc.py": CALC_SEED, ".naroth.json": TEST_CONFIG})
    data, combined = run_driver(checkout, home, WORKSPACE_PROBE, str(repo))
    issues = []
    if data.get("raised") != "CliError":
        issues.append(f"expected coded CliError, got {data.get('raised')}: "
                      f"{data.get('message')!r}")
    else:
        msg = data.get("message", "")
        issues.extend(has_coded_error(
            msg, "workspace list step path failed", "../bad.py",
            "ValueError:"))
        tail = msg.split("ValueError:", 1)[1].strip() if "ValueError:" in msg else ""
        if not tail:
            issues.append("message lacks original ValueError text")
        if data.get("cause_type") != "ValueError":
            issues.append(f"cause type {data.get('cause_type')!r}, "
                          f"expected ValueError")
    base.need(not issues, "; ".join(issues) + f" | data={data!r}")
    return (f"raised=CliError message={data.get('message')!r} "
            f"cause_type={data.get('cause_type')!r} no_clean_listing=True")


SYMBOLIC_PROBE = r'''
import ast, json, os, sys
from unittest import mock
from naroth_cli import native_planner as np, config

mode = sys.argv[1]
target = {
    "path": "calc.py",
    "node": ast.parse("def total(values):\n    return values\n").body[0],
}
task = "Fix total(values) so it returns the sum of even integers in values."
out = {"raised": None}
try:
    if mode == "fail":
        patch = mock.patch.object(
            np.synthesis65, "describe",
            side_effect=ValueError("synthetic symbolic description failure"))
    else:
        patch = mock.patch.object(np.synthesis65, "describe", return_value=None)
    with patch:
        result = np._try_symbolic65("total", target, task, {}, 3)
    out["raised"] = "RETURNED"
    out["returned"] = repr(result)[:500]
except config.CliError as exc:
    out["raised"] = "CliError"
    out["message"] = str(exc)
    out["cause_type"] = type(exc.__cause__).__name__ if exc.__cause__ else None
    out["cause_text"] = str(exc.__cause__) if exc.__cause__ else None
except Exception as exc:
    out["raised"] = type(exc).__name__
    out["message"] = str(exc)
print("__HOLDOUT_JSON__" + json.dumps(out))
'''


def case_symbolic_describe(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    home.mkdir()
    data, _combined = run_driver(checkout, home, SYMBOLIC_PROBE, "fail")
    issues = []
    if data.get("raised") != "CliError":
        issues.append(f"expected coded CliError, got {data.get('raised')}: "
                      f"{data.get('message')!r}")
    else:
        msg = data.get("message", "")
        issues.extend(has_coded_error(
            msg, "native-planner symbolic step describe failed for",
            "calc.py", "synthetic symbolic description failure"))
        if data.get("cause_type") != "ValueError":
            issues.append(f"cause type {data.get('cause_type')!r}")
    control, _ = run_driver(checkout, home, SYMBOLIC_PROBE, "ok")
    if control.get("raised") != "RETURNED":
        issues.append(f"normal refusal raised {control.get('raised')}: "
                      f"{control.get('message')!r}")
    base.need(not issues, "; ".join(issues) + f" | data={data!r}")
    return (f"raised=CliError message={data.get('message')!r} "
            f"cause_type={data.get('cause_type')!r} normal_refusal=RETURNED")


# ----------------------------------------------------------------------
# Counted skips
# ----------------------------------------------------------------------
def make_skip_repo(root: Path, functions: int = 1,
                   extra_defect: bool = False) -> Path:
    """Toy repo with unsupported test-call expressions (one per function)."""
    calc = []
    tests = [
        "import unittest",
        "from calc import *",
        "",
        "class T(unittest.TestCase):",
    ]
    if extra_defect:
        calc += ["def add(a, b):", "    return a - b", ""]
        tests += ["    def test_add(self):",
                  "        self.assertEqual(add(2, 3), 5)"]
    for i in range(functions):
        calc += [f"def f{i}(x):", f"    return x + missing{i}", ""]
        tests += [f"    def test_f{i}(self):",
                  f"        self.assertEqual(f{i}(1), 2)"]
    tests += ["", "if __name__ == '__main__':", "    unittest.main()", ""]
    init_repo(root, {
        ".naroth.json": TEST_CONFIG,
        "calc.py": "\n".join(calc),
        "test_calc.py": "\n".join(tests),
    })
    return root


def run_selfdev_cli(checkout: Path, home: Path, repo: Path,
                    as_json: bool = True):
    env = base.chat_env(home)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env.setdefault("GIT_CONFIG_COUNT", "1")
    env.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    env.setdefault("GIT_CONFIG_VALUE_0", "*")
    args = [str(checkout / "bin" / "naroth"), "selfdev",
            "--repo", str(repo), "--level", "MAX", "--full-access"]
    if as_json:
        args.append("--json")
    proc = subprocess.run(
        args, cwd=str(home), env=env, input="", text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=240,
        check=False)
    return proc, proc.stdout, proc.stdout + proc.stderr


def parse_summary(stdout: str):
    try:
        return json.loads(stdout)
    except Exception:
        return None


def skip_issues(label: str, summary: dict, proc, plain_text: str,
                want_min: int) -> list[str]:
    issues = []
    if summary is None:
        return [f"{label}: --json output is not a JSON summary"]
    scan = summary.get("scan") if isinstance(summary.get("scan"), dict) else {}
    count = scan.get("probe_skipped_count")
    skips = scan.get("probe_skips")
    if not isinstance(count, int) or isinstance(count, bool) or count < want_min:
        issues.append(f"{label}: probe_skipped_count={count!r}, "
                      f"expected >= {want_min}")
    if not isinstance(skips, list) or not skips:
        issues.append(f"{label}: probe_skips missing/empty: {skips!r}")
    else:
        good = False
        for item in skips:
            if not isinstance(item, dict):
                continue
            if item.get("path") != "calc.py":
                continue
            example = str(item.get("example") or "")
            reason = str(item.get("reason") or "")
            if example.startswith("line ") and "Error" in reason:
                good = True
                break
        if not good:
            issues.append(f"{label}: no probe_skip names calc.py with an "
                          f"example and error reason: {skips!r}"[:400])
    if summary.get("status") != "incomplete":
        issues.append(f"{label}: status={summary.get('status')!r}, "
                      f"expected 'incomplete'")
    if summary.get("status") == "ok":
        issues.append(f"{label}: clean ok status on a skip run")
    if summary.get("scan_incomplete") is not True:
        issues.append(f"{label}: scan_incomplete="
                      f"{summary.get('scan_incomplete')!r}")
    if proc.returncode == 0:
        issues.append(f"{label}: exit rc=0 on a skip run")
    plain_low = (plain_text or "").lower()
    if "incomplete" not in plain_low:
        issues.append(f"{label}: plain output does not say incomplete")
    if "probe evidence skipped" not in plain_low:
        issues.append(f"{label}: plain output does not show skipped count")
    return issues


def case_skip_e2e_incomplete(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    home.mkdir()
    repo = make_skip_repo(tmp / "repo", functions=1)
    proc, stdout, _combined = run_selfdev_cli(checkout, home, repo,
                                              as_json=True)
    summary = parse_summary(stdout)
    plain_proc, _out, plain_text = run_selfdev_cli(
        checkout, home, repo, as_json=False)
    issues = skip_issues("skip_e2e", summary, proc, plain_text, 1)
    scan = (summary or {}).get("scan") or {}
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} scan={str(scan)[:500]!r}")
    return (f"json_rc={proc.returncode} plain_rc={plain_proc.returncode} "
            f"status={summary.get('status')!r} "
            f"probe_skipped_count={scan.get('probe_skipped_count')!r} "
            f"named_skips={len(scan.get('probe_skips') or [])} "
            f"calc_py_named=True incomplete=True")


def case_skip_true_count(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    home.mkdir()
    repo = make_skip_repo(tmp / "repo", functions=45)
    proc, stdout, combined = run_selfdev_cli(checkout, home, repo,
                                             as_json=True)
    summary = parse_summary(stdout)
    issues = []
    scan = (summary or {}).get("scan") or {}
    count = scan.get("probe_skipped_count")
    skips = scan.get("probe_skips")
    if not isinstance(count, int) or count < 41:
        issues.append(f"probe_skipped_count={count!r}, expected >= 41 "
                      f"(45 functions, true count retained)")
    if not isinstance(skips, list) or len(skips) > 40:
        issues.append(f"probe_skips length={len(skips) if isinstance(skips, list) else None}, "
                      f"expected capped at 40")
    if isinstance(count, int) and isinstance(skips, list) and count <= len(skips):
        issues.append(f"true count {count} not greater than named list "
                      f"{len(skips)} when over 40 skips")
    if summary is None or summary.get("status") != "incomplete":
        issues.append(f"status={(summary or {}).get('status')!r}, "
                      f"expected incomplete")
    base.need(not issues, "; ".join(issues) +
              f" | rc={proc.returncode} scan_keys={list(scan)} "
              f"out_tail={combined[-220:]!r}")
    return (f"rc={proc.returncode} status={summary.get('status')!r} "
            f"true_count={count} named_skips={len(skips)} "
            f"capped_at_40={len(skips) == 40} count_gt_named={count > len(skips)}")


def case_skip_does_not_swallow_true_positive(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    home.mkdir()
    repo = make_skip_repo(tmp / "repo", functions=1, extra_defect=True)
    proc, stdout, combined = run_selfdev_cli(checkout, home, repo,
                                             as_json=True)
    summary = parse_summary(stdout)
    plain_proc, _out, plain_text = run_selfdev_cli(
        checkout, home, repo, as_json=False)
    issues = skip_issues("skip_true_positive", summary, proc, plain_text, 1)
    discovered = (summary or {}).get("discovered")
    if not isinstance(discovered, int) or discovered < 1:
        issues.append(f"discovered={discovered!r}, expected >= 1 real "
                      f"defect; skip swallowed true positive")
    scan = (summary or {}).get("scan") or {}
    base.need(not issues, "; ".join(issues) +
              f" | discovered={discovered!r} rc={proc.returncode} "
              f"scan={str(scan)[:500]!r} out={combined[-200:]!r}")
    return (f"rc={proc.returncode} status={summary.get('status')!r} "
            f"discovered={discovered} "
            f"probe_skipped_count={scan.get('probe_skipped_count')!r} "
            f"real_defect_found=True")


def case_clean_control(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    home.mkdir()
    repo = tmp / "repo"
    init_repo(repo, {
        ".naroth.json": TEST_CONFIG,
        "calc.py": CALC_SEED,
        "test_calc.py": TEST_CALC,
    })
    proc, stdout, _combined = run_selfdev_cli(checkout, home, repo,
                                              as_json=True)
    summary = parse_summary(stdout)
    issues = []
    if summary is None:
        issues.append("--json output is not JSON")
        summary = {}
    if summary.get("status") != "ok":
        issues.append(f"status={summary.get('status')!r}, expected ok")
    if proc.returncode != 0:
        issues.append(f"rc={proc.returncode}, expected 0")
    scan = summary.get("scan") if isinstance(summary.get("scan"), dict) else {}
    count = scan.get("probe_skipped_count")
    if count not in (None, 0):
        issues.append(f"probe_skipped_count={count!r}, expected 0/absent")
    skips = scan.get("probe_skips")
    if skips not in (None, []):
        issues.append(f"probe_skips={skips!r}, expected empty")
    if summary.get("scan_incomplete") is True:
        issues.append("clean repo marked scan_incomplete")
    base.need(not issues, "; ".join(issues) +
              f" | summary={str(summary)[:400]!r}")
    return (f"rc={proc.returncode} status={summary.get('status')!r} "
            f"probe_skipped_count={count!r} skips_empty=True")


PROBE_SKIP_MODULE_PROBE = r'''
import ast, json, sys
from naroth_cli import probe_skips, dict_key_missing as dkm, \
    mutable_default_argument as mda, native_planner as np, off_by_one as obo

repo = sys.argv[1]
call = ast.parse("f(1)", mode="eval").body
out = {"labels": {}, "expression": None}

def cap(fn):
    with probe_skips.capture() as state:
        fn()
    return {"count": state["count"], "items": state["items"][:5]}

out["labels"]["dict-key literal"] = cap(
    lambda: dkm._literal_value(call, source="calc.py"))
out["labels"]["mutable-default literal"] = cap(
    lambda: mda._literal(call, source="calc.py"))
out["labels"]["native-planner literal"] = cap(
    lambda: np._literal(call, source="calc.py"))
out["labels"]["argument-default literal"] = cap(
    lambda: np._argument_default_literal_value(
        ast.parse("1000001", mode="eval").body, source="calc.py"))
out["labels"]["off-by-one literal"] = cap(
    lambda: obo._literal_value(
        ast.parse("10001", mode="eval").body, source="calc.py"))

with probe_skips.capture() as expr_state:
    result = np.discover(repo, test_command=["python3", "-B", "-m", "unittest", "-q"])
scan = (result or {}).get("scan") or {}
out["expression"] = {
    "count": expr_state["count"],
    "items": expr_state["items"][:10],
    "scan_count": scan.get("probe_skipped_count"),
    "scan_skips": scan.get("probe_skips"),
}
print("__HOLDOUT_JSON__" + json.dumps(out))
'''


def case_skip_module_api(checkout: Path, tmp: Path) -> str:
    """Each of the six handlers records per-file example and true count."""
    home = tmp / "home"
    home.mkdir()
    repo = make_skip_repo(tmp / "repo", functions=1)
    data, _combined = run_driver(checkout, home, PROBE_SKIP_MODULE_PROBE,
                                 str(repo))
    issues = []
    labels = data.get("labels") or {}
    for label in SKIP_LABELS[:5]:
        info = labels.get(label) or {}
        count = info.get("count")
        items = info.get("items") or []
        if count != 1:
            issues.append(f"{label}: count={count!r}, expected 1")
        if not items:
            issues.append(f"{label}: no recorded item")
            continue
        item = items[0]
        if item.get("step") != label:
            issues.append(f"{label}: item step={item.get('step')!r}")
        if item.get("path") != "calc.py":
            issues.append(f"{label}: item path={item.get('path')!r}")
        example = str(item.get("example") or "")
        if not example.startswith("line "):
            issues.append(f"{label}: item example={example!r}")
        reason = str(item.get("reason") or "")
        if "Error:" not in reason:
            issues.append(f"{label}: item reason={reason!r}")
    expr = data.get("expression") or {}
    expr_items = expr.get("scan_skips") or []
    match = [it for it in expr_items
             if isinstance(it, dict)
             and it.get("step") == "native-planner expression"]
    if not isinstance(expr.get("scan_count"), int) or expr["scan_count"] < 1:
        issues.append(f"discover scan probe_skipped_count="
                      f"{expr.get('scan_count')!r}")
    if not match:
        issues.append(f"native-planner expression item missing: "
                      f"{expr_items!r}"[:300])
    else:
        item = match[0]
        if item.get("path") != "calc.py" or item.get("function") != "f0":
            issues.append(f"native-planner expression item path/function="
                          f"{item.get('path')!r}/{item.get('function')!r}")
        if not str(item.get("example") or "").startswith("line "):
            issues.append(f"native-planner expression example="
                          f"{item.get('example')!r}")
        if "Error:" not in str(item.get("reason") or ""):
            issues.append(f"native-planner expression reason="
                          f"{item.get('reason')!r}")
    base.need(not issues, "; ".join(issues) + f" | data={str(data)[:700]!r}")
    return ("six_handlers_recorded=True per_file_example=True "
            f"counts={ {k: (labels.get(k) or {}).get('count') for k in SKIP_LABELS[:5]} } "
            f"discover_scan_count={expr.get('scan_count')!r} "
            f"discover_scan_skips={len(expr_items)}")


CASES = [
    ("PA1_claim_rows_and_validator", case_claim_rows_and_validator),
    ("PA2_inventory_ast", case_inventory_ast),
    ("PA3_chat_repo_probe", case_chat_repo_probe),
    ("PA4_workspace_files_path", case_workspace_files_path),
    ("PA5_symbolic_describe", case_symbolic_describe),
    ("PA6_skip_module_api", case_skip_module_api),
    ("PA7_skip_e2e_incomplete", case_skip_e2e_incomplete),
    ("PA8_skip_true_count", case_skip_true_count),
    ("PA9_skip_true_positive", case_skip_does_not_swallow_true_positive),
    ("PA10_clean_control", case_clean_control),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkout", type=Path, required=True)
    ap.add_argument("--only", action="append", default=[])
    args = ap.parse_args()
    checkout = args.checkout.resolve()
    os.environ.setdefault("GIT_CONFIG_COUNT", "1")
    os.environ.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    os.environ.setdefault("GIT_CONFIG_VALUE_0", "*")
    passed = 0
    total = 0
    with tempfile.TemporaryDirectory(prefix="naroth-pa-") as raw:
        root = Path(raw)
        for index, (name, fn) in enumerate(CASES, 1):
            if args.only and not any(name.startswith(p) or name == p
                                     for p in args.only):
                continue
            total += 1
            case_tmp = root / f"{index:02d}-{name}"
            case_tmp.mkdir()
            try:
                detail = fn(checkout, case_tmp)
                passed += 1
                print(f"PASS {name}: {detail[:700]}")
            except base.CheckFailure as exc:
                print(f"FAIL {name}: {str(exc)[:1100]}")
            except Exception as exc:
                print(f"FAIL {name}: unexpected {type(exc).__name__}: "
                      f"{str(exc)[:700]}")
            sys.stdout.flush()
    print(f"SUMMARY {passed}/{total} PASS")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
