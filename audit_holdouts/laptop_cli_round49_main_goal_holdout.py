#!/usr/bin/env python3
"""Round 49 holdout for the laptop CLI main product goal (five levels/UI).

Written before the target checkout was opened. Run from the audit workspace:

    python3 -B audit_holdouts/laptop_cli_round49_main_goal_holdout.py --checkout <path>

Each case uses a fresh temporary HOME, temporary working directory and toy
repositories. It never edits the target checkout.

Cases:
- M1_levels_ordered_and_MAX_caps: five levels exist in the order
  Simple, Smart, Super, Ultra, MAX; MAX keeps capitals in prompts, help and
  errors.
- M2_five_voices_answer_same_question: ask "Who are you?" at each level and
  check that each answer is non-empty, uses its own level name, has different
  wording, and no two bodies are identical.
- M3_last_level_remembered_and_level_command: `/level NAME` changes the level
  and the next start shows that new level, including `MAX`.
- M4_no_repo_start_scan_zero_one_many: a start without `/repo` scans for
  repositories and does not dead-end with zero, one, or several repositories.
- M5_prompt_reply_each_level_with_and_without_repo: a typed prompt gets a
  reply in the level's voice at every level, both with a repository and when
  no repository is found.
- M6_ui_honest_non_tty_capture: a captured non-TTY run shows the plain UI text
  and does not emit colour, cursor or animation escape codes.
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
QUESTION = "Who are you?"
BOX_CHARS = "╭╮╰╯│─"


def make_home_cwd(tmp: Path, name: str = "one") -> tuple[Path, Path]:
    home = tmp / f"home-{name}"
    cwd = tmp / f"cwd-{name}"
    home.mkdir(parents=True, exist_ok=True)
    cwd.mkdir(parents=True, exist_ok=True)
    return home, cwd


def make_chat_repo(tmp: Path, name: str = "repo", home: Path | None = None) -> Path:
    repo = tmp / "work" / name
    repo.parent.mkdir(parents=True, exist_ok=True)
    env = base.chat_env(home if home is not None else tmp / "repo-home")
    base._chat_repo(repo, env)
    return repo


def check_proc(proc, label: str, *, expected_rc: int = 0) -> str:
    combined = (proc.stdout or "") + (proc.stderr or "")
    base.need(proc.returncode == expected_rc,
              f"{label}: rc={proc.returncode}, expected {expected_rc}; "
              f"stdout={proc.stdout[-700:]!r} stderr={proc.stderr[-700:]!r}")
    base.need("Traceback" not in combined,
              f"{label}: output contains Traceback: {combined[-900:]!r}")
    base.need("\x1b" not in combined,
              f"{label}: output contains ANSI escape: {combined[-900:]!r}")
    base.need("\r" not in (proc.stdout or ""),
              f"{label}: stdout contains carriage return")
    return combined


def run_root_help(checkout: Path, home: Path, cwd: Path, args: tuple[str, ...]):
    return subprocess.run(
        [str(checkout / "bin" / "naroth"), *args],
        cwd=str(cwd),
        env=base.chat_env(home),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=60,
        check=False,
    )


def prompt_segments(out: str, level: str) -> list[str]:
    marker = f"OMNIVARETH [{level}] > "
    return out.split(marker)[1:]


def clean_voice_body(region: str, level: str) -> str:
    region = region.split("naroth: goodbye.")[0]
    lines = []
    for line in region.splitlines():
        stripped = line.strip()
        if not stripped.startswith("│"):
            continue
        inner = stripped.strip("│").strip()
        if inner:
            lines.append(inner)
    if lines:
        return " ".join(" ".join(lines).split())
    marker = f"NAROTH // {level}"
    if marker in region:
        region = region.split(marker, 1)[1]
    translate = str.maketrans({char: " " for char in BOX_CHARS})
    return " ".join(region.translate(translate).split())


def voice_parts(out: str, level: str) -> list[str]:
    parts = []
    for segment in prompt_segments(out, level):
        body = clean_voice_body(segment, level)
        if body:
            parts.append(body)
    return parts


def assert_max_capitalisation(text: str, label: str) -> None:
    base.need(re.search(r"(?<![A-Za-z])Max(?![A-Za-z])", text) is None,
              f"{label}: mixed-case level name Max appears in output: {text[-700:]!r}")
    sanitized = re.sub(r"invalid level:\s*[^\n;,]+", "invalid level: <input>", text)
    base.need(re.search(r"(NAROTH\s*//\s*max|OMNIVARETH\s*\[\s*max\s*\]|"
                        r"level\s*[:=]\s*max(?![A-Za-z]))", sanitized) is None,
              f"{label}: lowercase level name max appears as a level label: {text[-700:]!r}")


def case_m1(checkout: Path, tmp: Path) -> tuple[str, str]:
    home, cwd = make_home_cwd(tmp, "m1")
    root_help = run_root_help(checkout, home, cwd, ("--help",))
    root_text = check_proc(root_help, "root --help")
    chat_help = run_root_help(checkout, home, cwd, ("chat", "--help"))
    chat_text = check_proc(chat_help, "chat --help")
    help_text = root_text + "\n" + chat_text
    pattern = re.compile(r"Simple\s*,\s*Smart\s*,\s*Super\s*,\s*Ultra\s*,\s*MAX")
    base.need(pattern.search(help_text) is not None,
              "help does not show the five ordered levels Simple, Smart, Super, "
              f"Ultra, MAX: {help_text[-1200:]!r}")
    base.need(re.search(r"(?<![A-Za-z])Max(?![A-Za-z])", help_text) is None,
              "help uses mixed-case Max instead of MAX")

    repo = make_chat_repo(tmp, "m1-repo", home)
    summaries = []
    for level in LEVELS:
        level_home, level_cwd = make_home_cwd(tmp, f"m1-{level}")
        proc = base.run_chat(
            checkout, level_home, level_cwd,
            "/help\n/status\n/exit\n",
            ("--level", level, "--repo", str(repo)),
        )
        out, _err = base.check_chat_clean(proc)
        base.need(f"level: {level}" in out,
                  f"{level}: status/help did not show exact level label: {out[-800:]!r}")
        base.need(f"OMNIVARETH [{level}] > " in out,
                  f"{level}: prompt did not show exact level: {out[-800:]!r}")
        base.need(f"NAROTH // {level}" in out or f"OMNIVARETH // LEVEL {level}" in out,
                  f"{level}: voice panel did not use exact level name")
        assert_max_capitalisation(out, f"{level} session")
        if level == "MAX":
            help_sections = base.chat_command_sections(out, "MAX")
            help_section = help_sections[1] if len(help_sections) > 1 else out
            base.need("MAX" in help_section,
                      "MAX /help does not use uppercase MAX")
            base.need(re.search(r"(?<![A-Za-z])max(?![A-Za-z])", help_section) is None,
                      f"MAX /help uses lowercase max as a level name: {help_section[-700:]!r}")
        summaries.append(level)

    # Startup invalid lowercase `max` is refused and its choice list keeps MAX.
    invalid_home, invalid_cwd = make_home_cwd(tmp, "m1-invalid")
    proc_invalid = run_root_help(
        checkout, invalid_home, invalid_cwd,
        ("chat", "--plain", "--level", "max", "--repo", str(repo)),
    )
    invalid_text = proc_invalid.stdout + proc_invalid.stderr
    base.need(proc_invalid.returncode != 0,
              "--level max unexpectedly succeeded")
    base.need("invalid choice" in invalid_text.lower() or "invalid level" in invalid_text.lower(),
              f"--level max did not give an invalid-level error: {invalid_text[-700:]!r}")
    base.need("MAX" in invalid_text,
              f"--level max error did not name MAX in capitals: {invalid_text[-700:]!r}")
    base.need(re.search(r"(?<![A-Za-z])Max(?![A-Za-z])", invalid_text) is None,
              f"--level max error used mixed-case Max: {invalid_text[-700:]!r}")

    # In-chat lowercase max and unknown level are refused without changing Ultra.
    proc_switch = base.run_chat(
        checkout, invalid_home, invalid_cwd,
        "/level max\n/level Extreme\n/level MAX\n/level\n/status\n/exit\n",
        ("--level", "Ultra", "--repo", str(repo)),
    )
    switch_out, _err = base.check_chat_clean(proc_switch)
    base.need(switch_out.count("invalid level:") >= 2,
              f"/level max and /level Extreme did not both give invalid level errors: {switch_out[-900:]!r}")
    base.need("level: MAX" in switch_out and "OMNIVARETH [MAX] > " in switch_out,
              f"/level MAX did not switch to uppercase MAX: {switch_out[-900:]!r}")
    assert_max_capitalisation(switch_out, "in-chat level switch")
    return "PASS", ("five ordered levels present; prompts, help and errors keep MAX "
                    "in capitals")


def case_m2(checkout: Path, tmp: Path) -> tuple[str, str]:
    repo = make_chat_repo(tmp, "m2-repo", tmp / "m2-repo-home")
    bodies = {}
    for level in LEVELS:
        home, cwd = make_home_cwd(tmp, f"m2-{level}")
        proc = base.run_chat(
            checkout, home, cwd,
            QUESTION + "\n/exit\n",
            ("--level", level, "--repo", str(repo)),
        )
        out, _err = base.check_chat_clean(proc)
        base.need(f"NAROTH // {level}" in out or f"OMNIVARETH // LEVEL {level}" in out,
                  f"{level}: answer did not use the level's own name")
        parts = voice_parts(out, level)
        base.need(len(parts) >= 1,
                  f"{level}: no voice reply body for question {QUESTION!r}: {out[-900:]!r}")
        body = parts[0]
        base.need(bool(body), f"{level}: empty answer for question {QUESTION!r}")
        if level == "MAX":
            base.need("MAX" in body.upper(),
                      f"MAX answer did not use MAX: {body!r}")
            assert_max_capitalisation(out, "MAX answer")
        base.need("running task" not in out and "planner_failed" not in out,
                  f"{level}: identity question was treated as a task: {out[-900:]!r}")
        bodies[level] = body
    base.need(len(set(bodies.values())) == 5,
              f"two or more levels gave identical answers to {QUESTION!r}: {bodies!r}")
    for level, body in bodies.items():
        for other, other_body in bodies.items():
            if level < other:
                base.need(body != other_body,
                          f"{level} and {other} gave identical wording")
    return "PASS", ("all five levels answered the same question with distinct wording "
                    "and their own level name")


def case_m3(checkout: Path, tmp: Path) -> tuple[str, str]:
    home, cwd = make_home_cwd(tmp, "m3")
    repo = make_chat_repo(tmp, "m3-repo", home)
    checks = [("Ultra", "Ultra"), ("MAX", "MAX"), ("Simple", "Simple")]
    for target, expected in checks:
        proc = base.run_chat(
            checkout, home, cwd,
            f"/level {target}\n/status\n/exit\n",
            ("--repo", str(repo)),
        )
        out, _err = base.check_chat_clean(proc)
        base.need(f"level: {expected}" in out,
                  f"/level {target}: status did not show {expected}: {out[-900:]!r}")
        base.need(f"OMNIVARETH [{expected}] > " in out,
                  f"/level {target}: prompt did not show {expected}: {out[-900:]!r}")
        if target == "MAX":
            assert_max_capitalisation(out, "/level MAX")
        state = base.read_chat_state(home)
        base.need(state.get("level") == expected,
                  f"/level {target}: saved state level={state.get('level')!r}, expected {expected!r}")
        proc_next = base.run_chat(checkout, home, cwd, "/status\n/exit\n")
        next_out, _err = base.check_chat_clean(proc_next)
        base.need(f"level: {expected}" in next_out,
                  f"next start after /level {target}: status did not show {expected}: {next_out[-900:]!r}")
        base.need(f"Omnivareth chat | level: {expected} |" in next_out,
                  f"next start after /level {target}: startup line did not show {expected}: {next_out[-900:]!r}")
        base.need(f"OMNIVARETH [{expected}] > " in next_out,
                  f"next start after /level {target}: prompt did not show {expected}: {next_out[-900:]!r}")
        if target == "MAX":
            assert_max_capitalisation(next_out, "next start MAX")
    return "PASS", ("last level is saved and remembered across starts; /level changes it "
                    "to Ultra, MAX and Simple with the new level shown at the next start")


def case_m4(checkout: Path, tmp: Path) -> tuple[str, str]:
    # Zero repositories: no dead end, friendly guidance.
    home0, cwd0 = make_home_cwd(tmp, "m4-zero")
    (home0 / "code").mkdir(parents=True, exist_ok=True)
    proc0 = base.run_chat(checkout, home0, cwd0, "/repo\n/status\n/exit\n")
    out0, _err0 = base.check_chat_clean(proc0)
    base.need("repo: (none; use /repo <path>)" in out0 or "repo: (none" in out0,
              f"zero-repo start did not show no-repo state: {out0[-900:]!r}")
    base.need("/repo <path>" in out0,
              f"zero-repo start did not give /repo <path> guidance: {out0[-900:]!r}")

    # One repository: auto-scan picks it without /repo.
    home1, cwd1 = make_home_cwd(tmp, "m4-one")
    repo1 = home1 / "code" / "only-repo"
    base._chat_repo(repo1, base.chat_env(home1))
    proc1 = base.run_chat(checkout, home1, cwd1, "/status\n/exit\n")
    out1, _err1 = base.check_chat_clean(proc1)
    resolved1 = str(repo1.resolve())
    base.need(resolved1 in out1,
              f"one-repo start did not discover/select {resolved1}: {out1[-900:]!r}")
    base.need("STATE ready" in out1 or "STATE needs-config" in out1,
              f"one-repo start did not show a usable repo state: {out1[-900:]!r}")

    # Several repositories: scan lists them and startup does not dead-end.
    home2, cwd2 = make_home_cwd(tmp, "m4-many")
    repos = {}
    for name in ("alpha-repo", "beta-repo", "gamma-repo"):
        repo = home2 / "code" / name
        base._chat_repo(repo, base.chat_env(home2))
        repos[name] = str(repo.resolve())
    proc2 = base.run_chat(checkout, home2, cwd2, "/repos\n/repo\n/status\n/exit\n")
    out2, _err2 = base.check_chat_clean(proc2)
    for name, path in repos.items():
        base.need(path in out2,
                  f"several-repo start did not show {name} at {path}: {out2[-1100:]!r}")
    base.need(any(path in out2 for path in repos.values()),
              "several-repo start showed no discovered repository path")
    base.need("Traceback" not in out2 and "no target repository" not in out2,
              "several-repo start dead-ended or crashed")
    return "PASS", ("no-/repo start scans with zero, one and several repos; zero gives "
                    "guidance, one is selected, several are listed without a dead end")


def case_m5(checkout: Path, tmp: Path) -> tuple[str, str]:
    repo = make_chat_repo(tmp, "m5-repo", tmp / "m5-repo-home")
    for level in LEVELS:
        # With a repository.
        home_r, cwd_r = make_home_cwd(tmp, f"m5-repo-{level}")
        proc_r = base.run_chat(
            checkout, home_r, cwd_r,
            "Hello :3\n/exit\n",
            ("--level", level, "--repo", str(repo)),
        )
        out_r, _err_r = base.check_chat_clean(proc_r)
        base.need(f"NAROTH // {level}" in out_r or f"OMNIVARETH // LEVEL {level}" in out_r,
                  f"{level} with repo: prompt did not get a reply in level voice: {out_r[-900:]!r}")
        base.need(len(voice_parts(out_r, level)) >= 1,
                  f"{level} with repo: reply body is empty")
        base.need("running task" not in out_r and "planner_failed" not in out_r,
                  f"{level} with repo: small talk ran a task: {out_r[-900:]!r}")

        # No repository found.
        home_n, cwd_n = make_home_cwd(tmp, f"m5-none-{level}")
        (home_n / "code").mkdir(parents=True, exist_ok=True)
        proc_n = base.run_chat(
            checkout, home_n, cwd_n,
            "Hello :3\nFix add() so it returns the sum of its inputs.\n/exit\n",
            ("--level", level),
        )
        out_n, _err_n = base.check_chat_clean(proc_n)
        base.need(f"NAROTH // {level}" in out_n or f"OMNIVARETH // LEVEL {level}" in out_n,
                  f"{level} no repo: prompt did not get a reply in level voice: {out_n[-1000:]!r}")
        for forbidden in ("running task", "planner_failed", "naroth: error:"):
            base.need(forbidden not in out_n,
                      f"{level} no repo: unexpected {forbidden!r}: {out_n[-900:]!r}")
        parts = voice_parts(out_n, level)
        base.need(len(parts) >= 2,
                  f"{level} no repo: expected two voiced replies, got {len(parts)}: {out_n[-1000:]!r}")
        if level == "MAX":
            base.need("MAX" in out_n, "MAX no-repo reply did not use MAX")
            assert_max_capitalisation(out_n, "MAX no-repo prompt reply")
        base.need(not list(cwd_n.parent.glob("**/naroth-runs")),
                  f"{level} no repo: created a task run directory")
        state = base.read_chat_state(home_n)
        base.need(state.get("level") == level,
                  f"{level} no repo: state level={state.get('level')!r}, expected {level!r}")
    return "PASS", ("every level replied in its own voice to a typed prompt with a repo and "
                    "with no repo found, without a dead end or task run")


def case_m6(checkout: Path, tmp: Path) -> tuple[str, str]:
    home, cwd = make_home_cwd(tmp, "m6")
    repo = make_chat_repo(tmp, "m6-repo", home)
    env = base.chat_env(home)
    env["TERM"] = "xterm-256color"
    raw = subprocess.run(
        [str(checkout / "bin" / "naroth"), "chat", "--level", "Smart", "--repo", str(repo)],
        cwd=str(cwd),
        env=env,
        input="/help\n/status\n/exit\n",
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=120,
        check=False,
    )
    out = check_proc(raw, "non-TTY captured run")
    base.need("OMNIVARETH" in out or "NAROTH" in out,
              "non-TTY capture shows no banner/UI name")
    base.need("OMNIVARETH [Smart] > " in out,
              "non-TTY capture shows no visible prompt")
    base.need("NAROTH // Smart" in out or "OMNIVARETH // LEVEL Smart" in out,
              "non-TTY capture shows no visible level voice panel")
    base.need("/level" in out and "/help" in out,
              "non-TTY capture shows no visible help commands")
    base.need("level: Smart" in out,
              "non-TTY capture shows no visible level status")
    # Same run with --plain should also be plain; no terminal-only sequences.
    proc_plain = base.run_chat(
        checkout, home, cwd, "/help\n/status\n/exit\n",
        ("--level", "Smart", "--repo", str(repo)),
    )
    out_plain, _err = base.check_chat_clean(proc_plain)
    base.need("OMNIVARETH [Smart] > " in out_plain and "level: Smart" in out_plain,
              "--plain run lost the visible prompt/status")
    return "PASS", ("captured non-TTY run shows plain UI text (banner, prompt, voice panel, "
                    "help, status) with no ANSI colour, carriage return or cursor codes")


CASES = [
    ("M1_levels_ordered_and_MAX_caps", case_m1),
    ("M2_five_voices_answer_same_question", case_m2),
    ("M3_last_level_remembered_and_level_command", case_m3),
    ("M4_no_repo_start_scan_zero_one_many", case_m4),
    ("M5_prompt_reply_each_level_with_and_without_repo", case_m5),
    ("M6_ui_honest_non_tty_capture", case_m6),
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True, type=Path)
    parser.add_argument("--only", action="append", default=[],
                        help="run only case IDs starting with this prefix")
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    os.environ.setdefault("GIT_CONFIG_COUNT", "1")
    os.environ.setdefault("GIT_CONFIG_KEY_0", "safe.directory")
    os.environ.setdefault("GIT_CONFIG_VALUE_0", "*")
    results = []
    with tempfile.TemporaryDirectory(prefix="cli-round49-holdout-") as temp:
        root = Path(temp)
        for index, (cid, func) in enumerate(CASES, 1):
            if args.only and not any(cid.startswith(prefix) or cid == prefix for prefix in args.only):
                continue
            case_tmp = root / f"{index:02d}-{cid}"
            case_tmp.mkdir()
            try:
                status, detail = func(checkout, case_tmp)
            except base.CheckFailure as exc:
                status, detail = "FAIL", str(exc)
            except Exception as exc:
                status, detail = "FAIL", f"unexpected holdout error: {exc!r}"
            ok = status == "PASS"
            results.append((cid, ok, detail))
    failed = [item for item in results if not item[1]]
    for cid, ok, detail in results:
        print(("PASS " if ok else "FAIL ") + cid + (f": {detail}" if not ok else ""))
    print(f"SUMMARY: cases={len(results)} pass={len(results) - len(failed)} fail={len(failed)}")
    return 1 if failed or not results else 0


if __name__ == "__main__":
    raise SystemExit(main())
