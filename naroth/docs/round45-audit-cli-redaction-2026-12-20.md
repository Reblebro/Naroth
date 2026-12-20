# Round 45 audit — laptop CLI credential redaction at `90e06dd`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. No target branch was edited, merged, or pushed. Holdout `audit_holdouts/laptop_cli_round45_redaction_holdout.py` was written from the fix commit message and the job requirements before the target checkout was opened. Each case ran the real CLI with a fresh temporary HOME and read files after exit. Only synthetic values were used.

## Target

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Tip | `90e06ddebf8b6858b9d87a8c0b8f9ec22674393f` (`Scrub credentials from saved sessions and clean old files`) |
| Parent | `2d3df261015462eec01530644428779f16db12fa` |
| Diff | 3 files, +660/-29: `naroth/naroth_cli/chat.py`, `naroth/naroth_cli/session_resume.py`, `naroth/tests/test_naroth_cli.py`; no documentation file changed; `git diff --check` clean |

## Holdout scores

- **Tip `90e06dd`: 18/20 PASS**, exit 1.
- **Parent `2d3df26`: 4/20 PASS**, exit 1. Only the four normal-prompt cases (`R13`–`R16`) pass on the parent; all secret, cleanup, display, cap, and legacy-redaction cases fail.

Initial holdout harness corrections (no requirement removed):

- The toy repo needed `.naroth.json`; without it the CLI refused every prompt before saving a turn.
- With 20 sessions, `/sessions` lists only the 10 newest (`20..11`), so resume by number checks `/status` and the session file, not a list line for session 3.
- Legacy import redacts both history prompts, but `/sessions` shows only the first prompt. The check now verifies two turns restored, the first prompt redacted, and the ordinary prompt intact in the session file.
- File redaction checks were separated from the terminal output check; terminal display is its own case `R18`.

## Passing cases on the tip

- `R01`–`R04`: `ghp_`, `gho_`, `ghs_`, `github_pat_` tokens absent from every file under HOME/repo (session file, index, `.naroth/session.json`, state), and absent as raw, base64, and hex.
- `R05`–`R10`: `Bearer` value, JWT, `AKIA` key, `xoxb` token, `AIza` key, and `sk_live` key absent in all files and in raw/base64/hex forms.
- `R11`: single-line PEM block with literal `\n` markers removed completely from files.
- `R13` ordinary prompt, `R14` hashes and long hex strings (`45a1b2c`, SHA-1, SHA-256, 34-char hex), `R15` URL with query values, `R16` code with base64 constant: each saved word for word unchanged in both the session file and old transcript.
- `R17`: old `.naroth/session.json` cleaned in place, valid JSON, token gone; backup `.naroth/session.json.bak` equals the original bytes, mode `0600`; one notice `naroth: cleaned old session file: redacted secret values; backup kept.`; second start has no notice and no new backup.
- `R19`: 20-session cap still refuses the 21st with a free number, `--continue 3` restores Ultra/repo/1 turn with session-3 token prompt redacted to `[redacted]`, remove frees the slot, and the next session saves; all files clean.
- `R20`: legacy import redacts the token prompt, keeps the ordinary prompt, imports once, keeps legacy file (cleaned in place with `.naroth-session.json.bak` mode `0600`), `--continue 1` restores 2 turns and Ultra, `/sessions` shows `[redacted]`, remove works; no token in session/index/legacy.

## Failed cases on the tip

### `R12_pem_multiline_typed_absent` — FAIL

The real CLI reads one line per prompt. Typing a PEM block over three prompt lines:

```text
key start -----BEGIN PRIVATE KEY-----
MIIHOLDOUTfakeKEYmaterial000000000000000000000000000000000000000000000
-----END PRIVATE KEY----- key end
```

saves in both `home/Naroth/sessions/session-1.json` and `home/.naroth/session.json`:

```text
prompt: "key start [redacted]"
prompt: "MIIHOLDOUTfakeKEYmaterial000000000000000000000000000000000000000000000"
prompt: "-----END PRIVATE KEY----- key end"
```

The PEM body and END marker stay raw. `_PEM_PRIVATE_KEY_RE` matches from BEGIN to END or `$` on the same text value; it has no state across separate prompt lines. The target's own PEM test passes because its fake input returns a multi-line string as one prompt. R11 shows the single-value path works.

### `R18_secret_not_in_output_logs_or_continue_display` — FAIL

Prompt `Please fix add in calc.py. Use token ghp_... for the request.` is routed as a task. The plain CLI prints the `goal:` box with the raw `ghp_` token before any redaction. The saved files are clean, no log file contains the token, and `--continue 1`, `/status`, `/sessions` do not show the raw token. Chat-only prompt runs do not print the raw secret.

## Answers to the three questions

1. **Is any redaction reversible, or does any file keep the secret in another field?** No reversible encoding was found: redaction replaces matches with the fixed literal `[redacted]`, and scans for raw, base64, and hex forms found none for the tested single-line shapes. But two kinds of files still hold the raw secret: the cleanup backups `.naroth/session.json.bak` and `.naroth-session.json.bak` keep the full old bytes by design at mode `0600`; and for the multi-line PEM case the body and END marker stay in the `prompt` history field of `session-1.json` and `.naroth/session.json`. No secret was found in the index, state file, or repo files for the single-line cases.
2. **Can a secret reach the terminal echo, a log file, or the `--continue` display?** Yes for the terminal display: a task-routed prompt prints the raw secret in the `goal:` box. No log file is written or found with the secret. Saved files are clean in that test, and `--continue`, `/status`, and `/sessions` show `[redacted]`, not the raw token. The multi-line PEM residue is a separate file-storage leak.
3. **Does the corrected claim in the batch 34 notes now match the files on disk, word for word?** No corrected claim exists at this tip. The commit changes only code and tests. `collaboration/laptop-coding-cli.md` line 593 still says: `No environment values, secrets, file contents, or diffs are stored in any session file or the index.` That sentence does not match the files on disk: the multi-line PEM body and END are stored in `session-1.json` and `.naroth/session.json`, and `.naroth/session.json.bak` and `.naroth-session.json.bak` hold raw old secrets (mode `0600`).

## Focused tests and limits

- The eight added `test_chat_scrub_*` tests pass in the target checkout: `Ran 8 tests in 0.314s`, `OK`, exit 0. They use a fake input callable; the multi-line PEM test passes one string with newlines, not piped CLI lines.
- No full CLI suite and no full self-test were rerun. No target branch edit, merge, or push was made. Only `work/accuracy-auditor` is pushed.

## Readiness

**922/1000 (-2 from 924/1000).**

- **0** for the redaction target: the holdout did not pass cleanly (18/20), so it earns no +1.
- **-1** for `R12`: a multi-line PEM block still stores its body and END marker in saved session and old transcript files.
- **-1** for `R18`: a task-routed prompt prints the raw secret in the terminal goal box.
- The old batch 33 secret-leak deduction stays held because a secret still remains on disk in the PEM case; the missing batch 34 claim correction gets no separate point.
