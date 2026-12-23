# Terminal check at `2ec9b0f` (Round 88)

- Exact head checked: `2ec9b0f77ba60154abe090f358fba8ee108f4320` (branch `work/laptop-coding-cli`, Round 88: honest untested-function probe and gate timeout).
- Target: `/tmp/naroth-term-r88-24405f95/target`; workdir: `/tmp/naroth-term-r88-24405f95`; captures: `captures/`.
- 18-row checker: **18/18 PASS**, **0 FAIL**. Claims: **6/6 PASS**.
- Round 88 changes the untested-function probe and `selfdev._inspect_code()` in `gap_discovery.py`/`selfdev.py`, the gate timeout handling in `regression_gate.py`, and tests. It does not change the terminal redraw paths exercised by the 18 rows, so the Round 86 reflow checks and the Round 85 byte match are re-run at this head.
- Every row is checked automatically from saved capture bytes. The 18 rows keep the same pass rules as at `f40148b` / Round 85 / Round 86.

## 18-row results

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

### Row 2.3 parts (long200-80)

| Part | Result | Evidence |
|---|---|---|
| Glue | **PASS** | glue PASS: 0 rows with a spinner frame glyph next to other text |
| Scrollback fragment | **PASS** | scrollback fragment PASS: 0 partial spinner frames or glyph fragments in 93-line scrollback; 6 complete plain 'naroth:' lines allowed (not fragments) |

### Row 8.1 exact resize bytes (`resize-80-40-120`, untyped)

Row 8.1 pass rule: `exit 0; prompt redrawn; no panic text` -> **PASS** (exit=0; 2 resizes; prompt redrawn in each chunk ([35, 96] bytes); no panic text)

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
redrawn row (width 86): '› repo /tmp/naroth-term-r88-24405f95/runs/resize-80-40-120/repo │ OMNIVARETH [Smart] >'
cat -v: ^M^[[2KM-bM-^@M-: repo /tmp/naroth-term-r88-24405f95/runs/resize-80-40-120/repo M-bM-^TM-^B OMNIVARETH [Smart] > 
bytes:  b'\r\x1b[2K\xe2\x80\xba repo /tmp/naroth-term-r88-24405f95/runs/resize-80-40-120/repo \xe2\x94\x82 OMNIVARETH [Smart] > '
hex:    0d1b5b324be280ba207265706f202f746d702f6e61726f74682d7465726d2d7238382d32343430356639352f72756e732f726573697a652d38302d34302d3132302f7265706f20e29482204f4d4e49564152455448205b536d6172745d203e20
```

## Reflow modes: base resize probes (Round 86 behavior re-checked at Round 88)

### PTY bytes, clears, round 85 match, and non-reflow screen

| Case | Level | Typed | Resize | Mode 1 bytes / clears / R85 exact | Mode 1 non-reflow content erased | Mode 0 bytes / clears | Mode 0 non-reflow content erased | Mode 0 old prompt gone | Mode 0 row above survives |
|---|---|---|---|---|---|---|---|---|---|
| rs-smart-80-40-120 | Smart | `make it better` | 80 -> 40 | 58 B / 2 / True | 1 | 49 B / 1 | 0 | **YES** | **YES** |
| rs-max-80-40-120 | MAX | `make it better` | 80 -> 40 | 56 B / 2 / True | 1 | 47 B / 1 | 0 | **YES** | **YES** |
| rs-smart-120-40 | Smart | `make it better` | 120 -> 40 | 67 B / 3 / True | 2 | 49 B / 1 | 0 | **YES** | **YES** |
| rs-max-120-40 | MAX | `make it better` | 120 -> 40 | 65 B / 3 / True | 2 | 47 B / 1 | 0 | **YES** | **YES** |
| rs-smart-notext-80-40 | Smart | no | 80 -> 40 | 35 B / 1 / True | 0 | 35 B / 1 | 0 | **YES** | **YES** |
| rs-max-notext-80-40 | MAX | no | 80 -> 40 | 33 B / 1 / True | 0 | 33 B / 1 | 0 | **YES** | **YES** |

### tmux screen check and `/status` reflow line per mode

| Case | Mode 1 tmux old prompt gone | Mode 1 tmux content preserved | Mode 1 tmux stale rows | Mode 0 tmux old prompt gone | Mode 0 tmux stale rows | Mode 1 `/status` | Mode 0 `/status` |
|---|---|---|---|---|---|---|---|
| rs-smart-80-40-120 | **YES** | True | 0 | **NO** | True | │   reflow: on                                                                                                         │ | │   reflow: off                                                                                                        │ |
| rs-max-80-40-120 | **YES** | True | 0 | **NO** | True | │   REFLOW: ON                                                                                                         │ | │   REFLOW: OFF                                                                                                        │ |
| rs-smart-120-40 | **YES** | True | 0 | **NO** | True | │   reflow: on                         │ | │   reflow: off                        │ |
| rs-max-120-40 | **YES** | True | 0 | **NO** | True | │   REFLOW: ON                         │ | │   REFLOW: OFF                        │ |
| rs-smart-notext-80-40 | **YES** | True | 0 | **YES** | True | │   reflow: on                         │ | │   reflow: off                        │ |
| rs-max-notext-80-40 | **YES** | True | 0 | **YES** | True | │   REFLOW: ON                         │ | │   REFLOW: OFF                        │ |

`Mode 1 non-reflow content erased` in the first table is the known reflow-on result on the non-reflow PTY emulator: the extra clears are expected when the setting says the terminal reflows but the emulator does not. The defect check for reflow off is in the closer table below.

`Mode 0 tmux old prompt gone = NO` for typed shrink cases is also the expected setting/terminal mismatch: tmux reflows the old prompt into 2 or 3 rows, while reflow 0 clears only the stored prompt rows. In the matching non-reflow terminal (Job 2 table), reflow 0 clears the old prompt and preserves content.

### Exact PTY bytes for base probes (both modes)

#### rs-smart-80-40-120, NAROTH_TERMINAL_REFLOW=1 (rs-smart-80-40-120)

```text
resize 80 -> 40; bytes=58; clears=2; redraw=['› repo …/repo │ Smart > make it better']; widths=[38]
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better
bytes:  b'\r\x1b[2K\x1b[1A\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > make it better'
hex:    0d1b5b324b1b5b31410d1b5b324be280ba207265706f20e280a62f7265706f20e2948220536d617274203e206d616b6520697420626574746572
round85 expected cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better
matches round 85 bytes: True
```

#### rs-smart-80-40-120, NAROTH_TERMINAL_REFLOW=0 (rs-smart-80-40-120-r0)

```text
resize 80 -> 40; bytes=49; clears=1; redraw=['› repo …/repo │ Smart > make it better']; widths=[38]
cat -v: ^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better
bytes:  b'\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > make it better'
hex:    0d1b5b324be280ba207265706f20e280a62f7265706f20e2948220536d617274203e206d616b6520697420626574746572
```

#### rs-max-80-40-120, NAROTH_TERMINAL_REFLOW=1 (rs-max-80-40-120)

```text
resize 80 -> 40; bytes=56; clears=2; redraw=['█ repo …/repo │ MAX > make it better']; widths=[36]
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better
bytes:  b'\r\x1b[2K\x1b[1A\r\x1b[2K\xe2\x96\x88 repo \xe2\x80\xa6/repo \xe2\x94\x82 MAX > make it better'
hex:    0d1b5b324b1b5b31410d1b5b324be29688207265706f20e280a62f7265706f20e29482204d4158203e206d616b6520697420626574746572
round85 expected cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better
matches round 85 bytes: True
```

#### rs-max-80-40-120, NAROTH_TERMINAL_REFLOW=0 (rs-max-80-40-120-r0)

```text
resize 80 -> 40; bytes=47; clears=1; redraw=['█ repo …/repo │ MAX > make it better']; widths=[36]
cat -v: ^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better
bytes:  b'\r\x1b[2K\xe2\x96\x88 repo \xe2\x80\xa6/repo \xe2\x94\x82 MAX > make it better'
hex:    0d1b5b324be29688207265706f20e280a62f7265706f20e29482204d4158203e206d616b6520697420626574746572
```

#### rs-smart-120-40, NAROTH_TERMINAL_REFLOW=1 (rs-smart-120-40)

```text
resize 120 -> 40; bytes=67; clears=3; redraw=['› repo …/repo │ Smart > make it better']; widths=[38]
cat -v: ^M^[[2K^[[1A^M^[[2K^[[1A^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better
bytes:  b'\r\x1b[2K\x1b[1A\r\x1b[2K\x1b[1A\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > make it better'
hex:    0d1b5b324b1b5b31410d1b5b324b1b5b31410d1b5b324be280ba207265706f20e280a62f7265706f20e2948220536d617274203e206d616b6520697420626574746572
round85 expected cat -v: ^M^[[2K^[[1A^M^[[2K^[[1A^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better
matches round 85 bytes: True
```

#### rs-smart-120-40, NAROTH_TERMINAL_REFLOW=0 (rs-smart-120-40-r0)

```text
resize 120 -> 40; bytes=49; clears=1; redraw=['› repo …/repo │ Smart > make it better']; widths=[38]
cat -v: ^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better
bytes:  b'\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > make it better'
hex:    0d1b5b324be280ba207265706f20e280a62f7265706f20e2948220536d617274203e206d616b6520697420626574746572
```

#### rs-max-120-40, NAROTH_TERMINAL_REFLOW=1 (rs-max-120-40)

```text
resize 120 -> 40; bytes=65; clears=3; redraw=['█ repo …/repo │ MAX > make it better']; widths=[36]
cat -v: ^M^[[2K^[[1A^M^[[2K^[[1A^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better
bytes:  b'\r\x1b[2K\x1b[1A\r\x1b[2K\x1b[1A\r\x1b[2K\xe2\x96\x88 repo \xe2\x80\xa6/repo \xe2\x94\x82 MAX > make it better'
hex:    0d1b5b324b1b5b31410d1b5b324b1b5b31410d1b5b324be29688207265706f20e280a62f7265706f20e29482204d4158203e206d616b6520697420626574746572
round85 expected cat -v: ^M^[[2K^[[1A^M^[[2K^[[1A^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better
matches round 85 bytes: True
```

#### rs-max-120-40, NAROTH_TERMINAL_REFLOW=0 (rs-max-120-40-r0)

```text
resize 120 -> 40; bytes=47; clears=1; redraw=['█ repo …/repo │ MAX > make it better']; widths=[36]
cat -v: ^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better
bytes:  b'\r\x1b[2K\xe2\x96\x88 repo \xe2\x80\xa6/repo \xe2\x94\x82 MAX > make it better'
hex:    0d1b5b324be29688207265706f20e280a62f7265706f20e29482204d4158203e206d616b6520697420626574746572
```

#### rs-smart-notext-80-40, NAROTH_TERMINAL_REFLOW=1 (rs-smart-notext-80-40)

```text
resize 80 -> 40; bytes=35; clears=1; redraw=['› repo …/repo │ Smart >']; widths=[23]
cat -v: ^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > 
bytes:  b'\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > '
hex:    0d1b5b324be280ba207265706f20e280a62f7265706f20e2948220536d617274203e20
round85 expected cat -v: ^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > 
matches round 85 bytes: True
```

#### rs-smart-notext-80-40, NAROTH_TERMINAL_REFLOW=0 (rs-smart-notext-80-40-r0)

```text
resize 80 -> 40; bytes=35; clears=1; redraw=['› repo …/repo │ Smart >']; widths=[23]
cat -v: ^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > 
bytes:  b'\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > '
hex:    0d1b5b324be280ba207265706f20e280a62f7265706f20e2948220536d617274203e20
```

#### rs-max-notext-80-40, NAROTH_TERMINAL_REFLOW=1 (rs-max-notext-80-40)

```text
resize 80 -> 40; bytes=33; clears=1; redraw=['█ repo …/repo │ MAX >']; widths=[21]
cat -v: ^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > 
bytes:  b'\r\x1b[2K\xe2\x96\x88 repo \xe2\x80\xa6/repo \xe2\x94\x82 MAX > '
hex:    0d1b5b324be29688207265706f20e280a62f7265706f20e29482204d4158203e20
round85 expected cat -v: ^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > 
matches round 85 bytes: True
```

#### rs-max-notext-80-40, NAROTH_TERMINAL_REFLOW=0 (rs-max-notext-80-40-r0)

```text
resize 80 -> 40; bytes=33; clears=1; redraw=['█ repo …/repo │ MAX >']; widths=[21]
cat -v: ^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > 
bytes:  b'\r\x1b[2K\xe2\x96\x88 repo \xe2\x80\xa6/repo \xe2\x94\x82 MAX > '
hex:    0d1b5b324be29688207265706f20e280a62f7265706f20e29482204d4158203e20
```

## Reflow 0 non-reflow defect re-check (`f40148b` cases) with `NAROTH_TERMINAL_REFLOW=0`

At `f40148b` the typed shrink probes lost 1 content row above the prompt at 80 -> 40 and 2 content rows at 120 -> 40 in a non-reflow terminal. The `mode 0` runs below use the full non-reflow PTY history screen.

| Level | Typed | Resize | Reflow 0 bytes / clears | Content rows erased above prompt | Row above before | Row above after at new width | Row above survives | Old prompt row gone | Reflow 1 non-reflow content erased (old behavior) |
|---|---|---|---|---|---|---|---|---|---|
| Smart | `make it better` | 80 -> 40 | 49 B / 1 | **0** | `│ /tmp/naroth-term-r88-24405f95/runs/rs-smart-80-40-120-r0/repo · STATE ready  │` | `│ /tmp/naroth-term-r88-24405f95/runs/rs-` | **YES** | **YES** | 1 |
| MAX | `make it better` | 80 -> 40 | 47 B / 1 | **0** | `│ /tmp/naroth-term-r88-24405f95/runs/rs-max-80-40-120-r0/repo █ STATE ready    │` | `│ /tmp/naroth-term-r88-24405f95/runs/rs-` | **YES** | **YES** | 1 |
| Smart | `make it better` | 120 -> 40 | 49 B / 1 | **0** | `│ › LEVEL Smart · REPO /tmp/naroth-term-r88-24405f95/runs/rs-smart-120-40-r0/repo · STATE ready                        │` | `│ › LEVEL Smart · REPO /tmp/naroth-term-` | **YES** | **YES** | 2 |
| MAX | `make it better` | 120 -> 40 | 47 B / 1 | **0** | `│ ▣ LEVEL MAX █ REPO /tmp/naroth-term-r88-24405f95/runs/rs-max-120-40-r0/repo █ STATE ready                            │` | `│ ▣ LEVEL MAX █ REPO /tmp/naroth-term-r8` | **YES** | **YES** | 2 |

Close judgment: **PASS for `NAROTH_TERMINAL_REFLOW=0`.** The extra up-clears are gone; 0 content rows are erased above the prompt in all four typed shrink cases. The content row above the prompt survives, and the old prompt row is gone (no stale prompt row or fragment in the full history).

#### Smart, typed `make it better`, 80 -> 40 at reflow 0

```text
cat -v: ^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better
bytes:  b'\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > make it better'
clears=1; old prompt row line 23 cleared; new prompt line 23; content rows erased=0
old prompt row gone=True; row above before={'line': 22, 'width': 80, 'text': '│ /tmp/naroth-term-r88-24405f95/runs/rs-smart-80-40-120-r0/repo · STATE ready  │'}; row above after={'line': 22, 'width': 40, 'text': '│ /tmp/naroth-term-r88-24405f95/runs/rs-'}; row above expected='│ /tmp/naroth-term-r88-24405f95/runs/rs-'
```

#### MAX, typed `make it better`, 80 -> 40 at reflow 0

```text
cat -v: ^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better
bytes:  b'\r\x1b[2K\xe2\x96\x88 repo \xe2\x80\xa6/repo \xe2\x94\x82 MAX > make it better'
clears=1; old prompt row line 24 cleared; new prompt line 34; content rows erased=0
old prompt row gone=True; row above before={'line': 33, 'width': 80, 'text': '│ /tmp/naroth-term-r88-24405f95/runs/rs-max-80-40-120-r0/repo █ STATE ready    │'}; row above after={'line': 33, 'width': 40, 'text': '│ /tmp/naroth-term-r88-24405f95/runs/rs-'}; row above expected='│ /tmp/naroth-term-r88-24405f95/runs/rs-'
```

#### Smart, typed `make it better`, 120 -> 40 at reflow 0

```text
cat -v: ^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better
bytes:  b'\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > make it better'
clears=1; old prompt row line 18 cleared; new prompt line 18; content rows erased=0
old prompt row gone=True; row above before={'line': 17, 'width': 120, 'text': '│ › LEVEL Smart · REPO /tmp/naroth-term-r88-24405f95/runs/rs-smart-120-40-r0/repo · STATE ready                        │'}; row above after={'line': 17, 'width': 40, 'text': '│ › LEVEL Smart · REPO /tmp/naroth-term-'}; row above expected='│ › LEVEL Smart · REPO /tmp/naroth-term-'
```

#### MAX, typed `make it better`, 120 -> 40 at reflow 0

```text
cat -v: ^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better
bytes:  b'\r\x1b[2K\xe2\x96\x88 repo \xe2\x80\xa6/repo \xe2\x94\x82 MAX > make it better'
clears=1; old prompt row line 24 cleared; new prompt line 29; content rows erased=0
old prompt row gone=True; row above before={'line': 28, 'width': 120, 'text': '│ ▣ LEVEL MAX █ REPO /tmp/naroth-term-r88-24405f95/runs/rs-max-120-40-r0/repo █ STATE ready                            │'}; row above after={'line': 28, 'width': 40, 'text': '│ ▣ LEVEL MAX █ REPO /tmp/naroth-term-r8'}; row above expected='│ ▣ LEVEL MAX █ REPO /tmp/naroth-term-r8'
```

## Re-run coverage cases (long wrap, rapid, task, panel)

| New case | Ran? | Result | Notes |
|---|---|---|---|
| Typed text long enough to wrap at 40 columns | YES | **PASS** | Smart + MAX, both modes; 80 -> 40 -> 120; rows wrap without splitting words. |
| Rapid / repeated resizes | YES | **PASS** | 6 resizes `40,120,40,120,40,120` in PTY both modes, plus a synchronous reflowing screen replay at reflow 1. Detached tmux rapid probing was not used (harness PTY width lag). |
| Resize during a running task | YES | **PASS** | Both modes, Smart, 80 -> 40 while task active; prompt returns at <=40. |
| Resize during panel output | YES | **PASS** | Both modes, Smart, `/help` panel, 20 -> 40; resize lands during panel bytes. |

### Long typed text wrapping at 40 columns

Mode 1 on the non-reflow PTY emulator erases 1 content row at the 80 -> 40 shrink because the setting expects terminal reflow; tmux (which reflows) preserves content and removes the old prompt. Mode 0 on the non-reflow emulator erases 0 content rows and passes all checks.

| Mode | Level | Typed | Resizes | Redraw rows per step | No split word | Status ok | tmux old prompt gone / content preserved | Non-reflow content erased | Non-reflow old prompt gone / row above survives / content preserved | Clear rows ok |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Smart | `make it better and keep code simple` | [40, 120] | 80->40: ['› repo …/repo │ Smart > make it better', '  and keep code simple'] widths [38, 22]; 40->120: ['› repo /tmp/naroth-term-r88-24405f95/runs/rs-smart-longwrap-80-40-120/repo │ OMNIVARETH [Smart] > make it better and', '  keep code simple'] widths [116, 18] | True | True | True / True | 1 | True / False / False | False |
| 0 | Smart | `make it better and keep code simple` | [40, 120] | 80->40: ['› repo …/repo │ Smart > make it better', '  and keep code simple'] widths [38, 22]; 40->120: ['› repo /tmp/naroth-term-r88-24405f95/runs/rs-smart-longwrap-80-40-120-r0/repo │ OMNIVARETH [Smart] > make it better and', '  keep code simple'] widths [119, 18] | True | True | False / True | 0 | True / True / True | True |
| 1 | MAX | `make it better and keep code simple` | [40, 120] | 80->40: ['█ repo …/repo │ MAX > make it better', '  and keep code simple'] widths [36, 22]; 40->120: ['█ repo /tmp/naroth-term-r88-24405f95/runs/rs-max-longwrap-80-40-120/repo │ OMNIVARETH [MAX] > make it better and keep', '  code simple'] widths [117, 13] | True | True | True / True | 1 | True / False / False | False |
| 0 | MAX | `make it better and keep code simple` | [40, 120] | 80->40: ['█ repo …/repo │ MAX > make it better', '  and keep code simple'] widths [36, 22]; 40->120: ['█ repo /tmp/naroth-term-r88-24405f95/runs/rs-max-longwrap-80-40-120-r0/repo │ OMNIVARETH [MAX] > make it better and', '  keep code simple'] widths [115, 18] | True | True | False / True | 0 | True / True / True | True |

#### Long wrap exact rows: rs-smart-longwrap-80-40-120 (reflow 1)

```text
80 -> 40: 83 B, clears 2, rows=['› repo …/repo │ Smart > make it better', '  and keep code simple'], widths=[38, 22]
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better^M^M
  and keep code simple
40 -> 120: 155 B, clears 2, rows=['› repo /tmp/naroth-term-r88-24405f95/runs/rs-smart-longwrap-80-40-120/repo │ OMNIVARETH [Smart] > make it better and', '  keep code simple'], widths=[116, 18]
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^@M-: repo /tmp/naroth-term-r88-24405f95/runs/rs-smart-longwrap-80-40-120/repo M-bM-^TM-^B OMNIVARETH [Smart] > make it better and^M^M
  keep code simple
```

#### Long wrap exact rows: rs-smart-longwrap-80-40-120-r0 (reflow 0)

```text
80 -> 40: 74 B, clears 1, rows=['› repo …/repo │ Smart > make it better', '  and keep code simple'], widths=[38, 22]
cat -v: ^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better^M^M
  and keep code simple
40 -> 120: 158 B, clears 2, rows=['› repo /tmp/naroth-term-r88-24405f95/runs/rs-smart-longwrap-80-40-120-r0/repo │ OMNIVARETH [Smart] > make it better and', '  keep code simple'], widths=[119, 18]
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^@M-: repo /tmp/naroth-term-r88-24405f95/runs/rs-smart-longwrap-80-40-120-r0/repo M-bM-^TM-^B OMNIVARETH [Smart] > make it better and^M^M
  keep code simple
```

#### Long wrap exact rows: rs-max-longwrap-80-40-120 (reflow 1)

```text
80 -> 40: 81 B, clears 2, rows=['█ repo …/repo │ MAX > make it better', '  and keep code simple'], widths=[36, 22]
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better^M^M
  and keep code simple
40 -> 120: 151 B, clears 2, rows=['█ repo /tmp/naroth-term-r88-24405f95/runs/rs-max-longwrap-80-40-120/repo │ OMNIVARETH [MAX] > make it better and keep', '  code simple'], widths=[117, 13]
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^VM-^H repo /tmp/naroth-term-r88-24405f95/runs/rs-max-longwrap-80-40-120/repo M-bM-^TM-^B OMNIVARETH [MAX] > make it better and keep^M^M
  code simple
```

#### Long wrap exact rows: rs-max-longwrap-80-40-120-r0 (reflow 0)

```text
80 -> 40: 72 B, clears 1, rows=['█ repo …/repo │ MAX > make it better', '  and keep code simple'], widths=[36, 22]
cat -v: ^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better^M^M
  and keep code simple
40 -> 120: 154 B, clears 2, rows=['█ repo /tmp/naroth-term-r88-24405f95/runs/rs-max-longwrap-80-40-120-r0/repo │ OMNIVARETH [MAX] > make it better and', '  keep code simple'], widths=[115, 18]
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^VM-^H repo /tmp/naroth-term-r88-24405f95/runs/rs-max-longwrap-80-40-120-r0/repo M-bM-^TM-^B OMNIVARETH [MAX] > make it better and^M^M
  keep code simple
```

### Rapid and repeated resizes

| Mode | Probe | Resizes | Redraw rows/step | Clears/step | Non-reflow content erased | Non-reflow old prompt gone | Non-reflow row above survives | Clear rows ok |
|---|---|---|---|---|---|---|---|---|
| 1 | rs-smart-rapid-6 | [40, 120, 40, 120, 40, 120] | [1, 1, 1, 1, 1, 1] | [2, 1, 3, 1, 3, 1] | 5 | True | False | False |
| 0 | rs-smart-rapid-6-r0 | [40, 120, 40, 120, 40, 120] | [1, 1, 1, 1, 1, 1] | [1, 1, 1, 1, 1, 1] | 0 | True | True | True |

Mode 1 on the non-reflow PTY emulator erases rows by design because the setting expects the terminal to reflow; the synchronous reflow replay below is the matching-terminal check for reflow 1. Mode 0 on the non-reflow emulator erases 0 rows and passes all checks.

Synchronous reflowing screen replay of the reflow-1 rapid PTY capture (`rs-smart-rapid-reflow-h80`, 80x80):

| Step | Resize | New prompt rows | Content lines before/after | Content preserved | Old prompt gone | Extra prompt rows |
|---|---|---|---|---|---|---|
| 80 -> 40 | 58 B | ['› repo …/repo │ Smart > make it better'] | 23 / 46 | **True** | **True** | 0 |
| 40 -> 120 | 119 B | ['› repo /tmp/naroth-term-r88-24405f95/runs/rs-smart-rapid-reflow-h80/repo │ OMNIVARETH [Smart] > make it better'] | 46 / 23 | **True** | **True** | 0 |
| 120 -> 40 | 67 B | ['› repo …/repo │ Smart > make it better'] | 23 / 46 | **True** | **True** | 0 |
| 40 -> 120 | 119 B | ['› repo /tmp/naroth-term-r88-24405f95/runs/rs-smart-rapid-reflow-h80/repo │ OMNIVARETH [Smart] > make it better'] | 46 / 23 | **True** | **True** | 0 |
| 120 -> 40 | 67 B | ['› repo …/repo │ Smart > make it better'] | 23 / 46 | **True** | **True** | 0 |
| 40 -> 120 | 119 B | ['› repo /tmp/naroth-term-r88-24405f95/runs/rs-smart-rapid-reflow-h80/repo │ OMNIVARETH [Smart] > make it better'] | 46 / 23 | **True** | **True** | 0 |

Rapid sync-reflow check passed: **True**; exit code 0.

Rapid tmux note: a detached tmux `resize-window` updates the window screen before the pane PTY width at 0.08s intervals (verified with a PTY width logger). That mismatch makes the app redraw briefly with the old width and can erase content rows in tmux; this is a harness race, not a synchronous-terminal result, so rapid tmux is not counted. Synchronous reflow replay passed every step.

### Resize during a running task

| Mode | Probe | Passed | Exit | Evidence |
|---|---|---|---|---|
| reflow_on | rs-smart-task-resize | **PASS** | 0 | exit=0; marker='naroth: running task at level'; resize 80 -> 40 during task at t=1.335s (task prompt returned at t=1.72s; prompt before resize=False; prompt in resize chunk=False); task status line=True; result line/status=True; prompt row width=23 <= 40; screen prompt row='› repo …/repo │ Smart >'; panic=[] |
| reflow_off | rs-smart-task-resize-r0 | **PASS** | 0 | exit=0; marker='naroth: running task at level'; resize 80 -> 40 during task at t=1.429s (task prompt returned at t=1.812s; prompt before resize=False; prompt in resize chunk=False); task status line=True; result line/status=True; prompt row width=23 <= 40; screen prompt row='› repo …/repo │ Smart >'; panic=[] |

### Resize during panel output

| Mode | Probe | Passed | Exit | Landing | Panel bytes | Resize offset | Chunk | Prompt | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| reflow_on | rs-smart-panel-20-40 | **PASS** | 0 | during_panel_output | 4965..17422 | 9038 | 8415 B | `› repo …/repo │ Smart >` (w=23) | exit=0; panel title=True; closing border=True; commands present=17/17; resize 20 -> 40 offset 9038 vs panel bytes 4965..17422 => during_panel_output; resize chunk 8415 B clear=False prompt=True; prompt row width=23 <= 40; prompt='› repo …/repo │ Smart >'; panic=[] |
| reflow_off | rs-smart-panel-20-40-r0 | **PASS** | 0 | during_panel_output | 4965..17422 | 7273 | 10180 B | `› repo …/repo │ Smart >` (w=23) | exit=0; panel title=True; closing border=True; commands present=17/17; resize 20 -> 40 offset 7273 vs panel bytes 4965..17422 => during_panel_output; resize chunk 10180 B clear=False prompt=True; prompt row width=23 <= 40; prompt='› repo …/repo │ Smart >'; panic=[] |

### `/status` reflow lines

| Level | Mode 1 | Mode 0 |
|---|---|---|
| Smart | │   reflow: on                                                                                                         │ | │   reflow: off                                                                                                        │ |
| MAX | │   REFLOW: ON                                                                                                         │ | │   REFLOW: OFF                                                                                                        │ |

## CLI claims

| Claim | Result | Evidence |
|---|---|---|
| 1 | **PASS** | rows: ['› Smart > make it', '  better'], widths: [17, 8] (limit 20), continuation indent: [2], no split word |
| 2 | **PASS** | rows: ['› repo …/repo │ Smart > make it better'], widths: [38] (limit 40), rows=1, no split word |
| 3 | **PASS** | rows: ['› repo …/repo │ OMNIVARETH [Smart] > make it better'], widths: [51] (limit 80), rows=1, no split word |
| 4 | **PASS** | 20: prompt '› Smart > ' (no repo); 40: '› repo …/repo │ Smart > ' (full 49-char path shown as '…/repo'); 80: '› repo …/repo │ OMNIVARETH [Smart] > '; 120: '› repo /tmp/naroth-term-r88-24405f95/runs/widths-120/repo │ OMNIVARETH [Smart] > ' |
| 5 | **PASS** | typed wrap rows ['› Smart > make it', '  better'] (2-space indent); Tab '/he' -> '› Smart > /help'; Up -> '› Smart > /help'; Up -> ['› Smart > make it', '  better']; Down -> '› Smart > /help'; Down -> '› Smart >'; help panel opened=True; exit=0 |
| 6 | **PASS** | 6/6 task status lines clean at 80 cols (widths [61, 31, 41, 36, 36, 36]; col 0; newline; no ANSI; 0 Smart spinner frame glyphs +/-120 bytes); all 8/8 plain 'naroth:' lines start at column 0 and end with newline |

## Failing rows and coverage checks

No failing rows. All 18 rows pass. All reflow-mode and new-coverage checks pass.

## What was not tested

- Only levels Smart and MAX were run for prompt, task, help, and resize probes; Simple, Super, and Ultra were not run.
- No real terminal window (xterm, GNOME Terminal, kitty, Alacritty, etc.) was run. Terminal behavior was checked with tmux and with byte-level PTY screen emulators (non-reflow and synchronous-reflow models).
- `NAROTH_TERMINAL_REFLOW` was tested only through the environment variable (`1` and `0`). The `~/.naroth/state.json` and repo `.naroth.json` setting sources were not tested through the CLI; the default-on value with the variable unset was not separately probed for resize redraws.
- Task resize and panel resize were run in the PTY harness only, not in tmux.
- Rapid tmux resizing was not counted because detached tmux updates the screen before the pane PTY width at sub-0.2s intervals; rapid reflow was checked with the synchronous reflowing screen replay instead.
- The panel resize probe lands during `/help` output at 20 -> 40; a resize during a single small write (for example `/help` at 80 -> 40 where the whole panel fits one PTY write) still lands after the panel bytes finish.
- Each case was run once. Product unit tests were run through the CLI test suite and full gate (see Gate result); no product code was edited.
- Exact exit codes come from PTY probes; tmux exit is detected by the session closing.

## Gate result

- Head: `2ec9b0f77ba60154abe090f358fba8ee108f4320`
- Command: `cd naroth-cli && PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py --expect-commit 2ec9b0f77ba60154abe090f358fba8ee108f4320`
- CLI test suite: **PASS** — PASS full-cli-tests: 512 tests in 792.407s; limit 1800s
- Full gate: **PASS** — 23/23 checks PASS; full-cli-tests 512 tests in 792.407s (limit 1800s). (1972 s wall time)
- Log: `gate_r88.log`

## Round 88 claim checks

- Script: `round88_claims.py`; evidence: `round88_claims.json`.
- Overall: **FAIL**

| ID | Claim | Result | Evidence |
|---|---|---|---|
| 1a | Comments/docstrings/strings/imports do not count; real fn(...), module.fn(...), and extra test_*.py calls do | **PASS** | mention/import/callable cases all stay untested and open=True; bare call closes=True probe=[False, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_bare_call and the test passes']; module.fn call closes=True; extra test file call closes=True. |
| 1b | Only fn(...) or module.fn(...) counts; a same-named method on another object or a dead-branch call does not count | **FAIL** | self.add_numbers test closes gap=True probe=[False, 'add_numbers is called at tests/test_naroth_cli.py:7 in tests.test_naroth_cli.T.test_same_named_method and the test passes'] untested=[] direct_call_error=RuntimeError: add_numbers is still broken and untested; if False dead branch closes gap=True probe=[False, 'add_numbers is called at tests/test_naroth_cli.py:7 in tests.test_naroth_cli.T.test_dead_branch and the test passes']. |
| 2 | Probe runs the specific calling test, closes only on pass, reports call site and test result | **PASS** | failing calling test stays open=True probe=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.SampleTests.test_add_numbers but the test did not pass: ERROR: test_add_numbers (tests.test_naroth_cli.SampleTests.test_add_numbers)']; passing calling test closes while unrelated failing test is not run=True probe=[False, 'add_numbers is called at tests/test_naroth_cli.py:8 in tests.test_naroth_cli.SampleTests.test_adds and the test passes']; one passing + one failing calling test stays open=True probe=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.SampleTests.test_call_good but the test did not pass: FAIL: test_call_bad (tests.test_naroth_cli.SampleTests.test_call_bad)']. |
| 3 | Gate full-cli-tests limit is 1800s, line shows limit and suite time, timeout is TIMEOUT and overall says FAIL (TIMEOUT) | **PASS** | constant=1800; real 1s timeout on a 5s test returned status=TIMEOUT line='TIMEOUT full-cli-tests: limit 1s' detail='limit 1s'; overall(TIMEOUT)='OVERALL: FAIL (TIMEOUT)'; overall(FAIL)='OVERALL: FAIL'; overall(PASS)='OVERALL: PASS'. |
| 4a | _inspect_code reuses its parsed test tree (own test file parsed once) | **PASS** | ast.parse filenames=['__init__.py', 'samplemod.py', 'test_naroth_cli.py', 'test_extra.py']; test_naroth_cli.py parsed 1 time(s), test_extra.py parsed 1 time(s). |
| 4b | No test was weakened (all old test methods identical by AST; only R88 tests added) | **PASS** | old test methods=526, new test methods in test_naroth_cli.py=526, missing=0, changed=0; EXPECTED_CLI_TEST_COUNT 507 -> 512; tests tree diff=['A\tnaroth/tests/cli_gap_discovery_round88_tests.py', 'M\tnaroth/tests/test_naroth_cli.py']. |
| 5 | EXPECTED_CLI_TEST_COUNT is 512; gate says OVERALL: PASS with 512 tests and 1800s limit | **PASS** | EXPECTED_CLI_TEST_COUNT=512; gate_r88.json present=True; full-cli-tests line='PASS full-cli-tests: 512 tests in 792.407s; limit 1800s'; overall='PASS'; exit=0. |

## Exact Round 87 false-close defect retest

- Script: `defect_retest_r88.py`; evidence: `defect_retest_r88.json`.
- Fixed: **True** — Before at e7cf3d42: probe before=[True, 'own test file does not name add_numbers']; after comment/string/docstring mention test probe=[False, 'add_numbers is named in the own test file and its test passes']; untested after=[]; direct call fails=True. Now at 2ec9b0f7: probe before=[True, 'own test file does not name add_numbers in a test call']; after same mention test probe=[True, 'own test file does not name add_numbers in a test call']; untested after=['samplemod.py.add_numbers']; direct call fails=True.
- Old head `e7cf3d422a6c0cd50c225d7da0e3cdf25043a81e` probe after mention test: [False, 'add_numbers is named in the own test file and its test passes'].
- New head `2ec9b0f77ba60154abe090f358fba8ee108f4320` probe after mention test: [True, 'own test file does not name add_numbers in a test call'].
- Product code was not changed.

## New defect probe at Round 88 (bounded)

- Class: Any x.fn(...) call in a test method, including a method on the test class itself or a call in dead code, closes the untested-function gap and removes the function from _inspect_code untested, even when the module function is never called.
- Script: `defect_probe_r88.py`; evidence: `defect_probe_r88.json`.
- Reproduced: **True** — before probe=[True, 'own test file does not name add_numbers in a test call']. After adding a passing test that only calls its own method self.add_numbers(2, 3) (the samplemod function is never called): probe=[False, 'add_numbers is called at tests/test_naroth_cli.py:7 in tests.test_naroth_cli.T.test_same_named_method and the test passes']; untested=[]; direct call still fails: RuntimeError: add_numbers is still broken and untested. Dead branch case (if False: add_numbers(2, 3)): probe=[False, 'add_numbers is called at tests/test_naroth_cli.py:7 in tests.test_naroth_cli.T.test_dead_branch and the test passes']; untested=[].
- Exact file and line: naroth/naroth_cli/gap_discovery.py:572 (_test_call_target returns func.attr for every ast.Attribute call) and naroth/naroth_cli/gap_discovery.py:616 (_calls_in_tree walks all calls with ast.walk, including dead branches).
- Product code was not changed.

## Verdict

**VERDICT (18 rows + reflow): SHIP IT** — 18/18 rows pass, all base reflow-mode checks pass (reflow 1 matches round 85 bytes, reflow 0 clears only stored prompt rows and preserves content above the prompt), and all four re-run coverage cases ran and pass. See the Gate result, Round 88 claim checks, false-close retest, and new defect probe sections for the Round 88 findings.

**OVERALL ROUND 88 VERDICT: ONE MORE ROUND** — the 18 terminal rows and reflow modes pass, but a Round 88 claim check failed at this head. See the Round 88 claim checks and new defect probe sections.

## What was done and what is needed

- Done: ran the full gate at `2ec9b0f77ba60154abe090f358fba8ee108f4320`, ran the 18-row checker and both reflow modes, re-ran the `f40148b` non-reflow defect cases with reflow off, re-ran long wrapping, rapid/repeated resizes, task resize, and panel-output resize, checked the Round 88 claims, retested the Round 87 false-close defect, and ran a bounded probe for one new defect class.
- Needed from you: review the verdict and evidence; push/merge/deploy was not done, so tell me whether to push this branch or open another round.
