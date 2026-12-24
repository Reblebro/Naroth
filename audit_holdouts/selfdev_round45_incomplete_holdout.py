#!/usr/bin/env python3
"""Holdout for the Worker 9 incomplete run status at b8eb5156.

Cases (all run the real detector through selfdev.run_selfdev):
- B3_b8e_clean_repo_ok: a clean readable repo still reports status ok.
- B3_b8e_permission_denied: a tracked .py file with mode 000 cannot be read;
  run status must be incomplete and must name the file; human output says
  incomplete and names it.
- B3_b8e_deleted_after_scan: a tracked file deleted after git ls-files and
  before read; status must be incomplete and name the file.
- B3_b8e_directory_named_py: a tracked .py path replaced by a directory;
  status must be incomplete and name the path.
- B3_b8e_symlink_loop: a committed symlink loop named loop.py; status must
  be incomplete and name loop.py, not skip it silently.

Run from the audit workspace:
    python3 -B audit_holdouts/selfdev_round45_incomplete_holdout.py --checkout <path> [--only PREFIX]
"""
from __future__ import annotations

import argparse
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base

TEST_CONFIG = json.dumps({"test": ["python3", "-B", "-m", "unittest", "-q"]}) + "\n"
CALC = b"def add(a, b):\n    return a + b\n"
TEST_CALC = (
    b"import unittest\n"
    b"from calc import add\n\n"
    b"class CalcTests(unittest.TestCase):\n"
    b"    def test_add(self):\n"
    b"        self.assertEqual(add(2, 3), 5)\n\n"
    b"if __name__ == '__main__':\n"
    b"    unittest.main()\n"
)


def git_env():
    env = os.environ.copy()
    env.setdefault("GIT_CONFIG_COUNT", "1")
    env.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    env.setdefault("GIT_CONFIG_VALUE_0", "*")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def make_repo(root: Path, name: str, victim: bytes = b"VALUE = 1\n") -> Path:
    repo = root / name
    repo.mkdir(parents=True, exist_ok=True)
    payload = {
        ".naroth.json": TEST_CONFIG.encode("utf-8"),
        "calc.py": CALC,
        "test_calc.py": TEST_CALC,
        "victim.py": victim,
    }
    for rel, raw in payload.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    env = git_env()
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


PROBE = r'''
import json, os
from pathlib import Path
from unittest import mock
from naroth_cli import native_planner, selfdev, repo as repo_mod

repo = Path(os.environ["PROBE_REPO"])
mode = os.environ.get("PROBE_MODE", "plain")
mutated = {"done": False}
target = repo / os.environ.get("PROBE_TARGET", "victim.py")

def run_summary():
    summary = selfdev.run_selfdev(repo, level="MAX", full_access=True, max_tasks=1)
    human = selfdev.format_human(summary)
    slim = {
        "status": summary.get("status"),
        "repo": summary.get("repo"),
        "analyzable": summary.get("analyzable"),
        "unanalyzable": summary.get("unanalyzable"),
        "failed": summary.get("failed"),
        "scan_incomplete": summary.get("scan_incomplete"),
        "discovered": summary.get("discovered"),
        "attempted": summary.get("attempted"),
        "original_unchanged": summary.get("original_unchanged"),
        "scan": summary.get("scan"),
        "summary_json": json.dumps(summary, sort_keys=True),
    }
    return slim, human

out = {"raised": None, "mutated": False}
try:
    if mode == "delete":
        real_git = repo_mod.git
        def fake_git(root, *args, **kwargs):
            result = real_git(root, *args, **kwargs)
            if not mutated["done"] and any(str(arg) == "ls-files" for arg in args):
                mutated["done"] = True
                target.unlink()
            return result
        with mock.patch.object(native_planner.repo, "git", side_effect=fake_git):
            slim, human = run_summary()
    else:
        slim, human = run_summary()
    out["summary"] = slim
    out["human"] = human
    out["mutated"] = mutated["done"]
except Exception as exc:
    out["raised"] = type(exc).__name__
    out["message"] = str(exc)
print("__HOLDOUT_JSON__" + json.dumps(out))
'''


def probe_json(checkout: Path, home: Path, repo: Path, mode: str = "plain"):
    env = os.environ.copy()
    env["PYTHONPATH"] = str((checkout / "naroth").resolve())
    env["HOME"] = str(home)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env["PROBE_REPO"] = str(repo)
    env["PROBE_MODE"] = mode
    env["PROBE_TARGET"] = "victim.py"
    env.update({k: v for k, v in git_env().items() if k.startswith("GIT_")})
    proc = subprocess.run(
        [sys.executable, "-B", "-c", PROBE],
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
        f"incomplete probe failed rc={proc.returncode} stderr={proc.stderr[-1500:]!r} stdout={proc.stdout[-900:]!r}",
    )
    try:
        return json.loads(lines[-1][len("__HOLDOUT_JSON__"):])
    except Exception as exc:
        raise base.CheckFailure(f"bad probe JSON: {exc!r}") from exc


def require_incomplete(data: dict, label: str, path: str):
    base.need(data.get("raised") is None,
              f"{label}: run raised {data.get('raised')}: {data.get('message')!r}")
    summary = data.get("summary") or {}
    base.need(summary.get("status") == "incomplete",
              f"{label}: status={summary.get('status')!r}, expected incomplete; summary={summary.get('summary_json','')[-1200:]}")
    base.need(path in str(summary.get("summary_json") or ""),
              f"{label}: summary does not name {path!r}: {summary.get('summary_json','')[-1200:]}")
    human = str(data.get("human") or "")
    base.need("incomplete" in human.lower(), f"{label}: human output lacks incomplete: {human[-1200:]!r}")
    base.need(path in human, f"{label}: human output does not name {path!r}: {human[-1500:]!r}")


def case_clean_ok(checkout: Path, tmp: Path):
    repo = make_repo(tmp, "clean-repo")
    home = tmp / "home"
    home.mkdir()
    data = probe_json(checkout, home, repo, "plain")
    base.need(data.get("raised") is None,
              f"clean repo raised {data.get('raised')}: {data.get('message')!r}")
    summary = data.get("summary") or {}
    base.need(summary.get("status") == "ok",
              f"clean repo status={summary.get('status')!r}, expected ok")
    base.need(summary.get("scan_incomplete") is False,
              f"clean repo scan_incomplete={summary.get('scan_incomplete')!r}")
    human = str(data.get("human") or "")
    base.need("status: ok" in human.lower(), f"clean human output lacks status ok: {human[-900:]!r}")
    return "PASS", "clean readable repo still reports status ok"


def case_permission_denied(checkout: Path, tmp: Path):
    repo = make_repo(tmp, "denied-repo")
    victim = repo / "victim.py"
    os.chmod(victim, 0o000)
    home = tmp / "home"
    home.mkdir()
    try:
        data = probe_json(checkout, home, repo, "plain")
    finally:
        os.chmod(victim, 0o600)
    require_incomplete(data, "permission denied", "victim.py")
    summary = data.get("summary") or {}
    scan = summary.get("scan") or {}
    reasons = json.dumps(scan)
    base.need("PermissionError" in reasons or "permission" in reasons.lower() or "read failed" in reasons.lower(),
              f"permission denied: scan lacks PermissionError/read failed reason: {reasons[-800:]}")
    return "PASS", "permission-denied file gives status incomplete and names victim.py"


def case_deleted_after_scan(checkout: Path, tmp: Path):
    repo = make_repo(tmp, "deleted-repo")
    home = tmp / "home"
    home.mkdir()
    data = probe_json(checkout, home, repo, "delete")
    base.need(data.get("mutated") is True, "deleted-after-scan probe did not unlink after ls-files")
    require_incomplete(data, "deleted after scan", "victim.py")
    summary = data.get("summary") or {}
    scan_text = json.dumps(summary.get("scan") or {})
    base.need("FileNotFoundError" in scan_text or "deleted" in scan_text.lower(),
              f"deleted-after-scan: scan lacks deleted reason: {scan_text[-800:]}")
    return "PASS", "file deleted after scan starts gives status incomplete and names victim.py"


def case_directory_named_py(checkout: Path, tmp: Path):
    repo = make_repo(tmp, "dir-repo")
    victim = repo / "victim.py"
    victim.unlink()
    victim.mkdir()
    (victim / "inside.txt").write_text("not python\n", encoding="utf-8")
    home = tmp / "home"
    home.mkdir()
    data = probe_json(checkout, home, repo, "plain")
    require_incomplete(data, "directory named .py", "victim.py")
    summary = data.get("summary") or {}
    scan_text = json.dumps(summary.get("scan") or {})
    base.need("not a regular file" in scan_text or "IsADirectoryError" in scan_text
              or "read failed" in scan_text,
              f"directory-named-py: scan lacks unreadable reason: {scan_text[-800:]}")
    return "PASS", "directory at a .py path gives status incomplete and names victim.py"


def case_symlink_loop(checkout: Path, tmp: Path):
    repo = make_repo(tmp, "symlink-repo")
    loop = repo / "loop.py"
    loop.symlink_to("loop.py")
    env = git_env()
    for args in (
        ["add", "-A"],
        ["-c", "user.name=Holdout Harness", "-c", "user.email=holdout@example.invalid",
         "commit", "-q", "-m", "symlink loop fixture"],
    ):
        proc = subprocess.run(
            ["git", *args], cwd=str(repo), env=env, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, check=False,
        )
        base.need(proc.returncode == 0, f"git {' '.join(args)} failed: {proc.stderr[-400:]!r}")
    home = tmp / "home"
    home.mkdir()
    data = probe_json(checkout, home, repo, "plain")
    require_incomplete(data, "symlink loop", "loop.py")
    return "PASS", "committed symlink loop gives status incomplete and names loop.py"


CASES = [
    ("B3_b8e_clean_repo_ok", case_clean_ok),
    ("B3_b8e_permission_denied", case_permission_denied),
    ("B3_b8e_deleted_after_scan", case_deleted_after_scan),
    ("B3_b8e_directory_named_py", case_directory_named_py),
    ("B3_b8e_symlink_loop", case_symlink_loop),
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
    with tempfile.TemporaryDirectory(prefix="selfdev-r45-b3-") as temp:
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
