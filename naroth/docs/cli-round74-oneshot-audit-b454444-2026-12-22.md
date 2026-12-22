# CLI round 74 one-shot audit at b454444 (2026-12-22)

Target: `work/laptop-coding-cli` at
`b454444ee421b339f430fd8f3c6a52a3b231c2f9`, parent
`2ff78c24f5c60ec93f59aaf503a092e88adeb0ef`.

- Clean detached worktree at `.audit-worktrees/r74os` confirmed
  `git rev-parse HEAD` = `b454444ee421b339f430fd8f3c6a52a3b231c2f9` and
  `git rev-parse HEAD^` =
  `2ff78c24f5c60ec93f59aaf503a092e88adeb0ef`.
- The worktree was removed after the audit. No worker branch or source/test
  file was edited.
- Exact one-shot results: `audit_holdouts/cli_round74_oneshot_results.json`.
- Runner: `audit_holdouts/cli_round74_oneshot_run.py`.
- Chat comparison source: `audit_holdouts/cli_round74_results.json`, the
  exact chat runs from the prior audit at this same commit and fixture.

## Method

Four prompts ran in one-shot `-p` mode at all five levels: 20 real runs.
Every run used a fresh copied Git repo, a fresh `HOME`, `--plain`, no
`.naroth.json`, and broken proxies (`http://127.0.0.1:9`). The command was:

```
bin/naroth --repo <temp-repo> --level <level> --plain -p "<prompt>"
```

The fixture had `notes.txt` (`Launch code: ORBIT-42` / `Owner: Ada`) and
`hello.py` (`def hello():` / `    return 'old'`), with no other files and no
`.naroth.json`.

All 20 runs exited with the expected code (`0` for the three repo
questions, `4` for the change request), had no timeout, left all files
unchanged, and created no `.naroth.json` or `.git/naroth-runs`. No run
had a traceback or raw config exception text.

## Findings

### 1. Missing file: PASS

Prompt: `What is in missing-plan.md?`

One-shot exits `0`, writes the level-voice reply to stdout, and leaves
stderr empty. All five levels say the file is missing, name
`missing-plan.md`, and do not return a repo listing or invented content:

- Simple: `Repo check: the file missing-plan.md is missing from this repository.`
- Smart: `I checked the repo: the file missing-plan.md is missing from this repository.`
- Super: `Dug through the repo: the file missing-plan.md is missing from this repository.`
- Ultra: `Repository inspection: the file missing-plan.md is missing from this repository.`
- MAX: `MAX INSPECTED THE REPO: THE FILE MISSING-PLAN.MD IS MISSING FROM THIS REPOSITORY.`

### 2. Near-match file: PASS

Prompt: `What is in note.txt?` (`notes.txt` exists).

One-shot exits `0`, writes stdout, and leaves stderr empty. All five levels
say `note.txt` is missing and list only the name `notes.txt` as a near
match. No reply contains `ORBIT-42`, `Launch code`, or other `notes.txt`
content:

- Simple: `Repo check: the file note.txt is missing from this repository. Near matches: notes.txt.`
- Smart: `I checked the repo: the file note.txt is missing from this repository. Near matches: notes.txt.`
- Super: `Dug through the repo: the file note.txt is missing from this repository. Near matches: notes.txt.`
- Ultra: `Repository inspection: the file note.txt is missing from this repository. Near matches: notes.txt.`
- MAX: `MAX INSPECTED THE REPO: THE FILE NOTE.TXT IS MISSING FROM THIS REPOSITORY. NEAR MATCHES: NOTES.TXT.`

### 3. Change request with no config: PASS

Prompt: `Change hello.py to print hello world.`

One-shot exits `4`, writes nothing to stdout, and writes one stderr line
with the exact config path and the level-voice reply. `hello.py` stays
byte-identical. There is no traceback and no raw config exception text.

- Simple: `naroth: error: This task needs a usable .naroth.json, but it is missing at <repo>/.naroth.json. Add one at the repo root and try again.`
- Smart: `naroth: error: I can't run that task without a usable .naroth.json, and it's missing at <repo>/.naroth.json. Add one at the repo root and try again.`
- Super: `naroth: error: No usable .naroth.json at <repo>/.naroth.json, so I can't run that task yet. Add one at the repo root and try again.`
- Ultra: `naroth: error: A task or test run needs a usable .naroth.json; it is missing at <repo>/.naroth.json. Add one at the repo root and try again.`
- MAX: `naroth: error: MAX NEEDS A USABLE .NAROTH.JSON TO RUN A TASK. IT IS MISSING AT <repo>/.naroth.json. ADD ONE AT THE REPO ROOT AND TRY AGAIN.`

MAX is all capitals except the exact lower-case path (and the standard
`naroth: error: ` prefix).

### 4. Existing file next to a missing one: PASS

Prompt: `What is the launch code in notes.txt?`

One-shot exits `0`, writes stdout, and leaves stderr empty. All five levels
answer from real `notes.txt` content and include `ORBIT-42`; MAX is
uppercase:

- Simple: `Repo check: notes.txt has 2 lines. First line: Launch code: ORBIT-42`
- MAX: `MAX INSPECTED THE REPO: NOTES.TXT HAS 2 LINES. FIRST LINE: LAUNCH CODE: ORBIT-42`

## Chat vs one-shot comparison

I compared each one-shot reply with the saved exact chat reply for the
same prompt and level at this same commit. The saved chat runs used the
same fixture and conditions. For the change request, I normalized each
temporary repo's exact config path to `<repo>/.naroth.json` and removed
the one-shot `naroth: error: ` transport prefix before comparing bodies.

- Missing file (O1): all five level bodies match the chat reply exactly;
  both modes exit `0`.
- Near match (O2): all five level bodies match the chat reply exactly;
  both modes exit `0`.
- Change request (O3): all five level-voice bodies match the chat reply
  exactly after removing the one-shot `naroth: error: ` prefix and
  normalizing the temporary path. The differences are transport and exit
  status:
  - Chat prints the level-voice reply as a normal reply box on stdout with
    no `naroth: error: ` prefix and exits `0`.
  - One-shot prints one line to stderr with the `naroth: error: ` prefix
    and exits `4`; stdout is empty.
- Existing file (O4): all five level bodies match the chat reply exactly;
  both modes exit `0`.

The five voices are distinct for every prompt (after removing voice
prefixes, the underlying fact is the same at all levels; MAX is uppercase).
All 20 one-shot bodies matched their matching chat bodies after
normalization.

## Summary table

Chat reply below is the exact box content from the prior audit at this
commit; one-shot reply is stdout for O1/O2/O4 and stderr for O3. `<repo>`
stands for the temporary repo path; every actual run contained its exact
path.

| Prompt | Level | Chat reply | One-shot reply | Result |
|---|---|---|---|---|
| O1 `What is in missing-plan.md?` | all 5 | `Repo check: the file missing-plan.md is missing from this repository.` (other voices with level prefix; MAX uppercase) | Same level-voice text on stdout; exit 0; stderr empty | PASS |
| O2 `What is in note.txt?` | all 5 | `Repo check: the file note.txt is missing from this repository. Near matches: notes.txt.` (other voices; MAX uppercase) | Same level-voice text on stdout; exit 0; stderr empty; names only, no content | PASS |
| O3 `Change hello.py to print hello world.` | all 5 | `This task needs a usable .naroth.json, but it is missing at <repo>/.naroth.json. Add one at the repo root and try again.` (other voices; MAX uppercase except path); boxed stdout; exit 0 | Same level-voice body on stderr with `naroth: error: ` prefix and exact path; exit 4; stdout empty; `hello.py` unchanged; no traceback | PASS |
| O4 `What is the launch code in notes.txt?` | all 5 | `Repo check: notes.txt has 2 lines. First line: Launch code: ORBIT-42` (other voices; MAX uppercase) | Same level-voice text on stdout; exit 0; stderr empty | PASS |

## Readiness

Previous baseline: **938/1000**.

All four one-shot checks pass at all five levels. No new defect was found,
and the existing chat comparison shows the level-voice answer bodies agree
after path normalization and the standard one-shot error prefix. The only
difference is that one-shot reports the config block through stderr with
`naroth: error: ` and exit `4`, while chat reports it as a reply box with
exit `0`.

**938/1000** (`938 + 0 = 938`).

## What could not be verified

- Chat was not re-run in this job; the comparison uses the exact chat
  results saved from the prior audit at the same commit and fixture.
- Real color/TTY animation paths; all 20 one-shot runs used `--plain`.
- Packet-level network isolation; broken proxies and source inspection
  were used, not a packet capture.
- Missing paths with directory components; only root-relative file names
  were tested.
- One-shot `--json` output for these prompts was not tested.
- `self-test` and the complete regression gate were not re-run in this
  small round.
