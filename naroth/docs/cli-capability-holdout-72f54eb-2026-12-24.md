# CLI capability holdout at 72f54eb6 (2026-12-24)

Target: `work/laptop-coding-cli` at `72f54eb6a19657f41bd6862046f455714171566c`
(parent `a33dec3`). Read-only audit from a detached worktree. No product edit.

## Score

- **10 passed of 17 tasks.**
- Simple: 6/9. MAX: 4/8.
- Questions: 4/10. Edit tasks: 4/4. Cannot-tell tasks: 2/3.

## Fixture

Throwaway Git repository `shopkit` (not Naroth source), built fresh in a temp
directory per task with a fresh `HOME`. Files: `.naroth.json`, `pricing.py`,
`storage.py`, `report.py`, `cli.py`, `utils.py`, `test_pricing.py`.
Edit tasks add `editing.py` and a failing `test_editing.py`.

Each question ran through `bin/naroth chat --plain --level <Level> --allow-tests`
with the prompt plus `/exit`. Each edit task ran through
`bin/naroth run --repo <repo> --task <prompt> --level <Level> --allow-tests --plain`.
Docker was absent, so tests ran on the host because `--allow-tests` was given.
All original checkouts were clean after every run.

## Files

- `audit_holdouts/cli_capability_72f54eb_run.py`: task set, fixture, runner, checks.
- `audit_holdouts/cli_capability_72f54eb_tasks.json`: the 17 tasks and fixture files.
- `audit_holdouts/cli_capability_72f54eb_results.json`: level, prompt, exact reply,
  diff, test log tails, pass/fail and reason for every task.
- `audit_holdouts/cli_capability_72f54eb_logs/`: raw stdout and stderr per task.
- This note.

## Passes

- Callers (`q01` Simple, `q02` MAX): both correct, with file, line, caller and kind.
  `q01` found the same-file caller and the test caller.
- Where defined (`q05` Simple, `q06` MAX): both correct with file and line.
- Edit tasks (`e01` Simple operator fix, `e02` Simple zero guard, `e03` MAX absolute
  difference, `e04` MAX negative branch): all 4 produced the expected smallest diff
  in `editing.py`. Baseline tests failed, CLI after-tests passed, and an independent
  `python3 -B -m unittest -q` run in the work copy exited 0 with `OK`.
- Cannot tell (`u01` external payment provider, `u03` author intent): both replied
  that it does not know and will not guess.

## Fails and shapes

| ID | Level | Shape | Exact reply (short) | Why it failed |
|---|---|---|---|---|
| q03 | Simple | What calls a file | `storage.py has 17 lines; 3 function(s): ...` | Replied with a file summary, not `report.py` in `summarize`. |
| q04 | MAX | What calls a file | `REPORT.PY HAS 16 LINES; 2 FUNCTION(S): ...` | Replied with a file summary, not `cli.py` in `main`. |
| q07 | Simple | Dead code | `I don't know that from the repo or a real run, and I won't guess.` | Refused a fact the repo can answer: `unused_helper` has zero callers. |
| q08 | MAX | Dead code | `PRICING.PY HAS 17 LINES; 4 FUNCTION(S): APPLY_DISCOUNT..., LEGACY_PRICE...` | Listed all functions and did not name `legacy_price` as never called. |
| q09 | Simple | Test coverage | `pricing.py has 17 lines; 4 function(s): ...` | File summary, not `tax_for` and `legacy_price` as untested. |
| q10 | MAX | Test coverage | `UTILS.PY HAS 9 LINES; 2 FUNCTION(S): SLUGIFY..., UNUSED_HELPER...` | File summary, not the answer that no function in `utils.py` is tested. |
| u02 | MAX | Cannot tell (runtime) | `PRICING.PY HAS 17 LINES; 4 FUNCTION(S): ...` | Did not say it cannot tell without profiling; gave a file summary. |

No wrong facts were stated in the failing replies. Every fail is a miss: the CLI
gave a generic file summary or a generic unknown reply where a real repo answer
or an explicit cannot-tell admission was needed.

## Smallest fixes (for the next round)

1. **File callers (`q03`, `q04`)**: in `naroth/naroth_cli/repo_answers.py`, allow
   `_call_site_question` to accept a repository file target and answer with the
   union of `symbol_graph.repo_call_sites` callers for functions defined in that
   file. The existing `repo_call_sites` scanner already handles callers; no new
   parser is needed.
2. **Dead code (`q07`, `q08`)**: in `naroth/naroth_cli/repo_answers.py`, add a
   question route for "dead code", "never called", and "unused" wording. Use
   `symbol_graph.repo_call_sites` results to name definitions with zero callers
   in the requested file scope, or say all functions have callers. Keep the
   `is_repo_question` check in the same module so "Is X dead code?" reaches this
   route instead of the general-question fallback.
3. **Test coverage (`q09`, `q10`)**: in `naroth/naroth_cli/repo_answers.py`, route
   "which functions ... tests/tested/coverage" questions before the file
   description fallback. For each top-level function in scope, report whether a
   test file calls or references it, using the existing caller scan from
   `symbol_graph.repo_call_sites` with the test file pattern. If the scan cannot
   prove coverage, say that instead of guessing.
4. **Runtime cannot-tell (`u02`)**: in `naroth/naroth_cli/repo_answers.py`, catch
   runtime/performance questions ("slowest", "fastest", "runtime", "how long",
   "memory") early and return a plain "I cannot tell without running or profiling
   it, and I will not guess." reply. Right now repo keywords route it to the file
   summary.

## What this holdout does not prove

- Only 17 tasks in one small fixture with two levels. Other phrasings and edge
  cases are not covered.
- The edit tasks use shapes the native planner already claims to support; deeper
  repairs were not tested.
- No Docker: tests ran unsandboxed on the host with `--allow-tests`.
- The smallest fixes above are proposals; they were not applied or tested here.
