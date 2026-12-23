# Round 97 independent check

Checked head: `2ceb8aefaccc010dc16660b45298a90bf93007c4` (parent `5a0784cd844321ac2d0064843155ae84214dd4dc`).
Checked on branch `work/accuracy-auditor` in a clean detached R97 worktree at `/tmp/naroth-cli-head-r97-24405f95`.
No edit was made to `work/laptop-coding-cli`. No push, merge, or deploy was done.
`gap_discovery.py` SHA-256 is `5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5` (unchanged from parent).
Changed files in the R97 diff: 6 (`collaboration/laptop-coding-cli.md`, `selfdev.py`, `symbol_graph.py`, `cli_phase2_round95_tests.py`, `cli_phase2_round97_tests.py` new, `test_naroth_cli.py`).

## Verdict

**SHIP IT** on `2ceb8aefaccc010dc16660b45298a90bf93007c4`.

No blocking defect found. All three Round 96 limits (nested tree under outer `tests`, symlink retarget old key, callers after the first counted pass not run/named) are fixed and pinned by tests. One new residual prune edge and the earlier known limits are recorded in section 7. The self-development result is `passed_unverified`, not a verified receipt.

## 1. Own gate

Command:

```text
cd /tmp/naroth-cli-head-r97-24405f95/naroth-cli && PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py --expect-commit 2ceb8aefaccc010dc16660b45298a90bf93007c4
```

Result: **23/23 PASS, `OVERALL: PASS`, exit 0, wrapper exit 0**.

```text
PASS full-cli-tests: 577 tests in 944.256s; limit 1800s
OVERALL: PASS
exit code: 0
```

- Printed suite time: **944.256 s**, 577 tests (limit 1800 s). My Round 96 run printed 571 tests in 890.881 s, so the R97 suite is +6 tests and +53.375 s.
- Real wall time: **2362 s** (start epoch 1798065439, end epoch 1798067801). My gate ran with no attack or probe scripts in parallel.
- Gate claim vs my run: the writer reported `577 tests in 775.193s` and `2233 s` wall. My own wall was **2362 s** (+129 s) and my suite time was **944.256 s** (+169.063 s). The gate still passed with a 855.744 s margin under the 1800 s limit.
- All 23 gate checks pass, including `self-test`, `audit-55`, `real-probe-36`, the real-function family probes, `plain-ansi`, and `real-repo-unchanged`.
- `test_naroth_cli.py` size is 1,048,556 B; cap 1,048,576 B; margin **20 B** (unchanged from R96).
- Evidence: `gate_r97.json`, `gate_r97.log`, `round97_gate_summary.py`.

## 2. Claim (a) fixed: nested tree under outer `tests`, and symlink retarget

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B round97_attacks.py` (37 checks: **36 PASS, 0 FAIL, 1 LIMIT**). Evidence: `round97_attacks.json`.

- **Nested tree under outer tests: PASS.** Fixture `outer/tests/inner/naroth` with `outer/tests/test_outer.py` and `inner/tests/test_inner.py`. Inner cold build parses only `test_inner.py` and creates its key; outer cold build parses only `test_outer.py`; after the outer scan the cache holds exactly `['test_inner.py', 'test_outer.py']` and the inner key is present. Both warm builds parse **0** files and return their callers (`alpha.one` → `tests.test_inner.T.test_one` and `tests.test_outer.T.test_one`). Outer edges = 1. `_SCAN_ROOT_BY_TREE` holds `outer/tests` for the outer base and `outer/tests/inner/naroth/tests` for the inner base.
- **Outer-first build order: PASS.** Outer build, then inner build, then outer again keeps the inner key; both warm builds parse 0.
- **Multiple and two-level nested trees: PASS.** Cache after outer scan is `['test_deep.py', 'test_inner2.py', 'test_outer.py']`; both nested warm builds parse 0 with correct callers.
- **Delete ownership: PASS.** Deleting the inner test and scanning inner leaves only `['test_outer.py']` and parses 0; then deleting the outer test leaves `[]` and parses 0.
- **Round 96 symlink delete still prunes: PASS.** Build through `base/tests -> extA` makes key `['test_a.py']`; deleting `base/tests/test_a.py` through the symlink leaves keys `[]`, pairs `[]`, edges `[]`, and the next build parses 0.
- **Symlink retarget A → B → A: PASS.** With external A (`test_a.py` calls `alpha.one`) and B (`test_b.py` calls `alpha.two`): first build keys under A `['test_a.py']`; after retarget to B, A keys `[]`, B keys `['test_b.py']`, pairs `[('alpha', 'two')]`, `who_calls('alpha','one') == []`, `who_calls('alpha','two') == ['tests.test_b.T.test_two']`, remembered root is `.../external-b`, warm build parses 0. After retargeting B back to A, B keys `[]`, A keys `['test_a.py']`, pairs `[('alpha', 'one')]`, `who_calls('alpha','two') == []`, and warm build parses 0.
- **Retarget edge cases: PASS.**
  - Old root with two keys (`test_a1.py`, `test_a2.py`): both old keys drop, new root has `['test_a1.py', 'test_b1.py']`, both new files parse, and a same-named `test_a1.py` in the new root gets its own new caller (`tests.test_a1.T.test_two`).
  - Retarget to a missing directory drops A's key and yields pairs `[]`, parses 0; replacing `tests` with a real directory adds `['test_real.py']`; replacing it with the old symlink drops the old real key (absent from `_SCAN_CACHE`) and restores `['test_a.py']` with 1 cold parse.
  - Two separate bases with symlinked `tests` do not interfere: retargeting tree 1 drops only tree 1's old key, tree 2 keeps `['test_two.py']` and parses 0 warm; the root map tracks each base separately.
- **Nested tree under the old external root: PASS (by design).** After retargeting the outer symlink, the old external root's direct key `test_a.py` drops, while the deeper nested tree key `inner/naroth/tests/test_nested.py` stays and its warm build parses 0 with the right caller. This matches the documented direct-child rule.
- **Residual limit (1 LIMIT):** after deleting the whole old external root (including the nested tree) and scanning the retargeted outer base, the nested cache key stays in `_SCAN_CACHE`. It is never returned by a scan of a live tree, the cache is in-memory per run, and only a scan of the deleted nested tree could drop it (that directory no longer exists). The docstring accurately limits the prune rule to direct children of the old resolved root. See section 7.
- Round 95/94 large-tree regression: 20 renames keep entries `[1] * 20`, final key `['test_r020.py']`, warm parses 0; 300 files cold 300 parses (0.139 s), warm 0 (0.015 s), delete one → 299, next warm 0; 2000 files cold 2000 parses (1.246 s), warm 0 (0.098 s), delete one → 1999.
- Code: `symbol_graph.py` docstring lines 9-39, `_SCAN_ROOT_BY_TREE` line 55, prune lines 250-279 (direct-child check 267-273, old-root check 269-273).

## 3. Claim (b) fixed: call-count gate runs every caller and names all

All gate probes ran real unittest subprocesses in throwaway fixtures, with marker files proving each caller actually ran (a passing caller runs twice: once for the pass check and once for the count wrapper). Evidence: `round97_attacks.json`.

- **All callers run and are named: PASS.** Callers `[pass-1-call, fail, no-call, pass-2-calls]` were called in that exact order (`seen = [[p1], [fail], [nocall], [p2]]`), marker deltas `p1=2, p2=2, fail=1, nocall=2`, gate closed (`still_open=False`), and the 345-char detail named each caller with `1 counted call`, `2 counted calls`, `ignored: did not pass`, and `ignored: the call-count wrapper saw no call`; no `not reached`.
- **Pass first does not stop the run: PASS.** `[p1, fail, nocall]` ran all three in order (fail marker 1, no-call marker 2), closed, and named both later ignored callers with reasons. This is the Round 96 limit closed.
- **No counted pass stays open: PASS.** `[fail, nocall, err]` and `[err, nocall, fail]` both stayed open (`still_open=True`), had no `passes with`, and named all three callers as ignored with reasons; markers show all three ran.
- **Pass after ignored callers: PASS.** `[fail, p1, nocall, p2]` ran all four in order, closed, and named all four (`1 counted call`, `2 counted calls`, both ignored reasons, no `not reached`).
- **Wrapped-fail caller: PASS.** A caller that passes normally but fails under the count wrapper is named `ignored: did not pass with the call-count wrapper` (marker 2); later fail and no-call callers still ran and were named; gap stayed open.
- **Hard error with no pass: PASS.** Mocked hard error on the first of four callers: `still_open=True`, only the first caller was attempted, detail is `tests.test_a.T.test_a ignored: hard error: hard boom; tests.test_b.T.test_b not reached: hard error stopped the call-count run; ...` for b, c, d, with no `ignored` after the not-reached caller.
- **Hard error after a counted pass: PASS.** `[p1, hard-error, c]` closed (`still_open=False`), attempted p1 then the hard-error caller, and named p1 with `1 counted call`, the second caller as `ignored: hard error: hard boom after pass`, and c as `not reached: hard error stopped the call-count run`.
- **Hard error inside the count wrapper: PASS.** A `RuntimeError` from `_run_unittest_count` on p1 was caught; `still_open=True`; detail named p1 `ignored: hard error: count boom` and p2 as not reached; only p1 was attempted.
- **Empty, invalid, duplicate callers: PASS.** Empty and `[None, ""]` return `(True, 'no unittest caller was found')`; an unloadable caller id alone stays open and named `ignored: did not pass`; with a real counted caller it closes and names both; `[p1, p1]` closes and names p1 twice.
- **600-char clip: PASS.** Source has one `call_count_detail, 600` hit (`selfdev.py:1917`) and one `_clean_text(data.get('call_count_detail'), 600)` hit (`selfdev.py:2281-2282`). A synthetic 12-caller detail of 1546 chars clips to 600 ending in `...`; the formatter output contains the clipped text and not the unclipped prefix.
- **Hang caller: PASS.** A caller that sleeps 120 s hit the 60 s probe timeout in **60.57 s** and was named `ignored: did not pass: could not run test: Command '... -m unittest -q tests.test_hang.T.test_hang' timed out after 60 seconds`. The next caller (p1) still ran (markers hang=1, p1=2) and passed with 1 counted call, so the gate closed with no `not reached`.
- **Full-tree self_develop regression: PASS.** Fresh 18-file clean-repo copy (all repo tests plus added `test_round95_theme_fg.py`, theme regression planted, clip pre-fixed):
  - Graph: cold default build **1101 parses in 3.276 s**; warm **0 parses in 0.0075 s**; `who_calls('theme','_fg')` equals the fresh probe callers: `tests.test_naroth_cli.NarothCliTests.test_self_check_known_gap_and_self_develop_real_copy_loop` and `tests.test_round95_theme_fg.Round95ThemeTests.test_fg_combines_prefix`.
  - Direct gate with both callers: `still_open=False` in **2.777 s**, detail names the real caller with `2 counted calls` and the fixture caller as `ignored: did not pass: FAIL: test_self_check_known_gap_and_self_develop_real_copy_loop (...)`. Real caller alone: `still_open=False` in 0.682 s. Fixture alone fails at `test_naroth_cli.py:19130` with `AssertionError: 'repo-clip-nonpositive-limit' not found in []`.
  - Full `self_develop` on a fresh copy: **17.299 s**; status **`passed_unverified`**; gap `theme-fg-operator-regression`; strategy `example-repair`; `real_pass=True`, `gap_closed=True`, `applied=True`; changed `['naroth/naroth_cli/theme.py']`; `call_count_detail` is **407 chars**, names the real caller with `2 counted calls` and the fixture caller as `ignored` / `did not pass`, with no `not reached`; `error` is `Tests reported success, but this run is not verified.`; report planner callers are both; `step_cap=4`, `steps=1`, `attempts=1`; plan row contains both callers and `step cap=4`. The rendered task report shows `callers:` with both ids wrapped at 80 columns and `step cap: 4`. This result remains an unverified pass, not a verified receipt.
- Code: `selfdev.py:1601-1681`; clip at `selfdev.py:1917` and `2281-2282`.

## 4. Claim (c) fixed: Round 97 tests, loader count, doc

- **New test file:** `naroth/tests/cli_phase2_round97_tests.py` has `R97Mixin(R96Mixin)` at line 50 and exactly **6** `test_round97_*` methods at lines 51, 91, 135, 196, 219, 259; helpers `_r97_tree` (20), `_r97_cache_entries` (31), `_r97_counting_parse` (39); no skips; only stdlib/local imports; no network or secret tokens.
- **New tests on both heads (`round97_new_tests.py/.json`):** on `2ceb8aef` **6/6 PASS**; on parent `5a0784cd` **6/6 FAIL** = **5 failures + 1 error** (hard-error test raises `RuntimeError: hard boom` because the old gate does not catch it). Old failure reasons: nested key `AssertionError: 0 != 1` (line 81); retarget leaves external A key in cache; `seen` for the all-callers test stops at the first caller; after-pass case misses `tests.test_no_call.T.test_no_call` in the detail (old detail only names the counted pass); docstring lacks `direct-child ownership`. Both worktrees clean before and after.
- **Round 95 mixin:** only the import line and class base changed (`from tests.cli_phase2_round97_tests import R97Mixin`, `class R95Mixin(R97Mixin):`); 2 added / 2 removed lines; all Round 95 test bodies AST-identical. Round 92, 93, 94, and 96 test files are byte-identical to the parent.
- **`test_naroth_cli.py`:** size 1,048,556 B (margin 20 B under 1 MiB); 526 functions unchanged (no missing, added, or altered bodies); diff is one line each way: `-EXPECTED_CLI_TEST_COUNT = 571`, `+EXPECTED_CLI_TEST_COUNT = 577`.
- **Loader:** new head count **577** with expected 577; old head count **571** with expected 571; added IDs are exactly the 6 `tests.test_naroth_cli.NarothCliTests.test_round97_*` IDs; none removed; no duplicate IDs. `R97Mixin` bases `['R96Mixin']`; `R95Mixin` bases `['R97Mixin']`; MRO contains `R97Mixin`, `R96Mixin`, and `R95Mixin`; R96 mixin still has 5 tests, R95 5, R97 6.
- **Docstring:** normalized symbol_graph docstring names `direct-child ownership`, `parent directory is that scan root`, `deeper nested tree with its own root`, `last resolved ``tests`` root`, `old resolved root`, `retargeted`, `deleted or renamed away`, and the known-limit sentence names nested ``def``, ``lambda``, reference-only, embedded-string-only callers, ``who_calls`` returns ``[]``, and false negative. `_call_count_gate` docstring names running every caller, counted pass, ignored, not reached, and hard error. Four-caller fixture still gives `who_calls('alpha','two') == []`, `caller_pairs == []`, full probe sites for all four kinds, pairs `[('alpha','one')]`, cold 2 parses, warm 0 parses, and `who_calls('alpha','one') == ['tests.test_four.T.test_plain']`.
- **Collaboration doc:** round 97 paragraph has all claimed tokens (`direct-child ownership`, `outer/tests/inner/naroth`, `external A to external B`, `runs every caller test before it decides`, `600-character detail clip`, `gap_discovery.py` stays byte-identical, `(test count: see the loader)`); no numeric CLI test total; 56 loader pointers.

## 5. Diff scope and hygiene

- `git diff --name-status 5a0784cd..2ceb8aef` is exactly the claimed 6 files; product Python changes are only `naroth/naroth_cli/selfdev.py` and `naroth/naroth_cli/symbol_graph.py`.
- `gap_discovery.py` SHA-256 matches `5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5` on both head and parent; diff empty.
- Imports: changed product modules and the new test file use only stdlib/local modules; added lines have no network, Ollama, or secret tokens; R97 worktree clean at end (`status --porcelain` empty).
- Historical tests: Round 92, 93, 94, 96 files byte-identical; Round 95 bodies unchanged.

## 6. Regression set at R97

- Round 97 attacks: **36 PASS, 0 FAIL, 1 LIMIT** (`round97_attacks.json`).
- Cap regression C0-C5: **6/6 PASS** (`round97_cap_regression.json`); C0 confirms `native_planner.py` unchanged from parent `5a0784cd`.
- Round 89 probes: **34/34 PASS** (`round97_probes_r89.json`).
- Round 89/90/91 probes: **23/23 PASS** (`round97_probes_r91.json`).
- Round 91 call-count attacks: **30/30 PASS** (`round97_count_attack.json`), no false close.

## 7. Remaining limits

- **Prune residual edge: deleted nested tree leaves a stale key.** When a whole nested tree under an old external symlink root is deleted, its nested cache key stays after the retargeted outer scan: key present=`True`; the stale key is never returned by a scan of a live tree, the cache is in-memory per run, and only scanning the deleted nested tree could drop it (the directory is gone). The docstring limits the retarget prune to direct children of the old resolved root. Same class applies to any deleted nested tree under the direct-child rule.
- **Direct-child behavior:** a live nested tree under an old external root keeps its key after retarget (probed; matches the docstring and its warm build parses 0).
- **No verified receipt:** the self-development result is `passed_unverified`; no verified receipt is claimed.
- **Throwaway proof copy:** full-tree graph and self_develop runs use temporary copies; the real checkout was not modified.
- **No full 577-test clean-repo self_develop run:** the gate ran the full 577-test suite; the self_develop proof copy runs the selected theme test command, not all 577 tests.
- **Renderer-only TUI proof:** no interactive TUI session; output is checked in `format_self_develop` and `render_task_report` (rendered caller ids wrap at 80 columns).
- **Synthetic POSIX fixtures:** prune, symlink, and gate fixtures are synthetic on POSIX; no Windows tests.
- **Writer environment not provable:** my gate ran with no parallel probes; I cannot prove the writer's environment had no parallel probes. My suite time was 944.256 s and wall 2362 s versus the writer's 775.193 s / 2233 s.
- **Static security check:** network/secret check is static imports and added-line tokens, not a socket-blocked end-to-end run.
- `test_naroth_cli.py` has only 20 B margin under 1 MiB; next round must move tests out before adding more.

## 8. What I need from you

Nothing. If you want the deleted-nested-tree stale-key edge closed, send another commit; otherwise `2ceb8aef` ships.

## Evidence files

- Gate: `gate_r97.json`, `gate_r97.log`, `round97_gate_summary.py`
- R97 attacks and limit probes: `round97_attacks.py`, `round97_attacks.json`
- New tests on old/new heads: `round97_new_tests.py`, `round97_new_tests.json`
- Cap regression C0-C5: `round97_cap_regression.py`, `round97_cap_regression.json`
- Round 89 probes: `round97_probes_r89.py`, `round97_probes_r89.json`
- Round 89/90/91 probes: `round97_probes_r91.py`, `round97_probes_r91.json`
- Call-count attacks: `round97_count_attack.py`, `round97_count_attack.json`
