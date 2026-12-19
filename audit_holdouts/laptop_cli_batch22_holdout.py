#!/usr/bin/env python3
"""Hidden holdout checks for CLI batch 22 repository list and selection.

Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_batch22_holdout.py --checkout <path>

This is separate from the 81-case holdout so that the existing cases can be
run unchanged as a regression check. All checks use disposable repositories
and never edit the checkout.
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


def make_repos(tmp: Path, home: Path, env: dict, *, chat: bool = False) -> dict[str, Path]:
    home.mkdir(parents=True, exist_ok=True)
    repos = {
        "alpha": home / "alpha-repo",
        "beta": home / "beta-repo",
    }
    for index, (label, repo) in enumerate(repos.items(), 1):
        if chat:
            base._chat_repo(repo, env)
        else:
            base._plain_repo(repo, env, f"{label}-repo-{index}")
    return repos


def parse_indexed_path(out: str, repo: Path) -> int | None:
    resolved = str(repo.resolve())
    for line in out.splitlines():
        if resolved not in line:
            continue
        match = re.search(r"(?<![\d.])(\d+)(?![\d.])", line)
        if match:
            return int(match.group(1))
    return None


def path_for_index(out: str, repos: dict[str, Path], index: int) -> Path | None:
    for repo in repos.values():
        if parse_indexed_path(out, repo) == index:
            return repo.resolve()
    return None


def normalize_voice(text: str, repos: dict[str, Path]) -> str:
    value = text
    for repo in repos.values():
        value = value.replace(str(repo.resolve()), "<REPO>")
    for level in LEVELS:
        value = re.sub(r"(?i)\b" + re.escape(level) + r"\b", "<LEVEL>", value)
    return " ".join(value.split())


def case_repos_list(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "outside"
    cwd.mkdir()
    env = base.chat_env(home)
    repos = make_repos(tmp, home, env)
    proc = base.run_chat(checkout, home, cwd, "/repos\n/exit\n")
    out, _err = base.check_chat_clean(proc)
    base.need("unknown command" not in out.lower(), "/repos reported an unknown command")
    for repo in repos.values():
        resolved = str(repo.resolve())
        base.need(resolved in out, f"/repos did not list {resolved}")
    indices = {label: parse_indexed_path(out, repo) for label, repo in repos.items()}
    base.need(sorted(i for i in indices.values() if i is not None) == [1, 2],
              f"/repos did not show numbered entries 1 and 2: {indices}")
    return "PASS", "/repos listed both repositories with numbered entries 1 and 2"


def case_repo_number_selection(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "outside"
    cwd.mkdir()
    env = base.chat_env(home)
    repos = make_repos(tmp, home, env)
    proc = base.run_chat(
        checkout, home, cwd,
        "/repos\n/repo 1\n/repo\n/exit\n",
    )
    out, _err = base.check_chat_clean(proc)
    parts = base.chat_command_sections(out, "Smart")
    base.need(len(parts) >= 5, f"expected four prompts, got {len(parts) - 1}")
    list_sec, select_sec, repo_sec = parts[1], parts[2], parts[3]
    chosen = path_for_index(list_sec, repos, 1)
    base.need(chosen is not None, f"could not find repo number 1 in /repos: {list_sec!r}")
    base.need(str(chosen) in select_sec or "repo" in select_sec.lower(),
              "/repo 1 produced no repository selection output")
    base.need(str(chosen) in repo_sec,
              f"/repo after /repo 1 did not show {chosen}: {repo_sec!r}")
    return "PASS", f"/repo 1 selected the repository listed as number 1 ({chosen})"


def case_unknown_number_error(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "outside"
    cwd.mkdir()
    env = base.chat_env(home)
    repos = make_repos(tmp, home, env)
    proc = base.run_chat(
        checkout, home, cwd,
        "/repo 99\n/repos\n/repo 1\n/repo 99\n/repo 0\n/repo\n/exit\n",
    )
    out, _err = base.check_chat_clean(proc)
    parts = base.chat_command_sections(out, "Smart")
    base.need(len(parts) >= 8, f"expected seven prompts, got {len(parts) - 1}")
    error_secs = [parts[1], parts[4], parts[5]]
    error_word = re.compile(
        r"(?i)(unknown|invalid|not found|no repo|stale|out of range|no such|"
        r"missing|choose|between|available|number|does not exist)"
    )
    for section in error_secs:
        base.need(error_word.search(section) is not None,
                 f"unknown/stale repo number gave no clear error: {section!r}")
    base.need("Traceback" not in out, "unknown/stale repo number crashed chat")
    list_sec, repo_sec = parts[2], parts[6]
    chosen = path_for_index(list_sec, repos, 1)
    base.need(chosen is not None, "could not determine repo number 1")
    base.need(str(chosen) in repo_sec,
              f"failed number selection changed the current repo: {repo_sec!r}")
    base.need("naroth: goodbye." in out, "chat did not stay open after bad repo number")
    return "PASS", "unknown and out-of-range numbers gave errors and kept the current repo"


def case_repo_path_unchanged(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "outside"
    cwd.mkdir()
    env = base.chat_env(home)
    repos = make_repos(tmp, home, env, chat=True)
    first, second = repos["alpha"], repos["beta"]
    proc = base.run_chat(
        checkout, home, cwd,
        f"/repo {first}\n/repo\n/repo {second}\n/repo\n"
        "Fix add() so 2 + 3 = 5.\n/exit\n",
        ("--allow-tests",),
    )
    out, _err = base.check_chat_clean(proc)
    parts = base.chat_command_sections(out, "Smart")
    base.need(len(parts) >= 7, f"expected six prompts, got {len(parts) - 1}")
    base.need(str(first.resolve()) in parts[2],
              "/repo path did not select the first explicit path")
    base.need(str(second.resolve()) in parts[4],
              "/repo path did not switch to the second explicit path")
    base.need("Traceback" not in out, "/repo path produced a traceback")
    task_sec = parts[5] + parts[6]
    base.need("result: PASSED" in task_sec or "PASSED" in task_sec,
              f"task on explicit-path repo did not pass: {task_sec!r}")
    report = base.latest_chat_report(second)
    base.need(report is not None and report.get("status") == "passed",
              "explicit-path repository task did not produce a passed report")
    base.need(not list(first.glob(".git/naroth-runs/*/report.json")),
              "task ran in the wrong repository after /repo path switch")
    return "PASS", "/repo <path> still selects and switches repositories and runs a task"


def case_repo_voice_levels(checkout: Path, tmp: Path) -> str:
    home = tmp / "home"
    cwd = tmp / "outside"
    cwd.mkdir()
    env = base.chat_env(home)
    repos = make_repos(tmp, home, env)
    normalized: dict[str, str] = {}
    for level in LEVELS:
        level_home = tmp / f"home-{level}"
        env = base.chat_env(level_home)
        level_repos = make_repos(tmp, level_home, env)
        proc = base.run_chat(
            checkout, level_home, cwd,
            "/repos\n/repo 1\n/status\n/exit\n",
            ("--level", level),
        )
        out, _err = base.check_chat_clean(proc)
        parts = base.chat_command_sections(out, level)
        base.need(len(parts) >= 5, f"{level}: expected four prompts, got {len(parts) - 1}")
        list_sec, select_sec, status_sec = parts[1], parts[2], parts[3]
        for repo in level_repos.values():
            base.need(str(repo.resolve()) in list_sec,
                      f"{level}: /repos missing {repo}")
        chosen = path_for_index(list_sec, level_repos, 1)
        base.need(chosen is not None, f"{level}: /repos missing numbered entry 1")
        base.need(str(chosen) in (select_sec + status_sec),
                  f"{level}: /repo 1 did not select the first listed repo")
        base.need(str(chosen) in status_sec,
                  f"{level}: /status did not show the number-selected repo")
        base.need(re.search(rf"(?i)\blevel\b\s*[:\-]?\s*{re.escape(level)}", status_sec) is not None,
                  f"{level}: /status did not show the level")
        base.need(f"NAROTH // {level}" in out, f"{level}: missing level voice banner")
        normalized[level] = normalize_voice(list_sec, level_repos)
    base.need(len(set(normalized.values())) == 5,
              "batch 22 /repos output is not distinct across all five level voices")
    return "PASS", "/repos list and numbered selection work in all five level voices"


def case_tab_completion(checkout: Path, tmp: Path) -> str:
    probe = tmp / "batch22_completion_probe.py"
    probe.write_text(base.block(
        '''
        import io, json, sys, types
        from pathlib import Path

        checkout_text, work_text = sys.argv[1:3]
        checkout = Path(checkout_text)
        work = Path(work_text)
        sys.path.insert(0, str(checkout / "naroth"))

        events = []
        captured = []
        class FakeReadline(types.ModuleType):
            def __init__(self):
                super().__init__("readline")
                self.completer = None
                self.line_buffer = ""
                self.begidx = 0
                self.endidx = 0
            def set_completer(self, func=None):
                events.append(("set_completer", func is not None))
                self.completer = func
                if func is not None:
                    captured.append(func)
            def get_completer(self):
                return self.completer
            def set_completer_delims(self, delims):
                events.append(("set_completer_delims", str(delims)))
            def get_completer_delims(self):
                return " \\t\\n"
            def parse_and_bind(self, *args, **kwargs):
                events.append(("parse_and_bind", None))
            def get_line_buffer(self):
                return self.line_buffer
            def get_begidx(self):
                return self.begidx
            def get_endidx(self):
                return self.endidx
            def get_current_history_length(self):
                return 0
            def __getattr__(self, name):
                if name.startswith("__"):
                    raise AttributeError(name)
                def call(*args, **kwargs):
                    events.append((name, None))
                    return None
                return call

        fake_readline = FakeReadline()
        sys.modules["readline"] = fake_readline
        from naroth_cli import chat

        class FakeTTY(io.StringIO):
            def isatty(self):
                return True

        home = work / "home"
        cwd = work / "cwd"
        home.mkdir(parents=True, exist_ok=True)
        cwd.mkdir(parents=True, exist_ok=True)
        env = {"TERM": "xterm-256color"}
        old_in, old_out = sys.stdin, sys.stdout
        fake_in = FakeTTY("/exit\\n")
        fake_out = FakeTTY()
        sys.stdin, sys.stdout = fake_in, fake_out
        try:
            session = chat.ChatSession(
                home=home, cwd=cwd, level="Smart", plain=False,
                stream=sys.stdout, env=env,
            )
            if callable(getattr(fake_readline, "completer", None)) and not captured:
                captured.append(fake_readline.completer)
            rc = session.run()
        finally:
            sys.stdin, sys.stdout = old_in, old_out
        text = fake_out.getvalue()
        completer = captured[-1] if captured else fake_readline.completer
        results = {}
        if callable(completer):
            prefixes = [
                ("/", "/", 0, 1),
                ("/rep", "/rep", 0, 4),
                ("/repo ", "/repo ", 6, 6),
                ("/repo 1", "/repo 1", 6, 8),
            ]
            for key, value, beg, end in prefixes:
                fake_readline.line_buffer = value
                fake_readline.begidx = beg
                fake_readline.endidx = end
                items = []
                try:
                    for state in range(30):
                        item = completer(value, state)
                        if item is None:
                            break
                        items.append(str(item))
                except Exception as exc:
                    items = ["EXCEPTION: " + repr(exc)]
                results[key] = items
        print(json.dumps({
            "rc": rc,
            "traceback": "Traceback" in text,
            "ansi": "\\x1b" in text,
            "events": events,
            "has_completer": callable(completer),
            "results": results,
        }))
        ''',
    ), encoding="utf-8")
    work = tmp / "completion-work"
    home = work / "home"
    home.mkdir(parents=True)
    env = base.chat_env(home)
    repos = make_repos(tmp, home, env)
    proc = subprocess.run(
        [sys.executable, "-B", str(probe), str(checkout), str(work)],
        cwd=str(tmp), env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        timeout=90, check=False,
    )
    base.need(proc.returncode == 0,
              f"completion probe rc={proc.returncode} stderr={proc.stderr[-400:]!r}")
    try:
        data = json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception as exc:
        raise base.CheckFailure(f"completion probe output not JSON: {proc.stdout[-400:]!r} ({exc})")
    base.need(data.get("rc") == 0 and not data.get("traceback"),
              f"completion probe session failed: {data}")
    base.need(data.get("has_completer") is True,
              "Tab completion did not install a readline completer")
    results = data.get("results") or {}
    root_candidates = [item.strip() for item in results.get("/", [])]
    rep_candidates = [item.strip() for item in results.get("/rep", [])]
    base.need(any("/repos" in item for item in root_candidates + rep_candidates),
              f"Tab completion did not offer /repos: /={root_candidates}, /rep={rep_candidates}")
    base.need(any(re.search(r"(?:^|/)repo(?:\s|$)", item) or item.endswith("/repo")
                  for item in root_candidates + rep_candidates),
              f"Tab completion did not offer /repo: /={root_candidates}, /rep={rep_candidates}")

    def has_repo_choice(candidates: list[str], repo: Path, index: int) -> bool:
        resolved = str(repo.resolve())
        for item in candidates:
            if resolved in item:
                return True
            if re.search(rf"(?:^|[^0-9]){index}(?:[^0-9]|$)", item):
                return True
        return False

    repo_candidates = [item.strip() for item in results.get("/repo ", [])]
    for index, repo in (("1", repos["alpha"]), ("2", repos["beta"])):
        base.need(
            has_repo_choice(repo_candidates, repo, int(index)),
            f"Tab completion for /repo did not offer repo {index} or {repo}: {repo_candidates}",
        )
    return "PASS", "Tab completion offers /repos and both numbered repo selections"


CASES = [
    ("B22_01_repos_list_output", case_repos_list),
    ("B22_02_repo_number_selection", case_repo_number_selection),
    ("B22_03_stale_or_unknown_number_error", case_unknown_number_error),
    ("B22_04_repo_path_unchanged", case_repo_path_unchanged),
    ("B22_05_repos_and_number_all_levels", case_repo_voice_levels),
    ("B22_06_tab_completion", case_tab_completion),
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
    with tempfile.TemporaryDirectory(prefix="cli-batch22-holdout-") as temp:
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
