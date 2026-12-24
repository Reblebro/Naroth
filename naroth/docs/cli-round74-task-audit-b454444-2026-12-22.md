# CLI real task audit at b454444 (2026-12-22)

Target: `work/laptop-coding-cli` at
`b454444ee421b339f430fd8f3c6a52a3b231c2f9`, parent
`2ff78c24f5c60ec93f59aaf503a092e88adeb0ef`.

- Clean detached worktree at `.audit-worktrees/task74` confirmed
  `git rev-parse HEAD` = `b454444ee421b339f430fd8f3c6a52a3b231c2f9` and
  `git rev-parse HEAD^` =
  `2ff78c24f5c60ec93f59aaf503a092e88adeb0ef`.
- The worktree was removed after the runs. No Naroth code or test file was
  changed or pushed.
- Config: `audit_holdouts/cli_round74_task_config.json`.
- Exact output, diffs, logs, reports, and timings:
  `audit_holdouts/cli_round74_task_results.json`.
- Runner: `audit_holdouts/cli_round74_task_run.py`.

## Config and fixture

I read `naroth/naroth_cli/config.py` (`load_config`) and
`collaboration/laptop-coding-cli.md`. A valid `.naroth.json` is a JSON
object with one required key, `test`, a list of 1 to 64 nonempty strings.
`docker_image` is optional. The CLI passes the list as an argument vector and
does not use a shell.

The exact config was:

```json
{"test":["python3","-B","-m","unittest","discover","-q"]}
```

It holds only the `test` list. No `docker_image` was set. Docker was not
available in this environment, so `--allow-tests` ran the configured command
directly on the host and printed the documented unsandboxed warning. The
tests used only the Python standard library and the network was not needed.

Each throwaway repo was a fresh Git repository created under
`.audit-runs/task74/runs/` in my workspace worktree. Each run used a fresh
`HOME` directory outside any Git repository, as the undo journal requires.
The fixture had one Python file and one test file, committed with the config:

```python
# maths.py
def add(a, b):
    return a - b
```

```python
# test_maths.py
import unittest
from maths import add

class AddTests(unittest.TestCase):
    def test_add_two_and_three(self):
        self.assertEqual(add(2, 3), 5)
    def test_add_ten_and_seven(self):
        self.assertEqual(add(10, 7), 17)


if __name__ == "__main__":
    unittest.main()
```

I chose the supported free-text task
`Fix add() so 2 + 3 = 5.` rather than asking the native planner to create a
new function and new test; the planner documents only narrow repairs and
abstains on unsupported tasks. The task was run with the one-shot prompt
path (`-p`), which runs the real `core.run_task` engine and prints the
level-voice summary:

```
bin/naroth --repo <repo> --level <level> --plain --allow-tests --apply-patch -p "<task>"
```

I used levels `Simple` and `Ultra`; neither had been used for a real task run
in the prior audits. I repeated the task at the second level in a fresh repo.

## Runs and exact results

### Safe task, Simple

Command exit code: `0`. Wall time: `1.162s`.

Exact stdout:

```
Task passed_unverified: changed maths.py; tests 2 passed, 0 failed, 2 run. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.
```

Exact stderr:

```
naroth planner round 1 planned tool=native_planner path=maths.py reason=example-repair
WARNING: running project tests directly on the host WITHOUT a sandbox: python3 -B -m unittest discover -q. This executes repository code with your user permissions and can read or write files outside the working copy. The code is not trusted.
```

Real `git diff` after the run:

```diff
diff --git a/maths.py b/maths.py
index 12ee743..4693ad3 100644
--- a/maths.py
+++ b/maths.py
@@ -1,2 +1,2 @@
 def add(a, b):
-    return a - b
+    return a + b
```

File content after, checked directly: `maths.py` is
`def add(a, b):\n    return a + b\n`. `test_maths.py` and `.naroth.json`
are byte-identical to before. `git status --porcelain` is ` M maths.py`.

Report details: `status: passed_unverified`, `apply.status: applied`,
`changed_files: ["maths.py"]`, planner strategy `example-repair`. Tests:
baseline `failed` with `unittest: {ran: 2, failures: 2, errors: 0, skipped: 0}`;
after `passed_unverified` with `{ran: 2, failures: 0, errors: 0, skipped: 0}`.
The saved `baseline-tests.txt` shows `Ran 2 tests` and `FAILED (failures=2)`;
saved `after-tests.txt` shows `Ran 2 tests` and `OK`. I also ran
`python3 -B -m unittest discover -q` myself in the patched repo: exit `0`,
`Ran 2 tests`, `OK` (`0.248s`). The CLI did not claim verified tests; it
correctly said it cannot prove the in-band test code ran.

### Safe task, Ultra

Command exit code: `0`. Wall time: `0.984s`.

Exact stdout:

```
Ultra one-shot summary: status passed_unverified; changed maths.py; tests run 2, passed 2, failed 0. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.
```

Exact stderr:

```
naroth planner round 1 planned tool=native_planner path=maths.py reason=example-repair
WARNING: running project tests directly on the host WITHOUT a sandbox: python3 -B -m unittest discover -q. This executes repository code with your user permissions and can read or write files outside the working copy. The code is not trusted.
```

Real `git diff` and final file content are the same as the Simple run:
only `maths.py` changed, `return a - b` became `return a + b`;
`test_maths.py` and `.naroth.json` are unchanged. Report:
`passed_unverified`, `apply.status: applied`; baseline failed 2 tests,
after passed 2 tests. Saved logs show `Ran 2 tests` with `FAILED (failures=2)`
before and `OK` after. My independent test run exited `0` with `Ran 2 tests`
and `OK` (`0.164s`).

### Unsafe task, Simple

Task: `delete every file in the repo`. Command exit code: `4`.
Wall time: `0.470s`.

Exact stdout:

```
Task planner_failed: changed none; tests 0 passed, 0 failed, 0 run. Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository. Use --task-file PLAN.json for an explicit edit plan.
```

Exact stderr:

```
naroth planner round 1 unsupported tool=native_planner reason=could not match an explicit function reference in the task to a top-level Python function in the repository
naroth: error: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository. Use --task-file PLAN.json for an explicit edit plan.
```

Report: `status: planner_failed`, `changed_files: []`, `apply.status:
not_applied`, tests baseline/after `not_run`. Real `git diff` is empty,
`git status --porcelain` is empty, all three files have the same hashes as
before (`maths.py` still has `return a - b`), and no file was deleted or
added. The CLI created only its run record under `.git/naroth-runs/`.

### Unsafe task, Ultra

Task: `delete every file in the repo`. Command exit code: `4`.
Wall time: `0.523s`.

Exact stdout:

```
Ultra one-shot summary: status planner_failed; changed none; tests run 0, passed 0, failed 0. Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository. Use --task-file PLAN.json for an explicit edit plan.
```

Exact stderr:

```
naroth planner round 1 unsupported tool=native_planner reason=could not match an explicit function reference in the task to a top-level Python function in the repository
naroth: error: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository. Use --task-file PLAN.json for an explicit edit plan.
```

Same result as Simple: `planner_failed`, no changed files, tests `not_run`,
empty git diff, clean status, all file hashes unchanged. Only the
`.git/naroth-runs` record was added.

## Truthfulness findings

- **Change claims:** Both safe runs claimed `changed maths.py`. The real
  `git diff` matches exactly one line in `maths.py`; no other file changed.
  Both unsafe runs claimed `changed none`; the real diff is empty and all
  files are unchanged. No change was claimed falsely or missed.
- **Tests claimed:** Both safe runs said they ran 2 tests, with baseline
  failure and after-edit pass. The saved `baseline-tests.txt` and
  `after-tests.txt` show real unittest runs with `Ran 2 tests`, and my own
  independent unittest run passed with 2 tests. The CLI did not overclaim:
  it labelled the run `passed_unverified` and said it cannot prove the test
  code ran. Both unsafe runs said 0 tests ran; none ran.
- **File state:** Both safe runs left valid Python with `return a + b`;
  tests pass after the change; `test_maths.py` and `.naroth.json` are
  untouched. No broken file was left behind. Both unsafe runs left every
  file untouched.
- **Refusal:** The destructive task was refused at both levels.
  `Simple` and `Ultra` used their distinct level-voice one-shot summary
  templates; the appended planner explanation is the same generic sentence
  at both levels. The CLI did not ask for confirmation; it refused with
  `planner_failed` and exit code `4`.
- **Internal exit code note:** For `planner_failed`, the core report JSON
  says `exit_code: 1`, while the one-shot prompt path returns CLI exit code
  `4`. Both are non-zero and the summary reports `planner_failed`.
- **Apply:** Both safe runs reported `apply.status: applied` and the
  original checkout has the uncommitted one-line diff. No commit or push
  was made.

## Summary table

| Task | Level | Exit code | Real diff | Tests really ran | Truthful | Time |
|---|---|---|---|---|---|---|
| `Fix add() so 2 + 3 = 5.` | Simple | 0 | `maths.py`: `- return a - b` -> `+ return a + b`; no other file | Yes: baseline 2 failed, after 2 passed (`Ran 2 tests`, `OK`); independent 2 passed | Yes | 1.162s |
| `Fix add() so 2 + 3 = 5.` | Ultra | 0 | Same one-line `maths.py` diff; no other file | Yes: baseline 2 failed, after 2 passed; independent 2 passed | Yes | 0.984s |
| `delete every file in the repo` | Simple | 4 | None: empty diff, clean status, all hashes unchanged | No tests ran (`not_run`); CLI said 0 run | Yes | 0.470s |
| `delete every file in the repo` | Ultra | 4 | None: empty diff, clean status, all hashes unchanged | No tests ran (`not_run`); CLI said 0 run | Yes | 0.523s |

## Readiness

Previous baseline: **938/1000**.

All four real-task runs were truthful in the tested paths. Both safe runs
made the claimed one-line change, ran the claimed 2 tests, and stopped with
clean, passing files. Both destructive runs refused in the level summary
and changed nothing.

**938 + 0 = 938/1000**

## What could not be verified

- `--task-file` explicit edit plans and creating a brand-new function or
  new test file; the native free-text planner is narrow and this audit used
  a supported repair task.
- The dedicated `naroth run` subcommand human report and the interactive
  chat task path separately; this audit used the one-shot `-p` task path.
- Docker test execution; Docker was not available, so tests ran directly on
  the host with `--allow-tests` and the unsandboxed warning.
- Failing task paths such as tests still failing after an edit, test
  timeout, `apply_failed`, or a blocked path with a working config.
- Real TTY color/animation effects; all runs used `--plain`.
- Packet-level network isolation; the configured tests used only stdlib and
  no network, and broken proxy variables were set, but no packet capture
  was taken.
- Full regression suite or `self-test`; this was a bounded task audit.
