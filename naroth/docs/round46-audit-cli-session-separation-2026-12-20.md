# Round 46 audit — laptop CLI session separation at `91ff5cb`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. No target branch was edited, merged, or pushed. Holdout `audit_holdouts/laptop_cli_round46_session_separation_holdout.py` and baseline probe `audit_holdouts/laptop_cli_round46_baseline_probe.py` were written and compiled before the target checkout was opened. Each case ran the real CLI with a fresh temporary HOME and read files after exit. Only synthetic values were used; every token quote below is redacted to its first six characters.

## Target

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Tip | `91ff5cb94a0cfa77068e22029413c0f2dc6b697a` (`Isolate chat sessions and correct Batch 34 redaction notes`) |
| Parent | `90e06ddebf8b6858b9d87a8c0b8f9ec22674393f` |
| Diff | 3 files, +240/-43: `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/chat.py`, `naroth/tests/test_naroth_cli.py`; `git diff --check` clean |

The code change removes the `load_user_session(self.home)` block from `ChatSession` initialization, so the shared `~/.naroth/session.json` transcript is no longer loaded into each new chat session. The commit also rewrites the Batch 34 sentence in `collaboration/laptop-coding-cli.md` line 593 to say credential shapes including private-key blocks are replaced with `[redacted]` before saving and old files are scrubbed in place with backups.

## Holdout scores

- **Tip `91ff5cb`: 4/5 PASS**, exit 1.
- **Parent `90e06dd`: 1/5 PASS**, exit 1. The parent passes only `S4_fresh_home_empty`; every case that observes cross-session contamination fails.

| Case | Parent `90e06dd` | Tip `91ff5cb` |
| --- | --- | --- |
| `S1_session2_isolated` | FAIL — session 2 `/status` showed accumulated history from the shared transcript | PASS — session 2 has 1 turn with only its own prompt; session 1 unchanged; output, transcript, resume show no session 1 marker |
| `S2_continue_n_and_last` | FAIL — `--continue` and `--continue n` showed accumulated history | PASS — `--continue` lands on session 3 (Super), `--continue 1/2/3` restores own Smart/Ultra/Super level, repo and 1 turn with no other session marker |
| `S3_legacy_session_import_once` | FAIL — second start attached legacy prompt plus second prompt to session 2 (`['legacy import prompt omega', 'second start prompt delta']`) | FAIL — session 1 history is `[]`; the literal legacy `~/.naroth/session.json` is not imported into session 1 |
| `S4_fresh_home_empty` | PASS | PASS — `/status` history 0 turns, `/sessions` empty, no error |
| `S5_sessions_list_remove_cap_index` | FAIL — reused session 21 had wrong prompt history from shared transcript | PASS — 20-session cap, refusal naming a free number, in-use remove refusal, remove 1 (count 19, last 20), slot reuse as session 21, index `{version:1,count:20,last:20}` ≤4096 bytes mode `0600`, sessions ≤16 KiB mode `0600`, list 20..11 |

### Failed case on the tip: `S3_legacy_session_import_once`

With `~/.naroth/session.json` containing one legacy chat turn (`legacy import prompt omega` / `legacy import reply omega`, a valid old shared transcript document), the first start on the tip:

- creates session 1 with `history: []` and shows `history: 0 turn(s)`;
- leaves `~/.naroth/session.json` byte-for-byte unchanged and creates no backup;
- does not create or import `~/Naroth/.naroth-session.json`.

The tip fixes the contamination by ignoring the shared old transcript in all sessions, but it does not import that transcript into session 1 once as required. Its own added test `test_chat_sessions_legacy_import_lands_only_in_session_one` passes for a different path, `~/Naroth/.naroth-session.json` (the Batch 33 single-file resume format), not the requested `~/.naroth/session.json`. The four focused tests added in `91ff5cb` pass: `Ran 4 tests in 0.233s`, `OK`, exit 0.

## Baseline for the next fix on `91ff5cb`

All three open issues remain open. Paths below are relative to the temporary HOME used by the probe; offsets are exact byte offsets from the start of each file. Synthetic token prefixes are `ghp_A1` and `ghp_C1`.

### (a) Three-line PEM block leaves body and END on disk — OPEN

Three separate prompt lines (`key start -----BEGIN PRIVATE KEY-----`, the synthetic body line, `-----END PRIVATE KEY----- key end`) leave the body and END marker raw in both saved files:

| File | Size | Mode | Body offset | END offset |
| --- | --- | --- | --- | --- |
| `home/Naroth/sessions/session-1.json` | 788 | `0600` | 205 | 415 |
| `home/.naroth/session.json` | 827 | `0600` | 550 | 780 |

The body is the synthetic `MIIHOLDOUTfakeKEYmaterial` + zeros string; the END marker is `-----END PRIVATE KEY-----`. The target still lacks state across separate prompt lines.

### (b) `goal:` box prints a raw token — OPEN

Task-routed prompt `Please fix add in calc.py. Use token ghp_A1[redacted] for the request.` reaches the terminal with the raw token. Exact screen text, redacted:

```text
goal: Please fix add in calc.py. Use token ghp_A1[redacted] for the request.
```

Exact location: line 32 of combined stdout+stderr, token offset 21535. The raw token reached the screen (`token_reached_screen=true`); saved files contained no raw token (`files_with_token=[]`), exit 0.

### (c) `.bak` files hold the raw old file — OPEN

Both backups are exact copies of the original old files, mode `0600`, with the raw synthetic `ghp_C1` token; the cleaned primary file no longer contains the token.

| Backup file | Size | Mode | Equals original | Token offset in `.bak` | Token offset after in cleaned file |
| --- | --- | --- | --- | --- | --- |
| `home/.naroth/session.json.bak` | 345 | `0600` | true | 217 | -1 (absent) |
| `home/Naroth/.naroth-session.json.bak` | 370 | `0600` | true | 59 | -1 (absent) |

The corrected Batch 34 sentence still says private-key blocks are replaced with `[redacted]` before saving, but the three-line PEM body and END remain in both saved files, and both `.bak` files retain the raw old bytes.

## Limits

- Holdout and baseline runs used plain piped stdin and temporary toy repos; real TTY/readline and platform-specific behavior were not tested.
- No full CLI test suite or full self-test was rerun. Only the four added focused tests and `git diff --check` were run on the target.
- No target branch edit, merge, or push was made. Only `work/accuracy-auditor` is pushed.

## Readiness

**927/1000 (-1 from 928/1000).**

- **0** for the session-separation target: holdout 4/5, not clean, so it earns no +1.
- **-1** for `S3_legacy_session_import_once`: the literal legacy `~/.naroth/session.json` is ignored instead of imported into session 1 once; session 1 stays empty.
- **0** for the three baseline checks as new movement: all three remain open. The PEM residue and `goal:` raw token retain their existing round-45 deductions; the `.bak` raw-old-file issue remains part of the held old-session secret-leak issue and adds no separate new point.
