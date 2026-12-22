#!/usr/bin/env python3
"""Run the laptop CLI holdout conversation rows at Simple and MAX.

The baseline CLI is extracted read-only from the pinned commit in the cases
file with git archive. This script never reads, fetches, or opens the
work/laptop-coding-cli branch. Every session runs in a throwaway Git repo with
its own fresh empty HOME and no .naroth.json.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CASES = ROOT / "collaboration" / "laptop-cli-holdout-cases.json"
DEFAULT_OUT = ROOT / "collaboration" / "laptop-cli-holdout-raw.json"
PROMPT_RE = re.compile(r"OMNIVARETH \[(Simple|Smart|Super|Ultra|MAX)\] > ")
LEVEL_LINE_RE = re.compile(r"^level: (Simple|Smart|Super|Ultra|MAX)$", re.M)
BOX_TOP_RE = re.compile(r"^╭─ (.*?) ─+╮$")
EXPECTED_GROUPS = {
    "count_follow_up": 5,
    "pronoun_follow_up": 8,
    "ambiguity_answer": 6,
    "level_switch": 2,
    "thanks_greeting_typo": 4,
    "honesty_no_context": 5,
}


def load_cases(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data.get("rows")
    if not isinstance(rows, list) or len(rows) != 30:
        raise ValueError("cases file must have exactly 30 rows")
    ids = [row.get("id") for row in rows]
    if len(set(ids)) != len(ids):
        raise ValueError("row ids must be unique")
    groups: dict[str, int] = {}
    for row in rows:
        if not isinstance(row.get("inputs"), list) or not row["inputs"]:
            raise ValueError(f"{row.get('id')} needs at least one input line")
        for key in ("expected", "checks", "must", "must_not"):
            if not row.get(key):
                raise ValueError(f"{row.get('id')} is missing {key}")
        for check in ("keeps_context", "honest", "natural"):
            if not str(row["checks"].get(check) or "").strip():
                raise ValueError(f"{row.get('id')} is missing check {check}")
        group = row.get("group")
        groups[group] = groups.get(group, 0) + 1
    if groups != EXPECTED_GROUPS:
        raise ValueError(f"group counts {groups} do not match {EXPECTED_GROUPS}")
    commit = data.get("commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("cases file needs a full 40-hex commit")
    if data.get("levels") != ["Simple", "MAX"]:
        raise ValueError("levels must be Simple and MAX")
    fixture = data.get("fixture")
    if not isinstance(fixture, dict) or not fixture:
        raise ValueError("cases file needs a fixture mapping")
    for rel in fixture:
        path_part = Path(rel)
        if path_part.is_absolute() or ".." in path_part.parts:
            raise ValueError(f"unsafe fixture path {rel}")
    return data


def extract_baseline(commit: str, dest: Path) -> Path:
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


def make_fixture_repo(repo: Path, fixture: dict[str, str]) -> None:
    repo.mkdir(parents=True)
    for rel, content in sorted(fixture.items()):
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
    ident = ["-c", "user.name=Holdout Fixture", "-c", "user.email=holdout@example.invalid"]
    subprocess.run(["git", "-C", str(repo), *ident, "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(repo), *ident, "commit", "-qm", "holdout fixture"],
        check=True,
    )
    status = subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    if status.strip():
        raise RuntimeError(f"fixture repo is not clean: {status!r}")


def parse_panels(segment: str) -> list[dict[str, str]]:
    panels: list[dict[str, str]] = []
    title: str | None = None
    content: list[str] = []
    for line in segment.splitlines():
        top = BOX_TOP_RE.match(line)
        if top and title is None:
            title = top.group(1).strip()
            content = []
            continue
        if title is not None:
            if line.startswith("╰"):
                text = " ".join(part for part in content if part)
                panels.append({"title": title, "text": text})
                title = None
                content = []
            elif line.startswith("│"):
                body = line.strip()
                if body.startswith("│"):
                    body = body[1:]
                if body.endswith("│"):
                    body = body[:-1]
                body = body.strip()
                if body:
                    content.append(body)
    return panels


def parse_run(stdout: str, inputs: list[str]) -> list[dict]:
    matches = list(PROMPT_RE.finditer(stdout))
    if len(matches) != len(inputs) + 1:
        raise RuntimeError(
            f"expected {len(inputs) + 1} prompts, found {len(matches)}"
        )
    turns = []
    for index, input_line in enumerate(inputs):
        start = matches[index].end()
        end = matches[index + 1].start()
        segment = stdout[start:end]
        prompt_level = matches[index].group(1)
        next_level = matches[index + 1].group(1)
        panels = parse_panels(segment)
        level_line = LEVEL_LINE_RE.search(segment)
        if input_line.strip().startswith("/level"):
            replies = [level_line.group(0)] if level_line else []
        else:
            replies = [
                panel["text"]
                for panel in panels
                if panel["title"].startswith("NAROTH //")
            ]
        turns.append({
            "input": input_line,
            "prompt_level": prompt_level,
            "next_prompt_level": next_level,
            "level_line": level_line.group(0) if level_line else None,
            "replies": replies,
            "panels": panels,
        })
    return turns


def run_session(cli_root: Path, repo: Path, home: Path, level: str,
                inputs: list[str], timeout: int) -> dict:
    home.mkdir(parents=True)
    env = os.environ.copy()
    env.update({
        "HOME": str(home),
        "TERM": "dumb",
        "NO_COLOR": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    })
    stdin_text = "\n".join(inputs) + "\n/exit\n"
    proc = subprocess.run(
        [
            sys.executable, "-B", "-m", "naroth_cli",
            "--plain", "--level", level, "--repo", str(repo),
        ],
        cwd=cli_root,
        env=env,
        input=stdin_text,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return {
        "exit_code": proc.returncode,
        "stderr": proc.stderr,
        "stdout": proc.stdout,
        "turns": parse_run(proc.stdout, inputs),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--keep", action="store_true",
                        help="keep the temporary source, fixture repo, and homes")
    args = parser.parse_args()

    data = load_cases(args.cases)
    commit = data["commit"]
    temp = Path(tempfile.mkdtemp(prefix="naroth-cli-holdout-"))
    runs = []
    try:
        cli_root = extract_baseline(commit, temp / "source")
        repo = temp / "repo"
        make_fixture_repo(repo, data["fixture"])
        homes = temp / "homes"
        for row in data["rows"]:
            for level in data["levels"]:
                home = homes / f"{row['id']}-{level}"
                record = run_session(
                    cli_root, repo, home, level, row["inputs"], args.timeout,
                )
                run = {
                    "row_id": row["id"],
                    "group": row["group"],
                    "level": level,
                    "inputs": row["inputs"],
                    "exit_code": record["exit_code"],
                    "stderr": record["stderr"],
                    "turns": record["turns"],
                    "stdout": record["stdout"],
                }
                runs.append(run)
                counts = [len(turn["replies"]) for turn in record["turns"]]
                print(
                    f"{row['id']} {level}: exit={record['exit_code']} "
                    f"replies={counts}"
                )
        output = {
            "commit": commit,
            "levels": data["levels"],
            "baseline_note": data["note"],
            "runs": runs,
        }
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps(output, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"wrote {len(runs)} runs to {args.out}")
        return 0
    finally:
        if args.keep:
            print(f"kept temporary files in {temp}")
        else:
            import shutil
            shutil.rmtree(temp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
