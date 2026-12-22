# Terminal check at `976662d`

- Baseline commit: `976662d7d301cea4818884f101e26a69d30435a9`
- Rows: 18 total, **16 pass**, **2 fail**.
- Every row is checked automatically from saved capture bytes. Captures are in `captures/`.
- Re-run: `python3 collaboration/laptop-coding-cli-terminal-check/run_checks.py --commit 976662d7d301cea4818884f101e26a69d30435a9`
- Prompt widths 120 and 200 share row 1.4 to keep the required total of 18 rows; all five widths are checked.
- Round 83 wraps typed TTY input on word boundaries; rows 1.1-1.3 test rendered rows, and two-space continuation rows are recognized from the final screen. Pass rules are unchanged.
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
| 2.3 | Long task at 80: no glue and no scrollback fragment (long200-80) | 80 | no spinner text and other output on one row; no spinner fragment in scrollback | **FAIL** | glue PASS: no spinner text with other output on one row; scrollback FAIL (6 rows in 93-line scrollback): naroth: running task at level Smart in …/runs/long200-80/repo \| naroth: thinking at level Smart \| naroth: reading repository at level Smart \| naroth: running tests at level Smart \| naroth: editing files at level Smart \| naroth: running tests at level Smart; raw: mple and^M^M\n  super safe.^M^M\nnaroth: running task at level Smart in M-bM-^@M-&/runs/long200-80/repo^M\nnaroth: thinking at level Smart^M\nnaroth: reading repositor |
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
| 8.1 | Resize 80 -> 40 -> 120 mid-chat | 80->40->120 | exit 0; prompt redrawn; no panic text | **FAIL** | exit=0; prompt_redrawn=False; redraws=[{'cols': 40, 'chunk_bytes': 0, 'prompt_marker': False, 'erase_code': False, 'catv': ''}, {'cols': 120, 'chunk_bytes': 0, 'prompt_marker': False, 'erase_code': False, 'catv': ''}]; panic_hits=[] |

## CLI claims

| Claim | Result | Evidence |
|---|---|---|
| 1 | **PASS** | rows: ['› Smart > make it', '  better'], widths: [17, 8] (limit 20), continuation indent: [2], no split word |
| 2 | **PASS** | rows: ['› repo …/repo │ Smart > make it better'], widths: [38] (limit 40), rows=1, no split word |
| 3 | **PASS** | rows: ['› repo …/repo │ OMNIVARETH [Smart] > make it better'], widths: [51] (limit 80), rows=1, no split word |
| 4 | **PASS** | 20: prompt '› Smart > ' (no repo); 40: '› repo …/repo │ Smart > ' (full 49-char path shown as '…/repo'); 80: '› repo …/repo │ OMNIVARETH [Smart] > '; 120: '› repo /tmp/naroth-term-r83-24405f95/runs/widths-120/repo │ OMNIVARETH [Smart] > ' |
| 5 | **PASS** | typed wrap rows ['› Smart > make it', '  better'] (2-space indent); Tab '/he' -> '› Smart > /help'; Up -> '› Smart > /help'; Up -> ['› Smart > make it', '  better']; Down -> '› Smart > /help'; Down -> '› Smart >'; help panel opened=True; exit=0 |
| 6 | **PASS** | 6/6 task status lines clean at 80 cols (widths [61, 31, 41, 36, 36, 36]; col 0; newline; no ANSI; 0 Smart spinner frame glyphs +/-120 bytes); all 8/8 plain 'naroth:' lines start at column 0 and end with newline |

- **Claim 1** (PASS): At 20 columns, prompt plus typed 'make it better' renders as '› Smart > make it' then '  better', with no split word. -> rows: ['› Smart > make it', '  better'], widths: [17, 8] (limit 20), continuation indent: [2], no split word
- **Claim 2** (PASS): At 40 columns, '› repo …/repo │ Smart > make it better' is on one row, with no split word. -> rows: ['› repo …/repo │ Smart > make it better'], widths: [38] (limit 40), rows=1, no split word
- **Claim 3** (PASS): At 80 columns, '› repo …/repo │ OMNIVARETH [Smart] > make it better' is on one row, with no split word. -> rows: ['› repo …/repo │ OMNIVARETH [Smart] > make it better'], widths: [51] (limit 80), rows=1, no split word
- **Claim 4** (PASS): Long repo paths shorten in the prompt at narrow widths. -> 20: prompt '› Smart > ' (no repo); 40: '› repo …/repo │ Smart > ' (full 49-char path shown as '…/repo'); 80: '› repo …/repo │ OMNIVARETH [Smart] > '; 120: '› repo /tmp/naroth-term-r83-24405f95/runs/widths-120/repo │ OMNIVARETH [Smart] > '
- **Claim 5** (PASS): Real-TTY input wraps on word boundaries with a two-space continuation indent, and Up/Down history and Tab completion still work after wrapping. -> typed wrap rows ['› Smart > make it', '  better'] (2-space indent); Tab '/he' -> '› Smart > /help'; Up -> '› Smart > /help'; Up -> ['› Smart > make it', '  better']; Down -> '› Smart > /help'; Down -> '› Smart >'; help panel opened=True; exit=0
- **Claim 6** (PASS): In the 80-column long task, each plain 'naroth: ...' status line starts at column 0, ends with a newline, and has no partial spinner frame before it or fragment after it. -> 6/6 task status lines clean at 80 cols (widths [61, 31, 41, 36, 36, 36]; col 0; newline; no ANSI; 0 Smart spinner frame glyphs +/-120 bytes); all 8/8 plain 'naroth:' lines start at column 0 and end with newline

## Failing rows: exact bytes

### Row 2.3: Long task at 80: no glue and no scrollback fragment (long200-80) (80)

Check: no spinner text and other output on one row; no spinner fragment in scrollback

Evidence: glue PASS: no spinner text with other output on one row; scrollback FAIL (6 rows in 93-line scrollback): naroth: running task at level Smart in …/runs/long200-80/repo | naroth: thinking at level Smart | naroth: reading repository at level Smart | naroth: running tests at level Smart | naroth: editing files at level Smart | naroth: running tests at level Smart; raw: mple and^M^M\n  super safe.^M^M\nnaroth: running task at level Smart in M-bM-^@M-&/runs/long200-80/repo^M\nnaroth: thinking at level Smart^M\nnaroth: reading repositor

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

Column where it breaks: no column overflow; the failure is spinner label rows left in scrollback (scrollback rows listed above).

### Row 8.1: Resize 80 -> 40 -> 120 mid-chat (80->40->120)

Check: exit 0; prompt redrawn; no panic text

Evidence: exit=0; prompt_redrawn=False; redraws=[{'cols': 40, 'chunk_bytes': 0, 'prompt_marker': False, 'erase_code': False, 'catv': ''}, {'cols': 120, 'chunk_bytes': 0, 'prompt_marker': False, 'erase_code': False, 'catv': ''}]; panic_hits=[]

Expected: exit 0; prompt redrawn after each resize; no panic text.

```text
resize to 40 cols: 0 bytes, prompt_marker=False, cat -v=
resize to 120 cols: 0 bytes, prompt_marker=False, cat -v=
exit=0; panic_hits=[]
```

## Failing rows summary

- **2.3** Long task at 80: no glue and no scrollback fragment (long200-80) (80): glue PASS: no spinner text with other output on one row; scrollback FAIL (6 rows in 93-line scrollback): naroth: running task at level Smart in …/runs/long200-80/repo | naroth: thinking at level Smart | naroth: reading repository at level Smart | naroth: running tests at level Smart | naroth: editing files at level Smart | naroth: running tests at level Smart; raw: mple and^M^M\n  super safe.^M^M\nnaroth: running task at level Smart in M-bM-^@M-&/runs/long200-80/repo^M\nnaroth: thinking at level Smart^M\nnaroth: reading repositor
- **8.1** Resize 80 -> 40 -> 120 mid-chat (80->40->120): exit=0; prompt_redrawn=False; redraws=[{'cols': 40, 'chunk_bytes': 0, 'prompt_marker': False, 'erase_code': False, 'catv': ''}, {'cols': 120, 'chunk_bytes': 0, 'prompt_marker': False, 'erase_code': False, 'catv': ''}]; panic_hits=[]
