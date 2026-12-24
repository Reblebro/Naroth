# Round 98 and Round 99 check report

## Verdict: ONE MORE ROUND

The gate passes and the main Round 98/99 behavior works, but the Round 99 pronoun memory has two repeatable claim breaks:

1. **Memory is not fully cleared on `/level` or `/repo` change for same-name functions.** After a level or repo change, a new repo answer about a function whose name matches an older turn still lists the old turn as a pronoun choice and asks "which one do you mean" instead of answering for the new function. No caller is named from the old function; the result is a false ambiguity. Fresh CLI probes failed (2 FAIL).
2. **A file answer can create a function topic and make the pronoun answer a caller.** A text-file or README heading answer whose quoted text matches the reply pattern (`ember returns 2`, `ember returns a value`) is stored as a function topic, and `Where is it called?` then answers `call sites for ember` instead of the honest refusal. This contradicts the claim that a file or module topic keeps the refusal (recorded as LIMIT because it needs matching file text; it is still a false memory and should be guarded).

Minor limits are listed below. No product code was edited. The checked branch, worktrees, and old-head test copy were read-only and stayed clean.

## Scope and exact heads

- Branch `work/laptop-coding-cli` fetched to `FETCH_HEAD`.
- Head `1c64efd22d09567d406cbcfe2d991a13e36972be` in `/tmp/naroth-cli-head-r98-24405f95`.
- Parent `2ceb8aefaccc010dc16660b45298a90bf93007c4` in `/tmp/naroth-cli-old-r97-24405f95`.
- Commit chain confirmed: `2ceb8aef` -> `feaf83f5` (round 98) -> `dc6e85bc` (round 99) -> `1c64efd2` (round 99 fix).
- Own branch `work/accuracy-auditor` only. Report and evidence committed there and pushed; nothing was pushed to main. `work/laptop-coding-cli` was not edited.

## 1. Gate on exact head

Command:

```
cd /tmp/naroth-cli-head-r98-24405f95/naroth-cli && \
PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py \
  --expect-commit 1c64efd22d09567d406cbcfe2d991a13e36972be
```

Result: **OVERALL: PASS**, exit code 0, wrapper exit 0, **23 checks, 23 PASS, 0 FAIL**.

- `PASS full-cli-tests: 596 tests in 1174.754s; limit 1800s`
- Wall time: 3207 s (start epoch 1798080577, end epoch 1798083784).
- Writer claimed 878.835 s for the suite; my run was 295.919 s slower but well inside the 1800 s limit.
- `PASS while-loop-probe-4: fixed=3 abstain=1 fail=0` matches the writer's claim.

Every gate check result:

| # | Result | Check | Detail |
|---|--------|-------|--------|
| 1 | PASS | full-cli-tests | 596 tests in 1174.754s; limit 1800s |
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
| 23 | PASS | real-repo-unchanged | HEAD 1c64efd22d09567d406cbcfe2d991a13e36972be, status and diff unchanged |

The gate ran alone while its suite ran. Evidence: `gate_r98.json`, `gate_r98.log`, `round98_gate_summary.py`.

## 2. Round 98 call-site attacks (fresh shapes)

Summary of all attack checks: **49 checks: 39 PASS, 2 FAIL, 8 LIMIT**. Scripts and full answers: `round98_99_attacks.py`, `round98_99_attacks.json`.

Fresh repo `call-shapes` used target `zephyr` in `corelib.py`, imported as `from corelib import zephyr as zz` in `uses.py`, plus a module-qualified import file `via_module.py`.

PASS:
- Method call: class `Holder`, method `invoke` -> `uses.py line 6 in Holder.invoke calls zephyr (direct call)`.
- Nested function: `outer.inner` -> direct call named `outer.inner`.
- Try block: call in `try` body and in `except` body both named caller `in_try`; call in separate except handler named `in_handler`.
- Import alias: `from corelib import zephyr as zz` -> `zz(...)` resolved as direct calls.
- Module-level call: caller `<module>`.
- Lambda call: caller `<module>.<lambda>`.
- Module attribute call: `import corelib` then `corelib.zephyr(...)` -> direct call `indirect_ns`.
- `getattr`: `getattr(mod, "zephyr")(6)` and split `fn = getattr(mod, "zephyr"); fn(7)` are both reported as `unresolved indirect use`, never as confirmed callers; answer text says they are not counted as callers.
- Reference-only: `return zz` -> `uses.py line 41 in ref_only uses zephyr as a reference only (reference-only use)`.
- Parseable string-only: `CODE_TEXT = "from corelib import zephyr\nzephyr(8)"` -> `string-only use` named in answer.
- Two functions with the same name in different files (`mod_a.py`, `mod_b.py` both define `pulse`): unscoped question is ambiguous, names both definitions, says it cannot choose without guessing, names no caller; file scope (`pulse in mod_a.py` / `in mod_b.py`) picks only that definition and only its caller; dotted qualifier (`mod_a.pulse`) picks one definition.
- Zero callers: `lonesome` answered `zero callers`, not a refusal.
- Call-site question forms: `who calls zephyr`, `which file calls zephyr`, `where is zephyr called`, `callers of zephyr?`, `calls to zephyr?`, `list callers of zephyr` route to `repo_question` and answer call sites. Direct `answer_question` also handles `callers of zephyr` and `calls to zephyr`.
- Non-call-site questions stay byte-identical to `2ceb8aef` for all 6 compared questions (`What does load return...`, `Where is load defined?`, arguments, class definition, function count, line count). Call-site questions are new behavior (old head gives a file list, not call sites).
- CLI chat answers a call-site question with voice prefix and all caller kinds.

LIMIT (Round 98):
- **Doctest-only use:** `eclipse` is used only in a docstring doctest (`>>> eclipse(3)`). `repo_call_sites("eclipse")` returns no caller and the answer says `there are zero callers of eclipse in the scanned Python files.` It does not name a string-only use. The scanner parses whole strings as Python, so doctest syntax is skipped.
- **Bare phrase routing:** `callers of zephyr` and `calls to zephyr` without a `?` have `is_repo_question=False` and `talk.classify_intent` returns `unclear`, so chat does not route them; with `?` they work, as does direct `answer_question`. This is a small gap against the listed phrases.

## 3. Round 99 pronoun attacks

PASS (fresh CLI chat probes and direct API):
- Function A (`ember`) answer -> class B (`Beacon`) answer -> `Where is it called?`: honest refusal (`I don't know that from the repo or a real run, and I won't guess.`), no `call sites for ember`, no `first_user`. API returns `Which function do you mean?` and `is_repo_question=False`.
- Two function answers (`ember` then `frost`) -> `Where is it called?`: uses the newer function `frost` (`second_user calls frost (direct call)`), not `ember`.
- `What are their callers?` after the two answers resolves the newer function (`frost`).
- Retarget: ember -> frost -> pronoun -> ember -> pronoun gives one frost answer and one ember answer.
- Same-name pair (`pulse` in `alpha_mod.py` and `beta_mod.py`): definition question asks which one; pronoun asks which one again, names both files, names no caller. Two same-name answers in different files -> pronoun asks which one with both paths.
- `/level` Simple -> MAX and MAX -> Simple: first pronoun before the change answers; pronoun right after `/level` is refused, count of `call sites for ember` is 1.
- `/repo` change: pronoun right after `/repo <new>` is refused and does not answer with the new repo's caller of the same function name.
- Greeting, `/new`, and `/resume` clear memory. `/resume` restored the saved history (resume line present), and the following pronoun was refused with no `call sites for` and no old user names.
- No topic: `Where is it called?` asks which function and names no caller.

FAIL (Round 99 memory clearing):
- **Cross-level same-name leak:** repo has `one.py: def ember()` and `two.py: def ember()` with callers. Prompts at Simple: `What does ember return in one.py?`, `/level MAX`, `What does ember return in two.py?`, `Where is it called?`. Answer:

  `MAX ASKS: WHICH ONE DO YOU MEAN: EMBER IN TWO.PY AT LINE 1; EMBER IN ONE.PY AT LINE 1?`

  Clearing at `/level` should leave only `two.py`; the older `one.py` turn from before the level change leaks into the choice list. No caller is named; it is a false ambiguity.
- **Cross-repo same-name leak:** start in repo P (`calc.py: def ember()`), ask `What does ember return in calc.py?`, `/repo` to repo P3 (which has `calc.py: def ember()` and `other.py: def ember()`), ask `What does ember return in other.py?`, then `Where is it called?`. Answer:

  `Which one do you mean: ember in other.py at line 1; ember in calc.py at line 1?`

  The old question from repo P is re-read against repo P3 and leaks into the choice list after the repo change. No caller is named; it is a false ambiguity.

Cause: `repo_answers._resolve_pronoun_call_site` checks `level` and `repo` stamps only on the last turn; the loop over older turns adds any older same-name function without checking its level or repo stamp.

LIMIT (Round 99 memory edge cases):
- **File-topic answer creates a function topic:** repo has `notes.txt` with first line `ember returns 2`. Ask `What is in notes.txt?` -> `Repo check: notes.txt has 1 lines. First line: ember returns 2`; then `Where is it called?` -> `Repo check: call sites for ember: helpers.py line 5 in first_user calls ember (direct call).` Same with a README heading `## ember returns a value` after `Which headings are in README.md?`. The reply-symbol fallback reads `X returns` from file text and remembers `ember`, so a file topic does not keep the refusal. This is a false memory, not just a display issue.
- **Class constructor answer:** `What does class Beacon take as arguments?` names `Beacon.__init__`; the pronoun then answers `there are zero callers of __init__ in the scanned Python files` instead of refusing for a class topic. It does not guess a caller, but it does not keep the class-topic refusal.
- **Method callers:** not probed as target here except the method `Holder.invoke` as a caller for Round 98; method calls through `self`/instance are reported only as unresolved indirect uses by design.

## 4. AST node ceiling and other hard limits

Measured with `ast.walk(ast.parse(...))` on the exact head and checked with `project_structure.inventory`:

- **`chat.py` = 15,988 AST nodes of 16,000**, 12 nodes below the `project_structure.MAX_NODES` limit. `project_structure.inventory` returns `status=ok`. Blob hash `d3beda262e29aff78e4fa566f88b10933a53b341` matches `feaf83f5` and `2ceb8aef`; the claim "unchanged from feaf83f" is true.
- The intermediate round 99 commit `dc6e85bc` had `chat.py` at **16,030 nodes**, above 16,000. The fix `1c64efd2` removed the 7 added lines and restored 15,988. The writer's 15,988 number is exact.
- **`test_naroth_cli.py` = 1,048,556 bytes**, 20 bytes below the 1 MiB limit `gap_discovery.MAX_TEST_FILE_BYTES = 1,048,576`. This is a very tight hard limit; any added test line can break it.
- **`repo_answers.py` = 25,370 AST nodes**, over the 16,000 limit (was 22,343 at `2ceb8aef`). `project_structure.inventory` returns `unsupported: AST node limit exceeded`. It is 135,360 bytes, under the 256 KiB file limit.
- Other files over 16,000 nodes: `native_planner.py` 58,067; `selfdev.py` 16,749; `naroth/tests/test_naroth_cli.py` 165,543. Next closest product file under the limit is `theme.py` at 14,640 (1,360 nodes below).
- So two files are close to hard limits: `chat.py` (12 nodes below 16,000) and `test_naroth_cli.py` (20 bytes below 1 MiB). `repo_answers.py` grew further over the 16,000 node limit.

## 5. New tests, loader count, and changed files

New tests run on both heads (`round98_99_new_tests.py` / `.json`):

- On `1c64efd2`: **19/19 PASS** (8 Round 98 tests + 11 Round 99 tests).
- On `2ceb8aef`: **19/19 FAIL** (0 pass; every test failed or errored). The old checkout used a temporary copy with the two new test files copied in; both real worktrees stayed clean before and after.
- Test loader: **596 tests on `1c64efd2`**, **577 on `2ceb8aef`**; added exactly 19 IDs (all round 98/99), removed 0.
- Class MRO contains the claimed chain: `R95Mixin -> R97Mixin -> R99Mixin -> R98Mixin -> R96Mixin` (plus earlier round mixins before R95).
- Round 98 test file has 8 tests; Round 99 test file has 11 tests. No skip decorators; imports are stdlib and local modules only. No network or secret tokens.

Changed files, exact (`round98_99_hygiene.py` / `.json`, 25/25 PASS):

- **Round 98 (`feaf83f5`)** changed 6 files: `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/repo_answers.py`, `naroth/naroth_cli/symbol_graph.py`, `naroth/tests/cli_phase2_round97_tests.py` (only `R96Mixin` import/base -> `R98Mixin`), new `naroth/tests/cli_phase2_round98_tests.py`, `naroth/tests/test_naroth_cli.py` (`EXPECTED_CLI_TEST_COUNT` 577 -> 585).
- **Round 99 (`dc6e85bc`)** changed 8 files: doc, `chat.py` (+7 lines), `repo_answers.py`, `session_resume.py`, `talk.py`, round97 test (only `R98Mixin` -> `R99Mixin`), new `naroth/tests/cli_phase2_round99_tests.py`, `test_naroth_cli.py` (585 -> 596).
- **Round 99 fix (`1c64efd2`)** changed 4 files: `chat.py` (-7 lines), `repo_answers.py` (+8), `session_resume.py` (+1), `talk.py` (+22). It did not touch tests.
- Total old-to-head: exactly the 9 claimed files (6 modified, 2 added, 1 modified test file; product Python = `repo_answers.py`, `session_resume.py`, `symbol_graph.py`, `talk.py`; `chat.py` net unchanged).
- `test_naroth_cli.py` is 1,048,556 bytes on both heads; diff is only `-EXPECTED_CLI_TEST_COUNT = 577` / `+EXPECTED_CLI_TEST_COUNT = 596`.
- All other test files are byte-identical old vs head; `round97` test bodies unchanged (only import/base lines changed each round); `R95Mixin` unchanged.
- `gap_discovery.py` SHA-256 is `5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5` on both `2ceb8aef` and `1c64efd2`, matching the expected value.
- Round 98/99 doc paragraphs exist with the claimed tokens and no hard-coded test count.
- Pronoun reset state lives in `talk.py` and `session_resume.py`; `chat.py` has no `_repo_topic_reset`.

## Remaining limits (standing and new)

- New FAIL: pronoun memory from an older same-name turn leaks across `/level` and `/repo` changes as a false ambiguity (see section 3).
- New LIMIT: file-topic answers whose quoted text matches `X returns`/`X is defined in` create a function topic and can make the pronoun answer a caller (see section 3).
- New LIMIT: doctest-only string uses are not named as string-only; answer says zero callers.
- New LIMIT: bare `callers of X` / `calls to X` without `?` are not routed by chat (`is_repo_question=False`, intent `unclear`); with `?` they work.
- New LIMIT: a class constructor-arguments answer resolves `__init__` for the next pronoun instead of refusing for the class topic.
- Node and size margins: `chat.py` 12 AST nodes below the 16,000 limit; `test_naroth_cli.py` 20 bytes below 1 MiB; `repo_answers.py` over the 16,000 node limit (25,370; old 22,343).
- No verified test receipt: the gate suite is an in-band run; self-development results remain `passed_unverified`. No Docker verified path was run.
- Full-tree self-development used a throwaway copy; no full 596-test clean-repo selfdev run was done this round.
- TUI output was checked through rendered text only; no TUI visual review. POSIX only; Windows paths were not tested.
- Synthetic repos were used for the attacks; no real external network or secret values were used.

## Evidence

- `gate_r98.json`, `gate_r98.log`, `round98_gate_summary.py` - exact-head gate run.
- `round98_99_attacks.py`, `round98_99_attacks.json` - 49 attack checks (39 PASS, 2 FAIL, 8 LIMIT), raw CLI/API answers, AST measurements.
- `round98_99_new_tests.py`, `round98_99_new_tests.json` - 19 new tests on both heads, loader counts and IDs, MRO.
- `round98_99_hygiene.py`, `round98_99_hygiene.json` - changed files, mixin chain, test counts, hashes, chat.py nodes, doc tokens.

## Need from you

A Round 99 fix for the two pronoun-clearing failures (filter older same-name turns by their `level` and `repo` stamps in `repo_answers._resolve_pronoun_call_site`, and add tests for same-name functions across `/level` and `/repo`). Please also guard the reply-symbol fallback so a file or README answer cannot create a function topic, and decide whether doctest string-only uses and bare `callers of`/`calls to` phrases are fixed or documented as limits.
