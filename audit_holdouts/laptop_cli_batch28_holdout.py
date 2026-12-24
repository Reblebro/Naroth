#!/usr/bin/env python3
"""Hidden holdout checks for CLI batch 28 /init.

Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_batch28_holdout.py --checkout <path>

The holdout creates disposable repositories and never edits the checkout.
The instruction filename is discovered from the file that /init writes.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base

LEVELS = ("Simple", "Smart", "Super", "Ultra", "MAX")
MARKER = "AUDIT-INSTRUCTION-MARKER-7391"


def git_text(repo: Path, args: list[str], env: dict) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=str(repo), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    return proc.stdout


def repo_state(repo: Path, env: dict) -> dict:
    return {
        "files": base.snapshot_files(repo),
        "head": git_text(repo, ["rev-parse", "HEAD"], env).strip(),
        "status": git_text(repo, ["status", "--porcelain=v1", "--untracked-files=all"], env),
    }


def make_repo(tmp: Path, home: Path, env: dict, name: str) -> Path:
    repo = home / name
    home.mkdir(parents=True, exist_ok=True)
    calc = "def add(a, b):\n    return a + b\n"
    test = (
        "import unittest\n"
        "from calc import add\n\n"
        "class AddTests(unittest.TestCase):\n"
        "    def test_two_three(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n"
    )
    base.init_repo(repo, base.fixture(calc, test), env)
    return repo


def check_clean(proc, label: str) -> str:
    out, _err = base.check_chat_clean(proc)
    base.need("\r" not in out, f"{label}: plain output contains carriage return")
    return out


def source_unchanged(before: dict, after: dict, label: str, allowed_new: str = "") -> None:
    base.need(before["head"] == after["head"], f"{label}: HEAD changed")
    for path, content in before["files"].items():
        base.need(path in after["files"], f"{label}: existing file disappeared: {path}")
        base.need(after["files"][path] == content,
                  f"{label}: existing file changed: {path}")
    extra = sorted(set(after["files"]) - set(before["files"]))
    if allowed_new:
        allowed = {allowed_new}
    else:
        allowed = set()
    base.need(set(extra) <= allowed,
              f"{label}: unexpected new files {extra!r}; allowed={sorted(allowed)!r}")


def find_instruction(repo: Path, before: dict, after: dict) -> Path:
    new_files = sorted(set(after["files"]) - set(before["files"]))
    base.need(len(new_files) == 1,
              f"/init should create one instruction file; created {new_files!r}")
    path = repo / new_files[0]
    base.need(path.is_file(), f"instruction file is not a regular file: {path}")
    base.need(path.suffix.lower() in (".md", ".txt") or "instruction" in path.name.lower()
              or "agent" in path.name.lower() or "readme" in path.name.lower(),
              f"unexpected instruction file name: {path.name}")
    return path


def load_instruction(checkout: Path, home: Path, cwd: Path, repo: Path, level: str = "Smart"):
    env = base.chat_env(home)
    proc = base.run_chat(
        checkout, home, cwd,
        "/status\n/exit\n",
        ("--repo", str(repo), "--level", level),
    )
    return check_clean(proc, f"load instruction {level}"), env


def case_init_write_and_status_absent(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "init-write-repo")
    before = repo_state(repo, env)
    # When NAROTH.md is absent, /status keeps its normal lines and has no instruction line.
    proc0 = base.run_chat(
        checkout, home, cwd,
        "/status\n/exit\n",
        ("--repo", str(repo), "--level", "Smart"),
    )
    out0 = check_clean(proc0, "status absent")
    base.need("level: Smart" in out0, f"/status lost its normal content when absent: {out0[-800:]!r}")
    base.need("loaded as session context" not in out0.lower(),
              f"/status claims a loaded instruction file when absent: {out0[-800:]!r}")
    base.need(not re.search(r"(?i)(?:^|\n)\s*instruction:\s*NAROTH\.md", out0),
              f"/status printed an instruction line when absent: {out0[-800:]!r}")
    proc = base.run_chat(
        checkout, home, cwd,
        "/init\n/status\n/exit\n",
        ("--repo", str(repo), "--level", "Smart"),
    )
    out = check_clean(proc, "init write")
    base.need("unknown command" not in out.lower(), "/init is still unknown")
    after = repo_state(repo, env)
    inst = find_instruction(repo, before, after)
    base.need(inst.name == "NAROTH.md", f"/init wrote {inst.name}, expected NAROTH.md")
    rel = inst.relative_to(repo).as_posix()
    source_unchanged(before, after, "/init write", allowed_new=rel)
    content = inst.read_text(encoding="utf-8")
    lines = content.splitlines()
    base.need(content.strip(), "/init wrote an empty instruction file")
    base.need(len(lines) < 40, f"/init file has {len(lines)} lines (under-40 limit is 39 or fewer)")
    base.need(re.search(r"(?i)test|calc|project|repo|instruction", content) is not None,
              f"/init content looks unrelated to the repo: {content[:300]!r}")
    for heading in ("## What this project is", "## Entry points",
                    "## How to run the tests", "## Conventions"):
        base.need(heading in content, f"/init content missing section {heading!r}: {content[:400]!r}")
    base.need(re.search(r"(?i)instruction", out) is not None,
              "/init output does not mention instructions")
    # Status after /init must report the instruction file as present/loaded.
    present_lines = [line for line in out.splitlines() if re.search(r"(?i)instruction", line)]
    base.need(any(re.search(r"(?i)(loaded|present|written|found|ready|ok|active)", line)
                  for line in present_lines),
              f"/status does not report loaded instructions: {present_lines[:6]!r}")
    base.need(re.search(r"(?i)instruction:\s*NAROTH\.md loaded as session context", out) is not None,
              f"/status does not show the loaded instruction line: {present_lines[:6]!r}")
    return "PASS", f"/init writes {rel} with <40 lines, absent status is unchanged, and source files stay unchanged"


def case_help_and_status_all_levels(checkout: Path, tmp: Path) -> str:
    for level in LEVELS:
        case_tmp = tmp / level
        case_tmp.mkdir()
        home = case_tmp / "home"
        cwd = case_tmp / "cwd"
        home.mkdir()
        cwd.mkdir()
        env = base.chat_env(home)
        repo = make_repo(case_tmp, home, env, f"init-{level}-repo")
        before = repo_state(repo, env)
        proc = base.run_chat(
            checkout, home, cwd,
            "/help\n/status\n/exit\n",
            ("--repo", str(repo), "--level", level),
        )
        out = check_clean(proc, f"help/status absent {level}")
        base.need("unknown command" not in out.lower(), f"/init or /help unknown at {level}")
        base.need(re.search(r"/init\b", out) is not None, f"/help does not list /init at {level}")
        base.need("loaded as session context" not in out.lower(),
                  f"absent launch shows a loaded instruction line at {level}: {out[-900:]!r}")
        base.need(not re.search(r"(?i)(?:^|\n)\s*instruction:\s*NAROTH\.md", out),
                  f"absent status prints an instruction line at {level}: {out[-900:]!r}")
        base.need(f"level: {level}" in out, f"/status lost level {level}")
        after = repo_state(repo, env)
        base.need(before == after, f"help/status changed repo at {level}")
    return "PASS", "/help lists /init and absent /status stays unchanged in all five levels"


def case_overwrite_no_and_yes(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "init-overwrite-repo")
    before = repo_state(repo, env)
    proc = base.run_chat(
        checkout, home, cwd,
        "/init\n/exit\n",
        ("--repo", str(repo), "--level", "Smart"),
    )
    check_clean(proc, "seed init")
    after_seed = repo_state(repo, env)
    inst = find_instruction(repo, before, after_seed)
    rel = inst.relative_to(repo).as_posix()
    source_unchanged(before, after_seed, "seed init", allowed_new=rel)
    long_text = f"{MARKER} OLD CONTENT\n" + "".join(f"old line {i}\n" for i in range(1, 61))
    inst.write_text(long_text, encoding="utf-8")
    proc_no = base.run_chat(
        checkout, home, cwd,
        "/init\nno\n/exit\n",
        ("--repo", str(repo), "--level", "Smart"),
    )
    out_no = check_clean(proc_no, "init overwrite no")
    base.need(re.search(r"(?i)\b(overwrite|already\s+exists|replace|exists)\b", out_no) is not None,
              f"/init on existing file did not ask about overwrite: {out_no[-1000:]!r}")
    base.need(inst.read_text(encoding="utf-8") == long_text,
              "/init with 'no' changed the existing instruction file")
    proc_yes = base.run_chat(
        checkout, home, cwd,
        "/init\nyes\n/exit\n",
        ("--repo", str(repo), "--level", "Smart"),
    )
    out_yes = check_clean(proc_yes, "init overwrite yes")
    new_text = inst.read_text(encoding="utf-8")
    base.need(MARKER not in new_text and new_text.strip(),
              "/init with 'yes' did not overwrite the old instruction file")
    base.need(len(new_text.splitlines()) < 40,
              f"/init overwrite file has {len(new_text.splitlines())} lines (under-40 limit is 39 or fewer)")
    for heading in ("## What this project is", "## Entry points",
                    "## How to run the tests", "## Conventions"):
        base.need(heading in new_text, f"/init overwrite content missing section {heading!r}")
    base.need(re.search(r"(?i)(written|wrote|saved|updated|replaced|overwrote|created|ready)", out_yes) is not None,
              f"/init with 'yes' gave no write confirmation: {out_yes[-1000:]!r}")
    after_yes = repo_state(repo, env)
    source_unchanged(before, after_yes, "init overwrite yes", allowed_new=rel)
    base.need(after_yes["files"][rel] == new_text, "instruction file snapshot mismatch")
    return "PASS", "/init refuses overwrite on no and overwrites <40 lines on yes without changing source files"


def case_instruction_loaded_at_launch(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "cwd"
    home.mkdir()
    cwd.mkdir()
    env = base.chat_env(home)
    repo = make_repo(tmp, home, env, "init-load-repo")
    before = repo_state(repo, env)
    proc = base.run_chat(
        checkout, home, cwd,
        "/init\n/exit\n",
        ("--repo", str(repo), "--level", "Smart"),
    )
    check_clean(proc, "seed init load")
    after_seed = repo_state(repo, env)
    inst = find_instruction(repo, before, after_seed)
    rel = inst.relative_to(repo).as_posix()
    custom = (
        f"{MARKER}\n"
        "Use unittest and keep edits small.\n"
        "Run the project tests before finishing.\n"
    )
    inst.write_text(custom, encoding="utf-8")
    out, _env = load_instruction(checkout, home, cwd, repo, "Ultra")
    base.need("unknown command" not in out.lower(), "/init or /status is unknown")
    inst_lines = [line for line in out.splitlines() if re.search(r"(?i)instruction", line)]
    base.need(inst_lines, f"launch /status has no instruction line: {out[-900:]!r}")
    expected_line = f"instruction: NAROTH.md loaded as session context ({len(custom.splitlines())} lines)"
    base.need(expected_line in out,
              f"launch did not print {expected_line!r}: {inst_lines[:6]!r}")
    base.need(MARKER not in out or MARKER in custom,
              "launch did not keep the custom instruction content")
    base.need(inst.read_text(encoding="utf-8") == custom,
              "launch changed the instruction file")
    after_load = repo_state(repo, env)
    source_unchanged(before, after_load, "load at launch", allowed_new=rel)
    base.need(after_load["files"][rel] == custom, "launch source/file snapshot mismatch")
    return "PASS", f"launch loads the instruction file {rel} and reports it without changing repo files"


CASES = [
    ("B28_01_init_write_status_absent", case_init_write_and_status_absent),
    ("B28_02_help_status_all_levels", case_help_and_status_all_levels),
    ("B28_03_overwrite_no_and_yes", case_overwrite_no_and_yes),
    ("B28_04_instruction_loaded_at_launch", case_instruction_loaded_at_launch),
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
    with tempfile.TemporaryDirectory(prefix="cli-batch28-holdout-") as temp:
        root = Path(temp)
        for index, (cid, func) in enumerate(CASES, 1):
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
