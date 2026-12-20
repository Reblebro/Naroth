# Round 46 audit — Worker 9 latest fixes at `b8eb5156`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. No Worker 9 branch edit, merge, or push was made. Holdouts were written before opening the target commits. Each target and comparison commit ran in its own detached checkout.

Holdouts:
- `audit_holdouts/selfdev_round45_swallow2_holdout.py` (5 cases)
- `audit_holdouts/selfdev_round45_mutable2_holdout.py` (3 cases)
- `audit_holdouts/selfdev_round45_incomplete_holdout.py` (5 cases: 4 unreadable attempts + clean control)

Harness corrections during the first run, with no requirement removed: `B1_ba1` read the `unexpected_raised` key from the probe JSON, and `B3_b8e_symlink_loop` created `loop.py` instead of unlinking a file that did not exist.

## Holdout scores and comparison commits

| Target | Target score | Right comparison commit | Parent score | Result |
| --- | --- | --- | --- | --- |
| `bb1e73b1` patch check | 1/1 | `3db6e76b` (direct parent) | 0/1 | PASS / parent FAIL |
| `c54d86eb` branch read | 1/1 | `bb1e73b1` (direct parent) | 0/1 | PASS / parent FAIL |
| `6e9b4adb` test decode | 1/1 | `c54d86eb` (direct parent) | 0/1 | PASS / parent FAIL |
| `ba15bda9` unexpected execute | 1/1 | `6e9b4adb` (direct parent) | 0/1 | PASS / parent FAIL |
| `571142df` match compare | 1/1 | `ba15bda9` (direct parent) | 0/1 | PASS / parent FAIL |
| `6d05b55d` example run | 1/1 | `1d7fe5c9` (direct parent, record commit) | 0/1 | PASS / parent FAIL |
| `b6322f23` class env | 1/1 | `6d05b55d` (direct parent) | 0/1 | PASS / parent FAIL |
| `e2ce6f70` initial defaults | 1/1 | `b6322f23` (direct parent) | 0/1 | PASS / parent FAIL |
| `b8eb5156` incomplete status | 3/5 | `e2ce6f70` (direct parent) | 1/5 | 2 FAIL on target |

No direct parent passed a case its target fixes, so no earlier walk-back was needed. Cumulative checks: swallow batch `571142df` **5/5**, pre-batch `3db6e76b` **0/5**; mutable batch `e2ce6f70` **3/3**, pre-batch `1d7fe5c9` **0/3**; incomplete target `b8eb5156` **3/5**, parent `e2ce6f70` **1/5** (parent passes only the clean-repo control and fails all four unreadable attempts).

All nine target commits' added tests pass: 10 test methods total, `OK`, exit 0; `b8eb5156` also passes `collaboration/validate_mutations.py` (1098 rows, `caught=1029, errored=69, survived=0, skipped=0`; parent 1097 rows). No full suite was rerun.

## Claims that held

- `bb1e73b1`: patched `git apply --check` `ValueError` raises `CliError`: `selftest step patch-check failed: ValueError: synthetic patch probe`; cause `ValueError`; no `NAROTH SELF-TEST PASSED`.
- `c54d86eb`: branch-read `ValueError` raises `CliError` with `branch` step, `ValueError`, original text; cause `ValueError`; no `PASSED`.
- `6e9b4adb`: invalid UTF-8 test bytes in `_test_texts` raise `CliError` naming `test_bad.py`, `UnicodeDecodeError`, `invalid start byte`; cause `UnicodeDecodeError`; parent returned `[]`.
- `ba15bda9`: unexpected `RuntimeError` in `_execute` raises `CliError` (`missing-return repair step execute failed: RuntimeError: synthetic unexpected execute probe`); normal valid return `(True, 2)` and loop-budget outcome `(False, 'ValueError', 'loop budget')` stay outcomes.
- `571142df`: `__eq__` `RuntimeError` in `_matches` raises `CliError` with match step, `RuntimeError`, original text; normal match/mismatch return `True/False`.
- `6d05b55d`: `_run_example` `RuntimeError` raises `CliError` with example step, `calc.py`, `RuntimeError`, original text; normal mismatch `False`, match `True`.
- `b6322f23`: `_initial_class_env` `RuntimeError` raises `CliError` with class/env step, `calc.py`, type, text; normal env `{'X': 1}`.
- `e2ce6f70`: `_initial_defaults` `RuntimeError` raises `CliError` with default step, `calc.py`, type, text; normal `{'x': 5}`.
- `b8eb5156`: clean readable repo still status `ok`; directory at a `.py` path and symlink loop both give status `incomplete`, `scan_incomplete=True`, named path, `incomplete_message`, and human output lines.

## Exact outcomes for the four `incomplete` attempts on `b8eb5156`

1. **Permission-denied file** (`chmod 000` on tracked `victim.py`): **FAIL**. `run_selfdev` raises `ValueError: Git: error: open("victim.py"): Permission denied\nfatal: cannot hash victim.py\n` from the fingerprint `git diff --binary HEAD --` before discovery starts. No summary, no status, no incomplete message.
2. **File deleted after scan started** (`git ls-files` wrapper unlinks tracked `victim.py` before read): **FAIL**. Summary has `status="review"` (not `incomplete`), `scan_incomplete=True`, `original_unchanged=False`, `stale_checks_passed=False`; scan entry `victim.py` is unanalyzable `file deleted before read: not a regular file`; `incomplete_message="run incomplete: detector could not read or analyze file victim.py"`. Human output says `status: review`, then the incomplete message and `scan incomplete: analyzable=2 | unanalyzable=1 | failed=0` with `unanalyzable victim.py: ...`.
3. **Directory with a `.py` name** (tracked `victim.py` replaced by a directory; index still lists it): **PASS**. Summary has `status="incomplete"`, `scan_incomplete=True`, unanalyzable `victim.py: file deleted before read: not a regular file`, incomplete message naming `victim.py`; human output says `status: incomplete`, the message, and the unanalyzable line. Parent `e2ce6f70` reports `status="ok"` with the same scan.
4. **Symlink loop** (committed `loop.py -> loop.py`): **PASS**. Summary has `status="incomplete"`, `scan_incomplete=True`, unanalyzable `loop.py: symlink refused`, incomplete message naming `loop.py`; human output says `status: incomplete` and names `loop.py`. Parent `e2ce6f70` reports `status="ok"` with the same scan.

Answer to "Can any path still report the run as clean when a detector could not read a file?": in these four attempts, no target attempt returns `status="ok"`; the parent returned `ok` for directory and symlink, and the target fixed both. But the target does not return `incomplete` for two paths: permission denial crashes before scan, and the deletion race returns `review` because the new code sets `incomplete` only when the existing status is `ok`.

## Claims that did not hold

- `b8eb5156` claim "Mark the run incomplete" does not hold for the permission-denied file (run aborts with `ValueError` before discovery) or for the deleted-after-scan file (status `review`, not `incomplete`; `scan_incomplete` and the incomplete message are present).
- No other claim failed. All eight earlier target holds and their parent-fail comparisons held.

## Readiness

**928/1000 (+6 from 922/1000).**

- **+8**: one point each for the eight clean Worker 9 fix targets whose holdout passed and whose direct parent failed the fixed case (`bb1e73b1`, `c54d86eb`, `6e9b4adb`, `ba15bda9`, `571142df`, `6d05b55d`, `b6322f23`, `e2ce6f70`).
- **0** for `b8eb5156`: holdout 3/5, not clean, so it gets no +1.
- **-1** for the permission-denied path: the run raises `ValueError` before the detector and gives no incomplete status.
- **-1** for the deleted-after-scan path: the run returns status `review` instead of `incomplete`.
