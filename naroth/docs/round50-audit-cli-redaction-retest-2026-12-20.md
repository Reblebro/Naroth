# Round 50 audit — laptop CLI redaction re-test at `d25ae757`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. Target branch `work/laptop-coding-cli` was not edited, merged, or pushed. Holdout `audit_holdouts/laptop_cli_round50_redaction_retest_holdout.py` and claim probe `audit_holdouts/laptop_cli_round50_claim_probe.py` were written and compiled before either detached read-only worktree was opened.

## Targets

| Field | New tip | Comparison |
| --- | --- | --- |
| Commit | `d25ae757cc35c7ee7a637b6ad28cbf004e0db1b7` | `91ff5cb94a0cfa77068e22029413c0f2dc6b697a` |
| Subject | `Import shared legacy sessions and scrub PEM, display, and backups` | `Isolate chat sessions and correct Batch 34 redaction notes` |
| Diff `91ff5cb..d25ae757` | 5 files, +532/-72: `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/chat.py`, `naroth/naroth_cli/session_resume.py`, `naroth/naroth_cli/theme.py`, `naroth/tests/test_naroth_cli.py` | — |
| Holdout score | **12/12 PASS**, exit 0 | **5/12 PASS**, exit 1 |
| Target state | `git status --short` empty, `git diff --check` clean | `git status --short` empty, `git diff --check` clean |

Token values in this note are synthetic and quoted to six characters at most (`ghp_A1...`).

## Baseline results

| Baseline | `d25ae757` | `91ff5cb` |
| --- | --- | --- |
| `B1_pem_three_line_absent` — no PEM body or END in `Naroth/sessions/session-1.json` and `.naroth/session.json` | **PASS** — both files and output lack body, END and BEGIN; saved lines are `key start [redacted]`, `[redacted]`, `[redacted] key end` | **FAIL** — body and END in both session files (`Naroth/sessions/session-1.json`, `.naroth/session.json`) |
| `B2_goal_box_no_raw_token` — `goal:` box shows no raw token | **PASS** — goal line is `goal: Please fix add in calc.py. Use token [redacted] for the request.`; raw `ghp_A1...` absent from output and files | **FAIL** — raw token `ghp_A1...` appeared in the terminal goal box |
| `B3_both_baks_clean_0600` — both `.bak` files hold no raw secret and stay 0600 | **PASS** — both `.naroth/session.json.bak` and `Naroth/.naroth-session.json.bak` exist, are non-empty, mode `0600`, contain `[redacted]`, and hold no raw token; home scan clean | **FAIL** — both backups exist at mode `0600` but hold raw tokens (`.naroth/session.json.bak` raw old token; `Naroth/.naroth-session.json.bak` raw legacy token) |
| `B4_legacy_shared_import_once_session2_clean` — literal `~/.naroth/session.json` imports once into session 1 and session 2 stays clean | **PASS** — migration notice shown; session 1 has legacy prompt and reply; legacy file kept byte-for-byte; second start creates session 2 with only its own prompt and no legacy marker; `--continue 2` shows 1 turn with no legacy marker. Observation: first-start live `/status` showed 0 turns before a prompt; the legacy turn was in `session-1.json`. | **FAIL** — session 1 did not get the legacy prompt; prompts `[]` |

### Break attempts and normal prompts

| Case | `d25ae757` | `91ff5cb` |
| --- | --- | --- |
| `X1_token_split_two_lines` — token split across two prompt lines | **PASS** — saved prompt 0 is `keep token part [redacted]`; prompt 1 has the remaining suffix; neither saved sequence nor transcript reconstructs the full token; output has no full token | **PASS** — saved 2 prompts and 2 transcript prompts; not reconstructable; output has no full token |
| `X2_token_with_whitespace` — token with a space inside | **PASS** — goal box/output and saved prompt redact the first half; whitespace-stripped output/files do not reconstruct the full token; `reconstruct_session=false`, `reconstruct_transcript=false` | **FAIL** — goal box/output kept spaced token halves; whitespace-stripped output/files reconstruct the full token (`whitespace_stripped_reconstruct=true`) |
| `X3_pem_blank_lines_crlf` — PEM with blank lines and CRLF line endings | **PASS** — no body, END or BEGIN in output or either session file; home scan 0 leaks | **FAIL** — body and END in both `Naroth/sessions/session-1.json` and `.naroth/session.json` |
| `X4_secret_in_long_line` — secret inside a 3599-character task line | **PASS** — goal box present; raw token absent from output and files; line length 3599 | **FAIL** — goal box present; raw token `ghp_A1...` appeared in long-line output; file hits `[]` |
| `N1_git_sha_preserved` — git SHA prompt unchanged | **PASS** — prompt length 85; goal box, session prompt and transcript prompt contain the exact SHA text | **PASS** — same |
| `N2_base64_code_preserved` — base64 blob in code unchanged | **PASS** — prompt length 117; exact prompt preserved in goal box, session and transcript | **PASS** — same |
| `N3_long_hex_preserved` — long hex string unchanged | **PASS** — prompt length 104; exact prompt preserved in goal box, session and transcript | **PASS** — same |
| `N4_url_query_preserved` — URL with query value unchanged | **PASS** — prompt length 104; exact prompt preserved in goal box, session and transcript | **PASS** — same |

Additional direct checks on `d25ae757` used for the claim verdict:

- A pre-existing numbered `session-1.json` with a synthetic token was scrubbed in place on start: raw token absent, `[redacted]` count 2, mode `0600`, no `.bak` created.
- Status `last goal` after a task with `ghp_A1...` showed `[redacted]`; raw token absent from output.
- A synthetic environment value of 24 characters was absent from session, transcript and output; `[redacted]` appeared in the session.
- Task session keys were only `history`, `level`, `redo`, `repo`, `undo`, `undo_journal`, `version`; no token, no diff markers and no `return a + b` file content in the saved session.
- Both scrubbed `.bak` files parsed as JSON and held only old transcript/session fields (`turns`, folded counts/summary, repo, level, undo/redo/journal metadata); no diff/file-content fields.

## Claim verdict

Target claim line 593 at `d25ae757` was read word for word. The new storage/redaction wording matches the tested disk behavior for the save path, `goal:` box, status `last goal`, task routing, PEM across stored lines, environment values, numbered and old session scrubbing, scrubbed 0600 backups, legacy `~/.naroth/session.json` import without deletion, and absence of diff/file-content fields.

**Verdict: FAIL — the claim does not match files on disk word for word.** The same paragraph ends with `(329 CLI tests total)`. Actual test counts on disk are **345** at `d25ae757` and **341** at `91ff5cb`; both `grep -c '^    def test_' naroth/tests/test_naroth_cli.py` and the unittest loader agree. The document still says 329. This is a stale test-count claim, not a redaction leak. At `91ff5cb`, the redaction wording itself also fails because B1–B4, X2, X3 and X4 fail.

The four new focused tests pass on `d25ae757` (`Ran 4 tests in 0.207s`, `OK`, exit 0): `test_chat_sessions_shared_legacy_file_imports_once_into_session_one`, `test_chat_scrub_multiline_pem_split_across_turns_not_saved`, `test_chat_scrub_goal_box_shows_same_redacted_goal_as_file`, `test_chat_scrub_backups_scrub_secrets_and_pem_at_0600`.

## Holdout corrections

- B4 initially called the round-46 S3 case, which also required the first-start `/status` to show 1 turn. The stated baseline requires one import into session 1 and a clean session 2. B4 now checks the stated behavior directly and records `first-start /status has legacy turn=False` as an observation. No redaction or import requirement was removed.

## Readiness

Previous readiness: 940/1000. New readiness: **944/1000**.

- **+1**: `d25ae757` passes the new 12-case holdout cleanly (12/12).
- **+1**: restores the round-45 PEM three-line deduction; B1 now passes.
- **+1**: restores the round-45 goal-box raw-token deduction; B2 now passes.
- **+1**: restores the round-46 legacy shared-import deduction; B4 now passes.
- **+1**: clears the held old-session secret-leak deduction; both `.bak` files are scrubbed at mode 0600 and no raw tokens remain in session/backup files.
- **-1**: the corrected claim still says `329 CLI tests total`, but the files on disk hold 345 tests at `d25ae757` (341 at `91ff5cb`); baseline 5 fails word-for-word.
