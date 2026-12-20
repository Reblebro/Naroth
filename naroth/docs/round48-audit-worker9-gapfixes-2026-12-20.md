# Round 48 audit: Worker 9 round-46 fixes and gap-list batch

Date: 2026-12-20
Branch audited: `work/selfdev-champ`
Targets: `eb27631d` and `751992e9`
Comparison bases: `70fd20dd` (before round-46 fixes) and `eb27631d` (before the seven gap-list commits)

Holdouts were written before the target worktrees used for this audit:
`audit_holdouts/selfdev_round45_incomplete_holdout.py` (round 46 cases) and
`audit_holdouts/selfdev_round48_gapfix_holdout.py` (nine cases: seven commit
cases plus two request-read clean-report claim cases).

## Target 1: `eb27631d` (round-46 incomplete-scan fixes)

Exact round-45 holdout (permission denied, deleted after scan, directory with a
`.py` name, symlink loop, clean control):

- `70fd20dd`: 3/5. Permission denied crashed with `ValueError: 'Git: error:
  open("victim.py"): Permission denied...'`; deleted after scan returned
  `status='review'`, expected `incomplete`. Clean, directory and symlink passed.
- `68e851ae`: 4/5. Permission fixed; deleted after scan still `review`.
- `0607c870`: 5/5.
- `eb27631d`: 5/5. Permission denied no longer crashes and reports incomplete;
  deleted after scan reports `status='incomplete'`; directory `.py`, symlink loop
  and clean control pass.

Checks on `eb27631d`:

- Four named tests in `collaboration/selfdev-champ.md` pass:
  `test_selfdev_unreadable_tracked_permission_marks_run_incomplete`,
  `test_selfdev_deleted_after_scan_marks_run_incomplete`,
  `test_selfdev_directory_python_name_marks_run_incomplete`,
  `test_selfdev_symlink_loop_marks_run_incomplete`.
- `collaboration/validate_mutations.py`: 1110 rows, `caught=1041`,
  `errored=69`, `survived=0`, `skipped=0`.
- `git diff --check 70fd20dd eb27631d`: clean.
- `selfdev.py` has 851 lines at both `eb27631d` and `751992e9`; there is no
  `selfdev.py:1382`. The audited line is
  `naroth/naroth_cli/missing_return_repair.py:1382`.
- At `eb27631d`, `missing_return_repair.py:1382` is
  `except (OSError, ValueError, UnicodeError):` followed by `continue`. An
  end-to-end run whose `TASK.md` read fails specifically inside
  `missing_return_repair` returns `status='ok'`, `discovered=0`,
  `original_unchanged=true`, and reports clean. So at `eb27631d` this site still
  allows a clean report on a request read failure.

## Target 2: `751992e9` (seven commits from `7c5048a6` to `4463d705`)

Each commit passes its case and its direct parent fails it:

| Commit | Case | Commit | Direct parent |
| --- | --- | --- | --- |
| `7c5048a6` | SW1 missing-return request read | 1/1 | 0/1 (`eb27631d`) |
| `70eb375e` | SW2 off-by-one request list | 1/1 | 0/1 (`7c5048a6`) |
| `9f2bc675` | SW3 off-by-one request read | 1/1 | 0/1 (`70eb375e`) |
| `361b443d` | SW4 negative-index unexpected execute | 1/1 | 0/1 (`9f2bc675`) |
| `1e7f94e2` | SW5 negative-index match compare | 1/1 | 0/1 (`361b443d`) |
| `821b8a1b` | SW6 negative-index request list | 1/1 | 0/1 (`1e7f94e2`) |
| `4463d705` | SW7 negative-index request read | 1/1 | 0/1 (`821b8a1b`) |

Negative-index behavior:

- `361b443d`: normal outcomes are preserved as outcomes
  (`[True, "3"]`, loop `[False, "_LoopBound"]`, no-return
  `[False, "ValueError"]`) and did not raise. The unexpected execute error raises
  `CliError`.
- `1e7f94e2`: normal match results `[True, False, False]` are preserved. A
  comparison failure raises `CliError`, and could not be made to pass as a
  mismatch.

Full round-48 holdout scores:

- `751992e9`: 8/9. All seven commit cases pass. The missing-return-specific
  request-read claim passes; the overall request-read claim fails.
- `eb27631d`: 0/9. All seven commit cases fail, and both request-read claim
  cases fail.

Request-read claim details at `751992e9`:

- `missing_return_repair.py:1382` is fixed: line 1383 catches
  `(OSError, ValueError, UnicodeError) as exc` and lines 1384-1387 raise
  `CliError("missing-return repair step request-read failed...")`. A `TASK.md`
  read failure raised specifically inside `missing_return_repair` raises
  `CliError`, so this path no longer reports clean.
- The overall request-read claim still fails. In the full discover chain, the
  first `TASK.md` read is in legacy `native_planner._discover_request_defects`
  (`native_planner.py:1398-1410`). Its `except (OSError, ValueError,
  UnicodeError): continue` swallows that read failure (its `ls-files` failure
  also returns `[]`). A first request read failure in the full chain still lets
  `run_selfdev` return `status='ok'`, `discovered=0`,
  `original_unchanged=true`.
- The documented remaining `string_prefix_suffix.py:1350` and `:1363` request
  list/read swallows are also still present at `751992e9`.

Checks on `751992e9`:

- `collaboration/validate_mutations.py`: 1117 rows, `caught=1048`,
  `errored=69`, `survived=0`, `skipped=0`.
- Nine named tests (seven fix tests plus the negative-index and off-by-one
  detector tests) and the four round-46 selfdev tests pass.
- `git diff --check eb27631d 751992e9`: clean.

## Claims that did not hold

1. A request-file read failure must not let the run report clean: still fails at
   `751992e9` in the full chain through `native_planner.py:1398-1410` (first
   request read), and the `string_prefix_suffix.py:1350/:1363` swallows remain
   as documented.
2. The gap-list statement that only four `string_prefix_suffix.py` lines remain
   understates the remaining request-read gap: legacy
   `native_planner._discover_request_defects` still swallows request list and
   read failures and is the first request reader in the discover chain.
3. At `eb27631d` only, `missing_return_repair.py:1382` still allows a clean
   report on a missing-return request read failure. This is fixed later by
   `7c5048a6`; it was not fixed in `eb27631d`.

## Readiness

Previous readiness: 931/1000. New readiness: 939/1000.

- +2: `eb27631d` fixes both round-46 findings (permission denied no crash and
  deleted-after-scan reports `incomplete`); exact holdout 5/5.
- +7: seven gap-list commits each pass their case while the direct parent fails.
- -1: overall request-read failure still allows a clean report at `751992e9`
  through `native_planner.py:1398-1410` (not covered by the seven commits or the
  stated four-line gap list).
