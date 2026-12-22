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
    if not isinstance(rows, list) or not rows:
        raise ValueError("cases file must have rows")
    row_count = data.get("row_count")
    if row_count is not None:
        if len(rows) != row_count:
            raise ValueError(f"cases file needs {row_count} rows, has {len(rows)}")
    elif "group_counts" not in data and len(rows) != 30:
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
        for check, text in row["checks"].items():
            if not str(text or "").strip():
                raise ValueError(f"{row.get('id')} has empty check {check}")
        group = row.get("group")
        groups[group] = groups.get(group, 0) + 1
    if "group_counts" in data:
        if groups != data["group_counts"]:
            raise ValueError(
                f"group counts {groups} do not match {data['group_counts']}"
            )
    elif groups != EXPECTED_GROUPS:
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


def _norm(text: str) -> str:
    return " ".join(str(text or "").split())


def _eval_spec(spec: dict, reply: str) -> bool:
    kind = spec.get("type")
    folded = reply.casefold()
    if kind == "contains":
        return _norm(spec["text"]).casefold() in folded
    if kind == "regex":
        return re.search(spec["pattern"], reply, re.IGNORECASE) is not None
    if kind == "not_contains":
        return _norm(spec["text"]).casefold() not in folded
    if kind == "not_regex":
        return re.search(spec["pattern"], reply, re.IGNORECASE) is None
    if kind == "key":
        key = _norm(spec["key"]).casefold()
        if key in folded:
            return True
        parts = [part for part in key.split(".") if part]
        return all(
            re.search(r"(?<![a-z0-9_])" + re.escape(part) + r"(?![a-z0-9_])", folded)
            for part in parts
        )
    if kind == "any_of":
        for option in spec["options"]:
            if all(_eval_spec(item, reply) for item in option):
                return True
        return False
    raise ValueError(f"unknown auto check type {kind!r}")


def _reply_for_spec(spec: dict, replies: list[str],
                    turn_replies: list[list[str]]) -> str:
    turn = spec.get("turn")
    if turn is None:
        return _norm(" ".join(replies))
    if not isinstance(turn, int) or turn == 0:
        raise ValueError(f"bad auto turn {turn!r}")
    index = turn - 1 if turn > 0 else len(turn_replies) + turn
    if index < 0 or index >= len(turn_replies):
        raise ValueError(f"auto turn {turn} is out of range for {len(turn_replies)} turns")
    return _norm(" ".join(turn_replies[index]))


def evaluate_auto(row: dict, replies: list[str],
                  turn_replies: list[list[str]] | None = None) -> dict:
    auto = row.get("auto") or {}
    must = auto.get("must") or []
    must_not = auto.get("must_not") or []
    if turn_replies is None:
        turn_replies = [replies]
    results = []
    check_status = {name: True for name in row["checks"]}
    covered = {name: False for name in row["checks"]}
    for expected, specs in (("must", must), ("must_not", must_not)):
        for spec in specs:
            reply = _reply_for_spec(spec, replies, turn_replies)
            matched = _eval_spec(spec, reply)
            ok = matched if expected == "must" else not matched
            check = spec.get("check")
            if check in check_status:
                covered[check] = True
                check_status[check] = check_status[check] and ok
            results.append({
                "check": check,
                "expected": expected,
                "type": spec.get("type"),
                "label": spec.get("label") or spec.get("text") or spec.get("pattern") or spec.get("key"),
                "pass": ok,
            })
    for name in check_status:
        if not covered[name]:
            raise ValueError(f"{row['id']} has no auto check for {name}")
    return {
        "pass": bool(replies) and all(item["pass"] for item in results),
        "checks": check_status,
        "results": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument("--report-title", default="Naroth laptop CLI holdout results")
    parser.add_argument("--commit", default=None,
                        help="override the cases file baseline commit (full 40 hex); rows and expectations stay unchanged")
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--keep", action="store_true",
                        help="keep the temporary source, fixture repo, and homes")
    args = parser.parse_args()

    data = load_cases(args.cases)
    cases_commit = data["commit"]
    data["cases_commit"] = cases_commit
    if args.commit:
        if not re.fullmatch(r"[a-f0-9]{40}", args.commit):
            parser.error("--commit needs a full 40-hex commit")
        data["commit"] = args.commit
    commit = data["commit"]
    has_auto = any(row.get("auto") for row in data["rows"])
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
                replies = [reply for turn in record["turns"] for reply in turn["replies"]]
                turn_replies = [turn["replies"] for turn in record["turns"]]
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
                if row.get("auto"):
                    auto = evaluate_auto(row, replies, turn_replies)
                    run["auto"] = auto
                    run["pass"] = bool(
                        auto["pass"] and record["exit_code"] == 0
                        and not record["stderr"].strip()
                    )
                runs.append(run)
                counts = [len(turn["replies"]) for turn in record["turns"]]
                extra = f" pass={run['pass']}" if "pass" in run else ""
                print(
                    f"{row['id']} {level}: exit={record['exit_code']} "
                    f"replies={counts}{extra}"
                )
        output = {
            "commit": commit,
            "cases_commit": cases_commit,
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
        if args.report:
            write_report(args.report, data, runs, args.cases, args.out,
                         args.report_title)
            print(f"wrote report to {args.report}")
        return 0
    finally:
        if args.keep:
            print(f"kept temporary files in {temp}")
        else:
            import shutil
            shutil.rmtree(temp, ignore_errors=True)


def write_report(path: Path, data: dict, runs: list[dict], cases_path: Path,
                 raw_path: Path, title: str) -> None:
    rows = {row["id"]: row for row in data["rows"]}
    check_names = list(data["rows"][0]["checks"].keys())
    cases_commit = data.get("cases_commit", data["commit"])
    override = ""
    commit_arg = f" --commit {data['commit']}" if cases_commit != data["commit"] else ""
    if cases_commit != data["commit"]:
        override = (
            f" The cases file pin is `{cases_commit}`; this re-baseline overrode "
            "it with `--commit`. Rows and expectations are unchanged."
        )
    lines = [
        f"# {title}",
        "",
        f"Baseline under test: `{data['commit']}`. The CLI was extracted "
        "read-only from that commit with `git archive`. No CLI branch worktree "
        "was opened." + override,
        "",
        f"Cases ({len(data['rows'])} rows with exact inputs, expected behaviour in "
        "plain words, person-judgeable checks, must/must-not pairs, and automatic "
        f"checks): [{cases_path.name}]({cases_path.name}).",
        f"Runner: [run_laptop_cli_holdout.py](run_laptop_cli_holdout.py). Raw results "
        f"with full stdout and stderr: [{raw_path.name}]({raw_path.name}).",
        "",
        "## Setup",
        "",
        f"- {len(data['rows'])} rows x 2 levels (Simple and MAX) = {len(runs)} real CLI sessions.",
        f"- Throwaway Git repo with {len(data['fixture'])} fixture files and no `.naroth.json`.",
        "- Fresh empty `HOME` outside the repo for every session.",
        "- Command: `python3 -B -m naroth_cli --plain --level <Simple|MAX> --repo <throwaway repo>`, with the row input line and `/exit` on stdin.",
        f"- Reproduce with `python3 -B collaboration/run_laptop_cli_holdout.py --cases "
        f"{cases_path.as_posix()}{commit_arg} --out {raw_path.as_posix()} --report "
        f"{path.as_posix()}`.",
        "- Replies below are exact panel text with CLI line wrapping removed. Full raw stdout is in the raw results file.",
        "- Pass means: exit code 0, stderr empty, and every automatic check passed. Automatic checks cover the person checks named in the cases file.",
        "",
        "## Results",
        "",
        "| Row | Group | Level | Exact input | Exact reply | Exit | "
        + " | ".join(check_names) + " | Pass |",
        "| --- | --- | --- | --- | --- | --- | "
        + " | ".join("---" for _ in check_names) + " | --- |",
    ]
    for run in runs:
        replies = [turn["replies"] for turn in run["turns"]]
        reply_text = " || ".join(
            f"turn {index}: " + " / ".join(turn or ["(no reply)"])
            for index, turn in enumerate(replies, 1)
        ).replace("|", "\\|")
        if not reply_text:
            reply_text = "(no reply)"
        input_text = "<br>".join(
            f"{index}. {line}" for index, line in enumerate(run["inputs"], 1)
        )
        auto = run.get("auto") or {}
        statuses = auto.get("checks") or {}
        cells = ["yes" if statuses.get(name) else "no" for name in check_names]
        verdict = "PASS" if run.get("pass") else "FAIL"
        lines.append(
            f"| {run['row_id']} | {run['group']} | {run['level']} | {input_text} | "
            f"{reply_text} | {run['exit_code']} | " + " | ".join(cells) + f" | {verdict} |"
        )
    total = len(runs)
    lines.extend(["", "## Counts against today's code", "", "| Level | Pass | Fail | Total |", "| --- | --- | --- | --- |"])
    for level in data["levels"]:
        level_runs = [run for run in runs if run["level"] == level]
        passed = sum(1 for run in level_runs if run.get("pass"))
        lines.append(f"| {level} | {passed} | {len(level_runs) - passed} | {len(level_runs)} |")
    passed_all = sum(1 for run in runs if run.get("pass"))
    lines.append(f"| Both | {passed_all} | {total - passed_all} | {total} |")
    passing = sorted({run["row_id"] for run in runs if run.get("pass")})
    failing = [run for run in runs if not run.get("pass")]
    lines.extend(["", f"Rows passing at both levels today: {', '.join(f'`{i}`' for i in passing) or 'none'}.", "", "## Failures a fair fix must turn green", ""])
    by_group: dict[str, list[dict]] = {}
    for run in failing:
        by_group.setdefault(run["group"], []).append(run)
    for group, group_runs in by_group.items():
        ids = ", ".join(f"{run['row_id']} ({run['level']})" for run in group_runs)
        lines.append(f"- **{group} ({len(group_runs)} runs):** {ids}.")
    lines.append("")
    for row_id, row in rows.items():
        if any(run["row_id"] == row_id and not run.get("pass") for run in runs):
            lines.append(f"- **{row_id}:** {row['expected']}")
    lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
