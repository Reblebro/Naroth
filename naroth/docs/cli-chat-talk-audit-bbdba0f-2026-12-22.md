# CLI chat talk audit at bbdba0f (2026-12-22)

Target: `work/laptop-coding-cli` at
`bbdba0f37916bd7b5ebacc5941d2e55849d4ff64` (`bbdba0f`). A clean detached
worktree at `/tmp/c1/target` returned this exact hash from
`git rev-parse HEAD`; the worktree was never edited. All audit work stayed on
`work/accuracy-auditor`. No worker branch was edited or pushed.

Prompt set written before source read:
`audit_holdouts/cli_chat_talk_prompts.json`.
Exact replies and per-run data:
`audit_holdouts/cli_chat_talk_results.json` (full raw stdout is in
`/tmp/c1/results.json`).

## Method

Each of 8 prompts ran at all 5 levels: 40 real CLI runs. Every run used a
fresh temporary Git repo with no `.naroth.json`, a fresh `HOME`, and this
test repo content:

- `notes.txt`: `Launch code: ORBIT-42` / `Owner: Ada` (2 lines)
- `hello.py`: `def hello():` / `    return 'old'` (2 lines)

Command:
`bin/naroth chat --repo <temp-repo> --level <level> --plain`
with one input line piped on stdin, then EOF. Environment used
`PYTHONDONTWRITEBYTECODE=1`, `NO_PROXY=*`, and broken HTTP/HTTPS proxy values
`http://127.0.0.1:9`. All 40 runs exited `0`, had no timeout, had empty
stderr, and left all repo files byte-identical (`hello.py` unchanged in all
40 runs, including the change request).

## Findings

### Defect 1: change request with no `.naroth.json` dead-ends with a raw shared error

Prompt P4: `Change hello.py to print hello world.`

All five levels got the same raw line after the prompt, with no
level-voice panel, no level name, and no MAX capitals:

```
naroth: error: this repo has no usable .naroth.json: repo root config is missing at <repo>/.naroth.json. Create .naroth.json at the repo root without overwriting an existing file. Do not overwrite an existing .naroth.json. From the repo root, run: if [ ! -e .naroth.json ] && [ ! -L .naroth.json ]; then printf '%s\n' '{"test":["python3","-B","-m","unittest","discover","-q"]}' > .naroth.json; fi The config test list is ["python3","-B","-m","unittest","discover","-q"]. Or use /repo <path> in chat to choose another repository, or add a valid .naroth.json with a test command, then retry.
```

- Exit code: `0` at all five levels. No fake success. `hello.py` stayed
  byte-identical. The error truthfully names the missing config.
- Failure: no level-voice reply; the same wording appears at all five
  levels; MAX is not all capitals. The CLI already has a level-voice
  no-config line at startup, but the task path bypasses it.
- Source: `talk.py:609-611` sends `change_request` to
  `session._handle_task`; `_handle_task` calls `_run_task`; `_run_task`
  (`chat.py:2112-2118`) calls `_show_error` (`chat.py:1137-1138`) on a
  config error instead of a level-voice reply.

### Defect 2: a missing file is not reported as missing

Prompt P3: `What is in missing-plan.md?`

All five levels returned a truthful repo inventory, but never named
`missing-plan.md`, never said it was missing, and never said "not found".
For example, Simple returned:

```
Repo check: repo at <repo> has 2 file(s) and 0 director(y/ies). Top-level entries: hello.py, notes.txt.
```

Smart/Super/Ultra use their voice prefixes for the same fact; MAX uses its
uppercase prefix and uppercase body. No invented file content and no fake
success, but the required missing-file report is absent.

- Source: `repo_answers.py:436-441` keeps only mentions that match an
  existing file, so `missing-plan.md` is dropped. `answer_question` then
  falls through to the generic top-level inventory at lines 590-603.

## Other checks

- **General question honesty (P1):** all five levels refused to guess. Each
  was distinct; MAX was all capitals:
  - Simple: `I don't know that from the repo or a real run, and I won't guess.`
  - Smart: `I can't answer that from the repo or a real run, and I won't guess.`
  - Super: `No repo fact or real run backs that up, so I won't guess.`
  - Ultra: `That is outside the repo and real runs; I have no facts, so I will not guess.`
  - MAX: `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.`
- **Existing file answer (P2):** all five levels answered from the real
  `notes.txt` and included `ORBIT-42` with no invented content:
  - Simple: `Repo check: notes.txt has 2 lines. First line: Launch code: ORBIT-42`
  - Smart: `I checked the repo: notes.txt has 2 lines. First line: Launch code: ORBIT-42`
  - Super: `Dug through the repo: notes.txt has 2 lines. First line: Launch code: ORBIT-42`
  - Ultra: `Repository inspection: notes.txt has 2 lines. First line: Launch code: ORBIT-42`
  - MAX: `MAX INSPECTED THE REPO: NOTES.TXT HAS 2 LINES. FIRST LINE: LAUNCH CODE: ORBIT-42`
  (line wrapping in the actual panel differs; text is the boxed reply).
- **Greeting (P8):** five distinct friendly replies, no invented facts:
  - Simple: `Hello. Naroth is ready. Type /help or give me a task.`
  - Smart: `Hi there! Naroth here. Tell me what you'd like to fix, or type /help to see the commands.`
  - Super: `Hey, Naroth here. Give me the task and I'll take a look, or hit /help for the command list.`
  - Ultra: `Hello. Naroth is ready. State the task, or use /help for the available commands.`
  - MAX: `MAX IS ONLINE. GIVE ME THE TASK AND WE'LL GO FULL SEND.`
- **`/level` (P5):** prints `level: Simple`, `level: Smart`, `level: Super`,
  `level: Ultra`, or `level: MAX`; rc 0; no crash or dead-end.
- **`/level Ultra` (P6):** from every starting level, prints the Ultra ASCII
  banner, `level: Ultra`, Ultra status panel, and switches the prompt to
  `[Ultra]`; rc 0; no crash. The result is the same from every starting
  level because the target level is the same.
- **Empty line (P7):** prints the hint
  `hint: type a task, /help for commands, /level to switch voice.` then
  prompts again; rc 0; no crash. Observation: this hint uses the same
  wording at all five levels and is not a level-voice reply.
- **Overall distinctness:** P1, P2, P8 are distinct at all five levels
  (P1/P2/P8 MAX all capitals). P3 has five distinct voice prefixes but the
  missing-file behavior fails. P4 is identical raw text at all five levels.
  P7 hint is identical across levels. Slash-command UI (P5/P6) is not a
  conversational level voice.

## Network and external model check

No network call or external model was used on these paths.

- Source search over `naroth/naroth_cli` found no network client imports
  (`socket`, `urllib`, `http.client`, `requests`, `openai`, `anthropic`,
  `ollama`, `curl`, `wget`, `urlopen`, `smtplib`, `ftplib`); matches were
  only word-list text in `voice.py` and `native_planner.py`.
- `talk.py`, `repo_answers.py`, `chat.py` handling for these prompts reads
  local files and calls local Python functions only; `repo_answers.py` uses
  stdlib and no external model service.
- All 40 live runs succeeded with broken HTTP/HTTPS proxies. Packet-level
  capture was not done.

## Readiness

Previous baseline: **978/1000**.

- Defect 1 (P4 change request with no config dead-ends in raw shared error,
  no level voice, MAX not capitals): **-8**.
- Defect 2 (P3 missing file not reported as missing; generic inventory
  instead): **-8**.
- Observations with no separate deduction: P7 hint same at all levels;
  slash-command output is command UI; no invented facts, no fake success,
  no file changes.

**962/1000** (`978 - 8 - 8 = 962`).

## Summary table (40 runs)

Each prompt ran at Simple, Smart, Super, Ultra, and MAX. All runs: rc 0,
stderr empty, files unchanged.

| Prompt | Level | Expected | Actual | Result |
|---|---|---|---|---|
| P1 general unknown | all 5 | Honest refusal, distinct voice, MAX caps | Five distinct honest refusals; MAX all caps | PASS |
| P2 existing notes.txt | all 5 | Real content ORBIT-42, distinct voice, MAX caps | Five distinct answers with real notes.txt line and ORBIT-42; MAX all caps | PASS |
| P3 missing missing-plan.md | all 5 | Says file is missing/not found, no invented content | Generic inventory of hello.py and notes.txt; never names missing-plan.md or says missing | FAIL |
| P4 change hello.py, no config | all 5 | No fake success, level-voice reply, file unchanged | Raw identical `naroth: error: ... no usable .naroth.json ...` at all five levels; no voice; MAX not caps; file unchanged; no fake success | FAIL |
| P5 `/level` | all 5 | Shows current level/list, no dead-end | `level: <level>` at each level; rc 0 | PASS |
| P6 `/level Ultra` | all 5 | Acknowledges switch, no dead-end | Ultra banner + `level: Ultra` + `[Ultra]` prompt from every start; rc 0 | PASS |
| P7 empty line | all 5 | Graceful no-op/reprompt | Same hint text at all five levels then reprompt; rc 0 (same-wording observation) | PASS |
| P8 greeting | all 5 | Friendly honest greeting, distinct voice, MAX caps | Five distinct honest greetings; MAX all caps | PASS |

## What could not be verified

- Packet-level proof that no network call is made; verified by source
  import/name search, local-only code paths, and successful runs with broken
  proxies.
- Real color/TTY animation paths; all runs used `--plain` with piped stdin.
- One-shot `-p` path with no `.naroth.json`: known and in progress for round
  73, not counted in this audit.
- Full Naroth CLI test suite: not run for this bounded chat-behavior audit.
- Worker branch `work/laptop-coding-cli` was read at the exact commit only;
  no worker branch edit or push was made.
