#!/usr/bin/env python3
"""Holdout for the scanner unanalyzable batch at aae1f47.

Written before the target checkout was run. Run from the audit workspace:

    python3 -B audit_holdouts/selfdev_unanalyzable_holdout.py --checkout <path>

Cases:
- Binary .py file: unanalyzable with path and reason, other file analyzed.
- Invalid UTF-8 .py file: unanalyzable with path and reason.
- Oversized .py file: unanalyzable with path and size-cap reason.
- Valid UTF-8 file that fails to parse: unanalyzable with path and parser reason.
- File that changes size between listing and reading (grows over the cap after
  git ls-files): unanalyzable with path and size-cap reason, never skipped or fatal.
- File deleted after listing and before read: unanalyzable with deleted reason.
- Run summary says incomplete in discover, selfdev, and human output.
- Unexpected inventory exception goes to the failed bucket without aborting.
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
MAX_FILE = 262144


def git_env():
    env = os.environ.copy()
    env.setdefault("GIT_CONFIG_COUNT", "1")
    env.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    env.setdefault("GIT_CONFIG_VALUE_0", "*")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def make_repo(root: Path, name: str, files: dict[str, bytes]) -> Path:
    repo = root / name
    repo.mkdir(parents=True, exist_ok=True)
    payload = {
        ".naroth.json": TEST_CONFIG.encode("utf-8"),
        "calc.py": b"def add(a, b):\n    return a + b\n",
        **files,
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
        base.need(
            proc.returncode == 0,
            f"git {' '.join(args)} failed in {repo}: {proc.stderr[-400:]!r}",
        )
    return repo


def probe_json(checkout: Path, code: str, env_extra: dict, home: Path):
    env = os.environ.copy()
    env["PYTHONPATH"] = str((checkout / "naroth").resolve())
    env["HOME"] = str(home)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    env.update(env_extra)
    proc = subprocess.run(
        [sys.executable, "-B", "-c", code],
        cwd=str(checkout / "naroth"),
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=180,
        check=False,
    )
    base.need(
        proc.returncode == 0 and "Traceback" not in proc.stderr,
        f"scan probe failed: rc={proc.returncode} stderr={proc.stderr[-1200:]!r}",
    )
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception as exc:
        raise base.CheckFailure(
            f"scan probe did not print JSON: {exc!r}; stdout={proc.stdout[-900:]!r}"
        ) from exc


SCAN_PROBE = r'''
import json, os
from pathlib import Path
from naroth_cli import native_planner

repo = Path(os.environ["PROBE_REPO"])
result = native_planner.discover(
    repo, test_command=["python3", "-B", "-m", "unittest", "-q"],
)
scan = result.get("scan") or {}
print(json.dumps({
    "scanned_files": result.get("scanned_files"),
    "analyzable": result.get("analyzable"),
    "unanalyzable": result.get("unanalyzable"),
    "failed": result.get("failed"),
    "scan_incomplete": result.get("scan_incomplete"),
    "scan": {
        "scanned_files": scan.get("scanned_files"),
        "analyzable": scan.get("analyzable"),
        "unanalyzable": scan.get("unanalyzable"),
        "failed": scan.get("failed"),
        "incomplete": scan.get("incomplete"),
        "unanalyzable_files": scan.get("unanalyzable_files"),
        "failed_files": scan.get("failed_files"),
    },
    "defect_count": len(result.get("defects") or []),
}))
'''

SIZE_CHANGE_PROBE = r'''
import json, os
from pathlib import Path
from unittest import mock
from naroth_cli import native_planner, repo as repo_mod

repo = Path(os.environ["PROBE_REPO"])
mutated = {"done": False}
target = repo / os.environ["PROBE_FILE"]
orig_git = repo_mod.git

def fake_git(work, *args, **kwargs):
    result = orig_git(work, *args, **kwargs)
    if not mutated["done"] and any(str(arg) == "ls-files" for arg in args):
        mutated["done"] = True
        target.write_bytes(b"# " + b"x" * (repo_mod.MAX_FILE + 5000))
    return result

with mock.patch.object(native_planner.repo, "git", side_effect=fake_git):
    result = native_planner.discover(
        repo, test_command=["python3", "-B", "-m", "unittest", "-q"],
    )
scan = result.get("scan") or {}
print(json.dumps({
    "mutated": mutated["done"],
    "analyzable": result.get("analyzable"),
    "unanalyzable": result.get("unanalyzable"),
    "failed": result.get("failed"),
    "scan_incomplete": result.get("scan_incomplete"),
    "incomplete": scan.get("incomplete"),
    "entries": scan.get("unanalyzable_files"),
    "failed_files": scan.get("failed_files"),
}))
'''

DELETE_PROBE = r'''
import json, os
from pathlib import Path
from unittest import mock
from naroth_cli import native_planner, repo as repo_mod

repo = Path(os.environ["PROBE_REPO"])
mutated = {"done": False}
target = repo / os.environ["PROBE_FILE"]
orig_git = repo_mod.git

def fake_git(work, *args, **kwargs):
    result = orig_git(work, *args, **kwargs)
    if not mutated["done"] and any(str(arg) == "ls-files" for arg in args):
        mutated["done"] = True
        target.unlink()
    return result

with mock.patch.object(native_planner.repo, "git", side_effect=fake_git):
    result = native_planner.discover(
        repo, test_command=["python3", "-B", "-m", "unittest", "-q"],
    )
scan = result.get("scan") or {}
print(json.dumps({
    "mutated": mutated["done"],
    "analyzable": result.get("analyzable"),
    "unanalyzable": result.get("unanalyzable"),
    "incomplete": scan.get("incomplete"),
    "entries": scan.get("unanalyzable_files"),
}))
'''

INVENTORY_PROBE = r'''
import json, os
from pathlib import Path
from unittest import mock
from naroth_cli import native_planner

repo = Path(os.environ["PROBE_REPO"])
orig_inventory = native_planner.project_structure.inventory

def fake_inventory(raw_bytes, name):
    if str(name).endswith("surprise.py"):
        raise RuntimeError("synthetic inventory probe")
    return orig_inventory(raw_bytes, name)

with mock.patch.object(
    native_planner.project_structure, "inventory", side_effect=fake_inventory,
):
    result = native_planner.discover(
        repo, test_command=["python3", "-B", "-m", "unittest", "-q"],
    )
scan = result.get("scan") or {}
print(json.dumps({
    "analyzable": result.get("analyzable"),
    "unanalyzable": result.get("unanalyzable"),
    "failed": result.get("failed"),
    "scan_incomplete": result.get("scan_incomplete"),
    "incomplete": scan.get("incomplete"),
    "failed_files": scan.get("failed_files"),
}))
'''

SUMMARY_PROBE = r'''
import json, os
from pathlib import Path
from naroth_cli import native_planner, selfdev

repo = Path(os.environ["PROBE_REPO"])
disc = native_planner.discover(
    repo, test_command=["python3", "-B", "-m", "unittest", "-q"],
)
summary = selfdev.run_selfdev(repo, level="MAX", full_access=True)
human = selfdev.format_human(summary)
scan = summary.get("scan") or {}
dscan = disc.get("scan") or {}
print(json.dumps({
    "disc": {
        "analyzable": disc.get("analyzable"),
        "unanalyzable": disc.get("unanalyzable"),
        "failed": disc.get("failed"),
        "scan_incomplete": disc.get("scan_incomplete"),
        "scan_unanalyzable": dscan.get("unanalyzable"),
        "scan_incomplete_flag": dscan.get("incomplete"),
    },
    "summary": {
        "analyzable": summary.get("analyzable"),
        "unanalyzable": summary.get("unanalyzable"),
        "failed": summary.get("failed"),
        "scan_incomplete": summary.get("scan_incomplete"),
        "scan_unanalyzable": scan.get("unanalyzable"),
        "scan_incomplete_flag": scan.get("incomplete"),
        "entries": scan.get("unanalyzable_files"),
    },
    "human": human,
}))
'''


def require_entry(data: dict, path: str, needles=()):
    entries = data.get("entries") or data.get("unanalyzable_files") or []
    match = [item for item in entries if item.get("path") == path]
    base.need(len(match) == 1, f"unanalyzable entry for {path!r} count={len(match)}: {entries!r}")
    item = match[0]
    base.need(item.get("outcome") == "unanalyzable", f"{path} outcome={item.get('outcome')!r}")
    reason = str(item.get("reason") or "")
    base.need(bool(reason.strip()), f"{path} has empty reason")
    for needle in needles:
        base.need(
            needle.lower() in reason.lower(),
            f"{path} reason {reason!r} lacks {needle!r}",
        )
    return item


def case_binary(checkout: Path, tmp: Path):
    repo = make_repo(
        tmp, "binary", {"binary.py": b"def broken():\n    return '\x00'\n"},
    )
    data = probe_json(checkout, SCAN_PROBE, {"PROBE_REPO": str(repo)}, tmp / "home")
    base.need(data.get("analyzable") == 1, f"analyzable={data.get('analyzable')}: {data!r}")
    base.need(data.get("unanalyzable") == 1, f"unanalyzable={data.get('unanalyzable')}: {data!r}")
    base.need(data.get("failed") == 0, f"failed={data.get('failed')}: {data!r}")
    base.need(data.get("scan_incomplete") is True, f"scan_incomplete={data.get('scan_incomplete')!r}")
    base.need((data.get("scan") or {}).get("incomplete") is True, "scan.incomplete is not True")
    entry = require_entry(data.get("scan") or {}, "binary.py", ("binary",))
    return "PASS", f"binary.py is unanalyzable: {entry['reason']}"


def case_invalid_utf8(checkout: Path, tmp: Path):
    repo = make_repo(
        tmp, "utf8", {"bad_utf8.py": b"def broken():\n    return '\xff'\n"},
    )
    data = probe_json(checkout, SCAN_PROBE, {"PROBE_REPO": str(repo)}, tmp / "home")
    base.need(data.get("analyzable") == 1, f"analyzable={data.get('analyzable')}: {data!r}")
    base.need(data.get("unanalyzable") == 1, f"unanalyzable={data.get('unanalyzable')}: {data!r}")
    base.need(data.get("scan_incomplete") is True, "scan is not incomplete")
    entry = require_entry(data.get("scan") or {}, "bad_utf8.py", ("UTF-8", "UnicodeDecodeError"))
    return "PASS", f"bad_utf8.py is unanalyzable: {entry['reason']}"


def case_oversized(checkout: Path, tmp: Path):
    big = b"# " + b"x" * (MAX_FILE + 100)
    repo = make_repo(tmp, "oversized", {"big.py": big})
    data = probe_json(checkout, SCAN_PROBE, {"PROBE_REPO": str(repo)}, tmp / "home")
    base.need(data.get("analyzable") == 1, f"analyzable={data.get('analyzable')}: {data!r}")
    base.need(data.get("unanalyzable") == 1, f"unanalyzable={data.get('unanalyzable')}: {data!r}")
    base.need(data.get("scan_incomplete") is True, "scan is not incomplete")
    entry = require_entry(
        data.get("scan") or {}, "big.py", ("size cap", str(MAX_FILE)),
    )
    return "PASS", f"big.py is unanalyzable: {entry['reason']}"


def case_valid_utf8_parse_error(checkout: Path, tmp: Path):
    repo = make_repo(
        tmp, "parse", {"broken.py": b"def broken(:\n    return 1\n"},
    )
    data = probe_json(checkout, SCAN_PROBE, {"PROBE_REPO": str(repo)}, tmp / "home")
    base.need(data.get("analyzable") == 1, f"analyzable={data.get('analyzable')}: {data!r}")
    base.need(data.get("unanalyzable") == 1, f"unanalyzable={data.get('unanalyzable')}: {data!r}")
    base.need(data.get("failed") == 0, f"failed={data.get('failed')}: {data!r}")
    base.need(data.get("scan_incomplete") is True, "scan is not incomplete")
    entry = require_entry(
        data.get("scan") or {}, "broken.py", ("parser rejected", "syntax"),
    )
    return "PASS", f"broken.py is unanalyzable: {entry['reason']}"


def case_size_changes_between_listing_and_reading(checkout: Path, tmp: Path):
    repo = make_repo(
        tmp, "size-change", {"shrink.py": b"def shrink():\n    return 1\n"},
    )
    data = probe_json(
        checkout, SIZE_CHANGE_PROBE,
        {"PROBE_REPO": str(repo), "PROBE_FILE": "shrink.py"},
        tmp / "home",
    )
    base.need(data.get("mutated") is True, "size-change fixture did not trigger after ls-files")
    base.need(data.get("analyzable") == 1, f"analyzable={data.get('analyzable')}: {data!r}")
    base.need(data.get("unanalyzable") == 1, f"unanalyzable={data.get('unanalyzable')}: {data!r}")
    base.need(data.get("incomplete") is True, "scan is not incomplete")
    entry = require_entry(data, "shrink.py", ("size cap", str(MAX_FILE)))
    return "PASS", f"size change recorded unanalyzable: {entry['reason']}"


def case_deleted_between_listing_and_reading(checkout: Path, tmp: Path):
    repo = make_repo(
        tmp, "deleted", {"deleted.py": b"def deleted():\n    return 1\n"},
    )
    data = probe_json(
        checkout, DELETE_PROBE,
        {"PROBE_REPO": str(repo), "PROBE_FILE": "deleted.py"},
        tmp / "home",
    )
    base.need(data.get("mutated") is True, "delete fixture did not trigger after ls-files")
    base.need(data.get("analyzable") == 1, f"analyzable={data.get('analyzable')}: {data!r}")
    base.need(data.get("unanalyzable") == 1, f"unanalyzable={data.get('unanalyzable')}: {data!r}")
    base.need(data.get("incomplete") is True, "scan is not incomplete")
    entry = require_entry(data, "deleted.py", ("deleted",))
    return "PASS", f"deleted-after-listing recorded unanalyzable: {entry['reason']}"


def case_inventory_exception_failed_bucket(checkout: Path, tmp: Path):
    repo = make_repo(
        tmp, "inventory", {"surprise.py": b"def surprise():\n    return 1\n"},
    )
    data = probe_json(checkout, INVENTORY_PROBE, {"PROBE_REPO": str(repo)}, tmp / "home")
    base.need(data.get("analyzable") == 1, f"analyzable={data.get('analyzable')}: {data!r}")
    base.need(data.get("failed") == 1, f"failed={data.get('failed')}: {data!r}")
    base.need(data.get("unanalyzable") == 0, f"unanalyzable={data.get('unanalyzable')}: {data!r}")
    base.need(data.get("scan_incomplete") is True, "scan is not incomplete")
    entries = data.get("failed_files") or []
    match = [item for item in entries if item.get("path") == "surprise.py"]
    base.need(len(match) == 1, f"failed entry for surprise.py missing: {entries!r}")
    item = match[0]
    base.need(item.get("outcome") == "failed", f"outcome={item.get('outcome')!r}")
    reason = str(item.get("reason") or "")
    base.need("RuntimeError" in reason and "synthetic inventory probe" in reason,
              f"failed reason lacks exception text: {reason!r}")
    return "PASS", f"inventory exception stays in failed bucket: {reason}"


def case_summary_incomplete(checkout: Path, tmp: Path):
    repo = make_repo(
        tmp, "summary",
        {
            "binary.py": b"def broken():\n    return '\x00'\n",
            "broken.py": b"def broken(:\n    return 1\n",
        },
    )
    data = probe_json(checkout, SUMMARY_PROBE, {"PROBE_REPO": str(repo)}, tmp / "home")
    disc = data.get("disc") or {}
    base.need(disc.get("analyzable") == 1, f"discover analyzable={disc.get('analyzable')}: {disc!r}")
    base.need(disc.get("unanalyzable") == 2, f"discover unanalyzable={disc.get('unanalyzable')}: {disc!r}")
    base.need(disc.get("failed") == 0, f"discover failed={disc.get('failed')}: {disc!r}")
    base.need(disc.get("scan_incomplete") is True, "discover scan_incomplete is not True")
    summary = data.get("summary") or {}
    base.need(summary.get("analyzable") == 1, f"summary analyzable={summary.get('analyzable')}: {summary!r}")
    base.need(summary.get("unanalyzable") == 2, f"summary unanalyzable={summary.get('unanalyzable')}: {summary!r}")
    base.need(summary.get("failed") == 0, f"summary failed={summary.get('failed')}: {summary!r}")
    base.need(summary.get("scan_incomplete") is True, "summary scan_incomplete is not True")
    base.need(summary.get("scan_incomplete_flag") is True, "summary scan.incomplete is not True")
    human = str(data.get("human") or "")
    base.need(
        "scan incomplete: analyzable=1 | unanalyzable=2 | failed=0" in human,
        f"human output lacks scan incomplete line: {human[-1200:]!r}",
    )
    base.need("unanalyzable binary.py:" in human, f"human lacks binary path: {human[-1200:]!r}")
    base.need("unanalyzable broken.py:" in human, f"human lacks parser path: {human[-1200:]!r}")
    return "PASS", "discover, selfdev summary, and human output all say scan incomplete with paths"


CASES = [
    ("UN1_binary_python_file_unanalyzable", case_binary),
    ("UN2_invalid_utf8_python_file_unanalyzable", case_invalid_utf8),
    ("UN3_oversized_python_file_unanalyzable", case_oversized),
    ("UN4_valid_utf8_parse_error_unanalyzable", case_valid_utf8_parse_error),
    ("UN5_size_changes_between_listing_and_reading", case_size_changes_between_listing_and_reading),
    ("UN6_deleted_between_listing_and_reading", case_deleted_between_listing_and_reading),
    ("UN7_inventory_exception_failed_bucket", case_inventory_exception_failed_bucket),
    ("UN8_run_summary_says_incomplete", case_summary_incomplete),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True)
    args = parser.parse_args()
    checkout = Path(args.checkout).resolve()
    os.environ.setdefault("GIT_CONFIG_COUNT", "1")
    os.environ.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    os.environ.setdefault("GIT_CONFIG_VALUE_0", "*")
    results = []
    with tempfile.TemporaryDirectory(prefix="selfdev-unanalyzable-holdout-") as temp:
        root = Path(temp)
        for index, (cid, func) in enumerate(CASES, 1):
            case_tmp = root / f"case-{index:02d}"
            case_tmp.mkdir()
            (case_tmp / "home").mkdir()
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
