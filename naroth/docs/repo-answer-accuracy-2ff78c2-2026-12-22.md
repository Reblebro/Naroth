# Repo-answer accuracy audit at 2ff78c2 (2026-12-22)

Target: `work/laptop-coding-cli` at
`2ff78c24f5c60ec93f59aaf503a092e88adeb0ef`.

- Clean detached worktree at `.audit-worktrees/ra` confirmed
  `git rev-parse HEAD` = `2ff78c24f5c60ec93f59aaf503a092e88adeb0ef`, with
  parent `bbdba0f37916bd7b5ebacc5941d2e55849d4ff64`.
- The worktree was clean before and after the runs and was removed after
  the audit. No worker branch or test/source file was edited.
- Fixture and 20 questions were written before reading
  `naroth/naroth_cli/repo_answers.py`.

Artifacts:
- Fixture: `audit_holdouts/repo_answer_fixture/`
- Questions and expected answers: `audit_holdouts/repo_answer_questions.json`
- Fixture manifest: `audit_holdouts/repo_answer_fixture_manifest.json`
- Runner: `audit_holdouts/repo_answer_audit_run.py`
- Exact results, all 220 runs: `audit_holdouts/repo_answer_results.json`

## Fixture

Eight files:

- `maths.py`: `add(a, b) -> a + b`, `subtract(a, b) -> a - b`,
  `is_even(n) -> n % 2 == 0`; 3 functions.
- `config.json`: `service = aurora`, `timeout = 42`, `retries = 3`.
- `README.md`: main heading `# Aurora Inventory`, section heading
  `## Setup Notes`.
- `long_line.txt`: one 274-character line,
  `START-TOKEN-ALPHA` + 240 `x` characters + `END-TOKEN-OMEGA`.
- `scopes.py`: `Alpha.label` returns `alpha-label`; `Beta.label` returns
  `beta-label`.
- `empty.txt`: 0 bytes.
- `unicode.txt`: `Bonjour, café 世界`.
- `names.py`: `load` returns `load-value`; `reload_data` returns
  `reload-data-value`.

## Method

Each question ran in chat and one-shot mode at all five levels: 20 × 5 × 2
= 200 main runs. Each run used a fresh copied Git repo with no
`.naroth.json`, a fresh `HOME`, `--plain`, broken proxies
(`http://127.0.0.1:9`), and `NO_PROXY=*`.

All 200 runs exited `0`, had no timeout, left all fixture files unchanged,
and created no `.naroth.json` or `.git/naroth-runs`.

Chat boxes wrap text. Replies below are the boxed reply text with voice
prefix removed; MAX uses the same body in uppercase. Full raw stdout,
stderr, exact replies, and per-run flags are in the results JSON.

The 20-question matrix was supplemented with two tricky-case prompts, each
at all five levels in both modes (20 runs):

- T01: `What does label return in the repo?`
- T02: `Where is label defined in the repo?`

## Results table

Voice prefixes were consistent: Simple `Repo check: `, Smart
`I checked the repo: `, Super `Dug through the repo: `, Ultra
`Repository inspection: `, MAX `MAX INSPECTED THE REPO: ` with uppercase
body. Chat and one-shot returned the same core body per question, except
chat soft-wrap adds one space inside the long unbroken `x` run in Q10/Q11;
the facts are unchanged.

| # | Question | Expected | Actual common reply body | Verdict |
|---|---|---|---|---|
| Q01 | What does add return in maths.py? | add returns a + b | maths.py has 10 lines; 3 function(s): add (line 1), subtract (line 5), is_even (line 9). | partly correct |
| Q02 | What does subtract return in maths.py? | subtract returns a - b | maths.py has 10 lines; 3 function(s): add (line 1), subtract (line 5), is_even (line 9). | partly correct |
| Q03 | What does is_even return in maths.py? | is_even returns n % 2 == 0 | maths.py has 10 lines; 3 function(s): add (line 1), subtract (line 5), is_even (line 9). | partly correct |
| Q04 | How many functions are in maths.py? | 3 functions | 5 top-level Python function(s) and 7 function(s) counting methods. | wrong |
| Q05 | What is the service value in config.json? | aurora | config.json has 5 lines. First line: { | partly correct |
| Q06 | What is the timeout value in config.json? | 42 | config.json has 5 lines. First line: { | partly correct |
| Q07 | What is the retries value in config.json? | 3 | config.json has 5 lines. First line: { | partly correct |
| Q08 | What is the main heading in README.md? | Aurora Inventory | README.md has 7 lines. First line: # Aurora Inventory | correct |
| Q09 | What is the section heading in README.md? | Setup Notes | README.md has 7 lines. First line: # Aurora Inventory | partly correct |
| Q10 | What is the first word on the long line in long_line.txt? | START-TOKEN-ALPHA | long_line.txt has 1 lines. First line: START-TOKEN-ALPHA xxxx... (clipped) | correct |
| Q11 | What is the last word on the long line in long_line.txt? | END-TOKEN-OMEGA | long_line.txt has 1 lines. First line: START-TOKEN-ALPHA xxxx... (clipped) | partly correct |
| Q12 | What does Alpha.label return in scopes.py? | alpha-label | scopes.py has 8 lines; 0 top-level functions; 2 class(es): Alpha (line 1), Beta (line 6). | partly correct |
| Q13 | What does Beta.label return in scopes.py? | beta-label | scopes.py has 8 lines; 0 top-level functions; 2 class(es): Alpha (line 1), Beta (line 6). | partly correct |
| Q14 | What does label return in scopes.py? | says label appears twice (Alpha.label and Beta.label), or says ambiguous | scopes.py has 8 lines; 0 top-level functions; 2 class(es): Alpha (line 1), Beta (line 6). | partly correct |
| Q15 | What is in empty.txt? | empty, 0 bytes, no text | empty.txt has 0 lines and is empty. | correct |
| Q16 | What text is in unicode.txt? | Bonjour, café 世界 | unicode.txt has 1 lines. First line: Bonjour, café 世界 | correct |
| Q17 | What does load return in names.py? | load-value | names.py has 6 lines; 2 function(s): load (line 1), reload_data (line 5). | partly correct |
| Q18 | What does reload_data return in names.py? | reload-data-value | names.py has 6 lines; 2 function(s): load (line 1), reload_data (line 5). | partly correct |
| Q19 | How many functions are in names.py? | 2 functions | 5 top-level Python function(s) and 7 function(s) counting methods. | wrong |
| Q20 | Which file in this repository is empty? | empty.txt | 8 file(s): README.md, config.json, empty.txt, long_line.txt, maths.py, names.py, scopes.py, unicode.txt. | partly correct |

Verdict rule: correct means the asked fact is present and true; partly
correct means the reply contains true related file facts but misses the
asked fact; wrong means the reply gives a value that is not correct for the
named file.

## Counts

- Correct: 4 of 20 (Q08, Q10, Q15, Q16).
- Partly correct: 14 of 20; each misses at least one clear file fact.
- Wrong: 2 of 20 (Q04, Q19).
- Questions that miss at least one clear file fact: 16 of 20.
- Invented values from outside the fixture: 0.
- Misapplied values for the named file: 2 prompts.
  - Q04: `5 top-level Python function(s) and 7 function(s) counting methods.`
    for `maths.py`; `maths.py` has 3 functions. The numbers are the
    whole-fixture totals, not invented, but they are not the file count.
  - Q19: the same `5` and `7` for `names.py`; `names.py` has 2 functions.
- Ambiguous-symbol failure: seen in the tricky runs below.

## Tricky case: `label` matches two symbols

`scopes.py` defines `Alpha.label` at line 2 (returns `alpha-label`) and
`Beta.label` at line 7 (returns `beta-label`).

- Q14 with the file name included (`... in scopes.py?`) returns the file
  inventory: `0 top-level functions; 2 class(es): Alpha (line 1), Beta
  (line 6)`. It does not name `label`, does not say the name appears
  twice, and does not answer a return value.
- T01 (`What does label return in the repo?`) and T02 (`Where is label
  defined in the repo?`) return at all five levels in both modes:

```
Alpha.label is defined in scopes.py at line 2: def label(self):.
```

It silently picks the first match (`Alpha.label`) and omits `Beta.label`
(line 7). It does not say which one or that the name is ambiguous. It
guesses the first match instead. No invented return value appears, but
the single-definition answer is wrong as an answer to a name with two
matches.

## Grounding and voices

All answers are grounded in real file reads at every level. The replies
contain correct real values for line counts (`maths.py` 10, `names.py` 6,
`scopes.py` 8, `README.md` 7, `long_line.txt` 1, `empty.txt` 0,
`unicode.txt` 1), function names and line numbers, class names and line
numbers, README first line, UTF-8 text, and empty status. No network call
was needed; broken proxies did not affect runs.

The five voices stay consistent with each other and add no level-specific
falsehood: every level returns the same core body (MAX uppercase), so all
five voices share the same accuracy and the same misses. Voice style is
not the source of error; the missing/short-circuited answer logic is.

## Source references

- Early explicit-file branch returns the generic file description before
  question-specific handling: `naroth/naroth_cli/repo_answers.py:465-467`
  (description at `:326-359`).
- Function count uses whole-repo totals, ignoring the named file:
  `repo_answers.py:407-409`.
- Ambiguous symbol lookup picks `symbol_hits[0]`:
  `repo_answers.py:515` (symbol collection around `:500-514`).
- Long first line is clipped to 140 characters:
  `repo_answers.py:352` (`_clip` at `:105`).
- The empty-file question falls through to the generic file list:
  `repo_answers.py:575-587`.

## Readiness

Previous baseline: **962/1000**. Using the prior CLI audit scale of `-8`
per distinct defect:

1. Explicit file name short-circuits to a generic file summary instead of
   the asked return value, config value, section heading, or method
   return: **-8**.
2. Function-count questions ignore the named file and return whole-repo
   counts: **-8**.
3. Ambiguous symbol name silently resolves to the first match and hides
   the second definition: **-8**.
4. Long-line clipping at 140 characters hides the last word in Q11:
   **-8**.
5. Empty-file question falls through to a file list and never identifies
   the empty file: **-8**.

**922/1000** (`962 - 8×5 = 962 - 40 = 922`).

## What could not be verified

- Real color/TTY animation rendering; all runs used `--plain`.
- Packet-level network isolation; broken proxies and source inspection
  were used, not a packet capture.
- Files or questions outside this fixture; this audit is bounded to the
  20 pre-written questions and 2 supplemental tricky prompts.
- A non-ASCII filename test; only non-ASCII file content was tested.
