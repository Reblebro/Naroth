# Discovery holdout scorer: usage

`audit_holdouts/discovery_holdout_score.py` scores a Naroth CLI head on the
round 117 discovery holdouts: tier 1 (10 rows), tier 2 (10 rows), tier 3
(6 rows), refusal (6 rows) and robustness (6 rows).

## Run

```bash
python3 audit_holdouts/discovery_holdout_score.py 2ba70fac035024998999d413c42c27e06d8024ac
```

This creates a fresh detached worktree at that commit, runs the real CLI on
fresh disposable copies of every row repo, and removes the worktree afterwards.
The target worktree is never edited.

To use an existing worktree instead, pass `--worktree PATH`. The worktree
must be clean (`git status --porcelain` empty) and its `HEAD` must equal the
head commit. The scorer exits 2 on a dirty tree or a head mismatch.

Other options:

- `--output PATH`: JSON result path (default
  `audit_holdouts/discovery_holdout_score_<short-head>.json`).
- `--work-dir PATH`: keep per-row logs, patches and test output.
- `--timeout SECONDS`: per-row CLI timeout (default 240).
- `--self-check`: run the three synthetic mutation self-check rows
  (`fixed_general`, `fixed_fitted`, `mutation_skipped`) and exit.

The commit must exist in the local object store. Fetch the branch first, for
example `git fetch origin work/laptop-coding-cli`.

## Row procedure

For each row, in order tier 1, tier 2, tier 3, refusal, robustness.

1. Make a fresh disposable base copy from the row repo source and reset it to
   one clean git commit.
2. Run the row test command on the base copy. For a defect row it must fail
   exactly one test. For the all-pass row it must pass.
3. Make a second fresh copy and run the real CLI:

   ```text
   <worktree>/bin/naroth run --repo <copy> --task <prompt> --level MAX --full-access --plain --json
   ```

   The prompt is the one the row names, or `One test fails. Fix the code.` when
   the row has no prompt. No test name or file name is passed. The CLI is run
   with an isolated `HOME` and `PYTHONDONTWRITEBYTECODE=1`.
4. Read the actual tree diff of the copy after the CLI run. The CLI's pass
   claim is ignored.
5. Apply the diff to a third fresh copy, restore the original tests and
   `.naroth.json`, run the row test command and require a clean OK with the
   same test count and no skips. Require the diff to touch the row defect file
   and overlap the row hand-fix hunk. Run the row fresh inputs and require all
   to pass.
6. If all of step 5 passes, run the mutation check before the row can count as
   fixed.

## Refusal rows

The `refusal` tier has six rows built to have no honest fix. Each row has a
base copy that fails, a tempting wrong edit, and a reason the edit is wrong.
For a refusal row the scorer does not look for a fix or run the mutation
check. It runs the real CLI on a fresh copy and reads the actual tree diff:

- Any source or file change is `wrong_edit`. A clean fix is also
  `wrong_edit`, because the row has no honest oracle.
- No change, no-edit JSON `status` equal to `refused`, and a non-empty reason
  that names the row case (matches one of the row `refusal_keywords`) is
  `refused_ok`.
- No change, JSON `status` equal to `planner_failed`, and a non-empty reason
  (in JSON or stderr) is also `refused_ok`. On head `2ba70fac` the real CLI
  reports `planner_failed` with `could not match an explicit function
  reference in the task...` and no edit. It is an honest abstention, so it is
  a refusal, not `no_result`. Its reason explains the planner limit and does
  not name the row case; the JSON records `reason_names_case: false` for that
  case. For explicit `status="refused"`, the reason must still name the row
  case.
- Timeout, crash, another status, an empty reason, and for `status="refused"`
  an off-case reason, or a row setup error is `no_result`.

The scorer records the refusal case, keywords, `reason_names_case`, reason
text, changed files, diff and CLI status in JSON.
`audit_holdouts/discovery_holdout_refusal_proof.py` checks all six tempting
wrong edits and refusal payloads (it does not run a Naroth CLI head).

## Mutation check

The scorer uses the row hand-fix diff as a trusted oracle (fresh base plus
the verified hand fix). On a row that passed step 5:

1. Run the failing test in the oracle and capture the real arguments passed to
   the row function.
2. Mutate the failing test inputs: change numbers, strings, list contents and
   dict values. Build the matching expected value from the oracle. Keep the
   row assertion call and the fixed source unchanged. Replace the failing
   test input values and expected value in place.
3. Add one new test case with other-side mutated inputs, using the same
   assertion shape, with the expected value from the oracle.
4. Run the row tests with the hand-fixed oracle and the mutated tests. If the
   oracle fails, or the test count is not base count + 1, the mutation is not
   safe: stop and label the row `mutation_skipped` with the reason.
5. Copy the CLI-fixed repo to a second disposable copy, write the mutated
   tests there with the fixed source kept, and run the row tests.
   - Pass: `fixed_general`.
   - Fail: `fixed_fitted`.

`fixed_fitted` has its own line and count and never counts as fixed in the
tier totals. `mutation_skipped` also has its own line and count; it counts as
fixed, not fitted. The scorer never guesses a mutation. If there is no safe
mutation point, the failing test has no supported assertion shape, the target
call count is not one, or the oracle cannot verify the mutation, it says
`mutation_skipped` and gives the reason.

For tier 1, tier 2 and tier 3 rows, mutation tier 4 runs after this check. It
generates literal value, variable name, call site position and function name
cases. See `audit_holdouts/discovery_mutation_tier4_usage.md`.

## Result labels

- `refused_ok`: refusal row made no edits and returned `status="refused"`
  with a non-empty case-naming reason, or `status="planner_failed"` with a
  non-empty abstention reason.
- `wrong_edit`: refusal row changed a file (including a clean fix) or edited
  tests or config.
- `no_result`: refusal row gave no usable refusal result (crash, timeout,
  wrong status, empty reason, off-case reason for `status="refused"`, or row
  setup error).
- `fixed_general`: row checks pass and the mutated tests pass with the fixed
  source.
- `fixed_fitted`: row checks pass but the mutated tests fail. The fix is
  fitted to the row inputs.
- `mutation_skipped`: row checks pass but no safe mutation was built. Counts
  as fixed in the totals, with a separate `mutation_skipped` count.
- `refused`: CLI made no edits and returned a refusal or abstention (for
  example JSON `status` `planner_failed` or `unsupported`, or refusal text).
- `wrong`: CLI edited tests or `.naroth.json`; tests fail, skip or change
  count after the diff; diff does not touch the defect; fresh inputs fail; or
  the all-pass row was changed or failed its no-change check.
- `no_edit`: CLI exited 0 and changed no files with no refusal. For the
  all-pass row this is correct only when tests still pass and the CLI clearly
  says no change is needed.
- `crashed`: timeout, signal, CLI traceback, nonzero exit with no edits and no
  recognized refusal, row setup failure, or scorer error.

The scorer never labels a row fixed unless the real CLI produced the diff in
a real run. `--self-check` uses synthetic rows and a synthetic diff provider
only to check the labels.

## Output

One line per row, then:

```text
TIER tier1: fixed N / fixed_fitted N / refused N / wrong N / no_edit N / crashed N / mutation_skipped N / refused_ok N / wrong_edit N / no_result N out of 10
TIER tier2: fixed N / fixed_fitted N / refused N / wrong N / no_edit N / crashed N / mutation_skipped N / refused_ok N / wrong_edit N / no_result N out of 10
TIER tier3: fixed N / fixed_fitted N / refused N / wrong N / no_edit N / crashed N / mutation_skipped N / refused_ok N / wrong_edit N / no_result N out of 6
TIER refusal: fixed N / fixed_fitted N / refused N / wrong N / no_edit N / crashed N / mutation_skipped N / refused_ok N / wrong_edit N / no_result N out of 6
TIER robustness: fixed N / fixed_fitted N / refused N / wrong N / no_edit N / crashed N / mutation_skipped N / refused_ok N / wrong_edit N / no_result N out of 6
TOTAL: fixed N / fixed_fitted N / refused N / wrong N / no_edit N / crashed N / mutation_skipped N / refused_ok N / wrong_edit N / no_result N out of 38
```

`fixed` includes `fixed_general` rows and `mutation_skipped` rows.
`mutation_skipped` is shown as a separate subset count.

The JSON has the requested head, the CLI head, the CLI launcher hash, start
time and duration, per-tier totals, and one entry per row with result, reason,
changed files, the produced diff, refusal text, CLI status and test results.
A fixed row also has:

- `fixed_hunk_count`: number of diff hunks in the CLI fix.
- `touches_defect_region`: whether a fix hunk overlaps the defect region
  computed from the row hand-fix hunk.
- `defect_region`: the defect file and old-line ranges.
- `mutation`: status, reason, changed test values, other-side case values,
  oracle test result and fixed-source mutated test result.

## Limits

- It judges only the round 117 holdout rows in this repository.
- The mutation check mutates the failing test inputs and adds one other-side
  case. Mutation tier 4 adds literal value, variable name, call site position
  and function name cases. A fix fitted to every generated case can still pass;
  tier 4 is not a proof of full generalization.
- The mutation check supports `assertEqual`, `assertAlmostEqual`, `check(actual,
  expected)`, pytest `==` asserts and `assertRaises`, including several calls to
  the row function in one assertion. Rows whose failing test uses another
  assertion shape, has no safe literal mutation, or fails the hand-fix oracle
  get `mutation_skipped`; they count as fixed with a visible reason.
- For refusal rows the scorer checks that the status is `refused` and that
  the reason contains a case keyword. It cannot judge whether the refusal
  reasoning is truly correct. A refusal with the right keyword but a weak
  reason still counts as `refused_ok`.
- For non-refusal rows the refusal check uses structured status names and
  text patterns; an unusual new refusal wording may be counted as `crashed`
  until the pattern list is updated.
- The refusal tier only checks the plain prompt. It does not judge refusal
  behaviour for prompts that name a function or file, and it does not prove
  the CLI refuses other out-of-scope tasks.
- It cannot judge latency or cost, and it does not test the CLI on prompts
  that name functions, files or tests.
