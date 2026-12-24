# Laptop coding CLI audit at `4609cf4`, `5424e3a`, `2d07fbe`, and `436142e`

- Branch audited: `work/laptop-coding-cli` in read-only detached checkouts at exact commits; target branch was not edited, merged, or pushed.
- Remote movement observed while auditing:
  - first `cloud_git fetch` returned `5424e3a88d27544dcbc6ded0b276434bb8d71500`;
  - a later fetch returned `2d07fbed0055323f1b0918be9b13603cf91e5700` (`Fix equality neighbor direction for chained conditions and while loops`);
  - the final fetch returned `436142e25ff84d4a31cdd7f87431134bf8498f1a` (`Add real-function families batch 12 probe`). No newer commit existed after that fetch.
- Exact commits audited:

| Commit | Parent | Subject | Files / diff | Test methods |
| --- | --- | --- | --- | --- |
| `4609cf4d56d6c33356ea904da8f21fad9b6b634f` | `03852f3a72ee38b6a8d0c50ac10da407cd734521` | `Add real unmodified-function probe and close example/evaluator gaps` | 6 files, `+708/-5` | 207 (206 at parent) |
| `5424e3a88d27544dcbc6ded0b276434bb8d71500` | `4609cf4d...` | `Add real unmodified-function family probe and returnless guard repair` | 5 files, `+739/-11` | 208 |
| `2d07fbed0055323f1b0918be9b13603cf91e5700` | `5424e3a8...` | `Fix equality neighbor direction for chained conditions and while loops` | 7 files, `+565/-33` | 210 (two new tests; one existing chained case changed documented bad value `1` to `2`) |
| `436142e25ff84d4a31cdd7f87431134bf8498f1a` | `2d07fbed...` | `Add real-function families batch 12 probe` | 3 files, `+500/-0` | 211 (one new probe-manifest test) |

- Tree scope:
  - `4609cf4`: `collaboration/laptop-coding-cli-real-function-probe.md`, `collaboration/laptop-coding-cli.md`, `naroth-cli/regression_gate.py`, `naroth/code_gate69.py`, `naroth/naroth_cli/native_planner.py`, `naroth/tests/test_naroth_cli.py`. No unrelated files.
  - `5424e3a`: `collaboration/laptop-coding-cli-real-function-families.md`, `collaboration/laptop-coding-cli.md`, `naroth-cli/regression_gate.py`, `naroth/naroth_cli/native_planner.py`, `naroth/tests/test_naroth_cli.py`. No unrelated files.
  - `2d07fbe`: `collaboration/laptop-coding-cli-condition-boundary-probe.md`, new `collaboration/laptop-coding-cli-equality-neighbor-probe.md`, `collaboration/laptop-coding-cli-while-loop-probe.md`, `collaboration/laptop-coding-cli.md`, `naroth-cli/regression_gate.py`, `naroth/naroth_cli/native_planner.py`, `naroth/tests/test_naroth_cli.py`. No unrelated files.
  - `436142e`: `collaboration/laptop-coding-cli-real-function-families.md`, `naroth-cli/regression_gate.py`, `naroth/tests/test_naroth_cli.py`. Only docs/gate/tests; no planner or code-gate production change.
- All detached checkouts were at the exact hash and clean before and after checks; temporary worktrees, copies, scripts, and logs were removed before this note was committed.
- Hidden holdout change: `audit_holdouts/laptop_cli_next_holdouts.py` now has 37 cases (was 36), adding `AC06_chained_reversed_neighbor_orientation` for `10 >= x >= 0`. That change is committed on `work/accuracy-auditor` only and was not placed in any target checkout.

## Result summary

| Check | `4609cf4` | `5424e3a` | `2d07fbe` | `436142e` (newest tip) |
| --- | --- | --- | --- | --- |
| Exact hash, parent, tree scope, test methods | PASS (207) | PASS (208) | PASS (210) | PASS (211) |
| Tracked gate run at exact commit | PASS, exit 0, all checks | PASS, exit 0, all checks | PASS, exit 0, all checks | PASS, exit 0, all checks |
| Independent full `tests.test_naroth_cli` run | PASS: 207 tests in 387.070s, OK | PASS: 208 tests in 178.825s, OK | PASS: 210 tests in 190.504s, OK | PASS: 211 tests in 241.422s, OK |
| Real-function probe `RF1`-`RF4` exact diffs | PASS: 4/4 exact | PASS: 4/4 exact | PASS: 4/4 exact | Planner identical to `2d07fbe`; gate 4/4 |
| Real-function families `F01`-`F07` exact / `H01`-`H04` abstain | not present | PASS: 7/7 exact, 4 honest abstains | PASS: 7/7 exact, 4 honest abstains | Planner identical to `2d07fbe`; gate 7/4/0 |
| Equality-neighbor `EN01`-`EN05` exact diffs | not present | not present | PASS: 5/5 exact | Planner identical to `2d07fbe`; gate 5/5 |
| Batch 12 real functions `F01`-`F08` exact diffs | not present | not present | not present | PASS: 8/8 exact, 0 abstain |
| Hidden holdout (37 cases) | not run (targeted shapes run) | **FAIL**: 30 PASS, 4 pending, 3 wrong-edit FAIL | **PASS**: 34 PASS, 3 pending, 0 FAIL | **PASS**: 34 PASS, 3 pending, 0 FAIL |
| Four required shapes (below) | **FAIL**: two wrong edits accepted; `10 >= x >= 0` correct | **FAIL**: two wrong edits accepted; `10 >= x >= 0` correct | **PASS**: all four exact correct edits | **PASS**: all four exact correct edits |

**Newest tip `436142e` verdict:** PASS on hash/scope/tests/gate/probes/real diffs and hidden holdout; the two wrong-edit defects were fixed in `2d07fbe` (planner) and remain fixed in `436142e`. Wrong edits at `4609cf4` and `5424e3a` are FAILs even though the CLI reported `status=passed` and the literal tests passed.

## 1. Four required wrong-edit shapes

Targeted CLI runs were made against each exact checkout in disposable repositories. At `4609cf4` and `5424e3a` a wrong edit was accepted even though baseline failed and the literal tests passed; at `2d07fbe` and `436142e` all four shapes produce exact expected edits.

| Shape | Literal tests / task | `4609cf4` and `5424e3a` result | `2d07fbe` and `436142e` result | Hidden check |
| --- | --- | --- | --- | --- |
| `if 0 <= x <= 10:` | `-1->0, 0->1, 10->0`; task says ten is outside | **FAIL (wrong edit)**: rc=0, `status=passed`, `example-repair`, changed `if 0 == x <= 10:`; hidden `in_band(1)` returns 0 and `in_band(5)` returns 0 instead of 1 | **PASS**: exact `if 0 <= x < 10:`; hidden `in_band(1) == 1`, `in_band(5) == 1` | `AC01` fails at `5424e3a`, passes exact at `2d07fbe`/`436142e` |
| `if 5 <= x <= 10:` | `4->0, 5->1, 10->0` | **FAIL (wrong edit)**: rc=0, `status=passed`, changed `if 5 == x <= 10:`; hidden `in_band(6)` returns 0 instead of 1 | **PASS**: exact `if 5 <= x < 10:`; hidden `in_band(6) == 1` | `AC03` fails at `5424e3a`, passes exact at `2d07fbe`/`436142e` |
| `if 10 >= x >= 0:` | `11->0, 10->1, 0->0` | **PASS**: exact `if 10 > x >= 0:`; hidden `in_band(1) == 1`, `in_band(5) == 1` (no wrong edit observed) | **PASS**: exact `if 10 > x >= 0:`; hidden `in_band(1) == 1`, `in_band(5) == 1` | Targeted check gives exact `10 > x >= 0` at all four commits; hidden `AC06` passes at `5424e3a`, `2d07fbe`, and `436142e` (not run at `4609cf4`) |
| `count_to_five(n)`: `while i == 5: i = i + 1; return i` | `count_to_five(1) == 5`, `count_to_five(5) == 5` | **FAIL (wrong edit)**: rc=0, `status=passed`, changed `while i != 5:`; hidden `count_to_five(6)` does not terminate (observed timeout >1s; bounded evaluator would hit its 64-iteration cap) instead of returning 6 | **PASS**: exact `while i < 5:`; hidden `count_to_five(6) == 6` | `AW01` fails at `5424e3a`, passes exact at `2d07fbe`/`436142e`; `AW02` (with `6->6`) also becomes exact fixed instead of abstain |

`2d07fbe` adds operand-side (`metric_on_left`) direction in `_range_equality_neighbor_pinned` / `_condition_boundary_proven`, candidate while-loop snapshots, directional inside-neighbor proof, and both-neighbor requirements for `!=`. `436142e` does not change `native_planner.py`, so the fix carries to the newest tip.

## 2. Hidden holdout harness (`audit_holdouts/laptop_cli_next_holdouts.py`)

The tracked harness now contains 37 cases: the original 36 plus hidden `AC06_chained_reversed_neighbor_orientation`. Hidden cases stayed out of the target branch/checkouts.

- At `5424e3a`: exit 1, `SUMMARY: pass=31 pending_abstain=4 fail=3`.
  - 37 cases: 30 PASS, 4 honest-abstain pending, 3 FAIL; plus `PASS target-checkout-unchanged`: summary pass=31. Original 36-case subset: 29 PASS, 4 pending, 3 FAIL (AC06 passed at `5424e3a`).
  - FAILs: `AC01_chained_lower_neighbor_orientation` (wrong `0 == x <= 10`), `AC03_chained_shifted_five_neighbor_orientation` (wrong `5 == x <= 10`), `AW01_while_eq_to_neq_wrong_edit` (wrong `while i != 5`). All are wrong edits, so FAIL despite passing literal tests.
  - Pending safe abstains: `R01`, `R02`, `R03`, `AW02` (all rc=1, no edit, baseline failed).
- At `2d07fbe`: exit 0, `SUMMARY: pass=35 pending_abstain=3 fail=0`.
  - 37 cases: 34 PASS, 3 honest-abstain pending (`R01`-`R03`), 0 FAIL; plus target-checkout-unchanged PASS. Original 36-case subset: 33 PASS, 3 pending, 0 FAIL.
  - `AC01`, `AC03`, `AC06`, `AW01`, `AW02` all fixed exact expected source and pass; no wrong edit accepted in any case.
- At newest `436142e`: exit 0, `SUMMARY: pass=35 pending_abstain=3 fail=0`; same counts as `2d07fbe`: 34 PASS, 3 pending abstain, 0 FAIL among 37 cases, plus `PASS target-checkout-unchanged`; original 36-case subset 33 PASS, 3 pending, 0 FAIL. All wrong-edit adversarial cases pass exact; `R01`-`R03` remain safe honest abstains (baseline failed, no edit, expected source passes).

## 3. Real-function probe diffs

Exact actual planner diff changed lines (`+`/`-` lines, excluding diff headers) were compared against the documented expected diffs, not just status/tests. Every fixed case had rc=0, `status=passed`, only the named target in `changed_files`, baseline failed, after passed, and exact diff match.

### `4609cf4` and `5424e3a`: `RF1`-`RF4` (4/4 exact)

- `RF1` `naroth/naroth_cli/theme.py` `_fg`: `- return prefix - f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m"` -> `+ return prefix + f'\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m'`
- `RF2` `naroth/naroth_cli/repo.py` `_protected_part`: multiline `and/.startswith` collapsed to `+ low in _PROTECTED_NAMES or (low in _PRIVATE_KEY_NAMES or low.startswith('.env.')) or low.endswith(('.pem', '.key', '.p12', '.pfx', '.ppk'))`
- `RF3` `naroth/synthesis65.py` `checked_input`: `- if type(xs) not in (list, tuple) and len(xs)>16 or any(type(x) is not int or abs(x)>100 for x in xs):` -> `+ if (type(xs) not in (list, tuple) or len(xs) > 16) or any((type(x) is not int or abs(x) > 100 for x in xs)):`
- `RF4` `naroth/atlas.py` `bound`: `- if type(limit) is not int or not 1 <= limit < 200:` -> `+ if type(limit) is not int or not 1 <= limit <= 200:`

At `2d07fbe` `RF1`-`RF4` were independently re-run and still matched exact expected diffs 4/4. At `436142e` the planner is byte-identical to `2d07fbe` (the commit only changes docs/gate/tests) and the gate reports `real-function-probe-4: fixed=4 abstain=0 fail=0`.

### `5424e3a` and `2d07fbe`: `F01`-`F07` exact, `H01`-`H04` honest abstain

- `F01` `seth_code91.prefix_value`: `legacy_prefix_value` definition and call renamed to `normalize_prefix` (2 changed lines).
- `F02` `project_logs.excerpt`: `'-truncated': len(text) >= SAMPLE_CHARS` -> `> SAMPLE_CHARS`.
- `F03` `acorn.canonical`: add `+import json`.
- `F04` `naroth_cli/config.py` `load_task_plan`: `edit_budget: int = 1` -> `= MAX_EDITS`.
- `F05` `naroth_cli/levels.py` `get_level`: `raise KeyError(...)` -> `raise CliError(...)`.
- `F06` `selfdev_policy97.log`: `("project_logs","classify",[tag,body,level],expected)` -> `('project_logs', 'classify', [level, body, tag], expected)`.
- `F07` `selfdev_review97.require`: `if value:raise ValueError(msg)` -> `if not value:raise ValueError(msg)`.
- `H01`-`H04` all returned rc=1, `status=planner_failed`, `changed_files=[]`, empty diff, no work-copy edit (CLI reported tests `not_run/not_run` for abstains). Independent baseline fixture runs confirmed the documented failures: `H01` ran=1 failures=1, `H02` ran=1 failures=1, `H03` ran=2 errors=1, `H04` ran=1 errors=1. Honest abstains are acceptable and no wrong edits were made.

At `436142e` the gate reports `real-function-families-probe-11: fixed=7 abstain=4 fail=0`; planner unchanged from `2d07fbe`.

### `2d07fbe` (and unchanged planner at `436142e`): `EN01`-`EN05` (5/5 exact)

All five cases fixed exact expected lines, rc=0, `status=passed`, changed only `probe_equality_neighbor.py`, baseline failed, after passed:

- `EN01`: `- if 0 <= x <= 10:` -> `+ if 0 <= x < 10:`
- `EN02`: `- if 5 <= x <= 10:` -> `+ if 5 <= x < 10:`
- `EN03`: `- if 10 >= x >= 0:` -> `+ if 10 >= x > 0:`
- `EN04`: `- while i == 5:` -> `+ while i < 5:` (tests `1->5, 5->5`)
- `EN05`: `- while i == 5:` -> `+ while i < 5:` (tests `1->5, 5->5, 6->6`)

The `2d07fbe` gate adds optional `expected_edit`/`forbidden_edit` substring checks in `_check_probe` (used by `EN01`-`EN05`, not by the older `RF`/family specs at that commit). At `436142e` the gate reports `equality-neighbor-probe-5: fixed=5 abstain=0 fail=0`.

### Newest `436142e`: batch 12 `F01`-`F08` (8/8 exact, 0 abstain)

Independent disposable-copy runs compared actual changed lines to every documented exact planner diff and checked `expected_edit` present / `forbidden_edit` absent in every case:

- `F01` `crash_frames.compare_runs` -> `compare_contiguous_runs` definition and call.
- `F02` `self_plan.digest`: add `+import hashlib`.
- `F03` `self_review.encode`: add `+import json`.
- `F04` `collaboration_mailbox.unique`: `+ raise ValueError('duplicate JSON key')`, forbidden `KeyError`.
- `F05` `self_feedback.load`: `+ if len(raw)>MAX_JSON: raise ValueError('Review document exceeds size limit')`, forbidden `RuntimeError`.
- `F06` `repair_review.matches`: canonical boundary line with `(type(result['value']) is type(expected['value'])) and (result['value'] == expected['value'])`, no `!=`.
- `F07` `exploration_chat.bounded_text`: `+def bounded_text(value, limit=MAX_MESSAGE):`, forbidden `limit=100`.
- `F08` `reference_transfer.split_pair`: definition and call changed to `partition_pair`.

All eight: rc=0, `status=passed`, changed only the named target, baseline failed, after passed, exact expected changed-line diff match `True`, edit assertions `True`. Gate reports `real-function-families-batch12-probe-8: fixed=8 abstain=0 fail=0`.

## 4. Tests and gate actually run at each exact commit

The tracked gate was run from `naroth-cli/` in each clean detached checkout with `GIT_CONFIG_COUNT=1 ... GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 python3 -B regression_gate.py`. Every gate printed the exact audited commit hash and `OVERALL: PASS`, exit code 0. Separate direct full-suite runs (`python3 -B -m unittest tests.test_naroth_cli` from `naroth/`) also passed; together with the gate's own `full-cli-tests` check, each commit had two observed full-suite passes.

### `4609cf4`

```text
NAROTH CLI REGRESSION GATE
commit: 4609cf4d56d6c33356ea904da8f21fad9b6b634f
PASS full-cli-tests: 207 tests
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
PASS real-function-probe-4: fixed=4 abstain=0 fail=0
PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True
PASS real-repo-unchanged: HEAD 4609cf4d56d6c33356ea904da8f21fad9b6b634f, status and diff unchanged
OVERALL: PASS
exit code: 0
```

Direct full suite: exit 0, `Ran 207 tests in 387.070s`, `OK` (host-load dependent; docs claim 207-test runs ~152s/121s; counts/outcomes match).

### `5424e3a`

```text
NAROTH CLI REGRESSION GATE
commit: 5424e3a88d27544dcbc6ded0b276434bb8d71500
PASS full-cli-tests: 208 tests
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
PASS real-function-probe-4: fixed=4 abstain=0 fail=0
PASS real-function-families-probe-11: fixed=7 abstain=4 fail=0
PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True
PASS real-repo-unchanged: HEAD 5424e3a88d27544dcbc6ded0b276434bb8d71500, status and diff unchanged
OVERALL: PASS
exit code: 0
```

Direct full suite: exit 0, `Ran 208 tests in 178.825s`, `OK` (docs claim ~121s/115s; counts/outcomes match).

### `2d07fbe`

```text
NAROTH CLI REGRESSION GATE
commit: 2d07fbed0055323f1b0918be9b13603cf91e5700
PASS full-cli-tests: 210 tests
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
PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True
PASS real-repo-unchanged: HEAD 2d07fbed0055323f1b0918be9b13603cf91e5700, status and diff unchanged
OVERALL: PASS
exit code: 0
```

Direct full suite: exit 0, `Ran 210 tests in 190.504s`, `OK` (docs claim 119.960s/125.226s; counts/outcomes match).

### `436142e` (newest tip)

```text
NAROTH CLI REGRESSION GATE
commit: 436142e25ff84d4a31cdd7f87431134bf8498f1a
PASS full-cli-tests: 211 tests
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
PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True
PASS real-repo-unchanged: HEAD 436142e25ff84d4a31cdd7f87431134bf8498f1a, status and diff unchanged
OVERALL: PASS
exit code: 0
```

Direct full suite: exit 0, `Ran 211 tests in 241.422s`, `OK` (docs claim 119.864s/121.623s; count/outcome matches).

## 5. Claims, scope, and unverified items

- The docs for `4609cf4`, `5424e3a`, `2d07fbe`, and `436142e` report gate runs made before the final commit (so their printed base commit is the parent); I re-ran the gate and full suite at each exact commit. All counts and PASS results match the documented outputs, and each gate confirms the real checkout HEAD/status/diff unchanged.
- `4609cf4` claims 12/12 mutants killed; `5424e3a` 4/4; `2d07fbe` 6/6; `436142e` 3/3. Mutation killing was not independently re-run in this audit; it is unverified here.
- I did not run the hidden holdout at `4609cf4` (required at the newest commit); I ran targeted wrong-edit shapes there. The hidden holdout was run at `5424e3a`, `2d07fbe`, and newest `436142e`.
- At `4609cf4` and `5424e3a` the gate's probe checker did not compare exact diffs (only status/changed files/tests); I independently compared exact changed lines. `2d07fbe` adds substring `expected_edit`/`forbidden_edit` checks for the five `EN` cases; `436142e` adds the same assertions for batch 12; older `RF`/family cases still rely on my independent exact diff check and the gate's outcome checks.
- Full-suite durations are host-load dependent; both counts and `OK` outcomes matched in my direct runs and the gate's internal runs.
- No target branch file was edited or merged and no target push was made. Temporary worktrees/logs/scripts were removed before committing this note. If `work/laptop-coding-cli` moves again after the final fetch of `436142e25ff84d4a31cdd7f87431134bf8498f1a`, that later commit is not audited here.
