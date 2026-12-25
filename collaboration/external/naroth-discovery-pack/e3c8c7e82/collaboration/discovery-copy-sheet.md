# Copy sheet for the CLI worker

Target: `work/laptop-coding-cli` (do not edit it from `work/selfdev-champ`).
Read `audit_holdouts/discovery_gap_ee22cdb8.md`; do not read any
`discovery_holdout_r117*` file or other audit holdout.

This sheet grew for the parser-overfit round. The first CLI version may claim
pytest-style output, test-local helper assertions, and clear refusals for
non-literal expected values and expected exceptions that were not raised. It must
not claim repairing missing raises or computed/indirect expected values.

## Files and functions

1. `naroth/naroth_cli/gap_discovery.py`
   - Add `parse_failing_test_context(test_output, repo_root) -> dict | None`.
   - Keep unittest parsing compatible (`FAIL:` / `ERROR:` headers, `File "...", line N, in fn`
     frames), then fall back to pytest-style parsing when no unittest block matches:
     - Header: `^_{3,}\s+(.+?)\s+_{3,}$` (for example `___ test_name ___`).
     - Frame: `path.py:line: in function` (function may be absent).
     - Error line: `E   SomeError: text` (strip the `E` marker).
     - Short summary: `FAILED path::test - text` when a frame lacks useful detail.
     - Resolve relative frame paths against `repo_root`; do not resolve them against
       the process working directory.
   - Return: `kind` (`FAIL`/`ERROR`), `test_method`, `test_id`, `frames` (all with
     resolved repo-relative `path`, `line`, `function`, `test` flag), `failing_assertion`,
     `error_line`, `example` (`{function, args, expected, source, assertion, module_path}`
     or `None`), `assertion_calls`, `target_candidates` in deepest-source-frame-first
     order, `exception_expectation`, and `refusal_reason`.
   - Resolve `example.module_path` from the test file's `from <module> import <name>`
     imports, so a duplicate function name selects the imported module.
   - For one-level wrappers, when the traceback's deepest source frame is a helper
     and the assertion calls a wrapper whose body is one `return helper(same args)`,
     propagate the example to the helper with the argument order mapped.
   - For an indirect assertion (`sum(f(x))`, `len(f(x))`, `sorted(f(x))`), record
     `assertion_calls` for target selection but leave `example` empty and set a
     refusal reason. Do not invent an element expected value from an aggregate expected value.

2. Pytest/helper/non-literal/exception parser details in `gap_discovery.py`
   - **Pytest plain assert**: find the test frame whose function equals the test
     method; read its source line; parse the test method AST and find the nearest
     `assert` compare with one `==` and a literal right side. Recover
     `actual_call(args) -> expected` as the example. Also accept `assert f(...)` as
     expected `True`, matching existing `assertTrue` handling.
   - **Helper assertion**: when the failing test line's AST is an `Expr(Call(Name(helper), 2 args))`
     and a helper function with that name is defined in the test file with two
     parameters, both parameters used in a `Compare`, and at least one `Assert` or
     `Raise` in the helper body: take the argument that is a direct function call as
     `actual`, and the other argument as `expected` only if it is a literal. Build
     the example from both; add the helper's own name nowhere in `assertion_calls`.
     If either side is non-literal, return no example and a non-literal refusal reason
     rather than guessing.
   - **Non-literal expected value**: leave `example=None`, keep `assertion_calls`
     if a direct call can be identified, set `non_literal_assertion` internally and
     a clear `refusal_reason` such as: `failing assertion does not expose a direct
     literal expected value; expected value is computed, aggregated, or indirect;
     refusing to guess an oracle`.
   - **Expected exception not raised**: a failing `with self.assertRaises(X)` or
     `with raises(X)` has the failure line inside/at the `with`; record
     `exception_expectation = {exception, raised: False, source}` and set a clear
     `refusal_reason`: the test expects `X` but the call returned without raising;
     no supported raise/exception edit strategy. Do not attempt an edit.
   - **Unexpected exception raised**: for an `ERROR`/traceback failure or a pytest
     block whose `E` line names an exception, collect source frames as usual and
     recover a literal assertion example from the test method if available. Use the
     normal example-based path; if no literal example exists, refuse with the same
     non-literal/generic reason.
   - If no example can be derived, always set an honest, specific `refusal_reason`;
     never pass `example=None` into planning as if an oracle existed.

3. `naroth/naroth_cli/core.py` (`run_task`, around `:1264` and baseline `:1372`)
   - For the free-text native-planner path only (`plan is None`, selection not
     `skipped`), run the configured test command once in the existing disposable
     copy before `native_mod.plan`, using the existing baseline phase runner.
   - If baseline status is `passed`: return an honest no-defect result or keep the
     existing planner abstention; do not edit, do not plan from a fake failure.
     Prototype status is `no_defect` with `changed_files=[]`, `diff=""`. Apply this
     for both unittest and pytest-style output before trying to parse failures.
   - If baseline is `failed`: call `gap_discovery.parse_failing_test_context`.
   - If the context has `refusal_reason`: return `status="refused"` before planning,
     with the reason as summary, `tests.baseline` preserved,
     `tests.after.status="not_run"`, `changed_files=[]`, and `diff=""`.
   - Otherwise pass `test_failure_context=failure` to `native_mod.plan`.
   - Reuse this run as `tests.baseline` and skip the later duplicate baseline run.
     Keep the existing `tests` baseline/after schema and status names.
   - Keep existing baseline timeout/runner_error handling; do not change
     `planner_failed` or explicit `--task-file` paths.

4. `naroth/naroth_cli/native_planner.py` (`plan` `:6034`, `_plan_impl` `:6058`, target gate `:6240`)
   - Add keyword parameter `test_failure_context=None` to `plan` and `_plan_impl`;
     pass it through any intermediate wrappers.
   - Add `_find_target_from_failure(functions, failure_context, work)`.
     Call it only when `_find_target(functions, task)` returns no target. Named
     prompt precedence stays first.
     - Prefer the deepest traceback source frame whose `(function, path)` matches.
     - Else use `example.function` or `assertion_calls[].function`; use
       `module_path` to select the imported module when the name is duplicated.
     - Refuse ambiguity; return `(name, reason, target_path)`.
     - When `target_path` is set, choose that function entry instead of
       `functions[name][0]`.
   - Add `_failure_examples(failure_context, name, params, issues)` and merge the
     direct example into `examples` after task and repository examples, preserving
     existing conflict and overflow handling.
   - Add optional `_try_empty_input_guard(name, target, examples, budget)` only for
     the two-statement `total = sum(param); return total / len(param)` body with an
     empty-sequence example; verify all non-empty examples and return
     `strategy="empty-input-guard"`. Leave broader multi-statement bodies and
     indirect aggregate assertions unsupported and honest.

## What the first version may and may not claim

May claim:
- unittest text output and pytest-style failure output (headers, frames, `E` lines,
  short summary), including plain `assert f(...) == literal` test functions;
- one-level wrapper example propagation;
- test-local two-argument helper assertions where the actual call's arguments and
  expected value are literal;
- explicit `refused` outcomes for computed/non-literal expected values and for
  expected-exception-not-raised tests;
- clean `no_defect` for passing unittest and pytest-style tests.

Must not claim:
- repairing missing `raise` or changing exception behavior from a plain prompt;
- solving computed or aggregate expected values (the prototype must refuse);
- arbitrary pytest features: fixtures, parametrization, plugins, xfail/skip,
  setup/teardown errors, nested/multi-file failure grouping, or non-pytest runners
  that imitate only part of the format.

## Three points from the note this satisfies

1. Run the configured test command before planning, in the disposable copy.
2. Parse the failure: test id, all frames, the failing assertion, and the error line.
3. Pick the target from a traceback frame or the function the failing test calls,
   feed the failing assertion into existing repair strategies, and reuse the
   baseline run as the `tests` record.

## Must not change for the round 115 receipt

- `selfdev_receipt.py`: `write_receipt`, `verify_receipt`, `produce_receipt`, receipt
  format and hashes.
- `selfdev.py`: selfdev flow, gap-probe/counted-call paths, `_receipt_gap_record`,
  and its `core.run_task` call.
- `gap_discovery.mine_failing_tests`, probe behavior, and IDs; keep existing
  `_parse_failure_blocks` behavior for callers.
- `runner.run_test_command` fields, status, receipt semantics; and
  `runner._parse_unittest_output` counts/reasons.
- Existing `native_planner` named-prompt precedence, `--task-file` plan path,
  existing strategies, step/chain caps, `planner_failed` error shape, abstention,
  and `tests` baseline/after record shape/status names.
- `repo.py` probe constants, receipt folder format, and all audit holdout files.
