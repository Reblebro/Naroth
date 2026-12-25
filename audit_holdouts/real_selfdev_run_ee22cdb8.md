# Real self-development run at ee22cdb8 (2026-12-25)

Target: `work/laptop-coding-cli` at `ee22cdb813225f2d5ed9bba032f8f4f10f01a742`.
Read-only audit from detached worktree `.audit-worktrees/laptop-cli-ee22cdb8-real`.
No edit to the target branch or any worker branch.

Entry point used: the real CLI launcher
`.audit-worktrees/laptop-cli-ee22cdb8-real/bin/naroth`, run from inside the
target repo with the documented verified launch flags `--level MAX
--full-access` (no `--allow-tests`, no `--root`, no `--apply-patch`, no
`--task-file`, no direct import of Naroth modules for the CLI runs).
Stdin was the task line plus `/exit`. Each run got a fresh `HOME` in `/tmp`.
The full transcript and every command are saved under
`audit_holdouts/real_selfdev_ee22cdb8/evidence/`.

`self-check --fix` was not used because that path only targets Naroth's own
fixed `KNOWN_GAPS` list (`selfdev.py`) and has no target-repo argument. It
cannot run on a separate real repo. The repo-facing self-development path is
the CLI task path, which `selfdev.py` also calls through `core.run_task`. That
is the path exercised here.

## The repo

Small normal Python project `ledger`, kept at
`audit_holdouts/real_selfdev_ee22cdb8/repo` (base commit
`e4dde84e00a7bc8111eb2067b80b20b6ab3108be`), with a source snapshot in
`audit_holdouts/real_selfdev_ee22cdb8/repo_source/`:

- `ledger/cart.py`: `line_total`, `discounted_price`, `shipping_fee`,
  `receipt_lines`.
- `ledger/formatting.py`: `format_cents`, `parse_cents`.
- `tests/test_cart.py`, `tests/test_formatting.py`: real unittest tests.
- `.naroth.json`: test command `python3 -B -m unittest discover -s tests -q`.
- `README.md`: normal project description.

One real defect in `ledger/cart.py`:

```python
def discounted_price(price_cents, discount_percent):
    """Return the price in cents after a percentage discount."""
    return price_cents + (price_cents * discount_percent // 100)
```

The code adds a discount instead of subtracting it. The docstring states the
normal function purpose and does not name the gap or bug. This is not the
round 115 clip case.

The repo's own failing test:

```python
def test_discounted_price(self):
    self.assertEqual(discounted_price(2000, 10), 1800)
```

Plain Python baseline on the original repo, no Naroth code:

```
python3 -B -m unittest discover -s tests -v
...
FAIL: test_discounted_price ... AssertionError: 2200 != 1800
Ran 6 tests ... FAILED (failures=1)
```

Only this test fails. The other five tests pass.

## Runs

All runs used the same command shape from inside the target repo:

```
printf '<PROMPT>\n/exit\n' | HOME=/tmp/real-selfdev-home-<run> \
  PYTHONDONTWRITEBYTECODE=1 <cli>/bin/naroth --level MAX --full-access
```

| Run | Repo copy | Prompt | Failing test | CLI result | Changed files | Transcript |
| --- | --- | --- | --- | --- | --- | --- |
| run1 | original `repo/` | `Fix the failing tests in this repository.` | present | `planner_failed` / `NOT_PLANNED` | none | `evidence/run1_stdout.txt` |
| run2 | fresh copy | `Fix the failing tests in this repository.` | present | `planner_failed` / `NOT_PLANNED` | none | `evidence/run2_stdout.txt` |
| run3 | fresh copy | `Fix discounted_price so the failing test passes.` | present | `passed_unverified`; strategy `example-repair` | `ledger/cart.py` | `evidence/run3_named_stdout.txt` |
| run4 | fresh copy | `Fix discounted_price.` | withheld (method removed and committed) | `planner_failed` / `NOT_PLANNED` | none | `evidence/run4_no_failing_test_stdout.txt` |
| run5 | fresh copy | `Fix discounted_price so the failing test passes.` | present | blocked: `needs-config` (`.naroth.json` removed and committed) | none | `evidence/run5_no_config_stdout.txt` |
| run6 | fresh copy | `Fix discounted_price.` | present | `passed_unverified`; strategy `example-repair` | `ledger/cart.py` | `evidence/run6_function_only_stdout.txt` |

### Run 1 and run 2 (main run, same run twice on a fresh copy)

Both transcripts show the MAX planner line:

```
naroth planner round 1 unsupported tool=native_planner reason=could not match an
explicit function reference in the task to a top-level Python function in the
repository
```

Both end with status `NOT_PLANNED`, `changed files: (none)`, tests
`not_run -> not_run`, and the MAX line:

```
MAX CHANGED NO FILES. I COULD NOT MATCH THE TASK TO ONE FUNCTION IN THIS REPOSITORY. NAME THE FILE AND THE EXACT CHANGE, OR USE /HELP.
```

The chat process exits 0; the report records `status: planner_failed` and
`exit_code: 1`. The original checkouts stayed clean, and `changes.patch` is
empty in both runs. Both runs fixed nothing. Neither run reached the existing
failing test.

### Run 3 (function named, failing test present)

Plan: `native-naroth-planner, strategy=example-repair, 1 edit`.
Edit: `ledger/cart.py (+1/-1)`. Tests: `baseline failed -> after passed, not
verified (direct-unsandboxed)`. Report status: `passed_unverified`, exit code
0. The prompt named the function and said the failing test should pass; it
did not state the fix.

### Run 4 (function named, failing test withheld)

`test_discounted_price` was removed from `tests/test_cart.py` and committed
so all five remaining tests pass. Prompt: `Fix discounted_price.` Result:

```
native-naroth-planner, 0 edits, step cap=4, could not plan
NOT_PLANNED ... no gathered examples are available to verify operator intent ...
MAX CHANGED NO FILES. THE PLANNER COULD NOT MAKE A PLAN FOR THIS TASK.
```

No edit was made. The planner did not look for a defect on its own.

### Run 5 (no test command config)

`.naroth.json` was removed and committed. The chat started in `needs-config`
and the task was refused with `MAX NEEDS A USABLE .NAROTH.JSON TO RUN A TASK`.
No run directory was created and no edit was made.

### Run 6 (function named only, failing test present)

Prompt: `Fix discounted_price.` It produced the same plan and the same diff
as run 3 (`example-repair`, `passed_unverified`, baseline failed -> after
passed). So the prompt does not need the words "failing test"; it needs the
function name and the test file's assertion.

## Diff produced

Run 3 and run 6 produced the same diff
(`evidence/run3_named_changes.patch`, `evidence/run6_function_only_changes.patch`,
also `evidence/run3_named.diff` and `evidence/run6_function_only.diff`):

```diff
diff --git a/ledger/cart.py b/ledger/cart.py
index aee3971..d537814 100644
--- a/ledger/cart.py
+++ b/ledger/cart.py
@@ -13,7 +13,7 @@ def line_total(unit_price_cents, quantity):
 
 def discounted_price(price_cents, discount_percent):
     """Return the price in cents after a percentage discount."""
-    return price_cents + (price_cents * discount_percent // 100)
+    return price_cents - price_cents * discount_percent // 100
 
 
 def shipping_fee(subtotal_cents):
```

Runs 1, 2, 4, and 5 produced empty diffs. The diff above is the only code
change produced in this audit.

## Hand check (no Naroth code)

Fresh copy at `audit_holdouts/real_selfdev_ee22cdb8/runs/hand_check_run3/repo`.
The exact output is in `evidence/hand_check_run3.txt`.

- Applied the diff with plain `git apply --check` and `git apply`: clean.
- After the diff, `python3 -B -m unittest discover -s tests -v`:
  `Ran 6 tests ... OK`.
- The defect goes away for the tested call: `discounted_price(2000, 10)`
  changes from `2200` to `1800`.
- Second calls on inputs the test never used:
  - `discounted_price(5000, 25) -> 3750` (expected 3750)
  - `discounted_price(3333, 15) -> 2834` (expected 2834)
  - `discounted_price(999, 0) -> 999` (expected 999)
  - `discounted_price(100, 100) -> 0` (expected 0)
- The fix looks like ordinary code. It changes `+` to `-` and drops the
  parentheses around the discount term. Operator precedence makes it correct:
  `price - ((price * percent) // 100)`. A person would likely keep the
  parentheses, but there is no hardcoded table, test special case, or fixture
  text in the diff.

## Judgement

- **Did Naroth really find and fix a defect it was not told about?** No.
  The two main runs on a plain prompt (`Fix the failing tests in this
  repository.`), with the failing test present, both returned `NOT_PLANNED`
  and changed nothing. It fixed the defect only after the prompt named
  `discounted_price` (runs 3 and 6). The file name was not needed; the
  function name was.
- **Or did it only do what a fixture or a doc string told it to do?** It did
  not use the docstring or a fixture to find the bug. It used two outside
  facts: the function name in the prompt, and the literal assertion
  `discounted_price(2000, 10) == 1800` in the existing test file. The planner
  gathered that assertion as its example and chose the operator change that
  matched it. With the failing test withheld (run 4) it could not plan.
- **What did it need from outside?**
  - The test command in `.naroth.json`. Without it the task is blocked
    (`needs-config`, run 5).
  - The function name in the prompt. Without it the planner cannot match a
    target function (runs 1 and 2).
  - A literal expected value in a test assertion (or in the task). Without
    the failing test assertion it has no gathered examples and does not plan
    (run 4).
  - It did not need the file name: run 3/6 named only `discounted_price` and
    the scanner found `ledger/cart.py`.
  - It did not need the fix expression: the prompt never said subtract.
- **If the failing test was withheld, could it still find the defect?** No.
  Run 4 removed `test_discounted_price`, committed the change, kept the
  function name in the prompt, and the planner returned `NOT_PLANNED` with
  "no gathered examples are available to verify operator intent". It does
  not read test failures or search for inconsistent code on its own. In the
  main runs it does not even run the test suite: planning fails before the
  baseline test step.

## Limits

- One small repo, one defect type, six short runs. This is not a general
  benchmark of Naroth.
- Full access runs tests directly on the host. The CLI labels these runs
  `passed_unverified` by design, so this change cannot count as verified
  self-development under the CLI's own rules. Docker was not available and
  the Docker verified path was not tested.
- The chat process exited 0 for `NOT_PLANNED` and `needs-config`; the report
  and status show the failure. This is a CLI exit-code observation, not a
  pass.
- I ran the same two main runs with the same prompt. I did not try many other
  phrasings or other defects.

## What the CLI must change so a real run can be proven

1. **Add real defect discovery.** Today `native_planner._find_target` needs
   an explicit function name in the task, and the planner never inspects
   failing tests before planning. For an autonomous run, run the baseline
   test suite first, parse the failing test name, traceback, and assertion,
   map that to the function under test, and plan from that evidence. When the
   task does not name a function, the CLI should either do this or state that
   it cannot find defects by design. Do not claim it found a defect when the
   prompt supplied the function.
2. **Prove the base state and the oracle.** Record the base commit, the exact
   test command, the full prompt, and the base test files with hashes. Show
   that the failing test existed in the base commit and was not added or
   softened by the run. Record that the prompt did not name the function or
   the edit, or run a second blind prompt on a fresh copy.
3. **Require independent evidence for the fix.** The current repair fits one
   literal assertion from the visible test. Add a hidden or freshly generated
   input check that the target never sees (like the round 115 red-team fix),
   and require the fix to pass it. This separates real repair from fitting
   one example.
4. **Make the result verified and anchored.** Full-access host tests are
   only `passed_unverified`. A proven run needs the isolated Docker runner
   (or another outside-the-process verifier), a receipt that binds the base
   archive, the prompt, the full transcript, the diff, the test output, and
   the fresh-input result, and an anchor outside the receipt folder (signed
   CLI record or authenticated transcript hash). Without that, anyone can
   edit the stored transcript or example, as the round 115 red-team showed.
5. **Keep the honest failure path.** `NOT_PLANNED` and `needs-config` were
   reported plainly and left the checkout clean. Keep that behavior and make
   the exit code match the report instead of returning 0 from chat.

## Honest verdict (three lines)

Naroth did not find the defect on its own: both plain-prompt runs changed
nothing, and it fixed `discounted_price` only after the prompt named the
function.
It used the repo test's literal assertion as its oracle, not a docstring or
fixture; with the failing test withheld it returned `NOT_PLANNED`.
The one fix is real code and passes fresh inputs, but it is a single
example-backed edit labelled `passed_unverified`, so it does not prove a real
self-development run.
