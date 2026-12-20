#!/usr/bin/env python3
"""Round 49 capture probe for the laptop CLI main product goal.

Written before the target checkout was opened. Captures exact level answers,
no-repo replies, non-TTY output and a pseudo-terminal run for the audit note.
It does not edit the target checkout.

Run:
    python3 -B audit_holdouts/laptop_cli_round49_probe.py --checkout <path>
"""
from __future__ import annotations

import argparse
import errno
import json
import os
import pty
import re
import select
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import laptop_cli_next_holdouts as base
import laptop_cli_round49_main_goal_holdout as h


def run_raw_nontty(checkout: Path, home: Path, cwd: Path, input_text: str, args=()):
    env = base.chat_env(home)
    env["TERM"] = "xterm-256color"
    proc = subprocess.run(
        [str(checkout / "bin" / "naroth"), "chat", *args],
        cwd=str(cwd), env=env, input=input_text, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, check=False,
    )
    combined = proc.stdout + proc.stderr
    return {
        "rc": proc.returncode,
        "bytes": len(combined.encode("utf-8")),
        "has_ansi": "\x1b" in combined,
        "has_cr": "\r" in proc.stdout,
        "has_traceback": "Traceback" in combined,
        "stdout": proc.stdout,
    }


def run_pty(checkout: Path, home: Path, cwd: Path, args=(), input_text="/help\n/status\n/exit\n",
            timeout=20.0):
    master, slave = pty.openpty()
    env = base.chat_env(home)
    env["TERM"] = "xterm-256color"
    env["COLUMNS"] = "100"
    env["LINES"] = "40"
    proc = subprocess.Popen(
        [str(checkout / "bin" / "naroth"), "chat", *args],
        cwd=str(cwd), env=env, stdin=slave, stdout=slave, stderr=slave,
        close_fds=True,
    )
    os.close(slave)
    time.sleep(0.4)
    try:
        os.write(master, input_text.encode("utf-8"))
    except OSError:
        pass
    chunks = []
    deadline = time.monotonic() + timeout
    timed_out = False
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            timed_out = True
            break
        ready, _, _ = select.select([master], [], [], min(0.2, remaining))
        if ready:
            try:
                data = os.read(master, 65536)
            except OSError as exc:
                if exc.errno == errno.EIO:
                    break
                raise
            if not data:
                break
            chunks.append(data)
        if proc.poll() is not None:
            # Drain any bytes still buffered.
            while True:
                ready, _, _ = select.select([master], [], [], 0.05)
                if not ready:
                    break
                try:
                    data = os.read(master, 65536)
                except OSError:
                    break
                if not data:
                    break
                chunks.append(data)
            break
    if proc.poll() is None:
        proc.kill()
    try:
        proc.wait(timeout=5)
    except Exception:
        pass
    try:
        os.close(master)
    except OSError:
        pass
    raw = b"".join(chunks)
    text = raw.decode("utf-8", "replace")
    ansi = re.findall(r"\x1b\[[0-9;?]*[ -/]*[@-~]", text)
    plain = re.sub(r"\x1b\[[0-9;?]*[ -/]*[@-~]", "", text)
    return {
        "rc": proc.returncode,
        "timed_out": timed_out,
        "bytes": len(raw),
        "ansi_count": len(ansi),
        "ansi_unique": sorted(set(ansi))[:30],
        "has_cursor_hide": "\x1b[?25l" in text,
        "has_clear": "\x1b[2J" in text or "\x1b[H" in text,
        "has_color": bool(re.search(r"\x1b\[(?:[0-9;]*;)?(?:3[0-7]|8[0-9]|9[0-7])m", text)),
        "plain_excerpt": plain[:2500],
        "raw_ansi_escaped": text[:1200].encode("unicode_escape").decode("ascii"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True, type=Path)
    args = parser.parse_args()
    checkout = args.checkout.resolve()
    out = {"checkout": str(checkout)}
    with tempfile.TemporaryDirectory(prefix="cli-round49-probe-") as temp:
        tmp = Path(temp)

        # 1. Help and level order.
        home_help, cwd_help = h.make_home_cwd(tmp, "help")
        root_help = h.run_root_help(checkout, home_help, cwd_help, ("--help",))
        chat_help = h.run_root_help(checkout, home_help, cwd_help, ("chat", "--help"))
        out["help_root_rc"] = root_help.returncode
        out["help_chat_rc"] = chat_help.returncode
        out["help_root"] = root_help.stdout + root_help.stderr
        out["help_chat"] = chat_help.stdout + chat_help.stderr

        # 2. Same question at all five levels (with a repository).
        repo = h.make_chat_repo(tmp, "probe-repo", tmp / "probe-repo-home")
        question = h.QUESTION
        side = []
        for level in h.LEVELS:
            home, cwd = h.make_home_cwd(tmp, f"question-{level}")
            proc = base.run_chat(
                checkout, home, cwd,
                question + "\n/exit\n",
                ("--level", level, "--repo", str(repo)),
            )
            text, err = base.check_chat_clean(proc)
            parts = h.voice_parts(text, level)
            side.append({
                "level": level,
                "question": question,
                "answer": parts[0] if parts else "",
                "all_answers": parts,
                "rc": proc.returncode,
                "ascii_answer": all(ord(ch) < 128 for ch in (parts[0] if parts else "")),
            })
        out["side_by_side"] = side

        # 3. Prompt replies at each level with repo and with no repo found.
        prompts = []
        for level in h.LEVELS:
            home_r, cwd_r = h.make_home_cwd(tmp, f"prompt-repo-{level}")
            proc_r = base.run_chat(
                checkout, home_r, cwd_r,
                "Hello :3\n/exit\n",
                ("--level", level, "--repo", str(repo)),
            )
            text_r, _err_r = base.check_chat_clean(proc_r)
            home_n, cwd_n = h.make_home_cwd(tmp, f"prompt-none-{level}")
            (home_n / "code").mkdir(parents=True, exist_ok=True)
            proc_n = base.run_chat(
                checkout, home_n, cwd_n,
                "Hello :3\nFix add() so it returns the sum of its inputs.\n/exit\n",
                ("--level", level),
            )
            text_n, _err_n = base.check_chat_clean(proc_n)
            prompts.append({
                "level": level,
                "with_repo": h.voice_parts(text_r, level),
                "no_repo": h.voice_parts(text_n, level),
                "no_repo_has_guidance": "/repo <path>" in text_n or "/repo" in text_n,
                "no_repo_no_dead_end": "no target repository" not in text_n,
            })
        out["prompt_replies"] = prompts

        # 4. Non-TTY capture for visible UI.
        home_ui, cwd_ui = h.make_home_cwd(tmp, "ui")
        repo_ui = h.make_chat_repo(tmp, "ui-repo", home_ui)
        out["non_tty_default"] = run_raw_nontty(
            checkout, home_ui, cwd_ui,
            "/help\n/status\n/exit\n",
            ("--level", "Smart", "--repo", str(repo_ui)),
        )
        out["non_tty_plain"] = run_raw_nontty(
            checkout, home_ui, cwd_ui,
            "/help\n/status\n/exit\n",
            ("--plain", "--level", "Smart", "--repo", str(repo_ui)),
        )

        # 5. Pseudo-terminal capture, to see what needs a terminal.
        home_pty, cwd_pty = h.make_home_cwd(tmp, "pty")
        repo_pty = h.make_chat_repo(tmp, "pty-repo", home_pty)
        out["pty_smart"] = run_pty(
            checkout, home_pty, cwd_pty,
            ("--level", "Smart", "--repo", str(repo_pty)),
            "/help\n/status\n/exit\n",
        )
        out["pty_max"] = run_pty(
            checkout, home_pty, cwd_pty,
            ("--level", "MAX", "--repo", str(repo_pty)),
            "/help\n/status\n/exit\n",
        )

        # 6. Invalid lowercase level error text.
        proc_err = h.run_root_help(
            checkout, tmp, tmp,
            ("chat", "--plain", "--level", "max", "--repo", str(repo)),
        )
        out["invalid_level_max"] = {
            "rc": proc_err.returncode,
            "stdout": proc_err.stdout,
            "stderr": proc_err.stderr,
        }

    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
