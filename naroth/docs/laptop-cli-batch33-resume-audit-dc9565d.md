# Laptop CLI batch 33 session resume audit — `dc9565d`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. Target branch `work/laptop-coding-cli` was not edited, merged, or pushed. Target and parent were inspected from disposable copies made from the exact commits; all CLI probes used fresh temporary homes and toy repositories.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Exact commit | `dc9565d61b25f1a850567affdb237e0bb77286df` |
| Parent | `dcad0f317007421f869259146974b345d0935905` |
| Subject | `Add session resume with --continue and /resume` |
| Diff | 6 files, +1115 / -33; `git diff --check HEAD^ HEAD` clean |
| Verdict | **FAIL** — holdout 9/10; the saved resume file keeps secret prompt text |

Changed files: `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/__main__.py`, `naroth/naroth_cli/chat.py`, `naroth/naroth_cli/session_resume.py`, `naroth/naroth_cli/voice.py`, `naroth/tests/test_naroth_cli.py`.

## Holdout results

`audit_holdouts/laptop_cli_batch33_resume_holdout.py`:

- Target `dc9565d`: **cases=10 pass=9 fail=1**, exit `1`.
- Parent `dcad0f3`: **cases=10 pass=0 fail=10**, exit `1` (`--continue` unknown; `/resume` absent from help/completion; no resume file).

Exact target output:

```text
PASS B33_01_continue_no_state_starts_clean
PASS B33_02_continue_restores_level_repo_undo
PASS B33_03_resume_restores_level_repo_undo_and_turns
PASS B33_04_refuse_corrupt_json
PASS B33_05_refuse_oversized_file
PASS B33_06_refuse_missing_required_shape
PASS B33_07_refuse_missing_saved_repo_path
FAIL B33_08_no_secrets_saved: token-shaped string was written verbatim to home/.naroth/session.json, home/Naroth/.naroth-session.json
PASS B33_09_five_levels_help_lists_resume
PASS B33_10_five_levels_completion_lists_resume
SUMMARY: cases=10 pass=9 fail=1
```

### Holdout corrections before the final run

The first raw target run was 4/10. Six failures were inspected against the claimed behavior and the target code; five were mechanical holdout assumptions, not target defects:

1. **`B33_03` transcript assumption.** The holdout expected `/resume` to print old prompts/replies in the transcript. The target restores them into session history and shows `history: 3 turn(s)` in `/status`; it does not replay old turns. The holdout now checks restored history count, working `/undo`, and saved prompts/replies after exit.
2. **`B33_04`–`B33_07` exit-code assumption.** The holdout expected `--continue` to exit nonzero on a refused file. The claimed behavior and target implementation refuse in one plain line and start a fresh chat (exit `0`); the holdout now checks exit `0`, no traceback/ANSI, the reason plus `starting fresh`, clean default state, unchanged file bytes/mtime/mode, and no temp files. `/resume` similarly checks `current chat unchanged`.
3. **`B33_08` is not a holdout error.** The file scan now lists every leaking file instead of stopping at the first; the case still fails because the token-shaped secret is written verbatim.

`B33_02` was strengthened to also check restored history count. No required behavior check was removed.

## Defect: secret text is saved in the new resume file

**`B33_08_no_secrets_saved`** — the target writes a token-shaped secret from a prompt verbatim into `~/Naroth/.naroth-session.json`. The claim says the file never stores secrets or environment values.

Cause: `session_resume._secret_values` (`naroth/naroth_cli/session_resume.py:347-363`) only selects values whose env key contains `SECRET`, `TOKEN`, `PASSWORD`, `PASSWD`, `API_KEY`, `APIKEY`, `PRIVATE_KEY`, `CREDENTIAL`, or `AUTH`; `_scrub` (`:366-372`) replaces only those exact values. `_history_for_save` (`:375-391`) does not remove token-shaped strings or other secret-shaped text, and non-sensitive env values are not selected. The pre-existing legacy `~/.naroth/session.json` writer also stores raw prompts, including both values.

Exact command and output:

```text
$ python3 -B audit_holdouts/laptop_cli_batch33_resume_holdout.py --checkout .audit-cli33-clone
FAIL B33_08_no_secrets_saved: token-shaped string was written verbatim to home/.naroth/session.json, home/Naroth/.naroth-session.json
SUMMARY: cases=10 pass=9 fail=1
```

Direct evidence from the temporary leak probe (`python3 -B .audit-cli33-defect-proof.py .audit-cli33-clone`), with `NAROTH_SECRET_PROBE=ENV_SECRET_VALUE_B33_12345`, `NAROTH_PLAIN_PROBE=ENV_PLAIN_VALUE_B33_67890`, and prompt `token ghp_... secret ... plain ...`:

```text
rc=0
resume_file=home/Naroth/.naroth-session.json mode=0o600 bytes=453
new_file_has_token=True
new_file_has_secret_env=False
new_file_has_plain_env=True
legacy_file=home/.naroth/session.json legacy_has_token=True
legacy_has_secret_env=True
legacy_has_plain_env=True
saved_prompt="token ghp_a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6q7r8 secret [redacted] plain ENV_PLAIN_VALUE_B33_67890"
saved_keys=["history", "level", "redo", "repo", "undo", "undo_journal", "version"]
```

The new file redacts the value of the secret-named env var, but keeps the literal token and the plain env value. Both extra extended checks fail:

```text
FAIL E06_leak_plain_env_value_redacted: plain_env_in_resume=True plain_env_in_legacy=True
FAIL E06_leak_token_shaped_secret_not_saved: token_in_resume=True token_in_legacy=True resume_file=home/Naroth/.naroth-session.json
```

## Extended probe results

`python3 -B .audit-cli33-extended.py .audit-cli33-clone`: **checks=28 pass=26 fail=2** (the two leak checks above). All other checks pass:

- **Restart restore:** saved fields are version 1, level MAX, resolved repo, `undo_journal` path, undo/redo counts, 3 history turns, mode `0600`, size ≤16 KiB. Both `naroth --continue --plain` and `naroth chat --continue --plain` print `MAX RESUMED SESSION`, restore repo, `level: MAX`, `history: 3 turn(s)`, and `undo: 1`; `/undo` restores `calc.py`. A saved redo count (`undo=0 redo=1`) survives restart and `/redo` reapplies the fix.
- **Refusals:** missing repo, non-git repo, corrupt JSON, wrong shape (`{}`), and exact 16385-byte file all refuse in plain words and start fresh (default Smart, repo `(none)`, history 0) with no traceback/ANSI, unchanged bytes/mtime/mode, and no temp files. `/resume` in an Ultra chat with another repo gives the same reason plus `current chat unchanged`, keeps Ultra/repo/history 0, and leaves the file unchanged.
- **Fresh start:** both `naroth --plain` and `naroth chat --plain` keep the saved file bytes, mtime, and mode unchanged and start fresh without loading resume state.
- **Long prompts:** 9 prompts of 400+ characters save only the last 6 pairs, each prompt 240 characters (tail markers absent), replies ≤300, file 2524 bytes, mode `0600`, exact seven top-level keys and two history keys.
- **Path/file content/diff:** with the repo under `$HOME` and a prompt naming `$HOME/private-note.txt`, saved file holds the required repo/journal paths and prompt path text, but neither home file marker nor repo file marker nor any diff lines (`diff --git`, `@@`, old/new `return` lines), even though `/diff` printed the diff in the chat. Sensitive env value is redacted.
- **Size cap:** 16385-byte file is refused with `naroth: session not resumed: saved session file is too large (over 16384 bytes limit); starting fresh.`, preserved byte-for-byte, no traceback; 16384-byte valid file loads; file mode `0600`, parent `Naroth` directory `0700`.
- **Five voices:** `/help` lists `/resume` and `--continue` in all five voices with five distinct lines; completion includes `/resume`; `resume_reply` has five distinct lines and MAX reply is `MAX RESUMED SESSION: REPO /TMP/REPO, LEVEL MAX.` (uppercase). MAX help wording is uppercase; CLI command/flag tokens (`/resume`, `--continue`) remain lowercase, matching existing `/diff --stat` help style.
- **Existing behavior:** `laptop_cli_batch31_holdout.py` passes 3/3 (`c42b79f0` `/diff`) and `laptop_cli_batch32_holdout.py` passes 5/5 (`dcad0f3` `/clear`).

## Reported test count and gate

- Loaded test count: **322**; `grep -c '^    def test_' naroth/tests/test_naroth_cli.py` = 322 and unittest loader count = 322.
- Full `python3 -B -m unittest -q tests.test_naroth_cli` from `naroth/` twice:
  - Run 1: `Ran 322 tests in 426.489s`, `OK`, `full1_rc=0`.
  - Run 2: `Ran 322 tests in 426.644s`, `OK`, `full2_rc=0`.
- `PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py` from `naroth-cli/`: exit `0`, `OVERALL: PASS`, **23 PASS lines**, including `PASS full-cli-tests: 322 tests`, `PASS self-test: NAROTH SELF-TEST PASSED`, `PASS audit-55: pass=0 fixed=55 error=0`, all listed probes, `PASS plain-ansi`, and `PASS real-repo-unchanged: HEAD dc9565d61b25f1a850567affdb237e0bb77286df, status and diff unchanged`.
- Gate note: `audit-55` reads `3ff97e0:naroth/audit_laptop_cli.py` from the shared repository object store. The disposable clone was given that audit-branch object (`refs/audit/accuracy-auditor`) only; target HEAD, branch, status, and diff were unchanged. The first gate attempt in the bare clone failed only because that object was absent; with the object present the gate passed all checks.
- Focused tests were covered by both full runs (322 tests OK each).

## Limits

- Holdout runs used plain piped stdin and temporary toy repos; real TTY/readline interaction, colors, and Windows/macOS behavior were not tested.
- Target and parent disposable copies were not edited; no target edit, merge, or push was done.
