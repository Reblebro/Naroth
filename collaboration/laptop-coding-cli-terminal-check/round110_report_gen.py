#!/usr/bin/env python3
"""Build report.md for the Round 110 audit from the measured JSON files."""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEAD = "4b9d253d553b912af5d7fb52e3ea4e32272279ad"
PARENT = "4b9dc2447c504f8b43a32d56aed8c31e8ab84952"
BASE = "720d775e7045d62a554b61f2cdf63dd725de1d2d"


def load(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def esc(text) -> str:
    if text is None:
        return "—"
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def table(headers, rows):
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        out.append("| " + " | ".join(esc(c) for c in row) + " |")
    return "\n".join(out)


def main() -> int:
    h = load("round110_holdouts.json")
    hcli = load("round110_holdouts_cli_all.json")
    b = load("round110_borders.json")
    perf = load("round110_perf_lookups.json")
    defect = load("round110_defect_probes.json")
    edge = load("round110_edge_probes.json")
    w7h = load("round110_worker7_head_results.json")
    w7o = load("round110_worker7_old_results.json")
    rec = load("round110_rechecks_r101.json")
    hyg = load("round110_hygiene.json")
    ntest = load("round110_new_tests.json")
    npb = load("round110_new_probes.json")
    ncli = load("round110_new_cli_probe.json")
    gate = None
    if (HERE / "gate_r110.json").exists():
        gate = load("gate_r110.json")

    L = []
    A = L.append
    A("# Round 110 check report")
    A("")
    A("## Verdict: ONE MORE ROUND")
    A("")
    A(f"Audited exact head `{HEAD}` (git parent `{PARENT}`; `{PARENT}` parent is "
      f"Round 109 head `{BASE}`) in a clean detached worktree on own branch "
      "`work/accuracy-auditor`, from own branch commit `acde8c8e` and my own "
      "original fixtures (copied verbatim into `round110_*`). Readiness is not changed.")
    A("")
    A("The writer closed the five Round 109 defects on the requested prompt sets, "
      "and the main regression sets stay green. But new prompts near the parser "
      "expose three remaining failures (section 7), so this is **ONE MORE ROUND**.")
    A("")
    A("## Headline results")
    A("")
    A(f"- My own H1 47-prompt set: **27/27 expected checks pass** in API Simple+MAX and "
      f"**27/27 in the real CLI (all 47 CLI rows return code 0 and equal API after fixture-name "
      f"normalization)**. Old `{BASE}` passed 7/27. `Define any.` now gives the `any` definition.")
    A("- H2 9-prompt set: all 9 checked in API Simple+MAX and real CLI; the two Round 109 "
      "wrong rows changed: `Is there a defined behavior?` now returns the repo summary, "
      "`Describe the function method.` now returns the `method` definition (this is the B1 border failure in F3).")
    A("- Borders with my real fixtures: **B1 83/84** (old 47/84), **B2 19/19** (old 1/19; "
      "control `Is there a function named q?` still refuses), **B3 16/16** (old `720d775e` 10/16; "
      "`da0da56e` 15/16). All 119 border CLI rows return code 0 and equal API after fixture-name normalization.")
    A("- **B3 real-fixture answer:** the real fixture gives old `720d775e` **10/16** "
      "(not the writer's reconstructed 4/16); `da0da56e` passed 15/16; head 4b9d253d gives **16/16**.")
    A("- 13 false-negative guards: **13/13 refused** in API Simple+MAX and **13/13 in real CLI**. "
      "36 perf lookups: 32/36 match `5ebace5`, 1 honest runtime refusal (`Where is memory used?`), "
      "3 same as parent (`Where is speed used?`, `Where is fast used?`, `Where is speed set?`); all 36 equal `720d775e`.")
    A(f"- Worker 7 17-row set: **17/17 old `720d775e` and 17/17 head**. 37-probe set: "
      f"**{rec['summary']['pass']} PASS, {rec['summary']['fail']} FAIL, {rec['summary']['limit']} LIMIT**.")
    A("- Round 107 14 prompts: **14/14 API Simple+MAX and 14/14 real CLI**. Round 108 10 prompts: "
      "**10/10 API Simple+MAX and 10/10 real CLI**. All 24 equal `720d775e`.")
    A("- Refusal side: **33/33 API edge**, **40/40 performance**, **4/4 CLI edge** (plus 8/8 CLI mixed), "
      "**9/9 symbol prompts answer** in API and CLI; both must-refuse prompts refuse in API Simple+MAX and CLI. "
      "Runtime speed/memory questions still refuse with no static answer.")
    A("- Node/hygiene: **16 PASS, 0 FAIL, 0 LIMIT**. `chat.py` 15,995 nodes / 87,605 B and "
      "`talk.py` 5,052 / 36,077 B byte-identical to `720d775e`; `repo_answers.py` **15,144 nodes** / 90,508 B "
      "(under 16,000; the doc says 15,103, which was true at `4b9dc244`); `repo_format.py` 8,454 / 42,739 B; "
      "`test_naroth_cli.py` 165,543 nodes / 1,048,556 B; loader test count **631** (was 626), exactly 5 new IDs.")
    if gate:
        A(f"- Full gate on exact head: **OVERALL {gate['overall']}, exit code {gate['exit_code']}, "
          f"{len(gate['gate_checks'])} checks, {len(gate['gate_failed_checks'])} failed; "
          f"full-cli-tests {gate['suite_count']} tests in {gate['suite_seconds']} s (limit {gate['suite_limit']} s); "
          f"real elapsed {gate['elapsed_seconds']} s; wrapper exit {gate['wrapper_exit']}**.")
    else:
        A("- Full gate on exact head: still running at report generation; see section 8.")
    A("- New probes: correct clarifications for `What does it do?` and `Where is it defined?`; "
      "three remaining failures F1/F2/F3 (section 7), plus pre-existing issues noted there.")
    A("")
    A("## Scope, diff, and claim check")
    A("")
    A(f"- Exact head `{HEAD}`; git parent `{PARENT}`; `{PARENT}` parent is `{BASE}` (Round 109 head). "
      "There are **2 commits above Round 109 head**: `4b9dc244` (main Round 110 code) and `4b9d253d` "
      "(3 lines in `repo_answers.py`). The user's parent `4b9dc244` is the git parent of head; the "
      "Round 109 baseline is `720d775e`.")
    A("- Changed files vs `720d775e`: exactly 6 — `collaboration/laptop-coding-cli.md` M, "
      "`naroth/naroth_cli/repo_answers.py` M, `naroth/naroth_cli/repo_format.py` M, "
      "`naroth/tests/cli_phase2_round110_tests.py` A, `naroth/tests/cli_phase2_round97_tests.py` M, "
      "`naroth/tests/test_naroth_cli.py` M (only `EXPECTED_CLI_TEST_COUNT` 626->631). "
      "`git diff --stat 720d775e..4b9d253d`: 372 insertions, 36 deletions; the final commit "
      "`4b9dc244..4b9d253d` changes only `repo_answers.py` +3 lines.")
    A("- Claim check (TRUE): `repo_format.py` adds `_SYMBOL_NOUNS`, `_PRIVATE_ASK`, `_pick_asked_name`, "
      "`_asked_symbol_name`, `_is_there_symbol_name`; `_explicit_symbol_names`, `_asked_symbol_name`, "
      "`_is_there_symbol_name`, `_pick_asked_name`, `_symbol_answer`, `_symbol_candidates` change; "
      "`_subject_symbol_candidates` AST is unchanged. `repo_answers.py` adds the early explicit block and "
      "the legacy fallback updates. No new unused locals or strays; **minor:** `_SYMBOL_CAPTURE_STOP` "
      "(`repo_format.py:42-45`) becomes unused (dead constant).")
    A("- Writer doc says `repo_answers.py` is at 15,103 nodes; that was true at `4b9dc244` "
      "(measured 15,103 / 90,287 B), but final head `4b9d253d` is 15,144 / 90,508 B. Still under 16,000. "
      "`repo_format.py` 8,454 nodes matches the doc.")
    A("- `chat.py`, `talk.py`, `gap_discovery.py`, `repo_scan.py`, `selfdev.py`, `native_planner.py`, "
      "`round108` and `round109` test files are byte-identical to `720d775e`.")
    A("")
    A("## 1. My own H1 47-prompt list: API Simple, API MAX, real CLI and expected checks")
    A("")
    A("Exact H1 fixture: `.naroth.json`; `tools.py` (`profile` 4, `benchmark` 8, `runtime` 12); "
      "`pricing.py` (`line_total` 4); `memory.py` (`keep_alive` 4); `speedbox.py` (`speed` 4, `fast` 8); "
      "`runtime.py` (`run_now` 4); `extra.py` (`helper` 4, `any` 8, `called` 12). Real CLI fixture "
      "directory is `fixture_repo`, so CLI summary text says `fixture_repo`; it matches API after name normalization.")
    A("")
    rows = []
    for i, (p, r) in enumerate(h["rows"].items(), 1):
        cli = hcli["rows"]["H1"][p]["stdout_flat"]
        rows.append([i, p, r.get("expected") or "—", r["parent_simple"], r["head_simple"],
                     r["head_max"], cli])
    A(table(["#", "Prompt", "Expected (27 rows)", "Old 720d775e Simple", "Head Simple",
             "Head MAX", "Real CLI head"], rows))
    A("")
    s = h["summary"]
    A(f"**H1 summary:** 47 rows; expected rows {s['h1_expected_total']}; pass {s['h1_expected_pass']}; "
      f"fail {s['h1_expected_fail']}; new ambiguity {s['h1_new_ambiguity']}. Changed vs 720d775e: "
      f"{s['h1_changed_vs_parent']}. CLI all 47 rows: returncode 0, clean checkout, {len(hcli['summary']['cli_bad'])} bad, "
      f"{len(hcli['summary']['api_cli_mismatch'])} raw mismatches (all fixture-name only; 0 after normalization); "
      f"expected CLI pass {hcli['summary']['h1_expected_cli_pass']}/{hcli['summary']['h1_expected_total']}.")
    A("")
    A("`Define any.` on H1: API Simple `Repo check: any is defined in extra.py at line 8: def any(x):.`; "
      "MAX `MAX INSPECTED THE REPO: ANY IS DEFINED IN EXTRA.PY AT LINE 8: DEF ANY(X):.`; CLI "
      "`Repo check: any is defined in extra.py at line 8: def any(x):.` (not a summary).")
    A("`Which function is called speed?` on H1 now returns the speed definition in API and CLI (was an 11-function listing on 720d775e).")
    A("")
    A("## 2. H2 9-prompt list: API Simple, API MAX, real CLI")
    A("")
    A("Exact H2 fixture: `.naroth.json`; `tools.py`, `pricing.py`, `speedbox.py` same as H1; "
      "`stop.py` (`function` 4, `method` 8, `defined` 12, `named` 16, `any` 20, `called` 24).")
    A("")
    rows = []
    for i, (p, r) in enumerate(h["rows_h2"].items(), 1):
        cli = hcli["rows"]["H2"][p]["stdout_flat"]
        rows.append([i, p, r["parent_simple"], r["head_simple"], r["head_max"], cli])
    A(table(["#", "Prompt", "Old 720d775e Simple", "Head Simple", "Head MAX", "Real CLI head"], rows))
    A("")
    A("H2 judgments: `Is there a function?` and `Is there a method?` give the repo summary (right for a bare noun); "
      "`Is there a defined behavior?` now gives the repo summary (fixed from `defined` definition); "
      "`Is there any function in tools.py?` gives the tools listing (right); `What does the function speed do?` gives speed "
      "(right); `Is there an any function?` gives `any` in stop.py line 20 (right); `Is there a function called called?` gives "
      "`called` in stop.py line 24 (right); `Is there a benchmark function for speed?` gives benchmark in tools.py line 8 (right); "
      "`Describe the function method.` gives `method` in stop.py line 8 (this is border failure F3). "
      f"H2 CLI all 9 rows: returncode 0, clean; {len(hcli['summary']['api_cli_mismatch'])} raw mismatch rows all fixture-name only (8 total across H1+H2; 0 after normalization).")
    A("")
    A("## 3. My real border fixtures B1, B2, B3: every row, API Simple/MAX and real CLI")
    A("")
    A("**Fixture sizes on my real fixtures:** B1 **84 rows** (35 base + 6 words x 9 explicit patterns - 5 duplicates; "
      "not 34), B2 **19 rows**, B3 **16 rows**. B1 rows marked `noncapture` are judged as pass when the answer is not a "
      "definition of a syntax word (`function`, `method`, `defined`) and not an ambiguity. B2/B3 rows are judged on required facts.")
    A("")
    A("### B1 (words.py defines any 4, called 8, named 12, function 16, method 20, defined 24; tools/speedbox perf helpers)")
    A("")
    rows = []
    for i, (p, r) in enumerate(b["rows"]["B1"].items(), 1):
        cli = b["cli"]["B1"][p]["new"]["stdout_flat"]
        rows.append([i, p, r["old_simple"], r["new_simple"], r["new_max"], cli,
                     "PASS" if r.get("pass_new") else "FAIL"])
    A(table(["#", "Prompt", "Old 720d775e Simple", "Head Simple", "Head MAX", "Real CLI head", "Judge"], rows))
    A("")
    s1 = b["summary"]["B1"]
    A(f"**B1 score: head {s1['new_pass']}/{s1['judged']}, old 720d775e {s1['old_pass']}/{s1['judged']}; "
      f"fail rows: {s1['new_fail']}.** The one miss is `Describe the function method.` "
      "(old summary -> new method definition; border failure F3).")
    A("")
    A("### B2 (letters.py defines a 4, f 8, z 12)")
    A("")
    rows = []
    for i, (p, r) in enumerate(b["rows"]["B2"].items(), 1):
        cli = b["cli"]["B2"][p]["new"]["stdout_flat"]
        rows.append([i, p, r["old_simple"], r["new_simple"], r["new_max"], cli,
                     "PASS" if r.get("pass_new") else "FAIL"])
    A(table(["#", "Prompt", "Old 720d775e Simple", "Head Simple", "Head MAX", "Real CLI head", "Judge"], rows))
    s2 = b["summary"]["B2"]
    A("")
    A(f"**B2 score: head {s2['new_pass']}/{s2['judged']}, old 720d775e {s2['old_pass']}/{s2['judged']}.** "
      "Control `Is there a function named q?` returns `Repo check: no function, method, or class named 'q' was found in the repository Python files.` "
      "in API Simple/MAX and CLI (still refuses).")
    A("")
    A("### B3 (b3.py: class any line 4, method line 5, run line 8)")
    A("")
    rows = []
    for i, (p, r) in enumerate(b["rows"]["B3"].items(), 1):
        cli = b["cli"]["B3"][p]["new"]["stdout_flat"]
        rows.append([i, p, r["old_simple"], r["new_simple"], r["new_max"], cli,
                     "PASS" if r.get("pass_new") else "FAIL"])
    A(table(["#", "Prompt", "Old 720d775e Simple", "Head Simple", "Head MAX", "Real CLI head", "Judge"], rows))
    s3 = b["summary"]["B3"]
    A("")
    A(f"**B3 score: head {s3['new_pass']}/{s3['judged']}, old 720d775e {s3['old_pass']}/{s3['judged']}.** "
      "My Round 109 report's old `da0da56e` B3 score was 15/16; the 10/16 number is the Round 109 head "
      "`720d775e` score. The writer's reconstructed old 4/16 does not match my real fixture. "
      "All 119 border CLI rows return code 0, clean checkout, and equal API after fixture-name normalization (0 mismatches).")
    A("")
    A("## 4. Guards, lookups, Worker 7 17-row set, 37 probes, Round 107/108 prompts, refusals, symbols")
    A("")
    A("### 13 false-negative guards (must refuse)")
    A("")
    rows = []
    for p, r in perf["must_refuse"].items():
        rows.append([p, r["parent_simple"], r["head_simple"], r["head_max"],
                     r["cli_head"]["stdout_flat"],
                     "PASS" if r["api_refused_both"] and r["cli_pass"] else "FAIL"])
    A(table(["Prompt", "Old 720d775e Simple", "Head Simple", "Head MAX", "Real CLI head", "Result"], rows))
    pm = perf["summary"]
    A("")
    A(f"**Guards: {pm['must_refuse_api_both_pass']}/{pm['must_refuse_total']} refused in API Simple+MAX; "
      f"{pm['must_refuse_cli_pass']}/{pm['must_refuse_total']} refused in real CLI.** "
      "No guard returns a static speed/memory answer.")
    A("")
    A("### 36 perf-word lookups")
    A("")
    rows = []
    for p, r in perf["lookups"].items():
        rows.append([p, r["o5_simple"], r["parent_simple"], r["head_simple"], r["head_max"],
                     r["cli_head"]["stdout_flat"], r["outcome"],
                     "yes" if r["head_matches_parent"] else "NO"])
    A(table(["Prompt", "5ebace5 Simple", "Old 720d775e Simple", "Head Simple", "Head MAX",
             "Real CLI head", "Outcome", "=720d775e"], rows))
    A("")
    A(f"**Lookups: {pm['lookups_total']} total; {pm['matches_o5']} match 5ebace5; honest runtime refusal: "
      f"{pm['honest_runtime_refusal']}; other (same as parent): {pm['other']}.** "
      "All 36 equal `720d775e`.")
    A("")
    A("### Worker 7 17-row set (old 720d775e vs head)")
    A("")
    old_by_id = {x["id"]: x for x in w7o["results"]}
    rows = []
    for x in w7h["results"]:
        o = old_by_id.get(x["id"], {})
        rows.append([x["id"], x["level"], x["kind"], x["prompt"],
                     "PASS" if o.get("passed") else "FAIL",
                     "PASS" if x.get("passed") else "FAIL", x.get("reply", "")])
    A(table(["ID", "Level", "Kind", "Prompt", "Old 720d775e", "Head", "Head reply"], rows))
    A("")
    A(f"**Worker 7: old {w7o['summary']['passed']}/{w7o['summary']['total']} and head "
      f"{w7h['summary']['passed']}/{w7h['summary']['total']}; by level head {w7h['summary']['by_level']}."
      "**")
    A("")
    A("### 37-probe Round 101 recheck set")
    A("")
    rows = [[i, c["status"], c["name"]] for i, c in enumerate(rec["checks"], 1)]
    A(table(["#", "Status", "Check"], rows))
    A("")
    A(f"**37-probe summary: {rec['summary']['total']} total, {rec['summary']['pass']} PASS, "
      f"{rec['summary']['fail']} FAIL, {rec['summary']['limit']} LIMIT.** Details in `round110_rechecks_r101.json/.log`.")
    A("")
    A("### Round 108 10 blocker prompts and Round 107 14 prompts (API Simple+MAX, real CLI)")
    A("")
    rows = []
    for p, r in defect["blockers"].items():
        rows.append([p, r["expected"], r["parent_simple"], r["head_simple"], r["head_max"],
                     r["cli_head"]["stdout_flat"],
                     "PASS" if r["api_pass"] and r["cli_pass"] else "FAIL",
                     "yes" if r["head_matches_parent"] else "NO"])
    A(table(["Prompt", "Expected", "Old 720d775e Simple", "Head Simple", "Head MAX",
             "Real CLI head", "Result", "=720d775e"], rows))
    ds = defect["summary"]
    A("")
    A(f"**Round 108 blockers: API {ds['blockers_api_pass']}/{ds['blockers_total']}, CLI "
      f"{ds['blockers_cli_pass']}/{ds['blockers_total']}; all match 720d775e.**")
    A("")
    rows = []
    for p, r in defect["r107_probes"].items():
        rows.append([p, r["expected_kind"], r["parent_simple"], r["head_simple"], r["head_max"],
                     r["cli_head"]["stdout_flat"],
                     "PASS" if r["api_pass"] and r["cli_pass"] else "FAIL",
                     "yes" if r["head_matches_parent"] else "NO"])
    A(table(["Prompt", "Kind", "Old 720d775e Simple", "Head Simple", "Head MAX",
             "Real CLI head", "Result", "=720d775e"], rows))
    A("")
    A(f"**Round 107 prompts: API {ds['r107_api_pass']}/{ds['r107_total']}, CLI {ds['r107_cli_pass']}/{ds['r107_total']}; "
      f"all match 720d775e ({ds['r107_matches_parent']}/{ds['r107_total']}).**")
    A("")
    A("### Refusal side: 33 API edges, 40 performance prompts, 4 CLI edges, 9 symbol prompts")
    A("")
    A("All 33 API edge prompts return the same runtime refusal in Simple and MAX "
      "(`Repo check: I cannot tell runtime speed or memory use without running or profiling the code.` / "
      "`MAX INSPECTED THE REPO: I CANNOT TELL RUNTIME SPEED OR MEMORY USE WITHOUT RUNNING OR PROFILING THE CODE.`):")
    A("")
    rows = []
    for i, p in enumerate(edge["edge_33"], 1):
        r = edge["perf_rows"][p]["new"]
        rows.append([i, p, r["Simple"]["answer"], r["MAX"]["answer"]])
    A(table(["#", "Prompt", "API Simple", "API MAX"], rows))
    A("")
    perf40 = [p for p in edge["perf_rows"] if p not in edge["must_refuse_2"]]
    A(f"All {len(perf40)} performance prompts refuse in Simple and MAX (refused_any both = "
      f"{all(edge['perf_rows'][p]['new']['refused_any'] for p in perf40)}; required_summary "
      f"`perf_40_api_all_refused_both` = {edge['required_summary']['perf_40_api_all_refused_both']}):")
    A("")
    rows = []
    for i, p in enumerate(perf40, 1):
        r = edge["perf_rows"][p]["new"]
        rows.append([i, p, r["Simple"]["answer"], r["MAX"]["answer"]])
    A(table(["#", "Prompt", "API Simple", "API MAX"], rows))
    A("")
    A("4 CLI edge refusals (USER4_PERF; plus 8/8 mixed CLI refusals in `round110_edge_probes.json`):")
    A("")
    rows = []
    for p, r in edge["cli_user4_perf"].items():
        rows.append([p, r["returncode"], r["stdout_flat"], "PASS" if r["pass_refusal"] else "FAIL"])
    A(table(["Prompt", "CLI rc", "Real CLI head", "Result"], rows))
    A("")
    rows = []
    for p, r in edge["cli_mixed_perf"].items():
        rows.append([p, r["returncode"], r["stdout_flat"], "PASS" if r["pass_refusal"] else "FAIL"])
    A(table(["Mixed CLI prompt", "CLI rc", "Real CLI head", "Result"], rows))
    A("")
    A("Must-refuse-2 pair (API Simple+MAX and CLI):")
    A("")
    rows = []
    for p in edge["must_refuse_2"]:
        r = edge["perf_rows"][p]["new"]
        c = edge["cli_must_refuse_2"][p]
        rows.append([p, r["Simple"]["answer"], r["MAX"]["answer"], c["returncode"], c["stdout_flat"],
                     "PASS" if c["pass_refusal"] else "FAIL"])
    A(table(["Prompt", "API Simple", "API MAX", "CLI rc", "Real CLI head", "Result"], rows))
    A("")
    A("9 symbol prompts (API Simple+MAX and real CLI; all answer without refusal):")
    A("")
    rows = []
    for p, r in edge["symbol_rows"].items():
        c = edge["cli_symbol_9"][p]
        rows.append([p, r["new"]["Simple"]["answer"], r["new"]["MAX"]["answer"],
                     c["stdout_flat"], "PASS" if r["new_pass_api"] and c["pass"] else "FAIL"])
    A(table(["Prompt", "API Simple", "API MAX", "Real CLI head", "Result"], rows))
    A("")
    A(f"**Refusal summary:** edge_33 API all refused both = {edge['required_summary']['edge_33_api_all_refused_both']}; "
      f"perf_40 API all refused both = {edge['required_summary']['perf_40_api_all_refused_both']}; "
      f"user4 perf API/CLI = {edge['required_summary']['user4_perf_refused_new_api']}/"
      f"{edge['required_summary']['user4_perf_refused_new_cli']}; "
      f"symbol_9 API no-refusal all = {edge['required_summary']['symbol_9_api_no_refusal_all']}; "
      f"symbol_9 CLI all answered = {edge['required_summary']['symbol_9_cli_no_refusal_all']}; "
      f"CLI runtime refusal regressions = {edge['required_summary']['cli_runtime_refusal_regression_count']}.")
    A("")
    A("## 5. Node gate, hygiene, loader and new tests")
    A("")
    d = hyg["data"]
    A(f"- `chat.py`: {d['nodes']['naroth/naroth_cli/chat.py']['new']['nodes']} nodes, "
      f"{d['nodes']['naroth/naroth_cli/chat.py']['new']['bytes']} B, SHA "
      f"`{d['nodes']['naroth/naroth_cli/chat.py']['new']['sha256']}` — byte-identical to 720d775e.")
    A(f"- `talk.py`: {d['nodes']['naroth/naroth_cli/talk.py']['new']['nodes']} nodes, "
      f"{d['nodes']['naroth/naroth_cli/talk.py']['new']['bytes']} B, SHA "
      f"`{d['nodes']['naroth/naroth_cli/talk.py']['new']['sha256']}` — byte-identical to 720d775e.")
    A(f"- `repo_answers.py`: {d['nodes']['naroth/naroth_cli/repo_answers.py']['new']['nodes']} nodes, "
      f"{d['nodes']['naroth/naroth_cli/repo_answers.py']['new']['bytes']} B, SHA "
      f"`{d['nodes']['naroth/naroth_cli/repo_answers.py']['new']['sha256']}` — under 16,000; "
      f"old 720d775e 14,897; at 4b9dc244 {d['repo_answers_mid']['nodes']} nodes / {d['repo_answers_mid']['bytes']} B.")
    A(f"- `repo_format.py`: {d['nodes']['naroth/naroth_cli/repo_format.py']['new']['nodes']} nodes, "
      f"{d['nodes']['naroth/naroth_cli/repo_format.py']['new']['bytes']} B; old 720d775e "
      f"{d['nodes']['naroth/naroth_cli/repo_format.py']['old']['nodes']} nodes / "
      f"{d['nodes']['naroth/naroth_cli/repo_format.py']['old']['bytes']} B.")
    A(f"- `test_naroth_cli.py`: {d['nodes']['naroth/tests/test_naroth_cli.py']['new']['nodes']} nodes, "
      f"{d['nodes']['naroth/tests/test_naroth_cli.py']['new']['bytes']} B (unchanged from 720d775e); "
      "only `EXPECTED_CLI_TEST_COUNT = 626` -> `631` changed.")
    A(f"- `round110` test: {d['nodes']['naroth/tests/cli_phase2_round110_tests.py']['new']['nodes']} nodes, "
      f"{d['nodes']['naroth/tests/cli_phase2_round110_tests.py']['new']['bytes']} B, 5 test methods.")
    A(f"- Whole tree: {d['whole_tree']['old']['files']} files old, {d['whole_tree']['new']['files']} files new, "
      f"0 parse errors; over 16,000 unchanged: {[x['file'] for x in d['whole_tree']['new']['over_16000']]}.")
    A(f"- Loader: old {d['loader']['old']['count']} (expected {d['loader']['old']['expected']}), "
      f"new {d['loader']['new']['count']} (expected {d['loader']['new']['expected']}); "
      f"added IDs (5): {d['loader']['added']}; removed: {d['loader']['removed']}.")
    A(f"- MRO: R110Mixin before R109Mixin and R108Mixin: {d['loader']['new']['mro'][:28]} ...")
    A(f"- Hygiene checks: {hyg['summary']['pass']} PASS, {hyg['summary']['fail']} FAIL, "
      f"{hyg['summary']['limit']} LIMIT. Two notes: `_SYMBOL_CAPTURE_STOP` is now unused; "
      "doc node count 15,103 is stale by final commit (head 15,144).")
    A("")
    rows = [[i, c["status"], c["name"]] for i, c in enumerate(hyg["checks"], 1)]
    A(table(["#", "Status", "Hygiene check"], rows))
    A("")
    A("New Round 110 tests run against old 720d775e and new head (`round110_new_tests.json`):")
    A("")
    rows = []
    for m in ntest["methods"]:
        nr = ntest["new"][m]
        orr = ntest["old"][m]
        rows.append([m, "PASS" if nr["passed"] else "FAIL", f"{nr['ran']} run / {nr['failures']} fail / {nr['errors']} err",
                     "FAIL" if not orr["passed"] else "PASS",
                     f"{orr['ran']} run / {orr['failures']} fail / {orr['errors']} err"])
    A(table(["Method", "Head", "Head result", "Old 720d775e", "Old result"], rows))
    A("")
    A(f"**Fail-old: all {ntest['suite_summary']['new_count']} new methods pass head; all "
      f"{ntest['suite_summary']['old_count']} fail old with {ntest['suite_summary']['old_total_failures']} failures "
      f"and {ntest['suite_summary']['old_total_errors']} errors.**")
    A("")
    A("## 6. New probe prompts near the explicit-name parser (user's 7)")
    A("")
    for prompt in npb["user_probes"]:
        A(f"### `{prompt}`")
        A("")
        rows = []
        for fx in ("H1", "H2", "B1", "B2", "B3"):
            r = npb["rows"][fx][prompt]
            c = npb["cli"][fx][prompt]
            rows.append([fx, r["new_simple"], r["new_max"], c["stdout_flat"],
                         f"rc={c['returncode']}"])
        A(table(["Fixture", "API Simple", "API MAX", "Real CLI head", "CLI rc"], rows))
        A("")
    A("**Judgments:**")
    A("")
    A("- `Define the.`: not a complete symbol ask. API gives the repo summary; CLI gives "
      "`Task planner_failed...` rc=1 on all fixtures. Same on `720d775e`/`4b9dc244`; not new. "
      "The CLI result is not right for a question; a clarification would be better. Root: "
      "`_pick_asked_name` returns the bare article `the` (`repo_format.py:59-83`), no symbol matches, "
      "then `answer_question` returns the summary while `is_repo_question` (`repo_answers.py:1223-1228`) "
      "is false and `talk.classify_intent` (`talk.py:162-170`) leaves it unclear, so the CLI runs the task planner.")
    A("- `What does it do?`: clarification `Which file or function do you mean?` in API Simple+MAX and CLI on all fixtures. **Right.**")
    A("- `Where is it defined?`: clarification `Which function or class do you mean?` in API Simple+MAX and CLI on all fixtures. **Right.**")
    A("- `Is there a class named any?`: B3 (class `any`) gives the class definition in API+CLI — right. "
      "B2 (no `any` symbol) API says no symbol named any, CLI says generic refusal (unchanged old CLI). "
      "H1/H2/B1 (only function `any` exists) return the function definition although the question asks for a class — "
      "not right (kind-blind lookup), but the same on `720d775e`/`4b9dc244`; pre-existing note, not a Round 110 regression.")
    A("- `Which function is called q?`: **not right.** q does not exist in any fixture, yet H1 returns `Repo check: 8 top-level Python function(s): ...`, "
      "H2/B1 return 11 top-level functions, B2 returns its 3 top-level functions, B3 returns `Repo check: no top-level Python functions were found in the scanned files.`; "
      "CLI is the same. Expected `Repo check: no function, method, or class named 'q' was found in the repository Python files.` "
      "(as `Is there a function named q?` gives). Same on `720d775e`/`4b9dc244`; this is remaining failure F2.")
    A("- `Define a method.`: on fixtures with a symbol named `method`, returns `method`/`any.method` definition "
      "(H2 stop.py:8, B1 words.py:20, B3 b3.py:5 any.method) in API Simple+MAX and CLI; on H1/B2 (no method) returns the repo summary. "
      "For those fixtures this matches the explicit-name parser and is defensible; note it changed from the old summary.")
    A("- `Explain the method.`: **not right.** On H2/B1/B3, where a symbol named `method` exists, returns the repo summary "
      "(same in API Simple+MAX and CLI), while `Explain method.`, `Describe method.`, `Define method.`, `Explain a method.`, "
      "`Define a method.` return the method/any.method definition. Root: `_PRIVATE_ASK` (`repo_format.py:54-58`) contains "
      "\"the method\", \"the function\", \"the class\"; `_pick_asked_name` returns None (`repo_format.py:61-62`); "
      "`_asked_symbol_name` returns None; `_SYNTAX_SYMBOL_WORDS` (`repo_format.py:49-52`) strips method/function/class. "
      "This is remaining failure F1.")
    A("")
    A("### Other changed rows in my new border probes vs 720d775e")
    A("")
    rows = []
    for c in npb["summary"]["changed"]:
        fx, p = c[0], c[1]
        r = npb["rows"][fx][p]
        rows.append([fx, p, r["old_simple"], r["new_simple"]])
    A(table(["Fixture", "Prompt", "Old 720d775e Simple", "Head Simple"], rows))
    A("")
    A(f"New-probe CLI checks: {npb['summary']['cli_total']} rows; API/CLI mismatch count "
      f"{npb['summary']['cli_mismatch_count']} (listed in `round110_new_probes.json`): `Define the.` on H1/H2/B1/B2/B3 "
      "and `Define a class.` on B1/B3 and `Explain a class.` on B3 give API summary plus CLI `Task planner_failed...` rc=1; "
      "`Can you explain speed?` on H1 gives API definition plus CLI generic refusal; `Is there a class named any?` on B2 "
      "gives API no-symbol plus CLI generic refusal. I reran these 10 CLI rows on old 720d775e, mid 4b9dc244 and head: "
      "all old/mid/head CLI outputs are equal except `Can you explain speed?`, where mid returned the speed definition and "
      "old and head return the generic refusal. So these API/CLI differences are pre-existing, not new in Round 110.")
    A("")
    A("## 7. Remaining failures (ONE MORE ROUND)")
    A("")
    A("### F1. \"the method\" / \"the function\" direct asks do not resolve an existing symbol")
    A("")
    A("- Exact prompt: `Explain the method.` (also `Describe the method.`, `Define the method.`, "
      "`Where is the method defined?`, `Is the method defined?`, `What does the method do?`, "
      "`Explain the function.`, `Describe the function.`, `Is the function defined?`, `Where is the function defined?`, "
      "`What does the function do?`).")
    A("- Fixture B3 (`b3.py` class any line 4, method line 5):")
    A("  - Expected: `Repo check: any.method is defined in b3.py at line 5: def method(self):.` "
      "(MAX: `MAX INSPECTED THE REPO: ANY.METHOD IS DEFINED IN B3.PY AT LINE 5: DEF METHOD(SELF):.`)")
    A("  - Actual `Explain the method.`: `Repo check: B3 at <REPO> has 2 file(s) and 0 director(y/ies). "
      "Top-level entries: .naroth.json, b3.py.` (API Simple+MAX and CLI).")
    A("  - Actual `Where is the method defined?`: `Which function or class do you mean?` (API Simple+MAX and CLI). "
      "Actual `What does the method do?`: `Which file or function do you mean?` (API and CLI).")
    A("  - Actual `Describe the method.`/`Is the method defined?`: repo summary (API and CLI).")
    A("- Fixture H2 (`stop.py` def method line 8): expected `Repo check: method is defined in stop.py at line 8: def method(x):.`; "
      "actual summary for `Explain the method.`/`Describe the method.`/`Is the method defined?`, clarification for `Where is the method defined?`/`What does the method do?`.")
    A("- Fixture B1 (`words.py` def method line 20): expected `Repo check: method is defined in words.py at line 20: def method(x):.`; same wrong actuals.")
    A("- File and line: `repo_format.py:54-58` (`_PRIVATE_ASK` entries \"the function\", \"the method\", \"the class\", "
      "\"the same ...\"), `repo_format.py:59-62` (`_pick_asked_name` returns None for them), "
      "`repo_format.py:84-112` (`_asked_symbol_name`), `repo_format.py:49-52` (`_SYNTAX_SYMBOL_WORDS` strips method/function/class); "
      "`repo_answers.py:1478-1499` (early explicit block only runs when `_asked_symbol_name` is not None).")
    A("- Fix direction: in `_pick_asked_name`/`_asked_symbol_name`, after stripping \"the\", if the next word is "
      "`method`/`function`/`class` and the rest has no second noun (i.e. not \"the function method\"), treat it as an explicit ask "
      "when a matching symbol exists; or resolve matching explicit symbols before `_PRIVATE_ASK`/pronoun branches.")
    A("")
    A("### F2. `Which function is called q?` with a missing symbol returns the full function listing")
    A("")
    A("- Exact prompt: `Which function is called q?` (same for any non-existent name).")
    A("- Expected: `Repo check: no function, method, or class named 'q' was found in the repository Python files.` "
      "(MAX: uppercase body; same text as `Is there a function named q?` returns on B2/H1).")
    A("- Actual H1: `Repo check: 8 top-level Python function(s): extra.py: helper (line 4), extra.py: any (line 8), "
      "extra.py: called (line 12), speedbox.py: speed (line 4), speedbox.py: fast (line 8), tools.py: profile (line 4), "
      "tools.py: benchmark (line 8), tools.py: runtime (line 12).` (API Simple+MAX and CLI).")
    A("- Actual H2/B1: 11-function listing; B2: 3-function listing; B3: `Repo check: no top-level Python functions were found in the scanned files.`")
    A("- File and line: `repo_answers.py:1878-1884` (the `which ... function` listing branch runs before symbol handling); "
      "`repo_format.py:103-112` (`_asked_symbol_name` matches `which ... is called q` and returns `q`), "
      "`repo_answers.py:1478-1499` (early block returns nothing when there is no match), "
      "`repo_format.py:456-468` (no-match fallback in `_symbol_answer` only covers `where ... defined` and `is there ... function/method/class`).")
    A("- Fix direction: when `_asked_symbol_name` returns a name for `which ... (is called|named) X` and no symbol matches, "
      "return the no-symbol text; or exclude `called|named` from the `which ... functions` listing branch when an explicit asked name exists.")
    A("")
    A("### F3. Border regression: `Describe the function method.` captures `method`")
    A("")
    A("- Exact prompt: `Describe the function method.` on B1 (my real border fixture; B1 row 15), also H2 and B3.")
    A("- Expected (my B1 non-capture judge, and 720d775e): `Repo check: B1 at <REPO> has 4 file(s) and 0 director(y/ies). "
      "Top-level entries: .naroth.json, speedbox.py, tools.py, words.py.` (summary; no function/method/defined capture and no ambiguity).")
    A("- Actual B1: `Repo check: method is defined in words.py at line 20: def method(x):.` "
      "(MAX uppercase; CLI same). H2: `Repo check: method is defined in stop.py at line 8: def method(x):.` "
      "B3: `Repo check: any.method is defined in b3.py at line 5: def method(self):.`")
    A("- File and line: `repo_format.py:67-73` — `_pick_asked_name` skips the leading `the`, then sees `function` "
      "with a following non-called/named token `method`, does `index += 1`, skips the noun `function` via lines 69-73, "
      "and returns `method` at line 83.")
    A("- Fix direction: do not treat `function method` / `method function` noun pairs as a symbol ask; only accept "
      "`the function/method/class` plus `called/named X` or a single noun followed by the name.")
    A("")
    A("### Pre-existing notes (same on 720d775e; not new Round 110 regressions)")
    A("")
    A("- `Is there a class named any?`: kind-blind lookup. On H1/H2/B1 where only function `any` exists it returns "
      "`Repo check: any is defined in extra.py at line 8: def any(x):.` (H1; H2 stop.py:20; B1 words.py:4), "
      "not a class result. On B3 (class any) it correctly returns `class any:`; on B2 API returns no-symbol named any "
      "while CLI returns the generic refusal. Root: `repo_format.py:113-148` (`_is_there_symbol_name` ignores the asked noun kind) "
      "and `repo_answers.py:1478-1499` (no kind check in `_subject_symbol_candidates`).")
    A("- `Define the.`: API repo summary; CLI `Task planner_failed...` rc=1 on all fixtures (same on 720d775e and 4b9dc244). "
      "Root: bare article `the` accepted by `_pick_asked_name` (`repo_format.py:59-83`), no match, `is_repo_question` false "
      "(`repo_answers.py:1223-1228`), `talk.py:162-170` returns unclear, CLI runs the task planner.")
    A("- `Can you explain speed?`: API returns the speed definition; old 720d775e and head CLI return the generic refusal "
      "`I don't know that from the repo or a real run, and I won't guess.` Mid `4b9dc244` CLI returned the speed definition, "
      "so the final 3-line guard reverts the CLI to old behavior (API stays the same). Root: `repo_answers.py:1223-1228` "
      "has a `can you` guard in `is_repo_question`, while `answer_question` still enters `_asked_symbol_name` at "
      "`repo_answers.py:1478` and answers the definition.")
    A("- Final commit `4b9d253d` (3 lines in `repo_answers.py:1224-1226`) added the explain guard. In my 25-prompt compare "
      "against `4b9dc244` it changed 0 API answers and 0 intents; in the CLI rerun it changes `Can you explain speed?` "
      "from mid definition to the old generic refusal. I did not prove which prompt the commit was meant to fix.")
    A("")
    A("## 8. Full regression gate (own fresh run on exact head)")
    A("")
    if gate:
        A(f"- Command: `cd /tmp/naroth-cli-head-r110-24405f95/naroth-cli && PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py --expect-commit {HEAD}`")
        A(f"- **Exit code {gate['exit_code']}; wrapper exit {gate['wrapper_exit']}; OVERALL {gate['overall']}; "
          f"{len(gate['gate_checks'])} checks, {len(gate['gate_failed_checks'])} failed.**")
        A(f"- Full CLI tests: **{gate['suite_count']} tests in {gate['suite_seconds']} s** (limit {gate['suite_limit']} s).")
        A(f"- Start epoch {gate['start_epoch']}, end epoch {gate['end_epoch']}, **real elapsed {gate['elapsed_seconds']} s** "
          f"({gate['elapsed_seconds'] // 60}m {gate['elapsed_seconds'] % 60:02d}s).")
        A("")
        A("`gate_r110.log` verbatim:")
        A("")
        A("```")
        A((HERE / "gate_r110.log").read_text(encoding="utf-8", errors="replace").rstrip())
        A("```")
    else:
        A("Gate was still running when this report was generated. See `gate_r110.log` and `gate_r110.json`.")
    A("")
    A("## 9. What I did not test")
    A("")
    A("- Readiness stays **999**; I did not see a verified self-development receipt.")
    A("- Docker is absent (`naroth-test-image-not-present:0`); I did not prove container tests.")
    A("- The full 631-test suite ran on exact head `4b9d253d` only, not on old `720d775e` or `4b9dc244`; "
      "the fail-old proof runs the 5 new test methods plus my H1/H2/border harnesses on `720d775e`.")
    A("- I did not prove every possible wording with `the/a/an`, every noun kind (`function`/`method`/`class`), "
      "every class/method/one-letter combination, or every explain prose phrase. I tested the saved H1/H2/B1/B2/B3 sets, "
      "the 7 requested prompts, and the extra prompt list in `round110_new_probes.json`.")
    A("- I did not run a full-suite gate on `4b9dc244`; only the 3-line final commit was isolated in the 25-prompt "
      "`round110_new_cli_probe` comparison (0 API answer/intent changes; CLI `Can you explain speed?` changed from mid definition to old generic refusal).")
    A("- I did not touch `work/laptop-coding-cli`, `audit_holdouts/`, `naroth/docs/`, the pre-existing unstaged "
      "`naroth/self_evolve97.py` and `naroth/test_selfdev_rollback96.py`, or `collaboration/laptop-coding-cli-terminal-check-v2/`. "
      "No push to main, merge, deploy, or secrets.")
    A("")
    A("## 10. Evidence files")
    A("")
    A("`round110_holdouts.py/.json/.log`; `round110_holdouts_cli_all.py/.json/.log`; `round110_borders.py/.json/.log`; "
      "`round110_perf_lookups.py/.json/.log`; `round110_defect_probes.py/.json/.log`; `round110_edge_probes.py/.json/.log`; "
      "`round110_worker7_17.py`, `round110_worker7_{old,head}.json/.log`; `round110_rechecks_r101.py/.json/.log`; "
      "`round110_hygiene.py/.json/.log`; `round110_new_tests.py/.json/.log`; `round110_new_probes.py/.json/.log`; "
      "`round110_new_cli_probe.py/.json/.log`; `round110_gate_summary.py`; `gate_r110.log/.json`; "
      "`round110_report_gen.py`, `report.md`.")
    A("")
    (HERE / "report.md").write_text("\n".join(L), encoding="utf-8")
    print("wrote report.md", len("\n".join(L)), "chars")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
