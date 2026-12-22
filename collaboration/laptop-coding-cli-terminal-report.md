# Laptop CLI terminal rendering report at `7cce7be`

Target commit: `7cce7bec9cc993dd5848023ca9fa30a5b2af6684` (read-only extracted copy at `/tmp/naroth-cli-target`). No product code changes.

## Method

- Every run used a fresh throwaway Git repo (`.naroth.json`, `calc.py` with `add` returning `a - b`, `names.py`, `settings.py`, `config.py`, `.env`, `test_all.py`) and a fresh `HOME`.
- Command: `/tmp/naroth-cli-target/bin/naroth chat --level <Level>` (plus `--allow-tests` for task runs). Inputs were sent through a PTY; `/exit` ended every session. All 20 run checkouts stayed clean (`git status --porcelain` empty).
- PTY runs used `pty.fork()` with `TIOCSWINSZ` set to the stated columns and 24 rows, and env `TERM=xterm-256color`, `LANG=C.UTF-8`, `LC_ALL=C.UTF-8` unless noted. Exit code was 0 in every run. No run hung.
- Captures are in [`laptop-coding-cli-terminal-captures/`](laptop-coding-cli-terminal-captures/): each run has `frame.raw` (exact PTY bytes), `frame.catv.txt` (full `cat -v`), `visible.txt` (ANSI stripped), `meta.json`, and `screen-visible.txt` / `screen-all.txt` (24-row terminal view reconstructed from the raw bytes at that width). `index.json` lists byte sizes and SHA-256 hashes.
- tmux runs at 40×24 and 80×24 cross-checked the MAX startup history (`tmux-verify/`).
- `cat -v` shows escape as `^[`, carriage return as `^M`, and UTF-8 bytes as `M-...`. The readable screen excerpts are ANSI-stripped views of the same bytes.

## Summary

| # | Check | Result | Main visual defect |
|---|---|---|---|
| 1 | Widths 40, 80, 120, 200 (`make it better`) | Panels wrap cleanly. At 40 and 80 the **prompt and user line overflow** the screen and wrap mid-word. At 120 and 200 prompt, line, and reply fit. No panel overlap or cut. | Prompt is fixed-width (93 columns here); no width handling. |
| 2 | Width 20 | **Panel titles split first** (`OMNIVARETH //` + `LEVEL Smart`; `NAROTH //` + `Smart`). Paths break every 16 columns; prompt wraps over 5 rows; reply wraps at spaces into short lines and its borders stay aligned. | No compact/minimum layout; 16-column body and wider prompt. |
| 3 | `TERM=dumb`, `NO_COLOR=1`, pipe | **0 escape bytes and 0 colour codes** in all three. Exit 0; no hang (pipe chat 0.56 s, pipe task 1.63 s). | Pipe prompt has no newline, so prompts glue to replies (`> naroth: ...`, `> ╭─ NAROTH`). |
| 4 | 200-character user line + multi-paragraph reply | User line wraps over 3 rows at 80. Task report (multi-panel reply) scrolls 84 lines in history; boxes stay intact. | Spinner + planner stderr glue on one line; long path leaves a stale 80-column spinner fragment. |
| 5 | Resize (`TIOCSWINSZ`, SIGWINCH) | Process lives; readline clears/redraws the prompt; next reply uses 40 columns; after resize to 120 `/status` uses 120 columns. Exit 0. | Prompt still exceeds 40; old panel widths do not change. |
| 6 | Startup MAX and Simple | **MAX 80×24:** 3 frames overwrite in place; one clean final banner; no junk. **MAX 40×24:** 29-row frame does not fit 24 rows; history holds 4 banner headers and cut frame fragments. **Simple:** static, one banner, clean. | MAX animation assumes frame height ≤ screen rows. |
| 7 | `/help` at 40 | **All commands readable** and present. Descriptions wrap to the left margin; command echo itself wraps (`/he` + `lp`). No cut or overlap. | Indentation lost on wrapped descriptions; prompt splits typed commands. |
| 8 | Width 80 task report + final `naroth:` line | Report panels complete (51 non-empty lines, all 80 columns). Final `naroth:` line complete in raw but hard-wraps at 80 (`...test code` / `ran...`). `› result` line is cut by the app (`... so no t...`); `› scan` wraps one letter (`.../rep` + `o`). Spinner/debug glue appears above the report. | Unboxed live lines are not wrapped or cleaned; `result` step is clipped at 88 chars. |

## 1. Widths 40, 80, 120, 200

Input in each run: `make it better`, then `/exit`. Level `Smart`, 24 rows. Capture folders: `widths-40/`, `widths-80/`, `widths-120/`, `widths-200/`.

| Width | Raw bytes | ESC bytes | Wrapped panel content? | Prompt + user line | Reply |
|---|---|---|---|---|---|
| 40 | 4347 | 238 | Yes, inside the box | 93-column logical line; wraps over 3 rows | 3 lines inside the 40-column box |
| 80 | 4743 | 168 | Yes, inside the box | 93-column logical line; wraps over 2 rows | 2 lines inside the 80-column box |
| 120 | 5197 | 132 | No | Fits (94 columns) | 1 line, fits |
| 200 | 7757 | 132 | No | Fits (94 columns) | 1 line, padded to 200 columns |

**What a person sees.** The panel body wraps at spaces (and hard-breaks long paths). Every panel line is exactly the terminal width, so the box is intact at all four widths. The prompt is not width-aware: its single logical line is 93 columns, so at 40 and 80 the terminal wraps it and splits the user's words. The reply panel does not overlap or cut text; at 40 it wraps cleanly into three lines, at 80 into two, and at 120/200 it fits. At 200 every panel is padded with many spaces so the boxes span the whole screen.

### Width 40
Full captures: [`widths-40/frame.catv.txt`](laptop-coding-cli-terminal-captures/widths-40/frame.catv.txt), [`frame.raw`](laptop-coding-cli-terminal-captures/widths-40/frame.raw). Screen view (ANSI stripped):
```text
› repo /tmp/naroth-term-w5-24405f95/runs
/widths-40/repo │ OMNIVARETH [Smart] > m
ake it better
╭─ NAROTH // Smart ────────────────────╮
│ I'm not sure what you want yet. Tell │
│ me what to fix, or type /help and    │
│ I'll show the commands.              │
╰──────────────────────────────────────╯
```
Exact `cat -v` of the prompt+input line and the reply panel:
```catv
^[[38;2;236;188;72mM-bM-^@M-: repo /tmp/naroth-term-w5-24405f95/runs/widths-40/repo M-bM-^TM-^B OMNIVARETH [Smart] > ^[[0mmake it better^M
```
```catv
^[[1m^[[38;2;236;188;72mM-bM-^UM--M-bM-^TM-^@ NAROTH // Smart M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^UM-.^[[0m^M
^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m I'm not sure what you want yet. Tell ^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m^M
^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m me what to fix, or type /help and    ^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m^M
^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m I'll show the commands.              ^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m^M
^[[1m^[[38;2;236;188;72mM-bM-^UM-0M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^UM-/^[[0m^M
```
Startup at 40 also wraps the launch panel path as `.../runs/wi` + `dths-40/repo` and repeats the border around wrapped status rows; no border is longer than 40 columns.

### Width 80
Full captures: [`widths-80/frame.catv.txt`](laptop-coding-cli-terminal-captures/widths-80/frame.catv.txt), [`frame.raw`](laptop-coding-cli-terminal-captures/widths-80/frame.raw). Screen view:
```text
› repo /tmp/naroth-term-w5-24405f95/runs/widths-80/repo │ OMNIVARETH [Smart] > m
ake it better
╭─ NAROTH // Smart ────────────────────────────────────────────────────────────╮
│ I'm not sure what you want yet. Tell me what to fix, or type /help and I'll  │
│ show the commands.                                                           │
╰──────────────────────────────────────────────────────────────────────────────╯
› repo /tmp/naroth-term-w5-24405f95/runs/widths-80/repo │ OMNIVARETH [Smart] > /
```
Exact `cat -v` of the prompt+input line and the reply panel:
```catv
^[[38;2;236;188;72mM-bM-^@M-: repo /tmp/naroth-term-w5-24405f95/runs/widths-80/repo M-bM-^TM-^B OMNIVARETH [Smart] > ^[[0mmake it better^M
```
```catv
^[[1m^[[38;2;236;188;72mM-bM-^UM--M-bM-^TM-^@ NAROTH // Smart M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^UM-.^[[0m^M
^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m I'm not sure what you want yet. Tell me what to fix, or type /help and I'll  ^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m^M
^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m show the commands.                                                           ^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m^M
^[[1m^[[38;2;236;188;72mM-bM-^UM-0M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^UM-/^[[0m^M
```
At 80 the prompt ends `> m` on row 1 and `ake it better` starts row 2, so `make` is split. The reply box is intact and its two content rows are exactly 80 columns.

### Width 120
Full captures: [`widths-120/frame.catv.txt`](laptop-coding-cli-terminal-captures/widths-120/frame.catv.txt), [`frame.raw`](laptop-coding-cli-terminal-captures/widths-120/frame.raw). All 24 logical lines fit on screen; no wrap. Exact `cat -v` of prompt+input line:
```catv
^[[38;2;236;188;72mM-bM-^@M-: repo /tmp/naroth-term-w5-24405f95/runs/widths-120/repo M-bM-^TM-^B OMNIVARETH [Smart] > ^[[0mmake it better^M
```
Readable reply rows (exact ANSI-stripped rows, all 120 columns):
```text
╭─ NAROTH // Smart ────────────────────────────────────────────────────────────────────────────────────────────────────╮
│ I'm not sure what you want yet. Tell me what to fix, or type /help and I'll show the commands.                       │
╰──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯
```
`frame.catv.txt` has the exact bytes of all three rows. The user line and reply fit; no wrap, overlap, or cut.

### Width 200
Full captures: [`widths-200/frame.catv.txt`](laptop-coding-cli-terminal-captures/widths-200/frame.catv.txt), [`frame.raw`](laptop-coding-cli-terminal-captures/widths-200/frame.raw). Exact `cat -v` of prompt+input line:
```catv
^[[38;2;236;188;72mM-bM-^@M-: repo /tmp/naroth-term-w5-24405f95/runs/widths-200/repo M-bM-^TM-^B OMNIVARETH [Smart] > ^[[0mmake it better^M
```
The reply box is 200 columns wide; its content line has 103 trailing spaces before the right border. No wrap, overlap, or cut; only excessive empty padding.

## 2. Width 20

Same run at 20×24. Full captures: [`widths-20/frame.catv.txt`](laptop-coding-cli-terminal-captures/widths-20/frame.catv.txt), [`widths-20/screen-all.txt`](laptop-coding-cli-terminal-captures/widths-20/screen-all.txt).

**What breaks first.** The panel title breaks first: `OMNIVARETH // LEVEL Smart` is wider than the 14-column title area, so it splits into a top line `╭─ OMNIVARETH // ──╮` and a second bordered row `│ LEVEL Smart      │`. The launch panel does the same (`OMNIVARETH` then `CHAT`), and the reply panel does `NAROTH //` then `Smart`. Next, startup body text and repo paths are hard-broken every 16 columns (`/tmp/naroth-term`, `-w5-24405f95/run`, `s/widths-20/repo`). The 93-column prompt wraps across 5 rows and splits `OMNIVARETH` (`OM` / `NIVARETH`) and `make` (`m` / `ake`). No characters are lost; the reply wraps at spaces into short lines and its borders stay aligned.

Screen view (startup top, then status/prompt/reply/exit; 52 history lines exist above this view):
```text
╭─ OMNIVARETH // ──╮
│ LEVEL Smart      │
│    .-~~~-.       │
│   (  (o)  )      │
│    `-...-'       │
│ OMNIVARETH       │
│ local coding CLI │
│ v1.0.0           │
╰──────────────────╯
╭─ OMNIVARETH ─────╮
...
│ › LEVEL Smart ·  │
│ REPO             │
│ /tmp/naroth-term │
│ -w5-24405f95/run │
│ s/widths-20/repo │
│ · STATE ready    │
› repo /tmp/naroth-t
erm-w5-24405f95/runs
/widths-20/repo │ OM
NIVARETH [Smart] > m
ake it better
╭─ NAROTH // ──────╮
│ Smart            │
│ I'm not sure     │
│ what you want    │
│ yet. Tell me     │
│ what to fix, or  │
│ type /help and   │
│ I'll show the    │
│ commands.        │
╰──────────────────╯
› repo /tmp/naroth-t
erm-w5-24405f95/runs
/widths-20/repo │ OM
NIVARETH [Smart] > /
exit
naroth: goodbye.
```
Exact `cat -v` of prompt+input line and reply panel:
```catv
^[[38;2;236;188;72mM-bM-^@M-: repo /tmp/naroth-term-w5-24405f95/runs/widths-20/repo M-bM-^TM-^B OMNIVARETH [Smart] > ^[[0mmake it better^M
```
```catv
^[[1m^[[38;2;236;188;72mM-bM-^UM--M-bM-^TM-^@ NAROTH // M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^UM-.^[[0m^M
^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m ^[[1m^[[38;2;236;188;72mSmart^[[0m            ^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m^M
^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m I'm not sure     ^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m^M
^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m what you want    ^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m^M
^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m yet. Tell me     ^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m^M
^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m what to fix, or  ^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m^M
^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m type /help and   ^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m^M
^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m I'll show the    ^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m^M
^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m commands.        ^[[1m^[[38;2;236;188;72mM-bM-^TM-^B^[[0m^M
^[[1m^[[38;2;236;188;72mM-bM-^UM-0M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^UM-/^[[0m^M
```

## 3. TERM=dumb, NO_COLOR=1, and a pipe

| Run | TTY? | Level | Exit | Bytes | ESC | SGR | Time |
|---|---|---|---|---|---|---|---|
| `dumb-80` | PTY 80×24 | Smart | 0 | 3171 | 0 | 0 | — |
| `nocolor-80` | PTY 80×24 | Smart | 0 | 3263 | 0 | 0 | — |
| `pipe-chat-80` | pipe | Smart | 0 | stdout 3217, stderr 0 | stdout 0, stderr 0 | 0 | 0.56 s |
| `pipe-task-80` | pipe | Smart | 0 | stdout 8806, stderr 317 | stdout 0, stderr 0 | 0 | 1.63 s |

`dumb-80` and `nocolor-80` ran inside a real PTY (so color would normally be on); both still emitted **0 ESC bytes, 0 SGR codes, and no animation/readline control bytes**. Pipe runs used a file on stdin (`make it better\n/exit\n` and `Fix add() so 2 + 3 = 5.\n/exit\n`), not a TTY. They emitted **0 ESC bytes and 0 SGR codes** in stdout and stderr. Both pipes exited 0 with no hang (0.56 s and 1.63 s). The task pipe's stderr has two plain warning lines and no escapes.

**TERM=dumb / NO_COLOR=1.** Plain panels, plain prompt, echoed input, normal line breaks. No stray escapes. Example readable output from `dumb-80` (identical plain form in `nocolor-80`):
```text
› repo /tmp/naroth-term-w5-24405f95/runs/dumb-80/repo │ OMNIVARETH [Smart] > make it better
╭─ NAROTH // Smart ────────────────────────────────────────────────────────────╮
│ I'm not sure what you want yet. Tell me what to fix, or type /help and I'll  │
│ show the commands.                                                           │
╰──────────────────────────────────────────────────────────────────────────────╯
› repo /tmp/naroth-term-w5-24405f95/runs/dumb-80/repo │ OMNIVARETH [Smart] > /exit
naroth: goodbye.
```
Full plain `cat -v`: [`dumb-80/frame.catv.txt`](laptop-coding-cli-terminal-captures/dumb-80/frame.catv.txt), [`nocolor-80/frame.catv.txt`](laptop-coding-cli-terminal-captures/nocolor-80/frame.catv.txt).

**Pipe defect.** On a pipe no input is echoed, and `ChatSession._read` writes the prompt without a newline. The next output starts on the same line. `pipe-chat-80` has `...OMNIVARETH [Smart] > ╭─ NAROTH // Smart...`; `pipe-task-80` has `...OMNIVARETH [Smart] > naroth: running task...` and `... > › scan ...`. Readable excerpt from `pipe-chat-80`:
```text
› repo /tmp/naroth-term-w5-24405f95/runs/pipe-chat-80/repo │ OMNIVARETH [Smart] > ╭─ NAROTH // Smart ────────────────────────────────────────────────────────────╮
│ I'm not sure what you want yet. Tell me what to fix, or type /help and I'll  │
│ show the commands.                                                           │
╰──────────────────────────────────────────────────────────────────────────────╯
› repo /tmp/naroth-term-w5-24405f95/runs/pipe-chat-80/repo │ OMNIVARETH [Smart] > naroth: goodbye.
```
Exact `cat -v` of the pipe prompt and glued reply border (`pipe-chat-80`):
```catv
OMNIVARETH [Smart] > M-bM-^UM--M-bM-^TM-^@ NAROTH // Smart M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^UM-.
M-bM-^TM-^B I'm not sure what you want yet. Tell me what to fix, or type /help and I'll  M-bM-^TM-^B
M-bM-^TM-^B show the commands.                                                           M-bM-^TM-^B
M-bM-^UM-0M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^UM-/
M-bM-^@M-: repo /tmp/naroth-term-w5-24405f95/runs/pipe-chat-80/repo M-bM-^TM-^B OMNIVARETH [Smart] > naroth: goodbye.
```
Exact `cat -v` of the task pipe prompt glued to the plain task-progress line (`pipe-task-80`):
```catv
 M-bM-^TM-^B
M-bM-^@M-: repo /tmp/naroth-term-w5-24405f95/runs/pipe-task-80/repo M-bM-^TM-^B OMNIVARETH [Smart] > naroth: running task at level Smart in /tmp/naroth-term-w5-24405f95/runs/pipe-task-80/repo
naroth: thinking at level Smart
naroth: reading repository at level Smart
```
Full captures: [`pipe-chat-80/`](laptop-coding-cli-terminal-captures/pipe-chat-80/), [`pipe-task-80/`](laptop-coding-cli-terminal-captures/pipe-task-80/).

## 4. 200-character user line and multi-paragraph reply

Width 80, level `Smart`, `--allow-tests`. Input line (exactly 200 characters):

```text
Fix add() in calc.py so 2 + 3 = 5. Keep this change small and clear. Do not touch other files. Please keep the existing tests passing and the patch easy to review. Keep the code simple and super safe.
```

**What a person sees.** The prompt occupies row 1; the 200-character user line fills three rows (80 + 80 + 40 columns) with hard breaks at column 80 (`...Do not touc` / `h other files...`). The reply is not multi-paragraph prose: it is a multi-panel report (`TASK RESULT`, `DIFF`, `TEST SUMMARY`) plus a final one-line explanation. It scrolls: 108 logical lines total, 84 in scrollback and 24 on screen at the end. The panels stay aligned; nothing in the report overlays another panel. The task startup spinner is corrupted as in item 8: a stale first spinner row stays in history (`· running task at level Smart in .../long200-80/re`) because the line is 82 columns and wraps, and the planner diagnostic is glued to the spinner (`• reading repository at level Smartnaroth planner...`).

Screen excerpt around the user line and task start (ANSI-stripped, 80 columns):
```text
› repo /tmp/naroth-term-w5-24405f95/runs/long200-80/repo │ OMNIVARETH [Smart] >
Fix add() in calc.py so 2 + 3 = 5. Keep this change small and clear. Do not touc
h other files. Please keep the existing tests passing and the patch easy to revi
ew. Keep the code simple and super safe.
· running task at level Smart in /tmp/naroth-term-w5-24405f95/runs/long200-80/re
• reading repository at level Smartnaroth planner round 1 planned tool=native_pl
anner path=calc.py reason=example-repair
WARNING: running project tests directly on the host WITHOUT a sandbox: python3 -
m unittest -q. This executes repository code with your user permissions and can
read or write files outside the working copy. The code is not trusted.
› scan    scanned 5 source files in /tmp/naroth-term-w5-24405f95/runs/long200-80
```
Exact `cat -v` of the spinner + planner diagnostic region:
```catv
^[[?25l^M^[[38;2;236;188;72mM-BM-7 running task at level Smart in /tmp/naroth-term-w5-24405f95/runs/long200-80/repo^[[0m^[[K^M^[[38;2;236;188;72mM-BM-7 thinking at level Smart^[[0m^[[K^M^[[38;2;236;188;72mM-bM-^@M-" thinking at level Smart^[[0m^[[K^M^[[38;2;236;188;72mM-bM-^@M-" reading repository at level Smart^[[0m^[[Knaroth planner round 1 planned tool=native_planner path=calc.py reason=example-repair^M
```
Final explanation wrap (same as the 113-column line):
```text
naroth: I changed calc.py. Tests reported success. I cannot prove the test code
ran, so no test skill is awarded.
```
Full captures: [`long200-80/frame.catv.txt`](laptop-coding-cli-terminal-captures/long200-80/frame.catv.txt), [`long200-80/screen-all.txt`](laptop-coding-cli-terminal-captures/long200-80/screen-all.txt).

## 5. Window resize (TIOCSWINSZ / SIGWINCH)

Start 80×24; resize to 40 columns while at the prompt, run `make it better`, resize to 120, run `/status`, then `/exit`. `TIOCSWINSZ` on the PTY master delivered `SIGWINCH` to the foreground process group. Exit 0; no hang.

Readline handled the signal and redrew the prompt. Exact `cat -v` of the immediate bytes after 80→40 (124 bytes):
```catv
^M^[[K^M^[[A^[[K^M^[[38;2;236;188;72mM-bM-^@M-: repo /tmp/naroth-term-w5-24405f95/runs/resize-80-40-120/repo M-bM-^TM-^B OMNIVARETH [Smart] > ^[[0m
```
Exact `cat -v` of the immediate bytes after 40→120 (131 bytes):
```catv
^M^[[K^M^[[A^[[K^M^[[A^[[K^M^[[38;2;236;188;72mM-bM-^@M-: repo /tmp/naroth-term-w5-24405f95/runs/resize-80-40-120/repo M-bM-^TM-^B OMNIVARETH [Smart] > ^[[0m
```
After the first resize, the reply panel is 40 columns wide (3 content rows). Visible excerpt:
```text
╭─ NAROTH // Smart ────────────────────╮
│ I'm not sure what you want yet. Tell │
│ me what to fix, or type /help and    │
│ I'll show the commands.              │
╰──────────────────────────────────────╯
```
After the second resize, `/status` renders at 120 columns (12 box rows, all 120 columns). Visible excerpt:
```text
╭─ SESSION STATUS ─────────────────────────────────────────────────────────────────────────────────────────────────────╮
│ Here is your current session.                                                                                        │
│   level: Smart                                                                                                       │
│   repo: /tmp/naroth-term-w5-24405f95/runs/resize-80-40-120/repo                                                      │
... (12 box rows, each 120 columns) ...
╰──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯
```
**What a person sees.** No crash or garble from resizing itself. `^M^[[K` clears the cursor row and `^M^[[A^[[K` clears the wrapped prompt row(s) before redrawing at the new width. New output wraps at the new width. Old report content is left as written; the prompt after the 40-column redraw still overflows 40 columns and wraps again.
Full captures: [`resize-80-40-120/frame.catv.txt`](laptop-coding-cli-terminal-captures/resize-80-40-120/frame.catv.txt), [`meta.json`](laptop-coding-cli-terminal-captures/resize-80-40-120/meta.json).

## 6. Startup at MAX and Simple

| Run | Raw bytes | ESC bytes | Animation | Frame height | Banner headers in tmux history | Result |
|---|---|---|---|---|---|---|
| MAX 80×24 | 15945 | 734 | 3 frames, 0.07 s each | 18 rows | 1 | Clean; frames overwrite in place |
| MAX 40×24 | 18975 | 1229 | 3 frames, 0.07 s each | 29 rows | 4 | Repeated partial frames in history |
| Simple 80×24 | 3405 | 125 | None | 4 rows | 1 | Clean; static banner |

**MAX 80×24.** All three frames fit in 24 rows. The animation uses `^[[18A` to return to the top each time and overwrites every line; after the last frame it shows the cursor and prints the final static banner. There are no duplicate banner headers and no junk lines. Exact `cat -v` excerpts: start, cursor return, end of animation:
```catv
^[[?25l^[[48;2;58;16;92m^[[1m^[[38;2;255;222;128mM-bM-^UM--M-bM-^TM-^@ OMNIVARETH // LEVEL MAX M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^UM-.^[[0m^M^M
```
```catv
^[[18A^M^[[48;2;58;16;92m^[[1m^[[38;2;255;222;128mM-bM-^UM--M-bM-^TM-^@ OMNIVARETH // LEVEL MAX M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^UM-.^[[0m^M^M
```
```catv
^[[18A^M^[[?25h^[[48;2;58;16;92m^[[1m^[[38;2;255;222;128mM-bM-^UM--M-bM-^TM-^@ OMNIVARETH // LEVEL MAX M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^UM-.^[[0m^M
```
tmux history starts with one clean banner:
```text
╭─ OMNIVARETH // LEVEL MAX ────────────────────────────────────────────────────╮
│                  .          *          .                                     │
│            .-''''''''''''''''''-.                                            │
│         .-'    .-'''''''''-.    '-.          *                               │
│        /      /   .-~~~~~~~-.   \      \                                     │
│       |      |   (   ( o )   )   |      |    .                               │
│        \      \   `-~~~~~~~-'   /      /                                     │
│         '-.    '-...........-'    .-'        *                               │
│            '-'''''''''''''''''-'                                             │
│ OMNIVARETH // local coding eclipse                                           │
│ local coding CLI v1.0.0                                                      │
│  ###   #   #  #   #   ###   #   #   ###   ####   #####  #####  #   #         │
```
**MAX 40×24.** Wrapping makes the banner 29 rows high, more than the 24-row screen. Each frame scrolls 5 rows into history, but `^[[29A` can only move to row 0 of the visible screen. The next frame starts 5 rows below the previous frame's top, so each frame leaves 5 rows of fragments behind. tmux history contains **4 `OMNIVARETH // LEVEL MAX` headers** (3 animated frames + final banner); the PTY screen emulation shows 55 lines of scrollback above the 24 visible rows. Exact `cat -v` around `^[[29A`:
```catv
^[[29A^M^[[48;2;58;16;92m^[[1m^[[38;2;255;222;128mM-bM-^UM--M-bM-^TM-^@ OMNIVARETH // LEVEL MAX M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^UM-.^[[0m^M^M
```
tmux history (first 22 lines; see `tmux-verify/max-40-history.txt`):
```text
╭─ OMNIVARETH // LEVEL MAX ────────────╮
│              *          .          * │
│            .-''''''''''''''''''-.    │
│         .-'    .-'''''''''-.    '-.  │
│ *                                    │
│        /      /   .-~~~~~~~-.   \    │
╭─ OMNIVARETH // LEVEL MAX ────────────╮
│           *             .            │
│ *                                    │
│            .-''''''''''''''''''-.    │
│         .-'    .-'''''''''-.    '-.  │
│ *                                    │
│        /      /   .-~~~~~~~-.   \    │
╭─ OMNIVARETH // LEVEL MAX ────────────╮
│                  .          *        │
│ .                                    │
│            .-''''''''''''''''''-.    │
│         .-'    .-'''''''''-.    '-.  │
│ *                                    │
│        /      /   .-~~~~~~~-.   \    │
╭─ OMNIVARETH // LEVEL MAX ────────────╮
│                  .          *        │
```
**Simple 80×24.** No animation, no cursor hide/show, no cursor-up; only SGR color codes. Banner printed once. Exact `cat -v` start:
```catv
^[[1m^[[38;2;104;214;156mM-bM-^UM--M-bM-^TM-^@ OMNIVARETH // LEVEL Simple M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^TM-^@M-bM-^UM-.^[[0m^M
```
Visible top of screen:
```text
╭─ OMNIVARETH // LEVEL Simple ─────────────────────────────────────────────────╮
│ OMNIVARETH                                                                   │
│ local coding CLI v1.0.0                                                      │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ OMNIVARETH CHAT // Simple ──────────────────────────────────────────────────╮
│ Omnivareth chat | level: Simple | repo:                                      │
│ /tmp/naroth-term-w5-24405f95/runs/startup-simple-80/repo                     │
│ naroth coding CLI v1.0.0 | local only | stdlib only                          │
│ NAROTH // OMNIVARETH // level Simple // repo                                 │
```
Full captures: [`startup-max-80/`](laptop-coding-cli-terminal-captures/startup-max-80/), [`startup-max-40/`](laptop-coding-cli-terminal-captures/startup-max-40/), [`startup-simple-80/`](laptop-coding-cli-terminal-captures/startup-simple-80/), [`tmux-verify/`](laptop-coding-cli-terminal-captures/tmux-verify/).

## 7. `/help` at width 40

Level `Smart`, 40×24, input `/help`. **Every command is readable** and present. No command name is cut. Descriptions wrap to the left margin, so the neat command/description alignment is lost. The typed `/help` itself is split by the narrow prompt: screen rows show `/he` then `lp`.

Prompt + typed command on screen:
```text
› repo /tmp/naroth-term-w5-24405f95/runs
/help-40/repo │ OMNIVARETH [Smart] > /he
lp
╭─ COMMANDS ───────────────────────────╮
│ Commands:                            │
│ Hi there! Here is the command menu.  │
```
Exact `cat -v` of the prompt+`/help` line:
```catv
^[[38;2;236;188;72mM-bM-^@M-: repo /tmp/naroth-term-w5-24405f95/runs/help-40/repo M-bM-^TM-^B OMNIVARETH [Smart] > ^[[0m/help^M
```
Help panel (ANSI-stripped, exact 40-column rows):
```text
╭─ COMMANDS ───────────────────────────╮
│ Commands:                            │
│ Hi there! Here is the command menu.  │
│ Type a task line whenever you are    │
│ ready.                               │
│ approval: off (edit approval gate;   │
│ change it with /approve on or        │
│ /approve off)                        │
│   /help, /       show this help and  │
│ command menu                         │
│   /status        check the level,    │
│ repo choice, and last task result    │
│   /compact       fold older turns    │
│ into a short summary line            │
│   /new           start a fresh       │
│ conversation and clear old turns     │
│   /clear         wipe the chat       │
│ context and visible history; level,  │
│ repo, undo stay                      │
│   /resume        reload the saved    │
│ session; launch with naroth          │
│ --continue for the same start        │
│   /sessions      view saved          │
│ sessions; /sessions <n> restores     │
│ one; /sessions remove <n> frees it   │
│   /init          scan this repo and  │
│ write NAROTH.md instructions         │
│   /undo          take back the last  │
│ edit Naroth made, safely             │
│   /redo          bring back the last │
│ edit Naroth undid                    │
│   /diff [PATH]  review the applied   │
│ change, one file, or --stat counts   │
│   /approve on or /approve off        │
│ switch the edit approval gate on or  │
│ off                                  │
│   /repo [PATH]   view or switch the  │
│ target Git repository                │
│   /repos         list the            │
│ repositories the auto-scan found     │
│   /level [NAME]  change the voice:   │
│ Simple, Smart, Super, Ultra, MAX     │
│   /exit, /quit   leave the chat      │
│ (Ctrl+D also leaves)                 │
│ Tasks run locally in an isolated     │
│ copy. Full access, root,             │
│ apply-patch, and allow-tests stay    │
│ off unless set at startup.           │
╰──────────────────────────────────────╯
```
Full captures: [`help-40/frame.catv.txt`](laptop-coding-cli-terminal-captures/help-40/frame.catv.txt), [`help-40/visible.txt`](laptop-coding-cli-terminal-captures/help-40/visible.txt).

## 8. Width 80 task report and final `naroth:` line

Level `Smart`, 80×24, `--allow-tests`, input `Fix add() so 2 + 3 = 5.`, then `/exit`. Exit 0.

**Task report panel:** all 51 non-empty logical lines from the first `TASK RESULT` border to the last `TEST SUMMARY` border are exactly 80 columns; long paths and rows wrap **inside** the boxes. Every panel line is complete. The pre-report step lines are not in a panel and are not width-aware: `› scan` is 81 columns and wraps its last `o` onto the next row; `› result` is 98 columns, wraps, and is **cut by the app** at `... so no t...` (the full text ends `...so no test skill is awarded.`). The `Usage ->` line is 77 columns and complete.

**Final `naroth:` line:** the raw line is complete (113 columns), but the app writes it without wrapping. At 80 columns it hard-wraps into `...test code` / `ran, so no test skill is awarded.`, splitting the phrase `code ran` across rows.

**Spinner/stderr collision:** `naroth planner round 1 planned...` is written to stderr while the spinner line has no newline. The spinner prefix `• reading repository at level Smart` stays glued to the diagnostic and is never cleaned. Screen excerpt around task start:
```text
› repo /tmp/naroth-term-w5-24405f95/runs/task80/repo │ OMNIVARETH [Smart] > Fix
add() so 2 + 3 = 5.
• reading repository at level Smartnaroth planner round 1 planned tool=native_pl
anner path=calc.py reason=example-repair
WARNING: running project tests directly on the host WITHOUT a sandbox: python3 -
m unittest -q. This executes repository code with your user permissions and can
read or write files outside the working copy. The code is not trusted.
› scan    scanned 5 source files in /tmp/naroth-term-w5-24405f95/runs/task80/rep
o
› plan    native-naroth-planner, strategy=example-repair, 1 edit
› edit    1 file: calc.py (+1/-1)
› test    baseline failed -> after passed_unverified (direct-unsandboxed)
› result  PASSED_UNVERIFIED - Tests reported success. I cannot prove the test co
de ran, so no t...
```
Exact `cat -v` of the spinner + planner diagnostic:
```catv
^[[?25l^M^[[38;2;236;188;72mM-BM-7 running task at level Smart in /tmp/naroth-term-w5-24405f95/runs/task80/repo^[[0m^[[K^M^[[38;2;236;188;72mM-BM-7 thinking at level Smart^[[0m^[[K^M^[[38;2;236;188;72mM-bM-^@M-" thinking at level Smart^[[0m^[[K^M^[[38;2;236;188;72mM-bM-^@M-" reading repository at level Smart^[[0m^[[Knaroth planner round 1 planned tool=native_planner path=calc.py reason=example-repair^M
```
Screen excerpt around the `› result` cut and final `naroth:` line:
```text
Usage -> files changed 1|lines added 1|lines removed 1|steps 1|commands run 2
naroth: I changed calc.py. Tests reported success. I cannot prove the test code
ran, so no test skill is awarded.
› repo /tmp/naroth-term-w5-24405f95/runs/task80/repo │ OMNIVARETH [Smart] > /exi
t
naroth: goodbye.
```
Exact `cat -v` from `Usage ->` through goodbye:
```catv
Usage -> files changed 1|lines added 1|lines removed 1|steps 1|commands run 2^[[0m^M
naroth: I changed calc.py. Tests reported success. I cannot prove the test code ran, so no test skill is awarded.^M
^[[38;2;236;188;72mM-bM-^@M-: repo /tmp/naroth-term-w5-24405f95/runs/task80/repo M-bM-^TM-^B OMNIVARETH [Smart] > ^[[0m/exit^M
naroth: goodbye.
```
Full captures: [`task80/frame.catv.txt`](laptop-coding-cli-terminal-captures/task80/frame.catv.txt), [`task80/screen-all.txt`](laptop-coding-cli-terminal-captures/task80/screen-all.txt), [`task80/meta.json`](laptop-coding-cli-terminal-captures/task80/meta.json).

## Captures and metadata

All captures are under [`laptop-coding-cli-terminal-captures/`](laptop-coding-cli-terminal-captures/). `index.json` has sizes and SHA-256 hashes. Run metadata:

| Run | Size / mode | Level | Exit | Bytes | ESC | SGR | Time |
|---|---|---|---|---|---|---|---|
| `widths-20` | 20×24 PTY | Smart | 0 | 5643 | 413 | 413 | — |
| `widths-40` | 40×24 PTY | Smart | 0 | 4347 | 238 | 238 | — |
| `widths-80` | 80×24 PTY | Smart | 0 | 4743 | 168 | 168 | — |
| `widths-120` | 120×24 PTY | Smart | 0 | 5197 | 132 | 132 | — |
| `widths-200` | 200×24 PTY | Smart | 0 | 7757 | 132 | 132 | — |
| `dumb-80` | 80×24 PTY | Smart | 0 | 3171 | 0 | 0 | — |
| `nocolor-80` | 80×24 PTY | Smart | 0 | 3263 | 0 | 0 | — |
| `long200-80` | 80×24 PTY | Smart | 0 | 15665 | 635 | 635 | — |
| `resize-80-40-120` | 80×24 PTY | Smart | 0 | 7435 | 254 | 254 | — |
| `startup-max-80` | 80×24 PTY | MAX | 0 | 15945 | 734 | 734 | — |
| `startup-max-40` | 40×24 PTY | MAX | 0 | 18975 | 1229 | 1229 | — |
| `startup-simple-80` | 80×24 PTY | Simple | 0 | 3405 | 125 | 125 | — |
| `help-40` | 40×24 PTY | Smart | 0 | 8660 | 502 | 502 | — |
| `task80` | 80×24 PTY | Smart | 0 | 15123 | 622 | 622 | — |
| `pipe-chat-80` | pipe | Smart | 0 | stdout 3217, stderr 0 | 0 | 0 | 0.56 s |
| `pipe-task-80` | pipe | Smart | 0 | stdout 8806, stderr 317 | 0 | 0 | 1.63 s |

## Defects

1. **Spinner + planner stderr glue and stale wrapped spinner line** (items 4, 8). At width 80, `begin_work` writes a `\r` spinner line, `end_work` clears only one row, and `_emit` prints planner diagnostics to stderr without clearing it. Result: `• reading repository at level Smartnaroth planner round 1 planned...` stays in history. When the spinner label is longer than the width (`long200-80`, 82 columns), the first 80-column row stays as `· running task at level Smart in .../long200-80/re`. Code: `presenter.py` `begin_work`/`tick`/`end_work`, `__main__.py` `_emit`.
2. **Prompt is not width-aware** (items 1, 2, 4, 7, 8). `theme.render_prompt` prints the absolute repo path and level with no width limit: 93 columns in these runs. At 40 and 80 the terminal wraps it, splits user words (`m` / `ake`, `/he` / `lp`), and pushes the input to later rows. At 20 it takes 5 rows.
3. **MAX animation breaks when the frame exceeds screen rows** (item 6). At 40×24 the 29-row frame cannot be overwritten by `^[[29A`; tmux history has 4 banner headers and cut pieces (`│ * │`, `│ / │`, etc.). MAX 80×24 is clean.
4. **Pipe prompt has no newline** (item 3). `ChatSession._read` writes the prompt and reads a line; with no TTY echo, the reply border or `naroth:` line starts on the same row (`> ╭─ NAROTH`, `> naroth: running...`, `> › scan`).
5. **Unboxed step and summary lines are cut/wrapped at width 80** (item 8). `› result` is clipped at 88 value chars (`... so no t...`); `› scan` wraps one letter; final `naroth:` line wraps mid-phrase; panel boxes remain complete.
6. **Small-width layout** (items 2, 7). At 20 columns titles split into a second bordered row and paths hard-break every 16 columns; at 40 `/help` descriptions lose indentation and prompt-splitting breaks typed commands. No command text is lost.

## Three worst visual defects

1. **Task run garbles a line at normal width 80.** The spinner and planner diagnostic share one row (`• reading repository at level Smartnaroth planner...`); long paths leave a stale wrapped spinner fragment in scrollback. This happens on every task in a real terminal.
2. **The prompt is wider than the screen at 40 and 80 columns.** It wraps over 2–5 rows and splits the repo path, commands (`/he` / `lp`), and user words (`m` / `ake`). A person cannot type a clean line at a common narrow width.
3. **MAX startup leaves repeated animation frames in scrollback at 40×24.** The 29-row frame is taller than the 24-row screen; history shows four banner headers and cut fragments instead of one clean banner.

## Smallest change I would make

In `presenter.py`, before drawing the spinner, check the rendered frame width against `_terminal_width()` (and stop the spinner before any non-spinner output such as `_emit`'s stderr diagnostics). When it does not fit, use the existing non-TTY line (`naroth: ...`) instead of `\r` overwrite. That is a small guard in `begin_work`/`tick`, and it removes the worst defect: the glued line and stale wrapped spinner. (The prompt and MAX animation are separate small fixes; see items 1 and 6.)
