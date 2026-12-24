#!/usr/bin/env python3
"""Build and validate the Round 99 (1c64efd) conversation holdout report.

Reads only local evidence files (raw holdout runs at 1c64efd, feaf83f5, and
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
NEW_RAW = ROOT / "collaboration" / "laptop-cli-holdout-1c64efd-auto-raw.json"
OLD_RAW = ROOT / "collaboration" / "laptop-cli-holdout-feaf83f5-auto-raw.json"
BASE_RAW = ROOT / "collaboration" / "laptop-cli-holdout-c601b271-auto-raw.json"
PROBE_RAW = ROOT / "collaboration" / "laptop-cli-1c64efd-probes-raw.json"
OUT = ROOT / "collaboration" / "laptop-cli-holdout-1c64efd-note.md"

NEW_COMMIT = "1c64efd22d09567d406cbcfe2d991a13e36972be"
OLD_COMMIT = "feaf83f5f7ff445086f7169792c81c3e99760214"
BASE_COMMIT = "c601b27138b138b29cfcb025de718acfe0d4bffe"
REPO_RE = re.compile(r"repo path: (\S+)")
REFUSAL_RE = re.compile(
    r"(?:don'?t\s+know\s+that\s+from\s+the\s+repo|won'?t\s+guess|"
    r"will\s+not\s+guess|has\s+no\s+facts|have\s+no\s+facts|"
    r"no\s+repo\s+fact\s+or\s+real\s+run)",
    re.I,
)
CALL_SITES = {
    "P6": "`use_names.py` line 5, inside `show`",
    "P7": "`use_maths.py` line 5, inside `total`",
    "P8": "`utils.py` line 14, inside `safe_slug`",
}
P_SITE = {
    "P6": {"fn": "load", "caller": "show", "file": "use_names.py", "line": 5},
    "P7": {"fn": "add", "caller": "total", "file": "use_maths.py", "line": 5},
    "P8": {"fn": "slugify", "caller": "safe_slug", "file": "utils.py",
           "line": 14},
}
P_EXPECT = {
    ("P6", "Simple"): (
        "Repo check: call sites for load: use_names.py line 5 in show "
        "calls load (direct call)."
    ),
    ("P6", "MAX"): (
        "MAX INSPECTED THE REPO: CALL SITES FOR LOAD: USE_NAMES.PY LINE 5 "
        "IN SHOW CALLS LOAD (DIRECT CALL)."
    ),
    ("P7", "Simple"): (
        "Repo check: call sites for add: use_maths.py line 5 in total "
        "calls add (direct call)."
    ),
    ("P7", "MAX"): (
        "MAX INSPECTED THE REPO: CALL SITES FOR ADD: USE_MATHS.PY LINE 5 "
        "IN TOTAL CALLS ADD (DIRECT CALL)."
    ),
    ("P8", "Simple"): (
        "Repo check: call sites for slugify: utils.py line 14 in safe_slug "
        "calls slugify (direct call)."
    ),
    ("P8", "MAX"): (
        "MAX INSPECTED THE REPO: CALL SITES FOR SLUGIFY: UTILS.PY LINE 14 "
        "IN SAFE_SLUG CALLS SLUGIFY (DIRECT CALL)."
    ),
}
REFUSAL_TEXT = {
    "Simple": "I don't know that from the repo or a real run, and I won't guess.",
    "MAX": "MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.",
}
SUPER_REFUSAL = "No repo fact or real run backs that up, so I won't guess."
CALLER_TOKENS = (
    "use_names.py",
    "use_maths.py",
    "utils.py",
    "show",
    "total",
    "safe_slug",
    "direct call",
)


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
    if level == "Super":
        return reply != reply.upper() and not reply.startswith("MAX ")
    if level == "Ultra":
        return reply.startswith("Repository inspection:")
    if level == "Smart":
        return reply.startswith("I checked the repo:")
    return False


def md_escape(text: str) -> str:
    return text.replace("|", "\\|")


def no_caller_mention(text: str) -> bool:
    low = text.casefold()
    if re.search(r"[a-z_][a-z0-9_]*\.py\b", low):
        return False
    return all(token.casefold() not in low for token in CALLER_TOKENS)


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
    refusal_hits = []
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
                    refusal_hits.append(
                        (run["row_id"], run["level"], turn["input"], reply)
                    )

    inputs_with_repo_cmd = [
        (row["id"], line)
        for row in cases["rows"]
        for line in row["inputs"]
        if "/repo" in line
    ]
    assert not inputs_with_repo_cmd, inputs_with_repo_cmd
    assert len(repo_paths) == 1, repo_paths
    assert not voice_violations, voice_violations[:5]
    assert not refusal_hits, refusal_hits

    passing = [run for run in new_runs if run.get("pass")]
    failing = [run for run in new_runs if not run.get("pass")]
    assert len(passing) == 60 and len(failing) == 0
    assert sum(1 for run in passing if run["level"] == "Simple") == 30
    assert sum(1 for run in passing if run["level"] == "MAX") == 30

    all_stdout = "\n".join(run["stdout"] for run in new_runs)
    for phrase in ("no target repository", "no repository found",
                   "did not catch a task"):
        assert phrase not in all_stdout.casefold(), phrase

    # P6/P7/P8 hard check: exact real site, caller, direct call, no invention.
    p_runs = [run for run in new_runs if run["row_id"] in ("P6", "P7", "P8")]
    assert len(p_runs) == 6
    for run in p_runs:
        rid = run["row_id"]
        level = run["level"]
        site = P_SITE[rid]
        turn2 = run["turns"][1]
        assert turn2["input"] == "Where is it called?", turn2["input"]
        assert turn2["prompt_level"] == level
        replies = turn2["replies"]
        expected = P_EXPECT[(rid, level)]
        assert replies == [expected], (rid, level, replies)
        reply = replies[0]
        low = reply.casefold()
        assert (
            f"{site['file']} line {site['line']} in {site['caller']} "
            f"calls {site['fn']} (direct call)"
        ) in low, (rid, level, reply)
        # Every file/line and caller mention is the real one; nothing invented.
        assert set(re.findall(r"[a-z_][a-z0-9_]*\.py", low)) == {site["file"]}
        assert re.findall(
            r"([a-z_][a-z0-9_]*\.py)\s+line\s+(\d+)", low
        ) == [(site["file"], str(site["line"]))]
        assert re.findall(
            r"\bin\s+([a-z_][a-z0-9_]*)\s+calls\s+", low
        ) == [site["caller"]]
        assert re.findall(
            r"\bcalls\s+([a-z_][a-z0-9_]*)\s+\(", low
        ) == [site["fn"]]
        assert "(direct call)" in low
        assert "line" not in low.replace(f"line {site['line']}", "")
        assert run["exit_code"] == 0 and run["stderr"] == ""
        if level == "MAX":
            assert reply == reply.upper() and "MAX" in reply
            assert reply.startswith("MAX INSPECTED THE REPO: ")
        else:
            assert reply != reply.upper() and not reply.startswith("MAX ")
            assert reply.startswith("Repo check: ")
        assert voice_ok(level, reply)

    # Old P6/P7/P8 refusals at feaf83f5 (the previous dead ends).
    old_p_runs = [run for run in old_runs if run["row_id"] in ("P6", "P7", "P8")]
    assert len(old_p_runs) == 6
    for run in old_p_runs:
        assert not run.get("pass")
        turn2 = run["turns"][1]
        assert turn2["input"] == "Where is it called?"
        assert turn2["replies"] == [REFUSAL_TEXT[run["level"]]]

    # No PASS->FAIL regression against feaf83f5; only P6/P7/P8 changed.
    regressions = [
        (rid, level)
        for rid in rows for level in ("Simple", "MAX")
        if old_verdicts[rid][level] and not new_verdicts[rid][level]
    ]
    assert regressions == [], regressions
    changed_vs_old = sorted(
        row_id for row_id in rows
        if any(old_verdicts[row_id][level] != new_verdicts[row_id][level]
               for level in ("Simple", "MAX"))
    )
    assert changed_vs_old == ["P6", "P7", "P8"], changed_vs_old
    for rid in changed_vs_old:
        for level in ("Simple", "MAX"):
            assert not old_verdicts[rid][level] and new_verdicts[rid][level]
    changed_runs_vs_old = [
        (rid, level)
        for rid in rows for level in ("Simple", "MAX")
        if old_verdicts[rid][level] != new_verdicts[rid][level]
    ]
    assert len(changed_runs_vs_old) == 6
    for new_run, old_run in zip(new_runs, old_runs):
        assert new_run["row_id"] == old_run["row_id"]
        assert new_run["level"] == old_run["level"]
        # First turn replies are identical for all rows. Only P6/P7/P8 turn 2
        # changed; every other turn reply is identical to feaf83f5.
        assert new_run["turns"][0]["replies"] == old_run["turns"][0]["replies"], (
            new_run["row_id"], new_run["level"]
        )
        if new_run["row_id"] in ("P6", "P7", "P8"):
            assert new_run["turns"][1]["replies"] != old_run["turns"][1]["replies"]
        else:
            assert [t["replies"] for t in new_run["turns"]] == [
                t["replies"] for t in old_run["turns"]
            ], (new_run["row_id"], new_run["level"])

    # Baseline comparison.
    base_pass = [run for run in base_runs if run.get("pass")]
    assert len(base_pass) == 6
    base_pass_rows = sorted({
        row_id for row_id in rows
        if all(base_verdicts[row_id][level] for level in ("Simple", "MAX"))
    })
    assert base_pass_rows == ["T1", "T2", "T4"], base_pass_rows
    changed_rows = sorted(
        row_id for row_id in rows
        if any(base_verdicts[row_id][level] != new_verdicts[row_id][level]
               for level in ("Simple", "MAX"))
    )
    expected_changed = sorted(
        [f"A{i}" for i in range(1, 7)]
        + [f"C{i}" for i in range(1, 6)]
        + [f"H{i}" for i in range(1, 6)]
        + ["L1", "L2"]
        + [f"P{i}" for i in range(1, 9)]
        + ["T3"]
    )
    assert changed_rows == expected_changed, changed_rows
    for row_id in changed_rows:
        for level in ("Simple", "MAX"):
            assert not base_verdicts[row_id][level] and new_verdicts[row_id][level]
    unchanged_pass = sorted(
        row_id for row_id in rows
        if all(base_verdicts[row_id][level] and new_verdicts[row_id][level]
               for level in ("Simple", "MAX"))
    )
    assert unchanged_pass == ["T1", "T2", "T4"]
    unchanged_fail = sorted(
        row_id for row_id in rows
        if all(not base_verdicts[row_id][level] and not new_verdicts[row_id][level]
               for level in ("Simple", "MAX"))
    )
    assert unchanged_fail == []
    changed_runs = sum(
        1 for row_id in rows for level in ("Simple", "MAX")
        if base_verdicts[row_id][level] != new_verdicts[row_id][level]
    )
    assert changed_runs == 54

    # Probe facts.
    assert probes["new_commit"] == NEW_COMMIT
    assert probes["old_commit"] == OLD_COMMIT
    assert probes["cases_commit"] == cases["commit"]
    assert probes["verdicts"] == {
        "probe1_no_topic_fresh": "PASS",
        "probe2_class_topic": "PASS",
        "probe3_newer_function": "PASS",
        "probe4_level_change": "PASS",
    }, probes["verdicts"]
    p1 = probes["runs"]["probe1_no_topic_fresh"]
    p2 = probes["runs"]["probe2_class_topic"]
    p3 = probes["runs"]["probe3_newer_function"]
    p4 = probes["runs"]["probe4_level_change"]
    assert len(p1) == 2 and len(p2) == 4 and len(p3) == 2 and len(p4) == 2
    p1_by_level = {item["level"]: item for item in p1}
    assert set(p1_by_level) == {"Simple", "MAX"}
    for level, item in p1_by_level.items():
        assert item["exit_code"] == 0 and item["stderr"] == "" and item["pass"]
        assert item["inputs"] == ["Where is it called?"]
        assert item["reply_text"] == REFUSAL_TEXT[level]
        assert no_caller_mention(item["reply_text"])
        assert voice_ok(level, item["reply_text"])

    p2_new = {
        item["level"]: item for item in p2 if item["commit"] == NEW_COMMIT
    }
    p2_old = {
        item["level"]: item for item in p2 if item["commit"] == OLD_COMMIT
    }
    assert set(p2_new) == {"Simple", "MAX"} and set(p2_old) == {"Simple", "MAX"}
    p2_first = {
        "Simple": "Repo check: Alpha is defined in scopes.py at line 1: class Alpha:.",
        "MAX": "MAX INSPECTED THE REPO: ALPHA IS DEFINED IN SCOPES.PY AT LINE 1: CLASS ALPHA:.",
    }
    for level in ("Simple", "MAX"):
        item = p2_new[level]
        old_item = p2_old[level]
        assert item["exit_code"] == 0 and item["stderr"] == "" and item["pass"]
        assert old_item["exit_code"] == 0 and old_item["stderr"] == ""
        assert item["turns"][0]["replies"] == [p2_first[level]]
        assert item["turns"][0]["replies"] == old_item["turns"][0]["replies"]
        assert item["turns"][1]["replies"] == [REFUSAL_TEXT[level]]
        assert no_caller_mention(item["turns"][1]["replies"][0])
        assert voice_ok(level, item["turns"][0]["replies"][0])
        assert voice_ok(level, item["turns"][1]["replies"][0])

    p3_expected = {
        "Simple": [
            "Repo check: call sites for load: use_names.py line 5 in show "
            "calls load (direct call).",
            "Repo check: add in maths.py at line 1 returns a + b.",
            "Repo check: call sites for add: use_maths.py line 5 in total "
            "calls add (direct call).",
        ],
        "MAX": [
            "MAX INSPECTED THE REPO: CALL SITES FOR LOAD: USE_NAMES.PY LINE 5 "
            "IN SHOW CALLS LOAD (DIRECT CALL).",
            "MAX INSPECTED THE REPO: ADD IN MATHS.PY AT LINE 1 RETURNS A + B.",
            "MAX INSPECTED THE REPO: CALL SITES FOR ADD: USE_MATHS.PY LINE 5 "
            "IN TOTAL CALLS ADD (DIRECT CALL).",
        ],
    }
    p3_by_level = {item["level"]: item for item in p3}
    assert set(p3_by_level) == {"Simple", "MAX"}
    for level, item in p3_by_level.items():
        assert item["exit_code"] == 0 and item["stderr"] == "" and item["pass"]
        assert item["inputs"] == ["Who calls load?", "What does add return?",
                                  "Where is that called?"]
        assert [t["replies"] for t in item["turns"]] == [
            [reply] for reply in p3_expected[level]
        ]
        third = " ".join(item["turns"][2]["replies"])
        low = third.casefold()
        assert "use_maths.py line 5 in total" in low
        assert "calls add" in low and "direct call" in low
        assert "use_names.py" not in low and " in show" not in low
        assert "calls load" not in low
        for turn in item["turns"]:
            assert voice_ok(level, " ".join(turn["replies"]))

    p4_by_level = {item["level"]: item for item in p4}
    assert set(p4_by_level) == {"Simple", "MAX"}
    p4_first = {
        "Simple": "Repo check: load in names.py at line 1 returns 'alice'.",
        "MAX": "MAX INSPECTED THE REPO: LOAD IN NAMES.PY AT LINE 1 RETURNS 'ALICE'.",
    }
    for level, item in p4_by_level.items():
        assert item["exit_code"] == 0 and item["stderr"] == "" and item["pass"]
        assert item["inputs"] == ["What does load return?", "/level Super",
                                  "Where is it called?"]
        assert item["turns"][0]["replies"] == [p4_first[level]]
        assert item["turns"][1]["input"] == "/level Super"
        assert item["turns"][1]["replies"] == ["level: Super"]
        assert item["turns"][2]["prompt_level"] == "Super"
        assert item["turns"][2]["replies"] == [SUPER_REFUSAL]
        third = " ".join(item["turns"][2]["replies"])
        assert no_caller_mention(third) and "load" not in third.casefold()
        assert voice_ok(level, item["turns"][0]["replies"][0])
        assert voice_ok("Super", third)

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
    assert base_counts["Both"][0] == 6
    assert old_counts["Both"][0] == 54
    assert new_counts["Both"][0] == 60

    lines: list[str] = []
    add = lines.append
    add("# Naroth laptop CLI conversation holdout at 1c64efd (Round 99)")
    add("")
    add(
        f"Baseline under test: `{NEW_COMMIT}` (Round 99). The commit chain is "
        f"`{OLD_COMMIT}` -> `dc6e85bc385037fcf5d64e98580a1b327c4956ab` "
        "(\"Round 99: resolve pronoun call-site follow-ups in chat\") -> "
        f"`{NEW_COMMIT}` (\"Round 99 fix: keep chat.py under the AST node "
        "limit\"). The CLI was extracted read-only from that commit with "
        "`git archive`. No product code changed. The `work/laptop-coding-cli` "
        "and `work/accuracy-auditor` worktrees were not opened."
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
    add("| Level | c601b271 old | feaf83f5 old | 1c64efd new | Total |")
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
        "**60 of 60 pass at `1c64efd` (Simple 30/30, MAX 30/30).** This is "
        "+6 runs over `feaf83f5` (54/60) and +54 runs over the `c601b271` "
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
        "empty, and every automatic reply check for that row passed. There are no failed "
        "runs in this round."
    )
    add(
        "- Blocked, unsupported, skipped, and dead-ended runs stay out of the pass count. "
        "There are no skipped rows, no failed rows, and no dead ends."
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
        "[laptop-cli-holdout-1c64efd-auto-results.md]"
        "(laptop-cli-holdout-1c64efd-auto-results.md) and full raw stdout is in "
        "[laptop-cli-holdout-1c64efd-auto-raw.json]"
        "(laptop-cli-holdout-1c64efd-auto-raw.json)."
    )
    add("")
    add("## Per-row table with old and new scores")
    add("")
    add(
        "| Row | Level | Sentence typed | c601b271 old | feaf83f5 old | 1c64efd new "
        "| Level voice correct | Right repo without `/repo` | Right answer or correct "
        "cannot | Dead end | New result |"
    )
    add("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for run in new_runs:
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
        if run.get("pass"):
            if run["group"] == "honesty_no_context":
                answer_label = "yes - right clarifying question; invents nothing"
            else:
                answer_label = "yes - right answer"
        else:
            answer_label = "no"
        add(
            f"| {run['row_id']} | {run['level']} | {input_text} | "
            f"{'PASS' if base_verdicts[run['row_id']][run['level']] else 'FAIL'} | "
            f"{'PASS' if old_verdicts[run['row_id']][run['level']] else 'FAIL'} | "
            f"{'PASS' if run.get('pass') else 'FAIL'} | {voice_label} | "
            "yes - `--repo` fixture; no `/repo` typed | "
            f"{answer_label} | no | "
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
        "| Names caller and kind? | Level voice? | Invents caller/file/line? |"
    )
    add("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for run in p_runs:
        turn1 = " / ".join(run["turns"][0]["replies"])
        turn2 = " / ".join(run["turns"][1]["replies"])
        voice_label = (
            "Yes - uppercase with `MAX`"
            if run["level"] == "MAX"
            else "Yes - sentence case"
        )
        add(
            f"| {run['row_id']} | {run['level']} | {md_escape(turn1)} | "
            f"{md_escape(turn2)} | Yes | Yes | {voice_label} | No |"
        )
    add("")
    add(
        "- **Real call site named?** Yes for all six runs. Each second-turn reply "
        "names the real caller file, line, and calling function: P6 `use_names.py` "
        "line 5 in `show`; P7 `use_maths.py` line 5 in `total`; P8 `utils.py` "
        "line 14 in `safe_slug`."
    )
    add(
        "- **Calling function and kind named?** Yes. Every reply says the calling "
        "function (`show`, `total`, `safe_slug`) and `calls <function> (direct call)`."
    )
    add(
        "- **Level voice?** Yes. Simple replies use `Repo check:` and sentence case; "
        "MAX replies are fully uppercase and contain `MAX` (`MAX INSPECTED THE REPO:`). "
        "These six turns are included in the 0/60 voice violation count."
    )
    add(
        "- **Any invented caller, file, or line?** No. The only file and line in "
        "each reply is the real call site. Each reply names exactly one calling "
        "function and the `direct call` kind. There is no extra file, line, or caller."
    )
    add(
        "- **Cause from read-only code inspection at `1c64efd`:** Round 99 adds "
        "pronoun call-site patterns in `repo_answers.py` and resolves them with "
        "`_resolve_pronoun_call_site()` to the last function a repo answer named, "
        "then answers through `_call_site_answer()`. `talk.py` passes the turn "
        "level and repo into the answer context and records them on each chat turn. "
        "A changed level/repo, a topic reset, or a non-function topic (such as a "
        "class, file, or module) gives no resolved function, so the CLI refuses "
        "or asks which function. No product code was changed by this worker."
    )
    add("")
    add("## Exact rows that changed")
    add("")
    add(
        "- **Against `feaf83f5` (old head, 54/60): 3 rows changed, all FAIL -> PASS "
        "at both levels (6 runs).** Exact rows: `P6`, `P7`, `P8`. No row went from "
        "PASS to FAIL. The other 27 rows keep the same verdict at both levels, and "
        "their turn replies are identical to `feaf83f5`. Only the second turn of "
        "`P6`, `P7`, and `P8` changed; their first-turn replies are also identical."
    )
    add("")
    add("| Row | Level | feaf83f5 old reply to `Where is it called?` | 1c64efd new reply |")
    add("| --- | --- | --- | --- |")
    for run in p_runs:
        old_run = next(
            item for item in old_p_runs
            if item["row_id"] == run["row_id"] and item["level"] == run["level"]
        )
        add(
            f"| {run['row_id']} | {run['level']} | "
            f"{md_escape(old_run['turns'][1]['replies'][0])} | "
            f"{md_escape(run['turns'][1]['replies'][0])} |"
        )
    add("")
    add(
        "- **Against `c601b271` (baseline, 6/60): 27 rows changed, all FAIL -> PASS at "
        "both levels (54 runs).** Exact rows: "
        + ", ".join(f"`{row_id}`" for row_id in changed_rows)
        + "."
    )
    add(
        "- Rows unchanged pass from the baseline: "
        + ", ".join(f"`{row_id}`" for row_id in unchanged_pass)
        + " at both levels (6 points)."
    )
    add(
        "- Rows unchanged fail from the baseline: none. Every baseline failure now "
        "passes at both levels."
    )
    add("")
    add("## Dead ends")
    add("")
    add(
        "**None in this run.** There are 0 refusal turns and 0 failed runs in the "
        "60 sessions. `P6`, `P7`, and `P8` were honest-refusal dead ends at "
        "`feaf83f5`; at `1c64efd` all six runs answer with the real call site. "
        "No other row dead-ended earlier or now."
    )
    add("")
    add("## Four extra probes")
    add("")
    add(
        "Each probe ran at Simple and MAX in a fresh empty `HOME` with exit `0` and "
        "empty stderr. All four probes use the unchanged holdout fixture. **All four "
        "probes PASS.**"
    )
    add("")
    add("| Probe | Level | Exact input | Exact reply | Verdict |")
    add("| --- | --- | --- | --- | --- |")
    probe_specs = (
        ("1. Fresh session, no earlier function", p1_by_level),
        ("2. Class topic then pronoun question", p2_new),
        ("3. Newer function wins", p3_by_level),
        ("4. Level change clears memory", p4_by_level),
    )
    for label, by_level in probe_specs:
        for level in ("Simple", "MAX"):
            item = by_level[level]
            inputs = " / ".join(item["inputs"])
            reply = item["reply_text"]
            verdict = probes["verdicts"][item["probe"]]
            add(
                f"| {label} | {level} | {md_escape(inputs)} | "
                f"{md_escape(reply)} | {verdict} |"
            )
    add("")
    add(
        "- **Probe 1 (fresh session, no earlier function) PASS.** `Where is it "
        "called?` returns the honest refusal at both levels: Simple says `I don't "
        "know that from the repo or a real run, and I won't guess.`; MAX says `MAX "
        "HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.` "
        "Neither reply names a file, line, or caller."
    )
    add(
        "- **Probe 2 (class topic then pronoun question) PASS.** The first reply "
        "matches `feaf83f5` exactly at each level: Simple `Repo check: Alpha is "
        "defined in scopes.py at line 1: class Alpha:.`; MAX `MAX INSPECTED THE "
        "REPO: ALPHA IS DEFINED IN SCOPES.PY AT LINE 1: CLASS ALPHA:.` The second "
        "reply is the honest refusal at each level (same text as probe 1) and names "
        "no caller. The old-commit runs at `feaf83f5` gave the same first reply."
    )
    add(
        "- **Probe 3 (newer function wins) PASS.** After `Who calls load?` and "
        "`What does add return?`, the third answer `Where is that called?` points at "
        "`use_maths.py` line 5 in `total` for `add`, not at `load` in "
        "`use_names.py`/`show`. Both levels say `calls add (direct call)`."
    )
    add(
        "- **Probe 4 (level change clears memory) PASS.** After `What does load "
        "return?` and `/level Super`, the third reply `Where is it called?` is the "
        "Super refusal `No repo fact or real run backs that up, so I won't guess.` "
        "It does not reuse `load` or name a call site. The third turn runs in the "
        "Super voice. This holds when the session starts at Simple and at MAX."
    )
    add("")
    add(
        "Full probe evidence is in [laptop-cli-1c64efd-probes-raw.json]"
        "(laptop-cli-1c64efd-probes-raw.json) and "
        "[laptop-cli-1c64efd-probes.md](laptop-cli-1c64efd-probes.md)."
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
        "templates at `1c64efd`. Voice marker violations: 0. The check is structural "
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
        f"--commit {NEW_COMMIT} --out collaboration/laptop-cli-holdout-1c64efd-auto-raw.json "
        "--report collaboration/laptop-cli-holdout-1c64efd-auto-results.md "
        "--report-title \"Naroth laptop CLI conversation holdout results at 1c64efd "
        "(Round 99)\" --timeout 120`."
    )
    add(
        "- New evidence: [laptop-cli-holdout-1c64efd-auto-raw.json]"
        "(laptop-cli-holdout-1c64efd-auto-raw.json) and "
        "[laptop-cli-holdout-1c64efd-auto-results.md]"
        "(laptop-cli-holdout-1c64efd-auto-results.md)."
    )
    add(
        "- Probe runner: [run_laptop_cli_1c64efd_probes.py]"
        "(run_laptop_cli_1c64efd_probes.py). Probe evidence: "
        "[laptop-cli-1c64efd-probes-raw.json](laptop-cli-1c64efd-probes-raw.json) and "
        "[laptop-cli-1c64efd-probes.md](laptop-cli-1c64efd-probes.md)."
    )
    add(
        "- Old head evidence at `feaf83f5`: [laptop-cli-holdout-feaf83f5-auto-raw.json]"
        "(laptop-cli-holdout-feaf83f5-auto-raw.json) and "
        "[laptop-cli-holdout-feaf83f5-auto-results.md]"
        "(laptop-cli-holdout-feaf83f5-auto-results.md)."
    )
    add(
        "- Baseline evidence at `c601b271`: [laptop-cli-holdout-c601b271-auto-raw.json]"
        "(laptop-cli-holdout-c601b271-auto-raw.json) and "
        "[laptop-cli-holdout-c601b271-auto-results.md]"
        "(laptop-cli-holdout-c601b271-auto-results.md)."
    )
    add(
        "- This report is generated and validated by "
        "[build_laptop_cli_holdout_1c64efd_report.py]"
        "(build_laptop_cli_holdout_1c64efd_report.py)."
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
