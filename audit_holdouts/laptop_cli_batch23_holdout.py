#!/usr/bin/env python3
"""Hidden holdout checks for CLI batch 23 launch status panel.

Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_batch23_holdout.py --checkout <path>

All checks use disposable repositories and never edit the checkout. The
existing 81-case holdout is run unchanged as a regression check.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base

LEVELS = ("Simple", "Smart", "Super", "Ultra", "MAX")


def pre_prompt(out: str, level: str) -> str:
    marker = f"OMNIVARETH [{level}] > "
    if marker in out:
        return out.split(marker, 1)[0]
    had = "OMNIVARETH [" in out
    return out.split("OMNIVARETH [", 1)[0] if had else out


def flat(text: str) -> str:
    return " ".join(text.split())


def make_chat_repo(tmp: Path, home: Path, env: dict, name: str) -> tuple[Path, str]:
    repo = home / name
    home.mkdir(parents=True, exist_ok=True)
    base._chat_repo(repo, env)
    branch = subprocess.run(
        ["git", "branch", "--show-current"], cwd=str(repo), env=env,
        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    ).stdout.strip()
    return repo, branch


def hint_lines(out: str) -> list[str]:
    return [
        line for line in out.splitlines()
        if "/repos" in line and "/level" in line and "/help" in line
    ]


def check_launch_panel(out: str, level: str, repo: Path | None, state: str,
                       *, branch: str | None = None, tree: str | None = None) -> str:
    pre = pre_prompt(out, level)
    flat_pre = flat(pre)
    base.need("OMNIVARETH CHAT" in pre,
              f"{level}: no OMNIVARETH CHAT launch panel before prompt: {pre[-600:]!r}")
    base.need(re.search(r"(?i)\bnaroth coding CLI v[0-9]", flat_pre) is not None,
              f"{level}: launch panel did not show the Naroth CLI name and version")
    base.need(re.search(rf"(?i)\blevel\b\s*[:\-|]?\s*{re.escape(level)}", pre) is not None
              or f"LEVEL {level}" in pre,
              f"{level}: launch panel did not show exact level casing")
    base.need(re.search(rf"(?i)\bstate\b[^\n]{{0,120}}\b{re.escape(state)}\b", pre) is not None,
              f"{level}: launch panel did not show state {state}: {pre[-600:]!r}")
    if repo is None:
        base.need("repo: no repo yet" in flat_pre,
                  f"{level}: no-repo launch panel did not show 'repo: no repo yet'")
        base.need(not re.search(r"(?m)^.*\bgit:\s", pre),
                  f"{level}: no-repo launch panel showed a git line")
    else:
        base.need(f"repo name: {repo.name}" in flat_pre,
                  f"{level}: launch panel did not show repo name {repo.name}")
        base.need(str(repo.resolve()) in pre,
                  f"{level}: launch panel did not show repo path {repo.resolve()}")
        if branch:
            base.need(re.search(rf"(?i)\bbranch\s+{re.escape(branch)}\b", flat_pre) is not None,
                      f"{level}: launch panel did not show branch {branch}")
        if tree:
            base.need(re.search(rf"(?i)(?:tree|working tree)\s+{re.escape(tree)}\b", flat_pre) is not None,
                      f"{level}: launch panel did not show tree {tree}")
    hints = hint_lines(out)
    base.need(len(hints) == 1,
              f"{level}: expected exactly one hint line naming /repos, /level, and /help, got {len(hints)}")
    base.need("hint:" in hints[0].lower(), f"{level}: hint line lacks hint: label")
    return pre


def case_ready_explicit(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "outside"
    cwd.mkdir()
    env = base.chat_env(home)
    repo, branch = make_chat_repo(tmp, home, env, "ready-repo")
    proc = base.run_chat(
        checkout, home, cwd, "/status\n/exit\n",
        ("--repo", str(repo), "--level", "Smart"),
    )
    out, _err = base.check_chat_clean(proc)
    check_launch_panel(out, "Smart", repo, "ready", branch=branch, tree="clean")
    base.need("SESSION STATUS" in out or "STATUS //" in out,
              "/status did not work after the launch status panel")
    return "PASS", "launch panel shows repo name/path, clean branch, state, version, and hint"


def case_needs_config(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "outside"
    cwd.mkdir()
    env = base.chat_env(home)
    repo = home / "plain-repo"
    home.mkdir(parents=True, exist_ok=True)
    base._plain_repo(repo, env, "plain")
    branch = subprocess.run(
        ["git", "branch", "--show-current"], cwd=str(repo), env=env,
        text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    ).stdout.strip()
    proc = base.run_chat(
        checkout, home, cwd, "/exit\n",
        ("--repo", str(repo), "--level", "Smart"),
    )
    out, _err = base.check_chat_clean(proc)
    check_launch_panel(out, "Smart", repo, "needs-config", branch=branch, tree="clean")
    base.need("Traceback" not in out, "needs-config launch panel crashed")
    return "PASS", "launch panel reports needs-config with repo and git details"


def case_needs_repo(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "outside"
    home.mkdir()
    cwd.mkdir()
    proc = base.run_chat(checkout, home, cwd, "/exit\n", ("--level", "Ultra"))
    out, _err = base.check_chat_clean(proc)
    check_launch_panel(out, "Ultra", None, "needs-repo")
    base.need(re.search(r"(?i)/repo\s*<path>", out) is not None,
              "needs-repo launch panel gave no /repo <path> guidance")
    return "PASS", "launch panel reports needs-repo with no repo yet and guidance"


def case_auto_remembered(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "outside"
    cwd.mkdir()
    home.mkdir()
    env = base.chat_env(home)
    alpha, branch = make_chat_repo(tmp, home, env, "alpha-repo")
    make_chat_repo(tmp, home, env, "beta-repo")
    proc = base.run_chat(
        checkout, home, cwd, f"/repo {alpha}\n/exit\n",
        ("--level", "Smart",),
    )
    out, _err = base.check_chat_clean(proc)
    base.need(str(alpha.resolve()) in out, "first explicit repo was not selected")
    proc2 = base.run_chat(
        checkout, home, cwd, "/exit\n",
        ("--level", "Smart",),
    )
    out2, _err2 = base.check_chat_clean(proc2)
    check_launch_panel(out2, "Smart", alpha, "ready", branch=branch, tree="clean")
    return "PASS", "launch panel shows remembered repo name, path, branch, and hint"


def case_all_levels(checkout: Path, tmp: Path) -> str:
    titles = set()
    hints = set()
    git_lines = set()
    for level in LEVELS:
        level_home = tmp / f"home-{level}"
        cwd = tmp / f"cwd-{level}"
        cwd.mkdir()
        env = base.chat_env(level_home)
        repo, branch = make_chat_repo(tmp, level_home, env, f"{level}-repo")
        proc = base.run_chat(
            checkout, level_home, cwd, "/exit\n",
            ("--repo", str(repo), "--level", level),
        )
        out, _err = base.check_chat_clean(proc)
        pre = check_launch_panel(out, level, repo, "ready", branch=branch, tree="clean")
        if level == "MAX":
            base.need("MAX" in pre, "MAX launch panel does not include MAX")
            base.need("level: Max" not in pre and "level: max" not in pre,
                      "MAX launch panel has wrong level casing")
        title_lines = [
            line for line in out.splitlines()
            if "OMNIVARETH CHAT" in line
        ]
        titles.add(title_lines[0] if title_lines else "")
        hints.add(hint_lines(out)[0])
        git_lines.add(next((line for line in pre.splitlines() if "git:" in line), ""))
    base.need(len(titles) == 5, f"launch panel title is not distinct in all five levels: {titles!r}")
    base.need(len(hints) == 5, f"launch panel hint is not distinct in all five levels: {hints!r}")
    base.need(len(git_lines) >= 4, f"launch panel git wording is not voiced per level: {git_lines!r}")
    return "PASS", "launch panel has level-voiced title, git line, and hint across all five levels"


def case_dirty_and_fallbacks(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "outside"
    cwd.mkdir()
    env = base.chat_env(home)
    repo, branch = make_chat_repo(tmp, home, env, "dirty-repo")
    calc = repo / "calc.py"
    calc.write_text(calc.read_text(encoding="utf-8") + "# local edit\n", encoding="utf-8")
    proc = base.run_chat(
        checkout, home, cwd, "/exit\n",
        ("--repo", str(repo), "--level", "Super"),
    )
    out, _err = base.check_chat_clean(proc)
    check_launch_panel(out, "Super", repo, "ready", branch=branch, tree="dirty")
    flat_pre = flat(pre_prompt(out, "Super"))
    base.need(re.search(r"(?i)(?:tree|working tree)\s+clean\b", flat_pre) is None,
              "dirty repo launch panel also claimed clean tree")

    probe = tmp / "b23_git_fallback_probe.py"
    probe.write_text(base.block(
        '''
        import json, sys, tempfile
        from pathlib import Path
        from unittest import mock

        checkout_text, work_text = sys.argv[1:3]
        sys.path.insert(0, str(Path(checkout_text) / "naroth"))
        from naroth_cli import chat

        work = Path(work_text)
        non_git = work / "non-git"
        non_git.mkdir(parents=True, exist_ok=True)
        gone = work / "gone-repo"
        results = {}
        results["non_git"] = chat.launch_git_status(non_git)
        results["gone"] = chat.launch_git_status(gone)
        results["none"] = chat.launch_git_status(None)

        repo = work / "real-repo"
        repo.mkdir()
        import subprocess
        env = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory", "GIT_CONFIG_VALUE_0": "*", "PATH": "/usr/local/bin:/usr/bin:/bin"}
        subprocess.run(["git", "init", "-q"], cwd=str(repo), env=env, check=True)
        subprocess.run(["git", "add", "-A"], cwd=str(repo), env=env, check=True)
        subprocess.run(["git", "-c", "user.name=P", "-c", "user.email=p@example.invalid", "commit", "-q", "--allow-empty", "-m", "x"], cwd=str(repo), env=env, check=True)
        with mock.patch.object(chat.shutil, "which", return_value=None):
            results["missing_git"] = chat.launch_git_status(repo)
        timeout = subprocess.TimeoutExpired(["git"], chat.LAUNCH_GIT_TIMEOUT)
        with mock.patch.object(chat.subprocess, "run", side_effect=timeout):
            results["timeout"] = chat.launch_git_status(repo)
        print(json.dumps(results))
        ''',
    ), encoding="utf-8")
    work = tmp / "probe-work"
    work.mkdir()
    probe_proc = subprocess.run(
        [sys.executable, "-B", str(probe), str(checkout), str(work)],
        cwd=str(tmp), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60, check=False,
    )
    base.need(probe_proc.returncode == 0,
              f"fallback probe rc={probe_proc.returncode} stderr={probe_proc.stderr[-400:]!r}")
    try:
        data = json.loads(probe_proc.stdout.strip().splitlines()[-1])
    except Exception as exc:
        raise base.CheckFailure(f"fallback probe output not JSON: {probe_proc.stdout[-300:]!r} ({exc})")
    base.need(data.get("non_git", {}).get("status") == "not-git",
              f"non-Git folder status wrong: {data.get('non_git')}")
    base.need(data.get("gone", {}).get("status") == "path-gone",
              f"gone path status wrong: {data.get('gone')}")
    base.need(data.get("none", {}).get("status") == "none",
              f"no-repo status wrong: {data.get('none')}")
    base.need(data.get("missing_git", {}).get("status") == "missing-git",
              f"missing git status wrong: {data.get('missing_git')}")
    base.need(data.get("timeout", {}).get("status") == "unavailable",
              f"git timeout status wrong: {data.get('timeout')}")
    return "PASS", "launch panel shows dirty tree and bounded non-git/gone/missing-git/timeout fallbacks"


CASES = [
    ("B23_01_launch_panel_ready_explicit", case_ready_explicit),
    ("B23_02_launch_panel_needs_config", case_needs_config),
    ("B23_03_launch_panel_needs_repo", case_needs_repo),
    ("B23_04_launch_panel_auto_remembered", case_auto_remembered),
    ("B23_05_launch_panel_all_levels", case_all_levels),
    ("B23_06_launch_panel_dirty_and_fallbacks", case_dirty_and_fallbacks),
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
    with tempfile.TemporaryDirectory(prefix="cli-batch23-holdout-") as temp:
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
