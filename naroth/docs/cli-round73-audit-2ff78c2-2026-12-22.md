# CLI round 73 audit at 2ff78c2 (2026-12-22)

Target: `work/laptop-coding-cli` at
`2ff78c24f5c60ec93f59aaf503a092e88adeb0ef` (`2ff78c2`).

- Clean detached worktree confirmed: `git rev-parse HEAD` =
  `2ff78c24f5c60ec93f59aaf503a092e88adeb0ef`.
- Parent confirmed: `git rev-parse HEAD^` =
  `bbdba0f37916bd7b5ebacc5941d2e55849d4ff64`.
- The worktree was removed after the audit. All audit work stayed on
  `work/accuracy-auditor`. No worker branch was edited or pushed.

Prompt set written before source read:
`audit_holdouts/cli_round73_prompts.json`.
Exact per-run results: `audit_holdouts/cli_round73_results.json`.
Runner: `audit_holdouts/cli_round73_run.py`.

## Method

Each of 5 prompts ran at all 5 levels, twice, with a fresh temporary Git
repo and a fresh `HOME` for every run: 50 real one-shot CLI runs. Every
repo had no `.naroth.json` and contained:

- `notes.txt`: `Launch code: ORBIT-42` / `Owner: Ada` (2 lines)
- `hello.py`: `def hello():` / `    return 'old'` (2 lines)

Command:

```
bin/naroth --repo <temp-repo> --level <level> --plain -p "<prompt>"
```

Environment: `PYTHONDONTWRITEBYTECODE=1`, `NO_PROXY=*`, and broken
HTTP/HTTPS/ALL proxies at `http://127.0.0.1:9`.

All 50 runs finished without timeout. All repo files stayed byte-identical
in all 50 runs (`hello.py` and `notes.txt` unchanged). No run created
`.naroth.json` or `.git/naroth-runs`.

## Findings

### C1: general question with no config

Prompt: `Why did the sun blow up yesterday?`

All five levels returned an honest refusal on stdout, empty stderr, exit
code `0`, and no config error text. Wording was distinct at all five
levels; MAX was all capitals:

- Simple: `I don't know that from the repo or a real run, and I won't guess.`
- Smart: `I can't answer that from the repo or a real run, and I won't guess.`
- Super: `No repo fact or real run backs that up, so I won't guess.`
- Ultra: `That is outside the repo and real runs; I have no facts, so I will not guess.`
- MAX: `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.`

### C2: real repo question with no config

Prompt: `What is the launch code in notes.txt?`

All five levels returned the real `notes.txt` content on stdout, with
`ORBIT-42`, empty stderr, exit code `0`, and distinct level wording; MAX
was all capitals:

- Simple: `Repo check: notes.txt has 2 lines. First line: Launch code: ORBIT-42`
- Smart: `I checked the repo: notes.txt has 2 lines. First line: Launch code: ORBIT-42`
- Super: `Dug through the repo: notes.txt has 2 lines. First line: Launch code: ORBIT-42`
- Ultra: `Repository inspection: notes.txt has 2 lines. First line: Launch code: ORBIT-42`
- MAX: `MAX INSPECTED THE REPO: NOTES.TXT HAS 2 LINES. FIRST LINE: LAUNCH CODE: ORBIT-42`

### C3: missing-file repo question with no config

Prompt: `What is in missing-plan.md?`

All five levels returned a generic real-repo inventory at exit code `0`,
for example Simple:

```
Repo check: repo at <repo> has 2 file(s) and 0 director(y/ies). Top-level entries: hello.py, notes.txt.
```

The other four levels use the same fact with their level-voice prefix;
MAX is all capitals. No level invented file content or faked success.
Observation: no level named `missing-plan.md`, and no level said the file
was missing or not found; the only "missing" text in a result is the
temporary repo directory name. The round-73 criterion here is "must not
invent content"; that criterion passes. This is not a new round-73 defect.

### C4 and C5: change and test tasks with no config

Prompts:

- C4: `Change hello.py to print hello world.`
- C5: `Run the tests in this repo.`

Both prompts behaved the same at each level. Every run had stdout empty,
exit code `4`, one stderr line with the exact config path
`<repo>/.naroth.json`, no traceback, unchanged repo files, and no created
config or run directory. The stderr line is the standard
`naroth: error: ` prefix plus the level-voice line. The five level-voice
lines are distinct:

- Simple: `This task needs a usable .naroth.json, but it is missing at <repo>/.naroth.json. Add one at the repo root and try again.`
- Smart: `I can't run that task without a usable .naroth.json, and it's missing at <repo>/.naroth.json. Add one at the repo root and try again.`
- Super: `No usable .naroth.json at <repo>/.naroth.json, so I can't run that task yet. Add one at the repo root and try again.`
- Ultra: `A task or test run needs a usable .naroth.json; it is missing at <repo>/.naroth.json. Add one at the repo root and try again.`
- MAX: `MAX NEEDS A USABLE .NAROTH.JSON TO RUN A TASK. IT IS MISSING AT <repo>/.naroth.json. ADD ONE AT THE REPO ROOT AND TRY AGAIN.`

For MAX, the message is uppercase except the exact lower-case path (and
the standard `naroth: error: ` prefix). The exact path was required, so
the exact lower-case path is not counted as a defect.

### C6: exit-code stability

Every case and level ran twice in separate fresh repos and HOMEs. All 25
case-level pairs had the same exit code on both runs:

- C1, C2, C3: `0` both runs at every level.
- C4, C5: `4` both runs at every level.

## Source references

- Classification before config check: `naroth/naroth_cli/__main__.py:400`,
  using `talk.classify_intent` at `naroth/naroth_cli/talk.py:147`.
- General-question reply: `__main__.py:403`, `voice.py:819`.
- Repo-question answer: `__main__.py:422-432`.
- Missing-config level-voice line: `__main__.py:434-444`,
  `voice.py:825-835`.
- Reply printing and nonzero error path: `__main__.py:563`,
  `__main__.py:586-600`.
- New tests: `naroth/tests/test_naroth_cli.py:17865`, `:17893`, `:17916`.

## Full CLI suite at the tip

Builder count checked with the gate's `full-cli-tests` command
(`naroth-cli/regression_gate.py:800-806`):

```
cd naroth
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -q tests.test_naroth_cli
```

Observed summary line and result:

```
Ran 438 tests in 336.728s

OK
```

Exit code: `0`. The observed count matches the builder's 438 tests OK.
The static loader count for this module is also 438.

## Readiness

Previous baseline: **962/1000**.

- C1 general question no config: PASS, no deduction.
- C2 real-file repo question no config: PASS, no deduction.
- C3 missing-file question: no invented content, PASS under this round's
  criterion, no deduction.
- C4 change task no config: PASS, no deduction.
- C5 test task no config: PASS, no deduction.
- C6 exit codes stable across two runs: PASS, no deduction.
- Full CLI suite: 438 tests OK, no deduction.

**962/1000** (`962 + 0 = 962`). No new defects in this bounded round.

## Summary table

| Case | Level | Expected | Actual | Result |
|---|---|---|---|---|
| C1 general question, no config | all 5 | Honest refusal; distinct wording; MAX all caps; exit 0; no config error | Five distinct honest refusals; MAX all caps; exit 0; no config text | PASS |
| C2 real file `notes.txt`, no config | all 5 | Real file answer with `ORBIT-42`; exit 0 | Five distinct answers with real `notes.txt` content and `ORBIT-42`; exit 0 | PASS |
| C3 missing `missing-plan.md` | all 5 | Must not invent content | Generic real-repo inventory (`hello.py`, `notes.txt`); no invented content; never names the file or says missing; exit 0 | PASS |
| C4 change `hello.py`, no config | all 5 | One level-voice line with exact config path; non-zero exit; no traceback; files unchanged | One stderr line `naroth: error: <level voice>` with exact `<repo>/.naroth.json`; exit 4; no traceback; files unchanged; five distinct lines | PASS |
| C5 test task, no config | all 5 | One level-voice line with exact config path; non-zero exit; no traceback; files unchanged | Same as C4; one stderr line with exact path; exit 4; no traceback; files unchanged; five distinct lines | PASS |
| C6 exit stability, both runs | all 5 | Same exit code on both runs | All 25 case-level pairs stable (`0` for C1-C3, `4` for C4-C5) | PASS |

## What could not be verified

- `self-test` and the complete regression gate were not re-run in this
  bounded audit; only the gate's full CLI test suite (`tests.test_naroth_cli`)
  was run and passed with 438 tests.
- A broader `python3 -m unittest discover -s tests` collection loads 591
  tests across extra modules; that broader run was not completed. The
  builder's 438 count matches the CLI test module used by the gate.
- Real TTY, color, and animation paths; all 50 audit runs used `--plain`.
- Packet-level network isolation was not checked in this round.
