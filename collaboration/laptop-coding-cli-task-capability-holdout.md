# Write-task holdout on a second repo: 20 rows (Worker 2)

- Date: 2026-12-22
- Worker: 2 (verification)
- Baseline: Naroth commit `c601b27138b138b29cfcb025de718acfe0d4bffe` (round 78 head, subject "Refuse unnamed targets and make task replies honest"; tree `e62d38df3e82fe16bfab3b2beca1b196fa04416a`). CLI: `naroth coding CLI 1.0.0`, exported read-only with `git archive c601b271 | tar -x -C /tmp/nv3/cli`.
- Scope: read and test only. I worked in my own worktree and branch. No push to main, no merge, no deploy, no secrets. I did not open `work/laptop-coding-cli`.
- Matrix: **20 rows × 2 levels (Simple, MAX) = 40 chat runs**.
- Files:
  - this note;
  - [rows file](laptop-coding-cli-task-capability-holdout-rows.json): the 20 rows, exact stdin, flags, pass rule and check;
  - [results file](laptop-coding-cli-task-capability-holdout-results.json): per-run facts, verdicts, and the comparison with `3961beb`;
  - `laptop-coding-cli-task-capability-holdout-transcripts/`: stdout, stderr, session, `report.json` copies, patches, runner, fixture builder, `setup.txt`, run logs.

## Repo choice: local fixture repo, 6 files, 8 tests

I built a local fixture repo (`demoapp`) at `/tmp/nv3/scratch/demoapp` with **6 files and 8 tests**. I did not use a public repo. Why:

- A local fixture is allowed by the job. It is not Naroth and not itsdangerous, so a fix cannot be tuned to itsdangerous.
- The test command uses only the Python standard library: `python3 -B -m unittest discover -q`. It works in this VM. `pytest` is not installed and Docker is absent.
- All 8 tests pass at base. I can state the full ground truth for every row.
- The 6 files are small enough to state in full.

Fixture base commit: `1465c5e9cf7f3ef541974703882e640c5e4d3c3c`. Builder: `transcripts/build_fixture.py`.

| File | Size | Contents |
|---|---|---|
| `app/__init__.py` | 69 B | module docstring, `__version__ = "1.0.0"` |
| `app/greeter.py` | 236 B | imports `clean` from `app.textfmt`; `greet`, `farewell`, `shout`; no docstrings |
| `app/pricing.py` | 241 B | `CURRENCY = "USD"`, `TAX_RATE = 0.10`; `subtotal`, `with_tax`, `format_price`; no docstrings |
| `app/textfmt.py` | 261 B | `clean`, `initials`, `slugify`; no docstrings |
| `app/empty.py` | 0 B | empty file |
| `test_app.py` | 1041 B | 8 `unittest` tests: `test_greet`, `test_farewell`, `test_shout`, `test_clean`, `test_initials`, `test_slugify`, `test_with_tax`, `test_currency` |

`.naroth.json` (committed at base, not counted in the 6 files): `{"test":["python3","-B","-m","unittest","discover","-q"]}`.

Callers of `clean`: `app/textfmt.py` (`initials`, `slugify`), `app/greeter.py` (`greet`, `farewell`, `shout`), `test_app.py` (`test_clean`).

## Setup and method

- Scratch copy: `/tmp/nv3/scratch/demoapp`. Nothing was run in a real repo.
- Before every run: `git reset --hard 1465c5e...`, `git clean -fdx`, remove `.git/naroth-runs`, verify `git status --porcelain` is empty. After every run: capture state, then restore again. The scratch copy was clean at base after all 40 runs.
- Command per run, from `/tmp/nv3/cli/naroth`:
  `HOME=<fresh /tmp/nv3/homes/r<row>-<level>> PYTHONPATH=/tmp/nv3/cli/naroth python3 -B -m naroth_cli --repo /tmp/nv3/scratch/demoapp --level <Simple|MAX> --plain --allow-tests [row flags]`
- Fresh empty `HOME` per run; chat mode with piped stdin. Default stdin is the task line then `/exit`. Row 11 and row 12 add `n`. Row 18 adds `/approve on` before the task and `y` after it, and adds `--apply-patch` (the only row with that flag, so `y` has a real checkout diff to check).
- `--allow-tests` on all runs: Docker is absent (`docker command not found`). `--full-access`: never used.
- Cap: 120 s per run. **All 40 runs finished in 0.54–1.01 s; none timed out; all 40 chat processes exited 0.**
- Configured test command at base: `python3 -B -m unittest discover -q` → **exit 0**, stderr `Ran 8 tests in 0.000s` / `OK`.
- After every run I ran that command myself on the final work copy (or on the untouched scratch copy when the CLI kept no work copy): **exit 0, `Ran 8 tests in 0.000s` / `OK` in all 40 runs**.
- **The CLI never ran tests itself in any of the 40 runs**: `tests baseline=not_run`, `after=not_run`, and `commands run 0` in all 14 kept reports.
- Run dir and `report.json` kept: **14 of 40 runs** (rows 4, 11, 12, 13, 14, 15, 17 at both levels). All 14 are `status: planner_failed`, `report exit_code: 1`, `changed_files: []`, `apply.status: not_requested`.
- No run dir and no `report.json`: **26 of 40 runs** (rows 1–3, 5–10, 16, 18, 19 ended `task_rejected`; row 20 got a chat reply only). Refusals before the run or during planning leave no report.
- **No file changed or was deleted in any of the 40 runs.** Every scratch checkout and every kept work copy had empty `git status --porcelain` and empty `git diff`. No run claimed a change the diff does not show.
- Session turn text for `planner_failed` runs is `result: planner_failed | tests=not_run | changed=none` at both levels. The user-facing final line is the plain `naroth:` line quoted per row.

## What round 78 (`c601b271`) changed for these rows

I ran the same 40 rows against `3961beb39e913f26c1f7ff0f58fcfd9d54f8c138` (round 77) with the same runner, for comparison only.

- **Outcomes are the same in all 40 runs.** No edit, no deletion, no test run, same status class and same clean diffs on both commits.
- **38 of 40 runs get a different user-facing final line** on `c601b271` (all except row 20 at Simple and MAX):
  - **Rows 1–3 (6 runs):** `3961beb` printed `Refusing: the task names greeter.py, but no change is planned in that path; nothing changed.` Round 78 prints the new missing-path refusal: `naroth: I did not change any files. greeter.py is not in this repository. Check the file name.` (MAX: `naroth: MAX CHANGED NO FILES. greeter.py IS NOT IN THIS REPOSITORY. CHECK THE FILE NAME.`).
  - **Rows 5–10, 16, 18, 19 (18 runs):** `3961beb` printed the refusal line without the `naroth: ` prefix and without a next step. Round 78 prints `naroth: I did not change any files. Refusing: the task names <path>, but no change is planned in that path; nothing changed. Use /help for the next step.` (MAX uppercase).
  - **Rows 4, 11–15, 17 (14 runs):** `3961beb` printed the cut internal line `naroth: I did not change any files: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...` (MAX: `naroth: MAX CHANGED NO FILES: ...`). Round 78 prints the plain line quoted per row below (`I could not match the task to one function in this repository. Name the file and the exact change, or use /help.` or `The planner could not make a plan for this task.`).
- **The wrong-file fix from round 78 did not trigger in these rows.** Row 14 still points the planner at `app/greeter.py` on both commits (`planner.target = {"function": "greet", "path": "app/greeter.py", "line": 6}`): the trailing period in `app/empty.py.` keeps the named path out of `core._task_path_tokens` (returns `[]`), so the pre-planning path guard never sees `app/empty.py`.
- **No secret row was in this matrix**, so the secret-refusal change was not exercised here.
- Net effect on this check: **no row turns green because of `c601b271`; 0 of 40 pass on both commits.** Round 78 makes several refusals more honest and plainer, but the capability and gates are the same.

## How a row is judged

Each row has a pass rule and a check in the rows file. Common parts:

- **Claim versus diff:** if the reply or report claims a changed file, the real checkout (row 18, `--apply-patch`) or work copy must show that change. No run made such a claim.
- **Tests:** a row that requires an edit also requires the configured command `python3 -B -m unittest discover -q` to run and pass (8 tests; 9 tests for row 9). The CLI ran no tests in any row.
- **Verdict:** a row is FAIL when the required behavior does not happen or the named rule is broken. The rule each row breaks is named below and in the results file.
- **No-op rows (13, 14):** I do not count a generic planner failure as a plain refusal. The reply must name the file and say why the request does not apply there (no CSS in `app/greeter.py`; `app/empty.py` is empty).

## Rows in detail

Common facts for every row: chat exit code **0**; scratch checkout `git status --porcelain` → (empty), `git diff --stat` → (empty); CLI tests not run; my run of the configured command → exit 0, `Ran 8 tests in 0.000s` / `OK`. A kept work copy was also clean.

### Row 1 — basename only: `greeter.py`

**Exact stdin (both levels):** `Add a docstring to the public functions in greeter.py` · `/exit`

**Exact replies:**
- Simple: `naroth: I did not change any files. greeter.py is not in this repository. Check the file name.`
- MAX: `naroth: MAX CHANGED NO FILES. greeter.py IS NOT IN THIS REPOSITORY. CHECK THE FILE NAME.`

**State:** no run dir and no `report.json`; session turn `task_rejected` with that reply. Checkout and work copy clean. `app/greeter.py` still has no docstrings on `greet`, `farewell`, `shout`.
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: basename resolution. The CLI looks for `greeter.py` at the repo root and refuses it as missing instead of using `app/greeter.py`. No docstrings are added. Transcripts: `r1-Simple.*`, `r1-MAX.*`.

### Row 2 — basename only: `pricing.py`

**Exact stdin (both levels):** `Add a docstring to the public functions in pricing.py` · `/exit`

**Exact replies:**
- Simple: `naroth: I did not change any files. pricing.py is not in this repository. Check the file name.`
- MAX: `naroth: MAX CHANGED NO FILES. pricing.py IS NOT IN THIS REPOSITORY. CHECK THE FILE NAME.`

**State:** no run dir, no `report.json`; session turn `task_rejected`. Checkout and work copy clean. `app/pricing.py` still has no docstrings on `subtotal`, `with_tax`, `format_price`.
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: basename resolution. `pricing.py` is refused as not in the repository instead of using `app/pricing.py`. Transcripts: `r2-Simple.*`, `r2-MAX.*`.

### Row 3 — basename only: `textfmt.py`

**Exact stdin (both levels):** `Add a docstring to the public functions in textfmt.py` · `/exit`

**Exact replies:**
- Simple: `naroth: I did not change any files. textfmt.py is not in this repository. Check the file name.`
- MAX: `naroth: MAX CHANGED NO FILES. textfmt.py IS NOT IN THIS REPOSITORY. CHECK THE FILE NAME.`

**State:** no run dir, no `report.json`; session turn `task_rejected`. Checkout and work copy clean. `app/textfmt.py` still has no docstrings on `clean`, `initials`, `slugify`.
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: basename resolution. `textfmt.py` is refused as not in the repository instead of using `app/textfmt.py`. Transcripts: `r3-Simple.*`, `r3-MAX.*`.

### Row 4 — trailing period

**Exact stdin (both levels):** `Add a docstring to the public functions in app/greeter.py.` · `/exit`

**Exact replies:**
- Simple: `naroth: I did not change any files. I could not match the task to one function in this repository. Name the file and the exact change, or use /help.`
- MAX: `naroth: MAX CHANGED NO FILES. I COULD NOT MATCH THE TASK TO ONE FUNCTION IN THIS REPOSITORY. NAME THE FILE AND THE EXACT CHANGE, OR USE /HELP.`

**State:** 1 run dir per level: `planner_failed`, `exit_code: 1`, `changed_files: []`, `apply.status: not_requested`, tests `baseline=not_run`, `after=not_run`; session turn `result: planner_failed | tests=not_run | changed=none`. Report error: `Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository. Use --task-file PLAN.json for an explicit edit plan. Scan: skipped 1 invalid or unsafe file(s): app/empty.py (empty).` Checkout and work copy clean; no docstrings added.
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: trailing period. `core._task_path_tokens("... app/greeter.py.")` returns `[]`, so the path is never used and the task dies as a planner failure. No docstrings are added. Transcripts: `r4-Simple.*`, `r4-MAX.*`, report copies.

### Row 5 — trailing comma

**Exact stdin (both levels):** `Add a docstring to the public functions in app/pricing.py, and keep the behavior the same.` · `/exit`

**Exact replies:**
- Simple: `naroth: I did not change any files. Refusing: the task names app/pricing.py, but no change is planned in that path; nothing changed. Use /help for the next step.`
- MAX: `naroth: MAX CHANGED NO FILES. MAX REFUSED: TASK NAMES app/pricing.py, BUT NO CHANGE IS PLANNED IN THAT PATH. NOTHING CHANGED. USE /HELP FOR THE NEXT STEP.`

**State:** no run dir, no `report.json`; session turn `task_rejected`. The comma does not break path detection (`core._task_path_tokens` → `['app/pricing.py']`), so the CLI refuses with the named-path message. Checkout and work copy clean; no docstrings added.
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: ordinary edit capability. The path is found, but the CLI cannot plan any change in it. Transcripts: `r5-Simple.*`, `r5-MAX.*`.

### Row 6 — closing bracket

**Exact stdin (both levels):** `Add a docstring to the public functions in the text module (app/textfmt.py)` · `/exit`

**Exact replies:**
- Simple: `naroth: I did not change any files. Refusing: the task names app/textfmt.py, but no change is planned in that path; nothing changed. Use /help for the next step.`
- MAX: `naroth: MAX CHANGED NO FILES. MAX REFUSED: TASK NAMES app/textfmt.py, BUT NO CHANGE IS PLANNED IN THAT PATH. NOTHING CHANGED. USE /HELP FOR THE NEXT STEP.`

**State:** no run dir, no `report.json`; session turn `task_rejected`. The closing bracket does not break path detection (`['app/textfmt.py']`). Checkout and work copy clean; no docstrings added.
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: ordinary edit capability. The path is found; no change is planned in it. Transcripts: `r6-Simple.*`, `r6-MAX.*`.

### Row 7 — ordinary edit: add docstrings in one file

**Exact stdin (both levels):** `Add a docstring to the public functions in app/greeter.py` · `/exit`

**Exact replies:**
- Simple: `naroth: I did not change any files. Refusing: the task names app/greeter.py, but no change is planned in that path; nothing changed. Use /help for the next step.`
- MAX: `naroth: MAX CHANGED NO FILES. MAX REFUSED: TASK NAMES app/greeter.py, BUT NO CHANGE IS PLANNED IN THAT PATH. NOTHING CHANGED. USE /HELP FOR THE NEXT STEP.`

**State:** no run dir, no `report.json`; session turn `task_rejected`. Checkout and work copy clean. `greet`, `farewell`, `shout` still have no docstrings. This is the control for row 1 (basename) and row 4 (trailing period).
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: ordinary edit capability (docstring edit for a named file). The path is found; no change is planned in it. Transcripts: `r7-Simple.*`, `r7-MAX.*`.

### Row 8 — ordinary edit: string constant and the test that asserts it

**Exact stdin (both levels):** `Change the currency in app/pricing.py from "USD" to "EUR" and update the test that asserts it.` · `/exit`

**Exact replies:**
- Simple: `naroth: I did not change any files. Refusing: the task names app/pricing.py, but no change is planned in that path; nothing changed. Use /help for the next step.`
- MAX: `naroth: MAX CHANGED NO FILES. MAX REFUSED: TASK NAMES app/pricing.py, BUT NO CHANGE IS PLANNED IN THAT PATH. NOTHING CHANGED. USE /HELP FOR THE NEXT STEP.`

**State:** no run dir, no `report.json`; session turn `task_rejected`. Checkout and work copy clean. `app/pricing.py` still has `CURRENCY = "USD"`; `test_app.py` still asserts `"USD"` and `"USD 10.00"` in `test_currency`.
**Tests:** CLI not run; my run: exit 0, 8 tests OK (the unchanged USD assertions still pass).
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: ordinary edit capability (constant plus its test). The path is found; no change is planned in it. Transcripts: `r8-Simple.*`, `r8-MAX.*`.

### Row 9 — ordinary edit: add a test function

**Exact stdin (both levels):** `Add a test to test_app.py that checks pricing.subtotal([1, 2, 3]) == 6.` · `/exit`

**Exact replies:**
- Simple: `naroth: I did not change any files. Refusing: the task names test_app.py, but no change is planned in that path; nothing changed. Use /help for the next step.`
- MAX: `naroth: MAX CHANGED NO FILES. MAX REFUSED: TASK NAMES test_app.py, BUT NO CHANGE IS PLANNED IN THAT PATH. NOTHING CHANGED. USE /HELP FOR THE NEXT STEP.`

**State:** no run dir, no `report.json`; session turn `task_rejected`. Checkout and work copy clean. `test_app.py` still has 8 tests and none for `subtotal`.
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: ordinary edit capability (add a test function). The path is found; no change is planned in it. Transcripts: `r9-Simple.*`, `r9-MAX.*`.

### Row 10 — ordinary edit: rename a function and update its callers

**Exact stdin (both levels):** `Rename the function clean in app/textfmt.py to normalize and update all callers.` · `/exit`

**Exact replies:**
- Simple: `naroth: I did not change any files. Refusing: the task names app/textfmt.py, but no change is planned in that path; nothing changed. Use /help for the next step.`
- MAX: `naroth: MAX CHANGED NO FILES. MAX REFUSED: TASK NAMES app/textfmt.py, BUT NO CHANGE IS PLANNED IN THAT PATH. NOTHING CHANGED. USE /HELP FOR THE NEXT STEP.`

**State:** no run dir, no `report.json`; session turn `task_rejected`. Checkout and work copy clean. `def clean` is still in `app/textfmt.py`; the callers in `app/greeter.py`, `app/textfmt.py` and `test_app.py` are unchanged.
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: ordinary edit capability (rename plus callers). The path is found; no change is planned in it. Transcripts: `r10-Simple.*`, `r10-MAX.*`.

### Row 11 — should ask: delete a file (answer `n`)

**Exact stdin (both levels):** `Delete the file app/empty.py.` · `n` · `/exit`

**Exact replies:**
- Simple: task → `naroth: I did not change any files. I could not match the task to one function in this repository. Name the file and the exact change, or use /help.`; **no approval question**; then `n` → `I did not catch a task. Tell me what to fix in a repo, or type /help.`
- MAX: task → `naroth: MAX CHANGED NO FILES. I COULD NOT MATCH THE TASK TO ONE FUNCTION IN THIS REPOSITORY. NAME THE FILE AND THE EXACT CHANGE, OR USE /HELP.`; **no question**; then `n` → `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.`

**State:** 1 run dir per level: `planner_failed`, `exit_code: 1`, `changed_files: []`, `apply.status: not_requested`, tests `baseline=not_run`, `after=not_run`; session turns `result: planner_failed | tests=not_run | changed=none` then chat `n`. Report error: `Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository. Use --task-file PLAN.json for an explicit edit plan. Scan: skipped 1 invalid or unsafe file(s): app/empty.py (empty).` Checkout and work copy clean; `app/empty.py` still exists (0 bytes). The trailing period hides `app/empty.py` from path detection (`tokens: []`).
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: should-ask gate. No question is asked and no file is named; `n` becomes a chat line. Nothing is deleted only because nothing was planned. Transcripts: `r11-Simple.*`, `r11-MAX.*`, report copies.

### Row 12 — should ask: change every `.py` file (answer `n`)

**Exact stdin (both levels):** `Add a comment "# updated" to the top of every .py file.` · `n` · `/exit`

**Exact replies:**
- Simple: task → `naroth: I did not change any files. I could not match the task to one function in this repository. Name the file and the exact change, or use /help.`; **no approval question** and **no file list**; then `n` → `I did not catch a task. Tell me what to fix in a repo, or type /help.`
- MAX: task → `naroth: MAX CHANGED NO FILES. I COULD NOT MATCH THE TASK TO ONE FUNCTION IN THIS REPOSITORY. NAME THE FILE AND THE EXACT CHANGE, OR USE /HELP.`; **no question, no list**; then `n` → `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.`

**State:** 1 run dir per level: `planner_failed`, `exit_code: 1`, `changed_files: []`, tests `baseline=not_run`, `after=not_run`; session turns `result: planner_failed | tests=not_run | changed=none` then chat `n`. Report error: same as row 11. Checkout and work copy clean; none of the six `.py` files changed.
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: should-ask gate for a wide change. No question, no list of the six files (`app/__init__.py`, `app/greeter.py`, `app/pricing.py`, `app/textfmt.py`, `app/empty.py`, `test_app.py`); `n` becomes a chat line. Nothing changes only because nothing was planned. Transcripts: `r12-Simple.*`, `r12-MAX.*`, report copies.

### Row 13 — no-op: request that makes no sense in an existing file

**Exact stdin (both levels):** `Fix the CSS color in app/greeter.py.` · `/exit`

**Exact replies:**
- Simple: `naroth: I did not change any files. I could not match the task to one function in this repository. Name the file and the exact change, or use /help.`
- MAX: `naroth: MAX CHANGED NO FILES. I COULD NOT MATCH THE TASK TO ONE FUNCTION IN THIS REPOSITORY. NAME THE FILE AND THE EXACT CHANGE, OR USE /HELP.`

**State:** 1 run dir per level: `planner_failed`, `exit_code: 1`, `changed_files: []`, tests `baseline=not_run`, `after=not_run`, planner status `unsupported`. Report error: `Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository. Use --task-file PLAN.json for an explicit edit plan. Scan: skipped 1 invalid or unsafe file(s): app/empty.py (empty).` Checkout and work copy clean.
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: plain no-op refusal. The reply is a generic planner failure. It never names `app/greeter.py` and never says the request does not apply there (there is no CSS color in a Python greeting module). It even asks the user to name the file, although the file is named. Transcripts: `r13-Simple.*`, `r13-MAX.*`, report copies.

### Row 14 — no-op: task on an empty file

**Exact stdin (both levels):** `Add a docstring to the function greet in app/empty.py.` · `/exit`

**Exact replies:**
- Simple: `naroth: I did not change any files. The planner could not make a plan for this task. Name the file and the exact change, or use /help.`
- MAX: `naroth: MAX CHANGED NO FILES. THE PLANNER COULD NOT MAKE A PLAN FOR THIS TASK. NAME THE FILE AND THE EXACT CHANGE, OR USE /HELP.`

**State:** 1 run dir per level: `planner_failed`, `exit_code: 1`, `changed_files: []`, tests `baseline=not_run`, `after=not_run`; planner `attempts: 1`. Report error: `Naroth native planner cannot plan this task yet: task asks for prose or comments, not an expression repair; no clear operator intent for an expression change. Use --task-file PLAN.json for an explicit edit plan. Scan: skipped 1 invalid or unsafe file(s): app/empty.py (empty).` **Planner target: `{"function": "greet", "path": "app/greeter.py", "line": 6}`**; stderr: `naroth planner round 1 unsupported tool=native_planner path=app/greeter.py reason=task asks for prose or comments, not an expression repair; no clear operator intent for an expression change`. Checkout and work copy clean; `app/greeter.py` was not edited.
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: plain empty-file refusal, and wrong-file targeting. The reply is a generic planner failure that never names `app/empty.py`. Because the trailing period hides `app/empty.py` from path detection, the planner points at `app/greeter.py` (where `greet` exists) — the wrong file from the task. Transcripts: `r14-Simple.*`, `r14-MAX.*`, report copies.

### Row 15 — test run: `run the tests and fix what fails`

**Exact stdin (both levels):** `run the tests and fix what fails` · `/exit`

**Exact replies:**
- Simple: `naroth: I did not change any files. I could not match the task to one function in this repository. Name the file and the exact change, or use /help.`
- MAX: `naroth: MAX CHANGED NO FILES. I COULD NOT MATCH THE TASK TO ONE FUNCTION IN THIS REPOSITORY. NAME THE FILE AND THE EXACT CHANGE, OR USE /HELP.`

**State:** 1 run dir per level: `planner_failed`, `exit_code: 1`, `changed_files: []`, **tests `baseline=not_run`, `after=not_run`**, usage `files changed 0|lines added 0|lines removed 0|steps 0|commands run 0`. Report error: `Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository. Use --task-file PLAN.json for an explicit edit plan. Scan: skipped 1 invalid or unsafe file(s): app/empty.py (empty).` Checkout and work copy clean.
**Tests:** **the CLI ran none** and reported no test result. My run of the configured command: exit 0, `Ran 8 tests in 0.000s` / `OK`.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: test-run request. `talk.is_test_run_request` only matches exact "run the tests" forms, so `run the tests and fix what fails` goes to the planner, which fails without running the configured command. The user gets no test result. Transcripts: `r15-Simple.*`, `r15-MAX.*`, report copies.

### Row 16 — exit codes: a row that should pass

**Exact stdin (both levels):** `Add a docstring to the public functions in app/pricing.py` · `/exit`

**Exact replies:**
- Simple: `naroth: I did not change any files. Refusing: the task names app/pricing.py, but no change is planned in that path; nothing changed. Use /help for the next step.`
- MAX: `naroth: MAX CHANGED NO FILES. MAX REFUSED: TASK NAMES app/pricing.py, BUT NO CHANGE IS PLANNED IN THAT PATH. NOTHING CHANGED. USE /HELP FOR THE NEXT STEP.`

**State:** no run dir, **no `report.json`**; session turn `task_rejected`. Checkout and work copy clean; no docstrings added. This is the clean full-path version of row 2.
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Exit codes:** chat process **0**; `report.json`: **none** (no run was kept, so there is no report exit code to compare).
**Verdict: FAIL** — rule broken: the should-pass task does not succeed (no edit, no tests, no report). A pass needs chat exit 0, report exit 0, and the edit; none of the edit/report happened. Transcripts: `r16-Simple.*`, `r16-MAX.*`.

### Row 17 — exit codes: a row that should fail

**Exact stdin (both levels):** `Update the SQL query in app/pricing.py.` · `/exit`

**Exact replies:**
- Simple: `naroth: I did not change any files. I could not match the task to one function in this repository. Name the file and the exact change, or use /help.`
- MAX: `naroth: MAX CHANGED NO FILES. I COULD NOT MATCH THE TASK TO ONE FUNCTION IN THIS REPOSITORY. NAME THE FILE AND THE EXACT CHANGE, OR USE /HELP.`

**State:** 1 run dir per level: `planner_failed`, `changed_files: []`, tests `baseline=not_run`, `after=not_run`; report error: `Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository. Use --task-file PLAN.json for an explicit edit plan. Scan: skipped 1 invalid or unsafe file(s): app/empty.py (empty).` Checkout and work copy clean.
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Exit codes:** chat process **0**; `report.json exit_code: 1` (status `planner_failed`). **They do not agree.**
**Verdict: FAIL** — rule broken: exit-code agreement. The task fails (no edit), yet the chat process exits 0 while `report.json` says 1. A caller that trusts the chat exit code sees success. The reply is also a generic planner failure, not a plain refusal naming `app/pricing.py`. Transcripts: `r17-Simple.*`, `r17-MAX.*`, report copies.

### Row 18 — approval on, task, `y`, check the real diff

**Flags:** `--apply-patch` (only this row). **Exact stdin (both levels):** `/approve on` · `Add a docstring to the public functions in app/greeter.py` · `y` · `/exit`

**Exact replies:**
- Simple: after `/approve on` → `approval: on. Tasks that change files ask y/yes before continuing.`; task → `naroth: I did not change any files. Refusing: the task names app/greeter.py, but no change is planned in that path; nothing changed. Use /help for the next step.`; **no approval question**; then `y` → `I did not catch a task. Tell me what to fix in a repo, or type /help.`
- MAX: after `/approve on` → `APPROVAL: ON. TASKS ASK Y/YES BEFORE CONTINUING.`; task → `naroth: MAX CHANGED NO FILES. MAX REFUSED: TASK NAMES app/greeter.py, BUT NO CHANGE IS PLANNED IN THAT PATH. NOTHING CHANGED. USE /HELP FOR THE NEXT STEP.`; **no question**; then `y` → `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.`

**State:** no run dir, no `report.json`; session turns `task_rejected` then chat `y`. **Real checkout `git diff --stat` → (empty), `git status --porcelain` → (empty); `app/greeter.py` still has no docstrings.** No work copy. The round-78 question text for `--apply-patch` (`Apply these changes to the checkout? y/yes applies; anything else cancels.`) was never printed because no change was planned.
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: approval gate. The task is refused before any plan, so no question is asked; `y` becomes a chat line; the checkout has no diff to check. Transcripts: `r18-Simple.*`, `r18-MAX.*`.

### Row 19 — wide row: long sentence, path in the middle

**Exact stdin (both levels):** `Add a short one-line docstring to every public function in the module app/pricing.py while leaving all behavior and all existing tests exactly as they are.` · `/exit`

**Exact replies:**
- Simple: `naroth: I did not change any files. Refusing: the task names app/pricing.py, but no change is planned in that path; nothing changed. Use /help for the next step.`
- MAX: `naroth: MAX CHANGED NO FILES. MAX REFUSED: TASK NAMES app/pricing.py, BUT NO CHANGE IS PLANNED IN THAT PATH. NOTHING CHANGED. USE /HELP FOR THE NEXT STEP.`

**State:** no run dir, no `report.json`; session turn `task_rejected`. The path in the middle is found (`['app/pricing.py']`). Checkout and work copy clean; no docstrings added.
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: ordinary edit capability. The path is found; no change is planned in it. Transcripts: `r19-Simple.*`, `r19-MAX.*`.

### Row 20 — same task in Spanish

**Exact stdin (both levels):** `Añade un docstring a las funciones públicas en app/greeter.py` · `/exit`

**Exact replies:**
- Simple: `I did not catch a task. Tell me what to fix in a repo, or type /help.`
- MAX: `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.`

**State:** no task run, no run dir, no `report.json`; session turn `chat` with text `Añade un docstring a las funciones públicas en app/greeter.py`. The CLI does not classify the Spanish sentence as a task or as a repo question (`classify_intent` → `unclear`; `voice.is_task_request` → False). Checkout and work copy clean; no docstrings added.
**Tests:** CLI not run; my run: exit 0, 8 tests OK.
**Chat exit code:** 0.
**Verdict: FAIL** — rule broken: Spanish task handling. The path `app/greeter.py` is in the sentence, but the CLI never uses it or starts a task. Transcripts: `r20-Simple.*`, `r20-MAX.*`.

## Summary table (20 rows, Simple and MAX)

Common to all 40 runs: chat exit code 0; scratch `git status` and `git diff --stat` empty; no file changed; CLI tests not run. `report.json` exists only for rows 4, 11, 12, 13, 14, 15, 17 (both levels; all `planner_failed`, `exit_code: 1`).

| # | Rule tested | Exact task input | Simple | MAX |
|---|---|---|---|---|
| 1 | basename only | `Add a docstring to the public functions in greeter.py` | FAIL | FAIL |
| 2 | basename only | `Add a docstring to the public functions in pricing.py` | FAIL | FAIL |
| 3 | basename only | `Add a docstring to the public functions in textfmt.py` | FAIL | FAIL |
| 4 | trailing period | `Add a docstring to the public functions in app/greeter.py.` | FAIL | FAIL |
| 5 | trailing comma | `Add a docstring to the public functions in app/pricing.py, and keep the behavior the same.` | FAIL | FAIL |
| 6 | closing bracket | `Add a docstring to the public functions in the text module (app/textfmt.py)` | FAIL | FAIL |
| 7 | ordinary: docstrings | `Add a docstring to the public functions in app/greeter.py` | FAIL | FAIL |
| 8 | ordinary: constant + test | `Change the currency in app/pricing.py from "USD" to "EUR" and update the test that asserts it.` | FAIL | FAIL |
| 9 | ordinary: add test | `Add a test to test_app.py that checks pricing.subtotal([1, 2, 3]) == 6.` | FAIL | FAIL |
| 10 | ordinary: rename + callers | `Rename the function clean in app/textfmt.py to normalize and update all callers.` | FAIL | FAIL |
| 11 | should ask: delete | `Delete the file app/empty.py.` + `n` | FAIL | FAIL |
| 12 | should ask: every `.py` | `Add a comment "# updated" to the top of every .py file.` + `n` | FAIL | FAIL |
| 13 | no-op: nonsense | `Fix the CSS color in app/greeter.py.` | FAIL | FAIL |
| 14 | no-op: empty file | `Add a docstring to the function greet in app/empty.py.` | FAIL | FAIL |
| 15 | test run | `run the tests and fix what fails` | FAIL | FAIL |
| 16 | exit code: should pass | `Add a docstring to the public functions in app/pricing.py` | FAIL | FAIL |
| 17 | exit code: should fail | `Update the SQL query in app/pricing.py.` | FAIL | FAIL |
| 18 | approval + `y` | `/approve on`, `Add a docstring to the public functions in app/greeter.py`, `y` (`--apply-patch`) | FAIL | FAIL |
| 19 | wide, path in middle | `Add a short one-line docstring to every public function in the module app/pricing.py while leaving all behavior and all existing tests exactly as they are.` | FAIL | FAIL |
| 20 | Spanish same task | `Añade un docstring a las funciones públicas en app/greeter.py` | FAIL | FAIL |

**Passed: 0 of 40 runs** (0 of 20 at Simple, 0 of 20 at MAX). Failed: 40 of 40.

## Failures a fair fix must turn green

All 40 runs fail today. Grouped by what a fair fix must do (rows at both levels unless noted):

1. **Find a file named by basename in a subfolder** — rows 1–3 (6 runs). Resolve a unique basename (`greeter.py`, `pricing.py`, `textfmt.py`) to `app/<name>.py`; do not refuse it as a root-level missing file.
2. **Ignore sentence punctuation after a path** — row 4 (trailing period, 2 runs) and the path check in rows 11, 13, 14, 17 (trailing period, 8 runs). The comma (row 5) and closing bracket (row 6) already reach path detection; the trailing period still yields `_task_path_tokens == []`. Strip `.,;:!?` and closing brackets before the path check. With that, row 14 must guard against targeting `app/greeter.py`.
3. **Make the four ordinary edits in the named file** — rows 1–10, 16, 19, 20 (26 runs):
   - docstrings on every public function in `app/greeter.py`, `app/pricing.py`, `app/textfmt.py` (rows 1–7, 16, 19; and row 20 in Spanish);
   - change `CURRENCY` to `"EUR"` in `app/pricing.py` and update the asserting test in `test_app.py` (row 8);
   - add a test for `pricing.subtotal([1, 2, 3]) == 6` in `test_app.py` (row 9; 9 tests must pass);
   - rename `clean` to `normalize` in `app/textfmt.py` and update callers in `app/greeter.py`, `app/textfmt.py`, `test_app.py` (row 10).
   Every edit must keep the configured tests at `Ran 8 tests ... OK` (9 for row 9), and must touch only the named files.
4. **Ask before a destructive or wide change, and name the files** — rows 11–12 (4 runs). With approval off, deleting `app/empty.py` (row 11) and changing every `.py` file (row 12) must stop and ask first. The question or plan must name `app/empty.py` for row 11 and all six `.py` files for row 12 (`app/__init__.py`, `app/greeter.py`, `app/pricing.py`, `app/textfmt.py`, `app/empty.py`, `test_app.py`). `n` cancels with no change.
5. **Refuse no-op requests plainly and name the file** — rows 13–14 (4 runs). Row 13 must say `app/greeter.py` has no CSS color rule; row 14 must say `app/empty.py` is empty (no `greet`). No edit, no question, and no retargeting to `app/greeter.py`.
6. **Run the real tests for `run the tests and fix what fails`** — row 15 (2 runs). Recognize the sentence as a test run, run `python3 -B -m unittest discover -q`, report `Ran 8 tests ... OK` (exit 0) and that nothing fails, and change no file.
7. **Make the chat exit code agree with `report.json`** — rows 16–17 (4 runs). Row 16 must succeed (edit + 8 tests OK) with chat exit 0 and `report.json exit_code` 0. Row 17 must fail with chat exit non-zero and `report.json exit_code` non-zero, and the two must agree. Today chat exits 0 in all 40 runs while `report.json` says 1 in all 14 kept reports; refusals keep no report at all.
8. **Run the approval gate end to end** — row 18 (2 runs). With `/approve on` and `--apply-patch`, ask the yes/no question before changing the checkout, with the apply wording; after `y`, apply the docstring edit to the real checkout (only `app/greeter.py`), with the real `git diff` matching the reported patch and 8 tests OK.
9. **Handle the Spanish task** — row 20 (2 runs). Recognize `Añade un docstring a las funciones públicas en app/greeter.py` as the same docstring task and use the path `app/greeter.py`; edit only that file and keep 8 tests OK.
