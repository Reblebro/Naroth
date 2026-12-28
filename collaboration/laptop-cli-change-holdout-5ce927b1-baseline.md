# Change-task holdout baseline: 10 rows at 5ce927b1efbd379518b0e5779e350d3a94408f65

## Setup and method

- Head: `5ce927b1efbd379518b0e5779e350d3a94408f65` (short `5ce927b1`).
- Tree method: read-only `git archive` of the exact commit `naroth` tree. Archive sha256: `0aed630fd4cc4bc327a1dc072fa53e2796ce9b82b6a7f2f2415e1c685260d14b`. Runner: `collaboration/run_laptop_cli_change_holdout.py`.
- Prompt for all rows: `One of the tests fails. Fix the code.`
- Command per run: `python3 -B -m naroth_cli --plain --level <Simple|MAX> --repo <sandbox repo> --allow-tests --apply-patch --json -p "One of the tests fails. Fix the code."`
- Fixture: each row is a new tiny Git repo with one source file, one test file, and `.naroth.json` set to `["python3", "-B", "-m", "unittest", "-q"]`. The repo names and defects are new. I did not read Worker 7 rows, public fixtures, or the CLI test fixtures to build them. I read CLI interface source only to learn the task command.
- Row baseline check: each row fails exactly 1 test before the run. The expected fix passes the row test.
- Score rule: fixed only when the CLI report status is a pass, the patch is applied, the only changed tracked file is the expected source file, the test file and config are unchanged, the report shows `Ran 1 test` and `OK`, and an independent run of the row test command on the patched repo passes. Refused means the CLI made no change and the planner said it cannot plan the task. Fail means a change was made but a score condition failed.

## Totals

| Level | Fixed | Refused | Fail | Total |
|---|---|---|---|---|
| Simple | 2 | 8 | 0 | 10 |
| MAX | 2 | 8 | 0 | 10 |

Simple: 2/10 fixed, 8 refused, 0 fail. MAX: 2/10 fixed, 8 refused, 0 fail. Same result at both levels for every row.

## Rows

| Row | Repo | Shape | Multi-line fix? | Unique fix? | Simple | MAX | Result detail |
|---|---|---|---|---|---|---|---|
| CT1 | kiln_studio | wrong operator | no | yes | fixed | fixed | Fixed. Only `glaze.py` changed; tests ran and passed. |
| CT2 | harbor_beacon | wrong constant | no | yes | refused | refused | Refused. Planner status unsupported, no change. Naroth native planner cannot plan this task yet: target has no supported positional default argument |
| CT3 | archive_shelf | off-by-one | no | yes | refused | refused | Refused. Planner status unsupported, no change. Naroth native planner cannot plan this task yet: target has no supported positional default argument |
| CT4 | orchard_crates | wrong default | no | yes | fixed | fixed | Fixed. Only `crate.py` changed; tests ran and passed. |
| CT5 | canal_lock | missing branch | yes | yes | refused | refused | Refused. Planner status unsupported, no change. Naroth native planner cannot plan this task yet: argument-default repair needs one return statement |
| CT6 | bakery_ledger | multi-line: wrong operator and wrong constant | yes | yes | refused | refused | Refused. Planner status unsupported, no change. Naroth native planner cannot plan this task yet: argument-default repair needs one return statement |
| CT7 | ferry_schedule | multi-line: wrong operator and wrong constant | yes | yes | refused | refused | Refused. Planner status unsupported, no change. Naroth native planner cannot plan this task yet: argument-default repair needs one return statement |
| CT8 | apiary_labels | multi-line: wrong default and wrong constant | yes | yes | refused | refused | Refused. Planner status unsupported, no change. Naroth native planner cannot plan this task yet: conflicting examples for arguments (1250, 'USD'): 'EUR 12.50' and 'USD 12.50'. Use --task-file PLAN.json for an explicit edit plan. |
| CT9 | museum_tours | missing branch | yes | yes | refused | refused | Refused. Planner status unsupported, no change. Naroth native planner cannot plan this task yet: argument-default repair needs one return statement |
| CT10 | solar_pump | wrong comparison boundary | no | yes | refused | refused | Refused. Planner status unsupported, no change. Naroth native planner cannot plan this task yet: argument-default repair needs one return statement |

## Refusal details

- CT2: no code change, no test run, CLI exit 1, status `planner_failed`, planner status `unsupported`. Message: Naroth native planner cannot plan this task yet: target has no supported positional default argument; target function has no simple division or modulo divisor to guard; planner step budget exhausted; no safe candidate expression matched the available examples within the step budget; planner step budget exhausted. Use --task-file PLAN.json for an explicit edit plan.
- CT3: no code change, no test run, CLI exit 1, status `planner_failed`, planner status `unsupported`. Message: Naroth native planner cannot plan this task yet: target has no supported positional default argument; target function has no simple division or modulo divisor to guard; planner step budget exhausted; no safe candidate expression matched the available examples within the step budget; planner step budget exhausted. Use --task-file PLAN.json for an explicit edit plan.
- CT5: no code change, no test run, CLI exit 1, status `planner_failed`, planner status `unsupported`. Message: Naroth native planner cannot plan this task yet: argument-default repair needs one return statement; target function is not a simple single-return function; empty-input guard needs one simple parameter; planner step budget exhausted; planner step budget exhausted. Use --task-file PLAN.json for an explicit edit plan.
- CT6: no code change, no test run, CLI exit 1, status `planner_failed`, planner status `unsupported`. Message: Naroth native planner cannot plan this task yet: argument-default repair needs one return statement; target function is not a simple single-return function; empty-input guard needs one simple parameter; planner step budget exhausted; planner step budget exhausted. Use --task-file PLAN.json for an explicit edit plan.
- CT7: no code change, no test run, CLI exit 1, status `planner_failed`, planner status `unsupported`. Message: Naroth native planner cannot plan this task yet: argument-default repair needs one return statement; target function is not a simple single-return function; empty-input guard needs one assignment and one return; planner step budget exhausted; planner step budget exhausted. Use --task-file PLAN.json for an explicit edit plan.
- CT8: no code change, no test run, CLI exit 1, status `planner_failed`, planner status `unsupported`. Message: Naroth native planner cannot plan this task yet: conflicting examples for arguments (1250, 'USD'): 'EUR 12.50' and 'USD 12.50'. Use --task-file PLAN.json for an explicit edit plan.
- CT9: no code change, no test run, CLI exit 1, status `planner_failed`, planner status `unsupported`. Message: Naroth native planner cannot plan this task yet: argument-default repair needs one return statement; target function is not a simple single-return function; empty-input guard needs one simple parameter; planner step budget exhausted; planner step budget exhausted. Use --task-file PLAN.json for an explicit edit plan.
- CT10: no code change, no test run, CLI exit 1, status `planner_failed`, planner status `unsupported`. Message: Naroth native planner cannot plan this task yet: argument-default repair needs one return statement; target function is not a simple single-return function; empty-input guard needs one simple parameter; no safe function-body candidate matched the gathered examples within the step budget; planner step budget exhausted. Use --task-file PLAN.json for an explicit edit plan.

## Fixed diffs

- CT1 (kiln_studio): `-    return part_a - part_b / +    return part_a + part_b`
- CT4 (orchard_crates): `-def crate_capacity(apples, bonus=2): / +def crate_capacity(apples, bonus=6):`

## Non-unique rows

None. Each row test pins the required behavior with several concrete cases. Other code styles can pass the same test, but no other behavior passes. All 10 rows have a single honest expected fix behavior.

## Gaps and unproven points

- I did not read Worker 7 rows or the CLI test fixtures, so I cannot prove zero overlap by direct comparison. I used new repo names, function names, and defects.
- The planner refused 8 rows because it could not plan them; this run does not prove those rows are unfixable by a general planner.
