# Round 100 check report

## Verdict: ONE MORE ROUND

The gate passes, the two verbatim leaks from last round are fixed, the file-topic memory and routing/doctest gaps are fixed, and exactly the claimed files changed. But five fresh probes still break the pronoun-memory clearing claim:

- `/level Simple -> MAX -> Simple` then `Where is it called?` answers the caller remembered at Simple before the level changes (`call_one.py line 5 in call_one calls ember (direct call)`).
- Same level out-and-back with a newer same-name answer gives `Which one do you mean: ember in two.py at line 1; ember in one.py at line 1?` even though the old `one.py` turn is from before `/level MAX`.
- `/repo <same repo path>` then `Where is it called?` answers `calc.py line 6 in calc_user calls ember (direct call)`.
- `/repo <same repo path>` then a newer same-name `other.py` answer then the pronoun gives `Which one do you mean: ember in other.py at line 1; ember in calc.py at line 1?`.
- `/repo P -> P3 -> P` then `Where is it called?` answers `helpers.py line 5 in first_user calls ember (direct call)` from the pre-change turn.

Cause: `_turn_scope_matches` compares stored `level`/`repo` strings with the current strings. When scope returns to an earlier value, the old turn matches again. The reset is a stamp comparison, not a clearing event. All named callers in these failed probes exist and are real direct calls in the repo; no attack named a caller that does not exist. Three failed probes name a stale real caller; two give a stale choice list.

New tests: 7/7 pass on `392c1e5b`; on `1c64efd` 6/7 fail and 1/7 passes (`test_round100_old_path_question_unchanged`, the old-path regression guard that passes on both heads). So the claim that all 7 fail on the old head is not exact; the functional tests behave as expected.

## Scope and exact heads

- Branch `work/laptop-coding-cli`, fetched and confirmed at `392c1e5b57b62da18eedd8ca432e52113e33901c`, parent `1c64efd22d09567d406cbcfe2d991a13e36972be`.
- Worktrees: `/tmp/naroth-cli-head-r100-24405f95` (new head), `/tmp/naroth-cli-old-r100-24405f95` (old head). Both clean before and after.
- Own branch `work/accuracy-auditor` only. No edit to `work/laptop-coding-cli`, no push to main, no merge of product branches, no deploy, no secrets.

## 1. Gate on exact head

Command:

```
cd /tmp/naroth-cli-head-r100-24405f95/naroth-cli && \
PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py \
  --expect-commit 392c1e5b57b62da18eedd8ca432e52113e33901c
```

Result: **OVERALL: PASS**, exit code 0, wrapper exit 0, **23 checks: 23 PASS, 0 FAIL**.

- `PASS full-cli-tests: 603 tests in 997.091s; limit 1800s`
- Writer claim: 712.110s. My suite run was **284.981s slower**; it passed the 1800s limit.
- Wall time: **2584s** (start epoch 1798087321, end epoch 1798089905). Writer claimed 2120s; my run was 464s longer.
- `PASS while-loop-probe-4: fixed=3 abstain=1 fail=0` matches the claim.
- `PASS real-repo-unchanged: HEAD 392c1e5b... (target 392c1e5b...), status and diff unchanged`.

Every check:

| # | Result | Check | Detail |
|---|--------|-------|--------|
| 1 | PASS | full-cli-tests | 603 tests in 997.091s; limit 1800s |
| 2 | PASS | self-test | NAROTH SELF-TEST PASSED |
| 3 | PASS | audit-55 | pass=0 fixed=55 error=0 |
| 4 | PASS | real-probe-36 | fixed=36 abstain=0 fail=0 |
| 5 | PASS | generalization-probe-30 | fixed=13 abstain=17 fail=0 |
| 6 | PASS | body-grammar-probe-3 | fixed=3 abstain=0 fail=0 |
| 7 | PASS | conditional-body-probe-3 | fixed=3 abstain=0 fail=0 |
| 8 | PASS | elif-chain-probe-3 | fixed=3 abstain=0 fail=0 |
| 9 | PASS | condition-boundary-probe-6 | fixed=3 abstain=3 fail=0 |
| 10 | PASS | for-loop-probe-4 | fixed=3 abstain=1 fail=0 |
| 11 | PASS | single-if-guard-probe-4 | fixed=3 abstain=1 fail=0 |
| 12 | PASS | while-loop-probe-4 | fixed=3 abstain=1 fail=0 |
| 13 | PASS | equality-neighbor-probe-5 | fixed=5 abstain=0 fail=0 |
| 14 | PASS | real-function-probe-4 | fixed=4 abstain=0 fail=0 |
| 15 | PASS | real-function-families-probe-11 | fixed=7 abstain=4 fail=0 |
| 16 | PASS | real-function-families-batch12-probe-8 | fixed=8 abstain=0 fail=0 |
| 17 | PASS | real-function-families-batch13-probe-6 | fixed=1 abstain=5 fail=0 |
| 18 | PASS | real-function-families-batch14-probe-5 | fixed=5 abstain=0 fail=0 |
| 19 | PASS | real-function-families-batch15-probe-6 | fixed=6 abstain=0 fail=0 |
| 20 | PASS | real-function-families-batch16-probe-6 | fixed=6 abstain=0 fail=0 |
| 21 | PASS | real-function-families-batch17-probe-6 | fixed=6 abstain=0 fail=0 |
| 22 | PASS | plain-ansi | plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True |
| 23 | PASS | real-repo-unchanged | HEAD 392c1e5b..., status and diff unchanged |

## 2. Required rechecks (all PASS)

Attacks summary: **26 checks: 21 PASS, 5 FAIL, 0 LIMIT**. All 5 failures are the new scope-return probes in section 3. Full raw replies: `round100_attacks.json`.

- **Leak 1 verbatim PASS.** `What does ember return in one.py?` -> `/level MAX` -> `What does ember return in two.py?` -> `Where is it called?` answers at MAX:
  `MAX INSPECTED THE REPO: CALL SITES FOR EMBER: CALL_TWO.PY LINE 5 IN CALL_TWO CALLS EMBER (DIRECT CALL).`
  No choice list, no `call_one`, no old file answer in the pronoun.
- **Leak 2 verbatim PASS.** Repo P `ember` in `calc.py` -> `/repo P3` -> `ember` in `other.py` -> pronoun answers:
  `Repo check: call sites for ember: call_other.py line 5 in call_other calls ember (direct call).`
  No choice list, no `first_user`, no old `calc.py` caller.
- **File topic `notes.txt` PASS.** `What is in notes.txt?` -> `Repo check: notes.txt has 1 lines. First line: ember returns 2`; `Where is it called?` -> `I don't know that from the repo or a real run, and I won't guess.` No `call sites for ember`, no `first_user`. A following named `frost` answer and pronoun answer `frost` only (`helpers.py line 9 in second_user calls frost (direct call)`). The notes answer also clears an older `ember` function topic.
- **File topic README heading PASS.** `Which headings are in README.md?` -> `Repo check: README.md line 1 heading: Project Guide; README.md line 3 heading: ember returns a value.`; pronoun -> honest refusal, no `call sites for ember`, no `first_user`; following named `frost` question and pronoun use `frost` only. README also clears an older `ember` function topic.
- **Doctest string-only PASS.** Multi-line `>>>` and `...` doctest in `use_doc.py`:
  `Repo check: call sites for eclipse: use_doc.py line 5 in guide uses eclipse inside a string (string-only use).`
  Last round's self-docstring shape:
  `Repo check: call sites for eclipse: docs.py line 2 in eclipse uses eclipse inside a string (string-only use).`
  No `zero callers`, no `direct call`.
- **Bare phrases PASS.** API `repo_answers.answer_question(repo, "callers of zephyr", "Simple")` and `"calls to zephyr"` both return:
  `Repo check: call sites for zephyr: names.py line 6 in use_zephyr calls zephyr (direct call).`
  Each equals its `?` form; `is_repo_question=True`, `classify_intent="repo_question"`. CLI chat gives that exact reply twice, with no refusal or clarification.

## 3. New attacks

PASS:
- **Text answer with function name inside a code fence:** `fenced_notes.txt` and `fenced_README.md` answers both refuse the next pronoun, name no caller, and clear the old topic. Asking `What does fenced_notes.txt say about ember?` (question names `ember` about fenced text) also refuses and sets no function topic.
- **Code answer naming two functions in one reply:** `What does ember return in calc.py?` -> `Repo check: ember in calc.py at line 5 returns frost(x) + 2.`; the pronoun uses the subject `ember` only:
  `Repo check: call sites for ember: calc.py line 10 in first_user calls ember (direct call).`
  The compound question `What do ember and frost return in calc.py?` returns a file summary listing four functions; the pronoun then asks `Which one do you mean: ember in calc.py at line 5; frost in calc.py at line 1?` and names no caller.
- **Pronoun chain of three turns:** after `ember`, three pronoun variants all answer `call sites for ember` with `first_user` only. After `ember` then `frost`, three pronoun turns all answer `call sites for frost` with its real callers `ember` and `second_user`, no `first_user`, no clarification.

FAIL (scope-return leaks; no nonexistent caller):
- **`/level` back and forth to the same level, no intervening chat:**
  `What does ember return in one.py?` -> `/level MAX` -> `/level Simple` -> `Where is it called?` returns
  `Repo check: call sites for ember: call_one.py line 5 in call_one calls ember (direct call).`
- **`/level` out and back with a newer same-name answer:**
  one.py at Simple -> `/level MAX` -> two.py at MAX -> `/level Simple` -> two.py at Simple -> pronoun returns
  `Which one do you mean: ember in two.py at line 1; ember in one.py at line 1?`
- **`/repo` to the same repo path, then pronoun directly:**
  ember in calc.py -> `/repo <same path>` -> `Where is it called?` returns
  `Repo check: call sites for ember: calc.py line 6 in calc_user calls ember (direct call).`
- **`/repo` same path, newer same-name answer, then pronoun:**
  calc.py -> `/repo <same path>` -> other.py -> pronoun returns
  `Which one do you mean: ember in other.py at line 1; ember in calc.py at line 1?`
- **`/repo` away and back to the first repo:**
  ember in calc.py in P -> `/repo P3` -> `/repo P` -> pronoun returns
  `Repo check: call sites for ember: helpers.py line 5 in first_user calls ember (direct call).`

Caller-existence check: all named callers (`call_one`, `call_two`, `call_other`, `calc_user`, `other_user`, `first_user`, `second_user`, `ember`) exist in their fixture repos and are real direct callers of the target. No new attack named a caller that does not exist. The failures are stale callers or stale choice lists after scope returns.

## 4. Node ceiling measurements

Measured with `ast.walk(ast.parse(...))` and checked with `project_structure.inventory`:

- **`chat.py` = 15,988 of 16,000 AST nodes**, 12 below the limit. Blob hash `d3beda262e29aff78e4fa566f88b10933a53b341` matches `1c64efd`; bytes 87,533. `project_structure` status `ok`.
- **`repo_answers.py` = 25,430 AST nodes**, **+60** from 25,370 at `1c64efd`; **9,430 over** the 16,000 limit; 135,710 bytes. `project_structure` returns `unsupported: AST node limit exceeded`.
- `symbol_graph.py` = 7,675 nodes (+106 from 7,569), 41,245 bytes; accepted.
- `test_naroth_cli.py` = **1,048,556 bytes**, 20 bytes below the 1 MiB limit.
- Files over 16,000 nodes: `test_naroth_cli.py` 165,543, `native_planner.py` 58,067, `repo_answers.py` 25,430, `selfdev.py` 16,749.
- A quick extra API probe of the old class-constructor edge now returns `Which function do you mean?` instead of answering `__init__`; that old limit did not reproduce.

## 5. New tests and changed files

New tests:
- On `392c1e5b`: **7/7 PASS** (all seven Round 100 tests).
- On `1c64efd`: **6/7 FAIL**, **1/7 PASS**:
  - FAIL: same-name level change (2 failures), same-name repo change (2), file answer topic (5), README answer topic (6), doctest (1), bare routing (6).
  - PASS: `test_round100_old_path_question_unchanged` (old-path regression guard; passes on both heads).
- Loader: **603 tests on `392c1e5b`**, **596 on `1c64efd`**; added exactly 7 Round 100 IDs, removed 0.
- MRO chain confirmed: `... -> R95Mixin -> R97Mixin -> R100Mixin -> R99Mixin -> R98Mixin -> R96Mixin`.
- New test file has exactly 7 test methods, no skip decorators, stdlib/local imports only.

Changed files (`round100_hygiene.py`, 16/16 PASS):
- Exactly **6 files** changed from `1c64efd` to `392c1e5b`:
  `collaboration/laptop-coding-cli.md` (M), `naroth/naroth_cli/repo_answers.py` (M), `naroth/naroth_cli/symbol_graph.py` (M), new `naroth/tests/cli_phase2_round100_tests.py` (A), `naroth/tests/cli_phase2_round97_tests.py` (M), `naroth/tests/test_naroth_cli.py` (M).
- Round 97 test diff is only `R99Mixin -> R100Mixin` import/base lines; `test_naroth_cli.py` diff is only `EXPECTED_CLI_TEST_COUNT` 596 -> 603, size unchanged 1,048,556 bytes.
- All other files under `naroth/tests` are byte-identical; R95 and earlier tests unchanged.
- `gap_discovery.py` SHA-256 `5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5` on both heads.
- `chat.py` unchanged from `1c64efd` (same blob hash).
- Round 100 doc paragraph has the claimed tokens and the loader pointer; the one `603` in the doc is the pre-existing `repo_answers.py` 603 lines text, unchanged from the parent.

## Remaining limits

- New FAIL: pronoun memory is not cleared permanently across `/level` or `/repo` commands; returning to the earlier scope revives old turns. `/repo` to the same path also keeps the old topic.
- `chat.py` is 12 AST nodes below the 16,000 limit; adding a reset assignment there needs care.
- `repo_answers.py` is over the 16,000 node limit at 25,430 (was 25,370); `project_structure` rejects it.
- `test_naroth_cli.py` is 20 bytes below the 1 MiB limit.
- No verified Docker test receipt; the gate suite is an in-band run; self-development results remain `passed_unverified`.
- Full-tree self-development used a throwaway copy; no full 603-test clean-repo selfdev run was done.
- TUI output was checked as rendered text only, no visual review; POSIX only, Windows paths not tested.
- Synthetic repos were used; no real external network or secret values were used.

## Evidence

- `gate_r100.log`, `gate_r100.json`, `round100_gate_summary.py` - exact-head gate run.
- `round100_attacks.py`, `round100_attacks.json` - 26 attack checks (21 PASS, 5 FAIL), raw CLI/API answers, node counts.
- `round100_new_tests.py`, `round100_new_tests.json` - 7 new tests on both heads, loader counts/IDs, MRO.
- `round100_hygiene.py`, `round100_hygiene.json` - exact changed files, test files, hashes, nodes, doc checks.

## Need from you

A Round 100 follow-up that clears the remembered topic on the `/level` and `/repo` commands themselves (for example set the existing topic-reset flag or an epoch on each command), not only by comparing current scope strings. Add tests for `/level Simple -> MAX -> Simple`, `/repo <same path>`, and `/repo P -> P3 -> P`, and confirm the fix keeps `chat.py` at or under 16,000 nodes (only 12 nodes of margin). Also correct the new-test claim: 6 of 7 fail on `1c64efd`; the old-path test passes on both heads.
