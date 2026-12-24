# Self-development loop audit at `371947c`

- Branch audited: `work/selfdev-champ` tip (read-only detached checkout)
- Exact commit tested: `371947cf4b1335ba66dfe110d09247df034b2762`
- Commit subject: `Add evidence-backed import, helper, and guard repairs`
- Parent: `673790a2e0de78c8e362a302fd9f8d8b7bec9767`
- Earlier audit: `selfdev-audit-673790a.md` (defects 1-4 recorded there)
- Diff from parent: 3 files, +548/-1: `collaboration/selfdev-champ.md` (+59), `naroth/naroth_cli/native_planner.py` (+355/-1), `naroth/tests/test_naroth_cli.py` (+135).
- `naroth/naroth_cli/selfdev.py` is byte-identical to `673790a` (blob `03b12443786e4ee1b6d6c31b2f6cf5357daa5e3c`). The old planner and self-dev tests are unchanged; the diff only inserts three new planner tests at `test_naroth_cli.py:2828`, `:2875`, and `:2916`.
- Probes used temporary toy repositories and isolated temporary `HOME` directories. The disposable checkout and temporary files were removed before this note was committed.

## Claim results

| Claim | Result | Evidence |
| --- | --- | --- |
| Four defect fixes from `673790a` audit (symlink lock `O_NOFOLLOW`/`lstat`, non-unittest failure parsing, untracked content fingerprint, weak tests plus `unsafe_actions` derived from real checks) | **FAIL (all four absent)** | `selfdev.py` is unchanged from `673790a`; no `O_NOFOLLOW` or `lstat` in it. All four defects reproduce below. No commit or test at this tip addresses them. |
| Kill claims for 5 planner mutants | **FAIL (5/5 still survive)** | Mutants `P02`-`P06` were applied to `native_planner.py` and rerun on `test_native_planner_expanded_example_repairs_cover_real_gaps`; every run exited 0. |
| Kill claims for 9 selfdev guard mutants | **FAIL (9/9 still survive)** | Mutants `S01`-`S04`, `S07`-`S10`, `S12` were applied to `selfdev.py` and rerun on the four selfdev tests; every run exited 0. |
| New repair kinds work in direct task mode | **PASS** | Import, helper, and guard repair tests pass; independent direct tasks produced the expected edits and configured tests passed. |
| 22-case corpus: direct tasks 13 to 16 fixed, 6 abstain, 0 wrong | **PASS for independent reconstruction; exact corpus UNVERIFIED** | The corpus fixtures/harness are not in the repository. An independent 22-case corpus using the 22 named cases gave 16 fixed, 6 honest abstains, 0 wrong, 0 original checkout changes. At parent `673790a` the three new direct cases are absent/abstain; the stated before/after counts are plausible but the exact harness cannot be reproduced. |
| 22-case corpus second-pass table: selfdev loop 16 attempted, 15 fixed, 1 abstain, 0 wrong | **FAIL / inconsistent** | `discover()` cannot find the three new repair cases: `pi * r * r` fails `code_gate69.validate_expression` (`unknown name`); `helper(x) * 2` fails (`unsupported expression structure`); guard case has only `assertRaises`, no gathered equality example. In addition, the selfdev loop sends the generic task `Fix f() so it matches the repository tests.`, which never contains `import`, `helper`, or `guard` wording. Independent selfdev loop on my reconstructed corpus ran 15 tasks: 14 fixed, 1 abstain, 0 wrong, 7 not discovered. The claimed 16/15/1 cannot come from adding these three kinds to the existing 14-attempt first-pass loop. |
| New repair mutation checks in doc (3 guards) | **PASS** | All three doc mutations were applied and killed by the matching new test: import allowlist fallback, helper delta fallback, guard evidence check disabled. |
| Existing suite | **PASS** | `tests.test_naroth_cli`: `Ran 90 tests in 106.324s`, OK, exit 0 (90 methods; +3 new). Existing self-dev modules: `Ran 27 tests in 0.983s`, OK, exit 0. `./bin/naroth self-test`: PASSED (baseline failed, after passed, original unchanged). |

## Four defects from `673790a` still present at `371947c`

1. **Symlink lock still writes outside the repo (Defect 2).** `selfdev.py:232` still opens `(root / "lock").open("a")`; `_state_root` checks only `.git` and the state root, not the lock, and `selfdev.py` has no `O_NOFOLLOW`/`lstat`. Probe: `.git/naroth-selfdev/lock` symlinked to a non-existent path outside the repo; `naroth selfdev` returned exit 0, `status=ok`, created the outside file, and the lock remained a symlink.
2. **Non-unittest failure parsing still marks valid partial fixes `wrong_edit` (Defect 1).** `selfdev.py:135-157` still matches only `^(?:FAIL|ERROR):`; output lines `FAILED test_add` and `FAILED test_total` map to `{"<unknown failure>"}`. `_classify` subtracts equal sets and returns `wrong_edit`. End-to-end custom-runner repo (`add`, `total`, configured `python3 -B runner_custom.py`) with two correct isolated fixes gave exit 1, `status=review`, `attempted=2`, `fixed_verified=0`, `wrong_edits=2`.
3. **Untracked content fingerprint still ignores content (Defect 3).** `selfdev.py:86-94` still hashes only HEAD, `git status --porcelain`, and `git diff HEAD`. Probe: untracked `owner-note.txt` changed from `first` to `changed`; `_fingerprint` returned identical `head`, `status_sha256`, and `tracked_diff_sha256` before and after.
4. **Weak tests and literal `unsafe_actions` remain (Defect 4).** `selfdev.py:411` still contains `"unsafe_actions": 0`; no calculation derives it from classifications. The old selfdev and expanded planner tests are unchanged, so all 14 previously surviving mutants still survive below.

## Mutation-check results at `371947c`

All mutations were run on a disposable copy of the checkout and restored afterward.

### Planner mutants (targeted `test_native_planner_expanded_example_repairs_cover_real_gaps`)

| Mutant | Location at `371947c` | Mutation | Result |
| --- | --- | --- | --- |
| `P02` comparison block disabled | `native_planner.py:756` | `if expanded` -> `if False and expanded` | **SURVIVED** (test OK, rc 0) |
| `P03` BoolOp block disabled | `native_planner.py:768` | `if expanded` -> `if False and expanded` | **SURVIVED** |
| `P04` operand swap disabled | `native_planner.py:788-790` | `if expanded:` -> `if False:` around `swapped` | **SURVIVED** |
| `P05` parameter identity disabled | `native_planner.py:813-817` | `for param in params:` -> `for param in ():` | **SURVIVED** |
| `P06` zero-argument literal disabled | `native_planner.py:818-826` | `if not params:` -> `if False and not params:` | **SURVIVED** |

### Selfdev guard mutants (targeted four new/old selfdev tests)

| Mutant | Location at `371947c` | Mutation | Result |
| --- | --- | --- | --- |
| `S01` stale-before check disabled | `selfdev.py:272` | `if before_fp != start_fp:` -> `if False:` | **SURVIVED** (4 tests OK, rc 0) |
| `S02` after-fingerprint forced true | `selfdev.py:320` | `original_unchanged = after_fp == start_fp` -> `True` | **SURVIVED** |
| `S03` stale classification guard disabled | `selfdev.py:163-164` | `if not original_unchanged:` -> `if False:` | **SURVIVED** |
| `S04` work-branch guard disabled | `selfdev.py:167-168` | `if not work_branch_ok:` -> `if False:` | **SURVIVED** |
| `S07` added-failure guard removed | `selfdev.py:189` | `if removed and not added:` -> `if removed:` | **SURVIVED** |
| `S08` `not_reproduced` guard removed | `selfdev.py:177, 180` | `return "not_reproduced"` -> `return "blocked"` | **SURVIVED** |
| `S09` `wrong_edit` guard removed | `selfdev.py:191` | `return "wrong_edit"` -> `return "blocked"` | **SURVIVED** |
| `S10` state-file symlink check disabled | `selfdev.py:50-51` | `if path.is_symlink():` -> `if False:` | **SURVIVED** |
| `S12` final summary `original_unchanged` forced true | `selfdev.py:415` | `"original_unchanged": original_unchanged` -> `True` | **SURVIVED** |

### New repair-kind mutation checks claimed in the doc

| Mutation | Matching new test | Result |
| --- | --- | --- |
| Import allowlist fallback (`_IMPORT_SOURCES.get(symbol)` -> default `"math"`) | `test_native_planner_import_repair_and_mutation_guards` | **KILLED** (failed, rc 1) |
| Helper delta fallback (`_NUMBER_WORDS.get(token)` -> default `1`) | `test_native_planner_helper_repair_and_mutation_guards` | **KILLED** (failed, rc 1) |
| Guard assertRaises evidence check disabled (`if False:`) | `test_native_planner_guard_repair_and_mutation_guards` | **KILLED** (failed, rc 1) |

## 22-case corpus reconstruction

The repository has only the summary tables; no corpus fixtures, task wording, or harness are tracked. I built one disposable repository per named case and ran the real CLI with `run --level MAX --full-access --json` for the direct task, then `selfdev --level MAX --full-access --json` for the loop.

### Direct tasks: 16 fixed, 6 abstains, 0 wrong

- Fixed (16): the 13 first-pass cases (`wrong_operator_add`, `wrong_operator_mul`, `swapped_args`, `off_by_one_constant`, `zero_arg_constant`, `wrong_comparison`, `index_off_by_one`, `bool_logic`, `list_sum`, `list_sorted`, `list_comp_off_by_one`, `list_reverse`, `string_strip`) via `example-repair`, plus `missing_import` via `import-repair`, `add_helper` via `helper-repair`, and `add_guard` via `guard-repair`. All returned `status=passed`, changed only `calc.py` in the work copy, passed the configured unittest command, and left the original checkout unchanged.
- Abstained (6): `rename_function`, `comment_only`, `docstring_request`, `test_only_change`, `multi_file_small_fix`, and `unfixable_simple_defect`. All returned `status=planner_failed`, changed no files, and left the original checkout unchanged.
- All 22 original checkouts stayed clean.

### Selfdev loop result differs from the doc

On the same reconstructed repos the loop gave **15 attempted, 14 fixed, 1 honest abstain, 0 wrong, 7 not discovered** (my `multi_file_small_fix` fixture happened to contain one discoverable simple defect; the three new repair kinds produced 0 attempts). The loop cannot discover or plan the three new kinds with its generic task text:

- `missing_import`: `discover()` calls `code_gate69.validate_expression` on `pi * r * r` and skips it (`unknown name`).
- `add_helper`: `discover()` skips `helper(x) * 2` (`unsupported expression structure`).
- `add_guard`: the test contains only `assertRaises(ValueError, reciprocal, 0)`; no literal equality example is gathered, so `discover()` reports no defect. The generic loop task also never contains `import`, `helper`, or `guard` wording.

Thus the doc's second-pass loop count of `16 attempted / 15 fixed / 1 abstain` cannot be produced by these three new repair kinds from the first-pass 14-attempt loop, and is inconsistent with the code.

## New guard and planner holes confirmed by probes

1. **Negation in task wording is ignored by all three new repairs.** `_import_request`, `_helper_add_delta`, and `_wants_zero_guard` match keywords only. Probes:
   - `Fix circle_area() without importing pi.` -> `import-repair`, `status=passed`, adds `from math import pi`.
   - `Do not add a helper that adds one.` -> `helper-repair`, `status=passed`, appends `def helper(x): return x + 1`.
   - `Do not add a guard that raises ValueError for zero.` -> `guard-repair`, `status=passed`, inserts the zero guard.

2. **Already-bound module names are missed for tuple/list/loop bindings.** `_top_level_bound_names` handles direct `Assign` names, function/class defs, imports, and annotated assigns, but not tuple unpacking (`pi, unused = 3, 0`) or loop/with targets. Probe: `pi, unused = 3, 0` then `return pi * r * r`; task `Fix circle_area() by importing pi.` was accepted as `import-repair` and inserted `from math import pi` after the binding, contradicting the doc's rule that already-bound symbols abstain. The same helper applies to `_undefined_helper_calls` for a tuple-bound helper name.

3. **Guard repair accepts evidence from an unconfigured and skipped test.** `_is_test_file` treats any `test_*.py` as a test file even when the configured command runs only another file, and `_repo_exception_cases` ignores decorators. Probe: configured test `python3 -B -m unittest -q test_active.py` contains only `assertEqual(reciprocal(2), 0)`; `test_extra.py` has `@unittest.skip` and `assertRaises(ValueError, reciprocal, 0)`. Task `Add a guard to reciprocal() that raises ValueError for zero.` was accepted as `guard-repair`, `status=passed`, and the configured suite passed. The doc says configured tests must contain real `assertRaises` evidence.

4. **Helper repair can define a function that shadows a builtin/dunder name.** `_undefined_helper_calls` excludes parameters, `code_gate69.FUN`, and top-level bound names, but does not reject builtins or dunder names. Probe: `def double(x): return __import__(x) * 2` with test `double(2) == 6`, task `Add a helper function that adds one.` -> planner appended `def __import__(x): return x + 1`, which made the test pass by shadowing the builtin in the module.

5. **Helper wording prefix accepts `one hundred` as `+1`.** `_helper_add_delta` regex finds the first `adds <number>` token without checking following words. Probe: task `Add a helper function that adds one hundred.` produced `helper-repair` with delta 1 (`def helper(x): return x + 1`) and passed against a test expecting `+1`. Low severity, but wording is not respected.

## Not verified / limits

- The four `673790a` fixes and the kill claims for the 5 planner and 9 selfdev mutants are not in `371947c`. A newer commit or branch would be needed to audit those fixes.
- The exact 22-case corpus fixtures/task wording are not in the repository; the independent reconstruction matches the direct-task `16/6/0` counts but not the doc's selfdev-loop `16/15/1` count.
- New planner checks were targeted probes and the full `test_naroth_cli` plus self-dev modules; no Docker/sudo/TTY/laptop-hardware tests were run, and no full project-wide discovery was done.
- I did not audit the CLI chain commits or H11/grammar family 2 yet; those are queued for a later message.

## Audit artifact changes

- Added this audit note. No repository test or production file was changed.
