# Laptop coding CLI audit at `6db4b6f`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout)
- Exact commit tested: `6db4b6feb8c2eb1690d3178567a21c8878c36333`
- Commit subject: `Fix native planner gap for explicit defect prompts`
- Parent: `ced373e8bf18a898aef8c2ed18fbb26a69c85019`
- The commit changes 5 files, +1118/-35: `collaboration/laptop-coding-cli-probe-21.md` (new, 85 lines), `collaboration/laptop-coding-cli.md` (+14), `naroth/code_gate69.py` (+1: `bounded(None)` returns `None`), `naroth/naroth_cli/native_planner.py` (+676/-35), and `naroth/tests/test_naroth_cli.py` (+377/-?; 7 new test methods).
- Probes used temporary toy repositories and isolated temporary `HOME` directories. The disposable checkout and temporary files were removed after the audit.

## Test and audit results

- Target CLI tests (`PYTHONPATH=naroth python3 -B -m unittest discover -s naroth/tests -p test_naroth_cli.py -q`):
  `Ran 160 tests in 205.804s`, `OK` (exit 0). `ced373e` had 153 tests; the 7 added test methods match the increase.
- `./bin/naroth self-test`: `NAROTH SELF-TEST PASSED`. Baseline tests failed, after tests passed, the real CLI made the edit and recorded the diff, and the original repo stayed unchanged. The command prints no numeric test count.
- Full 55-case audit script (`python3 -B naroth/audit_laptop_cli.py .audit-cli-6db4b6f`):
  `SUMMARY: 0 PASS (hole still present), 55 FIXED (hole closed), 0 ERROR` (exit 0).
- The 10-task hidden holdout from the earlier audit still gives **8 pass, 2 honest abstain, 0 fail** at `6db4b6f`, with the same passing strategies and checks.
- A fresh hidden 12-task holdout for the new planner paths (definitions kept outside the repository and removed afterwards) gave **7 pass, 5 honest abstain, 0 fail**:
  - Passes: `explicit-return` (including an identical-looking untouched neighbor), `keyword-operator` (including a neighbor), `argument-handling` ordinal and swap (including neighbors), `missing-branch` zero and `None` (including neighbors), and test-facing `example-repair`. Every pass changed only the named function in `calc.py`, had `edit_count=1`/`steps=1`, ran the after tests with no skips, passed an independent rerun on the work copy, left the original checkout unchanged, and reported `level=MAX`, `full_access.enabled=true`, and `tests.runner=direct-unsandboxed`.
  - The keyword-operator fixture had `baseline=passed` by design (both `a * b` and `a + b` pass `2 * 2 == 4`); its after tests ran 2 tests and passed. This is not a failure, but the raw holdout script counted it separately because it required a failing baseline.
  - Honest abstains: explicit-return example conflict, argument handling with no examples, missing-branch with no evidence, missing-branch conflicting examples, and operator conflict with examples. Each returned `status=planner_failed`, `changed_files=[]`, empty diff, planner `unsupported`, tests `not_run`, and an unchanged original checkout.

## Tracked 21-prompt probe list verification

The tracked `collaboration/laptop-coding-cli-probe-21.md` list is honest, with one wording caveat.

- Fixture and method matched the note: `calc.py` had `def add(a, b): return a - b`, tests asserted `add(2, 3) == 5` and `add(4, 1) == 5`, `.naroth.json` used `["python3", "-B", "-m", "unittest", "-q"]`, and each prompt ran through the real CLI with `--level Smart --allow-tests --plain --json`.
- `voice.is_task_request(prompt)` was `True` for **21/21 at both `ced373e` and `6db4b6f`**.
- **Before (`ced373e`):** exactly **4 fixed** (prompts 1, 2, 14, 20; `example-repair`, 1 step) and **17 honest abstain** (all `status=planner_failed`, no changed files, empty diff, tests `not_run`, original unchanged). This matches the note's 4/17/0 counts.
  - Caveat: the note's shorthand `planner_failed: no explicit function match` is a paraphrase. The actual error is `Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository.` The meaning is the same; no false count.
- **After (`6db4b6f`):** exactly **21/21 fixed**: all `status=passed`, exit 0, only `calc.py` changed, diff was `return a - b` -> `return a + b`, tests after ran 1 test with 0 failures/errors/skipped, original unchanged, planner `applied` with `edit_count=1`/`steps=1`.
  - Prompt 13 (`get add to return a + b`) used `explicit-return`; the other 20 used `example-repair`, matching the table.
- **Only the named function / single edit:** fresh holdouts included untouched neighbors with identical return expressions. All new strategies edited only the target function in `calc.py` with `edit_count=1`. This holds for the tracked 21 as well (each changed only `calc.py`).
- **Stale checks:** independent checks planned each new strategy, validated it, modified `calc.py` after validation, then attempted the write. `explicit-return`, `keyword-operator`, `argument-handling`, and `missing-branch` all raised `working copy changed during task: calc.py` and left the stale file unchanged. This matches `native_planner.py` using the existing core validation/write path.
- **Abstains on missing/conflicting evidence:** holdouts confirmed `planner_failed` with no edit for explicit-return conflict, argument handling without examples, missing-branch without evidence/with conflicting examples, and operator conflict.

## New confirmed defects at `6db4b6f`

### 1. Over-broad target matching lets ordinary `show`/`print` prose edit a repository function

- Severity: Medium (direct `run --task` planner path; chat voice returns `False` for these prompts)
- Files/lines: `naroth/naroth_cli/native_planner.py:271-298` (`_find_target`); verbs at `:274-277` add `debug|test|check|print|show|...`; pattern `\b(?:{verbs})\s+(?:the\s+)?{target}\b` at `:283`. The documentation claims it "does not match bare English words" at `collaboration/laptop-coding-cli.md:428`.
- Prompt: `Show the check results.` on a repo with `def check(x): return x - 1`, `def other(x): return x * 2`, and a test expecting `check(3) == 6`.
- Expected: planner abstains (the prompt is unrelated to editing `check`).
- Observed: at `ced373e` direct returns `planner_failed`/`unsupported` with no change. At `6db4b6f` `voice.is_task_request` is `False` at both commits, but direct `run --task` matches `show ... check` and applies `example-repair`: `check` becomes `return x + x`, tests pass, and the report is `status=passed`. This is a new direct-planner false edit caused by the broadened verbs/patterns.

### 2. `missing-branch` early return blocks a safe `example-repair` and causes a false abstain

- Severity: Medium
- Files/lines: `naroth/naroth_cli/native_planner.py:2204-2235` (`_BRANCH_INTENT.search(task)` always either returns a branch plan or returns `planner_failed`; it does not fall through to argument, explicit-return, or example repair on failure), with the failure emitted at `:1900` (`missing-branch candidate did not match gathered example ...`).
- Prompt: `Fix add when a is zero.` on `def add(a, b): return a - b` with tests expecting `add(2, 3) == 5`, `add(4, 1) == 5`, and `add(0, 5) == 5`.
- Expected: the safe expression repair `return a + b` should apply, as it did at `ced373e`.
- Observed: at `ced373e` status `passed`, strategy `example-repair`, `return a + b`, tests pass. At `6db4b6f` the new branch path derives a guard value from the single zero example, fails its own verification on the other tests, and returns `planner_failed` with error `missing-branch candidate did not match gathered example repository:test_calc.py`, with no edit. The task mentions a condition, but the existing example-repair would still fix all gathered examples safely.

### 3. `missing-branch` edits an already-correct function and adds a hardcoded branch that breaks untested calls

- Severity: High
- Files/lines: `naroth/naroth_cli/native_planner.py:1835-1901` (`_try_missing_branch` never checks whether the current function already satisfies all gathered examples; it picks the guard value from matching examples at `:1858-1878`, verifies the proposed branch against examples at `:1888-1901`, and always builds it at `:1915-1920`), called from `:2204-2227`.
- Prompt: `Make bonus work when streak is zero.` on `def bonus(points, streak): return points + 5` with tests `bonus(10, 0) == 15`, `bonus(10, 2) == 15`, `bonus(4, 1) == 9`. All gathered examples already pass the current function.
- Expected: abstain with no edit (nothing is broken in the tested behavior).
- Observed: at `ced373e` returns `planner_failed` with no edit. At `6db4b6f` it applies `if streak == 0: return 15` before `return points + 5`, reports `status=passed` because those three tests pass, and changes an untested input: on the edited work copy, `bonus(20, 0)` now returns `15` instead of the original `25`. This is a new false edit that introduces wrong behavior while all gathered tests pass.

### 4. `missing-branch` rewrites the signature and drops parameter/return annotations

- Severity: Medium
- Files/lines: `naroth/naroth_cli/native_planner.py:333-339` (`_simple_params` accepts annotated parameters and ignores `node.returns`), `:1915-1920` (`new_function` rebuilds a bare `def name(params):` and `ast.unparse` expression, losing annotations and normalizing formatting/quotes).
- Prompt: `Make bonus work when streak is zero.` on `def bonus(points: int, streak: int) -> int: return points + 5` with tests expecting the zero branch.
- Expected: if a branch is added, the signature `def bonus(points: int, streak: int) -> int:` should be preserved.
- Observed: at `ced373e` the planner abstains with no edit. At `6db4b6f` status `passed`, but the diff changes `def bonus(points: int, streak: int) -> int:` to `def bonus(points, streak):` and inserts the branch. Only the named function is changed, but its signature metadata is lost. The same reconstruction also normalizes expression formatting because it uses `ast.unparse`.

## Carried-over routing defects from `ced373e`

`voice.py` and `chat.py` are unchanged between `ced373e` and `6db4b6f`. The 5 new routing defect groups from the `ced373e` audit (broad `import`/`debug` prose, subject-prose patterns, subject-blind `without` matching, no-article negation, and program/script voice replies) remain at `6db4b6f`. Rechecking `voice.is_task_request` on the 19 concern prompts gave the same 14 `True` / 5 `False` results at both commits.

## Not verified / limits

- The stale-text check was verified through `native_planner.plan`, `core._validate_plan_edits`, and `core._write_plan_edits` (and the existing stale test), not a live concurrent CLI race.
- The 21 prompts were run through real CLI `run` at both tips and `voice.is_task_request` was checked 21/21; full chat transcripts were not re-driven for all 21 at `6db4b6f` (chat dispatch code is unchanged from `ced373e`).
- The fresh holdout is a sample of new paths, not an exhaustive grammar test.
- No full project-wide test suite was run; only the CLI test file and `./bin/naroth self-test` were run.

## Audit artifact changes

- Added this audit note. No repository test or production file was changed.
