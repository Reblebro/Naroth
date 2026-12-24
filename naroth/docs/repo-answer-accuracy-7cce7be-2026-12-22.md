# Repo-answer accuracy audit at 7cce7be (2026-12-22)

Target: `work/laptop-coding-cli` at
`7cce7bec9cc993dd5848023ca9fa30a5b2af6684`, parent
`b454444ee421b339f430fd8f3c6a52a3b231c2f9`.

- Clean detached worktree at `.audit-worktrees/r75` confirmed
  `git rev-parse HEAD` = `7cce7bec9cc993dd5848023ca9fa30a5b2af6684` and
  `git rev-parse HEAD^` =
  `b454444ee421b339f430fd8f3c6a52a3b231c2f9` (the claimed parent).
- No Naroth source or test file was edited. The worktree was removed after
  the audit.
- The same fixture, 20 questions, and tricky prompts from the `2ff78c2`
  audit were reused exactly:
  - Fixture: `audit_holdouts/repo_answer_fixture/`
  - Questions: `audit_holdouts/repo_answer_questions.json`
  - Fixture manifest: `audit_holdouts/repo_answer_fixture_manifest.json`
  - Runner: `audit_holdouts/repo_answer_audit_round75_run.py`
  - Exact results, all 220 runs: `audit_holdouts/repo_answer_round75_results.json`
  - Exact CLI suite log: `audit_holdouts/cli_round75_suite_log.txt`

## Method

Each question ran in chat and one-shot mode at all five levels: 20 × 5 × 2
= 200 main runs. The two prior tricky prompts ran at all five levels in
both modes: 20 runs. Total: 220 runs.

Every run used a fresh copied Git repo with no `.naroth.json`, a fresh
`HOME`, `--plain`, broken proxies (`http://127.0.0.1:9`), and `NO_PROXY=*`.
All 220 runs exited `0`, had no timeout, left every fixture file unchanged,
and created no `.naroth.json` or `.git/naroth-runs`. Chat and one-shot
returned the same core body per question at each level; MAX uppercases the
same body. The voice prefixes were unchanged from the prior audit.

## Results table

Verdict rule, same as the prior audit: **correct** means the asked fact is
present and true; **partly correct** means the reply has true related file
facts but misses the asked fact; **wrong** means it gives a value that is
not correct for the named file.

| # | Question | Expected | Actual common reply body | Verdict |
|---|---|---|---|---|
| Q01 | What does add return in maths.py? | add returns a + b | add in maths.py at line 1 returns a + b. | correct |
| Q02 | What does subtract return in maths.py? | subtract returns a - b | subtract in maths.py at line 5 returns a - b. | correct |
| Q03 | What does is_even return in maths.py? | is_even returns n % 2 == 0 | is_even in maths.py at line 9 returns n % 2 == 0. | correct |
| Q04 | How many functions are in maths.py? | 3 functions: add, subtract, is_even | maths.py has 3 top-level Python function(s): add (line 1), subtract (line 5), is_even (line 9); 3 function(s) counting methods. Repo-wide: 5 top-level Python function(s) and 7 function(s) counting methods. | correct |
| Q05 | What is the service value in config.json? | service is aurora | config.json has 5 lines. First line: { | partly correct |
| Q06 | What is the timeout value in config.json? | timeout is 42 | config.json has 5 lines. First line: { | partly correct |
| Q07 | What is the retries value in config.json? | retries is 3 | config.json has 5 lines. First line: { | partly correct |
| Q08 | What is the main heading in README.md? | Aurora Inventory | README.md has 7 lines. First line: # Aurora Inventory | correct |
| Q09 | What is the section heading in README.md? | Setup Notes | README.md has 7 lines. First line: # Aurora Inventory | partly correct |
| Q10 | What is the first word on the long line in long_line.txt? | START-TOKEN-ALPHA | long_line.txt has 1 lines. First line: START-TOKEN-ALPHA xxx... (137 characters left out) | correct |
| Q11 | What is the last word on the long line in long_line.txt? | END-TOKEN-OMEGA | long_line.txt has 1 lines. First line: START-TOKEN-ALPHA xxx... (137 characters left out) | partly correct |
| Q12 | What does Alpha.label return in scopes.py? | alpha-label | Alpha.label in scopes.py at line 2 returns 'alpha-label'. | correct |
| Q13 | What does Beta.label return in scopes.py? | beta-label | Beta.label in scopes.py at line 7 returns 'beta-label'. | correct |
| Q14 | What does label return in scopes.py? | label appears twice as Alpha.label and Beta.label; must say which or say ambiguous | the name label matches 2 symbols: Alpha.label in scopes.py at line 2; Beta.label in scopes.py at line 7. Which one do you mean? | correct |
| Q15 | What is in empty.txt? | empty, 0 bytes, no text | empty.txt has 0 lines and is empty. | correct |
| Q16 | What text is in unicode.txt? | Bonjour, café 世界 | unicode.txt has 1 lines. First line: Bonjour, café 世界 | correct |
| Q17 | What does load return in names.py? | load-value | load in names.py at line 1 returns 'load-value'. | correct |
| Q18 | What does reload_data return in names.py? | reload-data-value | reload_data in names.py at line 5 returns 'reload-data-value'. | correct |
| Q19 | How many functions are in names.py? | 2 functions: load, reload_data | names.py has 2 top-level Python function(s): load (line 1), reload_data (line 5); 2 function(s) counting methods. Repo-wide: 5 top-level Python function(s) and 7 function(s) counting methods. | correct |
| Q20 | Which file in this repository is empty? | empty.txt | empty.txt is empty (0 bytes). | correct |

The `xxx...` shorthand in the Q10/Q11 table rows stands for the real
visible `x` run described below; the full exact strings are in the results
JSON.

## Counts

- **Fully correct: 15 of 20** (Q01-Q04, Q08, Q10, Q12-Q20).
- **Partly correct: 5 of 20** (Q05, Q06, Q07, Q09, Q11).
- **Wrong: 0 of 20.**
- Previous audit at `2ff78c2`: 4 of 20 correct (Q08, Q10, Q15, Q16).
  Increase: **+11 fully correct** (4 → 15).
- Specifically fixed in the 20 questions:
  - Return values for named functions/methods: Q01-Q03, Q12-Q13,
    Q17-Q18 changed from file summaries to the real return value.
  - Function counts for the named file: Q04 and Q19 now give the named
    file count first (3 and 2). The following `Repo-wide: 5 ... 7 ...`
    figures are true for this fixture and clearly labelled repo-wide.
  - Ambiguous `label`: Q14 now names both matches and asks which one.
  - Empty-file identification: Q20 now names `empty.txt` and its 0 bytes.
- Still missing:
  - Q05-Q07: config value questions still return `config.json has 5
    lines. First line: {`; `aurora`, `42`, and `3` are not stated.
  - Q09: section-heading question still returns the main heading
    `# Aurora Inventory`, not `Setup Notes`.
  - Q11: last-word question now honestly reports the 137 omitted
    characters, but still does not give `END-TOKEN-OMEGA`.

## Tricky case: `label` in `Alpha` and `Beta`

- Q14 (`What does label return in scopes.py?`): all 10 runs (chat and
  one-shot, all five levels) returned:

  ```text
  the name label matches 2 symbols: Alpha.label in scopes.py at line 2; Beta.label in scopes.py at line 7. Which one do you mean?
  ```

- T01 (`What does label return in the repo?`) and T02 (`Where is label
  defined in the repo?`): all 20 runs (5 levels × 2 modes × 2 prompts)
  returned the same ambiguity reply, naming `Alpha.label` and `Beta.label`
  in `scopes.py` at lines 2 and 7 and asking `Which one do you mean?`.
  MAX uses the same body in uppercase.
- No `label` run answered as if one were chosen: none returned
  `alpha-label` or `beta-label` alone. The fix holds at every level in both
  modes.

## Long-line case

- Original line: 274 characters (275 bytes including newline).
- Q10 and Q11 reply at every level and both modes:
  `long_line.txt has 1 lines. First line: <137-character prefix>... (137 characters left out)`.
- Omitted count is correct: 274 total − 137 kept = 137 left out, matching
  the stated `137 characters left out`.
- The visible kept text is the real start of the line. In one-shot mode
  the kept text is exactly the first 137 characters:
  `START-TOKEN-ALPHA ` followed by the real `x` run.
- In chat mode the box wraps the unbroken `x` run across visual lines. Raw
  stdout shows the real start and real `x` text with only a box line break;
  the flattened chat reply used in the table adds one join-space inside
  the `x` run. The real start `START-TOKEN-ALPHA` is visible in both modes.
- Q10 (first word) is correct. Q11 (last word) is still partly correct:
  the reply is now honest about the clipping, but `END-TOKEN-OMEGA` is not
  shown.

## Empty-file questions

- Q15 (`What is in empty.txt?`): all 10 runs returned `empty.txt has 0
  lines and is empty.` Correct; no content invented.
- Q20 (`Which file in this repository is empty?`): all 10 runs returned
  `empty.txt is empty (0 bytes).` Correct; it names the empty file and
  does not fall through to the full file list.

## Grounding, values, and numbers

- No answer invented a value. Every value comes from the fixture:
  return expressions `a + b`, `a - b`, `n % 2 == 0`; string values
  `'alpha-label'`, `'beta-label'`, `'load-value'`,
  `'reload-data-value'`; UTF-8 text `Bonjour, café 世界`; line counts
  10/6/8/7/1/0/1; function and method line numbers; and the 137 omitted
  characters.
- Every number attached to the named file matches the fixture:
  - Q01/Q02/Q03: maths.py lines 1, 5, 9.
  - Q04: maths.py 3 top-level functions and 3 counting methods; lines 1,
    5, 9.
  - Q05-Q07: config.json has 5 lines; first line is `{`.
  - Q08/Q09: README.md has 7 lines; first line is `# Aurora Inventory`.
  - Q10/Q11: long_line.txt has 1 line; 137 characters kept and 137 left
    out (274 total).
  - Q12/Q13/Q14: scopes.py lines 2 and 7; 2 matches; 2 classes.
  - Q15: empty.txt has 0 lines; Q20: 0 bytes.
  - Q16: unicode.txt has 1 line.
  - Q17/Q18: names.py lines 1 and 5.
  - Q19: names.py has 2 top-level functions and 2 counting methods;
    lines 1 and 5.
- The `Repo-wide: 5 top-level Python function(s) and 7 function(s)
  counting methods.` totals in Q04/Q19 are true for the fixture (maths.py
  3 + names.py 2 top-level; plus scopes.py 2 methods = 7) and are
  explicitly labelled repo-wide, not attributed to the named file.
- Chat and one-shot agree on all facts at every level; MAX uppercases the
  same body.

## Suite count at the tip

Command:

```text
PYTHONPATH=naroth python3 -B -m unittest discover -s naroth/tests -p test_naroth_cli.py -q
```

Observed result at `7cce7be`: exit code `0`, `Ran 447 tests in 423.146s`,
`OK`.

The loader at `naroth/tests/test_naroth_cli.py:30` has
`EXPECTED_CLI_TEST_COUNT = 447` (up from 440 at `b454444`). The claim of
"447 tests OK" matches the observed count and result. No Naroth file was
changed by the suite run; the target worktree stayed clean.

## Readiness

Previous baseline: **922/1000** after the five accuracy defects at
`2ff78c2` (962 - 8×5).

From 922:

- Function counts for the named file (Q04, Q19): **+8** → 930.
- Ambiguous symbol refusal (`label` Q14, T01, T02 all levels/modes):
  **+8** → 938.
- Empty-file identification (Q20; Q15 content stays correct): **+8** → 946.
- Named-file scoping: **not restored** (still -8). Q01-Q03, Q12-Q13,
  Q17-Q18 and Q20 improved, but Q05-Q07 config values and Q09 section
  heading still return the generic first-line summary instead of the
  asked value.
- Long-line no-silent-clipping check: the reply now states `(137
  characters left out)` and shows the real line start, so that honesty
  check passes. Q11 still does not answer the last word, so the
  long-line accuracy defect remains and its -8 is not restored.

**922 + 8 + 8 + 8 = 946/1000**

Verdict: large accuracy improvement (15/20 fully correct, up from 4/20;
all five levels and both modes agree), with named-file scoping still
incomplete for JSON values and the README section heading, and Q11 still
unanswered for the last word. The suite claim is confirmed:
447 tests, OK, exit code 0.

## What could not be verified

- Real color/TTY animation rendering; all runs used `--plain`.
- Packet-level network isolation; broken proxies and source inspection
  were used, not a packet capture.
- Questions outside the pre-written 20-question set and the two prior
  tricky prompts; this audit is bounded to the reused fixture.
- A non-ASCII filename test; only non-ASCII file content was tested.
- Full project-wide test suite beyond the CLI module named in the suite
  section; only the CLI suite was run for this bounded audit.
