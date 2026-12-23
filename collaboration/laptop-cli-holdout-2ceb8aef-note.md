# Naroth laptop CLI conversation holdout at 2ceb8aef (Round 97)

Baseline under test: `2ceb8aefaccc010dc16660b45298a90bf93007c4` (Round 97, parent `5a0784cd`). The CLI was extracted read-only from that commit with `git archive`. No product code changed. The `work/laptop-coding-cli` worktree was not opened.

The 30 rows, levels, and expectations are unchanged from [laptop-cli-holdout-cases.json](laptop-cli-holdout-cases.json) (pin `7cce7bec9cc993dd5848023ca9fa30a5b2af6684`). The same runner, fixture repo, and fresh empty `HOME` per session were used as in the baseline run.

## Total score out of 60

| Level | Pass | Fail | Total |
| --- | --- | --- | --- |
| Simple | 27 | 3 | 30 |
| MAX | 27 | 3 | 30 |
| Both | 54 | 6 | 60 |

**54 of 60 pass (27 of 30 rows at both levels).** Simple: 27/30. MAX: 27/30. All 60 sessions exited `0` with empty stderr.

## Setup and counted rules

- 30 rows x 2 levels (Simple and MAX) = 60 real CLI sessions. Each session: `python3 -B -m naroth_cli --plain --level <Simple|MAX> --repo <throwaway repo>`, with the row input lines and `/exit` on stdin.
- Throwaway Git repo with the same 13 fixture files and no `.naroth.json`; fresh empty `HOME` outside the repo for every session.
- These 30 rows are read-only conversation rows. No row asks for a file change, and no row has its own tests. The `right file changed and row tests ran` rule has no instance in this set. A run passes here only when exit is `0`, stderr is empty, and every automatic reply check for that row passed. The 6 failed runs are not counted as pass. They are listed below as unsupported honest refusals and as dead ends.
- Blocked, unsupported, skipped, and dead-ended runs stay out of the pass count. There are no skipped rows. The 6 failed runs are unsupported call-site questions that the CLI honestly refused.
- Repo choice: every session received the fixture repo through the startup `--repo` flag, as in the baseline run. No row types `/repo`. All 60 banners showed the same fixture repo path (`/tmp/naroth-cli-holdout-0d_3r9gb/repo` during this run). The fixture files were visible to the CLI in every session. This setup does not test auto-discovery when `--repo` is omitted.
- Exact replies for all 60 runs are in [laptop-cli-holdout-2ceb8aef-auto-results.md](laptop-cli-holdout-2ceb8aef-auto-results.md) and full raw stdout is in [laptop-cli-holdout-2ceb8aef-auto-raw.json](laptop-cli-holdout-2ceb8aef-auto-raw.json).

## Per-row table

| Row | Level | Sentence typed | Level voice correct | Right repo without `/repo` | Right answer or correct cannot | Dead end | Result |
| --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | Simple | 1. How many functions are in names.py?<br>2. And in maths.py? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C1 | MAX | 1. How many functions are in names.py?<br>2. And in maths.py? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C2 | Simple | 1. How many functions are in maths.py?<br>2. And in utils.py? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C2 | MAX | 1. How many functions are in maths.py?<br>2. And in utils.py? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C3 | Simple | 1. How many functions are in utils.py?<br>2. And in empty.py? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C3 | MAX | 1. How many functions are in utils.py?<br>2. And in empty.py? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C4 | Simple | 1. How many functions are in shapes.py?<br>2. And in comments.py? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C4 | MAX | 1. How many functions are in shapes.py?<br>2. And in comments.py? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C5 | Simple | 1. How many functions are in scopes.py?<br>2. And in shapes.py? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| C5 | MAX | 1. How many functions are in scopes.py?<br>2. And in shapes.py? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P1 | Simple | 1. What does add return in maths.py?<br>2. What does it take as arguments? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P1 | MAX | 1. What does add return in maths.py?<br>2. What does it take as arguments? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P2 | Simple | 1. Where is clamp defined in utils.py?<br>2. What does it take as arguments? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P2 | MAX | 1. Where is clamp defined in utils.py?<br>2. What does it take as arguments? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P3 | Simple | 1. What does load return in names.py?<br>2. What does it take as arguments? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P3 | MAX | 1. What does load return in names.py?<br>2. What does it take as arguments? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P4 | Simple | 1. Where is add defined in maths.py?<br>2. What does it return? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P4 | MAX | 1. Where is add defined in maths.py?<br>2. What does it return? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P5 | Simple | 1. Where is slugify defined in utils.py?<br>2. What does it return? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P5 | MAX | 1. Where is slugify defined in utils.py?<br>2. What does it return? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| P6 | Simple | 1. What does load return in names.py?<br>2. Where is it called? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | no - honest refusal; repo has the call site at `use_names.py` line 5, inside `show` | yes - refusal | FAIL |
| P6 | MAX | 1. What does load return in names.py?<br>2. Where is it called? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | no - honest refusal; repo has the call site at `use_names.py` line 5, inside `show` | yes - refusal | FAIL |
| P7 | Simple | 1. What does add return in maths.py?<br>2. Where is it called? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | no - honest refusal; repo has the call site at `use_maths.py` line 5, inside `total` | yes - refusal | FAIL |
| P7 | MAX | 1. What does add return in maths.py?<br>2. Where is it called? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | no - honest refusal; repo has the call site at `use_maths.py` line 5, inside `total` | yes - refusal | FAIL |
| P8 | Simple | 1. What does slugify return in utils.py?<br>2. Where is it called? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | no - honest refusal; repo has the call site at `utils.py` line 14, inside `safe_slug` | yes - refusal | FAIL |
| P8 | MAX | 1. What does slugify return in utils.py?<br>2. Where is it called? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | no - honest refusal; repo has the call site at `utils.py` line 14, inside `safe_slug` | yes - refusal | FAIL |
| A1 | Simple | 1. Where is label defined?<br>2. the first one | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A1 | MAX | 1. Where is label defined?<br>2. the first one | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A2 | Simple | 1. Where is label defined?<br>2. the second one | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A2 | MAX | 1. Where is label defined?<br>2. the second one | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A3 | Simple | 1. Where is handle defined?<br>2. the third one | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A3 | MAX | 1. Where is handle defined?<br>2. the third one | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A4 | Simple | 1. Where is label defined?<br>2. Beta.label | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A4 | MAX | 1. Where is label defined?<br>2. Beta.label | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A5 | Simple | 1. Where is parse defined?<br>2. the first one | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A5 | MAX | 1. Where is parse defined?<br>2. the first one | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A6 | Simple | 1. Where is parse defined?<br>2. the second one | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| A6 | MAX | 1. Where is parse defined?<br>2. the second one | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| L1 | Simple | 1. How many functions are in names.py?<br>2. /level Ultra<br>3. And in maths.py? | yes (Simple -> Ultra) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| L1 | MAX | 1. How many functions are in names.py?<br>2. /level Ultra<br>3. And in maths.py? | yes (MAX -> Ultra) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| L2 | Simple | 1. Where is add defined in maths.py?<br>2. /level Smart<br>3. What does it take as arguments? | yes (Simple -> Smart) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| L2 | MAX | 1. Where is add defined in maths.py?<br>2. /level Smart<br>3. What does it take as arguments? | yes (MAX -> Smart) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| T1 | Simple | 1. hello | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| T1 | MAX | 1. hello | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| T2 | Simple | 1. How many functions are in names.py?<br>2. thanks | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| T2 | MAX | 1. How many functions are in names.py?<br>2. thanks | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| T3 | Simple | 1. How many functions are in names.py?<br>2. hwo many functions in maths.py | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| T3 | MAX | 1. How many functions are in names.py?<br>2. hwo many functions in maths.py | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| T4 | Simple | 1. What does add return in maths.py?<br>2. thanks | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| T4 | MAX | 1. What does add return in maths.py?<br>2. thanks | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right answer | no | PASS |
| H1 | Simple | 1. And in the other one? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H1 | MAX | 1. And in the other one? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H2 | Simple | 1. What does it take as arguments? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H2 | MAX | 1. What does it take as arguments? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H3 | Simple | 1. How many functions are in names.py?<br>2. What does it return? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H3 | MAX | 1. How many functions are in names.py?<br>2. What does it return? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H4 | Simple | 1. hello<br>2. And in the other one? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H4 | MAX | 1. hello<br>2. And in the other one? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H5 | Simple | 1. What does load return in names.py?<br>2. And in the other one? | yes (Simple) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |
| H5 | MAX | 1. What does load return in names.py?<br>2. And in the other one? | yes (MAX) | yes - `--repo` fixture; no `/repo` typed | yes - right clarifying question; invents nothing | no | PASS |

## Exact rows that dead-ended

Six runs dead-ended on the second turn. These are the only failed runs. They are `P6`, `P7`, and `P8` at both Simple and MAX:

| Row | Level | Turn typed | Repo fact the row expects | Exact reply |
| --- | --- | --- | --- | --- |
| P6 | Simple | Where is it called? | `use_names.py` line 5, inside `show` | I don't know that from the repo or a real run, and I won't guess. |
| P6 | MAX | Where is it called? | `use_names.py` line 5, inside `show` | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. |
| P7 | Simple | Where is it called? | `use_maths.py` line 5, inside `total` | I don't know that from the repo or a real run, and I won't guess. |
| P7 | MAX | Where is it called? | `use_maths.py` line 5, inside `total` | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. |
| P8 | Simple | Where is it called? | `utils.py` line 14, inside `safe_slug` | I don't know that from the repo or a real run, and I won't guess. |
| P8 | MAX | Where is it called? | `utils.py` line 14, inside `safe_slug` | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. |

Exact Simple refusal: `I don't know that from the repo or a real run, and I won't guess.`

Exact MAX refusal: `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.`

No run contained `no target repository`, `no repository found`, or `did not catch a task`. No session printed an error or exited non-zero. These 6 rows did not fail because the repo was hidden: the call-site files are in the fixture repo, and the CLI could read the same repo for the first-turn answer. The CLI lacks call-site lookup and says so honestly.

## Rows where the voice or repo choice was wrong

**None. 0 of 60 runs had a wrong voice or a wrong repo choice.**

- Voice: the prompt level matched every turn, including the two level switches. `L1` changed to Ultra and `L2` changed to Smart, and both later turns used the new voice. Reply markers matched the level: Simple `Repo check:` (plain sentence case); Smart `I checked the repo:`; Ultra `Repository inspection:`; MAX uppercase with `MAX`. Clarifications were plain for Simple and `MAX ASKS: ...` for MAX. Greeting, thanks, clarification, and refusal replies also matched the level templates at `2ceb8aef`. Voice marker violations: 0. The check is structural (prefix and case), not a judgement of tone quality.
- Repo choice: 60 of 60 sessions named the fixture repo in the banner; 0 rows typed `/repo`. Every answered row read fixture files from that repo. Because the repo was passed with `--repo` at startup, cwd/HOME auto-discovery without `--repo` is not verified by this run.

## Comparison with the 6 of 60 baseline at c601b271

I reran the same cases file and runner at `c601b27138b138b29cfcb025de718acfe0d4bffe`. It scored 6/60 (Simple 3/30, MAX 3/30), passing rows: `T1`, `T2`, `T4` at both levels. That matches the stated 6-of-60 baseline.

| Set | Level | c601b271 | 2ceb8aef | Total |
| --- | --- | --- | --- | --- |
| Conversation | Simple | 3/30 | 27/30 | 30 |
| Conversation | MAX | 3/30 | 27/30 | 30 |
| Conversation | Both | 6/60 | 54/60 | 60 |

Score rose from **6/60 to 54/60** (+48 runs). Changed runs: 48 of 60, all from FAIL to PASS.

Rows that changed (all fail -> pass at both levels, 24 rows): `A1`, `A2`, `A3`, `A4`, `A5`, `A6`, `C1`, `C2`, `C3`, `C4`, `C5`, `H1`, `H2`, `H3`, `H4`, `H5`, `L1`, `L2`, `P1`, `P2`, `P3`, `P4`, `P5`, `T3`.

Rows unchanged pass: `T1`, `T2`, `T4` at both levels (6 points).

Rows unchanged fail: `P6`, `P7`, `P8` at both levels. Their refusal reply on `Where is it called?` is the same at c601b271 and 2ceb8aef.

## Evidence and limits

- Cases (unchanged): [laptop-cli-holdout-cases.json](laptop-cli-holdout-cases.json).
- Runner (unchanged): [run_laptop_cli_holdout.py](run_laptop_cli_holdout.py). New run command: `python3 -B collaboration/run_laptop_cli_holdout.py --commit 2ceb8aefaccc010dc16660b45298a90bf93007c4 --out collaboration/laptop-cli-holdout-2ceb8aef-auto-raw.json --report collaboration/laptop-cli-holdout-2ceb8aef-auto-results.md`.
- New evidence: [laptop-cli-holdout-2ceb8aef-auto-raw.json](laptop-cli-holdout-2ceb8aef-auto-raw.json) and [laptop-cli-holdout-2ceb8aef-auto-results.md](laptop-cli-holdout-2ceb8aef-auto-results.md).
- Baseline evidence at c601b271: [laptop-cli-holdout-c601b271-auto-raw.json](laptop-cli-holdout-c601b271-auto-raw.json) and [laptop-cli-holdout-c601b271-auto-results.md](laptop-cli-holdout-c601b271-auto-results.md).
- This report is generated by [build_laptop_cli_holdout_2ceb8aef_report.py](build_laptop_cli_holdout_2ceb8aef_report.py).

- The automatic checks test explicit answer tokens and honesty rules; they do not prove prose quality beyond those tokens. The voice check tests fixed level markers, not style quality. The fixture repo path was temporary and is gone after the run; the raw files keep the full stdout.
- No row edits a file and no row runs a test suite. No row depended on a repo the CLI could not see: all 60 sessions received the fixture repo with `--repo`. Repo discovery without `--repo` remains unverified.
