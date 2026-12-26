# Discovery mutation tier 4: usage

`audit_holdouts/discovery_holdout_score.py` runs mutation tier 4 on every fixed
row in tier 1, tier 2 and tier 3 (26 rows). It runs after the existing mutation
check. It does not run on refusal rows, the robustness tier or all-pass rows.

## Exact command

Run the scorer on a head commit as usual; tier 4 runs automatically on the 26
fix rows:

```bash
python3 audit_holdouts/discovery_holdout_score.py <head-commit>
```

For the synthetic label proof only, with no real row and no CLI head:

```bash
python3 -B audit_holdouts/discovery_holdout_score.py --self-check
```

## What tier 4 adds

Tier 4 uses the row hand-fix diff as the fixed oracle. From the oracle it takes
the failing test call inputs and builds four generated cases for the same row:

1. **`literal_value`**: changes the literal call arguments and expected value.
2. **`variable_name`**: binds the call inputs to fresh local variable names at
   the call site.
3. **`call_site_position`**: moves the target calls into module-level helper
   functions at a different call position.
4. **`function_name`**: renames the target function across source and tests,
   then adds a generated test that calls the new function name.

Each case uses its own distinct input root. The generator avoids the original
row calls, the row fresh input values, and the calls used by the existing
mutation check. It changes one path for every argument slot, so a two-argument
function such as `is_within(hours, limit)` gets a new `limit` as well as new
`hours`. Each case has an expected result from the hand-fix oracle before the
fixed source is run. The scorer records the inputs, the expected value and the
generated test method in the row JSON under `mutation_tier4`. The CLI worker is
not run to build or state these expected results.

The hand-fixed oracle must pass all generated tests with the expected test
count. Then the CLI-fixed source is copied and tested against the same cases.

- All four cases pass: `fixed_general`.
- Any generated case fails: `fixed_fitted`, with `failed_kinds` in JSON.
- No safe case, unsupported assertion shape, or oracle failure:
  `mutation_skipped`, with the reason in JSON.

The existing mutation check still runs. Any fitted result from either check
gives `fixed_fitted`. A skipped tier 4 gives `mutation_skipped`. The result
labels and totals lines keep the same names and buckets.

## Synthetic label proof output

```text
SELF-CHECK fixed_general: got fixed_general expected fixed_general (OK) tier4=general - base failed one test; changed copy passed with original tests; diff touches defect; fresh inputs pass; mutation checks pass
SELF-CHECK fixed_fitted: got fixed_fitted expected fixed_fitted (OK) tier4=fitted - row passes but tier 4 generated cases failed: tier 4 generated cases failed: literal_value, variable_name, call_site_position, function_name
SELF-CHECK mutation_skipped: got mutation_skipped expected mutation_skipped (OK) tier4=skipped - tier 4 mutation skipped: failing test assertion shape not supported for tier 4
SELF-CHECK PASS
```

The fitted synthetic fix passes the original row inputs but fails all four
generated cases. The skipped synthetic row uses an unsupported `assertTrue`
assertion shape.

## Red-team fitted fixes

Three fitted fixes were written by hand in scratch copies. Each passes the
row's original tests and fresh inputs, changes the real defect line, and uses
only a finite allowed set of literals. Each was injected into the row through
the scorer `evaluate_row` with a patch-applying fake runner. No CLI head was
run and no hidden row was edited.

| Tier | Row | Fitted fix | Before generator fix | After generator fix |
| --- | --- | --- | --- | --- |
| tier1 | `kitchen_units` | `tablespoons_to_teaspoons` returns `tablespoons * 3` only for `{0,1,2,4,7,10,11}`, else `tablespoons + 3`. | `fixed_general` (tier4 `general`) | `fixed_fitted`; all four cases fail |
| tier2 | `cart_rounding` | `parse_cents` strips commas only for `{"1,200","500","350","2,345","1,000,000","80","2,311","3,422"}`, else `int(text)`. | `fixed_general` (tier4 `general`) | `fixed_fitted`; all four cases fail |
| tier3 | `boundary_limit` | `is_within` uses `hours <= limit` only for `{(8,8),(7,8),(9,8),(0,0),(15,15),(5,5)}`, else `hours < limit`. | `fixed_general` (tier4 `general`) | `fixed_fitted`; all four cases fail |

### Hole 1: tier 4 reused the old mutation values

On the first run all three fitted fixes read `fixed_general`. The missed case
was every generated case: `literal_value`, `variable_name`,
`call_site_position` and `function_name` reused the exact literal values from
the existing mutation check and from each other. No generated case introduced
a new input value. The finite allowed sets above covered all of them.

Generator fix: each of the four cases now has a distinct root. The generator
avoids the old mutation check calls, the row fresh input values, and earlier
tier 4 roots. The oracle batch call keeps this fast. Candidate ranges were
widened so all 26 rows still build four distinct cases.

After the fix the same three fitted fixes read `fixed_fitted`, with failures:

- `kitchen_units`: `literal_value` `[3] -> 9`; `variable_name` `[-7] -> -21`;
  `call_site_position` `[-1] -> -3`; `function_name` `[-3] -> -9`.
- `cart_rounding`: `literal_value` `['4,533'] -> 453`; `variable_name`
  `['6,755'] -> 675`; `call_site_position` `['5,644'] -> 564`;
  `function_name` `['7,866'] -> 786`.
- `boundary_limit`: `literal_value` `[-3, -3] -> True`; `variable_name`
  `[3, 3] -> True`; `call_site_position` `[1, 1] -> True`; `function_name`
  `[2, 2] -> True`.

### Hole 2: one argument changed, the other stayed fixed

After the distinct-root fix, `boundary_limit` still read `fixed_general`. The
missed case was all four generated cases: they changed only `hours` and kept
`limit = 8`. With `hours != limit`, the fitted fallback `hours < limit` gives
the same answer as `hours <= limit`, so the fixed set was never hit.

Generator fix: each root now changes one path per argument slot. For
`is_within(hours, limit)`, both arguments move, so the boundary lands on new
pairs such as `[-3, -3]` and `[3, 3]`. After this fix the same fitted patch
reads `fixed_fitted`, with all four cases failing.

After the final generator change, all 26 rows with the hand fix injected through
the same `evaluate_row` path read `fixed_general` (26/26, no skips).

## What tier 4 still cannot catch

- **A fix that fits the whole defect class shape.** A fix can pass all four
  generated shapes and still fail on another defect class, a different code
  structure, or a deeper input condition. Tier 4 tests four variations of the
  same row, not the whole class.
- **A fix fitted to this team's style of code.** The generated cases keep the
  same repository layout, module names, test style, naming habits and hand-fix
  style. A fix that relies on this team's conventions can still pass.
- **A fix fitted to every generated input value.** The four roots are
  deterministic. A fix that hardcodes the original inputs, the fresh inputs,
  the old mutation inputs and all four tier 4 roots can still read
  `fixed_general`. Tier 4 raises the cost of a fitted fix; it is not a proof
  against an attacker who knows the tested values.
- The expected values come from this team's hand-fix oracle. If the hand fix is
  wrong for an untested input, tier 4 repeats that error.
- `variable_name` only changes test-local variable names. `function_name` is a
  repo-wide name rewrite. `call_site_position` moves calls to helpers in the
  same test module. These are bounded shapes, not independent repositories.
- Rows with unsupported assertion shapes or no safe literal mutation get
  `mutation_skipped`, which still counts as fixed in the existing totals with a
  separate skipped count. This is not proof of generalization.
- All 26 rows were built by the same team and are not third-party evidence.
  Tier 4 raises the cost of a fitted fix; it does not make the holdout
  independent.
