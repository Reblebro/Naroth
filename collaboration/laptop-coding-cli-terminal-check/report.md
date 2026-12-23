# Round 92 independent check

Checked head: `c42256eba7157ca964ac33d139289db85a87b0d8` (parent `b1ff9011f317d91e71be107f2953cca82fcbea9d`).
Checked on branch `work/accuracy-auditor` in a detached R92 worktree at `/tmp/naroth-cli-head-r92-24405f95`.
No edit was made to `work/laptop-coding-cli`. No push, merge, or deploy was done.

## Verdict

**ONE MORE ROUND**

Reason: the real native planner ignores the 4-step cap and prints `step cap: 4` beside `steps: 5`, `steps: 8`, `steps: 21`, and `attempts: 6`; and the default `symbol_graph.build()` re-parses every test file (1,117 `ast.parse` calls on the real repo) despite the claim that it works without re-parsing source.

No false close appeared. `gap_discovery.py` is byte-identical to Round 91, the 548-test count is real, and no existing test body was weakened or deleted.

## 1. Own gate

Command:

```text
cd /tmp/naroth-cli-head-r92-24405f95/naroth-cli && PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py --expect-commit c42256eba7157ca964ac33d139289db85a87b0d8
```

Real output (tail):

```text
PASS full-cli-tests: 548 tests in 795.576s; limit 1800s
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
PASS real-repo-unchanged: HEAD c42256eba7157ca964ac33d139289db85a87b0d8 (target c42256eba7157ca964ac33d139289db85a87b0d8), status and diff unchanged
OVERALL: PASS
exit code: 0
EXIT 0
```

- Checks: 23/23 PASS. Exit 0. Wrapper exit 0.
- Printed CLI test time: **795.576 s** (limit 1800 s). Claimed: 711.072 s.
- Real wall time: **2044 s** (start epoch 1798025262, end epoch 1798027306). Claimed: 2086 s.
- My gate ran while other checks ran in parallel, so 795.576 s is my measured time under that load, not a clean solo time comparison.
- Evidence: `gate_r92.json`, `gate_r92.log`.

## 2. Regression set for Rounds 89, 90 and 91

All runs use R92 code at `c42256e`.

### Round 89 probe shapes: 34/34 PASS (`round92_probes_r89.json`)

- R1: test-class method `self.add_numbers(2, 3)` stays open.
- R2a-R2m: dead branches and code after return stay open; real calls stay open/close as before.
- R3a-R3d: uncalled nested def, nested lambda, nested async def, and nested def under `if True` stay open.
- R4/R4b: real calls close; R4c failing test on broken target stays open with error.
- R5a-R5m: import aliases, top-level re-export, `from ... import`, `self.mod`, class attribute alias close; shadowed names, local object, other module, module-level shadow and `self.mod` shadow stay open.

### Round 89/90/91 dead-shape and count probes: 23/23 PASS (`round92_probes_r91.json`)

- R89-AFTER-RETURN, AFTER-RAISE, AFTER-BREAK, R90-AFTER-CONTINUE: open.
- R89-SHORT-AND, SHORT-OR, R90-TERNARY, COMPREHENSION, SAME-LINE-DEAD-LIVE, SHORT-AND-SEMICOLON: open; wrappers saw 0 calls.
- R89-TOP-LEVEL-REASSIGN, SELF-MODULE-SHADOW, COMPARE-DEAD, OTHER-DEAD: open.
- R91-NEW-SHAPES-OPEN: uncalled nested def/lambda, same-named method on another receiver, string-only, reference-only: open.
- R91-REAL-CLOSE: closes with 1 counted call.
- R91-COUNT-FAIL-OPEN: open. R91-FAIL-NO-COUNT: failing test keeps open and does not reach count.
- R91-BUILTIN-OPEN, R91-MISSING-OPEN, R91-IMPORT-ERROR-OPEN, R91-WRAPPER-VISIBLE-OPEN: open.
- R91-TWO-FUNCTIONS-SAME-LINE: dead first open; live second closes with 1 counted call.

### Round 91 call-count attacks: 30/30 PASS (`count_attack_r92.json`)

No false close.

- A1a from-import after wrapper: CLOSED count 1. A1b/A1c reload and A1d alias bound before wrapper: OPEN count 0 (safe false opens).
- A2a joined thread and A2b finishing unjoined thread: CLOSED count 1. A2c immediate-return unjoined thread: 2/10 CLOSED, 8/10 OPEN this run; closed trials had a real call. A2d unjoined thread with broken target: CLOSED count 1; call happened and unittest did not see the thread error.
- A3a child inherited env: CLOSED count 1. A3b cleared env, A3c `-S`, A3d `-I`, A3e `-E`: OPEN count 0.
- A4 recursion: count 4. A5 decorated target: count 1.
- A6a/A6b static/staticmethod targets: OPEN. A7a/A7b/A7c wrapper-visible/introspection tests: OPEN. A7d wrapper cannot hide a plain test failure because the plain test runs first and the wrapper calls the real function without catching.
- A8a dead first open, live second closes; A8b two live functions on one line both count 1.
- A9a 8 threads x 50 = 400; A9b 4 processes x 25 = 100; A9c two concurrent probes both count 1 with distinct temp `sitecustomize` paths.
- A10 500 fast calls = 500.
- A11a temp `sitecustomize.py` exists during run and is removed after; no `/tmp/naroth-count-*` leftovers. A11b existing repo `sitecustomize.py`: temp one wins with inherited env, count 1. A11c test replaces `PYTHONPATH`: repo `sitecustomize.py` shadows temp one, count 0, gap stays open.

Round 90 trace-specific probes (T1-T13) no longer apply: the trace mechanism was removed in Round 91. `gap_discovery.py` at `b1ff9011` and `c42256e` contains `_run_unittest_count` and no `_run_unittest_trace` or `settrace`. The Round 90 dead-shape probes are included above in `round92_probes_r91.json`. The count probe remains the only closure path.

## 3. New-piece attacks (`round92_attacks.json`)

28 checks: 22 pass, 6 fail (listed below as findings).

### `symbol_graph`

- **Same function name in two modules: PASS.** `alpha.run` and `beta.run` stay separate:
  `pairs=[('alpha','run'),('beta','run')]`, callers `tests.test_a.T.test_a` and `tests.test_a.T.test_b`.
- **Nested def/lambda: conservative but incomplete.**
  - Unexecuted nested def/lambda: `test_call_sites` sees 1 site, `called_functions` is empty, graph drops the edge, `who_calls` is `[]`. No false caller.
  - Executed nested def/lambda: same result, `who_calls` is `[]` even though the test runs the nested call. The graph misses a real caller (false negative, not a false close). `called_functions` excludes nested scopes.
- **Commented-out caller: PASS.** Commented call gives no pair, no site, no edge, `who_calls=[]`.
- **Empty and stale data:** empty data gives an empty graph. Injected stale data is used as-is (`called_pairs={('mod','gone')}` returns caller `tests.test_old.T.test_old`); there is no freshness/version check. A fresh default build reads current probe data and gives `pairs=[]` for an empty test file.
- **Re-parse source: FAIL.** Default `symbol_graph.build()` calls `gap_discovery.called_functions()` and `test_call_sites()` (`symbol_graph.py:124-152`). Both call `_calls_in_test_file()` (`gap_discovery.py:1468`), which runs `ast.parse` on every `test_*.py`; embedded strings are parsed at `gap_discovery.py:1286`. Measured:
  - 2-test fixture: **4 `ast.parse` calls** (each file twice).
  - real R92 repo: **1,117 `ast.parse` calls across 18 test files**, producing 199 pairs / 818 edges.
  No re-parse happens only when both `called_pairs` and `call_sites` are injected. The claims in `symbol_graph.py:9-11` ("never parses Python source", "without re-parsing source") are false on the default path. Their test `test_round92_symbol_graph_reads_probe_data_without_reparse` mocks both probe functions, so it does not catch this.
- **Stdlib only: PASS.** `symbol_graph` imports only `__future__`, `collections`, local `gap_discovery`; `skills` imports `__future__`, `json`, `os`, `pathlib`, `stat`, `tempfile`; `gap_discovery` imports only stdlib. With `socket.socket` patched to raise, `build()` and `skills_for_report()` made no socket call.
- Real repo known-pair answers match (199 pairs, 818 edges).

### `skills`

- **Determinism: PASS.** Repeated runs, changed dict key order, reversed/duplicate `changed_files`, and fresh processes with `PYTHONHASHSEED` 0, 1, 42, random all gave identical sorted output. Library JSON bytes are identical across two paths; repeating a record does not rewrite the file. Record keys are exactly `id`, `name`, `kind`, `file`, `language`, `evidence`; no timestamps.
- **Standard test-only changes: PASS.** `tests/test_x.py`, `test_calc.py`, `pkg/tests/helper.py`, `src/component.test.js`, `spec/thing.spec.ts`, `web/app_test.py`, `conftest.py`, `tests/__init__.py` record nothing.
- **Test-only edge names: FAIL.** `test.py`, `tests.py`, `pkg/tests.py`, `foo_tests.py`, `TestFoo.py`, `pkg/testing.py`, `pkg/testdata/x.py` all record skills (for example `source-change:test.py`). `is_test_file()` (`skills.py:87-106`) checks `test_` prefix, `_test`/`_spec` suffix, `.test.`/`.spec.` middle, `conftest.py`, and test/spec directories, but not plain `test.py` or `tests.py`. `unittest discover` default pattern `test*.py` includes both.
- **Rename, delete, move: observed through `core._changed_files` (`--no-renames`).**
  - Rename `pkg/old.py` -> `pkg/new.py`: changed `['pkg/new.py','pkg/old.py']`; skills both old and new.
  - Delete `pkg/old.py`: changed `['pkg/old.py']`; skill for removed path.
  - Move `pkg/old.py` -> `src/moved.py`: changed `['pkg/old.py','src/moved.py']`; skills both.
  - Test-only `tests/test_x.py`: changed list has the test file; skills `[]`.
  - Deterministic. The skill record has no add/delete/rename status, so it records one `source-change` skill per changed path; if the intended rule is "only the new path" for rename/move or "no skill for a deleted path", the module does not do that.
- **Paths outside the repo: PASS for true escapes.** `../outside.py`, `/tmp/outside.py`, `pkg/../../outside.py`, backslash `..`, `//server/share/x.py`, NUL, overlong and `pkg//double.py` are rejected. `./pkg/a.py` -> `pkg/a.py`; backslash path -> `pkg/sub/a.py`; `pkg/./a.py` is rejected. `C:/outside.py` is accepted as a relative POSIX path `C:/outside.py`; `~/outside.py` is accepted as a relative path under the repo.

### Plan cap

- **`plan_step_cap`: PASS.** Positive ints: 1->1, 2->2, 3->3, 4->4, 5/8/40/80->4; `0`, `-1`, `None`, `True`, `2.5`, `"8"` -> 1.
- **Helper cap and 3-step plan: PASS.** `build_multi_step_plan` keeps `min(budget, 4)` for budgets 1,2,3,4,8,80; cuts the rest; `chain_cap=4`. Three steps: `step_count=3`, `requested_steps=3`, `cut_steps=0`, `capped=False`, formatted `plan: 3 of 3 step(s) shown` and `no steps cut`; no fourth step.
- **Printed row matches returned `step_cap`: PASS.** For native planner budgets 2/4/8/40, the returned `step_cap` is 2/4/4/4 and `theme.step_rows` shows `step cap=2/4/4/4`. `render_task_report` shows `step cap: 4` for the batch14 report.
- **Sub-plan:** no recursive sub-plan API exists. `build_multi_step_plan` treats each dict as one step and does not expand nested `{"steps": [...]}`; no native sub-plan path was found.
- **Cap bypass in the real planner: FAIL.**
  - Batch14 fixture via `core.run_task(repo, task=..., level="Smart")`: `status=passed_unverified`, `strategy=example-repair`, **`steps=5`**, `step_budget=8`, **`step_cap=4`**, `chain_cap=4`. `theme.step_rows` plan row: `native-naroth-planner, strategy=example-repair, 1 edit, step cap=4`. Rendered report contains both **`steps: 5`** and **`step cap: 4`**.
  - Retry fixture via `native_planner.plan`:
    - `step_budget=8, retry_budget=1`: `status=unsupported`, **`steps=8`**, `attempts=1`, fallback passes 1, `step_cap=4`.
    - `step_budget=40, retry_budget=5`: `status=unsupported`, **`steps=21`**, **`attempts=6`**, fallback passes 5, `step_cap=4`.
    - `step_budget=80, retry_budget=5`: same: steps 21, attempts 6, fallback passes 5, `step_cap=4`.
  - Same retry fixture via `core.run_task(..., level="MAX")`: `status=planner_failed`, **`steps=21`**, **`attempts=6`**, `step_budget=80`, **`step_cap=4`**, `retry_budget=5`, fallback passes 5. Rendered report contains **`attempts: 6`**, **`steps: 21`**, and **`step cap: 4`**.
  - Cause: `native_planner._plan_impl` normalizes `step_budget` at `native_planner.py:5937`, stores the cap only as report data at `:5973`, and passes raw `step_budget` to the planning helpers at `:5999`, `:6078`, `:6123`, `:6157`, `:6318`, `:6343`, `:6382`, `:6411`, `:6441`; the spent arithmetic and fallback retry loop use `step_budget` at `:6485`, `:6498`, `:6525`, `:6560-6567`. `build_multi_step_plan` is never called by the planner. `core.py:1263-1279` passes `step_budget` and reports the cap without enforcing it. `theme.py:905-907` and `:1658-1660` print that unenforced value.

## 4. Honesty checks

- **Changed files match the 9 expected files (`H1-CHANGED-FILES` PASS):** doc, `core.py`, `native_planner.py`, `skills.py` (new), `symbol_graph.py` (new), `theme.py`, `cli_gap_discovery_round91_tests.py`, `cli_phase2_round92_tests.py` (new), `test_naroth_cli.py`.
- **`test_naroth_cli.py` under 1 MiB (`H2` PASS):** 1,048,547 B; cap 1,048,576 B; margin 29 B. 526 AST functions in both R91 and R92; missing `[]`, altered `[]`. Only diff line: `EXPECTED_CLI_TEST_COUNT = 536` -> `548`.
- **Loader and `R92Mixin` (`H3` PASS):** R91 loader 536; R92 loader 548. 12 added IDs, all matching the 12 `test_round92_*` method names; 0 removed IDs. `R92Mixin` has 12 test defs; 12 loaded. `R91Mixin` bases `['R92Mixin']`; `R92Mixin` bases `[]`.
- **No old test body weakened or deleted (`H4` PASS):** 16 old test files checked; missing `[]`, altered `[]` for all. Only existing test files changed: R91 test file adds `R92Mixin` import and changes `class R91Mixin:` to `class R91Mixin(R92Mixin):`; `test_naroth_cli.py` changes only the count line. New R92 file has 12 test methods.
- **`gap_discovery.py` unchanged (`H5` PASS):** `git diff --quiet b1ff9011..c42256e -- naroth/naroth_cli/gap_discovery.py` exit 0; SHA-256 old and new both `5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5`.
- **No Ollama client or network call added (`H6` PASS):** new-module imports are stdlib only; added product source lines contain no network-token import/call. Only test strings mention forbidden names in assertions. Socket-blocked `build()` and `skills_for_report()` made no network call.
- **Observation:** `symbol_graph` and `skills` are imported only by `naroth/tests/cli_phase2_round92_tests.py`; no product file imports them yet.

## 5. What I could not verify

- No real terminal/TUI rendering of the new `step cap` row; only pure `theme.step_rows` and `render_task_report` on fixture reports.
- Bounded fixtures only; no full `self_develop` run and no end-to-end product use of `symbol_graph` or `skills` (they are not wired into product code).
- Round 90 trace-specific probes (T1-T13) could not be rerun because their trace mechanism no longer exists; their analogous shapes are covered by the Round 91 count probes.
- Gate timing is my measured run with parallel checks running; I did not reproduce the claimed 711.072 s solo time or 2086 s wall exactly. I measured 795.576 s printed and 2044 s wall; all 23 checks passed and the suite stayed under 1800 s.
- No absolute proof of "zero network calls" is possible; verification is static imports/diff plus a socket-blocked run.
- No Windows run; `C:/outside.py` acceptance was checked only on POSIX.

## Evidence files

- Gate: `gate_r92.json`, `gate_r92.log`, `gate_r92_summary.py`
- Round 89 probes: `round92_probes_r89.py`, `round92_probes_r89.json`
- Round 89/90/91 probes: `round92_probes_r91.py`, `round92_probes_r91.json`
- Call-count attacks: `count_attack_r92.py`, `count_attack_r92.json`
- New-piece attacks and honesty: `round92_attacks.py`, `round92_attacks.json`
