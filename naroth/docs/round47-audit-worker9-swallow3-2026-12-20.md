# Round 47 audit — Worker 9 swallowing batch at `70fd20dd`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. No Worker 9 branch edit, merge, or push was made. Holdout `audit_holdouts/selfdev_round47_swallow3_holdout.py` was written and compiled before any target checkout was created. Each target and comparison commit ran in its own detached checkout.

## Target

| Field | Value |
| --- | --- |
| Tip | `70fd20dd6aefae6bcc975e3a135613ab8c2f190c` (`Record dict-key finish and missing-return mute-failure results`) |
| Comparison base | `0013ac8ca0bfc8502f8fe69c0c1cb41d6bb294f3` |
| Covered commits | `a9ea0449`, `997bd0d6`, `d39641f7`, `68f1373e`, `6ebca908` |
| Diff | 5 files, +226/-18: `collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `naroth/naroth_cli/dict_key_missing.py`, `naroth/naroth_cli/missing_return_repair.py`, `naroth/tests/test_naroth_cli.py`; `git diff --check` clean |

## Holdout scores

Each commit case was run on its commit and its direct parent. No parent already held the fix, so no walk-back was needed.

| Commit | Case | Target score | Direct parent | Parent score | Result |
| --- | --- | --- | --- | --- | --- |
| `a9ea0449` dict-key request list | `SW1_a9ea_dict_request_list` | 1/1 | `0013ac8c` | 0/1 | PASS / parent FAIL |
| `997bd0d6` dict-key request read | `SW2_997_dict_request_read` | 1/1 | `a9ea0449` | 0/1 | PASS / parent FAIL |
| `d39641f7` missing-return dedupe | `SW3_d396_missing_return_dedupe` | 1/1 | `997bd0d6` | 0/1 | PASS / parent FAIL |
| `68f1373e` missing-return candidate apply | `SW4_68f_missing_return_candidate_apply` | 1/1 | `d39641f7` | 0/1 | PASS / parent FAIL |
| `6ebca908` missing-return request list | `SW5_6eb_missing_return_request_list` | 1/1 | `68f1373e` | 0/1 | PASS / parent FAIL |

- **Batch tip `70fd20dd`: 7/8 PASS**, exit 1. It fails `E2E_missing_return_read_failure_not_clean`.
- **Comparison base `0013ac8c`: 0/8 PASS**, exit 1. It fails all five commit cases and all three end-to-end cases.

### Passing commit cases

- `a9ea0449`: a TASK `git ls-files` failure raises coded `CliError` `dict-key-missing repair step request-list failed for <work>: OSError: synthetic request list failure`; direct parent returns `defects: []` with no error.
- `997bd0d6`: a TASK request read failure raises coded `CliError` `dict-key-missing repair step request-read failed for TASK.md: FileNotFoundError: synthetic request read failure`; direct parent returns `defects: []` with no error.
- `d39641f7`: an `ast.dump` failure in `_dedupe_exprs(entries, path)` raises coded `CliError` for `calc.py` with `RuntimeError: synthetic dedupe dump failure`; direct parent returns `[]`.
- `68f1373e`: an `_apply_change` failure in `_evaluate_candidates` raises coded `CliError` for `calc.py` with `RuntimeError: synthetic candidate apply failure`; direct parent returns the candidate results with the candidate skipped.
- `6ebca908`: a TASK `git ls-files` failure raises coded `CliError` `missing-return repair step request-list failed for <work>: OSError: synthetic request list failure`; direct parent returns `defects: []` with no error.

## Request failure claim

The earlier mutable-default fix at `d0125596` is already in the comparison base `0013ac8c`, so the end-to-end probes return `[]` from `mutable_default_argument._discover_request_defects`. This isolates the dict-key and missing-return modules covered by this batch. On an unmasked base run, mutable-default raises `CliError` first; the isolated base returns `status: ok, discovered: 0` for both probes.

- **`E2E_list_failure_not_clean` — PASS on tip, FAIL on base.** A work repo where `git ls-files` fails for TASK files raises `CliError` on `70fd20dd`: `missing-return repair step request-list failed for <repo>: OSError: synthetic e2e request list failure`. The isolated base reports `status: ok, discovered: 0, original_unchanged: true`.
- **`E2E_read_failure_not_clean` — PASS on tip, FAIL on base.** A request read failure after listing raises `CliError` on `70fd20dd`: `dict-key-missing repair step request-read failed for TASK.md: FileNotFoundError: synthetic e2e request read failure`. The isolated base reports `status: ok, discovered: 0, original_unchanged: true`.
- **Physical removal after listing on tip:** deleting `TASK.md` right after the real `git ls-files` makes `repo.safe_path` raise `ValueError: not a regular file`, which the tip wraps as `dict-key-missing repair step request-read failed for TASK.md: ValueError: not a regular file`; the run does not report clean.
- **`E2E_missing_return_read_failure_not_clean` — FAIL on tip and base.** A single TASK request read failure on the first request read, with later reads succeeding, is swallowed by `missing_return_repair.py` lines 1382-1383:

  ```python
  except (OSError, ValueError, UnicodeError):
      continue
  ```

  The tip selfdev run returns `status: ok`, `discovered: 0`, `attempted: 0`, `original_unchanged: true`, with human output `status: ok`. The probe used an empty `TASK.md` so other detectors found no defects and the swallowed read failure left a clean report. This is the remaining request-read gap named at `missing_return_repair.py:1382` in the target's shortened gap list.

## Other checks

- Ten focused target tests pass on `70fd20dd`: `Ran 10 tests in 0.263s`, `OK`, exit 0. This includes all five new coded-error tests, both detector proof tests, and the three unreadable-file incomplete tests.
- `python3 -B collaboration/validate_mutations.py` on the tip: `mutation record OK: 1108 rows`, `caught=1039, errored=69, survived=0, skipped=0`, exit 0.
- No full CLI suite and no full self-test were rerun. No target branch edit, merge, or push was made. Only `work/accuracy-auditor` is pushed.

## Claims that did not hold

- **"A request-file read failure must not let the run report clean."** It does not hold for the remaining missing-return request-read path at `missing_return_repair.py:1382-1383`. A single TASK read failure there is caught with `continue`; the run reports `status: ok`, `discovered: 0` clean.
- All five commit claims, their direct-parent failures, the detector proof tests, the unreadable-file incomplete tests, and the 1108-row validator claim held.

## Readiness

**931/1000 (+4 from 927/1000).**

- **+5**: one point for each clean fix commit (`a9ea0449`, `997bd0d6`, `d39641f7`, `68f1373e`, `6ebca908`); each holdout passed 1/1 and its direct parent failed 0/1.
- **-1**: the request-file read failure claim still does not hold for `missing_return_repair.py:1382-1383`; a single request read failure can still leave a selfdev run reporting `status: ok`, `discovered: 0` clean.
- **0**: the end-to-end list and persistent-read isolation cases confirm the new dict-key and missing-return list/read fixes, with no separate point beyond the five commit points.
