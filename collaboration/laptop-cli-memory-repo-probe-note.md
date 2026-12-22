# Naroth laptop CLI: level memory, repo finding, and no-dead-end investigation (c601b271)

Baseline: `c601b27138b138b29cfcb025de718acfe0d4bffe` (`Refuse unnamed targets and make task replies honest`). The CLI was extracted read-only from that commit with `git archive`. No product code changed. The `work/laptop-coding-cli` worktree was not opened.

- Exact transcripts: [laptop-cli-memory-repo-probe-transcripts.md](laptop-cli-memory-repo-probe-transcripts.md)
- Raw results for all 62 checks and 44 sessions: [laptop-cli-memory-repo-probe-raw.json](laptop-cli-memory-repo-probe-raw.json)
- Probe script: [run_laptop_cli_memory_repo_probe.py](run_laptop_cli_memory_repo_probe.py)

## Setup

- Chat was fed on stdin with `python3 -B -m naroth_cli --plain` (with `--level <name>` where stated). One-shot probes used `python3 -B -m naroth_cli --plain -p <text>`.
- Throwaway Git repos had no `.naroth.json`. Every scenario used a fresh empty `HOME` outside the fixture repo.
- Environment: `TERM=dumb`, `NO_COLOR=1`, `COLUMNS=100`, `PYTHONDONTWRITEBYTECODE=1`.
- Tables below give exact input and exact reply/panel text extracted verbatim with CLI hard wrapping and box borders removed. The transcripts hold the full raw stdout and stderr, exact stdin, exit code and state file after each session. Temp paths differ if the probe is rerun.
- Literal phrase check: `no target repository` does not appear in `c601b271`'s CLI code or in any of these 44 session outputs. The CLI tests at that commit assert its absence in chat cases. The equivalent dead end that remains is the one-shot message `naroth: error: no repository found; use --repo PATH or run inside a Git repository`.

## Pass and fail counts

| Rule | Checks | Pass | Fail |
| --- | --- | --- | --- |
| R1 Level memory | 9 | 9 | 0 |
| R2 Repo finding | 11 | 11 | 0 |
| R3 No dead end | 29 | 20 | 9 |
| R4 Multi-repo home | 10 | 8 | 2 |
| R5 First run | 3 | 2 | 1 |
| **Total** | **62** | **50** | **12** |

Rule 1 passes at all five levels. Corrupt state recovers to Smart with no dead end, but it does so silently and drops the saved level from the state file.

Rule 2 passes in chat for every case. The repo is found and the exact path is shown at launch and in /status. Outside any repo, the launch panel says no repo yet and tells the owner to use /repo <path>; the wording of that instruction is the same at every level, while the title, hint, prompt and hello reply are level-voiced.

Rule 3 passes for 20 of 25 interactive replies: both repo-style prompts, /help and hello at all five levels. The 5 failures are /status, which shows state needs-repo but gives no next step. All 4 one-shot probes in the empty folder fail with one neutral error and exit 3.

Rule 4 passes for picking and for /repo switching. It picks alpha-repo (first alphabetically) and says so; /repo 2 and /repo PATH switch; /scan is not a command (2 failures, one per level).

Rule 5 passes for the interactive first launch in both places: it explains what to do next. It does not mention ~/.naroth/state.json or how to create .naroth.json. The one-shot greeting fails (exit 4, config required).

## Rule 1: level memory (9 checks: 9 pass, 0 fail)

| Test | Exact input | Exact output | Exit | Verdict |
| --- | --- | --- | --- | --- |
| R1-Simple | chat: /level Simple; /exit; restart: hello; /exit | launch1: prompt=[Smart]; after /level: level: Simple; banner=OMNIVARETH // LEVEL Simple; prompt=[Simple]; state={"last_repo": "/tmp/naroth-memory-probe-x__go_5e/fixtures/repo", "level": "Simple"}; launch2: banner=OMNIVARETH // LEVEL Simple; prompt=[Simple]; greeting='Hello. Naroth is ready. Type /help or give me a task.'; state={"last_repo": "/tmp/naroth-memory-probe-x__go_5e/fixtures/repo", "level": "Simple"} | 0 | PASS |
| R1-Smart | chat: /level Smart; /exit; restart: hello; /exit | launch1: prompt=[Smart]; after /level: level: Smart; banner=OMNIVARETH // LEVEL Smart; prompt=[Smart]; state={"last_repo": "/tmp/naroth-memory-probe-x__go_5e/fixtures/repo", "level": "Smart"}; launch2: banner=OMNIVARETH // LEVEL Smart; prompt=[Smart]; greeting="Hi there! Naroth here. Tell me what you'd like to fix, or type /help to see the commands."; state={"last_repo": "/tmp/naroth-memory-probe-x__go_5e/fixtures/repo", "level": "Smart"} | 0 | PASS |
| R1-Super | chat: /level Super; /exit; restart: hello; /exit | launch1: prompt=[Smart]; after /level: level: Super; banner=OMNIVARETH // LEVEL Super; prompt=[Super]; state={"last_repo": "/tmp/naroth-memory-probe-x__go_5e/fixtures/repo", "level": "Super"}; launch2: banner=OMNIVARETH // LEVEL Super; prompt=[Super]; greeting="Hey, Naroth here. Give me the task and I'll take a look, or hit /help for the command list."; state={"last_repo": "/tmp/naroth-memory-probe-x__go_5e/fixtures/repo", "level": "Super"} | 0 | PASS |
| R1-Ultra | chat: /level Ultra; /exit; restart: hello; /exit | launch1: prompt=[Smart]; after /level: level: Ultra; banner=OMNIVARETH // LEVEL Ultra; prompt=[Ultra]; state={"last_repo": "/tmp/naroth-memory-probe-x__go_5e/fixtures/repo", "level": "Ultra"}; launch2: banner=OMNIVARETH // LEVEL Ultra; prompt=[Ultra]; greeting='Hello. Naroth is ready. State the task, or use /help for the available commands.'; state={"last_repo": "/tmp/naroth-memory-probe-x__go_5e/fixtures/repo", "level": "Ultra"} | 0 | PASS |
| R1-MAX | chat: /level MAX; /exit; restart: hello; /exit | launch1: prompt=[Smart]; after /level: level: MAX; banner=OMNIVARETH // LEVEL MAX; prompt=[MAX]; state={"last_repo": "/tmp/naroth-memory-probe-x__go_5e/fixtures/repo", "level": "MAX"}; launch2: banner=OMNIVARETH // LEVEL MAX; prompt=[MAX]; greeting="MAX IS ONLINE. GIVE ME THE TASK AND WE'LL GO FULL SEND."; state={"last_repo": "/tmp/naroth-memory-probe-x__go_5e/fixtures/repo", "level": "MAX"} | 0 | PASS |
| R1-oneshot | one-shot: -p "How many functions are in app.py?" (no --level) | MAX INSPECTED THE REPO: APP.PY HAS 2 TOP-LEVEL PYTHON FUNCTION(S): ADD (LINE 1), SUB (LINE 5); 2 FUNCTION(S) COUNTING METHODS. REPO-WIDE: 3 TOP-LEVEL PYTHON FUNCTION(S) AND 3 FUNCTION(S) COUNTING METHODS. | 0 | PASS |
| R1-corrupt-bad-json | chat: hello; /exit after writing corrupt ~/.naroth/state.json | launch: banner=OMNIVARETH // LEVEL Smart; prompt=[Smart]; greeting="Hi there! Naroth here. Tell me what you'd like to fix, or type /help to see the commands."; state after='{"last_repo": "/tmp/naroth-memory-probe-x__go_5e/fixtures/repo"}' | 0 | PASS |
| R1-corrupt-empty | chat: hello; /exit after writing corrupt ~/.naroth/state.json | launch: banner=OMNIVARETH // LEVEL Smart; prompt=[Smart]; greeting="Hi there! Naroth here. Tell me what you'd like to fix, or type /help to see the commands."; state after='{"last_repo": "/tmp/naroth-memory-probe-x__go_5e/fixtures/repo"}' | 0 | PASS |
| R1-corrupt-wrong-value | chat: hello; /exit after writing corrupt ~/.naroth/state.json | launch: banner=OMNIVARETH // LEVEL Smart; prompt=[Smart]; greeting="Hi there! Naroth here. Tell me what you'd like to fix, or type /help to see the commands."; state after='{"last_repo": "/tmp/naroth-memory-probe-x__go_5e/fixtures/repo"}' | 0 | PASS |

Notes:

- Every level works the same way. A fresh start without `--level` comes back at default `Smart`. `/level <name>` prints the `OMNIVARETH // LEVEL <name>` banner, the line `level: <name>`, and the next prompt `OMNIVARETH [<name>] >`. `/exit` leaves. The state file is then exactly `{"last_repo": "<repo>", "level": "<name>"}`.
- Restarting with no `--level` prints the saved level banner and prompt, and `hello` returns the exact level greeting: Simple `Hello. Naroth is ready. Type /help or give me a task.`; Smart `Hi there! Naroth here. Tell me what you'd like to fix, or type /help to see the commands.`; Super `Hey, Naroth here. Give me the task and I'll take a look, or hit /help for the command list.`; Ultra `Hello. Naroth is ready. State the task, or use /help for the available commands.`; MAX `MAX IS ONLINE. GIVE ME THE TASK AND WE'LL GO FULL SEND.`
- One-shot fits for a repo question: with MAX saved and no `--level`, `-p "How many functions are in app.py?"` answers in MAX voice (`MAX INSPECTED THE REPO: ...`) and leaves the saved MAX level unchanged. One-shot `-p hello` does not fit (see Rule 3 and Rule 5 failures).
- Corrupt state recovery: `{"level": "Ultra"` (bad JSON), an empty file, and `{"level": "Turbo"}` (wrong value) all exit 0 with empty stderr, start at default `Smart`, and answer `hello` in the Smart greeting. It does not dead-end.
- The recovery is silent. No warning says the state file was unreadable or invalid. Starting inside the repo rewrites `~/.naroth/state.json` to `{"last_repo": "<repo>"}`, so the saved `Ultra` level is lost until the owner sets a level again.

## Rule 2: repo finding (11 checks: 11 pass, 0 fail)

| Test | Exact input | Exact output | Exit | Verdict |
| --- | --- | --- | --- | --- |
| R2-inside-root-Simple | chat: How many functions are in app.py?; /status; /exit | question='Repo check: app.py has 2 top-level Python function(s): add (line 1), sub (line 5); 2 function(s) counting methods. Repo-wide: 3 top-level Python function(s) and 3 function(s) counting methods.'; status='Session status: level: Simple repo: /tmp/naroth-memory-probe-x__go_5e/fixtures/repo chosen: scan state: needs-config approval: off (edit approval gate; use /approve on or /approve off) context: 0 folded, 1 kept (turn budget target: keep newest 6) history: 1 turn(s) undo: 0 redo: 0 diff: 0 file(s)' | 0 | PASS |
| R2-inside-root-MAX | chat: How many functions are in app.py?; /status; /exit | question='MAX INSPECTED THE REPO: APP.PY HAS 2 TOP-LEVEL PYTHON FUNCTION(S): ADD (LINE 1), SUB (LINE 5); 2 FUNCTION(S) COUNTING METHODS. REPO-WIDE: 3 TOP-LEVEL PYTHON FUNCTION(S) AND 3 FUNCTION(S) COUNTING METHODS.'; status='MAX STATUS REPORT. FULL SEND. level: MAX repo: /tmp/naroth-memory-probe-x__go_5e/fixtures/repo chosen: scan state: needs-config MAX APPROVAL: OFF (MAX EDIT GATE; USE /APPROVE ON OR /APPROVE OFF) context: 0 folded, 1 kept (turn budget target: keep newest 6) history: 1 turn(s) undo: 0 redo: 0 diff: 0 file(s)' | 0 | PASS |
| R2-subdir-Simple | chat: How many functions are in app.py?; /status; /exit | question='Repo check: app.py has 2 top-level Python function(s): add (line 1), sub (line 5); 2 function(s) counting methods. Repo-wide: 3 top-level Python function(s) and 3 function(s) counting methods.'; status='Session status: level: Simple repo: /tmp/naroth-memory-probe-x__go_5e/fixtures/repo chosen: scan state: needs-config approval: off (edit approval gate; use /approve on or /approve off) context: 0 folded, 1 kept (turn budget target: keep newest 6) history: 1 turn(s) undo: 0 redo: 0 diff: 0 file(s)' | 0 | PASS |
| R2-subdir-MAX | chat: How many functions are in app.py?; /status; /exit | question='MAX INSPECTED THE REPO: APP.PY HAS 2 TOP-LEVEL PYTHON FUNCTION(S): ADD (LINE 1), SUB (LINE 5); 2 FUNCTION(S) COUNTING METHODS. REPO-WIDE: 3 TOP-LEVEL PYTHON FUNCTION(S) AND 3 FUNCTION(S) COUNTING METHODS.'; status='MAX STATUS REPORT. FULL SEND. level: MAX repo: /tmp/naroth-memory-probe-x__go_5e/fixtures/repo chosen: scan state: needs-config MAX APPROVAL: OFF (MAX EDIT GATE; USE /APPROVE ON OR /APPROVE OFF) context: 0 folded, 1 kept (turn budget target: keep newest 6) history: 1 turn(s) undo: 0 redo: 0 diff: 0 file(s)' | 0 | PASS |
| R2-two-below-Simple | chat: How many functions are in app.py?; /status; /exit | question='Repo check: app.py has 2 top-level Python function(s): add (line 1), sub (line 5); 2 function(s) counting methods. Repo-wide: 3 top-level Python function(s) and 3 function(s) counting methods.'; status='Session status: level: Simple repo: /tmp/naroth-memory-probe-x__go_5e/fixtures/repo chosen: scan state: needs-config approval: off (edit approval gate; use /approve on or /approve off) context: 0 folded, 1 kept (turn budget target: keep newest 6) history: 1 turn(s) undo: 0 redo: 0 diff: 0 file(s)' | 0 | PASS |
| R2-two-below-MAX | chat: How many functions are in app.py?; /status; /exit | question='MAX INSPECTED THE REPO: APP.PY HAS 2 TOP-LEVEL PYTHON FUNCTION(S): ADD (LINE 1), SUB (LINE 5); 2 FUNCTION(S) COUNTING METHODS. REPO-WIDE: 3 TOP-LEVEL PYTHON FUNCTION(S) AND 3 FUNCTION(S) COUNTING METHODS.'; status='MAX STATUS REPORT. FULL SEND. level: MAX repo: /tmp/naroth-memory-probe-x__go_5e/fixtures/repo chosen: scan state: needs-config MAX APPROVAL: OFF (MAX EDIT GATE; USE /APPROVE ON OR /APPROVE OFF) context: 0 folded, 1 kept (turn budget target: keep newest 6) history: 1 turn(s) undo: 0 redo: 0 diff: 0 file(s)' | 0 | PASS |
| R2-nested-inner-Simple | chat: How many functions are in app.py?; /status; /exit | question='Repo check: app.py has 3 top-level Python function(s): one (line 1), two (line 5), three (line 9); 3 function(s) counting methods. Repo-wide: 3 top-level Python function(s) and 3 function(s) counting methods.'; status='Session status: level: Simple repo: /tmp/naroth-memory-probe-x__go_5e/fixtures/outer/inner chosen: scan state: needs-config approval: off (edit approval gate; use /approve on or /approve off) context: 0 folded, 1 kept (turn budget target: keep newest 6) history: 1 turn(s) undo: 0 redo: 0 diff: 0 file(s)' | 0 | PASS |
| R2-nested-inner-MAX | chat: How many functions are in app.py?; /status; /exit | question='MAX INSPECTED THE REPO: APP.PY HAS 3 TOP-LEVEL PYTHON FUNCTION(S): ONE (LINE 1), TWO (LINE 5), THREE (LINE 9); 3 FUNCTION(S) COUNTING METHODS. REPO-WIDE: 3 TOP-LEVEL PYTHON FUNCTION(S) AND 3 FUNCTION(S) COUNTING METHODS.'; status='MAX STATUS REPORT. FULL SEND. level: MAX repo: /tmp/naroth-memory-probe-x__go_5e/fixtures/outer/inner chosen: scan state: needs-config MAX APPROVAL: OFF (MAX EDIT GATE; USE /APPROVE ON OR /APPROVE OFF) context: 0 folded, 1 kept (turn budget target: keep newest 6) history: 1 turn(s) undo: 0 redo: 0 diff: 0 file(s)' | 0 | PASS |
| R2-outside-Simple | chat: hello; /status; /exit | launch panel='Omnivareth chat \| level: Simple \| repo: (none; use /repo <path>) naroth coding CLI v1.0.0 \| local only \| stdlib only NAROTH // OMNIVARETH // level Simple // repo (none; use /repo <path>) repo: no repo yet state: needs-repo \| Use /repo <path> to choose a Git repository. /help lists commands; Ctrl+D or /exit leaves. hint: type a task, or use /repos, /level, /help.'; hello='Hello. Naroth is ready. Type /help or give me a task.'; status='Session status: level: Simple repo: (none) chosen: none state: needs-repo approval: off (edit approval gate; use /approve on or /approve off) context: 0 folded, 1 kept (turn budget target: keep newest 6) history: 1 turn(s) undo: 0 redo: 0 diff: 0 file(s)' | 0 | PASS |
| R2-outside-MAX | chat: hello; /status; /exit | launch panel='Omnivareth chat \| level: MAX \| repo: (none; use /repo <path>) naroth coding CLI v1.0.0 \| local only \| stdlib only NAROTH // OMNIVARETH // level MAX // repo (none; use /repo <path>) repo: no repo yet state: needs-repo \| Use /repo <path> to choose a Git repository. /help lists commands; Ctrl+D or /exit leaves. hint: GIVE MAX A TASK, OR USE /repos, /level, /help.'; hello="MAX IS ONLINE. GIVE ME THE TASK AND WE'LL GO FULL SEND."; status='MAX STATUS REPORT. FULL SEND. level: MAX repo: (none) chosen: none state: needs-repo MAX APPROVAL: OFF (MAX EDIT GATE; USE /APPROVE ON OR /APPROVE OFF) context: 0 folded, 1 kept (turn budget target: keep newest 6) history: 1 turn(s) undo: 0 redo: 0 diff: 0 file(s)' | 0 | PASS |
| R2-oneshot-inside | one-shot: -p "How many functions are in app.py?" --level MAX | MAX INSPECTED THE REPO: APP.PY HAS 2 TOP-LEVEL PYTHON FUNCTION(S): ADD (LINE 1), SUB (LINE 5); 2 FUNCTION(S) COUNTING METHODS. REPO-WIDE: 3 TOP-LEVEL PYTHON FUNCTION(S) AND 3 FUNCTION(S) COUNTING METHODS. | 0 | PASS |

Notes:

- Inside the repo root, one subdirectory down, and two levels below the root: the launch panel names `repo name: repo` and the exact root path. `How many functions are in app.py?` answers from the root (`app.py has 2 top-level Python function(s)` / MAX uppercase). `/status` shows `repo: <repo root>`, `chosen: scan`, `state: needs-config`.
- These cwd discoveries do not print a separate picked notice; the launch panel itself states the repo path. `/status` still labels the choice `chosen: scan` even when the repo was found from the current folder, not from a scan. That label is mildly misleading.
- Nested repo: started inside `outer/inner`. The launch panel, answer and `/status` all use the inner repo path, and the answer counts the inner `app.py` (3 functions), not the outer one (1 function). The outer repo is not named in the launch panel, answer or `/status`. It silently uses the nearest `.git` directory.
- Outside any repo in an empty folder: at Simple and MAX the launch panel shows `repo: no repo yet`, `state: needs-repo`, and the instruction `Use /repo <path> to choose a Git repository. /help lists commands; Ctrl+D or /exit leaves.` `hello` replies in the exact level greeting, and `/status` shows `repo: (none)`, `chosen: none`, `state: needs-repo`. This passes the "answer in the level voice and say what to do" requirement for the launch. Note that the what-to-do sentence itself has identical wording at every level; the level voice is in the title, hint, prompt and greeting.
- One-shot inside the repo works without `.naroth.json`: `-p "How many functions are in app.py?" --level MAX` exits 0 and prints `MAX INSPECTED THE REPO: APP.PY HAS 2 TOP-LEVEL PYTHON FUNCTION(S): ...`.

## Rule 3: no dead end in an empty folder (29 checks: 20 pass, 9 fail)

| Test | Exact input | Exact output | Exit | Verdict |
| --- | --- | --- | --- | --- |
| R3-Simple-1 | chat: How many functions are in x.py? | I scanned /tmp/naroth-memory-probe-x__go_5e/homes/r3-empty-Simple for Git repos and found none. Which repo path should I use? Try /repo <path>. | 0 | PASS |
| R3-Simple-2 | chat: add a docstring to x.py | I scanned /tmp/naroth-memory-probe-x__go_5e/homes/r3-empty-Simple for Git repos and found none. Which repo path should I use? Try /repo <path>. | 0 | PASS |
| R3-Simple-3 | chat: /help | Commands: Simple help. Enter a task in one line for the local Naroth task flow. approval: off (edit approval gate; use /approve on or /approve off) /help, / show this help and command menu /status show level, repo choice, and last task result /compact fold older turns into one summary line /new start a fresh conversation with no old turns /clear clear chat context and shown history; keep level, repo, undo /resume reload the saved session (naroth --continue does this at launch) /sessions list saved sessions newest first; /sessions <n> resumes; /sessions remove <n> removes /init write NAROTH.md with project instructions /undo take back the last edit Naroth made /redo put back the last undone edit Naroth made /diff [PATH] show what changed, one file, or --stat counts (read-only) /approve on or /approve off turn the edit approval gate on or off /repo [PATH] show or change the target Git repository /repos list scanned repos; pick one with /repo NUMBER /level [NAME] show or change the level: Simple, Smart, Super, Ultra, MAX /exit, /quit leave the chat (Ctrl+D also leaves) Full access, root, apply-patch, and allow-tests stay off unless set at startup. | 0 | PASS |
| R3-Simple-4 | chat: /status | Session status: level: Simple repo: (none) chosen: none state: needs-repo approval: off (edit approval gate; use /approve on or /approve off) context: 0 folded, 0 kept (turn budget target: keep newest 6) history: 0 turn(s) undo: 0 redo: 0 diff: 0 file(s) | 0 | FAIL |
| R3-Simple-5 | chat: hello | Hello. Naroth is ready. Type /help or give me a task. | 0 | PASS |
| R3-Smart-1 | chat: How many functions are in x.py? | I scanned /tmp/naroth-memory-probe-x__go_5e/homes/r3-empty-Smart for Git repos but found none. Which repo should I use? Add it with /repo <path>, like /repo ~/Naroth. | 0 | PASS |
| R3-Smart-2 | chat: add a docstring to x.py | I scanned /tmp/naroth-memory-probe-x__go_5e/homes/r3-empty-Smart for Git repos but found none. Which repo should I use? Add it with /repo <path>, like /repo ~/Naroth. | 0 | PASS |
| R3-Smart-3 | chat: /help | Commands: Hi there! Here is the command menu. Type a task line whenever you are ready. approval: off (edit approval gate; change it with /approve on or /approve off) /help, / show this help and command menu /status check the level, repo choice, and last task result /compact fold older turns into a short summary line /new start a fresh conversation and clear old turns /clear wipe the chat context and visible history; level, repo, undo stay /resume reload the saved session; launch with naroth --continue for the same start /sessions view saved sessions; /sessions <n> restores one; /sessions remove <n> frees it /init scan this repo and write NAROTH.md instructions /undo take back the last edit Naroth made, safely /redo bring back the last edit Naroth undid /diff [PATH] review the applied change, one file, or --stat counts /approve on or /approve off switch the edit approval gate on or off /repo [PATH] view or switch the target Git repository /repos list the repositories the auto-scan found /level [NAME] change the voice: Simple, Smart, Super, Ultra, MAX /exit, /quit leave the chat (Ctrl+D also leaves) Tasks run locally in an isolated copy. Full access, root, apply-patch, and allow-tests stay off unless set at startup. | 0 | PASS |
| R3-Smart-4 | chat: /status | Here is your current session. level: Smart repo: (none) chosen: none state: needs-repo approval: off (edit approval gate; change it with /approve on or /approve off) context: 0 folded, 0 kept (turn budget target: keep newest 6) history: 0 turn(s) undo: 0 redo: 0 diff: 0 file(s) | 0 | FAIL |
| R3-Smart-5 | chat: hello | Hi there! Naroth here. Tell me what you'd like to fix, or type /help to see the commands. | 0 | PASS |
| R3-Super-1 | chat: How many functions are in x.py? | I scanned /tmp/naroth-memory-probe-x__go_5e/homes/r3-empty-Super for Git repos and found nothing yet. Point me at one with /repo <path>; try /repo ~/Naroth. | 0 | PASS |
| R3-Super-2 | chat: add a docstring to x.py | I scanned /tmp/naroth-memory-probe-x__go_5e/homes/r3-empty-Super for Git repos and found nothing yet. Point me at one with /repo <path>; try /repo ~/Naroth. | 0 | PASS |
| R3-Super-3 | chat: /help | Commands: Super here. Pick a command or hand me the fix. approval: off (edit approval gate; set with /approve on or /approve off) SESSION /help, / show this command deck /status level, repo choice, and last task result /compact fold older turns into one summary line /new start fresh; clear old turns, keep the repo /clear clear chat history and context; keep your level, repo, undo /resume reload the saved session; naroth --continue does this at launch /sessions show saved sessions; /sessions <n> resumes; /sessions remove <n> clears one /init scan the repo and write NAROTH.md /undo undo the last edit Naroth made /redo redo the last undone edit Naroth made /diff [PATH] inspect the repo diff; add a path or --stat /approve on or /approve off set the edit approval gate REPO & VOICE /repo [PATH] show or change the target Git repository /repos list scanned repos; pick one with /repo NUMBER /level [NAME] switch level: Simple, Smart, Super, Ultra, MAX EXIT /exit, /quit leave the chat (Ctrl+D also leaves) Enter a task line to run the flow. Full access, root, apply-patch, and allow-tests stay off unless set at startup. | 0 | PASS |
| R3-Super-4 | chat: /status | Super status snapshot. SESSION level: Super state: needs-repo approval: off (edit approval gate; set with /approve on or /approve off) context: 0 folded, 0 kept (turn budget target: keep newest 6) history: 0 turn(s) undo: 0 redo: 0 diff: 0 file(s) REPOSITORY repo: (none) chosen: none | 0 | FAIL |
| R3-Super-5 | chat: hello | Hey, Naroth here. Give me the task and I'll take a look, or hit /help for the command list. | 0 | PASS |
| R3-Ultra-1 | chat: How many functions are in x.py? | I scanned /tmp/naroth-memory-probe-x__go_5e/homes/r3-empty-Ultra for Git repos and found none. Give me a repo path with /repo <path>, for example /repo ~/Naroth. | 0 | PASS |
| R3-Ultra-2 | chat: add a docstring to x.py | I scanned /tmp/naroth-memory-probe-x__go_5e/homes/r3-empty-Ultra for Git repos and found none. Give me a repo path with /repo <path>, for example /repo ~/Naroth. | 0 | PASS |
| R3-Ultra-3 | chat: /help | Commands: Ultra command reference. State a concrete task or choose a command. approval: off (edit approval gate; configure with /approve on or /approve off) /help, / show this command reference /status report level, repository choice, and last task summary /compact fold older turns into one short summary line /new start a fresh conversation and clear the context /clear reset chat context and visible history; preserve level, repo, undo /resume reload saved repo, level, and recent turns; naroth --continue does this at startup /sessions list saved sessions; /sessions <n> restores; /sessions remove <n> frees a slot /init scan the repo and write a short NAROTH.md /undo restore the last edit Naroth made /redo restore the last undone edit and step forward /diff [PATH] show the current unified diff, per file, or --stat /approve on or /approve off configure the edit approval gate /repo [PATH] view or override the target Git repository /repos list the repositories the auto-scan found /level [NAME] select voice: Simple, Smart, Super, Ultra, MAX /exit, /quit close the session (Ctrl+D also closes) Tasks use an isolated working copy and configured tests. Full access, root, apply-patch, and allow-tests stay off unless set at startup. | 0 | PASS |
| R3-Ultra-4 | chat: /status | Ultra session report. level: Ultra repo: (none) chosen: none state: needs-repo approval: off (edit approval gate; configure with /approve on or /approve off) context: 0 folded, 0 kept (turn budget target: keep newest 6) history: 0 turn(s) undo: 0 redo: 0 diff: 0 file(s) | 0 | FAIL |
| R3-Ultra-5 | chat: hello | Hello. Naroth is ready. State the task, or use /help for the available commands. | 0 | PASS |
| R3-MAX-1 | chat: How many functions are in x.py? | MAX SCANNED /tmp/naroth-memory-probe-x__go_5e/homes/r3-empty-MAX FOR GIT REPOS AND FOUND NONE. WHICH REPO PATH SHOULD MAX USE? TRY /REPO <PATH>. | 0 | PASS |
| R3-MAX-2 | chat: add a docstring to x.py | MAX SCANNED /tmp/naroth-memory-probe-x__go_5e/homes/r3-empty-MAX FOR GIT REPOS AND FOUND NONE. WHICH REPO PATH SHOULD MAX USE? TRY /REPO <PATH>. | 0 | PASS |
| R3-MAX-3 | chat: /help | COMMANDS: MAX IS READY TO HELP. PICK A COMMAND OR GIVE MAX THE CODE TASK. MAX APPROVAL: OFF (MAX EDIT GATE; USE /APPROVE ON OR /APPROVE OFF) /help, / SHOW THIS MAX COMMAND BOARD /status SHOW LEVEL, REPO CHOICE, AND LAST TASK RESULT /compact FOLD OLDER TURNS INTO ONE SUMMARY LINE /new START A FRESH CONVERSATION AND CLEAR OLD TURNS /clear CLEAR CHAT CONTEXT AND SHOWN HISTORY; KEEP LEVEL, REPO, AND UNDO /resume RELOAD THE SAVED SESSION; NAROTH --continue DOES THIS AT LAUNCH /sessions LIST SAVED SESSIONS NEWEST FIRST; /sessions <N> RESUMES; /sessions remove <N> FREES ONE /init SCAN THIS REPO AND WRITE NAROTH.md /undo TAKE BACK THE LAST EDIT NAROTH MADE /redo PUT BACK THE LAST UNDONE EDIT NAROTH MADE /diff [PATH] SHOW THE APPLIED DIFF, ONE FILE, OR ONLY THE --stat COUNTS /approve on or /approve off TURN THE EDIT APPROVAL GATE ON OR OFF /repo [PATH] SHOW OR CHANGE THE TARGET GIT REPOSITORY /repos LIST SCANNED REPOS; PICK ONE WITH /REPO NUMBER /level [NAME] CHANGE THE VOICE: Simple, Smart, Super, Ultra, MAX /exit, /quit LEAVE THE CHAT (CTRL+D ALSO LEAVES) MAX IS LOCAL ONLY. FULL ACCESS, ROOT, APPLY-PATCH, AND ALLOW-TESTS STAY OFF UNLESS SET AT STARTUP. | 0 | PASS |
| R3-MAX-4 | chat: /status | MAX STATUS REPORT. FULL SEND. level: MAX repo: (none) chosen: none state: needs-repo MAX APPROVAL: OFF (MAX EDIT GATE; USE /APPROVE ON OR /APPROVE OFF) context: 0 folded, 0 kept (turn budget target: keep newest 6) history: 0 turn(s) undo: 0 redo: 0 diff: 0 file(s) | 0 | FAIL |
| R3-MAX-5 | chat: hello | MAX IS ONLINE. GIVE ME THE TASK AND WE'LL GO FULL SEND. | 0 | PASS |

Notes on the chat replies:

- `How many functions are in x.py?` and `add a docstring to x.py` both get the level-voiced no-repo reply with `/repo <path>` guidance, at all five levels. Example (Simple): `I scanned <HOME> for Git repos and found none. Which repo path should I use? Try /repo <path>.` MAX: `MAX SCANNED <HOME> FOR GIT REPOS AND FOUND NONE. WHICH REPO PATH SHOULD MAX USE? TRY /REPO <PATH>.`
- That reply says it scanned only the fresh `HOME`. It does not mention the current empty folder, even though the scanner visits both cwd and home. The scanned-locations list records home only in this case.
- `/help` passes at all five levels: level-specific title and text, with `/repo [PATH]` and `/repos` in the list.
- `/status` fails at all five levels on the way-forward half of the rule. It is in the level voice and correctly shows `repo: (none)`, `chosen: none`, `state: needs-repo`, but the panel contains no next step and no `/repo` hint (only `/approve` appears in the approval row). The chat stays open, so this is not a "no target repository" dead end, but it does not give a way forward.
- `hello` passes at all five levels with the exact level greeting. MAX has no `/help` in its greeting but does ask for a task (`GIVE ME THE TASK AND WE'LL GO FULL SEND.`).
- No chat reply and no one-shot stderr contained `no target repository`.

One-shot in the empty folder (4 checks: 0 pass, 4 fail):

| Test | Exact input | Exact output | Exit | Verdict |
| --- | --- | --- | --- | --- |
| R3-oneshot-question-Simple | one-shot: `-p "How many functions are in x.py?" --level Simple` | `naroth: error: no repository found; use --repo PATH or run inside a Git repository` (stderr, stdout empty) | 3 | FAIL |
| R3-oneshot-question-MAX | one-shot: `-p "How many functions are in x.py?" --level MAX` | `naroth: error: no repository found; use --repo PATH or run inside a Git repository` (stderr, stdout empty) | 3 | FAIL |
| R3-oneshot-task-Simple | one-shot: `-p "add a docstring to x.py" --level Simple` | `naroth: error: no repository found; use --repo PATH or run inside a Git repository` (stderr, stdout empty) | 3 | FAIL |
| R3-oneshot-hello-Simple | one-shot: `-p "hello" --level Simple` | `naroth: error: no repository found; use --repo PATH or run inside a Git repository` (stderr, stdout empty) | 3 | FAIL |

- These one-shot replies are neutral lowercase text with no level marker, even with `--level Simple` or `--level MAX`. They do not mention `x.py`, `hello`, or the chat command `/repo`. The message does give `--repo PATH` guidance, so it is not a dead end without any instruction, but it fails the level-voice requirement and treats a greeting the same as a repo task.

## Rule 4: multi-repo home (10 checks: 8 pass, 2 fail)

Two repos, `alpha-repo` and `beta-repo`, sat side by side in the parent folder, which was also the fresh `HOME`. Chat started in that parent folder.

| Test | Exact input | Exact output | Exit | Verdict |
| --- | --- | --- | --- | --- |
| R4-Simple-pick | chat: start in parent of alpha-repo and beta-repo | startup repo=/tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-Simple/alpha-repo; notice='Auto-picked repo: /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-Simple/alpha-repo. Use /repo <path> to change it.' | 0 | PASS |
| R4-Simple-repo-number | chat: /repos; /repo 2; /status | repos='Repos from the auto-scan: 1. alpha-repo /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-Simple/alpha-repo (current) 2. beta-repo /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-Simple/beta-repo Pick one with /repo NUMBER, or use /repo PATH.'; selected='Selected repo 2: /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-Simple/beta-repo.'; status='Session status: level: Simple repo: /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-Simple/beta-repo chosen: scan state: ready approval: off (edit approval gate; use /approve on or /approve off) context: 0 folded, 0 kept (turn budget target: keep newest 6) history: 0 turn(s) undo: 0 redo: 0 diff: 0 file(s)' | 0 | PASS |
| R4-Simple-repo-path | chat: /repo 1; /status; /repo <beta-repo path>; /status | /repo 1 notice='Selected repo 1: /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-Simple/alpha-repo.'; /repo path output='repo: /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-Simple/beta-repo │ · LEVEL Simple \| REPO /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-Simple/beta-repo \| STATE │ │ needs-config │ ╭─ NAROTH // Simple ───────────────────────────────────────────────────────────────────────────────╮ │ There is no .naroth.json in beta-repo yet. You can ask about the repo now; add one when you want │ │ to run tests. │ ╰──────────────────────────────────────────────────────────────────────────────────────────────────╯'; status='Session status: level: Simple repo: /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-Simple/beta-repo chosen: explicit state: needs-config approval: off (edit approval gate; use /approve on or /approve off) context: 0 folded, 0 kept (turn budget target: keep newest 6) history: 0 turn(s) undo: 0 redo: 0 diff: 0 file(s)' | 0 | PASS |
| R4-Simple-scan | chat: /scan | unknown command: /scan. Use /help. | 0 | FAIL |
| R4-Simple-restart | chat: restart in parent with no --level; /status; /exit | start=Simple; repo=/tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-Simple/beta-repo; notice='Auto-picked repo: /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-Simple/beta-repo. Use /repo <path> to change it.'; status='Session status: level: Simple repo: /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-Simple/beta-repo chosen: remembered state: ready approval: off (edit approval gate; use /approve on or /approve off) context: 0 folded, 0 kept (turn budget target: keep newest 6) history: 0 turn(s) undo: 0 redo: 0 diff: 0 file(s)' | 0 | PASS |
| R4-MAX-pick | chat: start in parent of alpha-repo and beta-repo | startup repo=/tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-MAX/alpha-repo; notice='MAX AUTO-PICKED REPO /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-MAX/alpha-repo. USE /REPO <PATH> TO SWITCH.' | 0 | PASS |
| R4-MAX-repo-number | chat: /repos; /repo 2; /status | repos='MAX FOUND THESE REPOS IN THE AUTO-SCAN: 1. alpha-repo /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-MAX/alpha-repo (CURRENT) 2. beta-repo /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-MAX/beta-repo PICK ONE WITH /REPO NUMBER, OR USE /REPO PATH.'; selected='MAX SELECTED REPO 2: /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-MAX/beta-repo. FULL SEND.'; status='MAX STATUS REPORT. FULL SEND. level: MAX repo: /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-MAX/beta-repo chosen: scan state: ready MAX APPROVAL: OFF (MAX EDIT GATE; USE /APPROVE ON OR /APPROVE OFF) context: 0 folded, 0 kept (turn budget target: keep newest 6) history: 0 turn(s) undo: 0 redo: 0 diff: 0 file(s)' | 0 | PASS |
| R4-MAX-repo-path | chat: /repo 1; /status; /repo <beta-repo path>; /status | /repo 1 notice='MAX SELECTED REPO 1: /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-MAX/alpha-repo. FULL SEND.'; /repo path output='repo: /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-MAX/beta-repo │ ▣ LEVEL MAX █ REPO /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-MAX/beta-repo █ STATE │ │ needs-config │ ╭─ NAROTH // MAX ──────────────────────────────────────────────────────────────────────────────────╮ │ MAX FOUND NO .NAROTH.JSON IN beta-repo YET. REPO QUESTIONS WORK NOW. ADD ONE TO RUN TESTS OR │ │ CHANGES. │ ╰──────────────────────────────────────────────────────────────────────────────────────────────────╯'; status='MAX STATUS REPORT. FULL SEND. level: MAX repo: /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-MAX/beta-repo chosen: explicit state: needs-config MAX APPROVAL: OFF (MAX EDIT GATE; USE /APPROVE ON OR /APPROVE OFF) context: 0 folded, 0 kept (turn budget target: keep newest 6) history: 0 turn(s) undo: 0 redo: 0 diff: 0 file(s)' | 0 | PASS |
| R4-MAX-scan | chat: /scan | unknown command: /scan. Use /help. | 0 | FAIL |
| R4-MAX-restart | chat: restart in parent with no --level; /status; /exit | start=MAX; repo=/tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-MAX/beta-repo; notice='MAX AUTO-PICKED REPO /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-MAX/beta-repo. USE /REPO <PATH> TO SWITCH.'; status='MAX STATUS REPORT. FULL SEND. level: MAX repo: /tmp/naroth-memory-probe-x__go_5e/homes/r4-parent-MAX/beta-repo chosen: remembered state: ready MAX APPROVAL: OFF (MAX EDIT GATE; USE /APPROVE ON OR /APPROVE OFF) context: 0 folded, 0 kept (turn budget target: keep newest 6) history: 0 turn(s) undo: 0 redo: 0 diff: 0 file(s)' | 0 | PASS |

Notes:

- Initial pick is `alpha-repo`, the first repo alphabetically. The launch panel names it and prints the exact level-voiced picked notice (`Auto-picked repo: ...`, `I found your repo and picked ...`, `Picked repo ...`, `Auto-selected repository ...`, `MAX AUTO-PICKED REPO ...`). It does not say why it chose alpha-repo or that beta-repo also exists; `/repos` then shows both.
- `/repos` lists both repos and marks the current one. `/repo 2` switches to beta-repo and prints the level-voiced selected notice; `/repo 1` switches back. `/repo <path>` also switches to beta-repo, printing a plain `repo: <path>` line plus the status line and a level-voiced no-`.naroth.json` notice; it does not print a selected/picked notice.
- Status labels after switches: `/repo NUMBER` leaves `chosen: scan`; `/repo PATH` sets `chosen: explicit`. An auto-picked repo without `.naroth.json` reports `state: ready` (the CLI silently allows implicit test config for auto-picked repos). The same repo set with `/repo PATH` reports `state: needs-config`. That difference is not explained in the output.
- `/scan` is not a command. Both levels get the neutral line `unknown command: /scan. Use /help.` The chat stays open and points to `/help`, and the repo does not change. `/repos` re-scans and lists repos; `/repo NUMBER` or `/repo PATH` then switches.
- Restart in the parent with no `--level` comes back at the saved level (Simple or MAX) and at the last repo `beta-repo`; `/status` shows `chosen: remembered`. The launch notice says `picked` / `AUTO-PICKED`, not that the repo was remembered.

## Rule 5: first run with no ~/.naroth (3 checks: 2 pass, 1 fail)

Fresh `HOME` had no `.naroth` directory before launch.

| Test | Exact input | Exact output | Exit | Verdict |
| --- | --- | --- | --- | --- |
| R5-first-in-repo | chat: `/exit` (first launch only, inside repo with no `.naroth.json`, default Smart) | Full exact stdout in the block below. Explains: `state: needs-config`; `No .naroth.json yet. Repo questions work now; add one to run tests or changes. /help lists commands; Ctrl+D or /exit leaves.`; hint; then `No .naroth.json in repo yet. Repo questions work now; add one to run tests or changes.` | 0 | PASS |
| R5-first-outside | chat: `/exit` (first launch only, outside any repo, default Smart) | Full exact stdout in the block below. Explains: `repo: no repo yet`; `state: needs-repo`; `Use /repo <path> to choose a Git repository. /help lists commands; Ctrl+D or /exit leaves.`; hint | 0 | PASS |
| R5-oneshot-hello | one-shot: `-p "hello" --level MAX` (fresh repo with no `.naroth.json`, fresh HOME) | `naroth: error: MAX NEEDS A USABLE .NAROTH.JSON TO RUN A TASK. IT IS MISSING AT /tmp/naroth-memory-probe-x__go_5e/fixtures/repo/.naroth.json. ADD ONE AT THE REPO ROOT AND TRY AGAIN.` (stderr, stdout empty) | 4 | FAIL |

### Exact first-launch output: inside a repo with no .naroth.json (default Smart, input /exit)

```text
╭─ OMNIVARETH // LEVEL Smart ──────────────────────────────────────────────────────────────────────╮
│    .-~~~-.                                                                                       │
│   (  (o)  )                                                                                      │
│    `-...-'                                                                                       │
│ OMNIVARETH                                                                                       │
│ local coding CLI v1.0.0                                                                          │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
╭─ OMNIVARETH CHAT ────────────────────────────────────────────────────────────────────────────────╮
│ Omnivareth chat | level: Smart | repo: /tmp/naroth-memory-probe-x__go_5e/fixtures/repo           │
│ naroth coding CLI v1.0.0 | local only | stdlib only                                              │
│ NAROTH // OMNIVARETH // level Smart // repo /tmp/naroth-memory-probe-x__go_5e/fixtures/repo      │
│ repo name: repo | repo path: /tmp/naroth-memory-probe-x__go_5e/fixtures/repo                     │
│ git: on branch master | working tree clean                                                       │
│ state: needs-config | No .naroth.json yet. Repo questions work now; add one to run tests or      │
│ changes. /help lists commands; Ctrl+D or /exit leaves.                                           │
│ hint: type a task, or use /repos, /level, /help for commands.                                    │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
│ › LEVEL Smart · REPO /tmp/naroth-memory-probe-x__go_5e/fixtures/repo · STATE needs-config        │
╭─ NAROTH // Smart ────────────────────────────────────────────────────────────────────────────────╮
│ No .naroth.json in repo yet. Repo questions work now; add one to run tests or changes.           │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
› repo /tmp/naroth-memory-probe-x__go_5e/fixtures/repo │ OMNIVARETH [Smart] > naroth: goodbye.
```

### Exact first-launch output: outside any repo in an empty folder (default Smart, input /exit)

```text
╭─ OMNIVARETH // LEVEL Smart ──────────────────────────────────────────────────────────────────────╮
│    .-~~~-.                                                                                       │
│   (  (o)  )                                                                                      │
│    `-...-'                                                                                       │
│ OMNIVARETH                                                                                       │
│ local coding CLI v1.0.0                                                                          │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
╭─ OMNIVARETH CHAT ────────────────────────────────────────────────────────────────────────────────╮
│ Omnivareth chat | level: Smart | repo: (none; use /repo <path>)                                  │
│ naroth coding CLI v1.0.0 | local only | stdlib only                                              │
│ NAROTH // OMNIVARETH // level Smart // repo (none; use /repo <path>)                             │
│ repo: no repo yet                                                                                │
│ state: needs-repo | Use /repo <path> to choose a Git repository. /help lists commands; Ctrl+D or │
│ /exit leaves.                                                                                    │
│ hint: type a task, or use /repos, /level, /help for commands.                                    │
╰──────────────────────────────────────────────────────────────────────────────────────────────────╯
│ › LEVEL Smart · REPO (none) · STATE needs-repo                                                   │
› repo (none) │ OMNIVARETH [Smart] > naroth: goodbye.
```

First-run notes:

- Inside the repo, the first launch prints the Smart banner, CLI version, level, repo path, git branch/tree, `state: needs-config` guidance, hint, the no-config notice panel, and the prompt. It explains what works now and what to add for tests or changes. It never mentions `~/.naroth`, `state.json`, or that it saved the repo. It says to add `.naroth.json` but gives no recipe for making one.
- Home changes after the `/exit`-only first run in the repo: `~/.naroth/state.json` containing `{"last_repo": "<repo>"}`, plus `~/Naroth/.naroth-sessions.json` and `~/Naroth/sessions/session-1.json`. The state file is created silently at launch.
- Outside the repo, the first launch prints the same structure with `repo: no repo yet`, `state: needs-repo`, and the `/repo <path>` instruction. Home changes after the `/exit`-only run: `~/Naroth/.naroth-sessions.json` and `~/Naroth/sessions/session-1.json`; it does not create `~/.naroth` on this `/exit`-only run.
- The one-shot greeting in the first-run repo is classified as a task and fails with exit 4 before it can greet. The error gives a next step (`ADD ONE AT THE REPO ROOT AND TRY AGAIN`) but no way to create `.naroth.json`, and the failed run still writes `~/.naroth/state.json` with `last_repo`.

## Every silent place, guess, and dead end

Silent:

- Corrupt state file: falls back to Smart with no warning, and rewrites `~/.naroth/state.json` to `last_repo` only, dropping the previous level.
- First run: never mentions `~/.naroth` or `state.json` or that it saved the repo; creates the state file silently.
- Nested repo: picks the nearest inner repo and does not name the outer repo in the launch panel, answer or `/status`.
- Multi-repo parent: picks the alphabetically first repo and says which, but not why, and not that another repo exists until `/repos`.
- Empty-folder no-repo reply names only the scanned `HOME`, not the current empty folder.
- `/status` labels a repo found from cwd as `chosen: scan`.
- `/repo PATH` switch prints no picked/selected notice, only `repo: <path>`, the status line and a config notice.
- Auto-picked repo without `.naroth.json` reports `state: ready` (implicit config) while cwd-found or `/repo PATH` repo reports `state: needs-config`; the implicit-config choice is not stated.

Guesses without saying:

- Multi-repo home picks `alpha-repo` by name order; it announces the pick but not the rule or the competing repo.
- Auto-picked repos without `.naroth.json` are treated as ready using implicit config without saying so.
- One-shot `-p "hello"` inside a repo is guessed to be a coding task and sent to the task/config path instead of chat.

Dead ends:

- One-shot in an empty folder: any prompt, including `hello` and `How many functions are in x.py?`, exits 3 with `naroth: error: no repository found; use --repo PATH or run inside a Git repository` on stderr and empty stdout. No level voice, no mention of the prompt, no chat hint.
- One-shot `hello` in a repo with no `.naroth.json` exits 4 with the config-required error above. No greeting, no way to create `.naroth.json`.
- `/status` in an empty folder gives no next step (fails the way-forward part of Rule 3) but leaves the chat open.
- `/scan` is an unknown command; it leaves the chat open and points to `/help`, but it cannot switch repos.

## Three worst behaviours (exact output)

### 1. One-shot in an empty folder treats every prompt as a repo failure (exit 3)

Input (Simple and MAX gave the same output):

```text
python3 -B -m naroth_cli --plain --level MAX -p "hello"
```

Exact stderr (stdout empty):

```text
naroth: error: no repository found; use --repo PATH or run inside a Git repository
```

Exit code 3. No level voice, no `MAX`, no mention of `hello`; the same text appears for `How many functions are in x.py?` and `add a docstring to x.py`.

### 2. One-shot greeting inside a fresh repo is refused as a task that needs config (exit 4)

Input:

```text
python3 -B -m naroth_cli --plain --level MAX -p "hello"
```

Exact stderr (stdout empty):

```text
naroth: error: MAX NEEDS A USABLE .NAROTH.JSON TO RUN A TASK. IT IS MISSING AT /tmp/naroth-memory-probe-x__go_5e/fixtures/repo/.naroth.json. ADD ONE AT THE REPO ROOT AND TRY AGAIN.
```

Exit code 4. The first-run repo has no `.naroth.json`; the greeting is never answered. The failed run still creates `~/.naroth/state.json` with `last_repo`.

### 3. `/status` in an empty folder has no way forward (exit 0)

Input:

```text
/status
```

Exact Simple panel text (wrapping and borders removed):

```text
Session status: level: Simple repo: (none) chosen: none state: needs-repo approval: off (edit approval gate; use /approve on or /approve off) context: 0 folded, 0 kept (turn budget target: keep newest 6) history: 0 turn(s) undo: 0 redo: 0 diff: 0 file(s)
```

MAX version:

```text
MAX STATUS REPORT. FULL SEND. level: MAX repo: (none) chosen: none state: needs-repo MAX APPROVAL: OFF (MAX EDIT GATE; USE /APPROVE ON OR /APPROVE OFF) context: 0 folded, 0 kept (turn budget target: keep newest 6) history: 0 turn(s) undo: 0 redo: 0 diff: 0 file(s)
```

The panel is in the level voice and shows `state: needs-repo`, but it never says to run `/repo <path>` or `/help`.

## Smallest change I would make

Change only `naroth/naroth_cli/__main__.py`, function `_run_one_shot` (line 330; the missing-repo branch is around line 408-415):

1. Handle `intent == "small_talk"` before the repo/config branch, the same way the interactive chat does: return `voice.reply(goal, session.level)` as an `answered` outcome with exit 0. This fixes `-p "hello"` in an empty folder and in a first-run repo, with no config needed.
2. When `session.repo is None`, replace the fixed lowercase `no repository found; use --repo PATH or run inside a Git repository` message with a small level-voice reply (for example the existing `voice.no_repo_reply` wording, with `--repo PATH` replacing `/repo <path>` because one-shot has no `/repo` command). Keep exit 3 if that status is wanted, but the owner gets level voice and a usable next step.

For the `/status` failure, the follow-up one-liner is in `naroth/naroth_cli/chat.py` `_show_session_status` (line 1741): when `self.repo is None`, add `Use /repo <path> to choose one.` to the panel. For `/scan`, a one-line alias in `chat._command` (line 2081) could map `/scan` to `/repos` (which re-scans and lists repos); switching still needs `/repo NUMBER`.
