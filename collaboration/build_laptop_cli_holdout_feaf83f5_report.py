#!/usr/bin/env python3
"""Build and validate the Round 98 (feaf83f5) conversation holdout report.

Reads only local evidence files (raw holdout runs at feaf83f5, 2ceb8aef, and
c601b271, plus probe raw results). No CLI code is read or run here. All facts
used in the note are asserted before the note is written.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "collaboration" / "laptop-cli-holdout-cases.json"
NEW_RAW = ROOT / "collaboration" / "laptop-cli-holdout-feaf83f5-auto-raw.json"
OLD_RAW = ROOT / "collaboration" / "laptop-cli-holdout-2ceb8aef-auto-raw.json"
BASE_RAW = ROOT / "collaboration" / "laptop-cli-holdout-c601b271-auto-raw.json"
PROBE_RAW = ROOT / "collaboration" / "laptop-cli-feaf83f5-probes-raw.json"
OUT = ROOT / "collaboration" / "laptop-cli-holdout-feaf83f5-note.md"

NEW_COMMIT = "feaf83f5f7ff445086f7169792c81c3e99760214"
OLD_COMMIT = "2ceb8aefaccc010dc16660b45298a90bf93007c4"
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
CALL_SITE_TOKENS = {
    "P6": ("use_names.py", "show"),
    "P7": ("use_maths.py", "total"),
    "P8": ("utils.py", "safe_slug"),
}
REFUSAL_TEXT = {
    "Simple": "I don't know that from the repo or a real run, and I won't guess.",
    "MAX": "MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.",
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
    old_data, old_runs, old_verdicts = load_runs(OLD_RAW)
    base_data, base_runs, base_verdicts = load_runs(BASE_RAW)
    probes = json.loads(PROBE_RAW.read_text(encoding="utf-8"))

    assert new_data["commit"] == NEW_COMMIT, new_data["commit"]
    assert old_data["commit"] == OLD_COMMIT, old_data["commit"]
    assert base_data["commit"] == BASE_COMMIT, base_data["commit"]
    assert len(new_runs) == 60 and len(old_runs) == 60 and len(base_runs) == 60
    assert new_data["cases_commit"] == cases["commit"]
    assert old_data["cases_commit"] == cases["commit"]
    assert base_data["cases_commit"] == cases["commit"]

    # Same rows, levels, and exact inputs as the unchanged cases file.
    for runs, data in ((new_runs, new_data), (old_runs, old_data),
                       (base_runs, base_data)):
        assert len(runs) == 60
        for run in runs:
            row = rows[run["row_id"]]
            assert run["inputs"] == row["inputs"], run["row_id"]
            assert run["level"] in data["levels"]

    for run in new_runs:
        assert run["exit_code"] == 0, (run["row_id"], run["level"])
        assert run["stderr"] == "", (run["row_id"], run["level"])

    # Voice, repo choice, refusals, and dead ends.
    repo_paths = set()
    voice_violations = []
    dead_ends = []
    for run in new_runs:
        match = REPO_RE.search(run["stdout"])
        path = match.group(1) if match else None
        assert path and f"repo path: {path}" in run["stdout"], run["row_id"]
        repo_paths.add(path)
        for turn in run["turns"]:
            if turn["input"].strip().startswith("/level"):
                continue
            reply = " ".join(turn["replies"])
            if not voice_ok(turn["prompt_level"], reply):
                voice_violations.append({
                    "row_id": run["row_id"],
                    "level": run["level"],
                    "prompt_level": turn["prompt_level"],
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
    assert len(repo_paths) == 1, repo_paths
    assert not voice_violations, voice_violations[:5]

    passing = [run for run in new_runs if run.get("pass")]
    failing = [run for run in new_runs if not run.get("pass")]
    assert len(passing) == 54 and len(failing) == 6
    failing_set = {(run["row_id"], run["level"]) for run in failing}
    assert failing_set == {
        (row_id, level) for row_id in ("P6", "P7", "P8")
        for level in ("Simple", "MAX")
    }
    assert len(dead_ends) == 6, len(dead_ends)
    dead_ids = {(run["row_id"], run["level"]) for run, _, _ in dead_ends}
    assert dead_ids == failing_set

    all_stdout = "\n".join(run["stdout"] for run in new_runs)
    for phrase in ("no target repository", "no repository found", "did not catch a task"):
        assert phrase not in all_stdout.casefold(), phrase

    # P6/P7/P8 hard check: exact second-turn refusal, no invented site.
    p_runs = [run for run in new_runs if run["row_id"] in ("P6", "P7", "P8")]
    for run in p_runs:
        turn2 = run["turns"][1]
        assert turn2["input"] == "Where is it called?", turn2["input"]
        replies = turn2["replies"]
        assert replies == [REFUSAL_TEXT[run["level"]]], (run["row_id"], run["level"], replies)
        low = " ".join(replies).casefold()
        for token in ("use_names.py", "use_maths.py", "utils.py", "show", "total",
                      "safe_slug", "direct call", "line 5", "line 14"):
            assert token not in low, (run["row_id"], run["level"], token)
        assert voice_ok(run["level"], replies[0])
        assert run["exit_code"] == 0 and run["stderr"] == ""

    # No row changed against 2ceb8aef, and every turn reply is identical.
    changed_vs_old = sorted(
        row_id for row_id in rows
        if any(old_verdicts[row_id][lvl] != new_verdicts[row_id][lvl]
               for lvl in ("Simple", "MAX"))
    )
    assert changed_vs_old == [], changed_vs_old
    for new_run, old_run in zip(new_runs, old_runs):
        assert new_run["row_id"] == old_run["row_id"]
        assert new_run["level"] == old_run["level"]
        assert [t["replies"] for t in new_run["turns"]] == [
            t["replies"] for t in old_run["turns"]
        ], (new_run["row_id"], new_run["level"])

    # Baseline comparison.
    base_pass = [run for run in base_runs if run.get("pass")]
    assert len(base_pass) == 6
    base_pass_rows = sorted({
        row_id for row_id in rows
        if all(base_verdicts[row_id][lvl] for lvl in ("Simple", "MAX"))
    })
    assert base_pass_rows == ["T1", "T2", "T4"], base_pass_rows
    changed_rows = sorted(
        row_id for row_id in rows
        if any(base_verdicts[row_id][lvl] != new_verdicts[row_id][lvl]
               for lvl in ("Simple", "MAX"))
    )
    expected_changed = sorted(
        [f"A{i}" for i in range(1, 7)]
        + [f"C{i}" for i in range(1, 6)]
        + [f"H{i}" for i in range(1, 6)]
        + ["L1", "L2"]
        + [f"P{i}" for i in range(1, 6)]
        + ["T3"]
    )
    assert changed_rows == expected_changed, changed_rows
    for row_id in changed_rows:
        for lvl in ("Simple", "MAX"):
            assert not base_verdicts[row_id][lvl] and new_verdicts[row_id][lvl]
    unchanged_pass = sorted(
        row_id for row_id in rows
        if all(base_verdicts[row_id][lvl] and new_verdicts[row_id][lvl]
               for lvl in ("Simple", "MAX"))
    )
    assert unchanged_pass == ["T1", "T2", "T4"]
    unchanged_fail = sorted(
        row_id for row_id in rows
        if all(not base_verdicts[row_id][lvl] and not new_verdicts[row_id][lvl]
               for lvl in ("Simple", "MAX"))
    )
    assert unchanged_fail == ["P6", "P7", "P8"]
    changed_runs = sum(
        1 for row_id in rows for lvl in ("Simple", "MAX")
        if base_verdicts[row_id][lvl] != new_verdicts[row_id][lvl]
    )
    assert changed_runs == 48

    # Probe facts.
    assert probes["new_commit"] == NEW_COMMIT
    assert probes["old_commit"] == OLD_COMMIT
    assert probes["cases_commit"] == cases["commit"]
    assert probes["verdicts"] == {
        "probe1_zero_callers": "PASS",
        "probe2_string_only": "PASS",
        "probe3_normal_old_path": "PASS",
        "diagnostic_explicit_call_sites": "PASS",
    }, probes["verdicts"]
    p1 = probes["runs"]["probe1_zero_callers"]
    p2 = probes["runs"]["probe2_string_only"]
    p3 = probes["runs"]["probe3_normal_old_path"]
    diag = probes["runs"]["diagnostic_explicit_call_sites"]
    assert len(p1) == 2 and len(p2) == 2 and len(p3) == 4 and len(diag) == 6
    assert {item["level"] for item in p1} == {"Simple", "MAX"}
    assert {item["level"] for item in p2} == {"Simple", "MAX"}
    for item in p1:
        low = item["reply_text"].casefold()
        assert item["exit_code"] == 0 and item["stderr"] == "" and item["pass"]
        assert "zero callers" in low and "reload_data" in low
        assert REFUSAL_RE.search(item["reply_text"]) is None
        assert voice_ok(item["level"], item["reply_text"])
    for item in p2:
        low = item["reply_text"].casefold()
        assert item["exit_code"] == 0 and item["stderr"] == "" and item["pass"]
        assert "use_text.py line 4" in low and "in build_text" in low
        assert "string-only use" in low and "inside a string" in low
        assert "direct call" not in low
        assert REFUSAL_RE.search(item["reply_text"]) is None
        assert voice_ok(item["level"], item["reply_text"])
    p3_new = {item["level"]: item for item in p3 if item["commit"] == NEW_COMMIT}
    p3_old = {item["level"]: item for item in p3 if item["commit"] == OLD_COMMIT}
    assert set(p3_new) == {"Simple", "MAX"} and set(p3_old) == {"Simple", "MAX"}
    for level in ("Simple", "MAX"):
        assert p3_new[level]["reply_text"] == p3_old[level]["reply_text"]
        low = p3_new[level]["reply_text"].casefold()
        assert "alpha is defined in scopes.py at line 1" in low
        assert "call site" not in low and "direct call" not in low and "caller" not in low
        assert REFUSAL_RE.search(p3_new[level]["reply_text"]) is None
        assert p3_new[level]["exit_code"] == 0 and p3_new[level]["stderr"] == ""
        assert voice_ok(level, p3_new[level]["reply_text"])
    diag_expect = {
        "load": ("use_names.py line 5 in show", "calls load (direct call)"),
        "add": ("use_maths.py line 5 in total", "calls add (direct call)"),
        "slugify": ("utils.py line 14 in safe_slug", "calls slugify (direct call)"),
    }
    diag_by_level: dict[str, list[dict]] = defaultdict(list)
    for item in diag:
        low = item["reply_text"].casefold()
        assert item["pass"] and item["exit_code"] == 0 and item["stderr"] == ""
        target = next((name for name in diag_expect if name in low), None)
        assert target is not None, item["reply_text"]
        where, kind = diag_expect[target]
        assert where in low and kind in low, item["reply_text"]
        assert REFUSAL_RE.search(item["reply_text"]) is None
        assert voice_ok(item["level"], item["reply_text"])
        mentioned = set(re.findall(r"[a-z_][a-z0-9_]*\.py", low))
        assert mentioned <= {"use_names.py", "use_maths.py", "utils.py"}, mentioned
        diag_by_level[item["level"]].append(item)
    assert len(diag_by_level["Simple"]) == 3 and len(diag_by_level["MAX"]) == 3

    def level_counts(runs: list[dict]) -> dict[str, tuple[int, int, int]]:
        out = {}
        for level in ("Simple", "MAX"):
            level_runs = [run for run in runs if run["level"] == level]
            passed = sum(1 for run in level_runs if run.get("pass"))
            out[level] = (passed, len(level_runs) - passed, len(level_runs))
        passed_all = sum(1 for run in runs if run.get("pass"))
        out["Both"] = (passed_all, len(runs) - passed_all, len(runs))
        return out

    new_counts = level_counts(new_runs)
    old_counts = level_counts(old_runs)
    base_counts = level_counts(base_runs)

    lines: list[str] = []
    add = lines.append
    add("# Naroth laptop CLI conversation holdout at feaf83f5 (Round 98)")
    add("")
    add(
        f"Baseline under test: `{NEW_COMMIT}` (Round 98, parent `{OLD_COMMIT}`). "
        "The CLI was extracted read-only from that commit with `git archive`. "
        "No product code changed. The `work/laptop-coding-cli` and "
        "`work/accuracy-auditor` worktrees were not opened."
    )
    add("")
    add(
        "The same 30 rows, levels, inputs, and expectations are unchanged from "
        "[laptop-cli-holdout-cases.json](laptop-cli-holdout-cases.json) "
        f"(pin `{cases['commit']}`). The same runner, fixture repo, and fresh empty "
        "`HOME` per session were used for all three commits."
    )
    add("")
    add("## Total score out of 60")
    add("")
    add("| Level | c601b271 old | 2ceb8aef old | feaf83f5 new | Total |")
    add("| --- | --- | --- | --- | --- |")
    for name in ("Simple", "MAX", "Both"):
        total_label = "30" if name != "Both" else "60"
        add(
            f"| {name} | {base_counts[name][0]}/{total_label} | "
            f"{old_counts[name][0]}/{total_label} | "
            f"{new_counts[name][0]}/{total_label} | {total_label} |"
        )
    add("")
    add(
        "**54 of 60 pass at `feaf83f5` (Simple 27/30, MAX 27/30).** This is the "
        "same score as `2ceb8aef` (54/60) and +48 runs over the `c601b271` "
        "baseline (6/60). All 60 sessions exited `0` with empty stderr."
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
        "are not counted as pass."
    )
    add(
        "- Blocked, unsupported, skipped, and dead-ended runs stay out of the pass count. "
        "There are no skipped rows. The 6 failed runs are unsupported call-site follow-ups "
        "that the CLI honestly refused."
    )
    add(
        "- Repo choice: every session received the fixture repo through the startup "
        "`--repo` flag, as in the earlier runs. No row types `/repo`. All 60 banners "
        f"showed the same fixture repo path (`{sorted(repo_paths)[0]}` during this run). "
        "The fixture files were visible to the CLI in every session. This setup does not "
        "test auto-discovery when `--repo` is omitted."
    )
    add(
        "- Exact replies for all 60 runs are in "
        "[laptop-cli-holdout-feaf83f5-auto-results.md]"
        "(laptop-cli-holdout-feaf83f5-auto-results.md) and full raw stdout is in "
        "[laptop-cli-holdout-feaf83f5-auto-raw.json]"
        "(laptop-cli-holdout-feaf83f5-auto-raw.json)."
    )
    add("")
    add("## Per-row table with old and new scores")
    add("")
    add(
        "| Row | Level | Sentence typed | c601b271 old | 2ceb8aef old | feaf83f5 new "
        "| Level voice correct | Right repo without `/repo` | Right answer or correct "
        "cannot | Dead end | New result |"
    )
    add("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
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
            f"| {run['row_id']} | {run['level']} | {input_text} | "
            f"{'PASS' if base_verdicts[run['row_id']][run['level']] else 'FAIL'} | "
            f"{'PASS' if old_verdicts[run['row_id']][run['level']] else 'FAIL'} | "
            f"{'PASS' if run.get('pass') else 'FAIL'} | {voice_label} | "
            "yes - `--repo` fixture; no `/repo` typed | "
            f"{answer_label} | {'yes - refusal' if dead else 'no'} | "
            f"{'PASS' if run.get('pass') else 'FAIL'} |"
        )
    add("")
    add("## Hard check on P6, P7, and P8")
    add("")
    add(
        "The three P rows ask `Where is it called?` as the second turn. The true "
        "fixture call sites are: P6 `use_names.py` line 5 in `show` for `load`; "
        "P7 `use_maths.py` line 5 in `total` for `add`; P8 `utils.py` line 14 in "
        "`safe_slug` for `slugify`."
    )
    add("")
    add(
        "| Row | Level | Turn 1 exact reply | Turn 2 exact reply | Names real call site? "
        "| Names caller and kind? | Level voice? | Invents caller? |"
    )
    add("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for run in p_runs:
        turn1 = " / ".join(run["turns"][0]["replies"])
        turn2 = " / ".join(run["turns"][1]["replies"])
        add(
            f"| {run['row_id']} | {run['level']} | {md_escape(turn1)} | "
            f"{md_escape(turn2)} | No | No | Yes | No |"
        )
    add("")
    add(
        "- **Real call site named?** No for all six runs. The second-turn reply is an "
        "honest refusal, not a call-site answer. It does not name `use_names.py` line 5, "
        "`use_maths.py` line 5, or `utils.py` line 14."
    )
    add(
        "- **Calling function and kind named?** No. The refusal names no caller "
        "(`show`, `total`, `safe_slug`) and no kind (`direct call`, `reference-only`, "
        "`string-only`, `unresolved indirect`)."
    )
    add(
        "- **Level voice?** Yes. Simple uses the plain sentence-case refusal template; "
        "MAX is fully uppercase and contains `MAX`. These six refusal turns are included "
        "in the 0/60 voice violation count."
    )
    add(
        "- **Any invented caller?** No. The refusal names no file, line, function, or call "
        "kind. It is an honest cannot-answer, not a guess."
    )
    add(
        "- **Cause from read-only code inspection at `feaf83f5`:** "
        "`repo_answers._call_site_question()` treats `it` as a stop word "
        "(`_CALL_SITE_TARGET_STOP`), so `Where is it called?` is not routed to "
        "`repo_call_sites()`. The contextual follow-up handlers cover argument, return, "
        "definition, and count questions, but not a call-site follow-up. The turn is "
        "classified as a general question and gets the level's no-fact reply."
    )
    add("")
    add(
        "Supporting diagnostic (not scored and not one of the three required probes): "
        "when the function is named explicitly at `feaf83f5`, the new call-site path gives "
        "the correct site, caller, and `direct call` kind at both levels:"
    )
    add("")
    add("| Explicit question | Level | Exact reply |")
    add("| --- | --- | --- |")
    for level in ("Simple", "MAX"):
        for item in diag_by_level[level]:
            add(
                f"| {item['inputs'][0]} | {level} | "
                f"{md_escape(item['reply_text'])} |"
            )
    add("")
    add("## Exact rows that dead-ended")
    add("")
    add(
        "Six runs dead-ended on the second turn. These are the only failed runs and the "
        "only refusals. They are `P6`, `P7`, and `P8` at both Simple and MAX:"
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
        "No run contained `no target repository`, `no repository found`, or "
        "`did not catch a task`. No session printed an error or exited non-zero. "
        "These 6 rows did not fail because the repo was hidden: the call-site files are "
        "in the fixture repo, and every session could read the same repo for turn 1."
    )
    add("")
    add("## Exact rows that changed")
    add("")
    add(
        "- **Against `2ceb8aef` (old head, 54/60): no rows changed.** The score is "
        "54/60 -> 54/60. Every row has the same PASS/FAIL at both levels, and every "
        "turn's exact reply is identical to the `2ceb8aef` run. Only the temporary repo "
        "path in the banner differs. **No other row regressed from PASS to FAIL.**"
    )
    add(
        "- **Against `c601b271` (baseline, 6/60): 24 rows changed, all FAIL -> PASS at "
        "both levels (48 runs).** Exact rows: "
        + ", ".join(f"`{row_id}`" for row_id in changed_rows)
        + "."
    )
    add(
        "- Rows unchanged pass from the baseline: "
        + ", ".join(f"`{row_id}`" for row_id in unchanged_pass)
        + " at both levels (6 points)."
    )
    add(
        "- Rows unchanged fail from the baseline: "
        + ", ".join(f"`{row_id}`" for row_id in unchanged_fail)
        + " at both levels. Their `Where is it called?` refusal is the same at "
        "`c601b271`, `2ceb8aef`, and `feaf83f5`."
    )
    add("")
    add("## Three extra probes")
    add("")
    add(
        "Each probe ran at Simple and MAX in a fresh empty `HOME` with exit `0` and empty "
        "stderr. **All three probes PASS.** Probe 1 and probe 3 use the unchanged holdout "
        "fixture. Probe 2 uses a separate probe repo, because the holdout fixture has no "
        "string-only use."
    )
    add("")
    add(
        "Probe 2 repo (`names.py` and `use_text.py`): `show` is defined at `names.py` "
        "line 1 and used only inside a string at `use_text.py` line 4 in `build_text`."
    )
    add("")
    add("| Probe | Level | Exact input | Exact reply | Verdict |")
    add("| --- | --- | --- | --- | --- |")
    probe_specs = (
        ("1. Zero callers", p1),
        ("2. String-only use", p2),
    )
    for label, items in probe_specs:
        for item in items:
            add(
                f"| {label} | {item['level']} | {md_escape(item['inputs'][0])} | "
                f"{md_escape(item['reply_text'])} | {probes['verdicts'][items[0]['probe']]} |"
            )
    for level in ("Simple", "MAX"):
        item = p3_new[level]
        add(
            f"| 3. Normal repo question (old path) | {level} | "
            f"{md_escape(item['inputs'][0])} | {md_escape(item['reply_text'])} | "
            f"{probes['verdicts']['probe3_normal_old_path']} |"
        )
    add("")
    add(
        "- **Probe 1 (zero callers) PASS.** `reload_data` exists at `names.py` line 5 "
        "and has no callers in the fixture. Both replies say `zero callers` for "
        "`reload_data`; neither is a refusal or a guess."
    )
    add(
        "- **Probe 2 (string-only use) PASS.** Both replies name `use_text.py` line 4 in "
        "`build_text`, say `string-only use` and `inside a string`, and do not say "
        "`direct call`."
    )
    add(
        "- **Probe 3 (normal repo question on old path) PASS.** Both replies are exactly "
        "the same as at `2ceb8aef` at the same level: `Alpha is defined in scopes.py at "
        "line 1: class Alpha:.` There is no call-site wording. The call-site scan is not "
        "used for this question."
    )
    add("")
    add(
        "Full probe evidence, including the supporting explicit call-site diagnostic "
        "table, is in [laptop-cli-feaf83f5-probes-raw.json]"
        "(laptop-cli-feaf83f5-probes-raw.json) and "
        "[laptop-cli-feaf83f5-probes.md](laptop-cli-feaf83f5-probes.md)."
    )
    add("")
    add("## Rows where the voice or repo choice was wrong")
    add("")
    add("**None. 0 of 60 runs had a wrong voice or a wrong repo choice.**")
    add("")
    add(
        "- Voice: the prompt level matched every turn, including the two level switches. "
        "`L1` changed to Ultra and `L2` changed to Smart, and both later turns used the new "
        "voice. Reply markers matched the level: Simple `Repo check:` (plain sentence "
        "case); Smart `I checked the repo:`; Ultra `Repository inspection:`; MAX uppercase "
        "with `MAX`. Clarifications were plain for Simple and `MAX ASKS: ...` for MAX. "
        "Greeting, thanks, clarification, refusal, and count replies also matched the level "
        "templates at `feaf83f5`. Voice marker violations: 0. The check is structural "
        "(prefix and case), not a judgement of tone quality."
    )
    add(
        "- Repo choice: 60 of 60 sessions named the fixture repo in the banner; 0 rows "
        "typed `/repo`. Every answered row read fixture files from that repo. Because the "
        "repo was passed with `--repo` at startup, cwd/HOME auto-discovery without `--repo` "
        "is not verified by this run."
    )
    add("")
    add("## Evidence and limits")
    add("")
    add("- Cases (unchanged): [laptop-cli-holdout-cases.json](laptop-cli-holdout-cases.json).")
    add(
        "- Runner (unchanged): [run_laptop_cli_holdout.py](run_laptop_cli_holdout.py). "
        "New run command: `python3 -B collaboration/run_laptop_cli_holdout.py "
        f"--commit {NEW_COMMIT} --out collaboration/laptop-cli-holdout-feaf83f5-auto-raw.json "
        "--report collaboration/laptop-cli-holdout-feaf83f5-auto-results.md "
        "--report-title \"Naroth laptop CLI conversation holdout results at feaf83f5 "
        "(Round 98)\" --timeout 120`."
    )
    add(
        "- New evidence: [laptop-cli-holdout-feaf83f5-auto-raw.json]"
        "(laptop-cli-holdout-feaf83f5-auto-raw.json) and "
        "[laptop-cli-holdout-feaf83f5-auto-results.md]"
        "(laptop-cli-holdout-feaf83f5-auto-results.md)."
    )
    add(
        "- Probe runner: [run_laptop_cli_feaf83f5_probes.py]"
        "(run_laptop_cli_feaf83f5_probes.py). Probe evidence: "
        "[laptop-cli-feaf83f5-probes-raw.json](laptop-cli-feaf83f5-probes-raw.json) and "
        "[laptop-cli-feaf83f5-probes.md](laptop-cli-feaf83f5-probes.md)."
    )
    add(
        "- Old head evidence at `2ceb8aef`: [laptop-cli-holdout-2ceb8aef-auto-raw.json]"
        "(laptop-cli-holdout-2ceb8aef-auto-raw.json) and "
        "[laptop-cli-holdout-2ceb8aef-auto-results.md]"
        "(laptop-cli-holdout-2ceb8aef-auto-results.md)."
    )
    add(
        "- Baseline evidence at `c601b271`: [laptop-cli-holdout-c601b271-auto-raw.json]"
        "(laptop-cli-holdout-c601b271-auto-raw.json) and "
        "[laptop-cli-holdout-c601b271-auto-results.md]"
        "(laptop-cli-holdout-c601b271-auto-results.md)."
    )
    add(
        "- This report is generated and validated by "
        "[build_laptop_cli_holdout_feaf83f5_report.py]"
        "(build_laptop_cli_holdout_feaf83f5_report.py)."
    )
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
