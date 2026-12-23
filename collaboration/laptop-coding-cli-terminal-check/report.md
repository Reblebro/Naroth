# Round 95 independent check

Checked head: `7038ea86b7dbe0a2b9b079972e92f4e86dcacd96` (parent `f5d8113fcc18ce6e8432b11f835683e3c948976f`).
Checked on branch `work/accuracy-auditor` in a clean detached R95 worktree at `/tmp/naroth-cli-head-r95-24405f95`.
No edit was made to `work/laptop-coding-cli`. No push, merge, or deploy was done.
`gap_discovery.py` SHA-256 is `5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5` (unchanged).

## Verdict

**ONE MORE ROUND**

Reasons: three functional defects and one doc defect.

1. **Full-tree fixture caller breaks the call-count gate.** On a full tree copy with 18 test files, the fixture string mention in `test_naroth_cli.py` adds `tests.test_naroth_cli.NarothCliTests.test_self_check_known_gap_and_self_develop_real_copy_loop` as a `theme._fg` caller. The call-count gate runs that method, it fails line 19130 (`repo-clip-nonpositive-limit` not found after clip was pre-fixed), and the real `self_develop` run returns `gap_remains` even though the real test passes, the probe closes, and the fix is applied. `selfdev.py:1601-1640`, call at `:1832-1838`.
2. **Prune drops a nested tree's live entry.** After an inner tree builds, an outer tree scan prunes the inner tree's live cache key because it is under the outer base and not in the outer scan's `live_paths`. Next inner warm build reparses its test file. `symbol_graph.py:236-247`.
3. **Prune leaks a symlinked external tests dir key.** `base/tests` is a symlink to an external dir; after the external test file is deleted, the cache keeps the external resolved key because it is not relative to `base.resolve()`. `symbol_graph.py:236-247`.
4. **Known-limit docstring misses reference/string-only pairs.** A pair called only by nested/lambda/reference/embedded-string callers has four fresh probe callers but no `called_functions` pair, so `who_calls` returns `[]`. The docstring names only nested `def` and `lambda`. `symbol_graph.py:22-25`.

The writer's three main claims are proven for the stated fixtures: B4 prune numbers match, B5 returns all five caller kinds cold and warm, and callers reach the plan/report on the minimal theme copy. The gate passes.

## 1. Own gate

Command:

```text
cd /tmp/naroth-cli-head-r95-24405f95/naroth-cli && PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py --expect-commit 7038ea86b7dbe0a2b9b079972e92f4e86dcacd96
```

Result: **23/23 PASS, `OVERALL: PASS`, exit 0, wrapper exit 0**.

```text
PASS full-cli-tests: 566 tests in 812.868s; limit 1800s
OVERALL: PASS
exit code: 0
```

- Printed suite time: **812.868 s** (writer 806.199 s; difference +6.669 s).
- Real wall time: **2138 s** (start epoch 1798052987, end epoch 1798055125; writer 2169 s; difference -31 s). My gate ran with no attack or probe scripts in parallel.
- `test_naroth_cli.py` size is 1,048,556 B; cap 1,048,576 B; margin **20 B**.
- Evidence: `gate_r95.json`, `gate_r95.log`, `round95_gate_summary.py`.

## 2. Claim 1: B4 prune - writer numbers proven, two prune edges fail

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B round95_attacks.py` (22 checks: **18 PASS, 4 FAIL**). Evidence: `round95_attacks.json`.

- **Delete both base test files: PASS.** Base cold entries 2, sibling tree entry 1; after deleting base files, base entries 0, sibling entry stays 1, pairs `[]`, warm build 0 parses.
- **20 renames, one live file: PASS.** Entries after each cycle are `[1, 1, ..., 1]`; final name `test_r020.py`; warm 0 parses. Same fixture on old head `f5d8113f` gives **21** entries.
- **300 files: PASS.** Cold 300 parses in 0.168 s, cache 300; warm **0 parses** in 0.018 s, cache 300; delete one -> cache 299, 0 parses.
- **2,000 files: PASS.** Cold 2,000 parses in 1.205 s, cache 2,000; warm **0 parses** in 0.113 s, cache 2,000; delete one -> cache 1,999, 0 parses.
- **Sibling trees with the same file name: PASS.** Both live entries stay after each build; warm 0 parses.
- **Symlink leaf test file: PASS.** `_test_file_paths` ignores it; 0 paths, 0 calls, 0 cache.
- **Nested tree live entry: FAIL (defect 2).** Inner cold cache `['test_inner.py']`; outer build leaves cache `['test_outer.py']`; inner live key present after outer build=`False`; inner warm build reparses `['test_inner.py']`.
- **Symlinked tests dir: FAIL (defect 3).** Cold key is `/tmp/.../b4-external-tests/test_linked.py`; after deleting external file, live files `[]`, build calls `[]`, cache still has that external key.

Cause and fix for defects 2 and 3: `symbol_graph.py:236-247` uses `base.resolve()` as the prune ownership root. `_test_file_paths` scans only `base/tests` (`gap_discovery.py:1250-1267`). Smallest fix: compute `tests_root = (base / "tests").resolve()` and prune keys under `tests_root` that are not live. That leaves nested trees' keys alone and prunes keys reached through a symlinked tests dir.

## 3. Claim 2: B5 full call sites - strict pair proven, non-strict doc defect

- **Cold build: PASS.** Fixture with one direct, one nested `def`, one `lambda`, one reference, and one embedded-string caller returns all five callers for the strict pair `alpha.one`; graph edges equal fresh probe edges; parse calls `['test_a.py', '<embedded>']`; 0.002 s.
- **Warm/cached build: PASS.** 0 parse calls; all five callers again; warm edges equal cold; `gap_data` sites and `symbol_graph.who_calls` convenience both return all five; docstring checks pass.
- **Non-strict-only pair: FAIL (defect 4).** Fresh probe callers are `test_lambda`, `test_nested`, `test_ref`, `test_string`, but `called_functions` pairs are empty, build pairs `[]`, and `who_calls` returns `[]`. The module docstring known-limit paragraph (`symbol_graph.py:22-25`) names only nested `def` and `lambda`, so "docstrings now describe the code" is incomplete.

Smallest fix for defect 4: extend the known-limit sentence to say reference-only and embedded-string-only callers are also missed by `called_functions`, so `who_calls` returns `[]` for a pair with only those callers. Do not add full sites to `called_functions` pairs, because that could close untested gaps falsely.

## 4. Claim 3: callers reach the plan - proven on minimal copy, fails on full tree

- **Minimal theme copy real run: PASS.** `selfdev.self_develop` returns `passed_unverified`, gap `theme-fg-operator-regression`, strategy `example-repair`, `callers=['tests.test_theme_fg.T.test_fg']`, `step_cap=4`, steps 1, attempts 1, changed `naroth/naroth_cli/theme.py`; real pass/gap closed/applied all true; call count detail "`_fg` is called by `tests.test_theme_fg.T.test_fg` and the test passes with 2 counted calls". Report planner callers match; plan row is `native-naroth-planner, strategy=example-repair, callers: tests.test_theme_fg.T.test_fg, 1 edit, step cap=4`; rendered report has the callers row and `step cap: 4`; formatted self-develop contains the caller. Profile saw `core.run_task` and `native_planner.plan` with callers and `SymbolGraph.who_calls` for `theme._fg`.
- **Plan accepts and caps callers: PASS.** Cleaned/deduped caller ids, length cap 50, callers are metadata only (strategy, steps, and edits unchanged with or without callers), `step_cap=4` unchanged.
- **Clean repo graph observation: PASS.** On clean HEAD without added tests, 17 test files parse, 199 pairs. `repo.clip` and `theme._fg` each have one fixture probe site in `test_self_check...`, but neither pair is in `called_functions`, so `who_calls` returns `[]` for both. Thus the very first clean-repo gap (`repo-clip-nonpositive-limit`) has no callers and skips the call-count gate.
- **Full tree copy: FAIL (defect 1).** Copy has 18 test files (17 repo test files plus `test_round95_theme_fg.py`), theme regression planted, clip pre-fixed to select the theme gap. Cold graph build: 1101 parse calls (18 files + 1083 embedded parses), 3.645 s; warm 0 parses, 0.004 s. `who_calls('theme','_fg')` returns both the fixture method and `tests.test_round95_theme_fg.Round95ThemeTests.test_fg_combines_prefix`, equal to fresh probe. Direct `_call_count_gate` with both callers: still open, 2.16 s, fixture method fails. With only the real caller: gate closes, 0.59 s, 2 counted calls. Full `self_develop`: **status `gap_remains`** in 15.80 s, `real_pass=True`, `gap_closed=False`, `applied=True`, changed `theme.py`; planner callers include both; plan row and rendered report include the fixture caller; error is the fixture test failure at `test_naroth_cli.py:19130` (`AssertionError: 'repo-clip-nonpositive-limit' not found in []`).

Judgment on the honest-open note: the hurt is real and blocking when a target pair has a strict caller in a full tree. The existing fixture method is treated as a caller of `theme._fg`, the gate runs it, and an unrelated assertion failure keeps the gap open, changing `passed_unverified` to `gap_remains`. It does not hit the very first clean-repo gap (`repo.clip`) only because the fixture mention lacks a strict `called_functions` pair, so `who_calls` is empty there.

Smallest fix for defect 1: in `_call_count_gate` (`selfdev.py:1601-1640`), try each caller test separately and close the gap when at least one caller test passes with a counted call; do not let an unrelated failing caller test hold the gate open. If a stricter rule is wanted, skip caller ids whose only graph edge is an embedded-string site (but keep them in `who_calls` and the plan).

## 5. New tests, loader, old bodies

- **New tests: 5/5 PASS on `7038ea86`; 4/5 FAIL on `f5d8113f`; 1/5 passes on old too.** Evidence: `round95_new_tests.py`, `round95_new_tests.json`; both worktrees stayed clean.
  - `...cache_prunes_deleted_and_renamed_files`: new PASS, old FAIL (cache entries remained 2 instead of `[]`).
  - `...warm_build_zero_parses_at_2000_files`: new PASS, old PASS (R94 already had 2000-file warm zero-parse; this test guards regression, not new behavior).
  - `...cached_build_returns_all_five_caller_kinds`: new PASS, old FAIL (only `test_plain` returned).
  - `...self_develop_plan_and_report_show_who_calls_callers`: new PASS, old FAIL (`KeyError: 'callers'`).
  - `...plan_accepts_callers_and_keeps_step_cap`: new PASS, old FAIL (`TypeError: plan() got an unexpected keyword argument 'callers'`).
- **Hygiene: PASS.** 9 changed files; parent exact; `test_naroth_cli.py` 1,048,556 B under 1,048,576 B cap, margin 20 B; 526 old AST functions missing `[]`, added `[]`, altered `[]`; only `EXPECTED_CLI_TEST_COUNT 561 -> 566` changed. Round 94 test bodies are unchanged (only R95 import and `R94Mixin(R95Mixin)` base); Round 93 and 92 test files byte-identical. Round 95 file has exactly five `test_round95_*` methods, no skips. Loader old 561, new 566; added ids are the five R95 methods; removed `[]`; MRO includes R95Mixin -> R94Mixin -> R93Mixin -> R92Mixin.
- **Imports and hygiene: PASS.** Changed product modules import only stdlib and local modules; added lines have no network/Ollama/secret tokens; worktree clean.
- **Product diff note:** `theme.py` also changed 24 lines to render callers in the plan row and report; `core.py` passes callers into the native planner; no hidden change to `_fg` logic in this diff.

## 6. Regression set at R95

- Cap regression C0-C5: **6/6 PASS** (`round95_cap_regression.json`).
- Round 89 probes: **34/34 PASS** (`round95_probes_r89.json`).
- Round 89/90/91 probes: **23/23 PASS** (`round95_probes_r91.json`).
- Round 91 call-count attacks: **30/30 PASS** (`round95_count_attack.json`), no false close.
- `gap_discovery.py` SHA-256 unchanged from R93/R94.

## 7. What I could not verify

- No full clean-repo `self_develop` run with the whole 566-test command. The full-tree run used 18 test files with a targeted test command for the added test (same shape as the writer's real-run scenario) and clip pre-fixed to force the theme gap.
- The full-tree failure depends on the fixture method failing because clip is pre-fixed; on untouched clean HEAD the first gap is `repo.clip` with empty callers. I did not run a full-suite self-develop on an untouched clean copy because that would rerun the long CLI suite.
- No interactive TUI session; callers are checked in `format_self_develop` and `render_task_report` output.
- Prune edge cases and 300/2,000-file trees are synthetic POSIX fixtures; no Windows tests.
- I ran my gate with no parallel probes; I cannot prove the writer's environment had no parallel probes, only compare reported times.
- Network/secret check is static imports and added-line tokens, not a socket-blocked end-to-end run of every changed module.

## 8. What I need from you

Nothing. If the writer fixes the four defects above, send the next commit for the next round.

## Evidence files

- Gate: `gate_r95.json`, `gate_r95.log`, `round95_gate_summary.py`
- R95 attacks and full-tree runs: `round95_attacks.py`, `round95_attacks.json`
- New tests on old/new heads: `round95_new_tests.py`, `round95_new_tests.json`
- Cap regression C0-C5: `round95_cap_regression.py`, `round95_cap_regression.json`
- Round 89 probes: `round95_probes_r89.py`, `round95_probes_r89.json`
- Round 89/90/91 probes: `round95_probes_r91.py`, `round95_probes_r91.json`
- Call-count attacks: `round95_count_attack.py`, `round95_count_attack.json`
