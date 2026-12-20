#!/usr/bin/env python3
"""Holdout for the Worker 9 swallowing batch at 70fd20dd from 0013ac8c.

Cases:
- SW1_a9ea_dict_request_list: a git ls-files failure while listing TASK
  request files for dict-key-missing must raise coded CliError naming the
  step, work path, exception type and original message.
- SW2_997_dict_request_read: a TASK request file read failure (removed between
  listing and read) in dict-key-missing must raise coded CliError naming the
  step, path, exception type and original message.
- SW3_d396_missing_return_dedupe: an ast.dump failure in missing-return
  _dedupe_exprs must raise coded CliError naming the step, path, exception
  type and original message.
- SW4_68f_missing_return_candidate_apply: an _apply_change failure in
  _evaluate_candidates must raise coded CliError naming the step, path,
  exception type and original message.
- SW5_6eb_missing_return_request_list: a git ls-files failure while listing
  TASK request files for missing-return must raise coded CliError naming the
  step, work path, exception type and original message.
- E2E_list_failure_not_clean: a selfdev run in a work path where git ls-files
  fails must not report clean.
- E2E_read_failure_not_clean: a selfdev run where a TASK request file is
  removed between listing and read must not report clean.
- E2E_missing_return_read_failure_not_clean: a single TASK request read
  failure in the missing-return detector, with later reads succeeding, must
  not let the run report clean.

Run from the audit workspace:
    python3 -B audit_holdouts/selfdev_round47_swallow3_holdout.py --checkout <path> [--only PREFIX]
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


def run_probe(checkout: Path, code: str, home: Path):
    env = os.environ.copy()
    env["PYTHONPATH"] = str((checkout / "naroth").resolve())
    env["HOME"] = str(home)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env.setdefault("GIT_CONFIG_COUNT", "1")
    env.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    env.setdefault("GIT_CONFIG_VALUE_0", "*")
    return subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=str(checkout / "naroth"),
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=180,
        check=False,
    )


def probe_json(checkout: Path, code: str, home: Path, extra_env=None):
    if extra_env:
        old = os.environ.copy()
        os.environ.update(extra_env)
    try:
        proc = run_probe(checkout, code, home)
    finally:
        if extra_env:
            os.environ.clear()
            os.environ.update(old)
    lines = [line for line in proc.stdout.splitlines() if line.startswith("__HOLDOUT_JSON__")]
    base.need(
        proc.returncode == 0 and lines and "Traceback" not in proc.stderr,
        f"probe failed rc={proc.returncode} stderr={proc.stderr[-1200:]!r} stdout={proc.stdout[-800:]!r}",
    )
    try:
        return json.loads(lines[-1][len("__HOLDOUT_JSON__"):])
    except Exception as exc:
        raise base.CheckFailure(f"bad probe JSON: {exc!r}; {lines[-1][:500]!r}") from exc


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
        # Simulate the request file being removed between listing and read.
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

DEDUPE_PROBE = r'''
import ast, inspect, json
from unittest import mock
from naroth_cli import missing_return_repair as mr, config

entries = [(1, ast.parse("x + 1", mode="eval").body)]
out = {"raised": None}
try:
    sig = inspect.signature(mr._dedupe_exprs)
    params = list(sig.parameters)
    with mock.patch.object(mr.ast, "dump", side_effect=RuntimeError("synthetic dedupe dump failure")):
        if "path" in sig.parameters:
            result = mr._dedupe_exprs(entries, path="calc.py")
        elif len(params) >= 2:
            result = mr._dedupe_exprs(entries, "calc.py")
        else:
            result = mr._dedupe_exprs(entries)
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
print("__HOLDOUT_JSON__" + json.dumps(out))
'''

APPLY_PROBE = r'''
import ast, inspect, json
from unittest import mock
from naroth_cli import missing_return_repair as mr, config

func = ast.parse("def f(x):\n    if x:\n        return 1\n    return 0\n").body[0]
examples = {"case": ((True,), 1, "self.assertEqual(f(True), 1)")}
candidates = [{"change": {"kind": "synthetic-probe"}}]
out = {"raised": None}
try:
    sig = inspect.signature(mr._evaluate_candidates)
    kwargs = {}
    if "path" in sig.parameters:
        kwargs["path"] = "calc.py"
    with mock.patch.object(mr, "_apply_change", side_effect=RuntimeError("synthetic candidate apply failure")):
        result = mr._evaluate_candidates(func, examples, candidates, **kwargs)
    out["raised"] = "RETURNED"
    out["returned"] = repr(result)[:800]
except config.CliError as exc:
    out["raised"] = "CliError"
    out["message"] = str(exc)
    cause = exc.__cause__
    out["cause_type"] = type(cause).__name__ if cause is not None else None
    out["cause_text"] = str(cause) if cause is not None else None
except Exception as exc:
    out["raised"] = type(exc).__name__
    out["message"] = str(exc)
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
        "scan_incomplete": summary.get("scan_incomplete"),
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

E2E_PROBE = r'''
import json, os
from pathlib import Path
from unittest import mock
from naroth_cli import config, mutable_default_argument as mut, repo as repo_mod, selfdev

repo_root = Path(os.environ["PROBE_WORK"])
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
            raise OSError("synthetic e2e request list failure")
    return real_git(root, *args, **kwargs)

def fake_read_text(path, *args, **kwargs):
    if mode == "read" and listed["done"] and Path(path).name in ("TASK.md", "TASK.txt"):
        # Simulate the request file being removed between listing and read.
        raise FileNotFoundError("synthetic e2e request read failure")
    return real_read_text(path, *args, **kwargs)

out = {"raised": None, "mutated": False}
try:
    with mock.patch.object(mut, "_discover_request_defects", return_value=[]), \
            mock.patch.object(repo_mod, "git", side_effect=fake_git), \
            mock.patch.object(repo_mod, "read_text", side_effect=fake_read_text):
        summary = selfdev.run_selfdev(repo_root, level="MAX", full_access=True, max_tasks=1)
    out["raised"] = "RETURNED"
    out["summary"] = {
        "status": summary.get("status"),
        "discovered": summary.get("discovered"),
        "attempted": summary.get("attempted"),
        "fixed_verified": summary.get("fixed_verified"),
        "honest_abstain": summary.get("honest_abstain"),
        "scan_incomplete": summary.get("scan_incomplete"),
        "summary_json": json.dumps(summary, sort_keys=True)[:3000],
    }
    try:
        out["human"] = selfdev.format_human(summary)[:2000]
    except Exception as exc:
        out["human"] = f"format failed: {exc!r}"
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


def case_dict_request_list(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    repo = make_repo(tmp, "repo")
    data = probe_json_env(
        checkout,
        REQUEST_PROBE.replace("MODULE", "dict_key_missing"),
        home,
        {"PROBE_WORK": str(repo), "PROBE_MODE": "list"},
    )
    base.need(data.get("mutated") is True, "list probe did not reach TASK ls-files")
    check_coded_error(
        data, "dict-key request list", {"request", "list", "ls-files"},
        "synthetic request list failure", "OSError",
        require_paths=(str(repo), str(repo.resolve())),
    )
    return "PASS", "dict-key TASK request-list failure raises coded CliError with work path, type and text"


def case_dict_request_read(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    repo = make_repo(tmp, "repo")
    data = probe_json_env(
        checkout,
        REQUEST_PROBE.replace("MODULE", "dict_key_missing"),
        home,
        {"PROBE_WORK": str(repo), "PROBE_MODE": "read"},
    )
    base.need(data.get("mutated") is True, "read probe did not reach TASK request")
    check_coded_error(
        data, "dict-key request read", {"request", "read", "load"},
        "synthetic request read failure", "FileNotFoundError",
        require_paths=("TASK.md",),
    )
    return "PASS", "dict-key TASK request read failure raises coded CliError with path, type and text"


def case_mr_dedupe(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    data = probe_json(checkout, DEDUPE_PROBE, home)
    check_coded_error(
        data, "missing-return expression dedupe", {"dedupe", "dedup", "expression"},
        "synthetic dedupe dump failure", "RuntimeError",
        require_paths=("calc.py",),
    )
    return "PASS", "ast.dump failure in _dedupe_exprs raises coded CliError with path, type and text"


def case_mr_candidate_apply(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    data = probe_json(checkout, APPLY_PROBE, home)
    check_coded_error(
        data, "missing-return candidate apply", {"candidate", "apply", "change"},
        "synthetic candidate apply failure", "RuntimeError",
        require_paths=("calc.py",),
    )
    return "PASS", "_apply_change failure in _evaluate_candidates raises coded CliError with path, type and text"


def case_mr_request_list(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    repo = make_repo(tmp, "repo")
    data = probe_json_env(
        checkout,
        REQUEST_PROBE.replace("MODULE", "missing_return_repair"),
        home,
        {"PROBE_WORK": str(repo), "PROBE_MODE": "list"},
    )
    base.need(data.get("mutated") is True, "list probe did not reach TASK ls-files")
    check_coded_error(
        data, "missing-return request list", {"request", "list", "ls-files"},
        "synthetic request list failure", "OSError",
        require_paths=(str(repo), str(repo.resolve())),
    )
    return "PASS", "missing-return TASK request-list failure raises coded CliError with work path, type and text"


def check_not_clean(data: dict, label: str, original: str):
    raised = data.get("raised")
    if raised == "RETURNED":
        summary = data.get("summary") or {}
        status = summary.get("status")
        base.need(status != "ok", f"{label}: run reported clean status=ok: {summary.get('summary_json','')[-1200:]}")
        combined = str(summary.get("summary_json") or "") + str(data.get("human") or "")
        base.need("request" in combined.lower() or "list" in combined.lower()
                  or "read" in combined.lower() or "failed" in combined.lower(),
                  f"{label}: non-clean summary lacks request/read failure text: {combined[-1200:]!r}")
    else:
        base.need(raised not in (None, "RETURNED"),
                  f"{label}: run did not surface an error: {data!r}")
        msg = str(data.get("message") or "")
        base.need(original in msg or "request" in msg.lower(),
                  f"{label}: error lacks request failure detail: {msg!r}")


def case_e2e_list(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    repo = make_repo(tmp, "repo")
    data = probe_json_env(
        checkout, E2E_PROBE, home,
        {"PROBE_WORK": str(repo), "PROBE_MODE": "list"},
    )
    base.need(data.get("mutated") is True, "e2e list probe did not reach TASK ls-files")
    check_not_clean(data, "e2e request-list failure", "synthetic e2e request list failure")
    return "PASS", "request-list failure did not let the selfdev run report clean"


def case_e2e_read(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    repo = make_repo(tmp, "repo")
    data = probe_json_env(
        checkout, E2E_PROBE, home,
        {"PROBE_WORK": str(repo), "PROBE_MODE": "read"},
    )
    base.need(data.get("mutated") is True, "e2e read probe did not reach TASK request")
    check_not_clean(data, "e2e request-read failure", "synthetic e2e request read failure")
    return "PASS", "request-file read failure did not let the selfdev run report clean"


def case_e2e_missing_return_read_once(checkout: Path, tmp: Path):
    home = tmp / "home"
    home.mkdir(exist_ok=True)
    repo = make_repo(tmp, "repo", task_text="\n")
    data = probe_json_env(checkout, E2E_READ_ONCE_PROBE, home, {"PROBE_WORK": str(repo)})
    base.need((data.get("seen") or {}).get("task_reads", 0) >= 1,
              "missing-return read-once probe did not read TASK request")
    check_not_clean(data, "missing-return request-read failure",
                    "synthetic one-time request read failure")
    return "PASS", "a single missing-return request read failure did not let the run report clean"


CASES = [
    ("SW1_a9ea_dict_request_list", case_dict_request_list),
    ("SW2_997_dict_request_read", case_dict_request_read),
    ("SW3_d396_missing_return_dedupe", case_mr_dedupe),
    ("SW4_68f_missing_return_candidate_apply", case_mr_candidate_apply),
    ("SW5_6eb_missing_return_request_list", case_mr_request_list),
    ("E2E_list_failure_not_clean", case_e2e_list),
    ("E2E_read_failure_not_clean", case_e2e_read),
    ("E2E_missing_return_read_failure_not_clean", case_e2e_missing_return_read_once),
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
    with tempfile.TemporaryDirectory(prefix="selfdev-r47-swallow3-") as temp:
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
