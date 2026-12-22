# Terminal check at `f40148b`

- Baseline commit: `f40148b0144279bfe6aa384638ac5f1e8a3382a3`
- Rows: 18 total, **18 pass**, **0 fail**.
- Every row is checked automatically from saved capture bytes. Captures are in `captures/`.
- Re-run: `python3 collaboration/laptop-coding-cli-terminal-check/run_checks.py --commit f40148b0144279bfe6aa384638ac5f1e8a3382a3`
- Prompt widths 120 and 200 share row 1.4 to keep the required total of 18 rows; all five widths are checked.
- Round 85 changes the prompt resize clear path. Rows 1.1-1.3 keep the round 83 rendered-row checks with two-space continuation rows recognized from the final screen; rows 1-8 use the same 18 pass rules as before, with the clarified row 2.3 rule (split-word rule only: complete plain `naroth:` lines are not spinner fragments).
- Row 2.3 is split into two part verdicts: Glue (a spinner frame glyph next to other text on the same row) and Scrollback fragment (a partial spinner frame or spinner glyph fragment left in scrollback). Complete plain lines that start at column 0 with `naroth:` and end with a newline are allowed in scrollback and are not fragments.
- Row 8.1 keeps its pass rule (exit 0; prompt redrawn; no panic text). Extra resize probes record the exact bytes after each resize at Smart and MAX, and check the screen and history in tmux, a terminal that reflows wrapped rows on shrink.
- On boxed reply rows, trailing spaces are the run of 0x20 bytes between the last text byte and the closing border; literal end-of-line trailing spaces are also checked (max 0).
- For /help indent, a wrapped description must keep at least the 2-space indent of its command entry; a flush-left continuation fails.
- MAX history means scrollback plus final screen rows from the PTY screen emulator; a static banner is measured as one frame, and animated frames are measured from the raw animation bytes.

## Results

| Row | Test | Width | Check | Result | Evidence |
|---|---|---|---|---|---|
| 1.1 | Prompt width 20 | 20 | no rendered row wider than terminal; no word, command, or path split | **PASS** | prompt rows max 17 <= 20; max logical row 20 <= 20; screen max 20 <= 20; prompt lines 2/2; no split token |
| 1.2 | Prompt width 40 | 40 | no rendered row wider than terminal; no word, command, or path split | **PASS** | prompt rows max 38 <= 40; max logical row 40 <= 40; screen max 40 <= 40; prompt lines 2/2; no split token |
| 1.3 | Prompt width 80 | 80 | no rendered row wider than terminal; no word, command, or path split | **PASS** | prompt rows max 51 <= 80; max logical row 80 <= 80; screen max 80 <= 80; prompt lines 2/2; no split token |
| 1.4 | Prompt width 120 + 200 | 120,200 | no rendered row wider than terminal; no word, command, or path split | **PASS** | 120: prompt rows max 95 <= 120; max logical row 120 <= 120; screen max 120 <= 120; prompt lines 2/2; no split token; 200: prompt rows max 95 <= 200; max logical row 200 <= 200; screen max 200 <= 200; prompt lines 2/2; no split token |
| 2.1 | Spinner + other output on one row (task80) | 80 | no spinner text and other output on one row | **PASS** | no spinner text and other output on one row: PASS |
| 2.2 | Spinner fragment in scrollback (task80) | 80 | no spinner fragment in scrollback | **PASS** | no spinner fragment in scrollback: PASS |
| 2.3 | Long task at 80: glue and scrollback fragment (long200-80) | 80 | glue: no spinner frame glyph next to other text on one row; scrollback: no partial spinner frame or spinner glyph fragment in scrollback; complete plain 'naroth:' lines allowed | **PASS** | Glue: glue PASS: 0 rows with a spinner frame glyph next to other text; Scrollback fragment: scrollback fragment PASS: 0 partial spinner frames or glyph fragments in 93-line scrollback; 6 complete plain 'naroth:' lines allowed (not fragments) |
| 3.1 | MAX startup 40x24 | 40x24 | one banner header in history; every drawn frame fits the screen | **PASS** | headers=1; static frames 19 rows x 40 cols in 24x40; cursor-up none; all fit |
| 3.2 | MAX startup 80x24 | 80x24 | one banner header in history; every drawn frame fits the screen | **PASS** | headers=1; static frames 18 rows x 80 cols in 24x80; cursor-up none; all fit |
| 3.3 | MAX startup 120x40 | 120x40 | one banner header in history; every drawn frame fits the screen | **PASS** | headers=1; static frames 18 rows x 120 cols in 40x120; cursor-up none; all fit |
| 4.1 | Pipe chat (no TTY) | pipe | every prompt line ends with newline; 0 escape bytes in stdout and stderr | **PASS** | stdout ESC=0, stderr ESC=0; prompts=2; all prompt bytes followed by 0x0a; exit=0 |
| 4.2 | Pipe one-shot (no TTY) | pipe | every prompt line ends with newline; 0 escape bytes in stdout and stderr | **PASS** | stdout ESC=0, stderr ESC=0; prompts=0 (no prompt lines); exit=0 |
| 5.1 | /help commands and description indent | 40 | every command present and readable; descriptions keep indent | **PASS** | 17/17 commands present; / alias present; wrapped descriptions keep indent |
| 5.2 | Typed /help appears whole | 40 | typed command appears whole on one rendered row | **PASS** | typed /help is whole on one rendered row; line=29 cols <= 40 |
| 6.1 | 200-column reply trailing spaces | 200 | no run of more than 4 trailing spaces on any reply line | **PASS** | reply panel rows=1; max spaces before closing border=1 <= 4 |
| 7.1 | › result line at 80 | 80 | no line clipped by the app; no single-letter wrap | **PASS** | width=73 cols <= 80; no app ellipsis; last wrapped row=73 chars |
| 7.2 | › scan line at 80 | 80 | no line clipped by the app; no single-letter wrap | **PASS** | width=35 cols <= 80; no app ellipsis; last wrapped row=35 chars |
| 8.1 | Resize 80 -> 40 -> 120 mid-chat | 80->40->120 | exit 0; prompt redrawn; no panic text | **PASS** | exit=0; 2 resizes; prompt redrawn in each chunk ([35, 96] bytes); no panic text |

## Row 2.3 part verdicts (long200-80)

| Part | Result | Evidence |
|---|---|---|
| Glue | **PASS** | glue PASS: 0 rows with a spinner frame glyph next to other text |
| Scrollback fragment | **PASS** | scrollback fragment PASS: 0 partial spinner frames or glyph fragments in 93-line scrollback; 6 complete plain 'naroth:' lines allowed (not fragments) |

Rule: Glue fails when a spinner frame glyph is next to other text on the same row. Scrollback fragment fails when a partial spinner frame or a spinner glyph fragment is left in scrollback. A complete plain line that starts at column 0 with `naroth:` and ends with a newline is allowed and is not a fragment.

Complete plain `naroth:` lines in scrollback (allowed, not fragments): 6

Line numbers are 0-based positions in history+screen rows; scrollback starts at line 0.

```text
line 26 (width 61): 'naroth: running task at level Smart in …/runs/long200-80/repo'
line 27 (width 31): 'naroth: thinking at level Smart'
line 28 (width 41): 'naroth: reading repository at level Smart'
line 34 (width 36): 'naroth: running tests at level Smart'
line 35 (width 36): 'naroth: editing files at level Smart'
line 36 (width 36): 'naroth: running tests at level Smart'
```

## Row 8.1 close judgment: resize bytes and screen

Row 8.1 unchanged pass rule: `exit 0; prompt redrawn; no panic text` -> **PASS** (exit=0; 2 resizes; prompt redrawn in each chunk ([35, 96] bytes); no panic text)

### Row 8.1 capture `resize-80-40-120` exact resize bytes

#### Resize to 40 cols (35 bytes)

```text
prompt_marker=True; erase_code=True; chunk_bytes=35
redrawn row (width 23): '› repo …/repo │ Smart >'
cat -v: ^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > 
bytes:  b'\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > '
hex:    0d1b5b324be280ba207265706f20e280a62f7265706f20e2948220536d617274203e20
```

#### Resize to 120 cols (96 bytes)

```text
prompt_marker=True; erase_code=True; chunk_bytes=96
redrawn row (width 86): '› repo /tmp/naroth-term-r85-24405f95/runs/resize-80-40-120/repo │ OMNIVARETH [Smart] >'
cat -v: ^M^[[2KM-bM-^@M-: repo /tmp/naroth-term-r85-24405f95/runs/resize-80-40-120/repo M-bM-^TM-^B OMNIVARETH [Smart] > 
bytes:  b'\r\x1b[2K\xe2\x80\xba repo /tmp/naroth-term-r85-24405f95/runs/resize-80-40-120/repo \xe2\x94\x82 OMNIVARETH [Smart] > '
hex:    0d1b5b324be280ba207265706f202f746d702f6e61726f74682d7465726d2d7238352d32343430356639352f72756e732f726573697a652d38302d34302d3132302f7265706f20e29482204f4d4e49564152455448205b536d6172745d203e20
```

### Close judgment: old prompt row fully gone (round 85)

| Level | Typed at prompt | Resize | PTY bytes and rows cleared | tmux old prompt row fully gone | tmux screen rows counted | non-reflow PTY: content rows erased above prompt |
|---|---|---|---|---|---|---|
| Smart | yes: `make it better` | 80 -> 40 | 58 B; clears 2 row(s); redraw `['› repo …/repo │ Smart > make it better']` | **YES** | 47 lines; prompt-like rows=1 (expected 1); new prompt line(s) [45]; stale rows=0 | 1 (line 22: `│ /tmp/naroth-term-r85-24405f95/runs/rs-smart-80-40-120/repo · STATE ready     │`) |
| MAX | yes: `make it better` | 80 -> 40 | 56 B; clears 2 row(s); redraw `['█ repo …/repo │ MAX > make it better']` | **YES** | 68 lines; prompt-like rows=1 (expected 1); new prompt line(s) [67]; stale rows=0 | 1 (line 23: `│ █ STATE ready                                                                │`) |
| Smart | yes: `make it better` | 120 -> 40 | 67 B; clears 3 row(s); redraw `['› repo …/repo │ Smart > make it better']` | **YES** | 60 lines; prompt-like rows=1 (expected 1); new prompt line(s) [52]; stale rows=0 | 2 (line 16: `╰──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯`; line 17: `│ › LEVEL Smart · REPO /tmp/naroth-term-r85-24405f95/runs/rs-smart-120-40/repo · STATE ready                           │`) |
| MAX | yes: `make it better` | 120 -> 40 | 65 B; clears 3 row(s); redraw `['█ repo …/repo │ MAX > make it better']` | **YES** | 87 lines; prompt-like rows=1 (expected 1); new prompt line(s) [85]; stale rows=0 | 2 (line 22: `╰──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯`; line 23: `│ ▣ LEVEL MAX █ REPO /tmp/naroth-term-r85-24405f95/runs/rs-max-120-40/repo █ STATE ready                               │`) |
| Smart | no | 80 -> 40 | 35 B; clears 1 row(s); redraw `['› repo …/repo │ Smart >']` | **YES** | 46 lines; prompt-like rows=1 (expected 1); new prompt line(s) [45]; stale rows=0 | 0 (0) |
| MAX | no | 80 -> 40 | 33 B; clears 1 row(s); redraw `['█ repo …/repo │ MAX >']` | **YES** | 67 lines; prompt-like rows=1 (expected 1); new prompt line(s) [67]; stale rows=0 | 0 (0) |

In tmux (a terminal that reflows wrapped rows on shrink), `old prompt row fully gone` means: no stale prompt-like row or prompt-text fragment remains outside the expected new prompt rows, the new prompt rows are found, and the number of prompt-like rows on screen equals the number of expected new prompt rows.

#### Smart, typed 'make it better', 80 -> 40 (rs-smart-80-40-120)

```text
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better
bytes:  b'\r\x1b[2K\x1b[1A\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > make it better'
tmux new prompt row line 45 (width 38): '› repo …/repo │ Smart > make it better'
non-reflow PTY screen (xterm-like): clears 2 row(s); old prompt row line 23 cleared; new prompt drawn at line 22; content rows erased above prompt=1
  content row erased line 22 (width 80): '│ /tmp/naroth-term-r85-24405f95/runs/rs-smart-80-40-120/repo · STATE ready     │'
```

#### MAX, typed 'make it better', 80 -> 40 (rs-max-80-40-120)

```text
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better
bytes:  b'\r\x1b[2K\x1b[1A\r\x1b[2K\xe2\x96\x88 repo \xe2\x80\xa6/repo \xe2\x94\x82 MAX > make it better'
tmux new prompt row line 67 (width 36): '█ repo …/repo │ MAX > make it better'
non-reflow PTY screen (xterm-like): clears 2 row(s); old prompt row line 24 cleared; new prompt drawn at line 23; content rows erased above prompt=1
  content row erased line 23 (width 80): '│ █ STATE ready                                                                │'
```

#### Smart, typed 'make it better', 120 -> 40 (rs-smart-120-40)

```text
cat -v: ^M^[[2K^[[1A^M^[[2K^[[1A^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better
bytes:  b'\r\x1b[2K\x1b[1A\r\x1b[2K\x1b[1A\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > make it better'
tmux new prompt row line 52 (width 38): '› repo …/repo │ Smart > make it better'
non-reflow PTY screen (xterm-like): clears 3 row(s); old prompt row line 18 cleared; new prompt drawn at line 16; content rows erased above prompt=2
  content row erased line 16 (width 120): '╰──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯'
  content row erased line 17 (width 120): '│ › LEVEL Smart · REPO /tmp/naroth-term-r85-24405f95/runs/rs-smart-120-40/repo · STATE ready                           │'
```

#### MAX, typed 'make it better', 120 -> 40 (rs-max-120-40)

```text
cat -v: ^M^[[2K^[[1A^M^[[2K^[[1A^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better
bytes:  b'\r\x1b[2K\x1b[1A\r\x1b[2K\x1b[1A\r\x1b[2K\xe2\x96\x88 repo \xe2\x80\xa6/repo \xe2\x94\x82 MAX > make it better'
tmux new prompt row line 85 (width 36): '█ repo …/repo │ MAX > make it better'
non-reflow PTY screen (xterm-like): clears 3 row(s); old prompt row line 24 cleared; new prompt drawn at line 22; content rows erased above prompt=2
  content row erased line 22 (width 120): '╰──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯'
  content row erased line 23 (width 120): '│ ▣ LEVEL MAX █ REPO /tmp/naroth-term-r85-24405f95/runs/rs-max-120-40/repo █ STATE ready                               │'
```

#### Smart, untyped, 80 -> 40 (rs-smart-notext-80-40)

```text
cat -v: ^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > 
bytes:  b'\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > '
tmux new prompt row line 45 (width 23): '› repo …/repo │ Smart >'
non-reflow PTY screen (xterm-like): clears 1 row(s); old prompt row line 23 cleared; new prompt drawn at line 23; content rows erased above prompt=0
```

#### MAX, untyped, 80 -> 40 (rs-max-notext-80-40)

```text
cat -v: ^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > 
bytes:  b'\r\x1b[2K\xe2\x96\x88 repo \xe2\x80\xa6/repo \xe2\x94\x82 MAX > '
tmux new prompt row line 67 (width 21): '█ repo …/repo │ MAX >'
non-reflow PTY screen (xterm-like): clears 1 row(s); old prompt row line 24 cleared; new prompt drawn at line 24; content rows erased above prompt=0
```

### Extra resize probes

Each probe reports the exact PTY bytes after each resize and the tmux screen/history after the same resize. In tmux line numbers are 1-based positions in `capture-pane -S -` output (history plus screen).

### Smart, typed 'make it better', 80 -> 40 -> 120 cols (exit 0)

#### PTY bytes 80 -> 40: 58 bytes, clears 2 row(s)

```text
redrawn rows: ['› repo …/repo │ Smart > make it better']; widths: [38]; indents: []; correct=True
failed checks: []
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better
bytes:  b'\r\x1b[2K\x1b[1A\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > make it better'
hex:    0d1b5b324b1b5b31410d1b5b324be280ba207265706f20e280a62f7265706f20e2948220536d617274203e206d616b6520697420626574746572
```

#### PTY bytes 40 -> 120: 112 bytes, clears 1 row(s)

```text
redrawn rows: ['› repo /tmp/naroth-term-r85-24405f95/runs/rs-smart-80-40-120/repo │ OMNIVARETH [Smart] > make it better']; widths: [103]; indents: []; correct=True
failed checks: []
cat -v: ^M^[[2KM-bM-^@M-: repo /tmp/naroth-term-r85-24405f95/runs/rs-smart-80-40-120/repo M-bM-^TM-^B OMNIVARETH [Smart] > make it better
bytes:  b'\r\x1b[2K\xe2\x80\xba repo /tmp/naroth-term-r85-24405f95/runs/rs-smart-80-40-120/repo \xe2\x94\x82 OMNIVARETH [Smart] > make it better'
hex:    0d1b5b324be280ba207265706f202f746d702f6e61726f74682d7465726d2d7238352d32343430356639352f72756e732f72732d736d6172742d38302d34302d3132302f7265706f20e29482204f4d4e49564152455448205b536d6172745d203e206d616b6520697420626574746572
```

tmux 3.4 screen/history (terminal reflows wrapped rows on shrink):

- after 80 -> 40 (40 cols): redrawn row(s): line 45 (width 38): '› repo …/repo │ Smart > make it better'; old prompt row left behind: no; prior content preserved: True
- after 40 -> 120 (120 cols): redrawn row(s): line 23 (width 103): '› repo /tmp/naroth-term-r85-24405f95/runs/rs-smart-80-40-120/repo │ OMNIVARETH [Smart] > make it better'; old prompt row left behind: no; prior content preserved: True

### MAX, typed 'make it better', 80 -> 40 -> 120 cols (exit 0)

#### PTY bytes 80 -> 40: 56 bytes, clears 2 row(s)

```text
redrawn rows: ['█ repo …/repo │ MAX > make it better']; widths: [36]; indents: []; correct=True
failed checks: []
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better
bytes:  b'\r\x1b[2K\x1b[1A\r\x1b[2K\xe2\x96\x88 repo \xe2\x80\xa6/repo \xe2\x94\x82 MAX > make it better'
hex:    0d1b5b324b1b5b31410d1b5b324be29688207265706f20e280a62f7265706f20e29482204d4158203e206d616b6520697420626574746572
```

#### PTY bytes 40 -> 120: 108 bytes, clears 1 row(s)

```text
redrawn rows: ['█ repo /tmp/naroth-term-r85-24405f95/runs/rs-max-80-40-120/repo │ OMNIVARETH [MAX] > make it better']; widths: [99]; indents: []; correct=True
failed checks: []
cat -v: ^M^[[2KM-bM-^VM-^H repo /tmp/naroth-term-r85-24405f95/runs/rs-max-80-40-120/repo M-bM-^TM-^B OMNIVARETH [MAX] > make it better
bytes:  b'\r\x1b[2K\xe2\x96\x88 repo /tmp/naroth-term-r85-24405f95/runs/rs-max-80-40-120/repo \xe2\x94\x82 OMNIVARETH [MAX] > make it better'
hex:    0d1b5b324be29688207265706f202f746d702f6e61726f74682d7465726d2d7238352d32343430356639352f72756e732f72732d6d61782d38302d34302d3132302f7265706f20e29482204f4d4e49564152455448205b4d41585d203e206d616b6520697420626574746572
```

tmux 3.4 screen/history (terminal reflows wrapped rows on shrink):

- after 80 -> 40 (40 cols): redrawn row(s): line 67 (width 36): '█ repo …/repo │ MAX > make it better'; old prompt row left behind: no; prior content preserved: True
- after 40 -> 120 (120 cols): redrawn row(s): line 34 (width 99): '█ repo /tmp/naroth-term-r85-24405f95/runs/rs-max-80-40-120/repo │ OMNIVARETH [MAX] > make it better'; old prompt row left behind: no; prior content preserved: True

### Smart, typed 'make it better', 120 -> 40 cols (exit 0)

#### PTY bytes 120 -> 40: 67 bytes, clears 3 row(s)

```text
redrawn rows: ['› repo …/repo │ Smart > make it better']; widths: [38]; indents: []; correct=True
failed checks: []
cat -v: ^M^[[2K^[[1A^M^[[2K^[[1A^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better
bytes:  b'\r\x1b[2K\x1b[1A\r\x1b[2K\x1b[1A\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > make it better'
hex:    0d1b5b324b1b5b31410d1b5b324b1b5b31410d1b5b324be280ba207265706f20e280a62f7265706f20e2948220536d617274203e206d616b6520697420626574746572
```

tmux 3.4 screen/history (terminal reflows wrapped rows on shrink):

- after 120 -> 40 (40 cols): redrawn row(s): line 52 (width 38): '› repo …/repo │ Smart > make it better'; old prompt row left behind: no; prior content preserved: True

### MAX, typed 'make it better', 120 -> 40 cols (exit 0)

#### PTY bytes 120 -> 40: 65 bytes, clears 3 row(s)

```text
redrawn rows: ['█ repo …/repo │ MAX > make it better']; widths: [36]; indents: []; correct=True
failed checks: []
cat -v: ^M^[[2K^[[1A^M^[[2K^[[1A^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better
bytes:  b'\r\x1b[2K\x1b[1A\r\x1b[2K\x1b[1A\r\x1b[2K\xe2\x96\x88 repo \xe2\x80\xa6/repo \xe2\x94\x82 MAX > make it better'
hex:    0d1b5b324b1b5b31410d1b5b324b1b5b31410d1b5b324be29688207265706f20e280a62f7265706f20e29482204d4158203e206d616b6520697420626574746572
```

tmux 3.4 screen/history (terminal reflows wrapped rows on shrink):

- after 120 -> 40 (40 cols): redrawn row(s): line 85 (width 36): '█ repo …/repo │ MAX > make it better'; old prompt row left behind: no; prior content preserved: True

### Smart, typed '', 80 -> 40 cols (exit 0)

#### PTY bytes 80 -> 40: 35 bytes, clears 1 row(s)

```text
redrawn rows: ['› repo …/repo │ Smart >']; widths: [23]; indents: []; correct=True
failed checks: []
cat -v: ^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > 
bytes:  b'\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > '
hex:    0d1b5b324be280ba207265706f20e280a62f7265706f20e2948220536d617274203e20
```

tmux 3.4 screen/history (terminal reflows wrapped rows on shrink):

- after 80 -> 40 (40 cols): redrawn row(s): line 45 (width 23): '› repo …/repo │ Smart >'; old prompt row left behind: no; prior content preserved: True

### MAX, typed '', 80 -> 40 cols (exit 0)

#### PTY bytes 80 -> 40: 33 bytes, clears 1 row(s)

```text
redrawn rows: ['█ repo …/repo │ MAX >']; widths: [21]; indents: []; correct=True
failed checks: []
cat -v: ^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > 
bytes:  b'\r\x1b[2K\xe2\x96\x88 repo \xe2\x80\xa6/repo \xe2\x94\x82 MAX > '
hex:    0d1b5b324be29688207265706f20e280a62f7265706f20e29482204d4158203e20
```

tmux 3.4 screen/history (terminal reflows wrapped rows on shrink):

- after 80 -> 40 (40 cols): redrawn row(s): line 67 (width 21): '█ repo …/repo │ MAX >'; old prompt row left behind: no; prior content preserved: True

## New ways to break prompt redraw (not covered by 18 rows)

### 1. Shrink on a terminal that does not reflow rows, with typed text at the prompt

Exact test steps:

1. Start the CLI chat at 80x24 (or 120x24) in a terminal that keeps old rows in place when the width changes, without reflowing them: xterm, or the kernel PTY screen used by this checker. Keep the prompt directly below the startup banner, or run `/help` so the last output row sits directly above the prompt.
2. Type text at the prompt, for example `make it better`. Do not press Enter.
3. Shrink the window to 40 columns (`SIGWINCH` with the new size).
4. Read the redraw bytes and count the cleared rows: `\r\x1b[2K` clears the prompt row, and each `\x1b[1A\r\x1b[2K` moves up one row and clears it.

Observed at `f40148b` with the non-reflow PTY screen (the old prompt stays one row at the new width because rows do not reflow):

| Level | Typed | Resize | Bytes | Rows cleared | Old prompt row | Content rows erased above prompt |
|---|---|---|---|---|---|---|
| Smart | `make it better` | 80 -> 40 | 58 B | 2 | line 23 cleared, new prompt at line 22 | 1 (line 22 (width 80): `│ /tmp/naroth-term-r85-24405f95/runs/rs-smart-80-40-120/repo · STATE ready     │`) |
| MAX | `make it better` | 80 -> 40 | 56 B | 2 | line 24 cleared, new prompt at line 23 | 1 (line 23 (width 80): `│ █ STATE ready                                                                │`) |
| Smart | `make it better` | 120 -> 40 | 67 B | 3 | line 18 cleared, new prompt at line 16 | 2 (line 16 (width 120): `╰──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯`; line 17 (width 120): `│ › LEVEL Smart · REPO /tmp/naroth-term-r85-24405f95/runs/rs-smart-120-40/repo · STATE ready                           │`) |
| MAX | `make it better` | 120 -> 40 | 65 B | 3 | line 24 cleared, new prompt at line 22 | 2 (line 22 (width 120): `╰──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯`; line 23 (width 120): `│ ▣ LEVEL MAX █ REPO /tmp/naroth-term-r85-24405f95/runs/rs-max-120-40/repo █ STATE ready                               │`) |
| Smart | no | 80 -> 40 | 35 B | 1 | line 23 cleared, new prompt at line 23 | 0 (0) |
| MAX | no | 80 -> 40 | 33 B | 1 | line 24 cleared, new prompt at line 24 | 0 (0) |

Result: **FAIL at `f40148b` in non-reflowing terminals.** The extra clears erase 1 content row for typed 80 -> 40 (2 rows cleared for 1 old prompt row) and 2 content rows for typed 120 -> 40 (3 rows cleared for 1 old prompt row). Untyped 80 -> 40 clears 1 row and loses no content. In tmux, which reflows the old prompt row into 2 or 3 rows before the clear, the same bytes erase only old prompt rows (see the close judgment table above). Row 8.1 does not catch this because it shrinks at 80 before any typed text (the old prompt fits at 40, so one row is cleared) and the extra probes judged the tmux screen.

### 2. Resize while a task is running (spinner and task output active)

Exact test steps:

1. Run `bin/naroth chat --level Smart --allow-tests` at 80x24 in tmux.
2. Enter `Fix add() so 2 + 3 = 5.` and press Enter.
3. While the spinner and task lines print, resize the window to 40 columns (`tmux resize-window -x 40 -y 24`), then wait for the task to finish and the prompt to return.
4. Resize to 120 columns and compare the task reply, the `› result` line, and the prompt rows; check for clipped or duplicated rows, lost output, or a stale prompt row.

Expected: task output is not clipped or erased, the prompt redraws at the new width, and scrollback stays intact. Status: not run in this round; the round 85 note says a resize during a running task still does not clear task output.

## CLI claims

| Claim | Result | Evidence |
|---|---|---|
| 1 | **PASS** | rows: ['› Smart > make it', '  better'], widths: [17, 8] (limit 20), continuation indent: [2], no split word |
| 2 | **PASS** | rows: ['› repo …/repo │ Smart > make it better'], widths: [38] (limit 40), rows=1, no split word |
| 3 | **PASS** | rows: ['› repo …/repo │ OMNIVARETH [Smart] > make it better'], widths: [51] (limit 80), rows=1, no split word |
| 4 | **PASS** | 20: prompt '› Smart > ' (no repo); 40: '› repo …/repo │ Smart > ' (full 49-char path shown as '…/repo'); 80: '› repo …/repo │ OMNIVARETH [Smart] > '; 120: '› repo /tmp/naroth-term-r85-24405f95/runs/widths-120/repo │ OMNIVARETH [Smart] > ' |
| 5 | **PASS** | typed wrap rows ['› Smart > make it', '  better'] (2-space indent); Tab '/he' -> '› Smart > /help'; Up -> '› Smart > /help'; Up -> ['› Smart > make it', '  better']; Down -> '› Smart > /help'; Down -> '› Smart >'; help panel opened=True; exit=0 |
| 6 | **PASS** | 6/6 task status lines clean at 80 cols (widths [61, 31, 41, 36, 36, 36]; col 0; newline; no ANSI; 0 Smart spinner frame glyphs +/-120 bytes); all 8/8 plain 'naroth:' lines start at column 0 and end with newline |

- **Claim 1** (PASS): At 20 columns, prompt plus typed 'make it better' renders as '› Smart > make it' then '  better', with no split word. -> rows: ['› Smart > make it', '  better'], widths: [17, 8] (limit 20), continuation indent: [2], no split word
- **Claim 2** (PASS): At 40 columns, '› repo …/repo │ Smart > make it better' is on one row, with no split word. -> rows: ['› repo …/repo │ Smart > make it better'], widths: [38] (limit 40), rows=1, no split word
- **Claim 3** (PASS): At 80 columns, '› repo …/repo │ OMNIVARETH [Smart] > make it better' is on one row, with no split word. -> rows: ['› repo …/repo │ OMNIVARETH [Smart] > make it better'], widths: [51] (limit 80), rows=1, no split word
- **Claim 4** (PASS): Long repo paths shorten in the prompt at narrow widths. -> 20: prompt '› Smart > ' (no repo); 40: '› repo …/repo │ Smart > ' (full 49-char path shown as '…/repo'); 80: '› repo …/repo │ OMNIVARETH [Smart] > '; 120: '› repo /tmp/naroth-term-r85-24405f95/runs/widths-120/repo │ OMNIVARETH [Smart] > '
- **Claim 5** (PASS): Real-TTY input wraps on word boundaries with a two-space continuation indent, and Up/Down history and Tab completion still work after wrapping. -> typed wrap rows ['› Smart > make it', '  better'] (2-space indent); Tab '/he' -> '› Smart > /help'; Up -> '› Smart > /help'; Up -> ['› Smart > make it', '  better']; Down -> '› Smart > /help'; Down -> '› Smart >'; help panel opened=True; exit=0
- **Claim 6** (PASS): In the 80-column long task, each plain 'naroth: ...' status line starts at column 0, ends with a newline, and has no partial spinner frame before it or fragment after it. -> 6/6 task status lines clean at 80 cols (widths [61, 31, 41, 36, 36, 36]; col 0; newline; no ANSI; 0 Smart spinner frame glyphs +/-120 bytes); all 8/8 plain 'naroth:' lines start at column 0 and end with newline

## Failing rows: exact bytes

## Failing rows summary

All 18 rows pass.

## What was not verified

- Only levels Smart and MAX were run for prompt, task, help, and resize probes; Simple, Super, and Ultra were not run.
- Real terminal behavior was checked with tmux (which reflows wrapped rows on shrink) and with the byte-level PTY screen emulator (no reflow). No real xterm, GNOME Terminal, kitty, Alacritty, or other terminal window was run. The non-reflow finding uses the screen emulator's xterm-style no-reflow behavior and the exact bytes sent to the PTY.
- The saved resize probes use typed text `make it better`; typed text long enough to wrap at 40 columns was not saved as a full tmux probe.
- Each resize probe was run once. Rapid repeated resizes, resizes while a task is running (new way 2), and resizes while a panel is printing were not tested.
- Product unit tests were not run, and no product code was edited.
- tmux exit is detected by the session closing; exact exit codes come from the PTY probes.
