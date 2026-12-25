# Discovery gap at ee22cdb8: unnamed prompt, failing test, no plan

Target: `work/laptop-coding-cli` at `ee22cdb813225f2d5ed9bba032f8f4f10f01a742`.
Read-only audit through detached worktree `.audit-worktrees/laptop-cli-ee22cdb8-planner`.
The target was not edited.

Holdout repo: `audit_holdouts/discovery_holdout_r117/repos/kitchen_units`
(base commit `970c1c4e3f78b07207172481930d2fa20ddabf94`).
The copy has 3 unittest methods and 1 failing test.
Test command: `python3 -B -m unittest tests.test_conversions -q`.
Plain prompt: `One of the tests fails. Fix the code.`

Structured data: `audit_holdouts/discovery_gap_ee22cdb8.json` (includes the exact
stdout and stderr of the three kitchen_units runs).

## Answers in code terms

### 1. What path does the planner take for a plain prompt, and what did it want?

The plain prompt reaches the target gate with no function name and no path.

- `core.py:964` — `resolve_task_paths(goal, target)` finds no named file or path.
- `core.py:1264-1269` — calls `native_mod.plan(work, goal, step_budget=...,
  retry_budget=..., emit=..., test_command=config["test"], memory_hint=...,
  named_paths=..., callers=...)`.
  The signature at `native_planner.py:6034-6035` has **no failing-test input**;
  `test_command` is used only for static test-file discovery.
- `native_planner.py:6058` — `_plan_impl`; `:6110` scans the repo.
- `native_planner.py:6126` — `_try_ordinary_edits` does not match; rename
  (`:6169`) and helper (`~:6206`) paths also do not match.
- `native_planner.py:6240` — `name, reason, target = _find_target(functions, task)`.
- `native_planner.py:419` — `_find_target` wants one of:
  1. an explicit top-level function reference in the task (bare name,
     `module.function`, backticked/verb reference; regex patterns),
  2. the symbolic grammar fallback at `:454-471`, which needs the task to name
     the function's one argument exactly.
  `One of the tests fails. Fix the code.` has neither.
- **`native_planner.py:472`** — returns
  `(None, "could not match an explicit function reference in the task to a top-level Python function in the repository", None)`.
- **`native_planner.py:6241-6246`** — sets the summary to
  `Naroth native planner cannot plan this task yet: <reason>. Use --task-file PLAN.json for an explicit edit plan.`
  and returns with `plan=None` and `status="unsupported"` (initialized at
  `:6094-6096`). `plan()` at `:6042-6048` appends the scan note.
- **`core.py:1289-1311`** — `active_plan` is `None`; it records abstention at
  `:1301-1303` and returns `finish("planner_failed", error=native_result["summary"])`
  at **`core.py:1307`**.
- **`theme.py:1022`** — maps `"planner_failed"` to display
  `"not_planned"` only. The JSON status is still `"planner_failed"`.

Input wanted: a top-level function name or symbolic argument name so
`_find_target(functions, task)` can return one target. It did not ask the tests
what failed.

### 2. Does the CLI run the repo test command before planning?

No, not in the normal `run` path. The test command runs only after a target and
a plan exist.

- `core.py:925` — `run_task`.
- `core.py:1264` — planner runs first.
- `core.py:1290-1311` — `planner_failed` returns before any test block.
- `core.py:1344` — `if selection["name"] != "skipped":`.
- **`core.py:1372-1374`** — first baseline call:
  `baseline = _run_phase_tests(work, run_dir, selection, config["test"], effective_timeout, "baseline", run_id)`.
  This is after plan validation and before edits are applied.
- `core.py:908-920` — `_run_phase_tests` copies the work tree to a disposable
  temp dir at `:915` and calls `runner_mod.run_test_command` at `:916`.
- `runner.py:1712` — `run_test_command`; raw output is saved at `runner.py:1932`.
- Exception: `--test-only` runs the after phase at `core.py:1208-1211` without
  planning.

### 3. Does the CLI parse the failing test name and assertion?

In the normal run/planner path: **no.**
`runner._parse_unittest_output` (`runner.py:1269-1317`) parses only the
`Ran N tests` line and the final `OK`/`FAILED` summary counts. It returns
status/reason/counts (`failed`, `unittest reported failures=1 errors=0`). The
raw output is stored in `tests.baseline["output"]` (`runner.py:1932`), but
`core.run_task` never passes it to `native_mod.plan`.

Elsewhere, `gap_discovery.py` does parse failure blocks, but only selfdev gap
mining calls it (`selfdev.py:1484`):

- `gap_discovery.py:488` `_parse_failure_header` → test method name and full `test_id`.
- `gap_discovery.py:508` `_parse_failure_block` → `kind`, test method
  `function_name`, `test_id`, last traceback file/line, `failing_assertion`
  (first indented code line after the last frame, cleaned to 240 chars),
  `error_line`.
- `gap_discovery.py:554` `_parse_failure_blocks` → list of those blocks.
- `gap_discovery.py:588` `mine_failing_tests` → gap dict with `id`, test file,
  test method name, assertion, line, and a goal that names the **test method**,
  not the source function.

On `kitchen_units`, that parser returns:

```json
{
  "kind": "FAIL",
  "function_name": "test_tablespoons_to_teaspoons",
  "test_id": "tests.test_conversions.ConversionTests.test_tablespoons_to_teaspoons",
  "traceback_file": "<repo>/tests/test_conversions.py",
  "traceback_line": 14,
  "failing_assertion": "self.assertEqual(tablespoons_to_teaspoons(4), 12)",
  "error_line": "AssertionError: 7 != 12"
}
```

Limits of the existing parser:

- It keeps only the **last** traceback frame. For exceptions, that frame is in
  the target source, so `failing_assertion` becomes source code (`return
  total_cents // people` for `bill_split`, `return text.split()[0]` for
  `text_utils`, `return sum(row["units"] for row in rows)` for `stock_rows`)
  and `error_line` is the caret line, not the test expectation.
- Multiline assertions truncate to the first line (`self.assertEqual(` for
  `result_summary` and `task_queue`).
- It does not map the failure to the function under test.

### 4. Is there existing code that maps a failing test to code it covers?

Yes, partly, but not wired to the planner and not general enough for the
holdout repos.

- `gap_discovery.py`: `_local_module_names` (`:794`), `_module_stem` (`:813`),
  `_test_file_paths` (`:1250`), `_calls_in_tree` (`:1339`),
  `_calls_in_test_file` (`:1457`), `test_call_sites` (`:1485`),
  `called_functions` (`:1500`), `called_function_names` (`:1543`). These parse
  `test_*` method bodies and return called `(module, function)` pairs and sites
  with `test_id`, `module`, `name`, `file`, `line`.
- `symbol_graph.py`: `SymbolGraph` (`:98`, with `who_calls` at `:137` and
  `calls_from` at `:156`), `gap_data` (`:296`), `build` (`:304`). Selfdev uses
  these to connect test callers to called functions.
- **Layout limit:** `_local_module_names` reads only `<repo>/naroth_cli/*.py`,
  and `_module_stem` drops modules outside that package. On `kitchen_units`,
  `called_functions(repo)` is empty, `test_call_sites(repo)` is `[]`, and
  `SymbolGraph.pairs` is empty. It maps nothing for the holdout package
  layouts (`kitchen`, `paging`, etc.).
- `native_planner.py`: `_configured_test_targets` (`:656`) and `_repo_examples`
  (`:816`) statically parse test files/assertions for `(args, expected)`
  constants, but only **after** a function name is already chosen. They are not
  failure-aware and are not a failing-test-to-code mapper. Repository example
  counts for the named target on the 10 holdouts are:

| repo | examples | repo | examples |
| --- | ---: | --- | ---: |
| kitchen_units | 1 | bill_split | 2 |
| paged_list | 2 | config_exit | 4 |
| retry_schedule | 1 | result_summary | 3 |
| task_queue | 1 | text_utils | 2 |
| stock_rows | 2 | tag_limit | 1 |

- `gap_discovery.scan_untested_functions` (`:1623`) maps functions to whether
  tests call them (opposite direction). `repo_answers._test_coverage_answer`
  (`:1080`) only reports whether any caller is a test file.

### 5. Smallest honest change set

To close the unnamed-target gap, without breaking named prompts or round 115
receipts:

1. **`naroth/naroth_cli/gap_discovery.py`**
   - Add a new read-only helper (for example
     `parse_failing_test_context(test_output, repo_root)`) that reuses
     `_parse_failure_header`/`_parse_failure_blocks` and also returns:
     all traceback frames `(file, line, function)`, the failing test method's
     source/AST assertion span (so multiline assertions and exception cases
     keep the real test expectation), and candidate top-level repo functions
     reached by the deepest source frame or by calls in the failing test.
   - Leave `_parse_failure_blocks`, `mine_failing_tests`, IDs, probes, and
     constants unchanged.

2. **`naroth/naroth_cli/core.py`**
   - In `run_task`, before `native_mod.plan` (`:1264`), for the free-text
     native-planner path only (`plan is None`, selection not skipped), run
     `config["test"]` once in the existing disposable-copy runner, parse the
     raw output with the new helper, and pass
     `test_failure_context=...` into `native_mod.plan`.
   - If a plan is accepted, reuse that test run as the baseline record so the
     `tests.baseline` schema/status stays the same. Do not change
     `planner_failed` or explicit task-file plan paths.

3. **`naroth/naroth_cli/native_planner.py`**
   - Extend `plan` (`:6034`) and `_plan_impl` (`:6058`) with optional
     `test_failure_context=None`.
   - Add `_find_target_from_failure(functions, failure_context, work)` and call
     it only when `_find_target` returns no target at `:6240`. It resolves the
     target from (a) a traceback frame inside a top-level function, or (b) the
     repo function called by the failing test method/assertion; ambiguity is
     refused.
   - Record failure evidence and add the failing test assertion as an example
     tagged to that failure. Reuse existing strategies; do not change named
     prompt precedence.

New data flow:
`configured test run output` → `gap_discovery` failure parser (`test_id`, all
frames, assertion AST/line, error line) → `core` passes bounded
`test_failure_context` to `native_mod.plan` → `_find_target_from_failure`
resolves file/function/line only when task naming fails → failing assertion
joins task/repository examples → existing strategies try to plan → failure
evidence is added to `planner.evidence`.

What must not change so round 115 receipts still hold:

- `selfdev_receipt.py` (`write_receipt`, `verify_receipt`, `produce_receipt`)
  and the round 115 receipt folder format/hashes.
- `selfdev.py` selfdev flow, gap-probe/counted-call paths
  (`_receipt_gap_record` at `:1788`, `core.run_task` call at `:1857`), and
  `gap_discovery.mine_failing_tests`/probe behavior and IDs.
- `runner.run_test_command` fields/status/receipt semantics and
  `runner._parse_unittest_output` counts/reasons.
- Existing `native_planner` named-prompt precedence, `--task-file` plan path,
  strategies, step/chain caps, `planner_failed` error shape, abstention
  recording, and `tests` baseline/after record shape and status names.
- `repo.py` probe constants used by round 115 seed/case derivation.
- The target repo `work/laptop-coding-cli` itself.

## Test runs at ee22cdb8

Command for each run (fresh copy, isolated `HOME`, `PYTHONDONTWRITEBYTECODE=1`):

```text
bin/naroth run --repo <copy> --task "<prompt>" --level MAX --full-access --plain --json
```

### A. Plain holdout prompt

Prompt: `One of the tests fails. Fix the code.`

Exit code: **1**.

Exact error string in JSON:

```text
Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository. Use --task-file PLAN.json for an explicit edit plan. Scan: skipped 1 invalid or unsafe file(s): tests/__init__.py (empty).
```

Exact planner/stderr output:

```text
naroth planner round 1 unsupported tool=native_planner reason=could not match an
explicit function reference in the task to a top-level Python function in the
repository
```

Relevant JSON fields:

```json
{
  "status": "planner_failed",
  "exit_code": 1,
  "planner": {
    "status": "unsupported",
    "target": null,
    "attempts": 0,
    "steps": 0,
    "step_cap": 4,
    "strategy": null,
    "evidence": {"repository_examples": 0, "task_examples": 0}
  },
  "tests": {
    "baseline": {"status": "not_run"},
    "after": {"status": "not_run"}
  },
  "changed_files": [],
  "diff": "",
  "all_after_tests_passed": false
}
```

Line that produced it: `native_planner.py:472` returned the reason and `None`;
`native_planner.py:6241-6246` returned `plan=None`; `core.py:1289-1311` finished
with `planner_failed`. `theme.py:1022` is only where that becomes `not_planned`
in display text. No test ran (`tests.baseline` is `not_run`).

### B. Prompt that names the function

Prompt: `Fix tablespoons_to_teaspoons.`

Exit code: **1**.

Difference: the target gate now succeeds.

```json
{
  "status": "planner_failed",
  "planner": {
    "status": "unsupported",
    "target": {"function": "tablespoons_to_teaspoons", "path": "kitchen/conversions.py", "line": 9},
    "attempts": 6,
    "steps": 3,
    "step_cap": 4,
    "strategy": null,
    "evidence": {"repository_examples": 1, "task_examples": 0}
  },
  "tests": {
    "baseline": {"status": "not_run"},
    "after": {"status": "not_run"}
  },
  "changed_files": [],
  "diff": ""
}
```

Error includes:
`planner step budget exhausted; no safe candidate expression matched the available examples within the step budget; ...`
The target is found, but the straight-line repair at `native_planner.py:2871-2873`
needs at least two gathered examples and there is only one; the task states no
explicit return expression, so `_try_explicit_return` (`:5336-5346`) does not
apply. `tests.baseline` is still `not_run` because the plan is still `None`.

### C. Prompt that names the function and states the expected expression

Prompt: `Fix tablespoons_to_teaspoons. It returns tablespoons + 3 but should return tablespoons * 3.`

Exit code: **0**.

```json
{
  "status": "passed_unverified",
  "planner": {
    "status": "applied",
    "strategy": "explicit-return",
    "target": {"function": "tablespoons_to_teaspoons", "path": "kitchen/conversions.py", "line": 9},
    "attempts": 1,
    "steps": 1,
    "step_cap": 4,
    "evidence": {"repository_examples": 1, "task_examples": 0, "expression": "tablespoons * 3"}
  },
  "tests": {
    "baseline": {"status": "failed", "reason": "unittest reported failures=1 errors=0", "exit_code": 1},
    "after": {"status": "passed_unverified", "exit_code": 0}
  },
  "changed_files": ["kitchen/conversions.py"],
  "diff": "@@ -8,7 +8,7 @@\n-    return tablespoons + 3\n+    return tablespoons * 3\n",
  "all_after_tests_passed": true
}
```

In exact JSON, `planner.evidence.expression` is `"tablespoons * 3"`, the diff
changes `+ 3` to `* 3`, and `tests.after.status` is `"passed_unverified"`.

## Extra check: does naming the function alone solve the 10 holdouts?

Direct call to `native_planner.plan(repo, "Fix <function>.", step_budget=4,
retry_budget=3, test_command=<repo test command>)` on all 10 holdout copies:

| repo | prompt | planner status | strategy | repo examples | summary head |
| --- | --- | --- | --- | ---: | --- |
| kitchen_units | Fix tablespoons_to_teaspoons. | unsupported | — | 1 | step budget exhausted; no safe candidate expression |
| paged_list | Fix page_slice. | unsupported | — | 2 | step budget exhausted |
| retry_schedule | Fix retry_delays. | unsupported | — | 1 | target body outside bounded grammar |
| bill_split | Fix split_bill. | unsupported | — | 2 | step budget exhausted |
| config_exit | Fix config_exit_code. | unsupported | — | 4 | target body outside bounded grammar |
| result_summary | Fix summary_line. | unsupported | — | 3 | step budget exhausted |
| task_queue | Fix sort_tasks. | **planned** | example-repair | 1 | matched with example-repair (only the empty-list example) |
| text_utils | Fix first_word. | unsupported | — | 2 | step budget exhausted |
| stock_rows | Fix total_units. | unsupported | — | 2 | step budget exhausted |
| tag_limit | Fix trim_tags. | unsupported | — | 1 | current function already satisfies available examples |

A CLI sweep with `Fix <function>.` on all 10 copies gave 9 `planner_failed`
and, for `task_queue`, `tests_failed` after `example-repair` changed the code
but the failing test still failed. So even removing the unnamed-target gate
does not produce 10/10.
