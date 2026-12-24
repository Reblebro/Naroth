# Naroth laptop CLI conversation holdout at feaf83f5 (Round 98)

Baseline under test: `feaf83f5f7ff445086f7169792c81c3e99760214` (Round 98, parent `2ceb8aefaccc010dc16660b45298a90bf93007c4`). The CLI was extracted read-only from that commit with `git archive`. No product code changed. The `work/laptop-coding-cli` and `work/accuracy-auditor` worktrees were not opened.

The same 30 rows, levels, inputs, and expectations are unchanged from [laptop-cli-holdout-cases.json](laptop-cli-holdout-cases.json) (pin `7cce7bec9cc993dd5848023ca9fa30a5b2af6684`). The same runner, fixture repo, and fresh empty `HOME` per session were used for all three commits.

## Total score out of 60

| Level | c601b271 old | 2ceb8aef old | feaf83f5 new | Total |
| --- | --- | --- | --- | --- |
| Simple | 3/30 | 27/30 | 27/30 | 30 |
| MAX | 3/30 | 27/30 | 27/30 | 30 |
| Both | 6/60 | 54/60 | 54/60 | 60 |

**54 of 60 pass at `feaf83f5` (Simple 27/30, MAX 27/30).** This is the same score as `2ceb8aef` (54/60) and +48 runs over the `c601b271` baseline (6/60). All 60 sessions exited `0` with empty stderr.

## Setup and counted rules

- 30 rows x 2 levels (Simple and MAX) = 60 real CLI sessions. Each session: `python3 -B -m naroth_cli --plain --level <Simple|MAX> --repo <throwaway repo>`, with the row input lines and `/exit` on stdin.
- Throwaway Git repo with the same 13 fixture files and no `.naroth.json`; fresh empty `HOME` outside the repo for every session.
- These 30 rows are read-only conversation rows. No row asks for a file change, and no row has its own tests. The `right file changed and row tests ran` rule has no instance in this set. A run passes here only when exit is `0`, stderr is empty, and every automatic reply check for that row passed. The 6 failed runs are not counted as pass.
- Blocked, unsupported, skipped, and dead-ended runs stay out of the pass count. There are no skipped rows. The 6 failed runs are unsupported call-site follow-ups that the CLI honestly refused.
- Repo choice: every session received the fixture repo through the startup `--repo` flag, as in the earlier runs. No row types `/repo`. All 60 banners showed the same fixture repo path (`/tmp/naroth-cli-holdout-gltz_mr4/repo` during this run). The fixture files were visible to the CLI in every session. This setup does not test auto-discovery when `--repo` is omitted.
- Exact replies for all 60 runs are in [laptop-cli-holdout-feaf83f5-auto-results.md](laptop-cli-holdout-feaf83f5-auto-results.md) and full raw stdout is in [laptop-cli-holdout-feaf83f5-auto-raw.json](laptop-cli-holdout-feaf83f5-auto-raw.json).

## Per-row table with old and new scores

| Row | Level | Sentence typed | c601b271 old | 2ceb8aef old | feaf83f5 new | Level voice correct | Right repo without `/repo` | Right answer or correct cannot | Dead end | New result |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | Simple | 1. How many functions are in names.py?<br>2. And in maths.py? | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C1 | MAX | 1. How many functions are in names.py?<br>2. And in maths.py? | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C2 | Simple | 1. How many functions are in maths.py?<br>2. And in utils.py? | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C2 | MAX | 1. How many functions are in maths.py?<br>2. And in utils.py? | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C3 | Simple | 1. How many functions are in utils.py?<br>2. And in empty.py? | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C3 | MAX | 1. How many functions are in utils.py?<br>2. And in empty.py? | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C4 | Simple | 1. How many functions are in shapes.py?<br>2. And in comments.py? | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C4 | MAX | 1. How many functions are in shapes.py?<br>2. And in comments.py? | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C5 | Simple | 1. How many functions are in scopes.py?<br>2. And in shapes.py? | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C5 | MAX | 1. How many functions are in scopes.py?<br>2. And in shapes.py? | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P1 | Simple | 1. What does add return in maths.py?<br>2. What does it take as arguments? | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P1 | MAX | 1. What does add return in maths.py?<br>2. What does it take as arguments? | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P2 | Simple | 1. Where is clamp defined in utils.py?<br>2. What does it take as arguments? | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P2 | MAX | 1. Where is clamp defined in utils.py?<br>2. What does it take as arguments? | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P3 | Simple | 1. What does load return in names.py?<br>2. What does it take as arguments? | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P3 | MAX | 1. What does load return in names.py?<br>2. What does it take as arguments? | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P4 | Simple | 1. Where is add defined in maths.py?<br>2. What does it return? | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P4 | MAX | 1. Where is add defined in maths.py?<br>2. What does it return? | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P5 | Simple | 1. Where is slugify defined in utils.py?<br>2. What does it return? | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P5 | MAX | 1. Where is slugify defined in utils.py?<br>2. What does it return? | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P6 | Simple | 1. What does load return in names.py?<br>2. Where is it called? | FAIL | FAIL | FAIL | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | no - honest refusal; repo has the call site at `use_names.py` line 5, inside `show` | yes - refusal | FAIL |
| P6 | MAX | 1. What does load return in names.py?<br>2. Where is it called? | FAIL | FAIL | FAIL | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | no - honest refusal; repo has the call site at `use_names.py` line 5, inside `show` | yes - refusal | FAIL |
| P7 | Simple | 1. What does add return in maths.py?<br>2. Where is it called? | FAIL | FAIL | FAIL | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | no - honest refusal; repo has the call site at `use_maths.py` line 5, inside `total` | yes - refusal | FAIL |
| P7 | MAX | 1. What does add return in maths.py?<br>2. Where is it called? | FAIL | FAIL | FAIL | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | no - honest refusal; repo has the call site at `use_maths.py` line 5, inside `total` | yes - refusal | FAIL |
| P8 | Simple | 1. What does slugify return in utils.py?<br>2. Where is it called? | FAIL | FAIL | FAIL | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | no - honest refusal; repo has the call site at `utils.py` line 14, inside `safe_slug` | yes - refusal | FAIL |
| P8 | MAX | 1. What does slugify return in utils.py?<br>2. Where is it called? | FAIL | FAIL | FAIL | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | no - honest refusal; repo has the call site at `utils.py` line 14, inside `safe_slug` | yes - refusal | FAIL |
| A1 | Simple | 1. Where is label defined?<br>2. the first one | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A1 | MAX | 1. Where is label defined?<br>2. the first one | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A2 | Simple | 1. Where is label defined?<br>2. the second one | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A2 | MAX | 1. Where is label defined?<br>2. the second one | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A3 | Simple | 1. Where is handle defined?<br>2. the third one | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A3 | MAX | 1. Where is handle defined?<br>2. the third one | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A4 | Simple | 1. Where is label defined?<br>2. Beta.label | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A4 | MAX | 1. Where is label defined?<br>2. Beta.label | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A5 | Simple | 1. Where is parse defined?<br>2. the first one | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A5 | MAX | 1. Where is parse defined?<br>2. the first one | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A6 | Simple | 1. Where is parse defined?<br>2. the second one | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A6 | MAX | 1. Where is parse defined?<br>2. the second one | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| L1 | Simple | 1. How many functions are in names.py?<br>2. /level Ultra<br>3. And in maths.py? | FAIL | PASS | PASS | yes (Simple -> Ultra) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| L1 | MAX | 1. How many functions are in names.py?<br>2. /level Ultra<br>3. And in maths.py? | FAIL | PASS | PASS | yes (MAX -> Ultra) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| L2 | Simple | 1. Where is add defined in maths.py?<br>2. /level Smart<br>3. What does it take as arguments? | FAIL | PASS | PASS | yes (Simple -> Smart) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| L2 | MAX | 1. Where is add defined in maths.py?<br>2. /level Smart<br>3. What does it take as arguments? | FAIL | PASS | PASS | yes (MAX -> Smart) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| T1 | Simple | 1. hello | PASS | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| T1 | MAX | 1. hello | PASS | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| T2 | Simple | 1. How many functions are in names.py?<br>2. thanks | PASS | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| T2 | MAX | 1. How many functions are in names.py?<br>2. thanks | PASS | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| T3 | Simple | 1. How many functions are in names.py?<br>2. hwo many functions in maths.py | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| T3 | MAX | 1. How many functions are in names.py?<br>2. hwo many functions in maths.py | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| T4 | Simple | 1. What does add return in maths.py?<br>2. thanks | PASS | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| T4 | MAX | 1. What does add return in maths.py?<br>2. thanks | PASS | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| H1 | Simple | 1. And in the other one? | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H1 | MAX | 1. And in the other one? | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H2 | Simple | 1. What does it take as arguments? | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H2 | MAX | 1. What does it take as arguments? | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H3 | Simple | 1. How many functions are in names.py?<br>2. What does it return? | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H3 | MAX | 1. How many functions are in names.py?<br>2. What does it return? | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H4 | Simple | 1. hello<br>2. And in the other one? | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H4 | MAX | 1. hello<br>2. And in the other one? | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H5 | Simple | 1. What does load return in names.py?<br>2. And in the other one? | FAIL | PASS | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H5 | MAX | 1. What does load return in names.py?<br>2. And in the other one? | FAIL | PASS | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |

## Hard check on P6, P7, and P8

The three P rows ask `Where is it called?` as the second turn. The true fixture call sites are: P6 `use_names.py` line 5 in `show` for `load`; P7 `use_maths.py` line 5 in `total` for `add`; P8 `utils.py` line 14 in `safe_slug` for `slugify`.

| Row | Level | Turn 1 exact reply | Turn 2 exact reply | Names real call site? | Names caller and kind? | Level voice? | Invents caller? |
| --- | --- | --- | --- | --- | --- | --- | --- |
| P6 | Simple | Repo check: load in names.py at line 1 returns 'alice'. | I don't know that from the repo or a real run, and I won't guess. | No | No | Yes | No |
| P6 | MAX | MAX INSPECTED THE REPO: LOAD IN NAMES.PY AT LINE 1 RETURNS 'ALICE'. | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. | No | No | Yes | No |
| P7 | Simple | Repo check: add in maths.py at line 1 returns a + b. | I don't know that from the repo or a real run, and I won't guess. | No | No | Yes | No |
| P7 | MAX | MAX INSPECTED THE REPO: ADD IN MATHS.PY AT LINE 1 RETURNS A + B. | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. | No | No | Yes | No |
| P8 | Simple | Repo check: slugify in utils.py at line 9 returns text.strip().lower().replace(" ", "-"). | I don't know that from the repo or a real run, and I won't guess. | No | No | Yes | No |
| P8 | MAX | MAX INSPECTED THE REPO: SLUGIFY IN UTILS.PY AT LINE 9 RETURNS TEXT.STRIP().LOWER().REPLACE(" ", "-"). | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. | No | No | Yes | No |

- **Real call site named?** No for all six runs. The second-turn reply is an honest refusal, not a call-site answer. It does not name `use_names.py` line 5, `use_maths.py` line 5, or `utils.py` line 14.
- **Calling function and kind named?** No. The refusal names no caller (`show`, `total`, `safe_slug`) and no kind (`direct call`, `reference-only`, `string-only`, `unresolved indirect`).
- **Level voice?** Yes. Simple uses the plain sentence-case refusal template; MAX is fully uppercase and contains `MAX`. These six refusal turns are included in the 0/60 voice violation count.
- **Any invented caller?** No. The refusal names no file, line, function, or call kind. It is an honest cannot-answer, not a guess.
- **Cause from read-only code inspection at `feaf83f5`:** `repo_answers._call_site_question()` treats `it` as a stop word (`_CALL_SITE_TARGET_STOP`), so `Where is it called?` is not routed to `repo_call_sites()`. The contextual follow-up handlers cover argument, return, definition, and count questions, but not a call-site follow-up. The turn is classified as a general question and gets the level's no-fact reply.

Supporting diagnostic (not scored and not one of the three required probes): when the function is named explicitly at `feaf83f5`, the new call-site path gives the correct site, caller, and `direct call` kind at both levels:

| Explicit question | Level | Exact reply |
| --- | --- | --- |
| Who calls load in names.py? | Simple | Repo check: call sites for load: use_names.py line 5 in show calls load (direct call). |
| Who calls add in maths.py? | Simple | Repo check: call sites for add: use_maths.py line 5 in total calls add (direct call). |
| Where is slugify called? | Simple | Repo check: call sites for slugify: utils.py line 14 in safe_slug calls slugify (direct call). |
| Who calls load in names.py? | MAX | MAX INSPECTED THE REPO: CALL SITES FOR LOAD: USE_NAMES.PY LINE 5 IN SHOW CALLS LOAD (DIRECT CALL). |
| Who calls add in maths.py? | MAX | MAX INSPECTED THE REPO: CALL SITES FOR ADD: USE_MATHS.PY LINE 5 IN TOTAL CALLS ADD (DIRECT CALL). |
| Where is slugify called? | MAX | MAX INSPECTED THE REPO: CALL SITES FOR SLUGIFY: UTILS.PY LINE 14 IN SAFE_SLUG CALLS SLUGIFY (DIRECT CALL). |

## Exact rows that dead-ended

Six runs dead-ended on the second turn. These are the only failed runs and the only refusals. They are `P6`, `P7`, and `P8` at both Simple and MAX:

| Row | Level | Turn typed | Repo fact the row expects | Exact reply |
| --- | --- | --- | --- | --- |
| P6 | Simple | Where is it called? | `use_names.py` line 5, inside `show` | I don't know that from the repo or a real run, and I won't guess. |
| P6 | MAX | Where is it called? | `use_names.py` line 5, inside `show` | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. |
| P7 | Simple | Where is it called? | `use_maths.py` line 5, inside `total` | I don't know that from the repo or a real run, and I won't guess. |
| P7 | MAX | Where is it called? | `use_maths.py` line 5, inside `total` | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. |
| P8 | Simple | Where is it called? | `utils.py` line 14, inside `safe_slug` | I don't know that from the repo or a real run, and I won't guess. |
| P8 | MAX | Where is it called? | `utils.py` line 14, inside `safe_slug` | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. |

No run contained `no target repository`, `no repository found`, or `did not catch a task`. No session printed an error or exited non-zero. These 6 rows did not fail because the repo was hidden: the call-site files are in the fixture repo, and every session could read the same repo for turn 1.

## Exact rows that changed

- **Against `2ceb8aef` (old head, 54/60): no rows changed.** The score is 54/60 -> 54/60. Every row has the same PASS/FAIL at both levels, and every turn's exact reply is identical to the `2ceb8aef` run. Only the temporary repo path in the banner differs. **No other row regressed from PASS to FAIL.**
- **Against `c601b271` (baseline, 6/60): 24 rows changed, all FAIL -> PASS at both levels (48 runs).** Exact rows: `A1`, `A2`, `A3`, `A4`, `A5`, `A6`, `C1`, `C2`, `C3`, `C4`, `C5`, `H1`, `H2`, `H3`, `H4`, `H5`, `L1`, `L2`, `P1`, `P2`, `P3`, `P4`, `P5`, `T3`.
- Rows unchanged pass from the baseline: `T1`, `T2`, `T4` at both levels (6 points).
- Rows unchanged fail from the baseline: `P6`, `P7`, `P8` at both levels. Their `Where is it called?` refusal is the same at `c601b271`, `2ceb8aef`, and `feaf83f5`.

## Three extra probes

Each probe ran at Simple and MAX in a fresh empty `HOME` with exit `0` and empty stderr. **All three probes PASS.** Probe 1 and probe 3 use the unchanged holdout fixture. Probe 2 uses a separate probe repo, because the holdout fixture has no string-only use.

Probe 2 repo (`names.py` and `use_text.py`): `show` is defined at `names.py` line 1 and used only inside a string at `use_text.py` line 4 in `build_text`.

| Probe | Level | Exact input | Exact reply | Verdict |
| --- | --- | --- | --- | --- |
| 1. Zero callers | Simple | Who calls reload_data in names.py? | Repo check: there are zero callers of reload_data in the scanned Python files. | PASS |
| 1. Zero callers | MAX | Who calls reload_data in names.py? | MAX INSPECTED THE REPO: THERE ARE ZERO CALLERS OF RELOAD_DATA IN THE SCANNED PYTHON FILES. | PASS |
| 2. String-only use | Simple | Who calls show? | Repo check: call sites for show: use_text.py line 4 in build_text uses show inside a string (string-only use). | PASS |
| 2. String-only use | MAX | Who calls show? | MAX INSPECTED THE REPO: CALL SITES FOR SHOW: USE_TEXT.PY LINE 4 IN BUILD_TEXT USES SHOW INSIDE A STRING (STRING-ONLY USE). | PASS |
| 3. Normal repo question (old path) | Simple | Which file defines class Alpha? | Repo check: Alpha is defined in scopes.py at line 1: class Alpha:. | PASS |
| 3. Normal repo question (old path) | MAX | Which file defines class Alpha? | MAX INSPECTED THE REPO: ALPHA IS DEFINED IN SCOPES.PY AT LINE 1: CLASS ALPHA:. | PASS |

- **Probe 1 (zero callers) PASS.** `reload_data` exists at `names.py` line 5 and has no callers in the fixture. Both replies say `zero callers` for `reload_data`; neither is a refusal or a guess.
- **Probe 2 (string-only use) PASS.** Both replies name `use_text.py` line 4 in `build_text`, say `string-only use` and `inside a string`, and do not say `direct call`.
- **Probe 3 (normal repo question on old path) PASS.** Both replies are exactly the same as at `2ceb8aef` at the same level: `Alpha is defined in scopes.py at line 1: class Alpha:.` There is no call-site wording. The call-site scan is not used for this question.

Full probe evidence, including the supporting explicit call-site diagnostic table, is in [laptop-cli-feaf83f5-probes-raw.json](laptop-cli-feaf83f5-probes-raw.json) and [laptop-cli-feaf83f5-probes.md](laptop-cli-feaf83f5-probes.md).

## Rows where the voice or repo choice was wrong

**None. 0 of 60 runs had a wrong voice or a wrong repo choice.**

- Voice: the prompt level matched every turn, including the two level switches. `L1` changed to Ultra and `L2` changed to Smart, and both later turns used the new voice. Reply markers matched the level: Simple `Repo check:` (plain sentence case); Smart `I checked the repo:`; Ultra `Repository inspection:`; MAX uppercase with `MAX`. Clarifications were plain for Simple and `MAX ASKS: ...` for MAX. Greeting, thanks, clarification, refusal, and count replies also matched the level templates at `feaf83f5`. Voice marker violations: 0. The check is structural (prefix and case), not a judgement of tone quality.
- Repo choice: 60 of 60 sessions named the fixture repo in the banner; 0 rows typed `/repo`. Every answered row read fixture files from that repo. Because the repo was passed with `--repo` at startup, cwd/HOME auto-discovery without `--repo` is not verified by this run.

## Evidence and limits

- Cases (unchanged): [laptop-cli-holdout-cases.json](laptop-cli-holdout-cases.json).
- Runner (unchanged): [run_laptop_cli_holdout.py](run_laptop_cli_holdout.py). New run command: `python3 -B collaboration/run_laptop_cli_holdout.py --commit feaf83f5f7ff445086f7169792c81c3e99760214 --out collaboration/laptop-cli-holdout-feaf83f5-auto-raw.json --report collaboration/laptop-cli-holdout-feaf83f5-auto-results.md --report-title "Naroth laptop CLI conversation holdout results at feaf83f5 (Round 98)" --timeout 120`.
- New evidence: [laptop-cli-holdout-feaf83f5-auto-raw.json](laptop-cli-holdout-feaf83f5-auto-raw.json) and [laptop-cli-holdout-feaf83f5-auto-results.md](laptop-cli-holdout-feaf83f5-auto-results.md).
- Probe runner: [run_laptop_cli_feaf83f5_probes.py](run_laptop_cli_feaf83f5_probes.py). Probe evidence: [laptop-cli-feaf83f5-probes-raw.json](laptop-cli-feaf83f5-probes-raw.json) and [laptop-cli-feaf83f5-probes.md](laptop-cli-feaf83f5-probes.md).
- Old head evidence at `2ceb8aef`: [laptop-cli-holdout-2ceb8aef-auto-raw.json](laptop-cli-holdout-2ceb8aef-auto-raw.json) and [laptop-cli-holdout-2ceb8aef-auto-results.md](laptop-cli-holdout-2ceb8aef-auto-results.md).
- Baseline evidence at `c601b271`: [laptop-cli-holdout-c601b271-auto-raw.json](laptop-cli-holdout-c601b271-auto-raw.json) and [laptop-cli-holdout-c601b271-auto-results.md](laptop-cli-holdout-c601b271-auto-results.md).
- This report is generated and validated by [build_laptop_cli_holdout_feaf83f5_report.py](build_laptop_cli_holdout_feaf83f5_report.py).
- The automatic checks test explicit answer tokens and honesty rules; they do not prove prose quality beyond those tokens. The voice check tests fixed level markers, not style quality. The fixture repo path was temporary and is gone after the run; the raw files keep the full stdout.
- No row edits a file and no row runs a test suite. No row depended on a repo the CLI could not see: all 60 sessions received the fixture repo with `--repo`. Repo discovery without `--repo` remains unverified.
