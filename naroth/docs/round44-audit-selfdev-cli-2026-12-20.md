# Round 44 audit — Worker 9 self-dev batches and laptop CLI batch 34

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. No target branch was edited, merged, or pushed. Each target and parent was inspected from its own detached copy at the exact commit; all holdouts were first written from the commit claims before target runs. After the first runs, only holdout mechanics were corrected (temp `home` directory, mock helper signature, case of the parser reason, chat transcript setup, active-session mtime, per-voice `/sessions` line format, and the migration notice regex). No target behavior requirement was removed.

## 1. Worker 9 three exception-swallow fixes — `3db6e76b`

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Target | `3db6e76b2e7c1446626217ffdd135c39140ee481` (`Record remaining gap-list mute-failure results`) |
| Parent | `5844172b021a8ed55364e3ec9e866a1741f195e6` |
| Fix commits | `7b16d889` (work-branch resolve), `5c4da492` (off-by-one candidate parse), `5844172b` (primary self-test report parse) |
| Target diff | 1 file, +8 (`collaboration/selfdev-champ.md`); fix diffs: 3 files +37/-2, +34/-2, +53/-2; all `git diff --check` clean |

Holdout `audit_holdouts/selfdev_round44_swallow_holdout.py`:

- Target `3db6e76b`: **5/5 PASS**, exit 0.
- Direct parent `5844172b`: **5/5 PASS** — the target is a documentation record; its parent already contains all three code fixes.
- Chain: `aae1f47` **0/5**, `7b16d889` **1/5**, `5c4da492` **2/5**, `5844172b` **5/5**.
- `SW1`: primary invalid JSON raises `CliError`: `selftest step report-parse failed: JSONDecodeError: Expecting value: line 1 column 1 (char 0)`, cause `JSONDecodeError`; CLI `self-test` exits 1 with `naroth: error: ...` and no Traceback; no `NAROTH SELF-TEST PASSED` line.
- `SW2`: raising `_parse_func` raises `CliError`: `off-by-one repair step candidate-parse failed: RuntimeError: synthetic candidate parse probe`, cause `RuntimeError`.
- `SW3`: raising `Path.resolve` raises `CliError`: `selfdev work-branch step path-resolution failed: OSError: work path probe unavailable`, cause `OSError`.
- `SW4`: validator `mutation record OK: 1089 rows, ... caught=1020, errored=69, survived=0, skipped=0`; all three `exception-swallow-*` rows exist once with outcome `caught` and their named tests.
- `SW5`: three named tests run and pass (`Ran 3 tests`, `OK`).
- Independent mutation proof: applying each of the three new rows to fresh copies and running its named test gave `FAILED (failures=1)`, rc 1:
  - `exception-swallow-work-branch-resolve`: `AssertionError: _work_branch_ok did not report the path-resolution step error`
  - `exception-swallow-off-by-one-candidate-parse`: `AssertionError: _candidate did not report the candidate-parse step error`
  - `exception-swallow-selftest-report-parse`: `AssertionError: run_self_test did not report the primary-report-parse step error`
- **No failed claim.**

## 2. Worker 9 silent-pass batch — `6bd34ba4`

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Target | `6bd34ba4f442f83ba5c6c74fccc48662725cfbbf` (`Record silent-pass verification results`) |
| Parent | `518462161f2602edd2c34d09be42b8f5fb00216d` |
| Pre-batch parent | `6c6e6738048b26c20e97a16f73509e160028e3fb` |
| Target diff | 1 file, +2 (`collaboration/selfdev-champ.md`); `git diff --check` clean |

Holdout `audit_holdouts/selfdev_silent_pass_holdout.py` (6 cases for the five pass paths; corpus commit has both log-then-pass and empty-vs-empty):

- Target `6bd34ba4`: **6/6 PASS**, exit 0.
- Direct parent `5184621`: **6/6 PASS** — the direct parent is the last fix commit and already contains all five fixes.
- Pre-batch `6c6e673`: **0/6 FAIL**:
  - `SP1`: None baseline classified `fixed_verified`; expected `blocked`.
  - `SP2`: JSON `null` native report skipped checks; no explicit JSON-object check; old path could pass.
  - `SP3`: empty record validator rc 0 with `mutation record OK: 0 rows`.
  - `SP4`: unparsed row corpus main rc 0 with no INVALID stderr.
  - `SP5`: empty CASES main rc 0 with `cases: 0`.
  - `SP6`: missing test log classified `passed`.
- Focused target tests: 5 named tests passed (`Ran 5 tests in 1.251s, OK`); loader count **139** (claim 139); validator **1081 rows** (`caught=1012, errored=69, survived=0, skipped=0`, claim 1081).
- **No failed claim.**

## 3. Worker 9 unanalyzable scanner batch — `aae1f47`

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Target | `aae1f47870ef8da080d17883d558e99d2c3a9f7e` (`Record scanner honesty verification results`) |
| Parent | `6bd34ba4f442f83ba5c6c74fccc48662725cfbbf` |
| Target diff | 2 files, +13/-1; `git diff --check` clean |

Holdout `audit_holdouts/selfdev_unanalyzable_holdout.py`:

- Target `aae1f47`: **8/8 PASS**, exit 0.
- Parent `6bd34ba`: **0/8 FAIL** — no `analyzable`/`unanalyzable`/`failed`/`incomplete` summary fields; UN7 crashes with the inventory exception.
- `UN1` binary `.py`: unanalyzable `binary.py`, reason `binary file`, analyzable 1, unanalyzable 1, failed 0, incomplete true.
- `UN2` invalid UTF-8: unanalyzable with `not valid UTF-8: UnicodeDecodeError: ...`.
- `UN3` oversized: unanalyzable with `over the size cap: more than 262144 bytes`.
- `UN4` valid UTF-8 but invalid syntax: unanalyzable `broken.py`, reason `parser rejected: syntax_error: invalid syntax`; scan did not abort.
- `UN5` size changes between listing and reading: wrapper changes `shrink.py` to `262144 + 5000` bytes after `git ls-files` returns; recorded unanalyzable with `over the size cap: more than 262144 bytes`, analyzable 1, incomplete true.
- `UN6` deleted after listing: recorded `deleted` / `not a regular file`, not skipped.
- `UN7` inventory exception: `failed_files` holds `surprise.py` with `RuntimeError: synthetic inventory probe`; scan continues and marks incomplete.
- `UN8` run summary: discovery, selfdev summary, and human output say incomplete with paths (`scan incomplete: analyzable=1 | unanalyzable=2 | failed=0`).
- Focused target tests: 5 named tests passed (`Ran 5 tests in 0.208s, OK`); loader count **144** (claim 144); validator **1086 rows** (`caught=1017, errored=69, survived=0, skipped=0`, claim 1086).
- **No failed claim.**

## 4. Laptop CLI batch 34 — `2d3df26`

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Target | `2d3df261015462eec01530644428779f16db12fa` (`Add numbered saved sessions and /sessions commands`) |
| Parent | `dc9565d61b25f1a850567affdb237e0bb77286df` |
| Diff | 6 files, +1600/-233; `git diff --check` clean |

Holdout `audit_holdouts/laptop_cli_batch34_sessions_holdout.py` (secret-leak claim excluded per instruction):

- Target `2d3df26`: **10/10 PASS**, exit 0.
- Parent `dc9565d`: **1/10 FAIL** (only `B34_09_corrupt_legacy_refused` passes, inherited from batch 33; all numbered-session and `/sessions` cases fail).
- Numbered files/index: `~/Naroth/sessions/session-1.json` and `~/Naroth/.naroth-sessions.json`; index keys exactly `version`, `count`, `last`; count/last update on create/remove; session files and index mode `0600`; sessions folder `0700`; session files <=16 KiB; index <=4 KiB (48 bytes at cap in manual probe).
- `--continue 1` restores session 1 (level, repo, history); `--continue` restores last session; `/sessions 1` restores inside chat.
- `/sessions` lists newest first with number, level, repo name, first prompt; at 20 sessions lists exactly 10 (`20..11`) in Smart voice.
- 20 cap: 21st session refused with `The 20-session limit is full, so this session was not saved. Run /sessions remove 1 to free a slot.`; no `session-21.json`; existing files unchanged; `/sessions remove 1` removes only session 1, index count 19; next session saves again (count 20).
- Remove in use: after `/sessions 2`, `/sessions remove 2` prints `Session 2 is in use, so it stays. Switch to another session first.`; file remains, bytes/mode unchanged, chat still Super/repo2/history 1; removing unrelated session 1 works.
- Legacy import: valid legacy file imports once as session 1 with `naroth: migrated old session file to session 1; old file kept.`; old bytes/mtime/mode unchanged; second run no notice and no extra session; legacy is not imported when numbered sessions exist.
- Refusals still apply: corrupt numbered file, missing number, corrupt legacy, wrong shape (`{}`), oversized (17 KiB) numbered file, and missing saved repo all refuse with plain reasons and `starting fresh`; wrong-shape and missing-repo probes returned clean Smart/(none)/history 0; corrupt files unchanged.
- Help/completion: all five levels list `/sessions`; MAX wording is uppercase (`LIST SAVED SESSIONS`), command token stays lowercase `/sessions`; completion returns `/sessions`; five distinct voice help lines.
- Focused non-secret target tests: 6 named tests passed (`Ran 6 tests in 2.598s, OK`); loader count **329** matches the claim `329 CLI tests total`. The target's secret test was not counted as audit evidence.
- Observation (pre-existing chat transcript behavior, not a batch 34 claim): a fresh chat loads the shared `~/.naroth/session.json` turns, so a new numbered session can inherit earlier chat prompts; clearing that file, as batch 33 holdout setup did, gives isolated session history.
- **Failed claim:** the batch 34 document repeats `No environment values, secrets, file contents, or diffs are stored in any session file or the index`; that claim does not hold at `2d3df26` (known open secret leak, below). This was excluded from the batch 34 score as instructed.

## 5. Secret re-check on current CLI tip `2d3df26`

**YES — the token-shaped prompt is still written verbatim to disk.** Probe: fresh temp HOME/repo, prompt `secret token ghp_a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6q7r8 please keep private`, exit 0; scanned all files outside `.git`.

Exact files and bytes (token occurs once in each file):

```text
home/Naroth/sessions/session-1.json  mode 0600  size 408  token offset 53
  exact context bytes:
  : [\n    {\n      "prompt": "secret token ghp_a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6q7r8 please keep private",\n      "reply": "I

home/.naroth/session.json  mode 0600  size 427  token offset 353
  exact context bytes:
  commands.",\n      "text": "secret token ghp_a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6q7r8 please keep private"\n    }\n  ]\n}\n
```

The 40-byte token is `ghp_a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6q7r8`. The index `Naroth/.naroth-sessions.json` and `Naroth/state.json` do not contain it. No target file was changed.

## Limits

- Full `tests.test_naroth_cli`, full self-dev corpus, and full self-test were not rerun. Only the named/focused tests, independent holdouts, probes, validators, and loader counts above were run.
- No target branch edit, merge, or push was done. Only `work/accuracy-auditor` is pushed.

## Readiness

**924/1000 (+4 from 920/1000).**

- +1: Worker 9 three exception-swallow fixes at `3db6e76b` (5/5 holdout, coded errors with step/type/text, rows caught, named tests pass).
- +1: Worker 9 silent-pass batch at `6bd34ba4` (6/6 holdout; all five old pass paths fail on pre-batch `6c6e673`).
- +1: Worker 9 unanalyzable scanner batch at `aae1f47` (8/8 holdout including parse error and size change between listing and reading).
- +1: laptop CLI batch 34 non-secret surfaces at `2d3df26` (10/10 holdout; cap, in-use remove refusal, bounded index, one-time legacy import, refusals, five voices).
- 0: secret re-check confirms the already-open leak still exists at `2d3df26`; it remains the existing held defect from the batch 33 audit, not a new regression.
