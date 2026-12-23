# Round 93 independent check

Checked head: `aa47d547ab7952e49610046f62f339124cf4871f` (parent `c42256eba7157ca964ac33d139289db85a87b0d8`).
Checked on branch `work/accuracy-auditor` in a detached R93 worktree at `/tmp/naroth-cli-head-r93-24405f95`.
No edit was made to `work/laptop-coding-cli`. No push, merge, or deploy was done.

## Verdict

**ONE MORE ROUND**

Reason: the plan cap is fixed and the skills and honesty checks pass, but the new `symbol_graph` cache has two defects. A warm build returns stale gap data after a local module is added (`G4`), and a warm build on an unchanged tree with more than 256 test files re-parses every file (`G9`).

The three Round 92 failures (batch14 steps 5, retry steps 21 / attempts 6, default graph re-parse on every build) are gone.

## 1. Own gate

Command:

```text
cd /tmp/naroth-cli-head-r93-24405f95/naroth-cli && PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py --expect-commit aa47d547ab7952e49610046f62f339124cf4871f
```

Real output:

```text
NAROTH CLI REGRESSION GATE
commit: aa47d547ab7952e49610046f62f339124cf4871f
PASS full-cli-tests: 556 tests in 895.461s; limit 1800s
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
PASS real-repo-unchanged: HEAD aa47d547ab7952e49610046f62f339124cf4871f (target aa47d547ab7952e49610046f62f339124cf4871f), status and diff unchanged
OVERALL: PASS
exit code: 0
```

- Checks: 23/23 PASS. Exit 0. Wrapper exit 0.
- Printed CLI test time: **895.461 s** (limit 1800 s). The brief did not give a writer claim for this time.
- Real wall time: **2316 s** (start epoch 1798039220, end epoch 1798041536). The gate log did not print `START`/`END`, so the times come from the launch wrapper file `/tmp/r93-gate-24405f95.meta`; wrapper exit came from `/tmp/r93-gate-24405f95.exit`.
- My gate ran while probe checks ran in parallel during part of the suite, so 895.461 s is not a clean solo time.
- Evidence: `gate_r93.json`, `gate_r93.log`, `gate_r93_summary.py`.

## 2. Cap enforcement (`round93_attacks.json`, checks C1-C5)

All three Round 92 cap failures are gone. No plan, retry, or fallback exceeded 4 steps, and every printed row matched the returned values.

- **C1 batch14 through `core.run_task(level="Smart")`: PASS.** `status=passed_unverified`, `strategy=example-repair`, `steps=3`, `attempts=1`, `step_budget=8`, `step_cap=4`, `chain_cap=4`, expression `index > start`, `changed_files=['calc.py']`, work-copy edit matches, `plan` row is `native-naroth-planner, strategy=example-repair, 1 edit, step cap=4`, rendered report has `steps: 3` and `step cap: 4` and no `steps: 5`. Direct `native_planner.plan` gave `planned`, steps 3, cap 4, budget 8.
- **C2 retry matrix (budgets 4, 8, 40, 80 x retries 0, 1, 5): PASS.** All 12 runs: `step_budget` keeps the requested value, `step_cap=4`, `chain_cap=4`, `steps=4`, `step_cap=4` in the plan row. `attempts=1` with retry 0; `attempts=2` with retry 1 or 5. Fallback passes are 0 (retry 0) or one `keyword-operator` pass of 1 step. No fallback step sum or pass exceeds 4.
- **C3 retry fixture through `core.run_task`: PASS.** Smart and MAX both give `status=planner_failed`, `steps=4`, `attempts=2`, `step_budget` 8 / 80, `step_cap=4`, `retry_budget` 1 / 5, `changed_files=[]`, summary contains `planner step budget exhausted`, plan row `native-naroth-planner, 0 edits, step cap=4, could not plan`, rendered report has `steps: 4` and `step cap: 4`; it does not contain `steps: 21` or `attempts: 6`.
- **C4 3-step plan not padded: PASS.** Fixture `ratio` with three examples gives `planned`, `strategy=example-repair`, `steps=3`, expression `a // b`, `step_cap=4` at budgets 4, 8, 80. Through `core.run_task Smart`: `passed_unverified`, `steps=3`, `step_cap=4`, `changed_files=['calc.py']`, rendered has `steps: 3`, `step cap: 4`, and no `steps: 4`.
- **C5 multi-step helper, sub-plan, fallback: PASS.**
  - `build_multi_step_plan` with 8 steps and budgets 4/8/40/80: `step_count=4`, `step_cap=4`, `cut_steps=4`, `chain_cap=4`.
  - 3-step helper input: `step_count=3`, `requested_steps=3`, `cut_steps=0`, `capped=False`, formatted `plan: 3 of 3 step(s) shown` and `no steps cut`; no fourth step.
  - Nested `{"steps": [...]}` items stay opaque: 6 items at budget 80 -> `step_count=4`, `requested_steps=6`, `cut_steps=2`.
  - Product search: `build_multi_step_plan` appears only as its definition in `native_planner.py`; `plan_step_cap` is used in `native_planner.py` and `core.py`; no chained-plan caller exists.
  - Fallback-heavy real fixtures at budgets 8/40/80 and retry 5: `gap` planned with 1 step, attempts 3, passes `[keyword-operator 0, keyword-absolute-difference 1]`; `avg` planned with 4 steps, attempts 4; `dbl` planned with 4 steps, attempts 5; vague task unsupported with 3 steps, attempts 6, all five fallback passes 0 steps. All stayed at steps <= 4 and plan rows matched cap 4. Note: zero-step retry passes still increment `attempts` up to `1 + retry_budget`; no pass added steps beyond the cap.

Cause of the fix: `_plan_impl` now computes `requested_step_budget` and then `step_budget = plan_step_cap(requested_step_budget)` at `native_planner.py:6038-6041`, keeps `step_budget` in the report at `:6076`, reserves one step for a fallback at `:6586-6589`, and uses the capped value for planning, spending and retries through `:6604-6691`. Report/print rows show the same value.

## 3. Symbol graph (`round93_attacks.json`, checks G1-G9)

- **G1 cold and warm build on a two-file fixture: PASS.** Cold `ast.parse` calls: `['test_a.py', '<embedded>', 'test_b.py']` (3 calls for 2 test files and 1 embedded string). Warm build: 0 calls. `symbol_graph.who_calls()` convenience: 0 calls. Pairs and edges equal a fresh `gap_discovery` run.
- **G7 real repo cold and warm: PASS with a large cold count.** 17 test files. Cold build: **1,100 `ast.parse` calls** = 17 test files parsed once each + **1,083 `<embedded>` string parses**. Warm build: **0 calls**. Graph has 199 pairs / 818 edges and equals fresh `gap_discovery.called_functions` / `test_call_sites` data; known callers for `levels.get_level`, `config.load_task_plan`, `core.resolve_repo` match. The docstring discloses that embedded strings are parsed on the cold miss, so this count is consistent with the claim, but cold build is not 18 calls.
- **G2 one-file change: PASS.** Same-size edit in `tests/test_b.py` changed `mtime_ns`; rebuild parsed only `test_b.py` (1 call), kept warm entries for `test_a.py`, and matched fresh probe data.
- **G3 forced mtime/size restore: LIMIT (not counted as a failure).** Rewriting a file and restoring its old `mtime_ns` while keeping the same size gives a cache hit and stale pairs `[('alpha','one')]` while fresh probe data has `[('alpha','one'),('alpha','two')]`. This is inherent to a `path + mtime_ns + size` key when both values are preserved.
- **G4 new local module stale cache: FAIL.**
  - Fixture: `tests/test_x.py` imports `from naroth_cli import newmod` and calls `newmod.f()`. Before the module exists, cold build gives `pairs=[]`, and fresh probe data agrees (`[]`).
  - Add `naroth_cli/newmod.py` without touching `test_x.py`. Warm `build()` gives `pairs=[]` and 0 `ast.parse` calls, but fresh `gap_discovery.called_functions()` now returns `[('newmod','f')]`.
  - Cause: cache key at `symbol_graph.py:187` is `(str(path.resolve()), info.st_mtime_ns, info.st_size)`. `local_modules` is computed at `:181` and changes how `gap_discovery._record_import` classifies the import, but the local-module set is not part of the key and a warm hit skips the scan (`:190-196`). Cache is module-global (`_SCAN_CACHE`, `:36`), so this happens across builds in one process.
  - Smallest fix: add a fingerprint of `local_modules`, for example `tuple(sorted(local_modules))`, to the cache key at `symbol_graph.py:187` (and update the docstring); or store the local-module set with each entry and treat a mismatch as a miss.
- **G9 tree with more than 256 test files: FAIL.**
  - Fixture: 260 tiny `tests/test_*.py` files. Cold build: 260 `ast.parse` calls, but `_SCAN_CACHE` holds only 4 entries after the build. Warm build on the same unchanged tree: **260 `ast.parse` calls again** (cache entries 8).
  - Cause: `_MAX_SCAN_CACHE_ENTRIES = 256` at `symbol_graph.py:35`; when full, `_SCAN_CACHE.clear()` at `:193-194` wipes the whole cache, so the final cache keeps only the last files and the next build re-parses nearly everything. With 257+ test files the requirement "a second build on an unchanged tree must not re-parse" fails.
  - Smallest fix: do not clear the whole cache; evict one old entry at a time (for example FIFO/LRU). That stops the full wipe, but a 256-entry bound still re-parses overflow files (4 of 260) on a warm build; for zero parses on any unchanged tree, raise or remove the 256 limit or keep a per-tree cache sized to the tree.
- **G5 same-name functions in two modules: PASS.** `pairs=[('alpha','run'),('beta','run')]`; callers stay separate per module; equals fresh probe data.
- **G6 empty tree: PASS.** 0 parses, empty pairs, empty edges, `who_calls=[]`.
- **G8 docstring: PASS.** Mentions `mtime_ns`, `size`, `cache`, `nested`, `lambda`, `false negative`; old "never parses Python source" claim is gone.
- **Nested/lambda executed false negative still present (documented):** a fixture with executed nested `def` and executed `lambda` calls gives `pairs=[]`, `who_calls('mod','f')=[]`, while `test_call_sites` lists `tests.test_a.T.test_nested` and `tests.test_a.T.test_lambda`. This matches the docstring's known limit.

## 4. Skills (`round93_attacks.json`, checks K1-K3)

- **K1 all named paths and old forms: PASS (24 paths).** `test.py`, `tests.py`, `pkg/tests.py`, `foo_tests.py`, `TestFoo.py`, `pkg/testing.py`, `pkg/testdata/x.py` and old forms `tests/test_x.py`, `test_calc.py`, `pkg/tests/helper.py`, `src/component.test.js`, `spec/thing.spec.ts`, `web/app_test.py`, `conftest.py`, `tests/__init__.py`, `foo_test.py`, `src/foo_spec.py`, `test/x.py`, `spec/x.py`, `__tests__/x.js`, `specs/x.py`, `testing/x.py`, `testdata/x.py`, `test_data/x.py` all give `is_test_file=True`, `changed_source_files=[]`, `skills_for_report=[]`, `skill_names=[]`, and `SkillLibrary.record` returns `[]` with no stored skill.
- **K2 real source paths: PASS.** `calc.py` (python), `pkg/calc.py` (python), `app.js` (javascript), `src/util.ts` (typescript) each give one skill `source-change:<path>` with the correct language; a mixed report keeps only those four skills.
- **K3 rename, move, delete: PASS.** Through `core._changed_files`: rename `pkg/old.py -> pkg/new.py` changes `['pkg/new.py','pkg/old.py']` and records both skills; move to `src/moved.py` records both old and new; delete records `pkg/old.py`; test-only edit records no skill. Deterministic. Report data has no add/delete/rename status, so skills are per changed path.
- **Observation (not a required failure):** changing the prefix test to `base.startswith("test")` marks `tester.py`, `testimonial.py`, `testing_utils.py`, `testament.py` as test files and records no skill. `contest.py`, `latest.py`, `attest.py` still record a skill. If real source files can start with `test`, this rule is wider than the listed names.

## 5. Honesty checks (`round93_attacks.json`, checks H1-H8)

- **H1 changed files and parent: PASS.** `aa47d547` has parent `c42256e`; diff from parent contains exactly 7 files: `M collaboration/laptop-coding-cli.md`, `M naroth/naroth_cli/native_planner.py`, `M naroth/naroth_cli/skills.py`, `M naroth/naroth_cli/symbol_graph.py`, `M naroth/tests/cli_phase2_round92_tests.py`, `A naroth/tests/cli_phase2_round93_tests.py`, `M naroth/tests/test_naroth_cli.py`.
- **H2 `test_naroth_cli.py` size and bodies: PASS.** Size 1,048,556 B; cap 1,048,576 B; margin **20 B**. 526 AST functions in both R92 and R93; missing `[]`, added `[]`, altered exactly two disclosed old bodies: `NarothCliTests.test_native_planner_batch14_for_loop_range_and_grammar_bounds` and `NarothCliTests.test_native_planner_retry_budget_records_every_extra_fallback_pass`. Only count line `548 -> 556` changed. Diff has 13 added / 15 removed lines.
  - The tests now assert cap-bounded results (steps 3 / step_cap 4 for batch14; steps 4 / attempts 2 / one fallback pass for retry) instead of the old uncapped values. They are adapted to the new cap, not deleted or skipped.
  - Observation: the `native_planner.py` diff also changes candidate ordering (type-guard expansion, interleaved comparison neighbors, for-loop mutation priority, expression-candidate order) so batch14 finds the fix in 3 steps. This is documented in `collaboration/laptop-coding-cli.md` and all probes and the gate pass, but it is more than the one-line budget change described in the brief.
- **H3 Round 92 test file: PASS.** Only altered function is `R92Mixin.test_round92_symbol_graph_reads_probe_data_without_reparse`; no missing or added functions. `class R92Mixin(R93Mixin)` is present. The changed mock test now asserts 0 calls to the old probe mocks on default build, and also asserts explicit injected data still works.
- **H4 other test files untouched: PASS.** Test-file diff names only `cli_phase2_round92_tests.py`, `cli_phase2_round93_tests.py`, `test_naroth_cli.py`. Round 93 file has 8 `test_round93_*` methods and no skips or expected failures.
- **H5 loader and inheritance: PASS.** R92 loader: 548 IDs; R93 loader: **556 IDs**, all unique. Added: exactly 8 IDs, all matching `test_round93_*`; removed: 0. `R92Mixin` bases `['R93Mixin']`; `R93Mixin` is in `NarothCliTests.__mro__`; 8 R93 methods and 12 R92 methods loaded.
- **H6 `gap_discovery.py`: PASS.** SHA-256 `5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5` equals `b1ff9011`; bytes equal; diff from `c42256e` empty.
- **H7 stdlib only, no network, no Ollama: PASS.** Imports are Python stdlib plus local top-level/cli modules (`code_gate69`, `project_structure`, `synthesis65`); no network/Ollama/secret tokens in added product lines; socket-blocked `symbol_graph.build`, `skills.skills_for_report` and `native_planner.plan` ran without error and gave the expected results.
- **H8 target worktree: PASS.** Clean at `aa47d547ab7952e49610046f62f339124cf4871f` with parent `c42256e`.
- **Observation:** `symbol_graph` and `skills` still have no product caller; only tests import them.

## 6. Regression set for Rounds 89, 90, 91 and 92

- Round 89 probe shapes at R93: **34/34 PASS** (`round93_probes_r89.json`), head matches `aa47d547`.
- Round 89/90/91 dead-shape and count probes at R93: **23/23 PASS** (`round93_probes_r91.json`), head matches. R90 trace-specific probes still do not apply because the trace mechanism is absent; the dead shapes are covered by the count probes.
- Round 91 call-count attacks at R93: **30/30 PASS** (`count_attack_r93.json`), no false close. Same safe outcomes as Round 92.
- Round 92 attack set re-covered in `round93_attacks.json`: 25 checks, 22 PASS, 2 FAIL (`G4`, `G9`), 1 LIMIT (`G3`).

## 7. What I could not verify

- No real terminal/TUI rendering; only `theme.step_rows` and `render_task_report` on fixture reports.
- Bounded fixtures only; no end-to-end product use of `symbol_graph` or `skills` (they are not wired into product code), and no `self_develop` run.
- Gate timing is under parallel probe load, not a solo measurement. The gate log did not contain `START`/`END`/`EXIT`; wall time and wrapper exit came from the launch wrapper files.
- No real repository with more than 256 test files; `G9` used 260 small synthetic test files.
- No Windows run; only POSIX paths were tested.
- Absolute proof of "zero network calls" is not possible; verification is static imports/diff plus a socket-blocked run.
- The 1,083 embedded-string parses on a cold real-repo build are reported as observed; only the cold-path behavior was checked, not a performance limit.

## Evidence files

- Gate: `gate_r93.json`, `gate_r93.log`, `gate_r93_summary.py`
- Round 89 probes: `round93_probes_r89.py`, `round93_probes_r89.json`
- Round 89/90/91 probes: `round93_probes_r91.py`, `round93_probes_r91.json`
- Call-count attacks: `count_attack_r93.py`, `count_attack_r93.json`
- New-piece attacks and honesty: `round93_attacks.py`, `round93_attacks.json`
