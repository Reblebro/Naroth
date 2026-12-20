# Round 49 audit — laptop CLI main product goal at `91ff5cb`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. Target branch `work/laptop-coding-cli` was not edited, merged, or pushed. Holdout `audit_holdouts/laptop_cli_round49_main_goal_holdout.py` and capture probe `audit_holdouts/laptop_cli_round49_probe.py` were written and compiled before the detached read-only worktree `.audit-r49` was opened. Every case used fresh temporary homes and toy repositories.

## Target

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Tip | `91ff5cb94a0cfa77068e22029413c0f2dc6b697a` (`Isolate chat sessions and correct Batch 34 redaction notes`) |
| Holdout result | **6/6 PASS**, exit 0 |
| Probe result | rc 0, JSON capture saved only for this audit and removed before commit |
| Target state | `git status --short` empty and `git diff --check` clean after all probes |

## Holdout cases

| Case | Result | Evidence |
| --- | --- | --- |
| `M1_levels_ordered_and_MAX_caps` | PASS | `--help` shows `--level {Simple,Smart,Super,Ultra,MAX}`. All five startup levels run with exact prompt/status/voice labels. `MAX` is uppercase in prompt, help, startup error and `/level MAX`; `/level max` and `/level Extreme` are refused with `invalid level: ... Use one of: Simple, Smart, Super, Ultra, MAX.` and leave the active level unchanged. `--level max` exits 2 and lists `Simple, Smart, Super, Ultra, MAX`. |
| `M2_five_voices_answer_same_question` | PASS | Same question `Who are you?` at all five levels with the same repo. Five non-empty answer bodies are different and pairwise non-identical; each output uses its own exact level name in the prompt and voice panel. |
| `M3_last_level_remembered_and_level_command` | PASS | `/level Ultra`, `/level MAX`, and `/level Simple` change the active level and saved `~/.naroth/state.json`; the next start shows the new level in startup line, prompt and `/status`. MAX stays uppercase across restart. |
| `M4_no_repo_start_scan_zero_one_many` | PASS | Without `--repo` or `/repo`: zero repos gives `repo: (none; use /repo <path>)` guidance and no dead end; one repo under `$HOME/code` is auto-selected with a usable state; three repos are all listed by `/repos`, a discovered path is shown, and there is no traceback or dead end. |
| `M5_prompt_reply_each_level_with_and_without_repo` | PASS | Every level replies in its own voice to a typed prompt with a repo and with no repo found. No-repo task-like input gives two voiced replies, no `running task`, no `planner_failed`, no `naroth: error:`, no dead end, and no `naroth-runs` directory. |
| `M6_ui_honest_non_tty_capture` | PASS | Captured non-TTY run and `--plain` run show plain visible UI text and no ANSI, carriage return, or traceback. |

Mechanical holdout corrections before the final run (requirements kept):

- The first `MAX` check used `(?i)` on the lowercase `max` pattern, so it matched the correct uppercase `MAX`. The flag was removed.
- `invalid level: max. ...` quotes the rejected user input; the label check now ignores that rejected-input span, while still checking that the valid choice list uses `MAX`.
- Voice body extraction now takes only content lines inside the box (`│ ... │`), so the prompt footer (`repo ...`) is not included in answer text.

## Five answers side by side

Question asked at every level: `Who are you?` (same toy repo passed with `--repo`; each level had a fresh HOME). Exact answer text captured from the voice box:

| Level | Exact answer |
| --- | --- |
| Simple | I'm Naroth, a local coding CLI. I run tasks in a copy and report the result. Type /help or give me a task. |
| Smart | I'm Naroth, your local coding helper. I make an isolated copy, run your tests, and show the diff. Type /help or give me a real task. |
| Super | I'm Naroth, a local coding CLI with a narrow deterministic planner, isolated work copies, and real test runs. Type /help or hand me a task. |
| Ultra | I'm Naroth, a local deterministic coding CLI. I work in an isolated copy, run configured tests, and report the diff. Use /help or state a concrete task. |
| MAX | I'M NAROTH AT MAX: A LOCAL DETERMINISTIC CODING CLI WITH ISOLATED COPIES, REAL TESTS, AND DIFFS. GIVE ME A REAL TASK. |

Each answer was shown under its own exact prompt `OMNIVARETH [<level>] >` and voice label `NAROTH // <level>`. Only the MAX answer sentence itself contains its level name; Simple, Smart, Super and Ultra use their level names in the surrounding prompt and voice label, not inside the answer sentence.

## Prompt reply text (`Hello :3` and no-repo prompt)

With a repository, `Hello :3` returned the greeting voice text:

| Level | Exact with-repo reply |
| --- | --- |
| Simple | Hello. Naroth is ready. Type /help or give me a task. |
| Smart | Hi there! Naroth here. Tell me what you'd like to fix, or type /help to see the commands. |
| Super | Hey, Naroth here. Give me the task and I'll take a look, or hit /help for the command list. |
| Ultra | Hello. Naroth is ready. State the task, or use /help for the available commands. |
| MAX | MAX IS ONLINE. GIVE ME THE TASK AND WE'LL GO FULL SEND. |

With no repository found, `Hello :3` followed by `Fix add() so it returns the sum of its inputs.` returned two voiced replies; the second reply is:

| Level | Exact no-repo reply (captured probe root `/tmp/cli-round49-probe-i3ct6cv0`) |
| --- | --- |
| Simple | I scanned /tmp/cli-round49-probe-i3ct6cv0/home-prompt-none-Simple, /tmp/cli-round49-probe-i3ct6cv0/home-prompt-none-Simple/code for Git repos and found none. Which repo path should I use? Try /repo <path>. |
| Smart | I scanned /tmp/cli-round49-probe-i3ct6cv0/home-prompt-none-Smart, /tmp/cli-round49-probe-i3ct6cv0/home-prompt-none-Smart/code for Git repos but found none. Which repo should I use? Add it with /repo <path>, like /repo ~/Naroth. |
| Super | I scanned /tmp/cli-round49-probe-i3ct6cv0/home-prompt-none-Super, /tmp/cli-round49-probe-i3ct6cv0/home-prompt-none-Super/code for Git repos and found nothing yet. Point me at one with /repo <path>; try /repo ~/Naroth. |
| Ultra | I scanned /tmp/cli-round49-probe-i3ct6cv0/home-prompt-none-Ultra, /tmp/cli-round49-probe-i3ct6cv0/home-prompt-none-Ultra/code for Git repos and found none. Give me a repo path with /repo <path>, for example /repo ~/Naroth. |
| MAX | MAX SCANNED /tmp/cli-round49-probe-i3ct6cv0/home-prompt-none-MAX, /tmp/cli-round49-probe-i3ct6cv0/home-prompt-none-MAX/code FOR GIT REPOS AND FOUND NONE. WHICH REPO PATH SHOULD MAX USE? TRY /REPO <PATH>. |

## UI honesty and terminal requirements

Captured non-TTY runs (`TERM=xterm-256color`; stdin/stdout/stderr pipes; no `--plain` and with `--plain`):

- rc 0, no `Traceback`, `has_ansi=false`, `has_cr=false`; both runs were 66336 bytes.
- Visible in the non-TTY capture: rounded Unicode panel borders (`╭╮╰╯│─`), banner `OMNIVARETH // LEVEL Smart`, launch status panel (`Omnivareth chat | level: Smart | repo: ...`, repo name/path, level/repo/state), prompt `OMNIVARETH [Smart] > `, `/help` `COMMANDS` panel, `/status` `SESSION STATUS` panel, a `NAROTH // Smart` voice panel on a typed prompt (`Hello :3`), and `naroth: goodbye.`.
- Not visible in non-TTY capture: no ANSI colour/SGR codes, no cursor hide/show or cursor-up codes, no carriage returns, no spinner or animation.

Observed in a pseudo-terminal (PTY) capture (`TERM=xterm-256color`, `COLUMNS=100`, `LINES=40`, not a visual terminal or screenshot):

- Smart PTY run: 314 ANSI sequences, including truecolor foreground SGR codes `\x1b[38;2;190;24;62m`, `\x1b[38;2;236;188;72m`, `\x1b[38;2;255;222;128m`, bold `\x1b[1m`, reset `\x1b[0m`.
- MAX PTY run: 886 ANSI sequences, including truecolor foreground/background SGR codes (`\x1b[48;2;58;16;92m`), cursor hide/show `\x1b[?25l` / `\x1b[?25h`, and cursor-up `\x1b[18A`.
- No clear-screen sequence (`\x1b[2J`/`\x1b[H`) was captured.

What needs a real terminal: ANSI colour/SGR, and MAX cursor-control/animation effects, appeared only in the PTY capture. Interactive readline line editing, history and Tab completion are documented as real-TTY-only (Target doc lines 208) and were not exercised interactively here. The task-active spinner (documented on a color TTY) was not captured because these UI captures did not run a task; do not claim a visible spinner or visual colour appearance from this audit. The target document's statements that plain/non-TTY stay clean and that ANSI colour/animation require a color TTY match the observable non-TTY and PTY differences above.

## Failed or not checked

- No holdout case failed on `91ff5cb`: **6/6 PASS**.
- Not checked: interactive readline editing/history/Tab completion; task-active spinner; actual visual terminal rendering/screenshots; Windows/macOS terminals; a real hardware terminal versus the PTY capture.
- Wording nuance: all five levels show their own exact name in prompt and voice label, but only MAX's answer sentence includes its own name; Simple, Smart, Super and Ultra answer sentences do not say their level name.

## Focused tests

Ten focused tests passed (`Ran 10 tests in 12.040s`, `OK`, exit 0): `test_level_order_max_capitalization_and_help`, `test_chat_level_voices_greetings_and_small_talk`, `test_chat_level_switch_changes_voice`, `test_chat_saved_level_resumes_default_smart_and_max_caps`, `test_chat_auto_scan_zero_repos_replies_in_voice_and_never_runs`, `test_chat_auto_scan_single_repo_autopicks_shows_status_and_runs_task`, `test_chat_auto_scan_multiple_repos_keyword_pick_and_last_repo_memory`, `test_chat_arbitrary_input_replies_all_levels_no_dead_end_or_runs`, `test_chat_plain_no_color_non_tty_and_json_clean`, `test_terminal_ui_polish_plain_and_dumb_terminal_fallback_no_ansi`.

## Readiness

Previous readiness: 939/1000. New readiness: **940/1000**.

- **+1**: the owner's six-part main goal passed its new holdout cleanly at `91ff5cb` (6/6); no new target defect was found, and the old open session/redaction issues remain held at their prior deductions.
