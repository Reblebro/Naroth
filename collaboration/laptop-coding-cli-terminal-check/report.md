# Terminal check at `3961beb`

- Baseline commit: `3961beb39e913f26c1f7ff0f58fcfd9d54f8c138`
- Rows: 18 total, **5 pass**, **13 fail**.
- Every row is checked automatically from saved capture bytes. Captures are in `captures/`.
- Re-run: `python3 collaboration/laptop-coding-cli-terminal-check/run_checks.py --commit 3961beb39e913f26c1f7ff0f58fcfd9d54f8c138`
- Prompt widths 120 and 200 share row 1.4 to keep the required total of 18 rows; all five widths are checked.
- On boxed reply rows, trailing spaces are the run of 0x20 bytes between the last text byte and the closing border; literal end-of-line trailing spaces are also checked (max 0).
- For /help indent, a wrapped description must keep at least the 2-space indent of its command entry; a flush-left continuation fails.
- MAX history means scrollback plus final screen rows from the PTY screen emulator; frames are measured from the raw animation bytes.

## Results

| Row | Test | Width | Check | Result | Evidence |
|---|---|---|---|---|---|
| 1.1 | Prompt width 20 | 20 | no rendered row wider than terminal; no word, command, or path split | **FAIL** | row 93 > 20 (bytes=97); split repo path, OMNIVARETH, make, /help; boundary p/naroth-t\|erm-w6-244 |
| 1.2 | Prompt width 40 | 40 | no rendered row wider than terminal; no word, command, or path split | **FAIL** | row 93 > 40 (bytes=97); split repo path, make, /help; boundary 05f95/runs\|/widths-40 |
| 1.3 | Prompt width 80 | 80 | no rendered row wider than terminal; no word, command, or path split | **FAIL** | row 93 > 80 (bytes=97); split make, /help; boundary Smart] > m\|ake it bet |
| 1.4 | Prompt width 120 + 200 | 120,200 | no rendered row wider than terminal; no word, command, or path split | **PASS** | 120: prompt rows max 94 <= 120; max logical row 120 <= 120; screen max 120 <= 120; prompt lines 2/2; no split token; 200: prompt rows max 94 <= 200; max logical row 200 <= 200; screen max 200 <= 200; prompt lines 2/2; no split token |
| 2.1 | Spinner + other output on one row (task80) | 80 | no spinner text and other output on one row | **FAIL** | glued row: • reading repository at level Smartnaroth planner round 1 planned tool=native_pl; raw bytes: ^[[38;2;236;188;72mM-bM-^@M-" reading repository at level Smart^[[0m^[[Knaroth planner round 1 planned tool=native_planner path=calc.p |
| 2.2 | Spinner fragment in scrollback (task80) | 80 | no spinner fragment in scrollback | **FAIL** | scrollback row (78 lines): • reading repository at level Smartnaroth planner round 1 planned tool=native_pl; raw join bytes: ^[[38;2;236;188;72mM-bM-^@M-" reading repository at level Smart^[[0m^[[Knaroth planner round 1 planned tool=native_planner path=calc.p |
| 2.3 | Long task at 80: no glue and no scrollback fragment (long200-80) | 80 | no spinner text and other output on one row; no spinner fragment in scrollback | **FAIL** | glued row: • reading repository at level Smartnaroth planner round 1 planned tool=native_pl; scrollback row: · running task at level Smart in /tmp/naroth-term-w6-24405f95/runs/long200-80/re; raw bytes: ^[[38;2;236;188;72mM-bM-^@M-" reading repository at level Smart^[[0m^[[Knaroth planner round 1 planned tool=native_planner path=calc.p |
| 3.1 | MAX startup 40x24 | 40x24 | one banner header in history; every drawn frame fits the screen | **FAIL** | headers=4 in history; frame heights 29/30/30 rows, widths 40/40/40 cols for screen 24x40; ^[[29A exceeds 24 rows; header bytes='M-bM-^UM--M-bM-^TM-^@ OMNIVARETH // LEVEL MAX' |
| 3.2 | MAX startup 80x24 | 80x24 | one banner header in history; every drawn frame fits the screen | **PASS** | headers=1; frames 18/18/18 rows x 80 cols in 24x80; cursor-up ^[[18A; all fit |
| 3.3 | MAX startup 120x40 | 120x40 | one banner header in history; every drawn frame fits the screen | **PASS** | headers=1; frames 18/18/18 rows x 120 cols in 40x120; cursor-up ^[[18A; all fit |
| 4.1 | Pipe chat (no TTY) | pipe | every prompt line ends with newline; 0 escape bytes in stdout and stderr | **FAIL** | stdout ESC=0, stderr ESC=0; prompts=2, newline_ok=0; first prompt followed by bytes 'M-bM-^UM--M-bM-^TM-^@ NAROT' (expected 0x0a), cat -v: OMNIVARETH [Smart] > M-bM-^UM--M-bM-^TM-^@ NAROTH // Smart M-b |
| 4.2 | Pipe one-shot (no TTY) | pipe | every prompt line ends with newline; 0 escape bytes in stdout and stderr | **PASS** | stdout ESC=0, stderr ESC=0; prompts=0 (no prompt lines); exit=0 |
| 5.1 | /help commands and description indent | 40 | every command present and readable; descriptions keep indent | **FAIL** | commands 17/17 present; indent FAIL (20 wrapped rows): continuation 'command menu' has 0 leading spaces (need >= 2); row: │ command menu                         │ |
| 5.2 | Typed /help appears whole | 40 | typed command appears whole on one rendered row | **FAIL** | typed /help split=True; raw prompt+command=82 cols > 40; screen rows: '› repo /tmp/naroth-term-w6-24405f95/runs' / '/help-40/repo │ OMNIVARETH [Smart] > /he' / 'lp'; boundary art] > /he\|lp |
| 6.1 | 200-column reply trailing spaces | 200 | no run of more than 4 trailing spaces on any reply line | **FAIL** | row has 103 spaces before closing border (limit 4); line=204 bytes; tail=                        M-bM-^TM-^B; spaces=0x20x103 |
| 7.1 | › result line at 80 | 80 | no line clipped by the app; no single-letter wrap | **FAIL** | clipped by app (ends '...'; full text is in explanation); raw row=100 bytes, 98 cols > 80; boundary he test co\|de ran, so; tail=est code ran, so no t... |
| 7.2 | › scan line at 80 | 80 | no line clipped by the app; no single-letter wrap | **FAIL** | last wrapped row is 1 letter 'o'; raw row=83 bytes, 81 cols > 80; boundary task80/rep\|o; tail=4405f95/runs/task80/repo |
| 8.1 | Resize 80 -> 40 -> 120 mid-chat | 80->40->120 | exit 0; prompt redrawn; no panic text | **PASS** | exit=0; 2 resizes; prompt redrawn in each chunk ([124, 131] bytes); no panic text |

## Failing rows: exact bytes

### Row 1.1: Prompt width 20 (20)

Check: no rendered row wider than terminal; no word, command, or path split

Evidence: row 93 > 20 (bytes=97); split repo path, OMNIVARETH, make, /help; boundary p/naroth-t|erm-w6-244

Widest logical row (`cat -v`, stripped of ANSI):

```catv
M-bM-^@M-: repo /tmp/naroth-term-w6-24405f95/runs/widths-20/repo M-bM-^TM-^B OMNIVARETH [Smart] > make it better
```

### Row 1.2: Prompt width 40 (40)

Check: no rendered row wider than terminal; no word, command, or path split

Evidence: row 93 > 40 (bytes=97); split repo path, make, /help; boundary 05f95/runs|/widths-40

Widest logical row (`cat -v`, stripped of ANSI):

```catv
M-bM-^@M-: repo /tmp/naroth-term-w6-24405f95/runs/widths-40/repo M-bM-^TM-^B OMNIVARETH [Smart] > make it better
```

### Row 1.3: Prompt width 80 (80)

Check: no rendered row wider than terminal; no word, command, or path split

Evidence: row 93 > 80 (bytes=97); split make, /help; boundary Smart] > m|ake it bet

Widest logical row (`cat -v`, stripped of ANSI):

```catv
M-bM-^@M-: repo /tmp/naroth-term-w6-24405f95/runs/widths-80/repo M-bM-^TM-^B OMNIVARETH [Smart] > make it better
```

### Row 2.1: Spinner + other output on one row (task80) (80)

Check: no spinner text and other output on one row

Evidence: glued row: • reading repository at level Smartnaroth planner round 1 planned tool=native_pl; raw bytes: ^[[38;2;236;188;72mM-bM-^@M-" reading repository at level Smart^[[0m^[[Knaroth planner round 1 planned tool=native_planner path=calc.p

### Row 2.2: Spinner fragment in scrollback (task80) (80)

Check: no spinner fragment in scrollback

Evidence: scrollback row (78 lines): • reading repository at level Smartnaroth planner round 1 planned tool=native_pl; raw join bytes: ^[[38;2;236;188;72mM-bM-^@M-" reading repository at level Smart^[[0m^[[Knaroth planner round 1 planned tool=native_planner path=calc.p

### Row 2.3: Long task at 80: no glue and no scrollback fragment (long200-80) (80)

Check: no spinner text and other output on one row; no spinner fragment in scrollback

Evidence: glued row: • reading repository at level Smartnaroth planner round 1 planned tool=native_pl; scrollback row: · running task at level Smart in /tmp/naroth-term-w6-24405f95/runs/long200-80/re; raw bytes: ^[[38;2;236;188;72mM-bM-^@M-" reading repository at level Smart^[[0m^[[Knaroth planner round 1 planned tool=native_planner path=calc.p

### Row 3.1: MAX startup 40x24 (40x24)

Check: one banner header in history; every drawn frame fits the screen

Evidence: headers=4 in history; frame heights 29/30/30 rows, widths 40/40/40 cols for screen 24x40; ^[[29A exceeds 24 rows; header bytes='M-bM-^UM--M-bM-^TM-^@ OMNIVARETH // LEVEL MAX'

### Row 4.1: Pipe chat (no TTY) (pipe)

Check: every prompt line ends with newline; 0 escape bytes in stdout and stderr

Evidence: stdout ESC=0, stderr ESC=0; prompts=2, newline_ok=0; first prompt followed by bytes 'M-bM-^UM--M-bM-^TM-^@ NAROT' (expected 0x0a), cat -v: OMNIVARETH [Smart] > M-bM-^UM--M-bM-^TM-^@ NAROTH // Smart M-b

### Row 5.1: /help commands and description indent (40)

Check: every command present and readable; descriptions keep indent

Evidence: commands 17/17 present; indent FAIL (20 wrapped rows): continuation 'command menu' has 0 leading spaces (need >= 2); row: │ command menu                         │

First bad continuation row (`cat -v`):

```catv
entry:      │   /help, /       show this help and  │
continuation: │ command menu                         │
cat -v:     M-bM-^TM-^B command menu                         M-bM-^TM-^B
entry:      │   /status        check the level,    │
continuation: │ repo choice, and last task result    │
cat -v:     M-bM-^TM-^B repo choice, and last task result    M-bM-^TM-^B
```

### Row 5.2: Typed /help appears whole (40)

Check: typed command appears whole on one rendered row

Evidence: typed /help split=True; raw prompt+command=82 cols > 40; screen rows: '› repo /tmp/naroth-term-w6-24405f95/runs' / '/help-40/repo │ OMNIVARETH [Smart] > /he' / 'lp'; boundary art] > /he|lp

Prompt + typed command bytes (`cat -v`):

```catv
M-bM-^@M-: repo /tmp/naroth-term-w6-24405f95/runs/help-40/repo M-bM-^TM-^B OMNIVARETH [Smart] > /help
```

### Row 6.1: 200-column reply trailing spaces (200)

Check: no run of more than 4 trailing spaces on any reply line

Evidence: row has 103 spaces before closing border (limit 4); line=204 bytes; tail=                        M-bM-^TM-^B; spaces=0x20x103

Worst reply row (`cat -v`):

```catv
M-bM-^TM-^B I'm not sure what you want yet. Tell me what to fix, or type /help and I'll show the commands.                                                                                                       M-bM-^TM-^B
```

### Row 7.1: › result line at 80 (80)

Check: no line clipped by the app; no single-letter wrap

Evidence: clipped by app (ends '...'; full text is in explanation); raw row=100 bytes, 98 cols > 80; boundary he test co|de ran, so; tail=est code ran, so no t...

Step line (`cat -v`):

```catv
M-bM-^@M-: result  PASSED_UNVERIFIED - Tests reported success. I cannot prove the test code ran, so no t...
```

### Row 7.2: › scan line at 80 (80)

Check: no line clipped by the app; no single-letter wrap

Evidence: last wrapped row is 1 letter 'o'; raw row=83 bytes, 81 cols > 80; boundary task80/rep|o; tail=4405f95/runs/task80/repo

Step line (`cat -v`):

```catv
M-bM-^@M-: scan    scanned 5 source files in /tmp/naroth-term-w6-24405f95/runs/task80/repo
```

## The three rows a fair fix must turn green first

- **2.1** Spinner text and other output on one row (task80 at 80).
- **1.3** Prompt width 80 (and **1.2** at 40: the same fixed-width prompt).
- **3.1** MAX startup 40x24 (29/30/30-row frames cannot fit 24 rows; repeated banner headers).
