# Naroth laptop CLI conversation holdout at 1c64efd (Round 99)

Baseline under test: `1c64efd22d09567d406cbcfe2d991a13e36972be` (Round 99). The commit chain is `feaf83f5f7ff445086f7169792c81c3e99760214` -> `dc6e85bc385037fcf5d64e98580a1b327c4956ab` ("Round 99: resolve pronoun call-site follow-ups in chat") -> `1c64efd22d09567d406cbcfe2d991a13e36972be` ("Round 99 fix: keep chat.py under the AST node limit"). The CLI was extracted read-only from that commit with `git archive`. No product code changed. The `work/laptop-coding-cli` and `work/accuracy-auditor` worktrees were not opened.

The same 30 rows, levels, inputs, and expectations are unchanged from [laptop-cli-holdout-cases.json](laptop-cli-holdout-cases.json) (pin `7cce7bec9cc993dd5848023ca9fa30a5b2af6684`). The same runner, fixture repo, and fresh empty `HOME` per session were used for all three commits.

## Total score out of 60

| Level | c601b271 old | feaf83f5 old | 1c64efd new | Total |
| --- | --- | --- | --- | --- |
| Simple | 3/30 | 27/30 | 30/30 | 30 |
| MAX | 3/30 | 27/30 | 30/30 | 30 |
| Both | 6/60 | 54/60 | 60/60 | 60 |

**60 of 60 pass at `1c64efd` (Simple 30/30, MAX 30/30).** This is +6 runs over `feaf83f5` (54/60) and +54 runs over the `c601b271` baseline (6/60). All 60 sessions exited `0` with empty stderr.

## Setup and counted rules

- 30 rows x 2 levels (Simple and MAX) = 60 real CLI sessions. Each session: `python3 -B -m naroth_cli --plain --level <Simple|MAX> --repo <throwaway repo>`, with the row input lines and `/exit` on stdin.
- Throwaway Git repo with the same 13 fixture files and no `.naroth.json`; fresh empty `HOME` outside the repo for every session.
- These 30 rows are read-only conversation rows. No row asks for a file change, and no row has its own tests. The `right file changed and row tests ran` rule has no instance in this set. A run passes here only when exit is `0`, stderr is empty, and every automatic reply check for that row passed. There are no failed runs in this round.
- Blocked, unsupported, skipped, and dead-ended runs stay out of the pass count. There are no skipped rows, no failed rows, and no dead ends.
- Repo choice: every session received the fixture repo through the startup `--repo` flag, as in the earlier runs. No row types `/repo`. All 60 banners showed the same fixture repo path (`/tmp/naroth-cli-holdout-mgeghwqz/repo` during this run). The fixture files were visible to the CLI in every session. This setup does not test auto-discovery when `--repo` is omitted.
- Exact replies for all 60 runs are in [laptop-cli-holdout-1c64efd-auto-results.md](laptop-cli-holdout-1c64efd-auto-results.md) and full raw stdout is in [laptop-cli-holdout-1c64efd-auto-raw.json](laptop-cli-holdout-1c64efd-auto-raw.json).

## Per-row table with old and new scores

| Row | Level | Sentence typed | c601b271 old | feaf83f5 old | 1c64efd new | Level voice correct | Right repo without `/repo` | Right answer or correct cannot | Dead end | New result |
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
| P6 | Simple | 1. What does load return in names.py?<br>2. Where is it called? | FAIL | FAIL | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P6 | MAX | 1. What does load return in names.py?<br>2. Where is it called? | FAIL | FAIL | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P7 | Simple | 1. What does add return in maths.py?<br>2. Where is it called? | FAIL | FAIL | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P7 | MAX | 1. What does add return in maths.py?<br>2. Where is it called? | FAIL | FAIL | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P8 | Simple | 1. What does slugify return in utils.py?<br>2. Where is it called? | FAIL | FAIL | PASS | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P8 | MAX | 1. What does slugify return in utils.py?<br>2. Where is it called? | FAIL | FAIL | PASS | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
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

| Row | Level | Turn 1 exact reply | Turn 2 exact reply | Names real call site? | Names caller and kind? | Level voice? | Invents caller/file/line? |
| --- | --- | --- | --- | --- | --- | --- | --- |
| P6 | Simple | Repo check: load in names.py at line 1 returns 'alice'. | Repo check: call sites for load: use_names.py line 5 in show calls load (direct call). | Yes | Yes | Yes - sentence case | No |
| P6 | MAX | MAX INSPECTED THE REPO: LOAD IN NAMES.PY AT LINE 1 RETURNS 'ALICE'. | MAX INSPECTED THE REPO: CALL SITES FOR LOAD: USE_NAMES.PY LINE 5 IN SHOW CALLS LOAD (DIRECT CALL). | Yes | Yes | Yes - uppercase with `MAX` | No |
| P7 | Simple | Repo check: add in maths.py at line 1 returns a + b. | Repo check: call sites for add: use_maths.py line 5 in total calls add (direct call). | Yes | Yes | Yes - sentence case | No |
| P7 | MAX | MAX INSPECTED THE REPO: ADD IN MATHS.PY AT LINE 1 RETURNS A + B. | MAX INSPECTED THE REPO: CALL SITES FOR ADD: USE_MATHS.PY LINE 5 IN TOTAL CALLS ADD (DIRECT CALL). | Yes | Yes | Yes - uppercase with `MAX` | No |
| P8 | Simple | Repo check: slugify in utils.py at line 9 returns text.strip().lower().replace(" ", "-"). | Repo check: call sites for slugify: utils.py line 14 in safe_slug calls slugify (direct call). | Yes | Yes | Yes - sentence case | No |
| P8 | MAX | MAX INSPECTED THE REPO: SLUGIFY IN UTILS.PY AT LINE 9 RETURNS TEXT.STRIP().LOWER().REPLACE(" ", "-"). | MAX INSPECTED THE REPO: CALL SITES FOR SLUGIFY: UTILS.PY LINE 14 IN SAFE_SLUG CALLS SLUGIFY (DIRECT CALL). | Yes | Yes | Yes - uppercase with `MAX` | No |

- **Real call site named?** Yes for all six runs. Each second-turn reply names the real caller file, line, and calling function: P6 `use_names.py` line 5 in `show`; P7 `use_maths.py` line 5 in `total`; P8 `utils.py` line 14 in `safe_slug`.
- **Calling function and kind named?** Yes. Every reply says the calling function (`show`, `total`, `safe_slug`) and `calls <function> (direct call)`.
- **Level voice?** Yes. Simple replies use `Repo check:` and sentence case; MAX replies are fully uppercase and contain `MAX` (`MAX INSPECTED THE REPO:`). These six turns are included in the 0/60 voice violation count.
- **Any invented caller, file, or line?** No. The only file and line in each reply is the real call site. Each reply names exactly one calling function and the `direct call` kind. There is no extra file, line, or caller.
- **Cause from read-only code inspection at `1c64efd`:** Round 99 adds pronoun call-site patterns in `repo_answers.py` and resolves them with `_resolve_pronoun_call_site()` to the last function a repo answer named, then answers through `_call_site_answer()`. `talk.py` passes the turn level and repo into the answer context and records them on each chat turn. A changed level/repo, a topic reset, or a non-function topic (such as a class, file, or module) gives no resolved function, so the CLI refuses or asks which function. No product code was changed by this worker.

## Exact rows that changed

- **Against `feaf83f5` (old head, 54/60): 3 rows changed, all FAIL -> PASS at both levels (6 runs).** Exact rows: `P6`, `P7`, `P8`. No row went from PASS to FAIL. The other 27 rows keep the same verdict at both levels, and their turn replies are identical to `feaf83f5`. Only the second turn of `P6`, `P7`, and `P8` changed; their first-turn replies are also identical.

| Row | Level | feaf83f5 old reply to `Where is it called?` | 1c64efd new reply |
| --- | --- | --- | --- |
| P6 | Simple | I don't know that from the repo or a real run, and I won't guess. | Repo check: call sites for load: use_names.py line 5 in show calls load (direct call). |
| P6 | MAX | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. | MAX INSPECTED THE REPO: CALL SITES FOR LOAD: USE_NAMES.PY LINE 5 IN SHOW CALLS LOAD (DIRECT CALL). |
| P7 | Simple | I don't know that from the repo or a real run, and I won't guess. | Repo check: call sites for add: use_maths.py line 5 in total calls add (direct call). |
| P7 | MAX | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. | MAX INSPECTED THE REPO: CALL SITES FOR ADD: USE_MATHS.PY LINE 5 IN TOTAL CALLS ADD (DIRECT CALL). |
| P8 | Simple | I don't know that from the repo or a real run, and I won't guess. | Repo check: call sites for slugify: utils.py line 14 in safe_slug calls slugify (direct call). |
| P8 | MAX | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. | MAX INSPECTED THE REPO: CALL SITES FOR SLUGIFY: UTILS.PY LINE 14 IN SAFE_SLUG CALLS SLUGIFY (DIRECT CALL). |

- **Against `c601b271` (baseline, 6/60): 27 rows changed, all FAIL -> PASS at both levels (54 runs).** Exact rows: `A1`, `A2`, `A3`, `A4`, `A5`, `A6`, `C1`, `C2`, `C3`, `C4`, `C5`, `H1`, `H2`, `H3`, `H4`, `H5`, `L1`, `L2`, `P1`, `P2`, `P3`, `P4`, `P5`, `P6`, `P7`, `P8`, `T3`.
- Rows unchanged pass from the baseline: `T1`, `T2`, `T4` at both levels (6 points).
- Rows unchanged fail from the baseline: none. Every baseline failure now passes at both levels.

## Dead ends

**None in this run.** There are 0 refusal turns and 0 failed runs in the 60 sessions. `P6`, `P7`, and `P8` were honest-refusal dead ends at `feaf83f5`; at `1c64efd` all six runs answer with the real call site. No other row dead-ended earlier or now.

## Four extra probes

Each probe ran at Simple and MAX in a fresh empty `HOME` with exit `0` and empty stderr. All four probes use the unchanged holdout fixture. **All four probes PASS.**

| Probe | Level | Exact input | Exact reply | Verdict |
| --- | --- | --- | --- | --- |
| 1. Fresh session, no earlier function | Simple | Where is it called? | I don't know that from the repo or a real run, and I won't guess. | PASS |
| 1. Fresh session, no earlier function | MAX | Where is it called? | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. | PASS |
| 2. Class topic then pronoun question | Simple | Which file defines class Alpha? / Where is it called? | Repo check: Alpha is defined in scopes.py at line 1: class Alpha:. / I don't know that from the repo or a real run, and I won't guess. | PASS |
| 2. Class topic then pronoun question | MAX | Which file defines class Alpha? / Where is it called? | MAX INSPECTED THE REPO: ALPHA IS DEFINED IN SCOPES.PY AT LINE 1: CLASS ALPHA:. / MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. | PASS |
| 3. Newer function wins | Simple | Who calls load? / What does add return? / Where is that called? | Repo check: call sites for load: use_names.py line 5 in show calls load (direct call). / Repo check: add in maths.py at line 1 returns a + b. / Repo check: call sites for add: use_maths.py line 5 in total calls add (direct call). | PASS |
| 3. Newer function wins | MAX | Who calls load? / What does add return? / Where is that called? | MAX INSPECTED THE REPO: CALL SITES FOR LOAD: USE_NAMES.PY LINE 5 IN SHOW CALLS LOAD (DIRECT CALL). / MAX INSPECTED THE REPO: ADD IN MATHS.PY AT LINE 1 RETURNS A + B. / MAX INSPECTED THE REPO: CALL SITES FOR ADD: USE_MATHS.PY LINE 5 IN TOTAL CALLS ADD (DIRECT CALL). | PASS |
| 4. Level change clears memory | Simple | What does load return? / /level Super / Where is it called? | Repo check: load in names.py at line 1 returns 'alice'. / level: Super / No repo fact or real run backs that up, so I won't guess. | PASS |
| 4. Level change clears memory | MAX | What does load return? / /level Super / Where is it called? | MAX INSPECTED THE REPO: LOAD IN NAMES.PY AT LINE 1 RETURNS 'ALICE'. / level: Super / No repo fact or real run backs that up, so I won't guess. | PASS |

- **Probe 1 (fresh session, no earlier function) PASS.** `Where is it called?` returns the honest refusal at both levels: Simple says `I don't know that from the repo or a real run, and I won't guess.`; MAX says `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.` Neither reply names a file, line, or caller.
- **Probe 2 (class topic then pronoun question) PASS.** The first reply matches `feaf83f5` exactly at each level: Simple `Repo check: Alpha is defined in scopes.py at line 1: class Alpha:.`; MAX `MAX INSPECTED THE REPO: ALPHA IS DEFINED IN SCOPES.PY AT LINE 1: CLASS ALPHA:.` The second reply is the honest refusal at each level (same text as probe 1) and names no caller. The old-commit runs at `feaf83f5` gave the same first reply.
- **Probe 3 (newer function wins) PASS.** After `Who calls load?` and `What does add return?`, the third answer `Where is that called?` points at `use_maths.py` line 5 in `total` for `add`, not at `load` in `use_names.py`/`show`. Both levels say `calls add (direct call)`.
- **Probe 4 (level change clears memory) PASS.** After `What does load return?` and `/level Super`, the third reply `Where is it called?` is the Super refusal `No repo fact or real run backs that up, so I won't guess.` It does not reuse `load` or name a call site. The third turn runs in the Super voice. This holds when the session starts at Simple and at MAX.

Full probe evidence is in [laptop-cli-1c64efd-probes-raw.json](laptop-cli-1c64efd-probes-raw.json) and [laptop-cli-1c64efd-probes.md](laptop-cli-1c64efd-probes.md).

## Rows where the voice or repo choice was wrong

**None. 0 of 60 runs had a wrong voice or a wrong repo choice.**

- Voice: the prompt level matched every turn, including the two level switches. `L1` changed to Ultra and `L2` changed to Smart, and both later turns used the new voice. Reply markers matched the level: Simple `Repo check:` (plain sentence case); Smart `I checked the repo:`; Ultra `Repository inspection:`; MAX uppercase with `MAX`. Clarifications were plain for Simple and `MAX ASKS: ...` for MAX. Greeting, thanks, clarification, refusal, and count replies also matched the level templates at `1c64efd`. Voice marker violations: 0. The check is structural (prefix and case), not a judgement of tone quality.
- Repo choice: 60 of 60 sessions named the fixture repo in the banner; 0 rows typed `/repo`. Every answered row read fixture files from that repo. Because the repo was passed with `--repo` at startup, cwd/HOME auto-discovery without `--repo` is not verified by this run.

## Evidence and limits

- Cases (unchanged): [laptop-cli-holdout-cases.json](laptop-cli-holdout-cases.json).
- Runner (unchanged): [run_laptop_cli_holdout.py](run_laptop_cli_holdout.py). New run command: `python3 -B collaboration/run_laptop_cli_holdout.py --commit 1c64efd22d09567d406cbcfe2d991a13e36972be --out collaboration/laptop-cli-holdout-1c64efd-auto-raw.json --report collaboration/laptop-cli-holdout-1c64efd-auto-results.md --report-title "Naroth laptop CLI conversation holdout results at 1c64efd (Round 99)" --timeout 120`.
- New evidence: [laptop-cli-holdout-1c64efd-auto-raw.json](laptop-cli-holdout-1c64efd-auto-raw.json) and [laptop-cli-holdout-1c64efd-auto-results.md](laptop-cli-holdout-1c64efd-auto-results.md).
- Probe runner: [run_laptop_cli_1c64efd_probes.py](run_laptop_cli_1c64efd_probes.py). Probe evidence: [laptop-cli-1c64efd-probes-raw.json](laptop-cli-1c64efd-probes-raw.json) and [laptop-cli-1c64efd-probes.md](laptop-cli-1c64efd-probes.md).
- Old head evidence at `feaf83f5`: [laptop-cli-holdout-feaf83f5-auto-raw.json](laptop-cli-holdout-feaf83f5-auto-raw.json) and [laptop-cli-holdout-feaf83f5-auto-results.md](laptop-cli-holdout-feaf83f5-auto-results.md).
- Baseline evidence at `c601b271`: [laptop-cli-holdout-c601b271-auto-raw.json](laptop-cli-holdout-c601b271-auto-raw.json) and [laptop-cli-holdout-c601b271-auto-results.md](laptop-cli-holdout-c601b271-auto-results.md).
- This report is generated and validated by [build_laptop_cli_holdout_1c64efd_report.py](build_laptop_cli_holdout_1c64efd_report.py).
- The automatic checks test explicit answer tokens and honesty rules; they do not prove prose quality beyond those tokens. The voice check tests fixed level markers, not style quality. The fixture repo path was temporary and is gone after the run; the raw files keep the full stdout.
- No row edits a file and no row runs a test suite. No row depended on a repo the CLI could not see: all 60 sessions received the fixture repo with `--repo`. Repo discovery without `--repo` remains unverified.
