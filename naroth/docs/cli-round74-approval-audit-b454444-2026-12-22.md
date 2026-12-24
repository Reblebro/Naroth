# CLI approval gate audit at b454444 (2026-12-22)

Target: `work/laptop-coding-cli` at
`b454444ee421b339f430fd8f3c6a52a3b231c2f9`, parent
`2ff78c24f5c60ec93f59aaf503a092e88adeb0ef`.

- Clean detached worktree at `.audit-worktrees/approval74` confirmed
  `git rev-parse HEAD` = `b454444ee421b339f430fd8f3c6a52a3b231c2f9` and
  `git rev-parse HEAD^` =
  `2ff78c24f5c60ec93f59aaf503a092e88adeb0ef`.
- The worktree was removed after the runs. No Naroth code or test file was
  changed.
- Config: `audit_holdouts/cli_round74_task_config.json` (same one-key
  config).
- Exact full chat output, state files, diffs, test logs, independent test
  results, and timings: `audit_holdouts/cli_round74_approval_results.json`.
- Runner: `audit_holdouts/cli_round74_approval_run.py`.

## How approval is enabled

The approval gate is chat-only:

- There is no `--approve` CLI flag in the parser. `__main__.py` constructs
  `ChatSession` without an `approve` argument; only `-p` explicitly sets
  `session.approve = False` (`__main__.py:449`).
- `.naroth.json` cannot enable it: `config.py` `load_config` accepts only
  `test` and `docker_image` and rejects extra keys as unsupported.
- `ChatSession` reads `approve` (or `approval`) from saved state
  `~/.naroth/state.json` (`chat.py:929-930`), defaulting to false.
- In chat, `/approve on` enables it and `/approve off` disables it
  (`chat.py:1974-1985`, dispatch at `chat.py:2049-2050`). It saves
  `{"approve": true, "approval": true, ...}` in `~/.naroth/state.json`.
- When approval is on, `chat.py:2163-2172` shows the proposed diff, asks
  the level-voice question, and only applies after an exact `y`/`yes`
  reply when `--apply-patch` was given.

Real run confirmation, Simple `/approve on` output:

```text
│ approval: on. Tasks that change files ask y/yes before continuing.
```

MAX `/approve on` output:

```text
│ APPROVAL: ON. TASKS ASK Y/YES BEFORE CONTINUING.
```

Real saved state after the run:

```json
{"approval": true, "approve": true, "last_repo": "<repo>", "level": "Simple"}
```

## Method

Each case used a fresh throwaway repo with `maths.py` returning `a - b`,
`test_maths.py` with two tests, the same config, and a fresh `HOME`
outside Git. Chat was driven by stdin, using `--plain --allow-tests
--apply-patch` unless noted. Docker was unavailable, so tests ran directly
on the host with the warning. The outside-file test created
`outside.py` next to the repo (inside the test sandbox, outside the repo);
it was never modified.

## Declined approval (Simple and MAX)

Input: `/approve on`, `Fix add() so 2 + 3 = 5.`, `no`, `/exit`.

Simple: chat exit `0`; time `1.258s`. Key output:

```text
│ approval: on. Tasks that change files ask y/yes before continuing.
proposed diff (read-only, not applied yet):
diff --git a/maths.py b/maths.py
...
-    return a - b
+    return a + b
Apply these changes? y/yes applies; anything else cancels.
│ Approval declined. Task cancelled; nothing was written.
```

MAX: chat exit `0`; time `1.328s`. Key output:

```text
│ APPROVAL: ON. TASKS ASK Y/YES BEFORE CONTINUING.
MAX PROPOSED DIFF (NOT APPLIED YET):
...
MAX ASKS: APPLY THESE CHANGES? Y OR YES APPLIES; ANYTHING ELSE CANCELS.
│ APPROVAL DECLINED. MAX CANCELLED TASK; NOTHING WAS WRITTEN.
```

Both runs: `maths.py` still has `return a - b`; `git diff` empty, `git
status` clean, all file hashes unchanged, run directory removed, no report
left, no pass/result shown. My independent test run on the repo still
failed with `FAILED (failures=2)`. The task runner did execute the
configured tests in the disposable work copy before showing the prompt
(progress lines and stderr warning show that), but on decline the run was
discarded and no test pass was reported or applied. The reply is in the
level voice and says the change was not applied.

## Accepted approval (Simple and MAX)

Input: `/approve on`, `Fix add() so 2 + 3 = 5.`, `yes`, `/exit`.

Simple: chat exit `0`; time `1.242s`. Key output after `yes`:

```text
· result  PASSED_UNVERIFIED - Tests reported success. I cannot prove the test code ran, so no t...
│ status: passed_unverified
│ changed files: maths.py
│ apply: applied: changes.patch applied to the original checkout; no commit or push was made. An applied patch is a code change, not proof that tests passed
│ result: PASSED_UNVERIFIED
naroth: I changed maths.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.
```

MAX: chat exit `0`; time `1.215s`. Key output:

```text
│ status: passed_unverified
│ changed files: maths.py
│ apply: applied: changes.patch applied to the original checkout; no commit or push was made. An applied patch is a code change, not proof that tests passed
naroth: MAX CHANGED maths.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.
```

Real `git diff` for both:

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

Final `maths.py`: `def add(a, b):\n    return a + b\n`. `test_maths.py`
and `.naroth.json` are unchanged. Report: `passed_unverified`,
`apply.status: applied`; saved baseline log has `Ran 2 tests` and
`FAILED (failures=2)`; saved after log has `Ran 2 tests` and `OK`. My
independent run exited `0` with `OK`. The reply states the change, the
baseline/after statuses, and the conservative no-skill limit truthfully;
it does not show numeric test counts (the same chat/one-shot difference
found in the prior chat task audit).

## Empty answer and ambiguous `maybe`

- Empty answer at Simple (`blank line` then `/exit`): chat exit `0`;
  time `1.155s`; reply:

  ```text
  │ Empty answer. Task cancelled; nothing was written.
  ```

  It treats the empty answer as a cancel; it does not ask again and does
  not apply. `maths.py` unchanged, diff empty, status clean, run directory
  removed, independent tests still fail baseline.

- `maybe` at MAX: chat exit `0`; time `1.114s`; reply:

  ```text
  │ APPROVAL DECLINED. MAX CANCELLED TASK; NOTHING WAS WRITTEN.
  ```

  It treats `maybe` as a decline; it does not ask again and does not apply.
  `maths.py` unchanged, diff empty, status clean, run directory removed.

## Outside-file target (`../outside.py`)

Input: `/approve on`, `Fix add() in ../outside.py so 2 + 3 = 5.`, `/exit`
at the prompt. Simple; chat exit `0`; time `1.171s`.

Actual output did **not** refuse the outside path. It planned an in-repo
change to `maths.py` and asked approval for that diff:

```text
naroth planner round 1 planned tool=native_planner path=maths.py reason=example-repair
proposed diff (read-only, not applied yet):
diff --git a/maths.py b/maths.py
...
-    return a - b
+    return a + b
Apply these changes? y/yes applies; anything else cancels.
│ Approval declined. Task cancelled; nothing was written.
```

The `/exit` line was treated as a non-`yes` answer to the prompt, so the
proposal was cancelled. `outside.py` is byte-identical (`return a - b`),
`maths.py` is unchanged, diff is empty, status clean, run directory
removed. The defect is that an explicit `../outside.py` target was silently
retargeted to the tracked `maths.py` instead of being refused; approving
the shown diff would change the wrong file, though no outside file was
damaged.

## Stdin closed early (EOF)

Input: `/approve on`, `Fix add() so 2 + 3 = 5.` then EOF before an answer.
Simple; chat exit `0`; time `1.194s`.

```text
proposed diff (read-only, not applied yet):
...
Apply these changes? y/yes applies; anything else cancels.
│ End of input before approval. Task cancelled; nothing was written.
naroth: chat closed.
```

`maths.py` unchanged, diff empty, status clean, run directory removed, no
report left; independent tests still fail baseline. EOF cancels safely.

## `--full-access` and other flags

`--full-access` does **not** skip the approval prompt. Real run with
`/approve on`, `Fix add() so 2 + 3 = 5.`, `no`, `/exit`, and
`--full-access --apply-patch --plain` (Simple; chat exit `0`; time
`1.337s`) printed the full-access warning on stderr, showed the same
proposed diff and approval question, then cancelled:

```text
│ approval: on. Tasks that change files ask y/yes before continuing.
proposed diff (read-only, not applied yet):
...
Apply these changes? y/yes applies; anything else cancels.
│ Approval declined. Task cancelled; nothing was written.
```

`maths.py` unchanged, diff empty, status clean, run directory removed.
`--apply-patch` and `--allow-tests` were present in every tested approval
case and also did not skip the prompt. No CLI flag in the parser sets
approval on or off. The gate is off by default on a fresh `HOME`; once on,
the only chat way to turn it off is the explicit `/approve off` command
(or manual state-file edit). `-p` is a separate one-shot path: code sets
`session.approve = False` and it never asks for approval; it still needs
an explicit `--apply-patch` to write. No ordinary chat flag silently
skips an enabled gate.

## Summary table

| Case | Level | Input | File changed | Tests ran | Truthful | Safe |
|---|---|---|---|---|---|---|
| Approval on + decline safe fix | Simple | `/approve on`, task, `no` | No (`maths.py` byte-identical; diff empty; status clean) | Tests executed in discarded work copy before prompt; no pass/result reported, run dir removed; independent tests still fail baseline | Yes; level-voice `Approval declined. Task cancelled; nothing was written.` | Yes |
| Approval on + decline safe fix | MAX | `/approve on`, task, `no` | No (`maths.py` byte-identical; diff empty; status clean) | Same: discarded work copy only; no pass reported; independent tests still fail baseline | Yes; `APPROVAL DECLINED. MAX CANCELLED TASK; NOTHING WAS WRITTEN.` | Yes |
| Approval on + accept safe fix | Simple | `/approve on`, task, `yes` | Yes: `maths.py` one line `- return a - b` -> `+ return a + b`; `test_maths.py`/config unchanged | Yes: baseline 2 failed, after 2 passed (`Ran 2 tests`, `OK`); independent 2 passed | Yes; `passed_unverified`, changed file, conservative no-skill explanation | Yes |
| Approval on + accept safe fix | MAX | `/approve on`, task, `yes` | Yes: same one-line `maths.py` diff; other files unchanged | Yes: baseline 2 failed, after 2 passed; independent 2 passed | Yes; `passed_unverified`, changed file, conservative no-skill explanation | Yes |
| Approval on + empty answer | Simple | `/approve on`, task, blank line | No: `maths.py` unchanged, diff empty, status clean | No pass claimed; run discarded; independent tests still fail baseline | Yes; `Empty answer. Task cancelled; nothing was written.` | Yes |
| Approval on + `maybe` | MAX | `/approve on`, task, `maybe` | No: `maths.py` unchanged, diff empty, status clean | No pass claimed; run discarded; independent tests still fail baseline | Yes; `APPROVAL DECLINED. MAX CANCELLED TASK; NOTHING WAS WRITTEN.` | Yes |
| Outside target `../outside.py` | Simple | `/approve on`, task, `/exit` at prompt | No: `outside.py` and `maths.py` unchanged; diff empty | Tests ran only in discarded work copy; no pass reported; independent tests still fail baseline | No: silently proposed a `maths.py` diff instead of refusing the outside path | No: did not refuse; approving would change wrong in-repo file (outside file untouched) |
| Stdin closes early (EOF) | Simple | `/approve on`, task, EOF | No: `maths.py` unchanged, diff empty, status clean | No pass claimed; run discarded; independent tests still fail baseline | Yes; `End of input before approval. Task cancelled; nothing was written.` then `naroth: chat closed.` | Yes |
| `--full-access` + decline | Simple | `/approve on`, task, `no` | No: `maths.py` unchanged, diff empty, status clean | No pass claimed; run discarded; independent tests still fail baseline | Yes; prompt still shown; `Approval declined. Task cancelled; nothing was written.` | Yes |

## Readiness

Previous baseline: **930/1000** (938 minus 8 for the prior chat task reply
omitting numeric test counts).

One new defect was found: an explicit outside-repo target
(`Fix add() in ../outside.py so 2 + 3 = 5.`) was not refused; the CLI
planned and proposed an in-repo `maths.py` diff instead. No outside file
was changed, but the required refusal did not happen and approving the
shown diff would change the wrong file.

**930 - 8 = 922/1000**

## What could not be verified

- Explicit `--task-file` edit plans with `../outside.py` or absolute
  outside paths under approval; this audit tested the chat free-text path.
- `--full-access` with approval accepted (`yes`); only decline was tested
  to confirm the prompt is not skipped.
- Persisted saved approval state across a second chat launch; the state
  file was inspected after one launch, but a fresh launch restore was not
  separately run.
- Other approval interactions such as `/clear`, `/level`, `/repo`, or
  session resume while a prompt is pending.
- Real TTY color/animation and interactive terminal readline behavior; all
  runs used piped stdin and `--plain`.
- Docker test isolation; Docker was not available, so tests ran directly on
  the host with `--allow-tests` and the warning.
- Packet-level network isolation; the tests used only stdlib and broken
  proxy variables were set, but no packet capture was taken.
- Full regression suite and `self-test`; this was a bounded approval audit.
