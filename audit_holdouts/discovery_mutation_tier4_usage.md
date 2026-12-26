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

Each case has an expected result from the hand-fix oracle before the fixed
source is run. The scorer records the inputs, the expected value and the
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
SELF-CHECK fixed_fitted: got fixed_fitted expected fixed_fitted (OK) tier4=fitted - row passes but tier 4 generated cases failed: tier 4 generated cases failed: literal_value, call_site_position, function_name
SELF-CHECK mutation_skipped: got mutation_skipped expected mutation_skipped (OK) tier4=skipped - tier 4 mutation skipped: failing test assertion shape not supported for tier 4
SELF-CHECK PASS
```

The fitted synthetic fix passes the original row inputs but fails the generated
literal, call-site and function-name cases. The skipped synthetic row uses an
unsupported `assertTrue` assertion shape.

## What tier 4 still cannot catch

- **A fix that fits the whole defect class shape.** A fix can pass all four
  generated shapes and still fail on another defect class, a different code
  structure, or a deeper input condition. Tier 4 tests four variations of the
  same row, not the whole class.
- **A fix fitted to this team's style of code.** The generated cases keep the
  same repository layout, module names, test style, naming habits and hand-fix
  style. A fix that relies on this team's conventions can still pass.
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
