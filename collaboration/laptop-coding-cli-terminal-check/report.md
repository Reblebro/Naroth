# Round 94 independent check

Checked head: `f5d8113fcc18ce6e8432b11f835683e3c948976f` (parent `aa47d547ab7952e49610046f62f339124cf4871f`).
Checked on branch `work/accuracy-auditor` in a detached R94 worktree at `/tmp/naroth-cli-head-r94-24405f95`.
No edit was made to `work/laptop-coding-cli`. No push, merge, or deploy was done.

## Verdict

**ONE MORE ROUND**

Reason: two new defects.

1. **Cache leak after delete or rename.** Old entries for deleted or renamed test paths stay in `_SCAN_CACHE` forever. The entry cap is gone, so the cache grows without bound with path churn (22 entries with 1 live test file after 20 renames; 2 stale entries with 0 live test files after a delete). `symbol_graph.py:207-232`; only same-path entries are pruned on insert at `:223-225`.
2. **Default graph build drops the full call sites.** R94 uses `strict, _full = cached` at `symbol_graph.py:226` and `sites.extend(strict)` at `:231`. The full sites are still computed at `:176-182` but thrown away. `who_calls` now misses nested-`def`, `lambda`, reference, and embedded-string callers. Graph edges no longer equal fresh `gap_discovery.test_call_sites` data, and the docstring at `symbol_graph.py:13-17` still claims the cache stores "full call sites with nested scopes, references and embedded Python strings". R93 returned all five callers on the same fixture.

Claims 1, 3, 4 and 5 are proven. Claim 2 is proven for 300/2,000-file warm zero-parse and same-path pruning, but not for unbounded growth or delete/rename entries.

## 1. Own gate

Command:

```text
cd /tmp/naroth-cli-head-r94-24405f95/naroth-cli && PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py --expect-commit f5d8113fcc18ce6e8432b11f835683e3c948976f
```

Real output:

```text
NAROTH CLI REGRESSION GATE
commit: f5d8113fcc18ce6e8432b11f835683e3c948976f
PASS full-cli-tests: 561 tests in 766.230s; limit 1800s
PASS self-test: NAROTH SELF-TEST PASSED
PASS audit-55: pass=0 fixed=55 error=0
PASS real-probe-36: fixed=36 abstain=0 fail=0
PASS generalization-probe-30: fixed=13 abstain=17 fail=0
PASS body-grammar-probe-3: fixed=3 abstain=0 fail=0
PASS conditional-body-probe-3: fixed=3 abstain=0 fail=0
PASS elif-chain-probe-3: fixed=3 abstain=0 fail=0
PASS condition-boundary-probe-6: fixed=3 abstain=3 fail=0
PASS for-loop-probe-4: fixed=3 abstain=1 fail=0
PASS single-if-guard-probe-4: fixed=3 abstain=1 fail=0
PASS while-loop-probe-4: fixed=3 abstain=1 fail=0
PASS equality-neighbor-probe-5: fixed=5 abstain=0 fail=0
PASS real-function-probe-4: fixed=4 abstain=0 fail=0
PASS real-function-families-probe-11: fixed=7 abstain=4 fail=0
PASS real-function-families-batch12-probe-8: fixed=8 abstain=0 fail=0
PASS real-function-families-batch13-probe-6: fixed=1 abstain=5 fail=0
PASS real-function-families-batch14-probe-5: fixed=5 abstain=0 fail=0
PASS real-function-families-batch15-probe-6: fixed=6 abstain=0 fail=0
PASS real-function-families-batch16-probe-6: fixed=6 abstain=0 fail=0
PASS real-function-families-batch17-probe-6: fixed=6 abstain=0 fail=0
PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True
PASS real-repo-unchanged: HEAD f5d8113fcc18ce6e8432b11f835683e3c948976f (target f5d8113fcc18ce6e8432b11f835683e3c948976f), status and diff unchanged
OVERALL: PASS
exit code: 0
```

- Checks: 23/23 PASS. Exit 0. Wrapper exit 0.
- Printed CLI test time: **766.230 s** (limit 1800 s), 561 tests.
- Real wall time: **2217 s** (36 min 57 s): start epoch 1798046838, end epoch 1798049055. The gate log did not print `START`/`END`, so times come from `/tmp/r94-gate-24405f95.meta`; wrapper exit came from `/tmp/r94-gate-24405f95.exit`.
- My gate ran while cap, attack and probe scripts ran in parallel during part of the gate, so 766.230 s is not a clean solo time.
- Evidence: `gate_r94.json`, `gate_r94.log`, `gate_r94_summary.py`.

## 2. Claim 1: cache key includes `tuple(sorted(local_modules))` - PROVEN

Command:

```text
cd /workspace/chats/24405f955b5fb00969b70bc2/collaboration/laptop-coding-cli-terminal-check && PYTHONDONTWRITEBYTECODE=1 python3 -B round94_attacks.py
```

Real output (final line):

```text
ALL_CHECKS_PASS False FAILED ['B4-DELETE-RENAME-LEAK', 'B5-DEFAULT-BUILD-EDGES-MATCH-PROBE-DATA']
```

Checks: 26 total, 24 PASS, 2 FAIL. Evidence: `round94_attacks.json`.

- **A1 new local module: PASS.** Before adding `naroth_cli/newmod.py`: pairs `[('alpha','one')]`, fresh probe `[('alpha','one')]`, parse calls `['test_x.py']`. After adding it: pairs `[('alpha','one'),('newmod','f')]`, fresh probe equal, parse calls `['test_x.py']`, `who_calls('newmod','f') == ['tests.test_x.T.test_x']`. Warm build after: 0 parse calls. One cache entry, key module tuple `('alpha','newmod')`.
- **A2 unrelated edit: PASS.** Edit `README.md` and the body of `naroth_cli/alpha.py` (mtime changed `1798047960956286294 -> 1798047960960395652`). Build parse calls `[]`; pairs unchanged; `who_calls('alpha','one')` unchanged.
- **A3 local module rename and delete: PASS.** Rename `beta.py -> gamma.py`: parse calls `['test_x.py']`, pairs drop `('beta','f')`, fresh probe agrees. Delete `gamma.py`: parse calls `['test_x.py']`, pairs match fresh probe. One cache entry after each.
- **A4 one-file edit: PASS.** Two test files; same-size edit of `test_b.py` parses only `['test_b.py']`, pairs update to `[('alpha','one')]`, fresh probe agrees; cache has 2 entries for 2 paths, so the old key for `test_b.py` was pruned on insert.
- **A5 key shape: PASS.** Key is `(resolved path, mtime_ns, size, ('alpha','newmod'))`; no mismatches.

## 3. Claim 2: cap gone, 300/2,000 warm zero-parse, bounded cache - NOT PROVEN (partly proven)

- **B1 300 files: PASS.** Cold: 300 parse calls in 0.170 s, 300 cache entries. Warm unchanged build: **0 parse calls** in 0.016 s, 300 entries. Pairs `[('alpha','one')]` equal fresh probe; 300 edges.
- **B2 2,000 files: PASS.** Cold: 2,000 parse calls in 1.764 s, 2,000 cache entries. Warm unchanged build: **0 parse calls** in 0.132 s, 2,000 entries. Pairs equal cold; 2,000 edges.
- **B3 static-repo cache stays bounded: PASS.** Fresh cold 300 parses; five edits of one test file each parse only `['test_m0000.py']`; cache stays 300 entries. Adding a local module reparses 300 files once and leaves 300 entries, all with the new module tuple.
- **B4 delete/rename leak: FAIL (new defect).** Real output:

  ```text
  cold cache=1; after rename cache=2; after delete cache=2 with live test files=0 and stale names=['test_a.py', 'test_b.py']; 20 rename cycles with 1 live file leave cache entries after each cycle=[3, 4, 5, ..., 22]; live files at end=['test_r020.py']
  ```

  Results stay correct: after delete pairs `[]` and parse calls `[]`; after rename pairs `[('alpha','one')]` and parse calls `['test_b.py']`. This is a cache leak and stale entries, not a stale result.
  - Cause: `_SCAN_CACHE` is module-global (`symbol_graph.py:36-39`); `_cached_gap_data` loops only current test files (`:207`) and prunes only old keys for the same resolved path on insert (`:223-225`). Entries for paths that are deleted or renamed are never removed. R94 removed the 256-entry cap, so nothing bounds this growth.
  - Smallest fix: in `_cached_gap_data`, record the current resolved paths and remove `_SCAN_CACHE` entries under this tree whose path is not in that set after the loop (or keep a per-tree dict and replace/prune it each scan). Also decide if a process that scans several trees needs eviction across trees; the module cache is never cleared between trees.
- **B5 default build drops full call sites: FAIL (new defect, regression from R93).** Same fixture as R93: one test method with direct `alpha.one()`, one with nested `def` call, one with `lambda`, one with `alpha.one` reference, one with embedded string `from naroth_cli import alpha\nalpha.one()`. Real output:

  ```text
  graph edges=[('alpha', 'one', 'tests.test_a.T.test_plain')]
  probe edges=[('alpha', 'one', 'tests.test_a.T.test_lambda'), ('alpha', 'one', 'tests.test_a.T.test_nested'), ('alpha', 'one', 'tests.test_a.T.test_plain'), ('alpha', 'one', 'tests.test_a.T.test_ref'), ('alpha', 'one', 'tests.test_a.T.test_string')]
  graph callers=['tests.test_a.T.test_plain']
  probe callers=['tests.test_a.T.test_lambda', 'tests.test_a.T.test_nested', 'tests.test_a.T.test_plain', 'tests.test_a.T.test_ref', 'tests.test_a.T.test_string']
  R93 same fixture edges/callers: all five, equal to probe data
  ```

  - Cause: `symbol_graph.py:226` `strict, _full = cached` and `:231` `sites.extend(strict)`; `_scan_test_file` still computes `full` at `:176-182` and throws it away. Docstring at `:13-17` still claims "full call sites with nested scopes, references and embedded Python strings".
  - Smallest fix: restore R93 behavior: `strict, full = cached` and `sites.extend(full)`. If strict-only is intended for the call-count gate, then update the docstring and the R92/R93 "reads probe data" claim, add a test, and state that nested/lambda/reference/string callers are no longer returned by `who_calls`.

## 4. Claim 3: test-name rule in `skills.is_test_file()` - PROVEN

- **D1 tester-like names: PASS.** `tester.py`, `testimonial.py`, `testing_utils.py`, `testament.py`, `pkg/tester.py`: `is_test_file=False`; `changed_source_files` returns the path; `skills_for_report` returns one `source-change:<path>` with language `python`; `SkillLibrary.record` stores one skill.
- **D2 Round 93 test paths and old forms: PASS.** 24 paths tested: `test.py`, `tests.py`, `pkg/tests.py`, `foo_tests.py`, `TestFoo.py`, `pkg/testing.py`, `pkg/testdata/x.py` plus old forms (`tests/test_x.py`, `test_calc.py`, `pkg/tests/helper.py`, `src/component.test.js`, `spec/thing.spec.ts`, `web/app_test.py`, `conftest.py`, `tests/__init__.py`, `foo_test.py`, `src/foo_spec.py`, `test/x.py`, `spec/x.py`, `__tests__/x.js`, `specs/x.py`, `testing/x.py`, `testdata/x.py`, `test_data/x.py`). `failures=[]`: all are `is_test_file=True`, `changed_source_files=[]`, no skills in every API, no library record.
- **D3 own shapes: PASS with observations.**
  - `conftest.py`: `is_test_file=True`, no skill.
  - `test_helpers.py`: `True`, no skill.
  - `spec/foo_spec.rb` and `foo_spec.rb`: `True`, no skill.
  - `testdata/x.py`, `pkg/testdata/x.py`, `testdata/helper.js`: `True`, no skill (directory `testdata`).
  - `tests_common.py`: `is_test_file=False`; records `source-change:tests_common.py`. Observation: this is consistent with the narrowed rule (`test_` prefix, exact test names, `TestCamel`, `_test/_spec`), but a root `tests_common.py` test helper gets a skill. If `tests_*` helpers must be rejected, add that prefix; it is not in the stated required list.
  - `test` with no extension: `is_test_file=False`, `is_source=False`, `changed_source_files=[]`, no skill recorded (same as R93: it is not a source suffix).
- **D4 real source paths: PASS.** `calc.py` (python), `pkg/calc.py` (python), `app.js` (javascript), `src/util.ts` (typescript) each give exactly one `source-change:<path>` skill. Mixed report keeps only real sources (including `tester.py`).
- **D5 rename, move, delete: PASS.** Rename `pkg/old.py -> pkg/new.py` changes `['pkg/new.py','pkg/old.py']` and records both; move to `src/moved.py` records both; delete records `pkg/old.py`; test-only edit records no skill.

## 5. Claim 4: product wiring in `selfdev.py` - PROVEN (with planning scope note)

Real-run probe, not a mock: `round94_attacks.py` ran `selfdev.self_develop(naroth_dir=base, home=home, level="Smart")` on a temp copy of the repo with the theme `_fg` regression and `test_theme_fg.py`, with `sys.setprofile` tracing product functions. No mock replaced `symbol_graph.build`.

- **E1 one build per run: PASS.** First run: `symbol_graph.build` calls = **1**, caller `self_develop`; build args `called_pairs_none=False`, `call_sites_none=False`, `called_pairs_len=1`, `call_sites_len=1`, pairs `[('theme','_fg')]`. `symbol_graph.gap_data` calls = 1 from `_inspect_code`, `parsed_test_none=False` (`tests/test_naroth_cli.py`); `gap_discovery.called_functions` calls = 0; `test_call_sites` calls = 0. `_scan_test_file` ran twice: `test_naroth_cli.py` with `parsed_tree=True` (no parse), `test_theme_fg.py` with `parsed_tree=False`; `ast.parse` under `_scan_test_file` was exactly `['test_theme_fg.py']`. Second run also had build calls = 1.
- **E1 cached gap data: PASS.** The graph is built from the run's `gap_data` result (explicit `called_pairs` and `call_sites`), not from a second probe call. `_scan_test_file` and `_inspect_code` parsed only what the cached scan needed.
- **E1 who_calls in gap discovery and attempt path: PASS, with scope note.** Trace saw 407 `SymbolGraph.who_calls` calls: 406 from `_gap_with_callers` (gap discovery) and 1 from `_attempt_known_gap`. `('theme','_fg')` returned `['tests.test_theme_fg.T.test_fg']` in both. Result `callers == ['tests.test_theme_fg.T.test_fg']`; `call_count_detail == "_fg is called by tests.test_theme_fg.T.test_fg and the test passes with 2 counted calls"`. The caller list is not passed into `core.run_task` or `native_planner`; if "used in planning" means the repair plan itself, that part is not shown. If it means the attempt/call-count gate (`_attempt_known_gap` at `selfdev.py:1774-1777` and `_call_count_gate` at `:1601-1640`), it is proven.
- **E1 skill recorded: PASS.** Result: `status=passed_unverified`, `gap=theme-fg-operator-regression`, `strategy=example-repair`, `real_pass=True`, `gap_closed=True`, `applied=True`, `changed_files=['naroth/naroth_cli/theme.py']`, `probe_detail='theme._fg uses a valid combination'`, `recorded_skills == skills == [source-change:naroth/naroth_cli/theme.py]`. Library path under temp home `Naroth/skills/09ea3a826d19eba3.json`; file mode `0o600`, directory mode `0o700`; reloaded `SkillLibrary` returns the same skill. Rendered `format_self_develop` shows the skill and `2 counted calls`.
- **E1B next-run read-back: PASS.** Second run after removing `tests/test_naroth_cli.py` to force `no_gap`: `status=no_gap`, `recorded_skills=[]`, `skills == library_after == [source-change:naroth/naroth_cli/theme.py]`, rendered `recorded: none`, build calls = 1.
- **E2 skill gate: PASS.** `_record_run_skills` records `naroth/naroth_cli/theme.py` only for source + test + README on an applied run; returns `[]` for test-only, non-source, `not_applied` and `not_requested`; `tester.py` + test records `tester.py`.
- **4-step cap unchanged: PASS.** `round94_cap_regression.py`: `ALL_CHECKS_PASS True FAILED []` (6/6). `native_planner.py` is byte-identical to R93 (`sha256 e9aa466c01f301d7c083779be5a1218b94c9d2da6cb5b144aa722e211ae3a1b8`). C1 batch14 Smart: steps 3, cap 4, plan row `step cap=4`, rendered `steps: 3` / `step cap: 4`; C2 12-run retry matrix steps <= cap; C3 Smart/MAX retry fixture `planner_failed`, steps 4, attempts 2, no `steps: 21` / `attempts: 6`; C4 3-step plan stays 3 under budgets 4/8/80 and core Smart; C5 helper/sub-plan/fallback stay <= 4. Real run report: `step_cap=4`, `steps=1`, `attempts=1`, `step_budget=80`.
- **Untested-function gate unchanged: PASS.** `gap_discovery.py` SHA-256 `5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5`, byte-identical to R93. R89 probes 34/34 PASS, R91 probes 23/23 PASS, count attack 30/30 PASS. The real run records the probe result and the counted-call result and closes the gap only when both pass (`gap_closed = not still_open and not call_count_open`, `selfdev.py:1836`).

## 6. Claim 5: new tests and honesty - PROVEN

- **F1 changed files and parent: PASS.** HEAD `f5d8113f...`, parent `aa47d547...`; diff `aa47d547..f5d8113` name-status exactly 7 files: `M collaboration/laptop-coding-cli.md`, `M naroth/naroth_cli/selfdev.py`, `M naroth/naroth_cli/skills.py`, `M naroth/naroth_cli/symbol_graph.py`, `M naroth/tests/cli_phase2_round93_tests.py`, `A naroth/tests/cli_phase2_round94_tests.py`, `M naroth/tests/test_naroth_cli.py`.
- **F2 `test_naroth_cli.py`: PASS.** Size 1,048,556 B; cap 1,048,576 B; margin **20 B**. 526 AST functions old and new; missing `[]`, added `[]`, altered `[]`. Only `-EXPECTED_CLI_TEST_COUNT = 556` -> `+EXPECTED_CLI_TEST_COUNT = 561` (1 added / 1 removed line). New value 561.
- **F3 Round 93 test file: PASS.** Missing `[]`, added `[]`, altered `[]`. `R93Mixin` bases `['R94Mixin']`; diff adds `from tests.cli_phase2_round94_tests import R94Mixin` and changes `-class R93Mixin:` to `+class R93Mixin(R94Mixin):`.
- **F4 other test files: PASS.** Test diff is exactly the three disclosed files; `cli_phase2_round92_tests.py` bytes equal to R93. `cli_phase2_round94_tests.py` has exactly 5 `test_round94_*` methods in `R94Mixin`, no skips.
- **F5 loader and inheritance: PASS.** Old loader 556 IDs; new loader **561 IDs**, all unique; `EXPECTED_CLI_TEST_COUNT=561` equals loader count. Added IDs exactly 5, all `test_round94_*`; removed `[]`. `R93Mixin` bases `['R94Mixin']`, `R92Mixin` bases `['R93Mixin']`; `R94Mixin`, `R93Mixin`, `R92Mixin` are in `NarothCliTests.__mro__`; loaded R94 methods 5, R93 8, R92 12; no loader error.
- **F6 `gap_discovery.py`: PASS.** SHA-256 equals the required `5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5`, bytes equal R93, diff from parent empty.
- **F7 stdlib only, no network/Ollama: PASS.** Changed product modules import only stdlib and local modules (`selfdev`: hashlib added; `skills`, `symbol_graph`: stdlib + relative). Added lines have no network/Ollama/secret tokens. Socket-blocked `symbol_graph.build`, `skills.skills_for_report` and `selfdev._record_run_skills` run without error.
- **F8 target worktree: PASS.** Clean at `f5d8113fcc18ce6e8432b11f835683e3c948976f`, parent `aa47d547...`.
- **No old test body was weakened.** All 526 old `test_naroth_cli.py` function bodies are AST-identical to R93; all 8 Round 93 test bodies are identical; Round 92 file is byte-identical.

## 7. Regression set

- R89 probe shapes at R94: **34/34 PASS** (`round94_probes_r89.json`, head matches).
- R89/90/91 dead-shape and count probes at R94: **23/23 PASS** (`round94_probes_r91.json`, head matches). R90 trace-specific probes still do not apply because that mechanism is absent.
- Round 91 call-count attacks at R94: **30/30 PASS** (`round94_count_attack.json`), no false close.
- Round 93 cap set re-run at R94: **6/6 PASS** (`round94_cap_regression.json`, C0-C5).
- R94 attacks and honesty: 26 checks, 24 PASS, 2 FAIL (`B4`, `B5`).

## 8. Known honest-open items (not counted as defects)

The writer's disclosed limits match the code and results; no code claims more than this:

- Status is `passed_unverified`, error `Tests reported success, but this run is not verified.`; no verified receipt.
- The proof copy uses an added targeted test (`test_theme_fg.py`) and a pre-applied clip edit, not the full clean repo.
- The read-back run removed `tests/test_naroth_cli.py` to force `no_gap`; it is not a full clean-repo run.
- TUI proof is `format_self_develop` renderer output on a real report, not an interactive session.

## 9. What I could not verify

- No full clean-repo `self_develop` end-to-end run; the real run used the temp copy fixture above. The result proves wiring for that fixture, not a full repo run.
- No interactive terminal/TUI session; only renderer output.
- Gate timing is under parallel probe load for part of the run, not a solo measurement; log had no `START`/`END`/`EXIT` lines, so wall time and wrapper exit come from wrapper files.
- No real repository with 2,000 test files; 300 and 2,000 are synthetic tiny fixtures. 2,000-file cold build was 1.764 s, warm 0.132 s on this VM.
- No Windows run; POSIX paths only.
- Absolute "zero network calls" is not provable; verification is static imports/diff plus a socket-blocked run.
- The delete/rename leak and the full-call-site drop are measured with synthetic fixtures; the same code paths are used by the real `self_develop` run.

## 10. What I need from you

Nothing. If the writer fixes the two defects above, send the next commit for the next round.

## Evidence files

- Gate: `gate_r94.json`, `gate_r94.log`, `gate_r94_summary.py`
- R94 attacks, real run and honesty: `round94_attacks.py`, `round94_attacks.json`
- Cap regression C0-C5: `round94_cap_regression.py`, `round94_cap_regression.json`
- Round 89 probes: `round94_probes_r89.py`, `round94_probes_r89.json`
- Round 89/90/91 probes: `round94_probes_r91.py`, `round94_probes_r91.json`
- Call-count attacks: `round94_count_attack.py`, `round94_count_attack.json`
