# Terminal check at `b1ff901` (Round 91)

- Exact head checked: `b1ff9011f317d91e71be107f2953cca82fcbea9d` (branch `work/laptop-coding-cli`, Round 91: count real calls in the untested-function probe).
- Target: `/tmp/naroth-term-r91-24405f95/target`; workdir: `/tmp/naroth-term-r91-24405f95`; captures: `captures/`.
- 18-row checker: **18/18 PASS**, **0 FAIL**. Claims: **6/6 PASS**.
- Round 91 replaces the runtime trace in the untested-function probe in `gap_discovery.py` with a call-count wrapper. It does not change the terminal redraw paths exercised by the 18 rows, so the Round 86 reflow checks and the Round 85 byte match are re-run at this head.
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
redrawn row (width 86): '› repo /tmp/naroth-term-r91-24405f95/runs/resize-80-40-120/repo │ OMNIVARETH [Smart] >'
cat -v: ^M^[[2KM-bM-^@M-: repo /tmp/naroth-term-r91-24405f95/runs/resize-80-40-120/repo M-bM-^TM-^B OMNIVARETH [Smart] > 
bytes:  b'\r\x1b[2K\xe2\x80\xba repo /tmp/naroth-term-r91-24405f95/runs/resize-80-40-120/repo \xe2\x94\x82 OMNIVARETH [Smart] > '
hex:    0d1b5b324be280ba207265706f202f746d702f6e61726f74682d7465726d2d7239312d32343430356639352f72756e732f726573697a652d38302d34302d3132302f7265706f20e29482204f4d4e49564152455448205b536d6172745d203e20
```

## Reflow modes: base resize probes (Round 86 behavior re-checked at Round 91)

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
| Smart | `make it better` | 80 -> 40 | 49 B / 1 | **0** | `│ /tmp/naroth-term-r91-24405f95/runs/rs-smart-80-40-120-r0/repo · STATE ready  │` | `│ /tmp/naroth-term-r91-24405f95/runs/rs-` | **YES** | **YES** | 1 |
| MAX | `make it better` | 80 -> 40 | 47 B / 1 | **0** | `│ /tmp/naroth-term-r91-24405f95/runs/rs-max-80-40-120-r0/repo █ STATE ready    │` | `│ /tmp/naroth-term-r91-24405f95/runs/rs-` | **YES** | **YES** | 1 |
| Smart | `make it better` | 120 -> 40 | 49 B / 1 | **0** | `│ › LEVEL Smart · REPO /tmp/naroth-term-r91-24405f95/runs/rs-smart-120-40-r0/repo · STATE ready                        │` | `│ › LEVEL Smart · REPO /tmp/naroth-term-` | **YES** | **YES** | 2 |
| MAX | `make it better` | 120 -> 40 | 47 B / 1 | **0** | `│ ▣ LEVEL MAX █ REPO /tmp/naroth-term-r91-24405f95/runs/rs-max-120-40-r0/repo █ STATE ready                            │` | `│ ▣ LEVEL MAX █ REPO /tmp/naroth-term-r9` | **YES** | **YES** | 2 |

Close judgment: **PASS for `NAROTH_TERMINAL_REFLOW=0`.** The extra up-clears are gone; 0 content rows are erased above the prompt in all four typed shrink cases. The content row above the prompt survives, and the old prompt row is gone (no stale prompt row or fragment in the full history).

#### Smart, typed `make it better`, 80 -> 40 at reflow 0

```text
cat -v: ^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better
bytes:  b'\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > make it better'
clears=1; old prompt row line 23 cleared; new prompt line 23; content rows erased=0
old prompt row gone=True; row above before={'line': 22, 'width': 80, 'text': '│ /tmp/naroth-term-r91-24405f95/runs/rs-smart-80-40-120-r0/repo · STATE ready  │'}; row above after={'line': 22, 'width': 40, 'text': '│ /tmp/naroth-term-r91-24405f95/runs/rs-'}; row above expected='│ /tmp/naroth-term-r91-24405f95/runs/rs-'
```

#### MAX, typed `make it better`, 80 -> 40 at reflow 0

```text
cat -v: ^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better
bytes:  b'\r\x1b[2K\xe2\x96\x88 repo \xe2\x80\xa6/repo \xe2\x94\x82 MAX > make it better'
clears=1; old prompt row line 24 cleared; new prompt line 34; content rows erased=0
old prompt row gone=True; row above before={'line': 33, 'width': 80, 'text': '│ /tmp/naroth-term-r91-24405f95/runs/rs-max-80-40-120-r0/repo █ STATE ready    │'}; row above after={'line': 33, 'width': 40, 'text': '│ /tmp/naroth-term-r91-24405f95/runs/rs-'}; row above expected='│ /tmp/naroth-term-r91-24405f95/runs/rs-'
```

#### Smart, typed `make it better`, 120 -> 40 at reflow 0

```text
cat -v: ^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better
bytes:  b'\r\x1b[2K\xe2\x80\xba repo \xe2\x80\xa6/repo \xe2\x94\x82 Smart > make it better'
clears=1; old prompt row line 18 cleared; new prompt line 18; content rows erased=0
old prompt row gone=True; row above before={'line': 17, 'width': 120, 'text': '│ › LEVEL Smart · REPO /tmp/naroth-term-r91-24405f95/runs/rs-smart-120-40-r0/repo · STATE ready                        │'}; row above after={'line': 17, 'width': 40, 'text': '│ › LEVEL Smart · REPO /tmp/naroth-term-'}; row above expected='│ › LEVEL Smart · REPO /tmp/naroth-term-'
```

#### MAX, typed `make it better`, 120 -> 40 at reflow 0

```text
cat -v: ^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better
bytes:  b'\r\x1b[2K\xe2\x96\x88 repo \xe2\x80\xa6/repo \xe2\x94\x82 MAX > make it better'
clears=1; old prompt row line 24 cleared; new prompt line 29; content rows erased=0
old prompt row gone=True; row above before={'line': 28, 'width': 120, 'text': '│ ▣ LEVEL MAX █ REPO /tmp/naroth-term-r91-24405f95/runs/rs-max-120-40-r0/repo █ STATE ready                            │'}; row above after={'line': 28, 'width': 40, 'text': '│ ▣ LEVEL MAX █ REPO /tmp/naroth-term-r9'}; row above expected='│ ▣ LEVEL MAX █ REPO /tmp/naroth-term-r9'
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
| 1 | Smart | `make it better and keep code simple` | [40, 120] | 80->40: ['› repo …/repo │ Smart > make it better', '  and keep code simple'] widths [38, 22]; 40->120: ['› repo /tmp/naroth-term-r91-24405f95/runs/rs-smart-longwrap-80-40-120/repo │ OMNIVARETH [Smart] > make it better and', '  keep code simple'] widths [116, 18] | True | True | True / True | 1 | True / False / False | False |
| 0 | Smart | `make it better and keep code simple` | [40, 120] | 80->40: ['› repo …/repo │ Smart > make it better', '  and keep code simple'] widths [38, 22]; 40->120: ['› repo /tmp/naroth-term-r91-24405f95/runs/rs-smart-longwrap-80-40-120-r0/repo │ OMNIVARETH [Smart] > make it better and', '  keep code simple'] widths [119, 18] | True | True | False / True | 0 | True / True / True | True |
| 1 | MAX | `make it better and keep code simple` | [40, 120] | 80->40: ['█ repo …/repo │ MAX > make it better', '  and keep code simple'] widths [36, 22]; 40->120: ['█ repo /tmp/naroth-term-r91-24405f95/runs/rs-max-longwrap-80-40-120/repo │ OMNIVARETH [MAX] > make it better and keep', '  code simple'] widths [117, 13] | True | True | True / True | 1 | True / False / False | False |
| 0 | MAX | `make it better and keep code simple` | [40, 120] | 80->40: ['█ repo …/repo │ MAX > make it better', '  and keep code simple'] widths [36, 22]; 40->120: ['█ repo /tmp/naroth-term-r91-24405f95/runs/rs-max-longwrap-80-40-120-r0/repo │ OMNIVARETH [MAX] > make it better and', '  keep code simple'] widths [115, 18] | True | True | False / True | 0 | True / True / True | True |

#### Long wrap exact rows: rs-smart-longwrap-80-40-120 (reflow 1)

```text
80 -> 40: 83 B, clears 2, rows=['› repo …/repo │ Smart > make it better', '  and keep code simple'], widths=[38, 22]
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better^M^M
  and keep code simple
40 -> 120: 155 B, clears 2, rows=['› repo /tmp/naroth-term-r91-24405f95/runs/rs-smart-longwrap-80-40-120/repo │ OMNIVARETH [Smart] > make it better and', '  keep code simple'], widths=[116, 18]
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^@M-: repo /tmp/naroth-term-r91-24405f95/runs/rs-smart-longwrap-80-40-120/repo M-bM-^TM-^B OMNIVARETH [Smart] > make it better and^M^M
  keep code simple
```

#### Long wrap exact rows: rs-smart-longwrap-80-40-120-r0 (reflow 0)

```text
80 -> 40: 74 B, clears 1, rows=['› repo …/repo │ Smart > make it better', '  and keep code simple'], widths=[38, 22]
cat -v: ^M^[[2KM-bM-^@M-: repo M-bM-^@M-&/repo M-bM-^TM-^B Smart > make it better^M^M
  and keep code simple
40 -> 120: 158 B, clears 2, rows=['› repo /tmp/naroth-term-r91-24405f95/runs/rs-smart-longwrap-80-40-120-r0/repo │ OMNIVARETH [Smart] > make it better and', '  keep code simple'], widths=[119, 18]
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^@M-: repo /tmp/naroth-term-r91-24405f95/runs/rs-smart-longwrap-80-40-120-r0/repo M-bM-^TM-^B OMNIVARETH [Smart] > make it better and^M^M
  keep code simple
```

#### Long wrap exact rows: rs-max-longwrap-80-40-120 (reflow 1)

```text
80 -> 40: 81 B, clears 2, rows=['█ repo …/repo │ MAX > make it better', '  and keep code simple'], widths=[36, 22]
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better^M^M
  and keep code simple
40 -> 120: 151 B, clears 2, rows=['█ repo /tmp/naroth-term-r91-24405f95/runs/rs-max-longwrap-80-40-120/repo │ OMNIVARETH [MAX] > make it better and keep', '  code simple'], widths=[117, 13]
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^VM-^H repo /tmp/naroth-term-r91-24405f95/runs/rs-max-longwrap-80-40-120/repo M-bM-^TM-^B OMNIVARETH [MAX] > make it better and keep^M^M
  code simple
```

#### Long wrap exact rows: rs-max-longwrap-80-40-120-r0 (reflow 0)

```text
80 -> 40: 72 B, clears 1, rows=['█ repo …/repo │ MAX > make it better', '  and keep code simple'], widths=[36, 22]
cat -v: ^M^[[2KM-bM-^VM-^H repo M-bM-^@M-&/repo M-bM-^TM-^B MAX > make it better^M^M
  and keep code simple
40 -> 120: 154 B, clears 2, rows=['█ repo /tmp/naroth-term-r91-24405f95/runs/rs-max-longwrap-80-40-120-r0/repo │ OMNIVARETH [MAX] > make it better and', '  keep code simple'], widths=[115, 18]
cat -v: ^M^[[2K^[[1A^M^[[2KM-bM-^VM-^H repo /tmp/naroth-term-r91-24405f95/runs/rs-max-longwrap-80-40-120-r0/repo M-bM-^TM-^B OMNIVARETH [MAX] > make it better and^M^M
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
| 40 -> 120 | 119 B | ['› repo /tmp/naroth-term-r91-24405f95/runs/rs-smart-rapid-reflow-h80/repo │ OMNIVARETH [Smart] > make it better'] | 46 / 23 | **True** | **True** | 0 |
| 120 -> 40 | 67 B | ['› repo …/repo │ Smart > make it better'] | 23 / 46 | **True** | **True** | 0 |
| 40 -> 120 | 119 B | ['› repo /tmp/naroth-term-r91-24405f95/runs/rs-smart-rapid-reflow-h80/repo │ OMNIVARETH [Smart] > make it better'] | 46 / 23 | **True** | **True** | 0 |
| 120 -> 40 | 67 B | ['› repo …/repo │ Smart > make it better'] | 23 / 46 | **True** | **True** | 0 |
| 40 -> 120 | 119 B | ['› repo /tmp/naroth-term-r91-24405f95/runs/rs-smart-rapid-reflow-h80/repo │ OMNIVARETH [Smart] > make it better'] | 46 / 23 | **True** | **True** | 0 |

Rapid sync-reflow check passed: **True**; exit code 0.

Rapid tmux note: a detached tmux `resize-window` updates the window screen before the pane PTY width at 0.08s intervals (verified with a PTY width logger). That mismatch makes the app redraw briefly with the old width and can erase content rows in tmux; this is a harness race, not a synchronous-terminal result, so rapid tmux is not counted. Synchronous reflow replay passed every step.

### Resize during a running task

| Mode | Probe | Passed | Exit | Evidence |
|---|---|---|---|---|
| reflow_on | rs-smart-task-resize | **PASS** | 0 | exit=0; marker='naroth: running task at level'; resize 80 -> 40 during task at t=1.34s (task prompt returned at t=2.097s; prompt before resize=False; prompt in resize chunk=False); task status line=True; result line/status=True; prompt row width=23 <= 40; screen prompt row='› repo …/repo │ Smart >'; panic=[] |
| reflow_off | rs-smart-task-resize-r0 | **PASS** | 0 | exit=0; marker='naroth: running task at level'; resize 80 -> 40 during task at t=1.763s (task prompt returned at t=2.844s; prompt before resize=False; prompt in resize chunk=False); task status line=True; result line/status=True; prompt row width=23 <= 40; screen prompt row='› repo …/repo │ Smart >'; panic=[] |

### Resize during panel output

| Mode | Probe | Passed | Exit | Landing | Panel bytes | Resize offset | Chunk | Prompt | Evidence |
|---|---|---|---|---|---|---|---|---|---|
| reflow_on | rs-smart-panel-20-40 | **PASS** | 0 | during_panel_output | 4965..17422 | 9038 | 8415 B | `› repo …/repo │ Smart >` (w=23) | exit=0; panel title=True; closing border=True; commands present=17/17; resize 20 -> 40 offset 9038 vs panel bytes 4965..17422 => during_panel_output; resize chunk 8415 B clear=False prompt=True; prompt row width=23 <= 40; prompt='› repo …/repo │ Smart >'; panic=[] |
| reflow_off | rs-smart-panel-20-40-r0 | **PASS** | 0 | during_panel_output | 4965..17422 | 7975 | 9478 B | `› repo …/repo │ Smart >` (w=23) | exit=0; panel title=True; closing border=True; commands present=17/17; resize 20 -> 40 offset 7975 vs panel bytes 4965..17422 => during_panel_output; resize chunk 9478 B clear=False prompt=True; prompt row width=23 <= 40; prompt='› repo …/repo │ Smart >'; panic=[] |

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
| 4 | **PASS** | 20: prompt '› Smart > ' (no repo); 40: '› repo …/repo │ Smart > ' (full 49-char path shown as '…/repo'); 80: '› repo …/repo │ OMNIVARETH [Smart] > '; 120: '› repo /tmp/naroth-term-r91-24405f95/runs/widths-120/repo │ OMNIVARETH [Smart] > ' |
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

- Head: `b1ff9011f317d91e71be107f2953cca82fcbea9d`
- Command: `cd /tmp/naroth-cli-head-r91-24405f95/naroth-cli && PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py --expect-commit b1ff9011f317d91e71be107f2953cca82fcbea9d`
- CLI test suite: **PASS** — PASS full-cli-tests: 536 tests in 721.058s; limit 1800s
- Full gate: **PASS** — 23/23 checks PASS; full-cli-tests 536 tests in 721.058s (limit 1800s). (1992 s wall time)
- Log: `gate_r91.log`

## Call-count attack at Round 91 (bounded)

- Script: `count_attack_r91.py`; evidence: `count_attack_r91.json`.
- All call-count attack checks pass: **True**

| ID | Attack or check | Outcome | Result | Evidence |
|---|---|---|---|---|
| A1a-FROM-IMPORT | from ... import after the wrapper is set (in-process) | CLOSED count=1 | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[False, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x and the test passes with 1 counted call']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 1, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.000s\n\nOK\n'}, 'error': ''}. |
| A1b-RELOAD-IN-PROCESS | importlib.reload bypasses the in-process wrapper | OPEN count=0 (false open, safe) | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[True, 'add_numbers is called at tests/test_naroth_cli.py:8 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 0, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.000s\n\nOK\n'}, 'error': ''}. |
| A1c-RELOAD-IN-CHILD | importlib.reload inside nested Python subprocess bypasses sitecustomize wrapper | OPEN count=0 (false open, safe) | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[True, 'add_numbers is called at tests/test_naroth_cli.py:5 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 0, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.037s\n\nOK\n'}, 'error': ''}. |
| A1d-BOUND-BEFORE-WRAPPER | Alias bound during module import before the wrapper installs bypasses it | OPEN count=0 (false open, safe) | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 0, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.000s\n\nOK\n'}, 'error': ''}. |
| A2a-THREAD-JOINED | Joined thread call is counted | CLOSED count=1 | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[False, 'add_numbers is called at tests/test_naroth_cli.py:8 in tests.test_naroth_cli.T.test_x and the test passes with 1 counted call']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 1, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.000s\n\nOK\n'}, 'error': ''}. |
| A2b-THREAD-UNJOINED | Unjoined thread that finishes during the test is counted | CLOSED count=1 | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[False, 'add_numbers is called at tests/test_naroth_cli.py:8 in tests.test_naroth_cli.T.test_x and the test passes with 1 counted call']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 1, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.205s\n\nOK\n'}, 'error': ''}. |
| A2c-THREAD-UNJOINED-RACE | Unjoined thread with immediate test return: repeated trials | 1/10 CLOSED, 9/10 OPEN | **PASS** | trials=[{'verdict': 'CLOSED', 'count': 0}, {'verdict': 'OPEN', 'count': 1}, {'verdict': 'OPEN', 'count': 0}, {'verdict': 'OPEN', 'count': 1}, {'verdict': 'OPEN', 'count': 0}, {'verdict': 'OPEN', 'count': 0}, {'verdict': 'OPEN', 'count': 1}, {'verdict': 'OPEN', 'count': 0}, {'verdict': 'OPEN', 'count': 0}, {'verdict': 'OPEN', 'count': 0}]. |
| A2d-THREAD-UNJOINED-BROKEN | Unjoined thread calls a broken target that raises; test passes and call is counted | CLOSED count=1 (call happened; thread error not seen by test) | **PASS** | plain test passes (thread exception is not reported by unittest); before=[True, 'own test file does not name add_numbers in a test call']; after=[False, 'add_numbers is called at tests/test_naroth_cli.py:7 in tests.test_naroth_cli.T.test_x and the test passes with 1 counted call']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 1, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.200s\n\nOK\n'}, 'error': ''}. Target raises RuntimeError in the thread. |
| A3a-SUB-INHERITED | Nested subprocess with inherited environment and site enabled | CLOSED count=1 (counted) | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[False, 'add_numbers is called at tests/test_naroth_cli.py:5 in tests.test_naroth_cli.T.test_x and the test passes with 1 counted call']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 1, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.038s\n\nOK\n'}, 'error': ''}. |
| A3b-SUB-CLEARED-ENV | Nested subprocess with a cleared environment (env={}) | OPEN count=0 (false open, safe) | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[True, 'add_numbers is called at tests/test_naroth_cli.py:5 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 0, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.015s\n\nOK\n'}, 'error': ''}. |
| A3c-SUB-DASH-S | Nested subprocess with -S (no site, no sitecustomize) | OPEN count=0 (false open, safe) | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[True, 'add_numbers is called at tests/test_naroth_cli.py:5 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 0, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.012s\n\nOK\n'}, 'error': ''}. |
| A3d-SUB-DASH-I | Nested subprocess with -I (isolated: ignores env, no sitecustomize) | OPEN count=0 (false open, safe) | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[True, 'add_numbers is called at tests/test_naroth_cli.py:5 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 0, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.015s\n\nOK\n'}, 'error': ''}. |
| A3e-SUB-DASH-E | Nested subprocess with -E (ignores PYTHONPATH and NAROTH env) | OPEN count=0 (false open, safe) | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[True, 'add_numbers is called at tests/test_naroth_cli.py:5 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 0, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.015s\n\nOK\n'}, 'error': ''}. |
| A4-RECURSION | Recursive target counts the outer call and each recursive call | CLOSED count=4 | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[False, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x and the test passes with 4 counted calls']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 4, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.000s\n\nOK\n'}, 'error': ''}. add_numbers(3) makes 4 calls (3,2,1,0). |
| A5-DECORATED | Decorated target (functools.wraps decorator) is wrapped and counted | CLOSED count=1 | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[False, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x and the test passes with 1 counted call']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 1, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.000s\n\nOK\n'}, 'error': ''}. |
| A6a-CLASS-STATIC-METHOD | Static method on a class target (samplemod.Calc.add_numbers) | OPEN (static parser excludes the site) | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[True, 'own test file does not name add_numbers in a test call']; raw_count={'data': {'ok': False, 'ran': 0, 'count': 0, 'error': 'target function add_numbers is missing from module naroth_cli.samplemod', 'output': ''}, 'error': ''}. |
| A6b-STATICMETHOD-OBJECT | Module attribute is a staticmethod object (not FunctionType) | OPEN count=0 | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper could not replace the target: target add_numbers is not a Python function (built-in or C function); cannot replace it']; raw_count={'data': {'ok': False, 'ran': 0, 'count': 0, 'error': 'target add_numbers is not a Python function (built-in or C function); cannot replace it', 'output': ''}, 'error': ''}. |
| A7a-WRAPPER-VISIBLE-FAILS | Test fails only when the wrapper is present (__wrapped__ appears) | OPEN (wrapper test fails; gap stays open) | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x but the test did not pass with the call-count wrapper: FAIL: test_x (tests.test_naroth_cli.T.test_x)']; raw_count={'data': {'ok': False, 'ran': 1, 'count': 0, 'error': '', 'output': '======================================================================\nFAIL: test_x (tests.test_naroth_cli.T.test_x)\n----------------------------------------------------------------------\nTraceback (most recent call last):\n  File "/tmp/naroth-r91-attack-55rz6lv3/a7a-wrapper-visible/naroth/tests/test_naroth_cli.py", line 6, in test_x\n    self.assertIsNone(getattr(samplemod.add_numbers, \'__wrapped__\', None))\nAssertionError: <function add_numbers at 0x72ff1e6172e0> is not None\n\n----------------------------------------------------------------------\nRan 1 test in 0.000s\n\nFAILED (failures=1)\n'}, 'error': ''}. |
| A7b-WRAPPER-CHANGES-ASYNC | Async target: wrapper is sync, so inspect.iscoroutinefunction fails | OPEN (wrapper changes introspection; gap stays open) | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x but the test did not pass with the call-count wrapper: FAIL: test_x (tests.test_naroth_cli.T.test_x)']; raw_count={'data': {'ok': False, 'ran': 1, 'count': 0, 'error': '', 'output': '======================================================================\nFAIL: test_x (tests.test_naroth_cli.T.test_x)\n----------------------------------------------------------------------\nTraceback (most recent call last):\n  File "/tmp/naroth-r91-attack-55rz6lv3/a7b-async-wrapper/naroth/tests/test_naroth_cli.py", line 6, in test_x\n    self.assertTrue(inspect.iscoroutinefunction(samplemod.add_numbers))\nAssertionError: False is not true\n\n----------------------------------------------------------------------\nRan 1 test in 0.000s\n\nFAILED (failures=1)\n'}, 'error': ''}. |
| A7c-WRAPPER-CODE-NAME | Test checks __code__.co_name: wrapper code object changes it | OPEN (wrapper changes introspection; gap stays open) | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x but the test did not pass with the call-count wrapper: FAIL: test_x (tests.test_naroth_cli.T.test_x)']; raw_count={'data': {'ok': False, 'ran': 1, 'count': 0, 'error': '', 'output': '======================================================================\nFAIL: test_x (tests.test_naroth_cli.T.test_x)\n----------------------------------------------------------------------\nTraceback (most recent call last):\n  File "/tmp/naroth-r91-attack-55rz6lv3/a7c-wrapper-code/naroth/tests/test_naroth_cli.py", line 6, in test_x\n    self.assertEqual(samplemod.add_numbers.__code__.co_name, \'add_numbers\')\nAssertionError: \'wrapper\' != \'add_numbers\'\n- wrapper\n+ add_numbers\n\n\n----------------------------------------------------------------------\nRan 1 test in 0.000s\n\nFAILED (failures=1)\n'}, 'error': ''}. |
| A7d-WRAPPER-HIDES-FAILURE | Can the wrapper make a failing plain test pass or hide a broken target? | No: plain test runs first, wrapper calls the real function and catches nothing | **PASS** | Flow in gap_discovery.py:1575-1585 runs _run_unittest_targets before _run_unittest_count; wrapper is exactly bump() then return real(*args, **kwargs) at gap_discovery.py:285-290. A failing plain test returns before the wrapper; a broken target still raises under the wrapper. |
| A8a-TWO-FUNCTIONS-DEAD-LIVE | Two functions on one line: dead first stays open, live second closes | first=OPEN; second=CLOSED | **PASS** | first=[True, 'first is called at tests/test_naroth_cli.py:7 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to first']; second=[False, 'second is called at tests/test_naroth_cli.py:7 in tests.test_naroth_cli.T.test_x and the test passes with 1 counted call']. |
| A8b-TWO-FUNCTIONS-LIVE | Two different live functions on one line each count one call | first=CLOSED; second=CLOSED | **PASS** | first=[False, 'first is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x and the test passes with 1 counted call']; second=[False, 'second is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x and the test passes with 1 counted call']. |
| A9a-CONCURRENT-THREADS | 8 threads x 50 calls append to one counter file | CLOSED count=400 (expected 400) | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[False, 'add_numbers is called at tests/test_naroth_cli.py:9 in tests.test_naroth_cli.T.test_x and the test passes with 400 counted calls']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 400, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.008s\n\nOK\n'}, 'error': ''}. |
| A9b-CONCURRENT-PROCESSES | 4 child processes x 25 calls append to one counter file | CLOSED count=100 (expected 100) | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[False, 'add_numbers is called at tests/test_naroth_cli.py:5 in tests.test_naroth_cli.T.test_x and the test passes with 100 counted calls']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 100, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.147s\n\nOK\n'}, 'error': ''}. |
| A9c-CONCURRENT-PROBES | Two probes run at the same time: distinct temp sitecustomize paths and counts | p1=CLOSED, p2=CLOSED; temp site paths=['/tmp/naroth-count-kv9tdo5u/site/sitecustomize.py', '/tmp/naroth-count-e22p1e4v/site/sitecustomize.py']; all seen=['/usr/lib/python3.12/sitecustomize.py', '/tmp/naroth-count-kv9tdo5u/site/sitecustomize.py', '/usr/lib/python3.12/sitecustomize.py', '/tmp/naroth-count-e22p1e4v/site/sitecustomize.py'] | **PASS** | p1={'after': [False, 'add_numbers is called at tests/test_naroth_cli.py:12 in tests.test_naroth_cli.T.test_x and the test passes with 1 counted call'], 'site_paths': ['/usr/lib/python3.12/sitecustomize.py', '/tmp/naroth-count-kv9tdo5u/site/sitecustomize.py']}; p2={'after': [False, 'add_numbers is called at tests/test_naroth_cli.py:12 in tests.test_naroth_cli.T.test_x and the test passes with 1 counted call'], 'site_paths': ['/usr/lib/python3.12/sitecustomize.py', '/tmp/naroth-count-e22p1e4v/site/sitecustomize.py']}. |
| A10-FAST-CALLS | 500 fast calls in a tight loop: every call is in the counter (no lost flush) | CLOSED count=500 (expected 500) | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[False, 'add_numbers is called at tests/test_naroth_cli.py:7 in tests.test_naroth_cli.T.test_x and the test passes with 500 counted calls']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 500, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.003s\n\nOK\n'}, 'error': ''}. |
| A11a-SITECUSTOMIZE-LIFECYCLE | Temporary sitecustomize.py exists during the run and its temp dir is removed after | CLOSED; temp seen=/tmp/naroth-count-15th8hnt/site/sitecustomize.py; exists_during=True; removed_after=True; temp_dirs_left=[] | **PASS** | before=[True, 'own test file does not name add_numbers in a test call']; after=[False, 'add_numbers is called at tests/test_naroth_cli.py:5 in tests.test_naroth_cli.T.test_x and the test passes with 1 counted call']; raw_count={'data': {'ok': True, 'ran': 1, 'count': 1, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.053s\n\nOK\n'}, 'error': ''}; seen_lines=['/usr/lib/python3.12/sitecustomize.py', 'True', '5', '/tmp/naroth-count-15th8hnt/site/sitecustomize.py', 'True', '5', '/tmp/naroth-count-2dc0evqq/site/sitecustomize.py', 'True', '5']; site_path_exists_after=False; tmp naroth-count-* leftovers=[]. |
| A11b-SITECUSTOMIZE-EXISTING-ON-PATH | Existing repo-root sitecustomize.py: inherited env keeps the temp one first on PYTHONPATH | CLOSED count=1; plain child site=/tmp/naroth-r91-attack-55rz6lv3/a11b-shadow/naroth/sitecustomize.py; count child site=/tmp/naroth-count-epy9wiof/site/sitecustomize.py | **PASS** | after=[False, 'add_numbers is called at tests/test_naroth_cli.py:5 in tests.test_naroth_cli.T.test_x and the test passes with 1 counted call']; count=({'ok': True, 'ran': 1, 'count': 1, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.055s\n\nOK\n'}, ''); seen_lines=['/tmp/naroth-r91-attack-55rz6lv3/a11b-shadow/naroth/sitecustomize.py', '5', '/tmp/naroth-count-epy9wiof/site/sitecustomize.py', '5', '/tmp/naroth-count-iyle_k54/site/sitecustomize.py', '5']; marker=True. |
| A11c-SITECUSTOMIZE-SHADOWED-BY-OVERRIDE | Existing sitecustomize.py shadows the temp one when the test replaces PYTHONPATH | OPEN count=0 (false open, safe); repo marker=True | **PASS** | after=[True, 'add_numbers is called at tests/test_naroth_cli.py:5 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers']; count=({'ok': True, 'ran': 1, 'count': 0, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.021s\n\nOK\n'}, ''); marker=True. |

## Round 89, 90 and 91 defect probes and Round 91 claim checks

- Script: `round91_checks.py`; evidence: `round91_checks.json`.
- Overall: **PASS**

| ID | Check | Result | Evidence |
|---|---|---|---|
| R89-AFTER-RETURN | Calls after return / return None stay open | **PASS** | after_return=[True, 'own test file does not name add_numbers in a test call'] [static parser excluded the site]; after_return_none=[True, 'own test file does not name add_numbers in a test call'] [static parser excluded the site]; direct call still fails. |
| R89-AFTER-RAISE | Call after raise in try/except stays open | **PASS** | after_raise_in_try=[True, 'own test file does not name add_numbers in a test call'] [static parser excluded the site]; direct call still fails. |
| R89-AFTER-BREAK | Call after break in a loop that runs stays open | **PASS** | after_break_for_range3=[True, 'own test file does not name add_numbers in a test call'] [static parser excluded the site]; after_break_while_true=[True, 'own test file does not name add_numbers in a test call'] [static parser excluded the site]; direct call still fails. |
| R90-AFTER-CONTINUE | Call after continue stays open | **PASS** | after_continue_for_range1=[True, 'own test file does not name add_numbers in a test call'] [static parser excluded the site]; direct call still fails. |
| R89-SHORT-AND | False and add_numbers(...) call stays open | **PASS** | short_and=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers'] [call count 0: wrapper saw no call]; direct call still fails. |
| R89-SHORT-OR | True or add_numbers(...) call stays open | **PASS** | short_or=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers'] [call count 0: wrapper saw no call]; direct call still fails. |
| R90-TERNARY | Unpicked ternary call stays open | **PASS** | ternary_unpicked=[True, 'add_numbers is called at tests/test_naroth_cli.py:7 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers'] [call count 0: wrapper saw no call]; direct call still fails. |
| R90-COMPREHENSION | Zero-iteration comprehension call stays open | **PASS** | comprehension_zero=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers'] [call count 0: wrapper saw no call]; direct call still fails. |
| R90-SAME-LINE-DEAD-LIVE | Dead call and live call on one line stay open | **PASS** | same_line_dead_call_live_other=[True, 'add_numbers is called at tests/test_naroth_cli.py:7 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers'] [call count 0: wrapper saw no call]; direct call still fails. |
| R90-SHORT-AND-SEMICOLON | Semicolon dead short-circuit call stays open | **PASS** | short_and_semicolon=[True, 'add_numbers is called at tests/test_naroth_cli.py:7 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers'] [call count 0: wrapper saw no call]; direct call still fails. |
| R89-TOP-LEVEL-REASSIGN | Top-level reassignment of imported module name stays open | **PASS** | top_level_reassignment=[True, 'own test file does not name add_numbers in a test call'] [static parser excluded the site]; direct call still fails. |
| R89-SELF-MODULE-SHADOW | Local name shadowing self.<module> stays open | **PASS** | self_mod_from_local_shadow=[True, 'own test file does not name add_numbers in a test call'] [static parser excluded the site]; self_samplemod_from_local_shadow=[True, 'own test file does not name add_numbers in a test call'] [static parser excluded the site]; direct call still fails. |
| R89-COMPARE-DEAD | Dead comparison branches if 1 == 2 and if 1 > 2 stay open | **PASS** | if_one_eq_two=[True, 'own test file does not name add_numbers in a test call'] [static parser excluded the site]; if_one_gt_two=[True, 'own test file does not name add_numbers in a test call'] [static parser excluded the site]; direct call still fails. |
| R89-OTHER-DEAD | range(0) and if __name__ == '__never__' stay open | **PASS** | for_range_zero=[True, 'add_numbers is called at tests/test_naroth_cli.py:7 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers'] [call count 0: wrapper saw no call]; if_name_never=[True, 'add_numbers is called at tests/test_naroth_cli.py:7 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers'] [call count 0: wrapper saw no call]; direct call still fails. |
| R91-NEW-SHAPES-OPEN | Round 91 candidate shapes (uncalled nested def/lambda, other receiver, string-only, reference-only) stay open | **PASS** | uncalled_nested_def=[True, 'add_numbers is called at tests/test_naroth_cli.py:7 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers'] [call count 0: wrapper saw no call]; same_named_method_other_receiver=[True, 'own test file does not name add_numbers in a test call'] [static parser excluded the site]; uncalled_lambda=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers'] [call count 0: wrapper saw no call]; string_literal_only=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers'] [call count 0: wrapper saw no call]; dead_live_ref_only=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to add_numbers'] [call count 0: wrapper saw no call] |
| R91-REAL-CLOSE | A real call in a passing test closes with the wrapper and the count is 1 | **PASS** | probe before=[True, 'own test file does not name add_numbers in a test call']; after=[False, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x and the test passes with 1 counted call']; counted={'ok': True, 'ran': 1, 'count': 1, 'error': '', 'output': '----------------------------------------------------------------------\nRan 1 test in 0.000s\n\nOK\n'}; count_error=''. |
| R91-COUNT-FAIL-OPEN | When the count subprocess cannot run, the gap stays open | **PASS** | probe before=[True, 'own test file does not name add_numbers in a test call']; after with count=None=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x and the test passes but the call-count check did not confirm the call: no subprocess']. |
| R91-FAIL-NO-COUNT | A failing test keeps the gap open and does not reach the count step | **PASS** | probe after=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x but the test did not pass: ERROR: test_x (tests.test_naroth_cli.T.test_x)']; count function called=False. |
| R91-BUILTIN-OPEN | A C built-in target cannot be wrapped and the gap stays open | **PASS** | probe after=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper could not replace the target: target add_numbers is not a Python function (built-in or C function); cannot replace it']. |
| R91-MISSING-OPEN | A missing module keeps the gap open (static module list loses it) | **PASS** | probe after=[True, 'own test file does not name add_numbers in a test call']. |
| R91-IMPORT-ERROR-OPEN | An import error keeps the gap open | **PASS** | probe after=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x but the test did not pass: Traceback (most recent call last): File "<frozen runpy>", line 198, in _run_module_as_main File "<frozen runpy>", line 88, in _run_code File "/usr/lib/python...']. |
| R91-WRAPPER-VISIBLE-OPEN | A test that fails only when the wrapper is present keeps the gap open | **PASS** | probe after=[True, 'add_numbers is called at tests/test_naroth_cli.py:6 in tests.test_naroth_cli.T.test_x but the test did not pass with the call-count wrapper: FAIL: test_x (tests.test_naroth_cli.T.test_x)']. |
| R91-TWO-FUNCTIONS-SAME-LINE | Two functions on one line are counted separately: dead first stays open, live second closes | **PASS** | first=[True, 'first is called at tests/test_naroth_cli.py:7 in tests.test_naroth_cli.T.test_x and the test passes but the call-count wrapper saw no call to first']; second=[False, 'second is called at tests/test_naroth_cli.py:7 in tests.test_naroth_cli.T.test_x and the test passes with 1 counted call']. |
| C-FILES | Changed files match the seven claimed files | **PASS** | diff 5bdd28a..b1ff901 name-status=['M\tcollaboration/laptop-coding-cli.md', 'M\tnaroth/naroth_cli/gap_discovery.py', 'M\tnaroth/tests/cli_gap_discovery_round88_tests.py', 'M\tnaroth/tests/cli_gap_discovery_round89_tests.py', 'M\tnaroth/tests/cli_gap_discovery_round90_tests.py', 'A\tnaroth/tests/cli_gap_discovery_round91_tests.py', 'M\tnaroth/tests/test_naroth_cli.py']. |
| C-SIZE-READ-CAP | test_naroth_cli.py stays under the 1 MiB cap; no method is missing or altered | **PASS** | R90 size=1048547 B; R91 size=1048547 B; cap=1048576 B (margin=29 B); AST functions R90=526, R91=526, missing=[], altered=[]; test_file_exists=True, test_lines=21326, test_parse_error=False. |
| C-COUNTS-LOADER | Loader count 536 is real; all 12 R91Mixin tests load; only the renamed R90 test id is replaced | **PASS** | R90 loader=524; R91 loader=536; EXPECTED_CLI_TEST_COUNT=536; R91Mixin defs=12; R91Mixin tests loaded=12; R90Mixin bases=['R91Mixin']; added ids=13 (12 new R91 ids + renamed R90 id); removed ids=['tests.test_naroth_cli.NarothCliTests.test_round90_trace_failure_keeps_gap_open']; rename old->new=tests.test_naroth_cli.NarothCliTests.test_round90_trace_failure_keeps_gap_open -> tests.test_naroth_cli.NarothCliTests.test_round90_count_failure_keeps_gap_open; loader errors R90='', R91=''. |
| C-OLD-TEST-CHANGES | Round 88/89/90 test-body changes only update expected detail messages and the count mock; gap open/close asserts kept | **PASS** | R88 changed lines=3 (two detail assertIns replaced by one count-message assertIn; same test methods=True); R89 changed lines=6 (helper adds expected_detail with old default; nested-def expects count message; same test methods=True); R90 changed lines=13 (R91Mixin import/base, detail messages, test rename, count mock; open/close asserts context unchanged=True); changed lines R90=['+from tests.cli_gap_discovery_round91_tests import R91Mixin', '-class R90Mixin:', '+class R90Mixin(R91Mixin):', '-        self.assertIn("runtime trace did not execute", detail)', '+        self.assertIn("call-count wrapper saw no call", detail)', '-    def test_round90_trace_failure_keeps_gap_open(self):', '-        base = self._r90_write_fixture("r90-trace-fail", _WORKING_MODULE, _PLACEHOLDER)', '+    def test_round90_count_failure_keeps_gap_open(self):', '+        base = self._r90_write_fixture("r90-count-fail", _WORKING_MODULE, _PLACEHOLDER)', '-            gap_discovery, "_run_unittest_trace", return_value=(None, "no subprocess"),', '+            gap_discovery, "_run_unittest_count", return_value=(None, "no subprocess"),', '-        self.assertIn("runtime trace did not confirm", detail)', '+        self.assertIn("call-count check did not confirm", detail)']. |
| C-CAPPED-FILE-DIFF | test_naroth_cli.py diff is only EXPECTED_CLI_TEST_COUNT 524 -> 536 | **PASS** | changed diff lines=['-EXPECTED_CLI_TEST_COUNT = 524', '+EXPECTED_CLI_TEST_COUNT = 536']; test_naroth_cli.py diff: diff --git a/naroth/tests/test_naroth_cli.py b/naroth/tests/test_naroth_cli.py index 5b8d4292..d9b7d7cf 100644 --- a/naroth/tests/test_naroth_cli.py +++ b/naroth/tests/test_naroth_cli.py @@ -40,7 +40,7 @@ from tests.cli_memory_fixtures import (      CliMemoryFixturesMixin, DEFAULT_CONFIG, MISSING_IMAGE, NAROTH_DIR, TOY_TEST,  )   -EXPECTED_CLI_TEST_COUNT = 524 +EXPECTED_CLI_TEST_COUNT = 536  _DOC_LOADER_POINTER = "(test count: see the loader)"  _DOC_TEST_COUNT_POINTER = re.compile(      r"\(\s*test\s+count\s*:[^)\n]*\)\|\btest\s+count\s*:[^)\n]*", re.I,  |
| C-GATE | Gate OVERALL PASS with 536 tests and limit 1800 s | **PASS** | gate_r91.json present=True; full-cli line='PASS full-cli-tests: 536 tests in 721.058s; limit 1800s'; suite_seconds=721.058; overall='PASS'; exit=0; wall_seconds=1992. |

## Verdict

**TERMINAL VERDICT: SHIP IT** — 18/18 rows pass, all base reflow-mode checks pass (reflow 1 matches round 85 bytes, reflow 0 clears only stored prompt rows and preserves content above the prompt), and all four re-run coverage cases ran and pass.

**OVERALL ROUND 91 VERDICT: SHIP IT** — the call-count method holds and no false close appeared in the bounded attacks; see the call-count attack and Round 91 check sections.

## What was done and what is needed

- Done: ran the full gate at `b1ff9011f317d91e71be107f2953cca82fcbea9d`, ran the 18-row checker and both reflow modes, re-ran the `f40148b` non-reflow defect cases with reflow off, re-ran long wrapping, rapid/repeated resizes, task resize, and panel-output resize, re-ran every Round 89/90/91 defect probe, attacked the new call-count method, checked the Round 91 honesty and 1 MiB/loader claims, and checked the temporary `sitecustomize.py` file.
- Needed from you: review the verdict and evidence; push/merge/deploy was not done, so tell me whether to push this branch or open another round.
