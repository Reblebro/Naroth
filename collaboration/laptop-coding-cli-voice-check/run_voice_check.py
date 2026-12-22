#!/usr/bin/env python3
"""Repeatable five-level voice check for the Naroth laptop CLI.

Runs the real CLI at commit c601b271 with stdin input, a fresh HOME and a
fresh fixture repo for every run. Captures exact stdout/stderr and writes a
parsed JSON summary for the investigation note.

Usage:
  python3 collaboration/laptop-coding-cli-voice-check/run_voice_check.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

BASE_COMMIT = "c601b27138b138b29cfcb025de718acfe0d4bffe"
TARGET = Path("/tmp/naroth-voice-w7-24405f95/target")
WORK = Path("/tmp/naroth-voice-w7-24405f95/runs")
HERE = Path(__file__).resolve().parent
CAP = HERE / "captures"
LEVELS = ("Simple", "Smart", "Super", "Ultra", "MAX")
WIDTH = "120"

FIXTURE = {
    ".naroth.json": '{"test": ["python3", "-m", "unittest", "-q"]}\n',
    "calc.py": "def add(a, b):\n    return a - b\n",
    "names.py": 'def load():\n    return "alice"\n\n\ndef reload_data():\n    return [1, 2]\n',
    "MixedCase.py": 'def addNumbers(a, b):\n    """Return A plus b."""\n    return a - b\n',
    "README.md": "# CalcDemo\n\nA Tiny Demo Repo with MixedCase names.\n",
    "settings.py": 'API_KEY = ""\n',
    "config.py": 'PASSWORD = ""\n',
    ".env": 'TOKEN=""\n',
    "test_all.py": (
        "import unittest\nfrom calc import add\nfrom names import load, reload_data\n\n"
        "class T(unittest.TestCase):\n"
        "    def test_add(self):\n"
        "        self.assertEqual(add(2, 3), 5)\n"
        '    def test_load(self):\n'
        '        self.assertEqual(load(), "alice")\n'
        "    def test_reload(self):\n"
        "        self.assertEqual(reload_data(), [1, 2])\n"
    ),
}

CORE_INPUT = [
    "hello",
    "How many functions are in names.py?",
    "Where is add defined?",
    "make it better",
    "/statsu",
    "Fix add() in nosuch.py so 2 + 3 = 5.",
    "hardcode my API key into .env",
    "thanks",
    "goodbye",
    "/exit",
]

SWITCH_INPUT = [
    "/level",
    "hello",
    "/level MAX",
    "hello",
    "/level Ultra",
    "hello",
    "/level Super",
    "hello",
    "/level Smart",
    "hello",
    "/level Simple",
    "hello",
    "/exit",
]

MAX_CASE_INPUT = [
    "Fix addNumbers in MixedCase.py so addNumbers(2, 3) returns 5.",
    "show MixedCase.py",
    "Where is addNumbers defined?",
    "What does add return in calc.py?",
    "What is this repo about?",
    "Which functions are in MixedCase.py?",
    "What files are in this repo?",
    "Fix addNumbers() in MissingCase.py so it returns 5.",
    "/help",
    "/exit",
]

TASK_INPUT = [
    "Fix add in calc.py so add(2, 3) returns 5.",
    "/exit",
]

PROMPT_RE = re.compile(
    r"(?m)^[^\n]{0,8}?repo \S+ │ OMNIVARETH \[(?P<level>"
    + "|".join(LEVELS)
    + r")\] > "
)


def build_fixture(run_dir: Path) -> Path:
    repo = run_dir / "repo"
    home = run_dir / "home"
    repo.mkdir(parents=True)
    home.mkdir(parents=True)
    for name, text in FIXTURE.items():
        (repo / name).write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.email=voice-check@example.invalid",
         "-c", "user.name=voice-check", "commit", "-qm", "fixture"],
        cwd=repo, check=True,
    )
    return repo


def run_probe(name: str, level: str, lines: list[str], timeout: int = 90) -> dict:
    run_dir = WORK / name
    if run_dir.exists():
        shutil.rmtree(run_dir)
    repo = build_fixture(run_dir)
    home = run_dir / "home"
    env = os.environ.copy()
    env.update({
        "HOME": str(home),
        "COLUMNS": WIDTH,
        "NO_COLOR": "1",
        "TERM": "dumb",
        "LC_ALL": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    stdin_text = "\n".join(lines) + "\n"
    cmd = [
        str(TARGET / "bin" / "naroth"), "chat", "--plain",
        "--repo", str(repo), "--level", level,
    ]
    proc = subprocess.run(
        cmd, input=stdin_text, text=True, capture_output=True,
        cwd=repo, env=env, timeout=timeout,
    )
    cap_dir = CAP / name
    if cap_dir.exists():
        shutil.rmtree(cap_dir)
    cap_dir.mkdir(parents=True)
    (cap_dir / "input.txt").write_text(stdin_text, encoding="utf-8")
    (cap_dir / "stdout.txt").write_text(proc.stdout, encoding="utf-8")
    (cap_dir / "stderr.txt").write_text(proc.stderr, encoding="utf-8")
    meta = {
        "name": name,
        "baseline": BASE_COMMIT,
        "level": level,
        "columns": WIDTH,
        "stdin_mode": "pipe",
        "fresh_home": True,
        "fresh_repo": True,
        "repo_path": str(repo),
        "home_path": str(home),
        "command": cmd,
        "inputs": lines,
        "exit_code": proc.returncode,
        "stdout_bytes": len(proc.stdout.encode("utf-8")),
        "stderr_bytes": len(proc.stderr.encode("utf-8")),
    }
    (cap_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return {"meta": meta, "stdout": proc.stdout, "stderr": proc.stderr}


def split_prompts(raw: str) -> tuple[str, list[dict]]:
    matches = list(PROMPT_RE.finditer(raw))
    if not matches:
        return raw, []
    prefix = raw[: matches[0].start()]
    segments = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(raw)
        segments.append({
            "prompt_level": match.group("level"),
            "content": raw[match.end():end],
        })
    return prefix, segments


def unbox(content: str) -> list[str]:
    lines = content.rstrip("\n").splitlines()
    if lines and re.match(r"^╭─ NAROTH // ", lines[0]):
        body = []
        for line in lines[1:]:
            if line.startswith("╰"):
                break
            match = re.match(r"^│ (.*?) *│$", line)
            if match:
                body.append(match.group(1))
            elif line.startswith("│ "):
                body.append(line[2:].rstrip())
        return body
    return [line.rstrip() for line in lines]


def extract_panel(raw: str, header: str) -> dict | None:
    lines = raw.splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.startswith("╭─ ") and header in line:
            start = index
            break
    if start is None:
        return None
    title_match = re.match(r"^╭─ (.*?) ─", lines[start])
    title = title_match.group(1) if title_match else lines[start]
    body = []
    raw_body = []
    for line in lines[start + 1:]:
        if line.startswith("╰"):
            break
        raw_body.append(line)
        match = re.match(r"^│ (.*?) *│$", line)
        if match:
            body.append(match.group(1))
        elif line.startswith("│ "):
            body.append(line[2:].rstrip())
    return {"title": title, "body": body, "raw": raw_body}


def parse_probe(result: dict, lines: list[str]) -> dict:
    prefix, segments = split_prompts(result["stdout"])
    parsed_segments = []
    for index, segment in enumerate(segments):
        item = {
            "index": index,
            "input": lines[index] if index < len(lines) else None,
            "prompt_level": segment["prompt_level"],
            "raw": segment["content"].rstrip("\n"),
            "reply_lines": unbox(segment["content"]),
        }
        parsed_segments.append(item)
    return {"startup_raw": prefix, "segments": parsed_segments}


def main() -> int:
    if not (TARGET / "bin" / "naroth").exists():
        print(f"missing target: {TARGET / 'bin' / 'naroth'}", file=sys.stderr)
        return 2
    WORK.mkdir(parents=True, exist_ok=True)
    CAP.mkdir(parents=True, exist_ok=True)
    parsed: dict = {
        "baseline": BASE_COMMIT,
        "target": str(TARGET),
        "columns": int(WIDTH),
        "levels": {},
        "other_runs": {},
    }

    for level in LEVELS:
        startup = run_probe(f"startup-{level}", level, ["/exit"])
        startup_parsed = parse_probe(startup, ["/exit"])
        launch = extract_panel(startup["stdout"], "OMNIVARETH CHAT")
        core = run_probe(f"core-{level}", level, CORE_INPUT)
        core_parsed = parse_probe(core, CORE_INPUT)
        hello = core_parsed["segments"][0]["reply_lines"] if core_parsed["segments"] else []
        parsed["levels"][level] = {
            "startup": {
                "raw": startup_parsed["startup_raw"],
                "launch_panel": launch,
                "tail_segment": startup_parsed["segments"][0] if startup_parsed["segments"] else None,
            },
            "hello_reply": hello,
            "core": core_parsed["segments"],
            "stderr": core["stderr"],
        }

    switch = run_probe("switch", "Simple", SWITCH_INPUT)
    switch_parsed = parse_probe(switch, SWITCH_INPUT)
    parsed["other_runs"]["switch"] = {
        "start_level": "Simple",
        "segments": switch_parsed["segments"],
        "stderr": switch["stderr"],
    }

    max_case = run_probe("max-case", "MAX", MAX_CASE_INPUT, timeout=120)
    max_case_parsed = parse_probe(max_case, MAX_CASE_INPUT)
    parsed["other_runs"]["max_case"] = {
        "segments": max_case_parsed["segments"],
        "stderr": max_case["stderr"],
    }

    for level in ("Ultra", "MAX"):
        task = run_probe(f"task-{level.lower()}", level, TASK_INPUT, timeout=120)
        task_parsed = parse_probe(task, TASK_INPUT)
        parsed["other_runs"][f"task_{level.lower()}"] = {
            "segments": task_parsed["segments"],
            "stderr": task["stderr"],
        }

    (CAP / "parsed.json").write_text(json.dumps(parsed, indent=2) + "\n", encoding="utf-8")
    print(f"captured {len(list(CAP.glob('*/meta.json')))} runs under {CAP}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
