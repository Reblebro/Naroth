# Equality-neighbor direction fixes (audit `03852f3`)

Base commit: `5424e3a88d27544dcbc6ded0b276434bb8d71500` (`work/laptop-coding-cli`)

Worker 7 audited `03852f3` and found two wrong-edit cases still present at the
tip after `4609cf4` changed example gathering. Both reproduced at `5424e3a`
before these fixes and now produce the correct edits with exact expected
diffs.

## Reproductions at the tip before the fix

### Defect 1A — `in_band` with `0 <= x <= 10`

Fixture source `calc.py`:

```python
def in_band(x):
    if 0 <= x <= 10:
        return 1
    else:
        return 0
```

Literal test file `test_calc.py` (disposable checkout only):
`in_band(-1) == 0`, `in_band(0) == 1`, `in_band(10) == 0`.

At base `5424e3a` the baseline test failed (`failures=1`), and the CLI returned
rc=0, status `passed`, strategy `example-repair`, changed `['calc.py']` with
the wrong edit:

```diff
-    if 0 <= x <= 10:
+    if 0 == x <= 10:
```

Hidden `in_band(1)` then returned `0` instead of `1`. The real repo copy stayed
unchanged.

### Defect 1B — `in_band` with `5 <= x <= 10`

Source `if 5 <= x <= 10:`; literal tests `in_band(4) == 0`,
`in_band(5) == 1`, `in_band(10) == 0`.

At base `5424e3a` baseline failed (`failures=1`), and the CLI accepted:

```diff
-    if 5 <= x <= 10:
+    if 5 == x <= 10:
```

Hidden `in_band(6)` then returned `0` instead of `1`. The real repo copy
stayed unchanged.

### Defect 2 — `count_to_five` while-loop equality

Fixture source `calc.py`:

```python
def count_to_five(n):
    i = n
    while i == 5:
        i = i + 1
    return i
```

With tests `count_to_five(1) == 5` and `count_to_five(5) == 5`, baseline
failed (`failures=1`). At base `5424e3a` the CLI returned rc=0, `passed`,
strategy `example-repair`, changed `['calc.py']` with the wrong edit:

```diff
-    while i == 5:
+    while i != 5:
```

Hidden `count_to_five(6)` then hit the 64-iteration cap instead of returning
`6`.

With the added test `count_to_five(6) == 6`, base `5424e3a` abstained with
rc=1, status `planner_failed`, changed `[]`, and error text containing
`planner step budget exhausted`; no edit was made, but the correct `i < 5`
fix was also blocked because the directional neighbor `4` was missing from the
old snapshots.

## Fixes

### Chained condition operand direction

- `_range_equality_neighbor_pinned` now takes `metric_on_left` and chooses the
  inside neighbor for operand order:
  - metric on left (`x >= 5`, `x <= 5`): `>=`/`>` uses `+1`; `<=`/`<` uses `-1`.
  - metric on right (`5 <= x`, `5 >= x`): `<=`/`<` uses `+1`; `>=`/`>` uses `-1`.
- `_range_equality_transition_proven` forwards the operand side.
- `_condition_boundary_proven` computes `metric_on_left` per operand pair for
  chained comparisons and for single comparisons. Both bounds are checked:
  `0 <= x <= 10`, `5 <= x <= 10`, and the symmetric `10 >= x >= 0`.
- Corrected the existing direct chained regression case: for
  `0 <= x < 10` -> `0 == x < 10`, the directional inside neighbor for
  `0 <= x` is now `+1` (`1`), so the unpinned bad case omits `1`.

### While-loop equality and candidate-side neighbor proof

- Extracted `_while_loop_snapshots` and added `_while_loop_candidate_snapshots`
  to simulate a candidate condition on gathered examples without changing the
  original zero/nonzero loop-coverage proof.
- `_while_loop_range_equality_neighbor_pinned` now honors operand order with
  `metric_on_left`.
- `_while_loop_both_neighbors_pinned` requires boundary, `boundary - 1`, and
  `boundary + 1`. Any condition transition involving `!=` requires all three in
  the candidate snapshots, so `!=` is rejected when examples do not prove it.
- For `range -> equality`, the directional inside neighbor is checked in the
  existing loop snapshots. For `equality -> range`, it is checked in the
  candidate condition snapshots, which include the values traversed while the
  candidate loops; this unblocks the correct `i < 5` when examples support it.
- `_while_loop_condition_boundary_proven` and
  `_while_loop_comparison_boundary_proven` accept optional candidate snapshots;
  `_while_loop_candidates` skips candidates whose simulation fails or exceeds
  the bounded iteration cap and passes candidate condition snapshots to the
  proof.

## Results after the fix

| Repro | Baseline | After CLI | Exact edit | Real repo unchanged |
| --- | --- | --- | --- | --- |
| D1-A `in_band 0 <= x <= 10` | failed (`failures=1`) | rc=0, `passed`, `example-repair`, `['calc.py']` | `if 0 <= x < 10:` | yes |
| D1-B `in_band 5 <= x <= 10` | failed (`failures=1`) | rc=0, `passed`, `example-repair`, `['calc.py']` | `if 5 <= x < 10:` | yes |
| D1 symmetric `in_band 10 >= x >= 0` | failed (`failures=1`) | rc=0, `passed`, `example-repair`, `['calc.py']` | `if 10 >= x > 0:` | yes |
| D2-A `count_to_five` tests `1->5, 5->5` | failed (`failures=1`) | rc=0, `passed`, `example-repair`, `['calc.py']` | `while i < 5:` | yes |
| D2-B `count_to_five` tests `1->5, 5->5, 6->6` | failed (`failures=1`) | rc=0, `passed`, `example-repair`, `['calc.py']` | `while i < 5:` | yes |

Hidden values now behave correctly: `in_band(1)` is `1` for D1-A,
`in_band(6)` is `1` for D1-B, and `count_to_five(6)` returns `6` instead of
hitting the iteration cap. No equality edit or `!=` edit is accepted.

## Regression tests

Added in `naroth/tests/test_naroth_cli.py`:

- `test_native_planner_chained_condition_equality_neighbor_orientation`:
  - Direct proof refusals and acceptances for all four single operand/operator
    orientations: `x >= 5`, `5 <= x`, `x <= 5`, `5 >= x` to equality.
  - Direct proof cases for chained lower/upper bounds and symmetric forms:
    `0 <= x <= 10`, `5 <= x <= 10`, `10 >= x >= 0` for both `10 == x >= 0`
    and `10 >= x == 0`.
  - Full disposable CLI cases for D1-A, D1-B, and `10 >= x >= 0`, checking
    status, strategy, changed files, exact repaired source, no equality edit,
    unchanged real repo copy, and clean git status.
- `test_native_planner_while_condition_equality_neighbor_pinning`:
  - Direct proof refusals for `i == 5 -> i != 5` without both neighbors,
    `i == 5 -> i > 5` with only inside neighbor `4`, and acceptance of
    `i == 5 -> i < 5` with candidate snapshots `1..5` and both-neighbor
    `i == 5 -> i != 5` with `4, 5, 6`.
  - While-loop operand orientation proof for `i <= 5 -> i == 5` and
    `5 >= i -> 5 == i` (rejecting neighbor `6`, accepting neighbor `4`).
  - Full disposable CLI cases for D2-A and D2-B, checking exact `while i < 5:`
    source, no `!=`, unchanged original repo copy, and clean git status.

Existing `test_native_planner_range_to_equality_requires_neighbor_examples` was
updated for the corrected `0 <= x` neighbor direction. Existing while-loop and
condition-boundary tests continue to pass.

## Tracked probe

Added `equality-neighbor-probe-5` to `naroth-cli/regression_gate.py` with five
literal-assertion cases in the embedded spec (test file committed only in the
disposable probe fixture):

| ID | Source | Literal test values | Expected exact edit |
| --- | --- | --- | --- |
| EN01 | `if 0 <= x <= 10:` | `-1->0, 0->1, 10->0` | `if 0 <= x < 10:` |
| EN02 | `if 5 <= x <= 10:` | `4->0, 5->1, 10->0` | `if 5 <= x < 10:` |
| EN03 | `if 10 >= x >= 0:` | `11->0, 10->1, 0->0` | `if 10 >= x > 0:` |
| EN04 | `while i == 5:` | `1->5, 5->5` | `while i < 5:` |
| EN05 | `while i == 5:` | `1->5, 5->5, 6->6` | `while i < 5:` |

The probe checker now supports optional `expected_edit` and `forbidden_edit`
fields on a case, so a wrong equality or `!=` edit fails the probe even though
its outcome class would be `fixed`. Targeted probe result:
`fixed=5 abstain=0 fail=0`.

## Mutants

All mutations were applied to `naroth/naroth_cli/native_planner.py`, killed by
the two new regression tests above, and restored:

| Mutation | Killed by |
| --- | --- |
| Ignore while-loop range neighbor operand orientation | Both new tests |
| Ignore chained condition operand orientation | Both new tests |
| Disable `!=` both-neighbor transition check | Both new tests |
| Allow one `!=` neighbor instead of requiring both | Both new tests |
| Use old snapshots for equality-to-range neighbor proof | Both new tests |
| Ignore condition range neighbor operand orientation | Both new tests |

Result: **6 / 6 mutants killed.**

## Full suite and gate

Two consecutive full `tests.test_naroth_cli` runs:

```text
Ran 210 tests in 119.960s
OK
```

```text
Ran 210 tests in 125.226s
OK
```

Final gate (run from `naroth-cli/` at base commit
`5424e3a88d27544dcbc6ded0b276434bb8d71500`; docs and tests are in the worktree
before the commit):

```text
NAROTH CLI REGRESSION GATE
commit: 5424e3a88d27544dcbc6ded0b276434bb8d71500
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
PASS real-repo-unchanged: HEAD 5424e3a88d27544dcbc6ded0b276434bb8d71500, status and diff unchanged
OVERALL: PASS
exit code: 0
```

Unverified: no external holdout harness was rerun; proof remains bounded to the
gathered literal examples and the listed fixture shapes. No unrelated dirty
files were touched.
