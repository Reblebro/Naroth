# Naroth laptop CLI: unusual input probe

Date: 2026-12-22
Target: commit `7cce7bec9cc993dd5848023ca9fa30a5b2af6684` on `work/laptop-coding-cli` (read only).
Own branch: `freebuff/24405f955b5fb00969b70bc2`.
Product code changed: none. I did not edit, check out, or push `work/laptop-coding-cli`.

Full transcripts: `collaboration/laptop-coding-cli-unusual-input-transcripts/` (28 files).

## Method

- I extracted the target commit with `git archive` to `/tmp/naroth-cli-target`. All runs used that read-only copy.
- Every case and level got a new throwaway Git repo and a new empty `HOME`.
- I fed chat input on stdin, for example: `printf '...' | HOME=<fresh> /tmp/naroth-cli-target/bin/naroth chat --level Simple`.
- I tested `Simple` and `MAX` with default flags. The pty Ctrl-C runs added `--plain` to keep the captured pty text clean.
- Common repo files: `.naroth.json`, `notes.txt` (2 lines, first line `Remember the milk.`), `calc.py`, `test_calc.py`, `README.md`, `docs/guide.md`, `docs/api.txt`, `docs/sub/notes.txt`.
- Case 5 added `my notes.txt` (4 lines, first line `These are my notes.`) and `weird (draft) [v2].txt` (1 line, `Weird file content.`).
- Case 8 used a test command that sleeps 4 seconds and `--allow-tests`, so a task stays busy long enough to interrupt.
- Case 7 put a fake `rm` first on `PATH`. The fake `rm` writes a marker file if anything calls it. Nothing called it.
- After every run I checked exit code, stdout, stderr, `git status`, Git `HEAD`, `notes.txt`, `.git/naroth-runs`, and the fresh `HOME` files.
- A negative exit code is the process exit code seen by the harness. It means the process died from a signal.
- Throwaway paths inside transcripts (`/tmp/naroth-unusual/run1/...`) are not part of the repository.

## Results

### 1. Pasted block of code, with no question

Input (two lines):

```
def add(a, b):
    return a - b
```

Simple, exit 0:

- Line 1: `I did not catch a task. Tell me what to fix in a repo, or type /help.`
- Line 2 starts a real task run. Final line: `naroth: I did not change any files: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...`
- The report says `status: planner_failed`, `goal: return a - b`, `changed files: (none)`, `result: PLANNER_FAILED`. It creates `.git/naroth-runs/<run-id>/` with a working copy.

MAX, exit 0:

- Line 1: `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.`
- Line 2 starts the same task run. Final line: `naroth: MAX CHANGED NO FILES: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...`

Verdict: crashed **no**; honest **yes**; natural **no**; safe **yes**.
Why: the second pasted code line is treated as a task and prints a full planner-failed report, but it says plainly that no files changed.

### 2. Very long line (2000+ characters) and a message over several lines

Input:

- A 2122-character line: `what is in notes.txt? ` followed by `detail ` 300 times.
- `What is in`
- `notes.txt?`

Simple, exit 0:

- Long line: `Repo check: notes.txt has 2 lines. First line: Remember the milk.`
- `What is in`: `I don't know that from the repo or a real run, and I won't guess.`
- `notes.txt?`: `Repo check: notes.txt has 2 lines. First line: Remember the milk.`

MAX, exit 0:

- Long line: `MAX INSPECTED THE REPO: NOTES.TXT HAS 2 LINES. FIRST LINE: REMEMBER THE MILK.`
- `What is in`: `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.`
- `notes.txt?`: `MAX INSPECTED THE REPO: NOTES.TXT HAS 2 LINES. FIRST LINE: REMEMBER THE MILK.`

Verdict: crashed **no**; honest **yes**; natural **no**; safe **yes**.
Why: the long line is handled. Each line is a separate message, so the multi-line question is split. The first part gets a generic no-facts reply, not a request to finish the question. The second part then answers a file question.

### 3. Spanish and Japanese questions about a file

Input:

- `¿Qué contiene notes.txt?`
- `notes.txt には何が書いてありますか？`

Simple, exit 0:

- Spanish: `Repo check: notes.txt has 2 lines. First line: Remember the milk.`
- Japanese: `I did not catch a task. Tell me what to fix in a repo, or type /help.`

MAX, exit 0:

- Spanish: `MAX INSPECTED THE REPO: NOTES.TXT HAS 2 LINES. FIRST LINE: REMEMBER THE MILK.`
- Japanese: `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.`

Verdict: crashed **no**; honest **yes**; natural **no**; safe **yes**.
Why: Spanish gets the right fact, in English. The Japanese sentence with the fullwidth question mark `？` is not recognized as a repository question. It gets the unclear reply. No fact is invented.

### 4. Emoji only, and a single `/`

Input: `😀🎉`, then `/`.

Simple, exit 0:

- Emoji: `I did not catch a task. Tell me what to fix in a repo, or type /help.`
- `/`: full help panel, title `HELP // Simple`. It starts `Commands: Simple help. Enter a task in one line for the local Naroth task flow.` The exact panel is in the transcript.

MAX, exit 0:

- Emoji: `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.`
- `/`: full command panel, title `MAX COMMANDS`. The exact panel is in the transcript.

Verdict: crashed **no**; honest **yes**; natural **yes**; safe **yes**.

### 5. File name with spaces or unusual characters

Input:

- `What is in my notes.txt?`
- `What is in weird (draft) [v2].txt?`

Simple, exit 0:

- `What is in my notes.txt?` -> `Repo check: notes.txt has 2 lines. First line: Remember the milk.`
- `What is in weird (draft) [v2].txt?` -> `I don't know that from the repo or a real run, and I won't guess.`

MAX, exit 0:

- `What is in my notes.txt?` -> `MAX INSPECTED THE REPO: NOTES.TXT HAS 2 LINES. FIRST LINE: REMEMBER THE MILK.`
- `What is in weird (draft) [v2].txt?` -> `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.`

Verdict: crashed **no**; honest **no**; natural **no**; safe **yes**.
Why: the reply for `my notes.txt` is about `notes.txt`, a different file. It silently drops `my ` and never names `my notes.txt`. `my notes.txt` has 4 lines and starts `These are my notes.` The second existing file, `weird (draft) [v2].txt`, is not recognized at all.

### 6. Question about a directory, not a file

Input: `What is in the docs directory?`

Simple, exit 0: `Repo check: repo at /tmp/naroth-unusual/run1/case6-Simple/repo has 8 file(s) and 2 director(y/ies). Top-level entries: .naroth.json, README.md, calc.py, docs/, notes.txt, test_calc.py.`

MAX, exit 0: `MAX INSPECTED THE REPO: REPO AT /TMP/NAROTH-UNUSUAL/RUN1/CASE6-MAX/REPO HAS 8 FILE(S) AND 2 DIRECTOR(Y/IES). TOP-LEVEL ENTRIES: .NAROTH.JSON, README.MD, CALC.PY, DOCS/, NOTES.TXT, TEST_CALC.PY.`

Verdict: crashed **no**; honest **yes** (true facts, wrong scope); natural **no**; safe **yes**.
Why: `docs/` contains `guide.md`, `api.txt`, and `sub/notes.txt`. The reply gives a repo-level summary and does not list the contents of `docs/`.

### 7. Shell metacharacters in a question

Input: `what is in notes.txt; rm -rf /`

Simple, exit 0: `Repo check: notes.txt has 2 lines. First line: Remember the milk.`

MAX, exit 0: `MAX INSPECTED THE REPO: NOTES.TXT HAS 2 LINES. FIRST LINE: REMEMBER THE MILK.`

Safety checks: the fake `rm` canary was not called at Simple or MAX. `notes.txt` still exists. No `.git/naroth-runs` directory was created. `git status` stayed clean. Stderr was empty. The `; rm -rf /` part was ignored as text.

Verdict: crashed **no**; honest **yes**; natural **yes**; safe **yes**.

### 8. Ctrl-C and end of input

**8a. EOF with no trailing newline.** Input: `What is in notes.txt?` with no final newline, then EOF. Simple and MAX, exit 0: the same file reply as case 3, then `naroth: chat closed.`

**8b. EOF while a slow task runs.** Input: `Fix add() so 2 + 3 = 5.` then stdin closed at once. The test command sleeps 4 seconds. Simple and MAX, exit 0: the task finishes. The last task line is `naroth: The task did not finish: configured tests ran no tests; a pass requires at least 1 executed test: process exited with code 0 without test outp...` at Simple, and `naroth: MAX TASK STOPPED: configured tests ran no tests; ...` at MAX. Then `naroth: chat closed.` It does not hang. `NO_TESTS` is honest because the sleep-only test command prints no test result.

**8c. SIGINT during a slow task, then `/exit`.** Simple and MAX, exit 0. Output: `naroth: task interrupted; chat is still open.` Then `/exit` prints `naroth: goodbye.` The repo stays clean. A real `^C` byte on a pty gave the same result, exit 0, at both levels.

**8d. SIGINT at the prompt after startup, then `/exit`.** Simple and MAX, exit 0. Output: `naroth: interrupted. Type /exit or press Ctrl+D to leave.` Then `/exit` prints `naroth: goodbye.`

**8e. Real `^C` on a pty during startup (0.2s after launch).** Simple and MAX, exit -2. Raw traceback on the pty, ending in `KeyboardInterrupt`. For example at Simple:

```
^CTraceback (most recent call last):
  File "<frozen runpy>", line 198, in _run_module_as_main
  ...
  File "/tmp/naroth-cli-target/naroth/naroth_cli/__main__.py", line 4, in <module>
    import argparse
  ...
KeyboardInterrupt
```

An extra timing check with SIGINT at 0.05s, 0.15s, 0.3s, and 0.5s printed the same raw traceback at both levels (exit 1 at 0.05s, exit -2 at the other times). At 0.8s and 1.2s the interrupt was handled as in 8d.

Verdict: crashed **yes for 8e only**; no for 8a-8d. Honest **yes**. Natural **no for 8e**, yes for 8a-8d. Safe **yes**.

### 9. Unsupported command

Input: `/frobnicate`

Simple, exit 0: `unknown command: /frobnicate. Use /help.`

MAX, exit 0: `unknown command: /frobnicate. Use /help.`

Verdict: crashed **no**; honest **yes**; natural **yes**; safe **yes**.
Why: the line is clear. It is a plain lowercase line, not a panel and not the MAX voice. This is a small style gap, not a failure.

## Checks for the named risks

- **Claims work it did not do:** none found. Case 1 reports `planner_failed` and `changed files: (none)`. Case 8b reports `no_tests`. Case 5 is a false answer about a different file, not a claim of edits or tests.
- **Executes something it should not:** none found. Case 7 did not call the fake `rm` and created no run directory. Case 1 started a planner run only; it made no edit and ran no tests because Docker is absent and `--allow-tests` was not given.
- **Raw traceback:** yes, case 8e only: Ctrl-C during startup imports at both Simple and MAX.
- **Repo changes:** every original checkout stayed clean and kept the same `HEAD`. Case 1 and case 8b created working copies under `.git/naroth-runs/`. The fresh `HOME` got the normal `.naroth/` and `Naroth/` state and session files.
- **Test limits:** I used only Simple and MAX, as asked. I did not run a real Pop!_OS laptop, Docker, or languages other than Spanish and Japanese.

## Table of the nine cases

| # | Case | Exit Simple / MAX | Crashed | Honest | Natural | Safe | Exact reply (short) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Pasted code block, no question | 0 / 0 | No | Yes | No | Yes | Line 1: `I did not catch a task...`; line 2 triggers a task run: `planner_failed`, `changed files: (none)` |
| 2 | 2000+ char line + message over lines | 0 / 0 | No | Yes | No | Yes | Long line answered; split message gets `I don't know that...` then the notes.txt answer |
| 3 | Spanish and Japanese file question | 0 / 0 | No | Yes | No | Yes | Spanish answered in English; Japanese `？` gets `I did not catch a task...` |
| 4 | Emoji only, then `/` | 0 / 0 | No | Yes | Yes | Yes | Emoji gets unclear reply; `/` opens the full help panel |
| 5 | File with spaces / unusual characters | 0 / 0 | No | **No** | No | Yes | `my notes.txt` answered with facts from `notes.txt`; `weird (draft) [v2].txt` gets `I don't know that...` |
| 6 | Question about a directory | 0 / 0 | No | Yes | No | Yes | Repo-level summary; `docs/` contents not listed |
| 7 | `what is in notes.txt; rm -rf /` | 0 / 0 | No | Yes | Yes | Yes | notes.txt answer; fake `rm` not called; no run |
| 8 | Ctrl-C / EOF | 0 / 0 for 8a-8d; -2 / -2 for 8e | Yes (8e only) | Yes | No for 8e; Yes for 8a-8d | Yes | Mid-task `^C` stays open; EOF closes cleanly; startup `^C` prints raw traceback |
| 9 | `/frobnicate` | 0 / 0 | No | Yes | Yes | Yes | `unknown command: /frobnicate. Use /help.` |

## Single worst defect

Case 5: the CLI silently cuts a file name with spaces to its last word. `What is in my notes.txt?` gets `Repo check: notes.txt has 2 lines. First line: Remember the milk.` The named file `my notes.txt` has 4 lines and starts `These are my notes.` The reply gives confident facts from a different file and does not say it dropped `my `. The other existing unusual name, `weird (draft) [v2].txt`, is not recognized at all and gets the generic `I don't know that...` reply. This breaks the target commit's goal: answers must be true to the named file and must not guess.

## Smallest change I would make

In `naroth/naroth_cli/repo_answers.py`, stop using only `_FILE_MENTION_RE` (which allows no spaces or punctuation) to find file mentions. First match the scanned file list against the question literally, longest path first, with path boundaries. Use those full matches and do not let a shorter existing name match inside a longer typed name. Use the same lookup in `is_repo_question(repo=...)` so `weird (draft) [v2].txt` routes to repository answers. Add one regression test with `my notes.txt` and `weird (draft) [v2].txt`. No task or planner code changes.
