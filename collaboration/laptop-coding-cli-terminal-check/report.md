# Terminal check at `0bbd167`

- Baseline commit: `0bbd16756151e0e8a26872be2de8c38ca282cef4`
- Rows: 18 total, **14 pass**, **4 fail**.
- Every row is checked automatically from saved capture bytes. Captures are in `captures/`.
- Re-run: `python3 collaboration/laptop-coding-cli-terminal-check/run_checks.py --commit 0bbd16756151e0e8a26872be2de8c38ca282cef4`
- Prompt widths 120 and 200 share row 1.4 to keep the required total of 18 rows; all five widths are checked.
- On boxed reply rows, trailing spaces are the run of 0x20 bytes between the last text byte and the closing border; literal end-of-line trailing spaces are also checked (max 0).
- For /help indent, a wrapped description must keep at least the 2-space indent of its command entry; a flush-left continuation fails.
- MAX history means scrollback plus final screen rows from the PTY screen emulator; a static banner is measured as one frame, and animated frames are measured from the raw animation bytes.

## Results

| Row | Test | Width | Check | Result | Evidence |
|---|---|---|---|---|---|
| 1.1 | Prompt width 20 | 20 | no rendered row wider than terminal; no word, command, or path split | **FAIL** | row 24 > 20 (bytes=26); split better; boundary make it be\|tter |
| 1.2 | Prompt width 40 | 40 | no rendered row wider than terminal; no word, command, or path split | **FAIL** | row 48 > 40 (bytes=54); split it; boundary t > make i\|t better |
| 1.3 | Prompt width 80 | 80 | no rendered row wider than terminal; no word, command, or path split | **FAIL** | row 81 > 80 (bytes=85); split better; boundary e it bette\|r |
| 1.4 | Prompt width 120 + 200 | 120,200 | no rendered row wider than terminal; no word, command, or path split | **PASS** | 120: prompt rows max 95 <= 120; max logical row 120 <= 120; screen max 120 <= 120; prompt lines 2/2; no split token; 200: prompt rows max 95 <= 200; max logical row 200 <= 200; screen max 200 <= 200; prompt lines 2/2; no split token |
| 2.1 | Spinner + other output on one row (task80) | 80 | no spinner text and other output on one row | **PASS** | no spinner text and other output on one row: PASS |
| 2.2 | Spinner fragment in scrollback (task80) | 80 | no spinner fragment in scrollback | **PASS** | no spinner fragment in scrollback: PASS |
| 2.3 | Long task at 80: no glue and no scrollback fragment (long200-80) | 80 | no spinner text and other output on one row; no spinner fragment in scrollback | **FAIL** | glue PASS: no spinner text with other output on one row; scrollback FAIL (6 rows in 93-line scrollback): naroth: running task at level Smart in …/runs/long200-80/repo \| naroth: thinking at level Smart \| naroth: reading repository at level Smart \| naroth: running tests at level Smart \| naroth: editing files at level Smart \| naroth: running tests at level Smart; raw: de simple and super safe.^M\nnaroth: running task at level Smart in M-bM-^@M-&/runs/long200-80/repo^M\nnaroth: thinking at level Smart^M\nnaroth: reading repositor |
| 3.1 | MAX startup 40x24 | 40x24 | one banner header in history; every drawn frame fits the screen | **PASS** | headers=1; static frames 19 rows x 40 cols in 24x40; cursor-up none; all fit |
| 3.2 | MAX startup 80x24 | 80x24 | one banner header in history; every drawn frame fits the screen | **PASS** | headers=1; static frames 18 rows x 80 cols in 24x80; cursor-up none; all fit |
| 3.3 | MAX startup 120x40 | 120x40 | one banner header in history; every drawn frame fits the screen | **PASS** | headers=1; static frames 18 rows x 120 cols in 40x120; cursor-up none; all fit |
| 4.1 | Pipe chat (no TTY) | pipe | every prompt line ends with newline; 0 escape bytes in stdout and stderr | **PASS** | stdout ESC=0, stderr ESC=0; prompts=2; all prompt bytes followed by 0x0a; exit=0 |
| 4.2 | Pipe one-shot (no TTY) | pipe | every prompt line ends with newline; 0 escape bytes in stdout and stderr | **PASS** | stdout ESC=0, stderr ESC=0; prompts=0 (no prompt lines); exit=0 |
| 5.1 | /help commands and description indent | 40 | every command present and readable; descriptions keep indent | **PASS** | 17/17 commands present; / alias present; wrapped descriptions keep indent |
| 5.2 | Typed /help appears whole | 40 | typed command appears whole on one rendered row | **PASS** | typed /help is whole on one rendered row; line=37 cols <= 40 |
| 6.1 | 200-column reply trailing spaces | 200 | no run of more than 4 trailing spaces on any reply line | **PASS** | reply panel rows=1; max spaces before closing border=1 <= 4 |
| 7.1 | › result line at 80 | 80 | no line clipped by the app; no single-letter wrap | **PASS** | width=73 cols <= 80; no app ellipsis; last wrapped row=73 chars |
| 7.2 | › scan line at 80 | 80 | no line clipped by the app; no single-letter wrap | **PASS** | width=35 cols <= 80; no app ellipsis; last wrapped row=35 chars |
| 8.1 | Resize 80 -> 40 -> 120 mid-chat | 80->40->120 | exit 0; prompt redrawn; no panic text | **PASS** | exit=0; 2 resizes; prompt redrawn in each chunk ([83, 35] bytes); no panic text |

## Failing rows: exact bytes

### Row 1.1: Prompt width 20 (20)

Check: no rendered row wider than terminal; no word, command, or path split

Evidence: row 24 > 20 (bytes=26); split better; boundary make it be|tter

Expected: one rendered prompt row <= 20 cols; no input word, command, or path split.

Widest logical row (`cat -v`, stripped of ANSI):

```catv
M-bM-^@M-: Smart > make it better
```

Exact rendered rows on a 20-column terminal:

```text
cols   1-20  (width  20): '› Smart > make it be'
cols  21-24  (width   4): 'tter'
```

Column where it breaks:

```text
context at column 20: make it be|tter
token 'better' crosses column 20: 'be' | 'tter'
```

### Row 1.2: Prompt width 40 (40)

Check: no rendered row wider than terminal; no word, command, or path split

Evidence: row 48 > 40 (bytes=54); split it; boundary t > make i|t better

Expected: one rendered prompt row <= 40 cols; no input word, command, or path split.

Widest logical row (`cat -v`, stripped of ANSI):

```catv
M-bM-^@M-: repo M-bM-^@M-&/widths-40/repo M-bM-^TM-^B Smart > make it better
```

Exact rendered rows on a 40-column terminal:

```text
cols   1-40  (width  40): '› repo …/widths-40/repo │ Smart > make i'
cols  41-48  (width   8): 't better'
```

Column where it breaks:

```text
context at column 40: t > make i|t better
token 'it' crosses column 40: 'i' | 't'
```

### Row 1.3: Prompt width 80 (80)

Check: no rendered row wider than terminal; no word, command, or path split

Evidence: row 81 > 80 (bytes=85); split better; boundary e it bette|r

Expected: one rendered prompt row <= 80 cols; no input word, command, or path split.

Widest logical row (`cat -v`, stripped of ANSI):

```catv
M-bM-^@M-: repo /tmp/naroth-term-r82-24405f95/runs/widths-80/repo M-bM-^TM-^B Smart > make it better
```

Exact rendered rows on a 80-column terminal:

```text
cols   1-80  (width  80): '› repo /tmp/naroth-term-r82-24405f95/runs/widths-80/repo │ Smart > make it bette'
cols  81-81  (width   1): 'r'
```

Column where it breaks:

```text
context at column 80: e it bette|r
token 'better' crosses column 80: 'bette' | 'r'
```

### Row 2.3: Long task at 80: no glue and no scrollback fragment (long200-80) (80)

Check: no spinner text and other output on one row; no spinner fragment in scrollback

Evidence: glue PASS: no spinner text with other output on one row; scrollback FAIL (6 rows in 93-line scrollback): naroth: running task at level Smart in …/runs/long200-80/repo | naroth: thinking at level Smart | naroth: reading repository at level Smart | naroth: running tests at level Smart | naroth: editing files at level Smart | naroth: running tests at level Smart; raw: de simple and super safe.^M\nnaroth: running task at level Smart in M-bM-^@M-&/runs/long200-80/repo^M\nnaroth: thinking at level Smart^M\nnaroth: reading repositor

Expected: no spinner text with other output on one row; no spinner label rows left in scrollback.

Rows with spinner text + other output: 0

Rows in scrollback with spinner label text: 6 of 93 scrollback rows (117 total history+screen rows):

```text
line 26 (width 61): 'naroth: running task at level Smart in …/runs/long200-80/repo'
line 27 (width 31): 'naroth: thinking at level Smart'
line 28 (width 41): 'naroth: reading repository at level Smart'
line 34 (width 36): 'naroth: running tests at level Smart'
line 35 (width 36): 'naroth: editing files at level Smart'
line 36 (width 36): 'naroth: running tests at level Smart'
```

Column where it breaks: no column overflow; the failure is spinner label rows left in scrollback (screen rows listed above).

## Failing rows summary

- **1.1** Prompt width 20 (20): row 24 > 20 (bytes=26); split better; boundary make it be|tter
- **1.2** Prompt width 40 (40): row 48 > 40 (bytes=54); split it; boundary t > make i|t better
- **1.3** Prompt width 80 (80): row 81 > 80 (bytes=85); split better; boundary e it bette|r
- **2.3** Long task at 80: no glue and no scrollback fragment (long200-80) (80): glue PASS: no spinner text with other output on one row; scrollback FAIL (6 rows in 93-line scrollback): naroth: running task at level Smart in …/runs/long200-80/repo | naroth: thinking at level Smart | naroth: reading repository at level Smart | naroth: running tests at level Smart | naroth: editing files at level Smart | naroth: running tests at level Smart; raw: de simple and super safe.^M\nnaroth: running task at level Smart in M-bM-^@M-&/runs/long200-80/repo^M\nnaroth: thinking at level Smart^M\nnaroth: reading repositor
