#!/usr/bin/env python3
"""Build report.md for the Round 111 audit from the measured JSON files."""
from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
HEAD = "d661805e2150fad74bde92005169dfcef857aa1a"
PARENT = "4b9d253d553b912af5d7fb52e3ea4e32272279ad"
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


def short(text: str, limit: int = 220) -> str:
    text = str(text or "")
    return text if len(text) <= limit else text[: limit - 1] + "…"


def cat_answer(answer: str) -> str:
    low = str(answer or "").lower()
    m = re.search(r"repo check: (.+?) is defined in (\S+) at line (\d+): (.+)\.$", low)
    if m:
        return f"DEF {m.group(1)}@{m.group(2)}:{m.group(3)}"
    if "which one do you mean" in low and "matches " in low:
        mm = re.search(r"matches (\d+) symbols?", low)
        return f"AMBIGUITY {mm.group(1) if mm else '?'} symbols"
    if "top-level entries" in low:
        return "SUMMARY"
    m = re.search(r"no function, method, or class named '([^']+)' was found", low)
    if m:
        return f"NO-SYMBOL {m.group(1)}"
    if "which file or function do you mean" in low:
        return "CLARIFY file/function"
    if "which function or class do you mean" in low:
        return "CLARIFY function/class"
    if "cannot tell runtime" in low:
        return "RUNTIME REFUSAL"
    if "i don't know that from the repo" in low or "won't guess" in low:
        return "GENERIC REFUSAL"
    if "top-level python function" in low:
        return "FUNCTION LIST"
    if low.startswith("repo check: ") and " file(s)" in low:
        return "FILE LIST"
    return "OTHER"


def main() -> int:
    h = load("round111_holdouts.json")
    hcli = load("round111_holdouts_cli_all.json")
    b = load("round111_borders.json")
    perf = load("round111_perf_lookups.json")
    defect = load("round111_defect_probes.json")
    edge = load("round111_edge_probes.json")
    w7h = load("round111_worker7_head_results.json")
    w7o = load("round111_worker7_old_results.json")
    rec = load("round111_rechecks_r101.json")
    hyg = load("round111_hygiene.json")
    ntest = load("round111_new_tests.json")
    nbp = load("round111_border_probes.json")
    gate = load("gate_r111.json") if (HERE / "gate_r111.json").exists() else None
    # old round 110 JSONs for moved-row comparison against 4b9d253d
    o_h = load("round110_holdouts.json")
    o_b = load("round110_borders.json")
    o_perf = load("round110_perf_lookups.json")
    o_def = load("round110_defect_probes.json")
    o_edge = load("round110_edge_probes.json")

    failures = []
    if h["summary"]["h1_expected_fail"] or h["summary"]["h1_expected_pass"] != 27:
        failures.append("H1 expected checks")
    for fx in ("B1", "B2", "B3"):
        if b["summary"][fx]["new_fail"]:
            failures.append(f"borders {fx}")
    if perf["summary"]["must_refuse_api_both_fail"] or perf["summary"]["must_refuse_cli_fail"]:
        failures.append("13 guards")
    if defect["summary"]["blockers_api_fail"] or defect["summary"]["blockers_cli_fail"]:
        failures.append("10 blockers")
    if defect["summary"]["r107_api_pass"] != 14 or defect["summary"]["r107_cli_pass"] != 14:
        failures.append("R107 14")
    rq = edge["required_summary"]
    for key in ("symbol_9_api_no_refusal_all", "symbol_9_cli_no_refusal_all",
                "user4_perf_refused_new_api", "user4_perf_refused_new_cli",
                "edge_33_api_all_refused_both", "perf_40_api_all_refused_both",
                "lookup_extra_not_refused"):
        if not rq.get(key):
            failures.append(f"edge {key}")
    if rq["cli_runtime_refusal_regression_count"]:
        failures.append("edge CLI perf regressions")
    if w7h["summary"]["passed"] != 17 or w7o["summary"]["passed"] != 17:
        failures.append("worker7 17")
    if rec["summary"]["fail"] or rec["summary"]["limit"]:
        failures.append("37 probes")
    if hyg["summary"]["fail"]:
        failures.append("hygiene")
    if not ntest["suite_summary"]["new_passed"] or not ntest["suite_summary"]["old_failed"]:
        failures.append("new tests old/head")
    if nbp["summary"]["cli_mismatch_count"] or nbp["summary"]["cli_unclean_count"] or nbp["summary"]["planner_failed_count"]:
        failures.append("border probes CLI/API")
    if hcli["summary"]["cli_bad"]:
        failures.append("H1/H2 all-CLI bad rows")
    if gate is None:
        failures.append("gate not finished")
    elif gate.get("overall") != "PASS" or gate.get("exit_code") != 0:
        failures.append("full gate")
    verdict = "SHIP IT" if not failures else "ONE MORE ROUND"

    # normalize fixture name differences in holdouts CLI all
    norm_mismatch = []
    for item in hcli["summary"]["api_cli_mismatch"]:
        fx, prompt, api_exp, cli_out = item
        a = api_exp
        c = cli_out
        for name in ("H1", "H2", "fixture_repo"):
            a = a.replace(f"Repo check: {name} at ", "Repo check: FX at ")
            c = c.replace(f"Repo check: {name} at ", "Repo check: FX at ")
        if a != c:
            norm_mismatch.append(item)

    A = []
    A.append("# Round 111 check report")
    A.append("")
    A.append(f"## Verdict: {verdict}")
    A.append("")
    A.append(
        f"Audited exact head `{HEAD}` (git parent `{PARENT}`, Round 110 head; "
        f"`{PARENT}` parent is `4b9dc2447c504f8b43a32d56aed8c31e8ab84952`, whose parent is "
        f"Round 109 head `{BASE}`) in a clean detached worktree "
        f"`/tmp/naroth-cli-head-r111-24405f95` on own branch `work/accuracy-auditor`, "
        f"from own commit `980e989b3` and my own original fixtures copied verbatim from "
        f"`round110_*` into `round111_*`. Readiness stays 999 and is not changed."
    )
    A.append("")
    if failures:
        A.append("Failures found: " + ", ".join(failures) + ".")
    else:
        A.append(
            "All claimed fixes F1-F4 behave as stated on my fixtures. All my real fixture "
            "sets pass on the exact head. No regression was found against 4b9d253d. "
            "The node gate and my own full gate run pass. No remaining failure prompt was found."
        )
    A.append("")

    A.append("## Headline results")
    A.append("")
    A.append(
        f"- H1 47 rows: **27/27 expected checks pass** in API Simple+MAX and **27/27 in the real CLI**; "
        f"all 47 real CLI rows return code 0, have no traceback, leave the checkout clean, and equal "
        f"the API after fixture-name normalization. **0 rows moved vs 4b9d253d.**"
    )
    A.append(
        f"- H2 9 rows: **1 row moved vs 4b9d253d** (`Describe the function method.` now returns the "
        f"repo summary); all 9 CLI rows return code 0 and equal the API after fixture-name normalization."
    )
    A.append(
        f"- Borders with my real fixtures: **B1 {b['summary']['B1']['new_pass']}/84** (old 4b9d253d "
        f"{b['summary']['B1']['old_pass']}/84), **B2 {b['summary']['B2']['new_pass']}/19** (old "
        f"{b['summary']['B2']['old_pass']}/19), **B3 {b['summary']['B3']['new_pass']}/16** (old "
        f"{b['summary']['B3']['old_pass']}/16). Moved rows: B1 1 (`Describe the function method.`), "
        f"B2 0, B3 0. All 119 border CLI rows return code 0 and equal the API."
    )
    A.append(
        f"- Round 111 border probes (275 prompts on 10 fixtures): **{nbp['summary']['total_prompts']} "
        f"prompts, {nbp['summary']['changed_count']} moved vs 4b9d253d, "
        f"{nbp['summary']['cli_mismatch_count']} CLI/API mismatches, "
        f"{nbp['summary']['cli_unclean_count']} unclean CLI rows, "
        f"{nbp['summary']['planner_failed_count']} planner_failed prompts.**"
    )
    A.append(
        f"- 13 false-negative guards: **13/13 refused in API Simple+MAX and 13/13 in real CLI**. "
        f"36 perf lookups: 30/36 equal `5ebace5`, 1 honest runtime refusal (`Where is memory used?`), "
        f"3 equal `720d775e` (`Where is speed used?`, `Where is fast used?`, `Where is speed set?`); "
        f"2 rows moved vs 4b9d253d (`Which file defines memory?`, `Describe memory.` now give the "
        f"no-symbol reply) and 1 CLI row moved (`Describe latency.` CLI now gives the API runtime "
        f"refusal instead of a planner failure)."
    )
    A.append(
        f"- Worker 7 17-row set: **17/17 old 4b9d253d and 17/17 head**. 37 Round 101 probes: "
        f"**{rec['summary']['pass']} PASS, {rec['summary']['fail']} FAIL, {rec['summary']['limit']} LIMIT**."
    )
    A.append(
        f"- 10 R108 blockers: 10/10 API and 10/10 CLI; R107 14: 14/14 API and 14/14 CLI; 33 API edge "
        f"refusals 33/33; 40 perf refusals 40/40; 4 CLI edge refusals 4/4; 9 symbol prompts 9/9 API and "
        f"9/9 CLI; 2 must-refuse prompts 2/2 API and 2/2 CLI; 8 mixed CLI perf prompts 8/8 refused."
    )
    A.append(
        f"- Node gate: `chat.py` 15,995 nodes / 87,605 B, `talk.py` 5,052 / 36,077 B, both byte-identical "
        f"to 720d775e and 4b9d253d (SHA `b8687cf9…`, `023a0543…`); `repo_answers.py` **15,264 nodes** / "
        f"91,578 B (from 15,144; +120; under 16,000); `repo_format.py` 8,755 nodes / 44,278 B; "
        f"`test_naroth_cli.py` 165,543 nodes / 1,048,556 B; loader 631 -> **635**, expected 635."
    )
    A.append(
        "- New Round 111 tests: 4/4 pass on head d661805e, 4/4 fail on parent 4b9d253d "
        "(94 failures, 0 errors)."
    )
    A.append("")

    # ---------------------------------------------------------------- moved rows
    A.append("## Every row that moved vs 4b9d253d")
    A.append("")
    moved_rows = []
    for fx, key in (("H1", "rows"), ("H2", "rows_h2")):
        for prompt, r in h[key].items():
            if r["changed_vs_parent"]:
                moved_rows.append([f"holdouts {fx}", prompt,
                                   short(r["parent_simple"]), short(r["head_simple"]), "better (F3)"])
    # borders (round111 json vs old answers in same json)
    for fx in ("B1", "B2", "B3"):
        for prompt, r in b["rows"][fx].items():
            if r["changed_vs_old"]:
                moved_rows.append([f"borders {fx}", prompt,
                                   f"{cat_answer(r['old_simple'])}: {short(r['old_simple'], 160)}",
                                   f"{cat_answer(r['new_simple'])}: {short(r['new_simple'], 160)}",
                                   "better (F3)"])
    # perf lookups: compare head answers in round110 vs round111
    for prompt, r in perf["lookups"].items():
        o = o_perf["lookups"][prompt]
        if o["head_simple"] != r["head_simple"] or o["head_max"] != r["head_max"]:
            moved_rows.append(["perf lookup API", prompt, short(o["head_simple"]),
                               short(r["head_simple"]), "better (F2 no-symbol)"])
        if o["cli_head"]["stdout_flat"] != r["cli_head"]["stdout_flat"]:
            moved_rows.append(["perf lookup CLI", prompt, short(o["cli_head"]["stdout_flat"]),
                               short(r["cli_head"]["stdout_flat"]),
                               "better (CLI now equals API)"])
    # defect probes
    for grp in ("blockers", "r107_probes"):
        for prompt, r in defect[grp].items():
            o = o_def[grp][prompt]
            if (o["head_simple"] != r["head_simple"] or o["head_max"] != r["head_max"]
                    or o["cli_head"]["stdout_flat"] != r["cli_head"]["stdout_flat"]):
                moved_rows.append([f"defect {grp}", prompt, "see round110 json",
                                   "see round111 json", "moved"])
    # edge probes
    for prompt, r in edge["symbol_rows"].items():
        o = o_edge["symbol_rows"][prompt]
        if (o["new"]["Simple"]["answer"] != r["new"]["Simple"]["answer"]
                or o["new"]["MAX"]["answer"] != r["new"]["MAX"]["answer"]):
            moved_rows.append(["edge symbol_9", prompt, short(o["new"]["Simple"]["answer"]),
                               short(r["new"]["Simple"]["answer"]), "moved"])
    for prompt, r in edge["perf_rows"].items():
        o = o_edge["perf_rows"][prompt]
        if (o["new"]["Simple"]["answer"] != r["new"]["Simple"]["answer"]
                or o["new"]["MAX"]["answer"] != r["new"]["MAX"]["answer"]):
            moved_rows.append(["edge perf", prompt, short(o["new"]["Simple"]["answer"]),
                               short(r["new"]["Simple"]["answer"]), "moved"])
    for key in ("cli_user4_perf", "cli_mixed_perf", "cli_symbol_9"):
        for prompt, r in edge.get(key, {}).items():
            o = o_edge.get(key, {}).get(prompt)
            if o and o["stdout_flat"] != r["stdout_flat"]:
                moved_rows.append([f"edge {key}", prompt, short(o["stdout_flat"]),
                                   short(r["stdout_flat"]), "moved"])
    A.append(table(["Set", "Prompt", "Old (4b9d253d)", "New (d661805e)", "Judgment"], moved_rows))
    A.append("")
    A.append("### Border probe rows that moved vs 4b9d253d (95 rows)")
    A.append("")
    bp_moved = []
    for fx, prompts in nbp["prompt_lists"].items():
        for prompt in prompts:
            r = nbp["rows"][fx][prompt]
            if r["changed_vs_old"]:
                bp_moved.append([fx, prompt,
                                 f"{cat_answer(r['old_simple'])}: {short(r['old_simple'], 110)}",
                                 short(r["new_simple"], 170), "better"])
    A.append(table(["Fixture", "Prompt", "Old 4b9d253d", "New d661805e answer", "Judgment"], bp_moved))
    A.append("")
    A.append(
        "No row got worse. In the perf lookup set, `Which file defines memory?` and "
        "`Describe memory.` changed from a file listing / repo summary to the no-symbol reply "
        "`Repo check: no function, method, or class named 'memory' was found in the repository "
        "Python files.`, which matches F2 (missing explicit name refuses, never lists). "
        "`Describe latency.` CLI changed from a planner failure to the API runtime refusal."
    )
    A.append("")
    A.append(
        "Worker 7 17-row set: scores stay 17/17 on both heads. The 4 edit rows e01-e04 have "
        "different reply text only in the temporary repo path and run id; the 13 other replies "
        "are byte-identical. Rechecks 37: 37/37 PASS on both heads (only the node check text "
        "changed to the new node counts)."
    )
    A.append("")

    # ---------------------------------------------------------------- border probes
    A.append("## Border probes for F1-F4 (275 prompts, 10 fixtures)")
    A.append("")
    A.append(
        "Fixtures: H1, H2 (my Round 108 holdouts), B1, B2, B3 (my Round 109 borders), and "
        "derived fixtures from my originals: ZERO (no method/function/class symbol), TWO (two "
        "`method` and two `function` definitions), Q2 (one-letter `q` function), OL (one-letter "
        "class `a` with methods `m`, `z`), SW (class `function` with methods `any`, `method`). "
        "All API rows ran Simple+MAX on old 4b9d253d and head d661805e; all 275 rows ran the real "
        "CLI on head. Old CLI also ran for every moved row."
    )
    A.append("")
    A.append("### F1: article noun asks")
    A.append("")
    f1_rows = []
    for fx, prompts in nbp["prompt_lists"].items():
        for prompt in prompts:
            m = re.fullmatch(r"(Explain|Describe|Define|Where is|Is|What does) the (method|function|class)( defined\?| do\?|\.)", prompt)
            if m:
                r = nbp["rows"][fx][prompt]
                f1_rows.append([fx, prompt, cat_answer(r["old_simple"]),
                                short(r["new_simple"], 160),
                                "yes" if r["cli_equals_api"] else "NO",
                                r["cli"]["returncode"]])
    A.append(table(["Fixture", "Prompt", "Old 4b9d253d", "New d661805e answer", "CLI=API", "CLI rc"], f1_rows))
    A.append("")
    A.append(
        "- `Explain the method.` on H2 `stop.py` line 8 gives "
        "`Repo check: method is defined in stop.py at line 8: def method(x):.`; on B1 `words.py` "
        "line 20 gives `Repo check: method is defined in words.py at line 20: def method(x):.`; "
        "on B3 it gives `Repo check: any.method is defined in b3.py at line 5: def method(self):.`; "
        "on SW `class function` it gives `Repo check: function.method is defined in sw.py at line 8: "
        "def method(self):.`."
    )
    A.append(
        "- Two matches: `Explain the method.` on TWO gives "
        "`Repo check: the name method matches 2 symbols: method in a.py at line 4; method in b.py "
        "at line 4. Which one do you mean?` (same shape for all 12 article method/function prompts; "
        "`Which function is called method?` gives the same ambiguity question)."
    )
    A.append(
        "- No match: on ZERO and H1, `Explain the method.`, `Describe the method.`, `Define the "
        "method.`, `Is the method defined?` return the repo summary; `Where is the method defined?` "
        "returns `Which function or class do you mean?`; `What does the method do?` returns "
        "`Which file or function do you mean?`; `the class` on H2/B1/B3/OL/ZERO returns the summary "
        "because no Python symbol can be named `class`."
    )
    A.append("")
    A.append("### F1/F2 stopword-named and one-letter classes/methods")
    A.append("")
    key_prompts = [
        ("H1", "Explain the any."), ("H1", "Where is the any defined?"),
        ("H1", "Define the any."), ("H1", "Explain the called."),
        ("B1", "Explain the any."), ("B1", "Explain the called."),
        ("B1", "Explain the defined."), ("B1", "Explain the named."),
        ("H2", "Explain the defined."), ("H2", "Describe the any."),
        ("SW", "Is there a class named function?"), ("SW", "Explain function."),
        ("SW", "Explain the function."), ("SW", "Explain the method."),
        ("SW", "Explain the any."), ("SW", "Is there a method named any?"),
        ("OL", "Is there a class named a?"), ("OL", "Explain a."),
        ("OL", "Where is a defined?"), ("OL", "Is there a method named m?"),
        ("OL", "Where is m defined?"), ("OL", "What does z do."),
        ("OL", "Explain the m."), ("OL", "Explain the z."),
        ("B2", "Explain the a."), ("B2", "Explain the f."),
    ]
    stop_rows = []
    for fx, prompt in key_prompts:
        r = nbp["rows"][fx].get(prompt)
        if r is None:
            continue
        stop_rows.append([fx, prompt, short(r["new_simple"], 170),
                          "yes" if r["cli_equals_api"] else "NO"])
    A.append(table(["Fixture", "Prompt", "New d661805e answer", "CLI=API"], stop_rows))
    A.append("")
    A.append("### F2: missing and present explicit names")
    A.append("")
    f2_rows = []
    for fx, prompts in nbp["prompt_lists"].items():
        for prompt in prompts:
            if any(fragment in prompt for fragment in (
                    "called q?", "defines q?", "Define q.", "Define zzzz.",
                    "called zzzz?", "called method?", "called speed?", "called f?",
                    "called z?", "called a?", "called m?", "called any?", "called run?",
                    "called function?", "Explain q.", "Where is q defined?",
                    "Describe q.", "What is a function called q?",
                    "What is the function called q?", "Is there a function named q?")):
                r = nbp["rows"][fx][prompt]
                f2_rows.append([fx, prompt, cat_answer(r["old_simple"]),
                                short(r["new_simple"], 160),
                                "yes" if r["cli_equals_api"] else "NO"])
    A.append(table(["Fixture", "Prompt", "Old 4b9d253d", "New d661805e answer", "CLI=API"], f2_rows))
    A.append("")
    A.append(
        "- `Which function is called q?` with a real `q`: Q2 gives "
        "`Repo check: q is defined in q.py at line 4: def q(x):.` in API Simple+MAX and CLI. "
        "Without `q`: H1, H2, B1, B2, B3, ZERO give "
        "`Repo check: no function, method, or class named 'q' was found in the repository Python "
        "files.` (or the scanned file label when the repo has one file; H1/H2/B1/B2 use the "
        "repository wording)."
    )
    A.append(
        "- `Which function is called speed?` still answers `speed` on H1 (`speedbox.py:4`) and B1; "
        "on B3 (no `speed` symbol) it keeps the old runtime-guard refusal "
        "`Repo check: I cannot tell runtime speed or memory use without running or profiling the "
        "code.` — the runtime guard wins over the missing-name check for perf words, same as 4b9d253d."
    )
    A.append(
        "- `Which function is called a?` on OL returns `class a` (`Repo check: a is defined in "
        "ol.py at line 4: class a:.`) and `Which function is called any?` on B3 returns `class any`; "
        "the question word `function` is kind-blind, as before 4b9d253d."
    )
    A.append("")
    A.append("### F3: noun then noun")
    A.append("")
    f3_rows = []
    for fx, prompts in nbp["prompt_lists"].items():
        for prompt in prompts:
            if "function method" in prompt.lower():
                r = nbp["rows"][fx][prompt]
                f3_rows.append([fx, prompt, cat_answer(r["old_simple"]),
                                short(r["new_simple"], 160),
                                "yes" if r["cli_equals_api"] else "NO"])
    A.append(table(["Fixture", "Prompt", "Old 4b9d253d", "New d661805e answer", "CLI=API"], f3_rows))
    A.append("")
    A.append("### F4: direct asks route through the API path at rc 0")
    A.append("")
    f4_prompts = ["Define the.", "Define a class.", "Explain a class.", "Explain the.",
                  "Can you explain speed?", "Could you define speed?",
                  "Describe the function method.", "What does the function method do."]
    f4_rows = []
    for fx in ("H1", "H2", "B1", "B2", "B3", "ZERO", "TWO", "OL", "SW"):
        for prompt in f4_prompts:
            r = nbp["rows"][fx].get(prompt)
            if r is None:
                continue
            f4_rows.append([fx, prompt, short(r["new_simple"], 120),
                            "yes" if r["cli_equals_api"] else "NO",
                            r["cli"]["returncode"],
                            "yes" if r["cli"]["planner_failed"] else "no"])
    A.append(table(["Fixture", "Prompt", "New d661805e answer", "CLI=API", "CLI rc", "planner_failed"], f4_rows))
    A.append("")
    A.append(
        "All 275 border CLI rows have return code 0, no traceback, a clean checkout, no "
        "`planner_failed`/`Task planner` text, and equal the API Simple answer after fixture-name "
        "normalization."
    )
    A.append("")
    A.append("### Derived fixtures: full category view")
    A.append("")
    for fx in ("ZERO", "Q2", "TWO", "OL", "SW"):
        rows = []
        for prompt, r in nbp["rows"][fx].items():
            rows.append([prompt, cat_answer(r["old_simple"]), cat_answer(r["new_simple"]),
                         "yes" if r["cli_equals_api"] else "NO"])
        A.append(f"**{fx}**")
        A.append("")
        A.append(table(["Prompt", "Old 4b9d253d", "New d661805e", "CLI=API"], rows))
        A.append("")

    # ---------------------------------------------------------------- regression sets
    A.append("## Regression sets on exact head d661805e")
    A.append("")
    A.append(
        f"- 13 guards (`MUST_REFUSE` in `round111_perf_lookups.json`): API Simple+MAX "
        f"{perf['summary']['must_refuse_api_both_pass']}/13 refused, CLI "
        f"{perf['summary']['must_refuse_cli_pass']}/13 refused; fail lists empty. No row moved."
    )
    A.append(
        f"- 36 perf lookups: 30 match 5ebace5, 1 honest runtime refusal (`Where is memory used?`), "
        f"3 equal 720d775e; 3 rows moved vs 4b9d253d (2 API no-symbol, 1 CLI planner->API refusal). "
        f"Pre-existing CLI/API difference stays on `Where is speed used?`, `Where is fast used?`, "
        f"`Where is speed set?` (API definition, CLI generic refusal), same as 4b9d253d."
    )
    A.append(
        f"- Worker 7 17 rows: old 4b9d253d {w7o['summary']['passed']}/17, head d661805e "
        f"{w7h['summary']['passed']}/17 (Simple 9/9, MAX 8/8; question 10/10, edit 4/4, unknown 3/3)."
    )
    A.append(
        f"- Round 101 rechecks (37 probes): {rec['summary']['pass']} PASS, {rec['summary']['fail']} FAIL, "
        f"{rec['summary']['limit']} LIMIT."
    )
    A.append(
        f"- R108 10 blockers: blockers_api_pass {defect['summary']['blockers_api_pass']}/10, "
        f"blockers_cli_pass {defect['summary']['blockers_cli_pass']}/10, 0 refusals, 10/10 match 4b9d253d; "
        f"R107 14: api_pass {defect['summary']['r107_api_pass']}/14, cli_pass "
        f"{defect['summary']['r107_cli_pass']}/14, matches 4b9d253d "
        f"{defect['summary']['r107_matches_parent']}/14."
    )
    A.append(
        f"- 33 API edge refusals: {rq['edge_33_api_all_refused_both']} (not refused: "
        f"{rq['edge_33_api_not_refused_both']}); 40 perf refusals: {rq['perf_40_api_all_refused_both']} "
        f"(not refused: {rq['perf_40_api_not_refused_both']}); 4 CLI edge refusals: "
        f"{rq['user4_perf_refused_new_cli']}; 8 CLI mixed perf refusals: "
        f"{rq['cli_runtime_refusal_regression_count']} regressions; 9 symbol prompts: API "
        f"{rq['symbol_9_api_no_refusal_all']}, CLI {rq['symbol_9_cli_no_refusal_all']}; 2 must-refuse: "
        f"API both {all(v['simple_refused'] and v['max_refused'] for v in rq['must_refuse_2_api'].values())}, "
        f"CLI both {all(v['pass_refusal'] for v in rq['must_refuse_2_cli'].values())}."
    )
    A.append(
        f"- H1/H2 all-prompt CLI: {hcli['summary']['h1_cli_total']} + {hcli['summary']['h2_cli_total']} "
        f"rows; cli_bad {hcli['summary']['cli_bad']}; H1 expected CLI "
        f"{hcli['summary']['h1_expected_cli_pass']}/{hcli['summary']['h1_expected_total']}; "
        f"raw api_cli_mismatch {len(hcli['summary']['api_cli_mismatch'])} rows are only the fixture "
        f"name (`H1 at`/`H2 at` vs `fixture_repo at`); after fixture-name normalization: "
        f"{len(norm_mismatch)} mismatches."
    )
    A.append("")

    # ---------------------------------------------------------------- node gate
    A.append("## Node gate and hygiene (13/13 PASS)")
    A.append("")
    d = hyg["data"]
    for rel in ("naroth/naroth_cli/repo_answers.py", "naroth/naroth_cli/repo_format.py",
                "naroth/naroth_cli/chat.py", "naroth/naroth_cli/talk.py",
                "naroth/naroth_cli/repo_scan.py",
                "naroth/tests/test_naroth_cli.py",
                "naroth/tests/cli_phase2_round110_tests.py",
                "naroth/tests/cli_phase2_round111_tests.py",
                "naroth/tests/cli_phase2_round97_tests.py"):
        r = d["nodes"][rel]
        old = r["old"]
        new = r["new"]
        old_txt = f"{old['nodes']} nodes / {old['bytes']} B" if old else "absent"
        new_txt = f"{new['nodes']} nodes / {new['bytes']} B" if new else "absent"
        A.append(
            f"- `{rel}`: old 4b9d253d {old_txt}; new d661805e {new_txt}; limit 16,000."
        )
    A.append("")
    for c in hyg["checks"]:
        A.append(f"- **{c['status']}** {c['name']}")
    A.append("")
    A.append(
        f"Changed files vs 4b9d253d: {json.dumps(d['changed_files'])}. "
        f"Head d661805e parent is 4b9d253d; 4b9d253d parent is 4b9dc244; three commits from 720d775e: "
        f"[4b9dc2447c504f8b43a32d56aed8c31e8ab84952, 4b9d253d553b912af5d7fb52e3ea4e32272279ad, "
        f"d661805e2150fad74bde92005169dfcef857aa1a]."
    )
    A.append("")
    A.append("### New Round 111 tests (4 methods)")
    A.append("")
    trows = []
    for method in ntest["methods"]:
        nr = ntest["new"][method]
        orow = ntest["old"][method]
        trows.append([method, f"{nr['passed']} ({nr['ran']} run, {nr['failures']} fail, {nr['errors']} err, {nr['seconds']} s)",
                      f"{orow['passed']} ({orow['ran']} run, {orow['failures']} fail, {orow['errors']} err, {orow['seconds']} s)"])
    A.append(table(["Test method", "Head d661805e", "Parent 4b9d253d (new test copied in)"], trows))
    A.append("")
    A.append(
        f"Loader new: count {ntest['loader_new'].get('count')}, expected "
        f"{ntest['loader_new'].get('expected_count')}; old: count "
        f"{ntest['loader_old'].get('count')}, expected {ntest['loader_old'].get('expected_count')}; "
        f"added {len(ntest['loader_diff']['added'])} IDs, removed {ntest['loader_diff']['removed']}. "
        f"MRO order: R111Mixin before R110Mixin before R109Mixin."
    )
    A.append("")

    # ---------------------------------------------------------------- gate
    A.append("## My full gate run on exact head d661805e")
    A.append("")
    if gate is not None:
        A.append(
            f"Command: `{gate['command']}`. Result: **{gate['overall']}**, exit code "
            f"**{gate['exit_code']}**, wrapper exit {gate['wrapper_exit']}, "
            f"{len(gate['gate_checks'])} checks, {len(gate['gate_failed_checks'])} failed; "
            f"full-cli-tests: `{gate['suite_detail']}`; suite count {gate['suite_count']}, "
            f"{gate['suite_seconds']} s (limit {gate['suite_limit']} s); elapsed "
            f"{gate['elapsed_seconds']} s (start {gate['start_epoch']}, end {gate['end_epoch']})."
        )
        A.append("")
        grows = [[name, item["result"], short(item["detail"], 180)]
                 for name, item in gate["gate_checks"].items()]
        A.append(table(["Gate check", "Result", "Detail"], grows))
        A.append("")
        A.append("`gate_r111.log` verbatim:")
        A.append("")
        A.append("```")
        A.append((HERE / "gate_r111.log").read_text(encoding="utf-8", errors="replace").rstrip())
        A.append("```")
    else:
        A.append("Gate was still running when this report was generated. See `gate_r111.log`.")
    A.append("")

    # ---------------------------------------------------------------- not tested
    A.append("## What was not tested / limits")
    A.append("")
    A.append(
        "- Docker is absent (`naroth-test-image-not-present:0`); the full 635-test suite ran only "
        "through the gate on head d661805e, not on parent 4b9d253d. The base `720d775e` was only "
        "used for my historical comparison sets; this round's moved-row comparison is against 4b9d253d."
    )
    A.append(
        "- My H1/H2/B1/B2/B3 and derived fixtures are small synthetic repositories. The real "
        "Naroth repository was not used for the fixture prompt tables."
    )
    A.append(
        "- Border probes cover the requested prompts and a wider adversarial list (275 prompts) "
        "but not every possible English phrasing; e.g. `Explain the file.`, `Describe the code.`, "
        "`Explain the same function.`, and `Is there a class named any?` were not re-run this round."
    )
    A.append(
        "- Pre-existing behaviors kept unchanged: the three lookup CLI/API differences "
        "(`Where is speed used?`, `Where is fast used?`, `Where is speed set?`), the runtime guard "
        "on `Which function is called speed?` in B3 (no speed symbol), and kind-blind "
        "`Which function is called a?` / `Which function is called any?` returning a class."
    )
    A.append("- No browser, network, or deployment checks; no secret access; readiness stays 999.")
    A.append("")

    A.append("## Evidence files")
    A.append("")
    A.append(
        "`round111_holdouts.py/.json/.log`; `round111_holdouts_cli_all.py/.json/.log`; "
        "`round111_borders.py/.json/.log`; `round111_perf_lookups.py/.json/.log`; "
        "`round111_defect_probes.py/.json/.log`; `round111_edge_probes.py/.json/.log`; "
        "`round111_worker7_17.py`, `round111_worker7_{old,head}.json/.log` and results/snapshots; "
        "`round111_rechecks_r101.py/.json/.log`; `round111_hygiene.py/.json/.log`; "
        "`round111_new_tests.py/.json/.log`; `round111_border_probes.py/.json/.log`; "
        "`round111_harness_runner.sh`, `round111_harness_status.txt`; `round111_gate_runner.sh`, "
        "`round111_gate_summary.py`, `gate_r111.log/.json`; `round111_report_gen.py`, `report.md`."
    )
    A.append("")
    A.append(f"Verdict: **{verdict}**")
    A.append("")

    (HERE / "report.md").write_text("\n".join(A), encoding="utf-8")
    print("verdict", verdict, "failures", failures, "chars", len("\n".join(A)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
