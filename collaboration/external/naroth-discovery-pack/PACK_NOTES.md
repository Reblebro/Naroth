# Naroth discovery pack: reviewer notes

Commits in this pack:

- Real CLI baseline: `ee22cdb813225f2d5ed9bba032f8f4f10f01a742`
- Prototype branch (`work/selfdev-champ`): `e3c8c7e8277d59e99d35d9f1ff88b0d30f3f7864`
- Audit and review files: `6e7eff6ee719a357deec9847820ad5364660694c`

Run command from the prototype copy:

```
PYTHONPATH=naroth python3 -B collaboration/run_discovery_prototype.py
```

The harness fixtures and the small stdlib test runner they use are in
`e3c8c7e82/collaboration/discovery_prototype_fixtures/`. The pack also has the
full `naroth_cli` package and three top-level modules it imports from
`e3c8c7e82`, so the harness runs from a clean unpack. See `RUN.md` for the
unpack line, working directory, and expected counts.

SHA-256 of the delivered zip: see `README.md` beside the zip. A zip file cannot
contain its own final hash, so this copy does not repeat it.

## 1. Why the prototype passes while the real CLI fails

The prototype runs the configured tests before planning. It parses the first
failing test, extracts a literal call example, and passes that failure context
to the planner. `_find_target_from_failure` selects the target function from the
traceback or assertion when the prompt names no function. Existing repair
strategies then apply a small edit.

The real CLI at `ee22cdb8` plans before it runs any test. `core.run_task` calls
`native_planner.plan` with no failing-test input. `_find_target` needs an
explicit function name or symbolic argument name. A plain prompt has neither, so
`_find_target` returns `None` (`native_planner.py:472`). The planner returns no
plan, and `core.py:1307` returns `planner_failed` with `tests.baseline=not_run`
and no edits. `runner._parse_unittest_output` only parses counts. The existing
failure parser in `gap_discovery.py` is wired to selfdev gap mining, not to the
normal planner path, and it keeps only the last traceback frame.

## 2. Exact gap

The missing flow is:

```
test run output -> failure parser -> target function + literal example -> planner
```

It needs four parts:

1. A baseline test run before planning on the free-text path.
2. Failure parsing that returns all frames, the failing test assertion, and
   candidate source functions, not only the last frame and summary counts.
3. Target resolution from that failure context only when prompt naming finds no
   target.
4. The failing assertion as a planner example, with honest refusal and no-defect
   results.

The prototype branch has no `naroth/naroth_cli/gap_discovery.py`; that parser is
only in `ee22cdb8` and the prototype has its own parser in
`discovery_prototype.py`.

## 3. Smallest honest change set

1. `gap_discovery.py`: add `parse_failing_test_context(test_output, repo_root)`.
   Reuse the existing header and block parsing, add all frames, the test method
   assertion AST span, candidate calls, and pytest/helper/non-literal/exception
   cases. Leave `mine_failing_tests`, probe IDs, and existing constants alone.
2. `core.py`: in `run_task`, for the free-text native-planner path only
   (`plan is None`, selection not skipped), run the configured tests once in the
   existing disposable copy before `native_mod.plan`. Pass
   `test_failure_context` to the planner. Reuse the run as `tests.baseline`.
   Return a clear no-defect result if tests pass, and a clear refusal if the
   parser sets a refusal reason. Do not edit in either case.
3. `native_planner.py`: add optional `test_failure_context=None` to `plan` and
   `_plan_impl`. Add `_find_target_from_failure` and call it only when
   `_find_target` returns no target. Add the failing assertion as an example.
   Reuse existing strategies and keep named-prompt precedence.

Do not change round 115 receipts, selfdev flow, `runner.run_test_command` output
semantics, explicit `--task-file` plans, or existing strategy behavior.

## 4. What the first version may not claim

It may claim pytest-style output, test-local helper assertions, and clear
refusals for a non-literal expected value and for an expected exception that was
not raised.

It may not claim:

- repair of a missing raise, or of computed or indirect expected values;
- repair beyond simple single-return bodies, or general multi-statement repair;
- handling of ambiguity or more than one failing test;
- general success on unseen work from the prototype's own fixtures;
- a specific holdout score. No holdout repo, test, or answer is in this pack.
