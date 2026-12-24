# Round 101 check report

## Verdict: SHIP IT

The two Round 100 stale pronoun leaks stay fixed. The two Round 100 routing gaps stay fixed. The five Round 100 scope-return leaks are closed on exact head `a33dec39`: `/level Simple -> MAX -> Simple`, `/repo <same path>` twice, and `/repo P -> P3 -> P` all clear the old call site, and old choice lists no longer return after a scope change. Stale pending choices are ignored for pronoun questions, and `/level` keeps pending choices for normal choice replies. The gate passes on the exact head, the corrected Round 100 test claim matches the tree, and `chat.py` is at 15,995 nodes while `repo_answers.py` is unchanged at 25,430.

## Scope and exact heads

- Branch `work/laptop-coding-cli`, fetched and confirmed at `a33dec3927a8c30896c397029fea4cc7c12b9838`.
- Parent `4cf5a84b25acb50e8d36b63e35a246d61ebba43c`; before that `392c1e5b57b62da18eedd8ca432e52113e33901c`.
- Worktrees: `/tmp/naroth-cli-head-r101-24405f95` (head), `/tmp/naroth-cli-old-r101-24405f95` (parent 4cf5a84), `/tmp/naroth-cli-head-r100-24405f95` (392c1e5), `/tmp/naroth-cli-old-r100-24405f95` (1c64efd). All clean before and after.
- Own branch `work/accuracy-auditor` only. No edit to `work/laptop-coding-cli`, no push to main, no merge of product branches, no deploy, no secrets.

## 1. Gate on exact head

Command:

```
cd /tmp/naroth-cli-head-r101-24405f95/naroth-cli && \
PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py \
  --expect-commit a33dec3927a8c30896c397029fea4cc7c12b9838
```

Result: **OVERALL: PASS**, exit code 0, wrapper exit 0, **23 checks: 23 PASS, 0 FAIL**.

- `PASS full-cli-tests: 606 tests in 1014.102s; limit 1800s`
- Writer claim: 718.593s with 606 tests. Test count matches; my suite run was **295.509s slower** than the writer's time. It passed the 1800s limit.
- Wall time: **2732s** (start epoch 1798095484, end epoch 1798098216).
- `PASS while-loop-probe-4: fixed=3 abstain=1 fail=0` matches the claim.
- `PASS real-repo-unchanged: HEAD a33dec39... (target a33dec39...), status and diff unchanged`.

Every check:

| # | Result | Check | Detail |
|---|--------|-------|--------|
| 1 | PASS | full-cli-tests | 606 tests in 1014.102s; limit 1800s |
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
| 23 | PASS | real-repo-unchanged | HEAD a33dec39..., status and diff unchanged |

## 2. Round 100 rechecks on exact head (all PASS)

Attacks summary: **37 checks: 37 PASS, 0 FAIL, 0 LIMIT**. Raw replies: `round101_attacks.json`.

- **Leak 1 verbatim PASS.** `What does ember return in one.py?` -> `/level MAX` -> `What does ember return in two.py?` -> `Where is it called?` answers at MAX:
  `MAX INSPECTED THE REPO: CALL SITES FOR EMBER: CALL_TWO.PY LINE 5 IN CALL_TWO CALLS EMBER (DIRECT CALL).`
  No choice list, no `call_one`.
- **Leak 2 verbatim PASS.** Repo P `ember` in `calc.py` -> `/repo P3` -> `ember` in `other.py` -> pronoun answers:
  `Repo check: call sites for ember: call_other.py line 5 in call_other calls ember (direct call).`
  No choice list, no `first_user`.
- **File topic notes.txt PASS.** Pronoun refuses with `I don't know that from the repo or a real run, and I won't guess.`; no `call sites for ember`; a following named `frost` answer and pronoun use `frost` only (`helpers.py line 9 in second_user calls frost (direct call)`). Notes also clears an older `ember` topic.
- **File topic README heading PASS.** Pronoun refuses; no `call sites for ember`; following `frost` answer and pronoun use `frost` only. README also clears an older `ember` topic.
- **Doctest string-only PASS.**
  `Repo check: call sites for eclipse: use_doc.py line 5 in guide uses eclipse inside a string (string-only use).`
  Self-doc shape:
  `Repo check: call sites for eclipse: docs.py line 2 in eclipse uses eclipse inside a string (string-only use).`
  No `zero callers`, no `direct call`.
- **Bare phrases PASS.** `callers of zephyr` and `calls to zephyr` both return
  `Repo check: call sites for zephyr: names.py line 6 in use_zephyr calls zephyr (direct call).`
  Each equals its `?` form; `is_repo_question=True`, `classify_intent="repo_question"`; CLI chat prints that reply twice.
- **Round 100 extra attacks PASS.** Code-fence notes/README answers and a file question naming `ember` about fenced text refuse and set no function topic. A code answer naming `ember` and `frost` resolves the pronoun to `ember` only (`first_user calls ember`). The compound two-function question asks which one and names no caller. Three-turn pronoun chains stay on `ember` and then `frost` correctly.

## 3. Scope-return and pending-choice probes (all PASS)

- **`/level Simple -> MAX -> Simple`, no intervening chat:** pronoun refuses with `I don't know that from the repo or a real run, and I won't guess.` No call site, no `call_one`, no `call_two`.
- **`/level MAX -> Simple -> MAX` (reverse):** pronoun refuses with `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.` No call site.
- **`/level` out and back plus newer same-name answer (`two.py`):** pronoun answers
  `Repo check: call sites for ember: call_two.py line 5 in call_two calls ember (direct call).`
  No choice list, no `one.py line 5`, no `call_one`.
- **`/repo <same path>` twice, then pronoun directly:** pronoun refuses with the Simple refusal. No call site, no `calc_user`, no `other_user`.
- **`/repo <same path>` twice, newer `other.py` answer, then pronoun:** pronoun answers
  `Repo check: call sites for ember: other.py line 6 in other_user calls ember (direct call).`
  No choice list, no `calc_user`; the old `ember in calc.py` answer appears only once (as the prior answer, not as a revived choice list).
- **`/repo P -> P3 -> P`, then pronoun directly:** pronoun refuses with the Simple refusal. No call site, no `first_user`, no `call_other`.
- **`/repo P -> P3 -> P`, newer `two.py` answer, then pronoun:** pronoun answers
  `Repo check: call sites for ember: call_two.py line 5 in call_two calls ember (direct call).`
  No choice list, no `call_one`.
- **`/repo` away to a new repo, then pronoun directly:** pronoun refuses. No old call site.
- **Stale pending choice ignored for a pronoun question:**
  - After `Where is label defined?` (ambiguous `Alpha.label`/`Beta.label`) -> `/level Simple`, `/level MAX`, or `/level Simple -> MAX` -> two `Where is it called?` turns: both pronounce the honest refusal, never the old choice list or a call site. The initial ambiguity reply is the only occurrence of `which one do you mean`, `Alpha.label in scopes.py at line 2`, and `Beta.label in scopes.py at line 6`.
  - Same after `/repo <same path>` with the same repo: both pronoun turns refuse; one old choice list total, no new old list and no call site.
- **`/level` keeps pending choices for normal choice replies:** ambiguous answer -> `/level` (Simple->Simple, MAX->MAX, Simple->MAX, MAX->Simple) -> `the second one` answers `Beta.label is defined in scopes.py at line 6` (MAX cap form `MAX INSPECTED THE REPO: BETA.LABEL IS DEFINED IN SCOPES.PY AT LINE 6: DEF LABEL(SELF):.`). No call site.
- **Caller existence:** every caller named by these probes exists and is a real direct caller in its fixture: `call_two -> ember`, `call_other -> ember`, `other_user -> ember`, `first_user -> ember`, `second_user -> frost`, `use_zephyr -> zephyr`, `ember -> frost`. No probe named a caller that does not exist.

## 4. New tests and corrected Round 100 claim

- **Corrected Round 100 claim matches the tree.** On `1c64efd`, the 7 Round 100 tests give **6 FAIL and 1 PASS**; the passing test is `test_round100_old_path_question_unchanged` (old-path guard). On `a33dec39`, all **7/7 PASS**:
  - FAIL on old: same-name level change, same-name repo change, file answer topic, README answer topic, doctest string-only, bare routing.
  - PASS on old: old-path question unchanged.
  This matches the writer's corrected claim exactly.
- **Round 101 tests:** on `a33dec39`, **3/3 PASS**; on `392c1e5`, **0/3 PASS** (all 3 fail): level round trip, same repo twice, repo round trip.
- **Loader:** **606** tests on `a33dec39`, **596** on `1c64efd` (+10: 7 Round 100 + 3 Round 101), **603** on `392c1e5` (+3 Round 101). No IDs removed.
- **MRO chain:** `... -> R95Mixin -> R97Mixin -> R101Mixin -> R100Mixin -> R99Mixin -> ...`.

## 5. Node ceiling and changed files

Static hygiene: **18/18 PASS**.

- **`chat.py` = 15,995 AST nodes** of 16,000 (5 below the limit). Base `392c1e5` was 15,988; parent `4cf5a84` was exactly 16,000; head is 15,995. Blob `c86cac93`; bytes 87,605. `project_structure` status `ok`. The `chat.py` diff from 392c1e5 is only two `self._repo_topic_reset = True` lines and the `/help` check changed to `if name in {"/help", "/"}:` (3 additions, 1 deletion).
- **`repo_answers.py` = 25,430 AST nodes unchanged** (blob `74fb2c91...`, bytes 135,710). Still **9,430 over** the 16,000 limit; `project_structure` returns `unsupported: AST node limit exceeded`.
- `symbol_graph.py` unchanged (blob `253c8177...`, 7,675 nodes). `talk.py` 5,052 nodes (+205), bytes 36,077; accepted.
- `test_naroth_cli.py` = **1,048,556 bytes**, 20 bytes below the 1 MiB limit.
- Files over 16,000 nodes: `test_naroth_cli.py` 165,543, `native_planner.py` 58,067, `repo_answers.py` 25,430, `selfdev.py` 16,749.
- Exactly **6 files** changed from `392c1e5` to `a33dec`: `collaboration/laptop-coding-cli.md` (M), `naroth/naroth_cli/chat.py` (M), `naroth/naroth_cli/talk.py` (M), new `naroth/tests/cli_phase2_round101_tests.py` (A), `naroth/tests/cli_phase2_round97_tests.py` (M), `naroth/tests/test_naroth_cli.py` (M).
- Commit split: `4cf5a84` changes those 6 files; `a33dec39` changes only `chat.py`.
- Round 101 test file has exactly the 3 claimed tests, no skips, stdlib/local imports only (imports `voice` and `R100Mixin`). Round 97 diff only `R100Mixin -> R101Mixin`; `test_naroth_cli.py` diff only `EXPECTED_CLI_TEST_COUNT` 603 -> 606; all other 40 test files are byte-identical.
- `gap_discovery.py` SHA-256 `5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5` on both heads.
- Round 101 doc paragraph has the claimed tokens (every `/level` and `/repo` call sets the flag, topic epoch, stale pending choice ignored, corrected 6/7 claim) and no hard-coded test count; `603` count is unchanged at 1.

## Remaining limits

- The gate passes, but the writer's exact suite time did not reproduce: **1014.102s** vs claimed **718.593s** (+295.509s), still below the 1800s limit. Total wall time was 2732s.
- `chat.py` has only **5 AST nodes** of margin below 16,000. The parent commit `4cf5a84` sat exactly at 16,000; the last commit lowered it to 15,995. Any future addition to `chat.py` needs care.
- `repo_answers.py` is still over the 16,000 node limit at 25,430 and is rejected by `project_structure`; the Round 101 fix is in `chat.py` and `talk.py` only.
- The topic epoch filter runs in `talk.route_chat`. Direct `repo_answers.answer_question` library calls with a hand-built stale context still use the older level/repo string match; no CLI chat path uses that with stale context.
- No verified Docker test receipt; the gate suite is an in-band run, and self-development results remain `passed_unverified`. No full clean-repo selfdevelopment run was done.
- TUI output was checked as rendered text only, no visual review; POSIX only, Windows paths not tested.
- Synthetic repos were used; no real external network or secret values were used.

## Evidence

- `gate_r101.log`, `gate_r101.json`, `round101_gate_summary.py` - exact-head gate run.
- `round101_attacks.py`, `round101_attacks.json` - 37 attack checks (37 PASS, 0 FAIL), raw CLI/API answers, node counts.
- `round101_new_tests.py`, `round101_new_tests.json` - Round 100 tests on 1c64efd/a33dec, Round 101 tests on 392c1e5/a33dec, loader counts/IDs, MRO.
- `round101_hygiene.py`, `round101_hygiene.json` - exact changed files, commits, test files, hashes, nodes, doc checks.

## Need from you

Nothing blocking for this round. Round 101 clears the stale pronoun scope-return leaks and the pending-choice case on the exact head. Ship it; separately, the standing limits above (`repo_answers.py` over the node limit, 5-node `chat.py` margin, no verified Docker receipt) remain for later work.
