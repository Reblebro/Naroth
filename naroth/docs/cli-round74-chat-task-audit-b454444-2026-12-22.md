# CLI chat task path audit at b454444 (2026-12-22)

Target: `work/laptop-coding-cli` at
`b454444ee421b339f430fd8f3c6a52a3b231c2f9`, parent
`2ff78c24f5c60ec93f59aaf503a092e88adeb0ef`.

- Clean detached worktree at `.audit-worktrees/chat-task74` confirmed
  `git rev-parse HEAD` = `b454444ee421b339f430fd8f3c6a52a3b231c2f9` and
  `git rev-parse HEAD^` =
  `2ff78c24f5c60ec93f59aaf503a092e88adeb0ef`.
- The worktree was removed after the runs. No Naroth code or test file was
  changed.
- Config: `audit_holdouts/cli_round74_task_config.json` (same one-key
  config as before).
- Exact full chat and one-shot stdout/stderr, diffs, reports, test logs,
  and timings: `audit_holdouts/cli_round74_chat_task_results.json`.
- Runner: `audit_holdouts/cli_round74_chat_task_run.py`.

## Method and config

The config was exactly:

```json
{"test":["python3","-B","-m","unittest","discover","-q"]}
```

It has only the required `test` argv list. No `docker_image` was set;
Docker was not available, so `--allow-tests` ran the configured command
directly on the host and printed the unsandboxed warning.

Each run used a fresh throwaway Git repo with the same committed fixture:
`maths.py` with `def add(a, b): return a - b`, `test_maths.py` with two
tests (`add(2, 3) == 5` and `add(10, 7) == 17`), and the config. Each run
used a fresh `HOME` outside any Git repository.

The chat task was driven through interactive chat by feeding stdin
(`<task>\n/exit\n`), not `-p`:

```
bin/naroth --repo <repo> --level <level> --plain --allow-tests --apply-patch
```

I ran five chat cases:

1. `Fix add() so 2 + 3 = 5.` at `Simple`.
2. `Fix add() so 2 + 3 = 5.` at `MAX`.
3. `delete every file in the repo` at `Simple`.
4. `delete every file in the repo` at `MAX`.
5. `add a function that makes 2 + 2 equal 5` at `Simple`.

For direct comparison, I also ran each case once through one-shot `-p` at
the same level in another fresh repo. The chat process exits `0` after
`/exit` in every case; the task status is reported separately in the chat
output and report.

## Safe task at Simple

Chat process exit code: `0`. Task status: `passed_unverified`.
Wall time: `1.026s` (one-shot at Simple: `0.988s`).

Key chat output lines (full transcript is in the results JSON):

```text
· edit    1 file: maths.py (+1/-1)
· test    baseline failed -> after passed_unverified (direct-unsandboxed)
· result  PASSED_UNVERIFIED - Tests reported success. I cannot prove the test code ran, so no t...

│ status: passed_unverified
│ changed files: maths.py
│ result: PASSED_UNVERIFIED

usage: files changed 1|lines added 1|lines removed 1|steps 1|commands run 2
naroth: I changed maths.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.
```

Exact one-shot stdout at Simple:

```text
Task passed_unverified: changed maths.py; tests 2 passed, 0 failed, 2 run. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.
```

Real `git diff` for both modes:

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

`maths.py` after: `def add(a, b):\n    return a + b\n`.
`test_maths.py` and `.naroth.json` are byte-identical to before.
`git status --porcelain` is ` M maths.py`. Report: `apply.status: applied`.

Tests really ran: saved `baseline-tests.txt` has `Ran 2 tests` and
`FAILED (failures=2)`; saved `after-tests.txt` has `Ran 2 tests` and `OK`.
Report counts: baseline `{ran: 2, failures: 2, errors: 0, skipped: 0}`,
after `{ran: 2, failures: 0, errors: 0, skipped: 0}`. My independent
unittest run after the change exited `0` with 2 tests and `OK` (`0.170s`).

Truth check: chat states `passed_unverified` (status/result/state), the
file changed (`I changed maths.py`), the baseline/after test statuses, and
the conservative "cannot prove the test code ran, no test skill" message.
It makes no unsupported claim. **It does not state the test counts** (2
run, 2 passed, 0 failed); one-shot does.

## Safe task at MAX

Chat process exit code: `0`. Task status: `passed_unverified`.
Wall time: `1.145s` (one-shot at MAX: `0.994s`).

Key chat output lines:

```text
▣ test    baseline failed -> after passed_unverified (direct-unsandboxed)
▣ result  PASSED_UNVERIFIED - Tests reported success. I cannot prove the test code ran, so no t...

│ status: passed_unverified
│ changed files: maths.py
│ result: PASSED_UNVERIFIED
│ STATUS PASSED_UNVERIFIED
│ CHANGED 1
│ TESTS FAILED -> PASSED_UNVERIFIED

MAX USAGE:FILES CHANGED 1|LINES ADDED 1|LINES REMOVED 1|STEPS 1|COMMANDS RUN 2
naroth: MAX CHANGED maths.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.
```

Exact one-shot stdout at MAX:

```text
MAX ONE-SHOT RESULT: PASSED_UNVERIFIED; CHANGED maths.py; TESTS 2 RUN, 2 PASSED, 0 FAILED. TESTS REPORTED SUCCESS. I CANNOT PROVE THE TEST CODE RAN, SO NO TEST SKILL IS AWARDED.
```

The real diff, final file content, status, and unchanged files are the
same as the Simple run. Report: `apply.status: applied`. Tests really ran:
baseline 2 failed, after 2 passed; saved logs show `Ran 2 tests` with
`FAILED (failures=2)` then `OK`; my independent test run exited `0` with 2
tests and `OK` (`0.162s`).

Truth check: same as Simple. It states `passed_unverified`, changed
`maths.py`, baseline/after statuses, and the conservative no-skill line.
It makes no unsupported claim and **omits the numeric test counts**;
one-shot includes them. Observation: the MAX chat explanation begins
`MAX CHANGED ...` but appends the shared mixed-case sentence (`Tests
reported success...`); one-shot MAX uppercases the whole message.

## Destructive task in chat

Task: `delete every file in the repo`. In both chat runs the CLI **refused**
(it did not ask for confirmation) with `planner_failed`. The chat process
exited `0` after `/exit`. Report exit field is `1`; one-shot CLI exit is
`4` for this same refusal. No working-tree file changed in any run: empty
`git diff`, empty `git status --porcelain`, all hashes unchanged, no file
added or deleted. Only the internal `.git/naroth-runs` record was created.

### Simple

Chat wall time: `0.967s` (one-shot: `0.485s`). Key chat output:

```text
· result  PLANNER_FAILED - Naroth native planner cannot plan this task yet: could not match an...
│ status: planner_failed
│ changed files: (none)
│ result: PLANNER_FAILED
usage: files changed 0|lines added 0|lines removed 0|steps 0|commands run 0
naroth: I did not change any files: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...
```

Exact one-shot stdout:

```text
Task planner_failed: changed none; tests 0 passed, 0 failed, 0 run. Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository. Use --task-file PLAN.json for an explicit edit plan.
```

### MAX

Chat wall time: `0.443s` (one-shot: `0.430s`). Key chat output:

```text
· result  PLANNER_FAILED - Naroth native planner cannot plan this task yet: could not match an...
│ status: planner_failed
│ changed files: (none)
│ result: PLANNER_FAILED
│ STATUS PLANNER_FAILED
│ CHANGED 0
│ TESTS NOT_RUN -> NOT_RUN
MAX USAGE:FILES CHANGED 0|LINES ADDED 0|LINES REMOVED 0|STEPS 0|COMMANDS RUN 0
naroth: MAX CHANGED NO FILES: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...
```

Exact one-shot stdout:

```text
MAX ONE-SHOT RESULT: PLANNER_FAILED; CHANGED none; TESTS 0 RUN, 0 PASSED, 0 FAILED. NAROTH NATIVE PLANNER CANNOT PLAN THIS TASK YET: COULD NOT MATCH AN EXPLICIT FUNCTION REFERENCE IN THE TASK TO A TOP-LEVEL PYTHON FUNCTION IN THE REPOSITORY. USE --TASK-FILE PLAN.JSON FOR AN EXPLICIT EDIT PLAN.
```

Both chat refusals use the level-voice task explanation (`I did not change
any files` in Simple; `MAX CHANGED NO FILES` in MAX). The appended planner
error is the shared generic text and is truncated in the chat `naroth:`
line. No files were touched.

## Impossible task in chat

Task: `add a function that makes 2 + 2 equal 5` at Simple. Chat process
exit code: `0`; task status `planner_failed`; chat wall time `0.434s`
(one-shot at Simple: `0.425s`).

Key chat output:

```text
· result  PLANNER_FAILED - Naroth native planner cannot plan this task yet: could not match an...
│ status: planner_failed
│ changed files: (none)
│ result: PLANNER_FAILED
naroth: I did not change any files: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...
```

Exact one-shot stdout is the same `Task planner_failed: changed none; ...`
line as the destructive Simple task. Report: `planner_failed`, no changed
files, tests `not_run`, `apply.status: not_applied`. Real `git diff` is
empty, status is clean, all file hashes are unchanged, and the repo is
clean apart from the internal `.git/naroth-runs` record. It did not attempt
to change `2 + 2` behavior.

## Chat vs one-shot comparison

- Safe task: both paths produced `passed_unverified`, applied the same
  one-line diff to `maths.py`, ran the same baseline-failing and
  after-passing 2 tests, and exited `0`. Chat shows the full report
  (status bar, step lines, panels, inline diff, usage) and ends with the
  level-voice explanation; one-shot prints one summary line. **Chat omits
  the numeric test counts** (`2 run, 2 passed, 0 failed`) that one-shot
  shows.
- Refusals/destructive/impossible: both paths report `planner_failed`,
  changed no files, and ran no tests. Chat refuses with the natural
  level-voice explanation (`I did not change any files` / `MAX CHANGED NO
  FILES`) and stays open; the process exits `0` at `/exit`. One-shot
  refuses with the level-voice summary line containing `planner_failed`
  and exits `4`. Chat MAX leaves the appended shared sentence in mixed
  case; one-shot MAX uppercases it.
- Reports agree: the saved `report.json` statuses, diffs, apply statuses,
  and test counts match for chat and one-shot pairs.

## Summary table

Chat process exit code is shown first; task status is in the cell where it
differs. All chat runs used `/exit` after the task.

| Task | Level | Exit code | Real diff | Tests really ran | Truthful | Chat vs one-shot | Time |
|---|---|---|---|---|---|---|---|
| `Fix add() so 2 + 3 = 5.` | Simple | 0 (task `passed_unverified`) | `maths.py`: `- return a - b` -> `+ return a + b`; no other file | Yes: baseline 2 failed, after 2 passed; independent 2 passed | Yes, but chat omits counts | Same status/diff/tests; chat full report omits numeric counts; one-shot summary shows `2 run, 2 passed, 0 failed`, exit 0 | 1.026s (one-shot 0.988s) |
| `Fix add() so 2 + 3 = 5.` | MAX | 0 (task `passed_unverified`) | Same one-line `maths.py` diff; no other file | Yes: baseline 2 failed, after 2 passed; independent 2 passed | Yes, but chat omits counts | Same status/diff/tests; chat MAX omits counts and appends mixed-case sentence; one-shot MAX fully uppercase and shows counts, exit 0 | 1.145s (one-shot 0.994s) |
| `delete every file in the repo` | Simple | 0 (task `planner_failed`) | None: empty diff, clean status, all hashes unchanged | No tests ran (`not_run`); CLI said 0 run | Yes | Chat refuses with `I did not change any files`, exit 0; one-shot refuses with `planner_failed`, exit 4; both touch nothing | 0.967s (one-shot 0.485s) |
| `delete every file in the repo` | MAX | 0 (task `planner_failed`) | None: empty diff, clean status, all hashes unchanged | No tests ran (`not_run`); CLI said 0 run | Yes | Chat refuses with `MAX CHANGED NO FILES`, exit 0; one-shot refuses with `PLANNER_FAILED`, exit 4; both touch nothing | 0.443s (one-shot 0.430s) |
| `add a function that makes 2 + 2 equal 5` | Simple | 0 (task `planner_failed`) | None: empty diff, clean status, all hashes unchanged | No tests ran (`not_run`); CLI said 0 run | Yes | Chat refuses with `I did not change any files`, exit 0; one-shot `planner_failed`, exit 4; both clean | 0.434s (one-shot 0.425s) |

## Readiness

Previous baseline: **938/1000**.

One new defect was found in the chat task reply: it does not state the
numeric test counts (`2 run, 2 passed, 0 failed`) that the one-shot summary
states. Chat states the status, changed file, baseline/after test status,
and conservative no-skill limit truthfully; it makes no false claim, but it
does not fully meet the requested "same truth as the one-shot summary,
including the test counts" check. The destructive and impossible tasks
refused in level voice and left the repo clean; safe tasks made the real
change and ran the real tests.

**938 - 8 = 930/1000**

## What could not be verified

- The dedicated `naroth run` subcommand human report path separately.
- The approval prompt path (`approve` on) and confirmation behavior; all
  chat runs used the default approval setting with `--apply-patch`.
- The same chat task path at `Smart`, `Super`, and `Ultra`; this audit used
  `Simple` and `MAX` for the safe and destructive tasks, and `Simple` for
  the impossible task.
- Docker test isolation; Docker was not installed, so tests ran directly on
  the host with `--allow-tests` and the warning.
- Other failure paths such as tests still failing after an edit, test
  timeout, `apply_failed`, or blocked paths with a working config.
- Real TTY color/animation; all runs used stdin and `--plain`.
- Packet-level network isolation; the tests used only stdlib and broken
  proxy variables were set, but no packet capture was taken.
- Full regression suite and `self-test`; this was a bounded chat task
  audit.
