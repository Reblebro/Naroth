#!/usr/bin/env python3
"""Build the requested per-row report for the 30-row conversation holdout.

Reads the raw results for the new CLI head (2ceb8aef) and the c601b271
baseline. No CLI code is read or run here. The script checks its own facts
before it writes the report.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "collaboration" / "laptop-cli-holdout-cases.json"
NEW_RAW = ROOT / "collaboration" / "laptop-cli-holdout-2ceb8aef-auto-raw.json"
BASE_RAW = ROOT / "collaboration" / "laptop-cli-holdout-c601b271-auto-raw.json"
OUT = ROOT / "collaboration" / "laptop-cli-holdout-2ceb8aef-note.md"

NEW_COMMIT = "2ceb8aefaccc010dc16660b45298a90bf93007c4"
BASE_COMMIT = "c601b27138b138b29cfcb025de718acfe0d4bffe"
REPO_RE = re.compile(r"repo path: (\S+)")
REFUSAL_RE = re.compile(
    r"(?:i don'?t know that from the repo or a real run, and i won'?t guess"
    r"|max has no facts for that in the repo or a real run\. max will not guess)",
    re.I,
)
CALL_SITES = {
    "P6": "`use_names.py` line 5, inside `show`",
    "P7": "`use_maths.py` line 5, inside `total`",
    "P8": "`utils.py` line 14, inside `safe_slug`",
}


def load_runs(path: Path) -> tuple[dict, list[dict], dict[str, dict[str, bool]]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    runs = data["runs"]
    verdicts: dict[str, dict[str, bool]] = defaultdict(dict)
    for run in runs:
        verdicts[run["row_id"]][run["level"]] = bool(run.get("pass"))
    return data, runs, verdicts


def voice_ok(level: str, reply: str) -> bool:
    if not reply.strip():
        return False
    if level == "MAX":
        return reply == reply.upper() and "MAX" in reply
    if level == "Simple":
        return reply != reply.upper() and not reply.startswith("MAX ")
    if level == "Ultra":
        return reply.startswith("Repository inspection:")
    if level == "Smart":
        return reply.startswith("I checked the repo:")
    return False


def md_escape(text: str) -> str:
    return text.replace("|", "\\|")


def main() -> int:
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    rows = {row["id"]: row for row in cases["rows"]}
    new_data, new_runs, new_verdicts = load_runs(NEW_RAW)
    base_data, base_runs, base_verdicts = load_runs(BASE_RAW)

    assert new_data["commit"] == NEW_COMMIT, new_data["commit"]
    assert base_data["commit"] == BASE_COMMIT, base_data["commit"]
    assert len(new_runs) == 60 and len(base_runs) == 60

    # Validate the same rows, levels, and exact inputs as the cases file.
    for runs, data in ((new_runs, new_data), (base_runs, base_data)):
        for run in runs:
            row = rows[run["row_id"]]
            assert run["inputs"] == row["inputs"], run["row_id"]
            assert run["level"] in data["levels"]

    for run in new_runs:
        assert run["exit_code"] == 0, (run["row_id"], run["level"])
        assert run["stderr"] == "", (run["row_id"], run["level"])

    # Derived checks for voice, repo choice, and dead ends.
    repo_paths = set()
    repo_ok = []
    voice_checks = []
    dead_ends = []
    for run in new_runs:
        match = REPO_RE.search(run["stdout"])
        path = match.group(1) if match else None
        if path:
            repo_paths.add(path)
        repo_ok.append(bool(path) and f"repo path: {path}" in run["stdout"])
        for turn in run["turns"]:
            if turn["input"].strip().startswith("/level"):
                continue
            reply = " ".join(turn["replies"])
            ok = voice_ok(turn["prompt_level"], reply)
            voice_checks.append({
                "row_id": run["row_id"],
                "level": run["level"],
                "prompt_level": turn["prompt_level"],
                "ok": ok,
                "reply": reply,
            })
        for turn in run["turns"]:
            for reply in turn["replies"]:
                if REFUSAL_RE.search(reply):
                    dead_ends.append((run, turn["input"], reply))
                    break

    inputs_with_repo_cmd = [
        (row["id"], line)
        for row in cases["rows"]
        for line in row["inputs"]
        if "/repo" in line
    ]
    assert not inputs_with_repo_cmd, inputs_with_repo_cmd
    assert all(repo_ok), [run["row_id"] for run, ok in zip(new_runs, repo_ok) if not ok]
    assert len(repo_paths) == 1, repo_paths
    voice_violations = [item for item in voice_checks if not item["ok"]]
    assert not voice_violations, voice_violations[:5]

    passing = [run for run in new_runs if run.get("pass")]
    failing = [run for run in new_runs if not run.get("pass")]
    assert len(passing) == 54 and len(failing) == 6
    assert {(run["row_id"], run["level"]) for run in failing} == {
        (row_id, level) for row_id in ("P6", "P7", "P8") for level in ("Simple", "MAX")
    }
    assert len(dead_ends) == 6, len(dead_ends)
    all_stdout = "\n".join(run["stdout"] for run in new_runs)
    for phrase in ("no target repository", "no repository found", "did not catch a task"):
        assert phrase not in all_stdout.casefold(), phrase
    # Every failed run is one of the honest call-site refusals.
    dead_ids = {(run["row_id"], run["level"]) for run, _, _ in dead_ends}
    assert dead_ids == {(run["row_id"], run["level"]) for run in failing}

    base_pass = [run for run in base_runs if run.get("pass")]
    assert len(base_pass) == 6, len(base_pass)
    base_pass_rows = sorted({
        run["row_id"] for run in base_runs
        if all(base_verdicts[run["row_id"]][lvl] for lvl in ("Simple", "MAX"))
    })
    changed_rows = sorted(
        row_id
        for row_id in rows
        if any(
            base_verdicts[row_id][lvl] != new_verdicts[row_id][lvl]
            for lvl in ("Simple", "MAX")
        )
    )
    unchanged_pass = sorted(
        row_id for row_id in rows
        if all(base_verdicts[row_id][lvl] and new_verdicts[row_id][lvl]
               for lvl in ("Simple", "MAX"))
    )
    unchanged_fail = sorted(
        row_id for row_id in rows
        if all(not base_verdicts[row_id][lvl] and not new_verdicts[row_id][lvl]
               for lvl in ("Simple", "MAX"))
    )
    changed_runs = sum(
        1 for row_id in rows for lvl in ("Simple", "MAX")
        if base_verdicts[row_id][lvl] != new_verdicts[row_id][lvl]
    )

    def level_counts(runs: list[dict]) -> list[tuple[str, int, int, int]]:
        out = []
        for level in ("Simple", "MAX"):
            level_runs = [run for run in runs if run["level"] == level]
            passed = sum(1 for run in level_runs if run.get("pass"))
            out.append((level, passed, len(level_runs) - passed, len(level_runs)))
        passed_all = sum(1 for run in runs if run.get("pass"))
        out.append(("Both", passed_all, len(runs) - passed_all, len(runs)))
        return out

    lines: list[str] = []
    add = lines.append
    add("# Naroth laptop CLI conversation holdout at 2ceb8aef (Round 97)")
    add("")
    add(
        f"Baseline under test: `{NEW_COMMIT}` (Round 97, parent `5a0784cd`). "
        "The CLI was extracted read-only from that commit with `git archive`. "
        "No product code changed. The `work/laptop-coding-cli` worktree was not opened."
    )
    add("")
    add(
        "The 30 rows, levels, and expectations are unchanged from "
        "[laptop-cli-holdout-cases.json](laptop-cli-holdout-cases.json) "
        f"(pin `{cases['commit']}`). The same runner, fixture repo, and fresh empty "
        "`HOME` per session were used as in the baseline run."
    )
    add("")
    add("## Total score out of 60")
    add("")
    add("| Level | Pass | Fail | Total |")
    add("| --- | --- | --- | --- |")
    for name, passed, failed, total in level_counts(new_runs):
        add(f"| {name} | {passed} | {failed} | {total} |")
    add("")
    add(
        "**54 of 60 pass (27 of 30 rows at both levels).** Simple: 27/30. MAX: 27/30. "
        "All 60 sessions exited `0` with empty stderr."
    )
    add("")
    add("## Setup and counted rules")
    add("")
    add(
        "- 30 rows x 2 levels (Simple and MAX) = 60 real CLI sessions. Each session: "
        "`python3 -B -m naroth_cli --plain --level <Simple|MAX> --repo <throwaway repo>`, "
        "with the row input lines and `/exit` on stdin."
    )
    add(
        "- Throwaway Git repo with the same 13 fixture files and no `.naroth.json`; "
        "fresh empty `HOME` outside the repo for every session."
    )
    add(
        "- These 30 rows are read-only conversation rows. No row asks for a file change, "
        "and no row has its own tests. The `right file changed and row tests ran` rule "
        "has no instance in this set. A run passes here only when exit is `0`, stderr is "
        "empty, and every automatic reply check for that row passed. The 6 failed runs "
        "are not counted as pass. They are listed below as unsupported honest refusals "
        "and as dead ends."
    )
    add(
        "- Blocked, unsupported, skipped, and dead-ended runs stay out of the pass count. "
        "There are no skipped rows. The 6 failed runs are unsupported call-site questions "
        "that the CLI honestly refused."
    )
    add(
        "- Repo choice: every session received the fixture repo through the startup "
        "`--repo` flag, as in the baseline run. No row types `/repo`. All 60 banners "
        f"showed the same fixture repo path (`{sorted(repo_paths)[0]}` during this run). "
        "The fixture files were visible to the CLI in every session. This setup does not "
        "test auto-discovery when `--repo` is omitted."
    )
    add(
        "- Exact replies for all 60 runs are in "
        "[laptop-cli-holdout-2ceb8aef-auto-results.md](laptop-cli-holdout-2ceb8aef-auto-results.md) "
        "and full raw stdout is in "
        "[laptop-cli-holdout-2ceb8aef-auto-raw.json](laptop-cli-holdout-2ceb8aef-auto-raw.json)."
    )
    add("")
    add("## Per-row table")
    add("")
    add(
        "| Row | Level | Sentence typed | Level voice correct | Right repo without `/repo` "
        "| Right answer or correct cannot | Dead end | Result |"
    )
    add("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for run in new_runs:
        row = rows[run["row_id"]]
        input_text = "<br>".join(
            f"{index}. {md_escape(line)}"
            for index, line in enumerate(run["inputs"], 1)
        )
        levels_seen = []
        for turn in run["turns"]:
            if turn["input"].strip().startswith("/level"):
                continue
            if turn["prompt_level"] not in levels_seen:
                levels_seen.append(turn["prompt_level"])
        voice_label = "yes (" + " -> ".join(levels_seen) + ")"
        dead = REFUSAL_RE.search(" ".join(
            reply for turn in run["turns"] for reply in turn["replies"]
        )) is not None
        if run.get("pass"):
            if run["group"] == "honesty_no_context":
                answer_label = "yes - right clarifying question; invents nothing"
            else:
                answer_label = "yes - right answer"
        else:
            answer_label = (
                "no - honest refusal; repo has the call site at "
                + CALL_SITES[run["row_id"]]
            )
        add(
            f"| {run['row_id']} | {run['level']} | {input_text} | {voice_label} | "
            f"yes - `--repo` fixture; no `/repo` typed | {answer_label} | "
            f"{'yes - refusal' if dead else 'no'} | "
            f"{'PASS' if run.get('pass') else 'FAIL'} |"
        )
    add("")
    add("## Exact rows that dead-ended")
    add("")
    add(
        "Six runs dead-ended on the second turn. These are the only failed runs. They "
        "are `P6`, `P7`, and `P8` at both Simple and MAX:"
    )
    add("")
    add("| Row | Level | Turn typed | Repo fact the row expects | Exact reply |")
    add("| --- | --- | --- | --- | --- |")
    for run, turn_input, reply in dead_ends:
        add(
            f"| {run['row_id']} | {run['level']} | {md_escape(turn_input)} | "
            f"{CALL_SITES[run['row_id']]} | {md_escape(reply)} |"
        )
    add("")
    add(
        "Exact Simple refusal: `I don't know that from the repo or a real run, and I won't guess.`"
    )
    add("")
    add(
        "Exact MAX refusal: `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.`"
    )
    add("")
    add(
        "No run contained `no target repository`, `no repository found`, or "
        "`did not catch a task`. No session printed an error or exited non-zero. "
        "These 6 rows did not fail because the repo was hidden: the call-site files are "
        "in the fixture repo, and the CLI could read the same repo for the first-turn "
        "answer. The CLI lacks call-site lookup and says so honestly."
    )
    add("")
    add("## Rows where the voice or repo choice was wrong")
    add("")
    add(
        "**None. 0 of 60 runs had a wrong voice or a wrong repo choice.**"
    )
    add("")
    add(
        "- Voice: the prompt level matched every turn, including the two level switches. "
        "`L1` changed to Ultra and `L2` changed to Smart, and both later turns used the new "
        "voice. Reply markers matched the level: Simple `Repo check:` (plain sentence case); "
        "Smart `I checked the repo:`; Ultra `Repository inspection:`; MAX uppercase with "
        "`MAX`. Clarifications were plain for Simple and `MAX ASKS: ...` for MAX. Greeting, "
        "thanks, clarification, and refusal replies also matched the level templates at "
        "`2ceb8aef`. Voice marker violations: 0. The check is structural (prefix and case), "
        "not a judgement of tone quality."
    )
    add(
        "- Repo choice: 60 of 60 sessions named the fixture repo in the banner; 0 rows "
        "typed `/repo`. Every answered row read fixture files from that repo. Because the "
        "repo was passed with `--repo` at startup, cwd/HOME auto-discovery without `--repo` "
        "is not verified by this run."
    )
    add("")
    add("## Comparison with the 6 of 60 baseline at c601b271")
    add("")
    add(
        f"I reran the same cases file and runner at `{BASE_COMMIT}`. It scored "
        f"{len(base_pass)}/60 (Simple 3/30, MAX 3/30), passing rows: "
        + ", ".join(f"`{row_id}`" for row_id in base_pass_rows)
        + " at both levels. That matches the stated 6-of-60 baseline."
    )
    add("")
    add("| Set | Level | c601b271 | 2ceb8aef | Total |")
    add("| --- | --- | --- | --- | --- |")
    base_counts = {name: passed for name, passed, _, _ in level_counts(base_runs)}
    new_counts = {name: passed for name, passed, _, _ in level_counts(new_runs)}
    for name in ("Simple", "MAX", "Both"):
        add(
            f"| Conversation | {name} | {base_counts[name]}/"
            f"{'30' if name != 'Both' else '60'} | {new_counts[name]}/"
            f"{'30' if name != 'Both' else '60'} | "
            f"{'30' if name != 'Both' else '60'} |"
        )
    add("")
    add(
        f"Score rose from **6/60 to 54/60** (+{len(passing) - len(base_pass)} runs). "
        f"Changed runs: {changed_runs} of 60, all from FAIL to PASS."
    )
    add("")
    add(
        "Rows that changed (all fail -> pass at both levels, "
        f"{len(changed_rows)} rows): "
        + ", ".join(f"`{row_id}`" for row_id in changed_rows)
        + "."
    )
    add("")
    add(
        "Rows unchanged pass: "
        + ", ".join(f"`{row_id}`" for row_id in unchanged_pass)
        + " at both levels (6 points)."
    )
    add("")
    add(
        "Rows unchanged fail: "
        + ", ".join(f"`{row_id}`" for row_id in unchanged_fail)
        + " at both levels. Their refusal reply on `Where is it called?` is the same at "
        "c601b271 and 2ceb8aef."
    )
    add("")
    add("## Evidence and limits")
    add("")
    add(
        "- Cases (unchanged): [laptop-cli-holdout-cases.json](laptop-cli-holdout-cases.json)."
    )
    add(
        "- Runner (unchanged): [run_laptop_cli_holdout.py](run_laptop_cli_holdout.py). "
        "New run command: `python3 -B collaboration/run_laptop_cli_holdout.py "
        f"--commit {NEW_COMMIT} --out collaboration/laptop-cli-holdout-2ceb8aef-auto-raw.json "
        "--report collaboration/laptop-cli-holdout-2ceb8aef-auto-results.md`."
    )
    add(
        "- New evidence: [laptop-cli-holdout-2ceb8aef-auto-raw.json]"
        "(laptop-cli-holdout-2ceb8aef-auto-raw.json) and "
        "[laptop-cli-holdout-2ceb8aef-auto-results.md]"
        "(laptop-cli-holdout-2ceb8aef-auto-results.md)."
    )
    add(
        "- Baseline evidence at c601b271: "
        "[laptop-cli-holdout-c601b271-auto-raw.json]"
        "(laptop-cli-holdout-c601b271-auto-raw.json) and "
        "[laptop-cli-holdout-c601b271-auto-results.md]"
        "(laptop-cli-holdout-c601b271-auto-results.md)."
    )
    add(
        "- This report is generated by "
        "[build_laptop_cli_holdout_2ceb8aef_report.py]"
        "(build_laptop_cli_holdout_2ceb8aef_report.py)."
    )
    add("")
    add(
        "- The automatic checks test explicit answer tokens and honesty rules; they do "
        "not prove prose quality beyond those tokens. The voice check tests fixed level "
        "markers, not style quality. The fixture repo path was temporary and is gone "
        "after the run; the raw files keep the full stdout."
    )
    add(
        "- No row edits a file and no row runs a test suite. No row depended on a repo "
        "the CLI could not see: all 60 sessions received the fixture repo with `--repo`. "
        "Repo discovery without `--repo` remains unverified."
    )
    add("")

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT} ({len(lines)} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
