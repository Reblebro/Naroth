#!/usr/bin/env python3
"""Holdout for the seven Worker 9 gap-list fixes at 751992e9 from eb27631d.

Cases:
- SW1_7c5048a_missing_return_request_read: a TASK request read failure in
  missing-return must raise coded CliError naming step, path, type and text.
- SW2_70eb375_off_by_one_request_list: a TASK git ls-files failure in
  off-by-one must raise coded CliError naming step, work path, type and text.
- SW3_9f2bc67_off_by_one_request_read: a TASK request read failure in
  off-by-one must raise coded CliError naming step, path, type and text.
- SW4_361b443_negative_index_unexpected_execute: normal negative-index runtime
  outcomes stay outcomes; unexpected execute errors raise coded CliError with
  path, exception type and original text.
- SW5_1e7f94e_negative_index_match_compare: normal matches stay booleans;
  comparison failures raise coded CliError with step, path, type and text.
- SW6_821b8a1_negative_index_request_list: a TASK git ls-files failure in
  negative-index must raise coded CliError naming step, work path, type and text.
- SW7_4463d70_negative_index_request_read: a TASK request read failure in
  negative-index must raise coded CliError naming step, path, type and text.
- CLAIM_missing_return_repair_read_not_clean: a TASK request read failure
  called from missing-return must not let the selfdev run report clean.
- CLAIM_overall_request_read_not_clean: a first TASK request read failure in
  the full discover chain must not let the selfdev run report clean.

Run from the audit workspace:
    python3 -B audit_holdouts/selfdev_round48_gapfix_holdout.py --checkout <path> [--only PREFIX]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base

TEST_CONFIG = json.dumps(
    {"test": ["python3", "-B", "-m", "unittest", "-q"], "docker_image": "naroth-test-image-not-present:0"}
) + "\n"
CALC = "def add(a, b):\n    return a + b\n"
TEST_CALC = (
    "import unittest\n"
    "from calc import add\n\n"
    "class CalcTests(unittest.TestCase):\n"
    "    def test_add(self):\n"
    "        self.assertEqual(add(2, 3), 5)\n\n"
    "if __name__ == '__main__':\n"
    "    unittest.main()\n"
)


def probe_json_env(checkout: Path, code: str, home: Path, extra_env: dict):
    env = os.environ.copy()
    env["PYTHONPATH"] = str((checkout / "naroth").resolve())
    env["HOME"] = str(home)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env.setdefault("GIT_CONFIG_COUNT", "1")
    env.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    env.setdefault("GIT_CONFIG_VALUE_0", "*")
    env.update(extra_env)
    proc = subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=str(checkout / "naroth"),
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=240,
        check=False,
    )
    lines = [line for line in proc.stdout.splitlines() if line.startswith("__HOLDOUT_JSON__")]
    base.need(
        proc.returncode == 0 and lines and "Traceback" not in proc.stderr,
        f"probe failed rc={proc.returncode} stderr={proc.stderr[-1500:]!r} stdout={proc.stdout[-900:]!r}",
    )
    try:
        return json.loads(lines[-1][len("__HOLDOUT_JSON__"):])
    except Exception as exc:
        raise base.CheckFailure(f"bad probe JSON: {exc!r}; {lines[-1][:500]!r}") from exc


def make_repo(root: Path, name: str, task_text: str = "Fix the missing return in sign() so tests pass.\n") -> Path:
    repo = root / name
    repo.mkdir(parents=True, exist_ok=True)
    payload = {
        ".naroth.json": TEST_CONFIG.encode("utf-8"),
        "calc.py": CALC.encode("utf-8"),
        "test_calc.py": TEST_CALC.encode("utf-8"),
        "TASK.md": task_text.encode("utf-8"),
    }
    for rel, raw in payload.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    env = os.environ.copy()
    env.setdefault("GIT_CONFIG_COUNT", "1")
    env.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    env.setdefault("GIT_CONFIG_VALUE_0", "*")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    for args in (
        ["init", "-q"],
        ["add", "-A"],
        ["-c", "user.name=Holdout Harness", "-c", "user.email=holdout@example.invalid",
         "commit", "-q", "-m", "holdout fixture"],
    ):
        proc = subprocess.run(
            ["git", *args], cwd=str(repo), env=env, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=False,
        )
        base.need(proc.returncode == 0, f"git {' '.join(args)} failed: {proc.stderr[-400:]!r}")
    return repo


REQUEST_PROBE = r'''
import json, os
from pathlib import Path
from unittest import mock
from naroth_cli import MODULE as mod, config, repo as repo_mod

work = Path(os.environ["PROBE_WORK"])
mode = os.environ["PROBE_MODE"]
listed = {"done": False}
real_git = repo_mod.git
real_read_text = repo_mod.read_text

def fake_git(root, *args, **kwargs):
    joined = " ".join(str(a) for a in args)
    is_task_ls = "ls-files" in args and any(tok in joined for tok in ("TASK.md", "TASK.txt"))
    if is_task_ls:
        listed["done"] = True
        if mode == "list":
            raise OSError("synthetic request list failure")
    return real_git(root, *args, **kwargs)

def fake_read_text(path, *args, **kwargs):
    if mode == "read" and listed["done"] and Path(path).name in ("TASK.md", "TASK.txt"):
        raise FileNotFoundError("synthetic request read failure")
    return real_read_text(path, *args, **kwargs)

out = {"raised": None, "mutated": False}
try:
    with mock.patch.object(repo_mod, "git", side_effect=fake_git), \
            mock.patch.object(repo_mod, "read_text", side_effect=fake_read_text):
        result = mod.discover(work, test_command=["python3", "-B", "-m", "unittest", "-q"])
    out["raised"] = "RETURNED"
    out["returned_type"] = type(result).__name__
    out["defect_count"] = len((result or {}).get("defects") or []) if isinstance(result, dict) else None
    out["returned"] = repr(result)[:1200]
except config.CliError as exc:
    out["raised"] = "CliError"
    out["message"] = str(exc)
    cause = exc.__cause__
    out["cause_type"] = type(cause).__name__ if cause is not None else None
    out["cause_text"] = str(cause) if cause is not None else None
except Exception as exc:
    out["raised"] = type(exc).__name__
    out["message"] = str(exc)
out["mutated"] = listed["done"]
print("__HOLDOUT_JSON__" + json.dumps(out))
'''

NEG_EXECUTE_PROBE = r'''
import ast, inspect, json
from unittest import mock
from naroth_cli import negative_index_slice as ns, config

out = {"unexpected_raised": None, "normal_raised": None, "normal_ok": None}
func = ast.parse("def f(values):\n    return values[-1]\n").body[0]
sig = inspect.signature(ns._outcome)
kwargs = {"path": "calc.py"} if "path" in sig.parameters else {}
try:
    with mock.patch.object(
        ns.code_gate69,
        "evaluate",
        side_effect=RuntimeError("synthetic unexpected negative-index execute failure"),
    ):
        result = ns._outcome(func, ([1, 2, 3],), [], **kwargs)
    out["unexpected_raised"] = "RETURNED"
    out["unexpected_returned"] = repr(result)[:600]
except config.CliError as exc:
    out["unexpected_raised"] = "CliError"
    out["message"] = str(exc)
    cause = exc.__cause__
    out["cause_type"] = type(cause).__name__ if cause is not None else None
    out["cause_text"] = str(cause) if cause is not None else None
except Exception as exc:
    out["unexpected_raised"] = type(exc).__name__
    out["message"] = str(exc)

try:
    direct = ns._outcome(func, ([1, 2, 3],), [], **kwargs)
    loop_func = ast.parse("def f():\n    while True:\n        pass\n").body[0]
    loop = ns._outcome(loop_func, (), [], **kwargs)
    bad = ast.parse("def f(x):\n    pass\n").body[0]
    bad_out = ns._outcome(bad, (1,), [], **kwargs)
    out["normal_ok"] = {
        "direct": [bool(direct[0]), repr(direct[1])],
        "loop": [bool(loop[0]), type(loop[1]).__name__],
        "no_return": [bool(bad_out[0]), type(bad_out[1]).__name__],
    }
except Exception as exc:
    out["normal_raised"] = type(exc).__name__
    out["normal_message"] = str(exc)
print("__HOLDOUT_JSON__" + json.dumps(out))
'''

NEG_MATCH_PROBE = r'''
import inspect, json
from naroth_cli import negative_index_slice as ns, config

class Boom:
    def __eq__(self, other):
        raise RuntimeError("synthetic negative-index compare failure")

out = {"raised": None}
sig = inspect.signature(ns._matches)
kwargs = {"path": "calc.py"} if "path" in sig.parameters else {}
try:
    result = ns._matches(True, Boom(), Boom(), **kwargs)
    out["raised"] = "RETURNED"
    out["returned"] = repr(result)
except config.CliError as exc:
    out["raised"] = "CliError"
    out["message"] = str(exc)
    cause = exc.__cause__
    out["cause_type"] = type(cause).__name__ if cause is not None else None
    out["cause_text"] = str(cause) if cause is not None else None
except Exception as exc:
    out["raised"] = type(exc).__name__
    out["message"] = str(exc)
out["normal"] = [
    ns._matches(True, [1, 2], [1, 2], **kwargs),
    ns._matches(True, [1, 2], [1, 3], **kwargs),
    ns._matches(False, Boom(), Boom(), **kwargs),
]
print("__HOLDOUT_JSON__" + json.dumps(out))
'''

E2E_MR_READ_PROBE = r'''
import json, os, inspect
from pathlib import Path
from unittest import mock
from naroth_cli import config, repo as repo_mod, selfdev

repo_root = Path(os.environ["PROBE_WORK"])
seen = {"task_reads": 0, "mr_failures": 0}
real_read_text = repo_mod.read_text

def fake_read_text(path, *args, **kwargs):
    if Path(path).name in ("TASK.md", "TASK.txt"):
        seen["task_reads"] += 1
        caller = any(frame.filename.endswith("missing_return_repair.py") for frame in inspect.stack())
        if caller and seen["mr_failures"] == 0:
            seen["mr_failures"] += 1
            raise FileNotFoundError("synthetic missing-return request read failure")
    return real_read_text(path, *args, **kwargs)

out = {"raised": None}
try:
    with mock.patch.object(repo_mod, "read_text", side_effect=fake_read_text):
        summary = selfdev.run_selfdev(repo_root, level="MAX", full_access=True, max_tasks=1)
    out["raised"] = "RETURNED"
    out["summary"] = {
        "status": summary.get("status"),
        "discovered": summary.get("discovered"),
        "attempted": summary.get("attempted"),
        "original_unchanged": summary.get("original_unchanged"),
        "summary_json": json.dumps(summary, sort_keys=True)[:1600],
    }
    try:
        out["human"] = selfdev.format_human(summary)[:1200]
    except Exception as exc:
        out["human"] = f"format failed: {exc!r}"
except config.CliError as exc:
    out["raised"] = "CliError"
    out["message"] = str(exc)
except Exception as exc:
    out["raised"] = type(exc).__name__
    out["message"] = str(exc)
out["seen"] = seen
print("__HOLDOUT_JSON__" + json.dumps(out))
'''

E2E_READ_ONCE_PROBE = r'''
import json, os
from pathlib import Path
from unittest import mock
from naroth_cli import config, mutable_default_argument as mut, repo as repo_mod, selfdev

repo_root = Path(os.environ["PROBE_WORK"])
seen = {"task_reads": 0}
real_read_text = repo_mod.read_text

def fake_read_text(path, *args, **kwargs):
    if Path(path).name in ("TASK.md", "TASK.txt"):
        seen["task_reads"] += 1
        if seen["task_reads"] == 1:
            raise FileNotFoundError("synthetic one-time request read failure")
    return real_read_text(path, *args, **kwargs)

out = {"raised": None}
try:
    with mock.patch.object(mut, "_discover_request_defects", return_value=[]), \
            mock.patch.object(repo_mod, "read_text", side_effect=fake_read_text):
        summary = selfdev.run_selfdev(repo_root, level="MAX", full_access=True, max_tasks=1)
    out["raised"] = "RETURNED"
    out["summary"] = {
        "status": summary.get("status"),
        "discovered": summary.get("discovered"),
        "attempted": summary.get("attempted"),
        "original_unchanged": summary.get("original_unchanged"),
        "summary_json": json.dumps(summary, sort_keys=True)[:1600],
    }
    try:
        out["human"] = selfdev.format_human(summary)[:1200]
    except Exception as exc:
        out["human"] = f"format failed: {exc!r}"
except config.CliError as exc:
    out["raised"] = "CliError"
    out["message"] = str(exc)
except Exception as exc:
    out["raised"] = type(exc).__name__
    out["message"] = str(exc)
out["seen"] = seen
print("__HOLDOUT_JSON__" + json.dumps(out))
'''


def check_coded_error(data: dict, label: str, step_tokens: set[str], original: str,
                      cause_type: str, require_paths=()):
    base.need(data.get("raised") == "CliError", f"{label}: did not raise CliError: {data!r}")
    message = str(data.get("message") or "")
    base.need(any(tok.lower() in message.lower() for tok in step_tokens),
              f"{label}: message lacks step token {sorted(step_tokens)!r}: {message!r}")
    base.need(cause_type in message,
              f"{label}: message lacks exception type {cause_type!r}: {message!r}")
    base.need(original in message,
              f"{label}: message lacks original text {original!r}: {message!r}")
    base.need(data.get("cause_type") == cause_type,
              f"{label}: cause type={data.get('cause_type')!r}, expected {cause_type!r}")
    base.need(original in str(data.get("cause_text") or ""),
              f"{label}: cause text={data.get('cause_text')!r} lacks {original!r}")
    if require_paths:
        base.need(any(str(p) in message for p in require_paths),
                  f"{label}: message lacks path {list(require_paths)!r}: {message!r}")


def request_case(checkout: Path, tmp: Path, module: str, mode: str, label: str,
                 step_tokens: set[str], original: str, cause_type: str, require_paths):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    repo = make_repo(tmp, "repo")
    data = probe_json_env(
        checkout, REQUEST_PROBE.replace("MODULE", module), home,
        {"PROBE_WORK": str(repo), "PROBE_MODE": mode},
    )
    base.need(data.get("mutated") is True, f"{label}: probe did not reach TASK request")
    paths = tuple([str(repo), str(repo.resolve())] if require_paths == "work" else require_paths)
    check_coded_error(data, label, step_tokens, original, cause_type, require_paths=paths)
    return "PASS", f"{label} raises coded CliError with path, type and text"


def case_missing_return_read(checkout: Path, tmp: Path):
    return request_case(
        checkout, tmp, "missing_return_repair", "read", "missing-return request read",
        {"request", "read", "load"}, "synthetic request read failure", "FileNotFoundError",
        ("TASK.md",),
    )


def case_off_by_one_list(checkout: Path, tmp: Path):
    return request_case(
        checkout, tmp, "off_by_one", "list", "off-by-one request list",
        {"request", "list", "ls-files"}, "synthetic request list failure", "OSError", "work",
    )


def case_off_by_one_read(checkout: Path, tmp: Path):
    return request_case(
        checkout, tmp, "off_by_one", "read", "off-by-one request read",
        {"request", "read", "load"}, "synthetic request read failure", "FileNotFoundError",
        ("TASK.md",),
    )


def case_neg_execute(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    data = probe_json_env(checkout, NEG_EXECUTE_PROBE, home, {})
    check_coded_error(
        {"raised": data.get("unexpected_raised"), "message": data.get("message"),
         "cause_type": data.get("cause_type"), "cause_text": data.get("cause_text")},
        "negative-index unexpected execute", {"execute", "negative-index", "unexpected"},
        "synthetic unexpected negative-index execute failure", "RuntimeError",
        require_paths=("calc.py",),
    )
    base.need(data.get("normal_raised") is None,
              f"negative-index normal outcome raised: {data.get('normal_raised')}: {data.get('normal_message')!r}")
    normal = data.get("normal_ok")
    base.need(isinstance(normal, dict)
              and normal.get("direct") == [True, "3"]
              and normal.get("loop") == [False, "_LoopBound"]
              and normal.get("no_return") == [False, "ValueError"],
              f"negative-index normal outcomes changed: {normal!r}")
    return "PASS", "unexpected execute raises CliError; normal negative-index outcomes stay outcomes"


def case_neg_match(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    data = probe_json_env(checkout, NEG_MATCH_PROBE, home, {})
    check_coded_error(
        data, "negative-index match compare", {"match", "compare"},
        "synthetic negative-index compare failure", "RuntimeError",
        require_paths=("calc.py",),
    )
    base.need(data.get("normal") == [True, False, False],
              f"negative-index normal matches changed: {data.get('normal')!r}")
    return "PASS", "comparison RuntimeError raises coded CliError; normal matches stay booleans"


def case_neg_list(checkout: Path, tmp: Path):
    return request_case(
        checkout, tmp, "negative_index_slice", "list", "negative-index request list",
        {"request", "list", "ls-files"}, "synthetic request list failure", "OSError", "work",
    )


def case_neg_read(checkout: Path, tmp: Path):
    return request_case(
        checkout, tmp, "negative_index_slice", "read", "negative-index request read",
        {"request", "read", "load"}, "synthetic request read failure", "FileNotFoundError",
        ("TASK.md",),
    )


def case_claim_overall_read(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    repo = make_repo(tmp, "repo", task_text="\n")
    data = probe_json_env(checkout, E2E_READ_ONCE_PROBE, home, {"PROBE_WORK": str(repo)})
    base.need((data.get("seen") or {}).get("task_reads", 0) >= 1,
              "read-once probe did not read TASK request")
    raised = data.get("raised")
    if raised == "RETURNED":
        summary = data.get("summary") or {}
        status = summary.get("status")
        base.need(status != "ok",
                  f"overall request-read failure let run report clean status=ok: {summary.get('summary_json','')[-1200:]}")
    else:
        base.need(raised not in (None, "RETURNED"),
                  f"overall request-read failure did not surface: {data!r}")
    return "PASS", "a first request read failure did not let the run report clean"


def case_claim_mr_read(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    repo = make_repo(tmp, "repo", task_text="\n")
    data = probe_json_env(checkout, E2E_MR_READ_PROBE, home, {"PROBE_WORK": str(repo)})
    base.need((data.get("seen") or {}).get("mr_failures", 0) >= 1,
              "missing-return-specific read probe did not fail in missing-return_repair")
    raised = data.get("raised")
    if raised == "RETURNED":
        summary = data.get("summary") or {}
        status = summary.get("status")
        base.need(status != "ok",
                  f"missing-return_repair read failure let run report clean status=ok: {summary.get('summary_json','')[-1200:]}")
    else:
        base.need(raised not in (None, "RETURNED"),
                  f"missing-return_repair read failure did not surface: {data!r}")
    return "PASS", "a missing-return_repair request read failure did not let the run report clean"


CASES = [
    ("SW1_7c5048a_missing_return_request_read", case_missing_return_read),
    ("SW2_70eb375_off_by_one_request_list", case_off_by_one_list),
    ("SW3_9f2bc67_off_by_one_request_read", case_off_by_one_read),
    ("SW4_361b443_negative_index_unexpected_execute", case_neg_execute),
    ("SW5_1e7f94e_negative_index_match_compare", case_neg_match),
    ("SW6_821b8a1_negative_index_request_list", case_neg_list),
    ("SW7_4463d70_negative_index_request_read", case_neg_read),
    ("CLAIM_missing_return_repair_read_not_clean", case_claim_mr_read),
    ("CLAIM_overall_request_read_not_clean", case_claim_overall_read),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True)
    parser.add_argument("--only", action="append", default=[])
    args = parser.parse_args()
    checkout = Path(args.checkout).resolve()
    selected = [
        (cid, func) for cid, func in CASES
        if not args.only or any(cid.startswith(prefix) or prefix in cid for prefix in args.only)
    ]
    results = []
    with tempfile.TemporaryDirectory(prefix="selfdev-r48-gapfix-") as temp:
        root = Path(temp)
        for index, (cid, func) in enumerate(selected, 1):
            case_tmp = root / f"{index:02d}-{cid}"
            case_tmp.mkdir()
            try:
                status, detail = func(checkout, case_tmp)
            except base.CheckFailure as exc:
                status, detail = "FAIL", str(exc)
            except Exception as exc:
                status, detail = "FAIL", f"unexpected holdout error: {exc!r}"
            results.append((cid, status == "PASS", detail))
    failed = [item for item in results if not item[1]]
    for cid, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + cid + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: cases={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
