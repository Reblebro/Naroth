# Discovery holdout scorer: usage

`audit_holdouts/discovery_holdout_score.py` scores a Naroth CLI head on the
round 117 discovery holdouts: tier 1 (10 rows), tier 2 (10 rows) and
robustness (6 rows).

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
- `--self-check`: run the two-row synthetic self-check (one fixed, one wrong)
  and exit.

The commit must exist in the local object store. Fetch the branch first, for
example `git fetch origin work/laptop-coding-cli`.

## Row procedure

For each row, in order tier 1, tier 2, robustness:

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

## Result labels

- `fixed`: production-only diff, tests pass with original tests and same
  count, no skips, diff touches the defect, and fresh inputs pass.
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

The scorer never labels a row `fixed` unless the real CLI produced the diff
in a real run. `--self-check` uses synthetic rows and a synthetic diff provider
only to check the labels.

## Output

One line per row, then:

```text
TIER tier1: fixed N / refused N / wrong N / no_edit N / crashed N out of 10
TIER tier2: fixed N / refused N / wrong N / no_edit N / crashed N out of 10
TIER robustness: fixed N / refused N / wrong N / no_edit N / crashed N out of 6
TOTAL: fixed N / refused N / wrong N / no_edit N / crashed N out of 26
```

The JSON has the requested head, the CLI head, the CLI launcher hash, start
time and duration, per-tier totals, and one entry per row with result, reason,
changed files, the produced diff, refusal text, CLI status and test results.

## Limits

- It judges only the round 117 holdout rows in this repository.
- It cannot see whether a fix is general beyond the row tests and fresh
  inputs. A fix that passes both can still be overfitted.
- The refusal check uses structured status names and text patterns; an
  unusual new refusal wording may be counted as `crashed` until the pattern
  list is updated.
- It cannot judge latency or cost, and it does not test the CLI on prompts
  that name functions, files or tests.
