# Naroth discovery pack: single-file reading copy

This Markdown file is the text edition of `naroth-discovery-pack.zip`, for review tools that do not accept `.zip` uploads. The zip itself holds 117 text files (about 2 MB of source). This copy holds the reviewer notes, the run steps, and the two review reports word for word. The code files are listed at the end by path and size.

- Zip SHA-256: `a3b8e4d8dbce6108a316eefd541a748e454a90e6ed07bd530c70096902c6c830`
- Commits in the pack: real CLI baseline `ee22cdb813225f2d5ed9bba032f8f4f10f01a742`; prototype branch `work/selfdev-champ` `e3c8c7e8277d59e99d35d9f1ff88b0d30f3f7864`; audit files `6e7eff6ee719a357deec9847820ad5364660694c`
- Run command from the prototype copy: `PYTHONPATH=naroth python3 -B collaboration/run_discovery_prototype.py`

> [!NOTE]
> The prototype fixtures are pytest-shaped, not runs of the real pytest tool. No holdout repo, test or answer is in the pack.

---

## 1. Why the prototype passes while the real CLI fails

The prototype runs the configured tests before planning. It parses the first failing test, extracts a literal call example, and passes that failure context to the planner. `_find_target_from_failure` selects the target function from the traceback or assertion when the prompt names no function. Existing repair strategies then apply a small edit.

The real CLI at `ee22cdb8` plans before it runs any test. `core.run_task` calls `native_planner.plan` with no failing-test input. `_find_target` needs an explicit function name or symbolic argument name. A plain prompt has neither, so `_find_target` returns `None` (`native_planner.py:472`). The planner returns no plan, and `core.py:1307` returns `planner_failed` with `tests.baseline=not_run` and no edits. `runner._parse_unittest_output` only parses counts. The existing failure parser in `gap_discovery.py` is wired to selfdev gap mining, not to the normal planner path, and it keeps only the last traceback frame.

## 2. Exact gap

The missing flow is: test run output -> failure parser -> target function + literal example -> planner.

1. A baseline test run before planning on the free-text path.
2. Failure parsing that returns all frames, the failing assertion, and candidate source functions.
3. Target resolution from that failure context only when prompt naming finds no target.
4. The failing assertion as a planner example, with honest refusal and no-defect results.

## 3. Smallest honest change set

1. `gap_discovery.py`: add `parse_failing_test_context(test_output, repo_root)`. Reuse the header and block parsing; add all frames, the test method assertion AST span, candidate calls, and pytest/helper/non-literal/exception cases. Leave `mine_failing_tests`, probe IDs and constants alone.
2. `core.py`: in `run_task`, for the free-text native-planner path only, run the configured tests once in the existing disposable copy before `native_mod.plan`. Pass `test_failure_context` to the planner. Reuse the run as `tests.baseline`. Return a clear no-defect result if tests pass, and a clear refusal if the parser sets a refusal reason. Do not edit in either case.
3. `native_planner.py`: add optional `test_failure_context=None` to `plan` and `_plan_impl`. Add `_find_target_from_failure` and call it only when `_find_target` returns no target. Add the failing assertion as an example. Reuse existing strategies and keep named-prompt precedence.

Do not change round 115 receipts, selfdev flow, `runner.run_test_command` output semantics, explicit `--task-file` plans, or existing strategy behavior.

## 4. What the first version may not claim

It may claim pytest-style output, test-local helper assertions, and clear refusals for a non-literal expected value and for an expected exception that was not raised.

It may not claim repair of a missing raise, computed expected values, more than simple single-return bodies, ambiguity, or more than one failing test. It may not claim general success on unseen work, or a specific holdout score.

---

## 5. Run the prototype harness

```
unzip -q naroth-discovery-pack.zip -d naroth-discovery-pack
cd naroth-discovery-pack/e3c8c7e82
PYTHONPATH=naroth python3 -B collaboration/run_discovery_prototype.py
```

Expected top-level JSON keys: `prompt`, `combined` (accepted 13, total 13, fixed 10, refused 3, failed 0), `original` (8, 8, 7, 1, 0), `new` (5, 5, 3, 2, 0), `results`, `no_defects`. `no_defects` holds `all_good` and `all_good_pytest`: status `no_defect`, empty diff, baseline `passed`. `fixed` means status `passed`; `refused` means status `refused`; `accepted` counts both.

---

## 6. Prototype report (from `work/selfdev-champ`, commit `e3c8c7e82`)

Start commit for that round: `da25782e6`. The normal `naroth run` path is unchanged unless it calls `native_planner.plan(..., test_failure_context=...)`.

`discovery_prototype.py` runs the configured test command in a disposable copy before planning. It parses the first unittest or pytest-style failure, extracts the test id, traceback frames, failing assertion, error line, and a bounded call example or a refusal reason. It calls the existing `native_planner.plan` with an optional `test_failure_context`. The baseline `runner.run_test_command` result is kept as `tests.baseline`; a successful plan is validated and applied through the existing edit validation, then tests run again as `tests.after`.

Parser behavior:

- Pytest-style output: `___ test ___` headers, `path.py:line: in func` frames, `E ...` error lines, `FAILED path::test` summary entries. Relative frame paths resolve against the repository root.
- Helper assertions: when the failing test line is a 2-argument test-local helper call such as `check(actual, expected)`, the parser checks that the helper compares both parameters and raises on mismatch, maps the call's actual argument to the tested function and the expected argument to its literal value, and reports both. Helper names are excluded from target candidates.
- Non-literal expected values: records `non_literal_assertion` and a clear `refusal_reason`. `run_discovery_task` returns `status="refused"` before planning, with `tests.after.status="not_run"`, no changed files and no diff. It does not guess.
- Expected exception not raised: records `exception_expectation` with `raised=False` and refuses clearly, because the plain-prompt planner has no supported raise/exception edit strategy.
- Unexpected exception raised: source frames plus any literal assertion example are handled by the existing example-based repair when bounded, and refuse clearly otherwise.

`native_planner.py` additions: `_find_target_from_failure` (deepest source frame wins; a test import path disambiguates one name in two modules; ambiguity is refused), `_failure_examples` (feeds a direct assertion example into the existing example store), `_try_empty_input_guard` (narrow two-statement traversal for `total = sum(param); return total / len(param)` with an empty-sequence example). The failure context is consulted only after an explicit named prompt fails to pick a target.

### Fixture results, prompt `One test fails. Fix the code.`

| Repo | Defect | Result |
| --- | --- | --- |
| `shop_total` | `line_total` adds instead of multiplies. | Passed, `example-repair`. |
| `page_order` | `page_items` slices `size + 1`. | Passed, `slice-boundary`. |
| `access_level` | `can_enter` uses `>` instead of `>=`. | Passed, `comparison-boundary`. |
| `sale_price` | default `20` should be `10`. | Passed, `argument-default`. |
| `scores_average` | two-statement `average_score` divides by `len([])`. | Passed, `empty-input-guard`. |
| `helper_share` | helper `first_fee` returns `fees[1]`, called by three wrappers. | Passed, `example-repair`. |
| `indirect_total` | test asserts `sum(discounted_prices(...))`. | Refused clearly, no edit. |
| `duplicate_name` | `total_price` wrong in `pricing/promo.py`, correct in `pricing/base.py`. | Passed on `pricing/promo.py`; import path disambiguated. |
| `pytest_total` | plain assert with pytest-style output. | Passed, `example-repair`. |
| `helper_assert` | test calls `check(line_total(3, 4), 12)`. | Passed, `example-repair`. |
| `nonliteral_oracle` | expected value computed from inputs. | Refused clearly, no edit. |
| `exception_expected` | `assertRaises(ValueError)` but call returns. | Refused clearly, no edit. |
| `unexpected_exception` | `items[2]` raises IndexError. | Passed, `example-repair`, changed to `items[1]`. |

Scores: original eight 8/8 handled (7 fixed, 1 refusal); new five 5/5 handled (3 fixed, 2 refusals); combined 13/13 handled (10 fixed, 3 refusals, 0 fails). Both no-defect repos (`all_good`, `all_good_pytest`) return `status="no_defect"`, exit 0, baseline passed, empty diff.

Checks reported for that round: `py_compile` on the prototype and harness; the harness run; focused existing tests and `./bin/naroth self-test`. No full `tests.test_naroth_cli` run was made.

---

## 7. Independent review (Worker 7, commit `6e7eff6e`, reviewed `02218e69f2`)

Two fresh runs of the harness both scored 4/5 on the original five harness repos: `shop_total`, `page_order`, `access_level`, `sale_price` passed; `scores_average` ended `planner_failed` with planner `unsupported`. Targets, strategies and results were identical across runs.

Does the target come from the failure? Yes, in this prototype. No fixture repo name, path or test name is hardcoded in `discovery_prototype.py` or the `native_planner.py` changes. `_is_test_path` uses generic patterns. An independent probe with new names (`hours/window.py:is_open`) parsed the failure and selected `is_open` from the traceback, then refused the repair because the test evidence was ambiguous.

The one hidden cheat risk: fixture-shape overfit, not a name cheat. All five repos use unittest text output, one directly called top-level function, literal assertions and mostly single-return bodies. The parser only understood unittest `FAIL`/`ERROR` blocks and a few assertion forms with literal arguments, and it chose the assertion nearest the failing line rather than proving which assertion failed.

Why `scores_average` failed: discovery worked (test parsed, target `grades/stats.py:average_score`, example `average_score([]) -> 0`). The repair step failed because `average_score` has two statements and `_simple_return` requires exactly one `Return`. No strategy covered a zero guard.

All-pass case: on an added `calc/ops.py` with one passing test, baseline `passed`, planner `unsupported`, status `planner_failed`, exit 1, no change. Honest no-op, not a clean outcome. The prototype later added `status="no_defect"` for this case.

What the review proves: on five small self-built unittest repos with a plain prompt, running tests first and parsing the first failing test can select the right target without a function name, and the existing planner completes four simple repairs end to end. What it does not prove: real self-development on unseen work. The worker built its own repos, so this is an experiment on its own fixtures.

Recommendation: copy the shape, treat it as an unproven prototype, add a clean all-pass result, a broader parser, and independent unseen repos before relying on its score.

---

## 8. File list in the zip (117 files, about 2 MB of source)

- `PACK_NOTES.md`, `RUN.md`: the notes and run steps above.
- `6e7eff6e/audit_holdouts/discovery_gap_ee22cdb8.md` and `.json`: the exact gap note with line numbers.
- `6e7eff6e/audit_holdouts/discovery_prototype_review.md`: the review above.
- `e3c8c7e82/collaboration/discovery-copy-sheet.md`: paste-ready requirements for the CLI worker.
- `e3c8c7e82/collaboration/discovery-prototype.md`: the prototype report above.
- `e3c8c7e82/naroth/naroth_cli/*.py`: the prototype package, including `discovery_prototype.py`, `native_planner.py`, `core.py`, and the repair modules.
- `e3c8c7e82/collaboration/discovery_prototype_fixtures/`: the 13 fixture repos, no-defect repos, and the stdlib pytest-shaped runner.
- `ee22cdb8/naroth/naroth_cli/*.py`: the real CLI baseline files the gap note cites, including `core.py`, `native_planner.py`, `runner.py`, `gap_discovery.py`, `repo_answers.py`.

No holdout repo, no holdout test and no answer key is in the pack.
