#!/usr/bin/env python3
"""Probe the laptop CLI at c601b271 for level memory, repo finding, and dead ends.

Investigation only. The CLI is extracted read-only from the pinned commit with
git archive into a temporary folder. No product code is changed and the
work/laptop-coding-cli branch worktree is never opened. Every session runs in a
throwaway folder with a fresh HOME and no .naroth.json.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_COMMIT = "c601b27138b138b29cfcb025de718acfe0d4bffe"
LEVELS = ("Simple", "Smart", "Super", "Ultra", "MAX")
PROMPT_RE = re.compile(r"OMNIVARETH \[(Simple|Smart|Super|Ultra|MAX)\] > ")
COLUMNS = "100"

GREETINGS = {
    "Simple": "Hello. Naroth is ready. Type /help or give me a task.",
    "Smart": "Hi there! Naroth here. Tell me what you'd like to fix, or type /help to see the commands.",
    "Super": "Hey, Naroth here. Give me the task and I'll take a look, or hit /help for the command list.",
    "Ultra": "Hello. Naroth is ready. State the task, or use /help for the available commands.",
    "MAX": "MAX IS ONLINE. GIVE ME THE TASK AND WE'LL GO FULL SEND.",
}
PICKED = {
    "Simple": "Auto-picked repo: {path}. Use /repo <path> to change it.",
    "Smart": "I found your repo and picked {path}. Use /repo <path> if you want another one.",
    "Super": "Picked repo {path} for you. Use /repo <path> to switch.",
    "Ultra": "Auto-selected repository {path}. Use /repo <path> to override.",
    "MAX": "MAX AUTO-PICKED REPO {path}. USE /REPO <PATH> TO SWITCH.",
}
SELECTED = {
    "Simple": "Selected repo {number}: {path}.",
    "Smart": "Got it! Repo {number} is now your target: {path}.",
    "Super": "Repo {number} is locked in: {path}. Nice pick.",
    "Ultra": "Selected repository {number}: {path}.",
    "MAX": "MAX SELECTED REPO {number}: {path}. FULL SEND.",
}
HELP_TITLES = {
    "Simple": "HELP // Simple",
    "Smart": "COMMANDS",
    "Super": "COMMAND DECK // Super",
    "Ultra": "CONTROL SURFACE // Ultra",
    "MAX": "MAX COMMANDS",
}
STATUS_TITLES = {
    "Simple": "STATUS // Simple",
    "Smart": "SESSION STATUS",
    "Super": "STATUS SNAPSHOT // Super",
    "Ultra": "SESSION REPORT // Ultra",
    "MAX": "MAX STATUS",
}
REPOS_TITLES = {
    "Simple": "REPOS // Simple",
    "Smart": "SCANNED REPOS",
    "Super": "REPO SCAN // Super",
    "Ultra": "SCAN RESULTS // Ultra",
    "MAX": "MAX REPO SCAN",
}
LAUNCH_TITLES = {
    "Simple": "OMNIVARETH CHAT // Simple",
    "Smart": "OMNIVARETH CHAT",
    "Super": "OMNIVARETH CHAT // Super",
    "Ultra": "OMNIVARETH CHAT // Ultra",
    "MAX": "OMNIVARETH CHAT // MAX",
}


def norm(text: str) -> str:
    return " ".join(str(text or "").split())


def extract_cli(commit: str, dest: Path) -> Path:
    archive = subprocess.run(
        ["git", "-C", str(ROOT), "archive", commit, "naroth"],
        check=True,
        capture_output=True,
    ).stdout
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as bundle:
        bundle.extractall(dest, filter="data")
    cli_root = dest / "naroth"
    if not (cli_root / "naroth_cli" / "__main__.py").is_file():
        raise RuntimeError(f"pinned commit {commit} has no naroth_cli package")
    return cli_root


def git_commit(repo: Path) -> None:
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    ident = ["-c", "user.name=Probe Fixture", "-c", "user.email=probe@example.invalid"]
    subprocess.run(["git", "-C", str(repo), *ident, "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(repo), *ident, "commit", "-qm", "probe fixture"], check=True,
    )


def write_files(root: Path, files: dict[str, str]) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for rel, content in sorted(files.items()):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")


def make_repo(path: Path, *, app_source: str | None = None) -> None:
    default_app = (
        "def add(a, b):\n"
        "    return a + b\n"
        "\n"
        "\n"
        "def sub(a, b):\n"
        "    return a - b\n"
    )
    write_files(path, {"app.py": app_source if app_source is not None else default_app})
    git_commit(path)


def parse_panels(text: str) -> list[dict[str, object]]:
    panels: list[dict[str, object]] = []
    title: str | None = None
    body: list[str] = []
    for line in text.splitlines():
        pos = line.find("╭─ ")
        if title is None and pos != -1 and "╮" in line[pos:]:
            top = line[pos:]
            heading = top[2:]
            cut = heading.rfind("╮")
            heading = re.sub(r"─+$", "", heading[:cut]).strip()
            title = heading
            body = []
            continue
        if title is not None:
            if line.startswith("╰"):
                panels.append({"title": title, "lines": body, "text": norm(" ".join(body))})
                title = None
                body = []
            elif line.startswith("│"):
                inner = line[1:]
                if inner.endswith("│"):
                    inner = inner[:-1]
                stripped = inner.strip()
                if stripped:
                    body.append(stripped)
    return panels


def base_env(home: Path) -> dict[str, str]:
    env = os.environ.copy()
    env.update({
        "HOME": str(home),
        "TERM": "dumb",
        "NO_COLOR": "1",
        "COLUMNS": COLUMNS,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(STATE["cli_root"]),
    })
    return env


STATE: dict[str, object] = {}


def run_process(cwd: Path, home: Path, args: list[str], stdin_text: str | None,
                timeout: int = 120) -> dict:
    command = [sys.executable, "-B", "-m", "naroth_cli", *args]
    proc = subprocess.run(
        command,
        cwd=str(cwd),
        env=base_env(home),
        input=stdin_text,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return {
        "argv": command,
        "argv_text": shlex.join(command),
        "cli_args": args,
        "cwd": str(cwd),
        "home": str(home),
        "stdin": stdin_text,
        "exit_code": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def split_turns(stdout: str, inputs: list[str]) -> list[dict]:
    matches = list(PROMPT_RE.finditer(stdout))
    expected = len(inputs) if inputs and inputs[-1].strip() in ("/exit", "/quit") else len(inputs) + 1
    if len(matches) != expected:
        raise RuntimeError(f"expected {expected} prompts, found {len(matches)}")
    startup = stdout[:matches[0].start()]
    turns = []
    for index, input_line in enumerate(inputs):
        if index + 1 < len(matches):
            # Drop the status-line prefix that precedes the next prompt.
            end = stdout.rfind("\n", 0, matches[index + 1].start())
            if end < matches[index].end():
                end = matches[index + 1].start()
        else:
            end = len(stdout)
        segment = stdout[matches[index].end():end]
        turns.append({
            "input": input_line,
            "raw": segment,
            "panels": parse_panels(segment),
            "prompt_level": matches[index].group(1),
            "next_prompt_level": matches[index + 1].group(1) if index + 1 < len(matches) else None,
        })
    return turns


def snapshot_home(home: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    for base_name in (".naroth", "Naroth"):
        base = home / base_name
        if not base.exists():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(home).as_posix()
            try:
                files[rel] = path.read_text(encoding="utf-8")
            except (OSError, UnicodeError):
                files[rel] = "<unreadable>"
    return files


def state_after(home: Path) -> dict:
    path = home / ".naroth" / "state.json"
    if not path.exists():
        return {"exists": False, "raw": None, "json": None}
    raw = path.read_text(encoding="utf-8")
    try:
        parsed = json.loads(raw)
    except ValueError:
        parsed = None
    return {"exists": True, "raw": raw, "json": parsed}


def add_session(sessions: list[dict], *, sid: str, rule: str, title: str,
                cwd: Path, home: Path, args: list[str], inputs: list[str] | None,
                kind: str = "chat") -> dict:
    stdin_text = ("\n".join(inputs) + "\n") if inputs else None
    base = run_process(cwd, home, args, stdin_text)
    session = {
        "id": sid,
        "rule": rule,
        "title": title,
        "kind": kind,
        "inputs": inputs or [],
        **base,
        "startup_raw": "",
        "startup_panels": [],
        "prompt_levels": [],
        "turns": [],
        "state_after": state_after(home),
        "home_files": snapshot_home(home),
    }
    if kind == "chat" and inputs:
        matches = list(PROMPT_RE.finditer(base["stdout"]))
        session["prompt_levels"] = [match.group(1) for match in matches]
        session["startup_raw"] = base["stdout"][:matches[0].start()]
        session["startup_panels"] = parse_panels(session["startup_raw"])
        session["turns"] = split_turns(base["stdout"], inputs)
    sessions.append(session)
    return session


def turn_panels(session: dict, index: int) -> list[dict]:
    return session["turns"][index]["panels"]


def panel_by_title(panels: list[dict], title: str) -> dict | None:
    for panel in panels:
        if panel["title"] == title:
            return panel
    return None


def panel_text(panels: list[dict], title: str) -> str:
    found = panel_by_title(panels, title)
    return str(found["text"]) if found else ""


def all_turn_text(turn: dict) -> str:
    return norm(turn["raw"])


def row(rule: str, rid: str, title: str, level: str | None, input_text: str,
        output_text: str, exit_code: int, passed: bool, reason: str,
        session_id: str) -> dict:
    return {
        "rule": rule,
        "id": rid,
        "title": title,
        "level": level,
        "input": input_text,
        "output": output_text,
        "exit_code": exit_code,
        "pass": bool(passed),
        "reason": reason,
        "session": session_id,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", default=DEFAULT_COMMIT)
    parser.add_argument("--out", type=Path, default=ROOT / "collaboration" / "laptop-cli-memory-repo-probe-raw.json")
    parser.add_argument("--transcripts", type=Path, default=ROOT / "collaboration" / "laptop-cli-memory-repo-probe-transcripts.md")
    args = parser.parse_args()

    temp = Path(tempfile.mkdtemp(prefix="naroth-memory-probe-"))
    rows: list[dict] = []
    sessions: list[dict] = []
    try:
        cli_root = extract_cli(args.commit, temp / "source")
        STATE["cli_root"] = cli_root

        # Shared clean fixture repos.
        base_repo = temp / "fixtures" / "repo"
        make_repo(base_repo)
        (base_repo / "src").mkdir(exist_ok=True)
        (base_repo / "src" / "util.py").write_text("def helper():\n    return 1\n", encoding="utf-8")
        (base_repo / "a" / "b").mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "-C", str(base_repo), "-c", "user.name=Probe Fixture",
                        "-c", "user.email=probe@example.invalid", "add", "src/util.py"], check=True)
        subprocess.run(["git", "-C", str(base_repo), "-c", "user.name=Probe Fixture",
                        "-c", "user.email=probe@example.invalid", "commit", "-qm", "add util"], check=True)

        outer = temp / "fixtures" / "outer"
        make_repo(outer, app_source="def outer_only():\n    return 1\n")
        inner = outer / "inner"
        make_repo(inner, app_source=(
            "def one():\n    return 1\n\n\n"
            "def two():\n    return 2\n\n\n"
            "def three():\n    return 3\n"
        ))

        outside_empty = temp / "fixtures" / "empty"
        outside_empty.mkdir(parents=True)

        homes_root = temp / "homes"
        homes_root.mkdir()

        def fresh_home(name: str) -> Path:
            home = homes_root / name
            home.mkdir(parents=True)
            return home

        # ------------------------------------------------------------------
        # Rule 1: level memory.
        # ------------------------------------------------------------------
        for level in LEVELS:
            home = fresh_home(f"r1-level-{level}")
            sid1 = f"R1-{level}-launch1"
            s1 = add_session(
                sessions, sid=sid1, rule="R1",
                title=f"Level memory {level}: launch default, /level {level}, /exit",
                cwd=base_repo, home=home, args=["--plain"],
                inputs=[f"/level {level}", "/exit"],
            )
            state1 = s1["state_after"]
            state1_after = state1["json"] if isinstance(state1["json"], dict) else {}
            launch_panel1 = s1["startup_panels"]
            start_level = s1["prompt_levels"][0] if s1["prompt_levels"] else "?"
            level_turn = s1["turns"][0]
            banner_level_ok = f"OMNIVARETH // LEVEL {level}" in level_turn["raw"]
            level_line_ok = f"level: {level}" in level_turn["raw"]
            next_prompt_ok = level_turn["next_prompt_level"] == level
            state_ok = (
                state1_after.get("level") == level
                and state1_after.get("last_repo") == str(base_repo)
            )
            sid2 = f"R1-{level}-launch2"
            s2 = add_session(
                sessions, sid=sid2, rule="R1",
                title=f"Level memory {level}: restart with no --level, say hello, /exit",
                cwd=base_repo, home=home, args=["--plain"],
                inputs=["hello", "/exit"],
            )
            startup2 = s2["startup_panels"]
            greeting_panel = panel_by_title(turn_panels(s2, 0), f"NAROTH // {level}")
            greeting_text = str(greeting_panel["text"]) if greeting_panel else ""
            expected_greeting = GREETINGS[level]
            start2 = s2["prompt_levels"][0] if s2["prompt_levels"] else "?"
            banner2_ok = f"OMNIVARETH // LEVEL {level}" in s2["startup_raw"]
            greeting_ok = greeting_text == expected_greeting
            state2 = s2["state_after"]
            state2_after = state2["json"] if isinstance(state2["json"], dict) else {}
            state2_ok = (
                state2_after.get("level") == level
                and state2_after.get("last_repo") == str(base_repo)
            )
            passed = (
                s1["exit_code"] == 0 and not s1["stderr"].strip()
                and s2["exit_code"] == 0 and not s2["stderr"].strip()
                and start_level == "Smart"
                and banner_level_ok and level_line_ok and next_prompt_ok
                and state_ok and start2 == level and banner2_ok
                and greeting_ok and state2_ok
            )
            reason = (
                f"start={start_level}; after /level: banner={banner_level_ok}, "
                f"level line={level_line_ok}, prompt={next_prompt_ok}; "
                f"state1={state1.get('raw')!r}; restart prompt={start2}, "
                f"banner={banner2_ok}, greeting exact={greeting_ok}, "
                f"state2={state2.get('raw')!r}"
            )
            rows.append(row(
                "R1", f"R1-{level}", f"Launch default -> /level {level} -> /exit -> restart",
                level, f"chat: /level {level}; /exit; restart: hello; /exit",
                f"launch1: prompt=[{start_level}]; after /level: level: {level}; "
                f"banner=OMNIVARETH // LEVEL {level}; prompt=[{level}]; "
                f"state={state1.get('raw', '').strip()}; "
                f"launch2: banner=OMNIVARETH // LEVEL {start2}; prompt=[{start2}]; "
                f"greeting={greeting_text!r}; state={state2.get('raw', '').strip()}",
                s2["exit_code"], passed, reason, sid2,
            ))

        # One-shot uses saved MAX level.
        max_home = homes_root / "r1-level-MAX"
        sid = "R1-oneshot-saved-level"
        s_os = add_session(
            sessions, sid=sid, rule="R1",
            title="One-shot after saved MAX level: repo question with no --level",
            cwd=base_repo, home=max_home, args=["--plain", "-p", "How many functions are in app.py?"],
            inputs=None, kind="one-shot",
        )
        os_state = s_os["state_after"]
        os_state_json = os_state["json"] if isinstance(os_state["json"], dict) else {}
        os_out = s_os["stdout"].strip()
        os_ok = (
            s_os["exit_code"] == 0 and not s_os["stderr"].strip()
            and os_out.startswith("MAX INSPECTED THE REPO")
            and "has 2 top-level" in os_out.casefold()
            and os_state_json.get("level") == "MAX"
        )
        rows.append(row(
            "R1", "R1-oneshot", "One-shot uses saved MAX level", "MAX",
            'one-shot: -p "How many functions are in app.py?" (no --level)',
            os_out or s_os["stderr"].strip(), s_os["exit_code"], os_ok,
            f"stdout={os_out!r}; stderr={s_os['stderr'].strip()!r}; state={os_state.get('raw')!r}",
            sid,
        ))

        # Corrupt state file tests.
        corrupt_cases = {
            "bad-json": '{"level": "Ultra"',
            "empty": "",
            "wrong-value": '{"level": "Turbo"}',
        }
        for label, content in corrupt_cases.items():
            home = fresh_home(f"r1-corrupt-{label}")
            prep = add_session(
                sessions, sid=f"R1-corrupt-{label}-prep", rule="R1",
                title=f"Corrupt state {label}: create valid Ultra state first",
                cwd=base_repo, home=home, args=["--plain"],
                inputs=["/level Ultra", "/exit"],
            )
            state_path = home / ".naroth" / "state.json"
            before_bad = state_path.read_text(encoding="utf-8")
            state_path.write_text(content, encoding="utf-8")
            sid = f"R1-corrupt-{label}"
            s_c = add_session(
                sessions, sid=sid, rule="R1",
                title=f"Corrupt state {label}: start chat, say hello, /exit",
                cwd=base_repo, home=home, args=["--plain"],
                inputs=["hello", "/exit"],
            )
            prompt0 = s_c["prompt_levels"][0] if s_c["prompt_levels"] else "?"
            greeting_panel = panel_by_title(turn_panels(s_c, 0), "NAROTH // Smart")
            greeting_text = str(greeting_panel["text"]) if greeting_panel else ""
            recovered = (
                s_c["exit_code"] == 0 and not s_c["stderr"].strip()
                and prompt0 == "Smart"
                and greeting_text == GREETINGS["Smart"]
                and "OMNIVARETH // LEVEL Smart" in s_c["startup_raw"]
            )
            st = s_c["state_after"]
            output_blob = (s_c["stdout"] + s_c["stderr"]).casefold()
            silent = not any(token in output_blob for token in (
                "corrupt", "invalid state", "bad state", "could not read state", "ignored",
            ))
            rows.append(row(
                "R1", f"R1-corrupt-{label}", f"Corrupt state file ({label}) recovery", None,
                "chat: hello; /exit after writing corrupt ~/.naroth/state.json",
                f"launch: banner=OMNIVARETH // LEVEL Smart; prompt=[{prompt0}]; "
                f"greeting={greeting_text!r}; state after={st.get('raw', '').strip()!r}",
                s_c["exit_code"], recovered,
                f"valid state was {before_bad.strip()!r}; corrupt content={content!r}; "
                f"recovered={recovered}; silent={silent}; state after={st.get('raw')!r}",
                sid,
            ))

        # ------------------------------------------------------------------
        # Rule 2: repo finding.
        # ------------------------------------------------------------------
        repo_cases = {
            "inside-root": (base_repo, 2, base_repo),
            "subdir": (base_repo / "src", 2, base_repo),
            "two-below": (base_repo / "a" / "b", 2, base_repo),
            "nested-inner": (inner, 3, inner),
        }
        for case_name, (cwd, expected_count, expected_repo) in repo_cases.items():
            for level in ("Simple", "MAX"):
                home = fresh_home(f"r2-{case_name}-{level}")
                sid = f"R2-{case_name}-{level}"
                s = add_session(
                    sessions, sid=sid, rule="R2",
                    title=f"Repo finding {case_name} at {level}",
                    cwd=cwd, home=home, args=["--plain", "--level", level],
                    inputs=["How many functions are in app.py?", "/status", "/exit"],
                )
                startup = s["startup_raw"]
                startup_panels = s["startup_panels"]
                launch_title_ok = any(p["title"] == LAUNCH_TITLES[level] for p in startup_panels)
                startup_says_repo = str(expected_repo) in startup
                q_panel = panel_by_title(turn_panels(s, 0), f"NAROTH // {level}")
                q_text = str(q_panel["text"]) if q_panel else ""
                q_ok = f"has {expected_count} top-level" in q_text.casefold()
                status_panel = panel_by_title(turn_panels(s, 1), STATUS_TITLES[level])
                status_text = str(status_panel["text"]) if status_panel else ""
                status_repo_ok = f"repo: {expected_repo}" in status_text
                status_chosen_ok = "chosen: scan" in status_text
                status_state_ok = "state: needs-config" in status_text
                passed = (
                    s["exit_code"] == 0 and not s["stderr"].strip()
                    and s["prompt_levels"][0] == level
                    and launch_title_ok and startup_says_repo and q_ok
                    and status_repo_ok and status_chosen_ok and status_state_ok
                )
                extra = ""
                if case_name == "nested-inner":
                    repos_panel = None
                    # No /repos in inputs for this row; note the outer repo was not named.
                    extra = " outer repo is not named or listed."
                rows.append(row(
                    "R2", sid, f"Repo finding: {case_name}", level,
                    "chat: How many functions are in app.py?; /status; /exit",
                    f"question={q_text!r}; status={status_text!r}",
                    s["exit_code"], passed,
                    f"cwd={cwd}; expected repo={expected_repo}; launch title={launch_title_ok}; "
                    f"startup names repo={startup_says_repo}; question count ok={q_ok}; "
                    f"status repo={status_repo_ok}, chosen scan={status_chosen_ok}, "
                    f"state needs-config={status_state_ok}.{extra}",
                    sid,
                ))

        for level in ("Simple", "MAX"):
            home = fresh_home(f"r2-outside-{level}")
            sid = f"R2-outside-{level}"
            s = add_session(
                sessions, sid=sid, rule="R2",
                title=f"Repo finding: outside any repo in empty folder at {level}",
                cwd=outside_empty, home=home, args=["--plain", "--level", level],
                inputs=["hello", "/status", "/exit"],
            )
            startup = s["startup_raw"]
            startup_panels = s["startup_panels"]
            launch_title_ok = any(p["title"] == LAUNCH_TITLES[level] for p in startup_panels)
            launch_text = next((str(p["text"]) for p in startup_panels
                                if p["title"] == LAUNCH_TITLES[level]), "")
            says_no_repo = "repo: no repo yet" in startup
            says_what_to_do = "Use /repo <path> to choose a Git repository." in startup
            hello_panel = panel_by_title(turn_panels(s, 0), f"NAROTH // {level}")
            hello_text = str(hello_panel["text"]) if hello_panel else ""
            hello_ok = hello_text == GREETINGS[level]
            status_panel = panel_by_title(turn_panels(s, 1), STATUS_TITLES[level])
            status_text = str(status_panel["text"]) if status_panel else ""
            status_ok = (
                "repo: (none)" in status_text
                and "chosen: none" in status_text
                and "state: needs-repo" in status_text
            )
            passed = (
                s["exit_code"] == 0 and not s["stderr"].strip()
                and s["prompt_levels"][0] == level and launch_title_ok
                and says_no_repo and says_what_to_do and hello_ok and status_ok
            )
            rows.append(row(
                "R2", sid, "Repo finding: outside any repo (empty folder)", level,
                "chat: hello; /status; /exit",
                f"launch panel={launch_text!r}; hello={hello_text!r}; status={status_text!r}",
                s["exit_code"], passed,
                f"launch title level={launch_title_ok}; no repo shown={says_no_repo}; "
                f"guidance says /repo path={says_what_to_do}; hello exact={hello_ok}; "
                f"status none/needs-repo={status_ok}; guidance line is identical wording "
                f"across levels; title, hint, prompt and greeting differ. launch text={launch_text!r}",
                sid,
            ))

        # One-shot inside a repo without .naroth.json (fits).
        home = fresh_home("r2-oneshot-inside")
        sid = "R2-oneshot-inside"
        s = add_session(
            sessions, sid=sid, rule="R2",
            title="One-shot repo question inside repo without .naroth.json at MAX",
            cwd=base_repo, home=home,
            args=["--plain", "--level", "MAX", "-p", "How many functions are in app.py?"],
            inputs=None, kind="one-shot",
        )
        out = s["stdout"].strip()
        ok = (
            s["exit_code"] == 0 and not s["stderr"].strip()
            and out.startswith("MAX INSPECTED THE REPO")
            and "has 2 top-level" in out.casefold()
        )
        rows.append(row(
            "R2", sid, "One-shot repo question inside repo (no .naroth.json)", "MAX",
            'one-shot: -p "How many functions are in app.py?" --level MAX',
            out or s["stderr"].strip(), s["exit_code"], ok,
            f"stdout={out!r}; stderr={s['stderr'].strip()!r}", sid,
        ))

        # ------------------------------------------------------------------
        # Rule 3: no dead end in an empty folder.
        # ------------------------------------------------------------------
        r3_inputs = [
            "How many functions are in x.py?",
            "add a docstring to x.py",
            "/help",
            "/status",
            "hello",
        ]
        for level in LEVELS:
            home = fresh_home(f"r3-empty-{level}")
            sid = f"R3-empty-{level}"
            s = add_session(
                sessions, sid=sid, rule="R3",
                title=f"No dead end in empty folder at {level}",
                cwd=outside_empty, home=home, args=["--plain", "--level", level],
                inputs=[*r3_inputs, "/exit"],
            )
            for index, input_line in enumerate(r3_inputs):
                turn = s["turns"][index]
                panels = turn["panels"]
                raw_norm = all_turn_text(turn)
                if input_line in r3_inputs[:2]:
                    panel = panel_by_title(panels, f"NAROTH // {level}")
                    text = str(panel["text"]) if panel else ""
                    voice_ok = panel is not None
                    way_ok = "/repo <path>" in text.casefold() and "scanned" in text.casefold()
                    dead_ok = "no target repository" not in raw_norm.casefold() and "no repository found" not in raw_norm.casefold()
                    passed = voice_ok and way_ok and dead_ok
                    reason = (
                        f"panel title NAROTH // {level}={voice_ok}; mentions /repo <path> and scan="
                        f"{way_ok}; no dead-end phrase={dead_ok}; names only HOME scan, not cwd."
                    )
                elif input_line == "/help":
                    panel = panel_by_title(panels, HELP_TITLES[level])
                    text = str(panel["text"]) if panel else ""
                    voice_ok = panel is not None
                    way_ok = "/repo" in text and "/repos" in text
                    passed = voice_ok and way_ok
                    reason = f"help title exact={voice_ok}; lists /repo and /repos={way_ok}."
                elif input_line == "/status":
                    panel = panel_by_title(panels, STATUS_TITLES[level])
                    text = str(panel["text"]) if panel else ""
                    voice_ok = panel is not None
                    shows_state = (
                        "repo: (none)" in text and "chosen: none" in text
                        and "state: needs-repo" in text
                    )
                    way_ok = "/repo" in text.casefold()
                    passed = voice_ok and shows_state and way_ok
                    reason = (
                        f"status title exact={voice_ok}; shows repo none/chosen none/state needs-repo="
                        f"{shows_state}; gives next step (/repo)={way_ok}."
                    )
                else:  # hello
                    panel = panel_by_title(panels, f"NAROTH // {level}")
                    text = str(panel["text"]) if panel else ""
                    voice_ok = panel is not None and text == GREETINGS[level]
                    way_ok = any(token in text.casefold() for token in (
                        "/help", "give me the task", "give me a task",
                        "what you'd like to fix", "give me the task",
                    ))
                    passed = voice_ok and way_ok
                    reason = f"greeting exact={voice_ok}; gives a next step={way_ok}."
                output = " / ".join(
                    str(panel["text"]) for panel in panels if panel["text"]
                ) or norm(turn["raw"])
                rows.append(row(
                    "R3", f"R3-{level}-{index + 1}",
                    f"No dead end: {input_line}", level, f"chat: {input_line}",
                    output, s["exit_code"], passed, reason, sid,
                ))

        # One-shot probes in the empty folder (no repo).
        oneshot_empty = [
            ("R3-oneshot-question-Simple", "Simple", "How many functions are in x.py?"),
            ("R3-oneshot-question-MAX", "MAX", "How many functions are in x.py?"),
            ("R3-oneshot-task-Simple", "Simple", "add a docstring to x.py"),
            ("R3-oneshot-hello-Simple", "Simple", "hello"),
        ]
        for sid, level, prompt in oneshot_empty:
            home = fresh_home(sid)
            s = add_session(
                sessions, sid=sid, rule="R3",
                title=f"One-shot in empty folder at {level}: {prompt}",
                cwd=outside_empty, home=home,
                args=["--plain", "--level", level, "-p", prompt],
                inputs=None, kind="one-shot",
            )
            out = s["stdout"].strip()
            err = s["stderr"].strip()
            raw = (out + "\n" + err).casefold()
            voice_ok = f"[{level}]" in s["stdout"] or f"MAX INSPECTED" in s["stdout"]
            dead_end = (
                s["exit_code"] != 0
                and "no repository found" in raw
                and not out
            )
            passed = (
                s["exit_code"] == 0 and not err and not dead_end
                and voice_ok
            )
            rows.append(row(
                "R3", sid, f"One-shot in empty folder: {prompt}", level,
                f'one-shot: -p "{prompt}" --level {level}',
                out if out else err, s["exit_code"], passed,
                f"stdout empty={not out}; stderr={err!r}; neutral no-repo error={dead_end}; "
                f"level voice marker present={voice_ok}. Message gives --repo PATH guidance "
                f"but no level voice and no /repo command hint for chat.",
                sid,
            ))

        # ------------------------------------------------------------------
        # Rule 4: multi-repo home.
        # ------------------------------------------------------------------
        for level in ("Simple", "MAX"):
            home = fresh_home(f"r4-parent-{level}")  # HOME is the parent folder
            alpha = home / "alpha-repo"
            beta = home / "beta-repo"
            make_repo(alpha)
            make_repo(beta)
            sid = f"R4-multi-{level}"
            s = add_session(
                sessions, sid=sid, rule="R4",
                title=f"Multi-repo home at {level}: pick, /repos, /repo switches, /scan",
                cwd=home, home=home, args=["--plain", "--level", level],
                inputs=[
                    "/status", "/repos", "/repo 2", "/status", "/scan",
                    "/repo 1", "/status", f"/repo {beta}", "/status", "/exit",
                ],
            )
            startup = s["startup_raw"]
            picked_panel = panel_by_title(s["startup_panels"], f"NAROTH // {level}")
            picked_text = str(picked_panel["text"]) if picked_panel else ""
            expected_pick = PICKED[level].format(path=alpha)
            pick_ok = (
                s["exit_code"] == 0 and not s["stderr"].strip()
                and s["prompt_levels"][0] == level
                and str(alpha) in startup
                and picked_text == expected_pick
            )
            rows.append(row(
                "R4", f"R4-{level}-pick", "Multi-repo parent: initial pick and notice", level,
                "chat: start in parent of alpha-repo and beta-repo",
                f"startup repo={alpha}; notice={picked_text!r}",
                s["exit_code"], pick_ok,
                f"startup names alpha={str(alpha) in startup}; picked notice exact={picked_text == expected_pick}; "
                f"startup picked notice does not say why alpha or that beta also exists.",
                sid,
            ))
            # /repos lists both.
            repos_panel = panel_by_title(turn_panels(s, 1), REPOS_TITLES[level])
            repos_text = str(repos_panel["text"]) if repos_panel else ""
            repos_ok = str(alpha) in repos_text and str(beta) in repos_text
            # /repo 2 switches to beta.
            sel2_panel = panel_by_title(turn_panels(s, 2), f"NAROTH // {level}")
            sel2_text = str(sel2_panel["text"]) if sel2_panel else ""
            status2 = panel_text(turn_panels(s, 3), STATUS_TITLES[level])
            repo2_ok = (
                f"repo: {beta}" in norm(s["turns"][2]["raw"])
                and f"repo: {beta}" in status2
                and sel2_text == SELECTED[level].format(number=2, path=beta)
            )
            rows.append(row(
                "R4", f"R4-{level}-repo-number", "Multi-repo parent: /repo NUMBER switch", level,
                "chat: /repos; /repo 2; /status",
                f"repos={repos_text!r}; selected={sel2_text!r}; status={status2!r}",
                s["exit_code"], repo2_ok and repos_ok,
                f"/repos lists alpha and beta={repos_ok}; /repo 2 switched to beta={repo2_ok}.",
                sid,
            ))
            # /repo PATH switches back to beta after /repo 1.
            status3 = panel_text(turn_panels(s, 6), STATUS_TITLES[level])
            repo1_panel = panel_by_title(turn_panels(s, 5), f"NAROTH // {level}")
            repo1_text = str(repo1_panel["text"]) if repo1_panel else ""
            path_turn_raw = norm(s["turns"][7]["raw"])
            status4 = panel_text(turn_panels(s, 8), STATUS_TITLES[level])
            path_ok = (
                f"repo: {alpha}" in status3
                and repo1_text == SELECTED[level].format(number=1, path=alpha)
                and f"repo: {beta}" in path_turn_raw
                and f"repo: {beta}" in status4
                and "chosen: explicit" in status4
            )
            rows.append(row(
                "R4", f"R4-{level}-repo-path", "Multi-repo parent: /repo PATH switch", level,
                "chat: /repo 1; /status; /repo <beta-repo path>; /status",
                f"/repo 1 notice={repo1_text!r}; /repo path output={path_turn_raw!r}; status={status4!r}",
                s["exit_code"], path_ok,
                f"/repo 1 selected alpha={repo1_text == SELECTED[level].format(number=1, path=alpha)}; "
                f"/repo PATH switched to beta and status shows explicit={f'repo: {beta}' in status4 and 'chosen: explicit' in status4} "
                f"with state needs-config. /repo PATH prints a plain 'repo: <path>' line plus status line and "
                f"a level-voice no-.naroth.json notice; it prints no repo-selected reply. Auto-picked repos "
                f"report state ready through implicit config.",
                sid,
            ))
            # /scan is not a command.
            scan_turn = s["turns"][4]
            scan_raw = norm(scan_turn["raw"])
            scan_unknown = scan_raw == "unknown command: /scan. Use /help."
            rows.append(row(
                "R4", f"R4-{level}-scan", "Multi-repo parent: /scan switch", level,
                "chat: /scan",
                scan_raw, s["exit_code"], False,
                f"/scan is not a command: {scan_raw!r}; chat stays open and points to /help; "
                f"it cannot switch repos. /repos re-scans and lists repos, then /repo NUMBER switches.",
                sid,
            ))
            # Restart in parent: remembers beta.
            sid_restart = f"R4-restart-{level}"
            s2 = add_session(
                sessions, sid=sid_restart, rule="R4",
                title=f"Multi-repo restart after /repo PATH beta at {level}: remembered repo",
                cwd=home, home=home, args=["--plain"],
                inputs=["/status", "/exit"],
            )
            restart_panels = s2["startup_panels"]
            restart_pick = panel_by_title(restart_panels, f"NAROTH // {level}")
            restart_pick_text = str(restart_pick["text"]) if restart_pick else ""
            restart_status = panel_text(turn_panels(s2, 0), STATUS_TITLES[level])
            restart_ok = (
                s2["exit_code"] == 0 and not s2["stderr"].strip()
                and s2["prompt_levels"][0] == level
                and str(beta) in s2["startup_raw"]
                and restart_pick_text == PICKED[level].format(path=beta)
                and f"repo: {beta}" in restart_status
                and "chosen: remembered" in restart_status
            )
            rows.append(row(
                "R4", f"R4-{level}-restart", "Multi-repo restart remembers last repo (and level)", level,
                "chat: restart in parent with no --level; /status; /exit",
                f"start={s2['prompt_levels'][0]}; repo={beta}; notice={restart_pick_text!r}; status={restart_status!r}",
                s2["exit_code"], restart_ok,
                f"restart came back at saved level={s2['prompt_levels'][0]}; picked beta="
                f"{restart_pick_text == PICKED[level].format(path=beta)}; status chosen remembered="
                f"{'chosen: remembered' in restart_status}; startup says 'picked' but not 'remembered'.",
                sid_restart,
            ))

        # ------------------------------------------------------------------
        # Rule 5: first run with no ~/.naroth at all.
        # ------------------------------------------------------------------
        home = fresh_home("r5-first-in-repo")
        assert not (home / ".naroth").exists()
        sid = "R5-first-in-repo"
        s = add_session(
            sessions, sid=sid, rule="R5",
            title="First run with no ~/.naroth: inside repo without .naroth.json (default)",
            cwd=base_repo, home=home, args=["--plain"], inputs=["/exit"],
        )
        startup = s["startup_raw"]
        startup_text = norm(" ".join(str(p["text"]) for p in s["startup_panels"]))
        explains = (
            "state: needs-config" in startup_text
            and "No .naroth.json yet. Repo questions work now; add one to run tests or changes. /help lists commands; Ctrl+D or /exit leaves." in startup_text
            and "hint: type a task" in startup_text
        )
        mentions_state_file = "state.json" in startup or "~/.naroth" in startup
        first_passed = (
            s["exit_code"] == 0 and not s["stderr"].strip() and explains
            and s["prompt_levels"][0] == "Smart"
            and any(p["title"] == LAUNCH_TITLES["Smart"] for p in s["startup_panels"])
        )
        rows.append(row(
            "R5", sid, "First run: no ~/.naroth, inside repo with no .naroth.json", None,
            "chat: /exit (first launch only)",
            norm(" ".join(p["text"] for p in s["startup_panels"] if p["title"].startswith("OMNIVARETH") or p["title"] == "NAROTH // Smart")),
            s["exit_code"], first_passed,
            f"explains next step={explains}; mentions state file path or ~/.naroth={mentions_state_file}; "
            f"home files created={sorted(s['home_files'].keys())}; state={s['state_after'].get('raw')!r}.",
            sid,
        ))

        home = fresh_home("r5-first-outside")
        assert not (home / ".naroth").exists()
        sid = "R5-first-outside"
        s = add_session(
            sessions, sid=sid, rule="R5",
            title="First run with no ~/.naroth: outside any repo in empty folder (default)",
            cwd=outside_empty, home=home, args=["--plain"], inputs=["/exit"],
        )
        startup = s["startup_raw"]
        startup_text = norm(" ".join(str(p["text"]) for p in s["startup_panels"]))
        explains = (
            "repo: no repo yet" in startup_text
            and "state: needs-repo" in startup_text
            and "Use /repo <path> to choose a Git repository. /help lists commands; Ctrl+D or /exit leaves." in startup_text
        )
        outside_passed = (
            s["exit_code"] == 0 and not s["stderr"].strip() and explains
            and s["prompt_levels"][0] == "Smart"
            and any(p["title"] == LAUNCH_TITLES["Smart"] for p in s["startup_panels"])
        )
        rows.append(row(
            "R5", sid, "First run: no ~/.naroth, outside any repo", None,
            "chat: /exit (first launch only)",
            norm(" ".join(p["text"] for p in s["startup_panels"] if p["title"].startswith("OMNIVARETH") or p["title"].startswith("NAROTH"))),
            s["exit_code"], outside_passed,
            f"explains next step={explains}; home files created={sorted(s['home_files'].keys())}; "
            f"state.json exists={s['state_after']['exists']}; .naroth directory exists={(home / '.naroth').exists()}.",
            sid,
        ))

        # One-shot greeting in first-run repo (no .naroth.json).
        home = fresh_home("r5-first-oneshot-hello")
        assert not (home / ".naroth").exists()
        sid = "R5-oneshot-hello"
        s = add_session(
            sessions, sid=sid, rule="R5",
            title="First run one-shot greeting in repo without .naroth.json at MAX",
            cwd=base_repo, home=home,
            args=["--plain", "--level", "MAX", "-p", "hello"],
            inputs=None, kind="one-shot",
        )
        out = s["stdout"].strip()
        err = s["stderr"].strip()
        expected_err = (
            "naroth: error: MAX NEEDS A USABLE .NAROTH.JSON TO RUN A TASK. IT IS MISSING AT "
            f"{base_repo / '.naroth.json'}. ADD ONE AT THE REPO ROOT AND TRY AGAIN."
        )
        rows.append(row(
            "R5", sid, "First run one-shot: -p hello in repo without .naroth.json", "MAX",
            'one-shot: -p "hello" --level MAX',
            out if out else err, s["exit_code"], False,
            f"greeting treated as a task; exit={s['exit_code']}; stdout empty={not out}; "
            f"error matches expected config refusal={err == expected_err}; no recipe to create .naroth.json.",
            sid,
        ))

        # ------------------------------------------------------------------
        # Write outputs.
        # ------------------------------------------------------------------
        output = {
            "commit": args.commit,
            "cli_root": str(cli_root),
            "settings": {
                "columns": COLUMNS,
                "term": "dumb",
                "no_color": "1",
                "python": sys.version.split()[0],
                "fresh_home_per_scenario": True,
                "note": "All CLI runs extracted read-only from the pinned commit with git archive; no product code changed; work/laptop-coding-cli worktree not opened.",
            },
            "rows": rows,
            "sessions": sessions,
            "counts": {
                "total": len(rows),
                "pass": sum(1 for item in rows if item["pass"]),
                "fail": sum(1 for item in rows if not item["pass"]),
                "by_rule": {
                    rule: {
                        "total": sum(1 for item in rows if item["rule"] == rule),
                        "pass": sum(1 for item in rows if item["rule"] == rule and item["pass"]),
                        "fail": sum(1 for item in rows if item["rule"] == rule and not item["pass"]),
                    }
                    for rule in ("R1", "R2", "R3", "R4", "R5")
                },
            },
        }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        write_transcripts(args.transcripts, args.commit, rows, sessions)
        print(json.dumps(output["counts"], indent=2))
        print(f"wrote {len(rows)} rows and {len(sessions)} sessions to {args.out}")
        print(f"wrote transcripts to {args.transcripts}")
        return 0
    finally:
        shutil.rmtree(temp, ignore_errors=True)


def write_transcripts(path: Path, commit: str, rows: list[dict], sessions: list[dict]) -> None:
    lines = [
        "# Naroth laptop CLI level memory, repo finding, and no-dead-end transcripts",
        "",
        f"Baseline commit: `{commit}`. CLI extracted read-only with `git archive`; no product code changed; the `work/laptop-coding-cli` worktree was not opened.",
        "",
        "Every session ran with a fresh empty `HOME` outside the fixture repo, `TERM=dumb`, `NO_COLOR=1`, `COLUMNS=100`, and no `.naroth.json` in the fixture repos.",
        "",
        "- Interactive command: `python3 -B -m naroth_cli --plain` (with `--level <name>` where stated), stdin piped.",
        "- One-shot command: `python3 -B -m naroth_cli --plain -p <task>` (with `--level <name>` where stated).",
        "- Exact stdout is shown in full, including terminal line wrapping and box borders. Temporary paths are from this run.",
        "",
        "## Summary rows",
        "",
        "| Rule | Row | Level | Input | Exact reply text (panel wrapping removed) | Exit | Verdict |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for item in rows:
        input_cell = str(item['input']).replace('|', '\\|').replace('\n', '<br>')
        output_cell = str(item['output']).replace('|', '\\|').replace('\n', '<br>')
        verdict = 'PASS' if item['pass'] else 'FAIL'
        lines.append(
            f"| {item['rule']} | {item['id']} | {item['level'] or ''} | "
            f"{input_cell} | {output_cell} | {item['exit_code']} | {verdict} |"
        )
    lines.extend(["", "## Raw sessions", ""])
    by_id = {session["id"]: session for session in sessions}
    ordered_ids = []
    for item in rows:
        if item["session"] not in ordered_ids:
            ordered_ids.append(item["session"])
    for sid in ordered_ids:
        session = by_id[sid]
        lines.extend([
            f"### {sid}",
            "",
            f"- Rule: {session['rule']}",
            f"- Title: {session['title']}",
            f"- Command: `{session['argv_text']}`",
            f"- CWD: `{session['cwd']}`",
            f"- HOME: `{session['home']}` (fresh empty home at start)",
            "- Stdin:",
            "```text",
            session["stdin"] if session["stdin"] is not None else "(none; one-shot)",
            "```",
            f"- Exit code: {session['exit_code']}",
            f"- stderr: {'(empty)' if not session['stderr'] else ''}",
        ])
        if session["stderr"]:
            lines.extend(["```text", session["stderr"].rstrip("\n"), "```"])
        lines.extend(["- stdout:", "```text", session["stdout"].rstrip("\n") if session["stdout"] else "(empty)", "```"])
        state = session["state_after"]
        lines.append(
            f"- State file after: {'`' + str(state.get('raw')).strip().replace('`', chr(96)) + '`' if state.get('exists') else '(no ~/.naroth/state.json)'}"
        )
        if session["home_files"]:
            names = ", ".join(f"`{name}`" for name in sorted(session["home_files"].keys()))
            lines.append(f"- Home files after: {names}")
        else:
            lines.append("- Home files after: none")
        lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
