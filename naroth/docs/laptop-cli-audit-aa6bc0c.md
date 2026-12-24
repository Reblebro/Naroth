# Laptop coding CLI audit at `aa6bc0c`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout)
- Exact commit tested: `aa6bc0c360f7ae8776528b6cefc7d796e617f2c0`
- Parent: `40839a81f84e4a7190643b9d4ae8aca5c4d39df3`
- Starting commit: `6db4b6feb8c2eb1690d3178567a21c8878c36333`
- The target branch was not edited. The detached checkout, mutation copy, scripts, and logs were removed after the audit.

## Commit hash and parent chain

Verified against the repository objects:

| Commit | Parent verified | Subject | Files changed |
| --- | --- | --- | --- |
| `f425f1e77c84f613cac56fe157a75fb6742f8c21` | `6db4b6feb8c2eb1690d3178567a21c8878c36333` | Widen native planner with real-code defect probe paths | `collaboration/laptop-coding-cli-real-probe.md`, `collaboration/laptop-coding-cli.md`, `naroth/code_gate69.py`, `naroth/naroth_cli/native_planner.py`, `naroth/tests/test_naroth_cli.py` |
| `a6083cff6638eb0b1e4b75edd56cb33629e18510` | `f425f1e77c84f613cac56fe157a75fb6742f8c21` | Fix audited planner and prose routing defects | `collaboration/laptop-coding-cli-real-probe.md`, `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/voice.py`, `naroth/tests/test_naroth_cli.py` |
| `ce158831ea007f07fb61a930f8e6eb5f56017547` | `a6083cff6638eb0b1e4b75edd56cb33629e18510` | Support bounded multi-statement repairs and f-string argument swaps | `collaboration/laptop-coding-cli-real-probe.md`, `collaboration/laptop-coding-cli.md`, `naroth/code_gate69.py`, `naroth/naroth_cli/native_planner.py`, `naroth/tests/test_naroth_cli.py` |
| `a295fd3d532523aa743b20671914aea71d01650e` | `ce158831ea007f07fb61a930f8e6eb5f56017547` | Gather real module, raise, and substring examples | `collaboration/laptop-coding-cli-real-probe.md`, `collaboration/laptop-coding-cli.md`, `naroth/code_gate69.py`, `naroth/naroth_cli/native_planner.py`, `naroth/tests/test_naroth_cli.py` |
| `d9ab6a4436f31aded2ac17bed837d531bbc29f0d` | `a295fd3d532523aa743b20671914aea71d01650e` | Polish terminal UI with versioned banner, repo prompt, and run steps | `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/chat.py`, `naroth/naroth_cli/theme.py`, `naroth/tests/test_naroth_cli.py` |
| `40839a81f84e4a7190643b9d4ae8aca5c4d39df3` | `d9ab6a4436f31aded2ac17bed837d531bbc29f0d` | Harden CLI for scan skips, read-only paths, and interrupts | `naroth/naroth_cli/__main__.py`, `naroth/naroth_cli/chat.py`, `naroth/naroth_cli/core.py`, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/runner.py`, `naroth/naroth_cli/theme.py`, `naroth/tests/test_naroth_cli.py` |
| `aa6bc0c360f7ae8776528b6cefc7d796e617f2c0` | `40839a81f84e4a7190643b9d4ae8aca5c4d39df3` | Guard planner examples and support configless auto-scan | `collaboration/laptop-coding-cli-generalization-probe.md`, `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/chat.py`, `naroth/naroth_cli/config.py`, `naroth/naroth_cli/core.py`, `naroth/naroth_cli/native_planner.py`, `naroth/tests/test_naroth_cli.py` |

- **Hash typo in the request:** `f425f1e77c84f613c56fe157a75fb6742f8c21` (38 characters) is not a valid object name. The actual first intermediate commit is `f425f1e77c84f613cac56fe157a75fb6742f8c21` (40 characters). All checks used the actual object.
- **Path compliance violation:** `naroth/code_gate69.py` is outside the allowed `naroth-cli/`, `naroth/naroth_cli/`, collaboration docs, and tests. It is touched in three commits:
  - `f425f1e`: `+51/-8`
  - `ce15883`: `+404/-48`
  - `a295fd3`: `+47/-4`
- No other files outside the allowed paths were changed. Overall diff: 13 files, `+4967/-212`; all other changes are CLI test, CLI module, or collaboration documentation changes.

## Required checks at `aa6bc0c`

- **Full CLI suite:** `cd .audit-cli-aa6bc0c/naroth && PYTHONPATH=$PWD PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest discover -s tests -p test_naroth_cli.py -q`: **`Ran 195 tests in 195.012s`, `OK`**, exit 0. `6db4b6f` had 160 tests; the 35 added test methods match the increase.
- **Self-test:** `./bin/naroth self-test`: **`NAROTH SELF-TEST PASSED`**, exit 0. Baseline tests failed, after tests passed, the real CLI made the edit and recorded the diff, and the original repo stayed unchanged. No numeric test count is printed.
- **Launch help:** `./bin/naroth --help` and `./bin/Naroth --help` both exit 0 and print byte-identical usage. `Naroth` is a symlink to `naroth`.
- **55-case audit:** `python3 -B naroth/audit_laptop_cli.py /workspace/chats/eb582d49656218e72cab2998/.audit-cli-aa6bc0c` on the disposable checkout: **`SUMMARY: 0 PASS (hole still present), 55 FIXED (hole closed), 0 ERROR`**, exit 0.

## Worker claim checks

| Claim | Result | Evidence |
| --- | --- | --- |
| 55-case audit: 0 pass / 55 fixed / 0 error | **PASS** | Independently rerun on disposable checkout; exact summary above. |
| 30-prompt generalization probe: 13 fixed / 17 honest abstain / 0 wrong edits | **PASS** | Independently reran the 30 prompts (G01-G30) against a disposable real checkout with per-case defects/tests. Result: **13 fixed** (`G01`-`G12`, `G28`), **17 honest abstain** (`G13`-`G27`, `G29`, `G30`), **0 wrong edit/fail**. Every fixed case changed only the intended target file and passed its after test (`ran=1`, `failures=0`, `errors=0`, `skipped=0`); every abstain returned `planner_failed` with no change (`baseline=not_run`, `after=not_run`). |
| 36-prompt real-code probe: 36 fixed / 0 abstain / 0 fail | **UNVERIFIED independently (not FAIL)** | The tracked `collaboration/laptop-coding-cli-real-probe.md` records 36 fixed / 0 abstain / 0 fail and lists all 36 prompts/cases, but the disposable fixture commits and harness are not tracked. I did not reconstruct and rerun all 36 real-code cases. No independent result contradicts the claim. |
| Uneven `+1`/`-1` guard requires two examples with two distinct expected outputs | **IMPLEMENTED, but safety claim FAIL near G24** | The guard at `naroth/naroth_cli/native_planner.py:2380` is `allow_wrap_offsets = len(cases) >= 2 and len(distinct_expected) >= 2`; the single-example test `test_generalization_probe_single_example_does_not_guess_width_offset` and its mutation are killed. However, a new two-example wrong edit still exists (details below). |
| Mixed-raise repair | **PASS** | Independently rerun 30-probe `G04` is fixed by `exception-type`; focused test `test_generalization_probe_mixed_raise_repair_requires_desired_type_present` kills the mutation that blocks all mixed-raise repairs (`if len(current_types) > 1:`). |
| Auto-scan default test command without creating `.naroth.json` | **PASS** | Configless auto-scan toy repo: rc 0, status `passed`, `configured_command` exactly `["python3", "-B", "-m", "unittest", "discover", "-q"]`, after tests ran 1 test with 0 failures/errors/skipped, and `.naroth.json` was not created. Test mutations `core_autoscan_implicit_off` and `config_implicit_layout_off` are both killed by `test_auto_scanned_repo_without_config_uses_default_and_runs_task` and `test_implicit_config_uses_naroth_test_list_only_for_naroth_layout`. |

### New wrong edit near the G24 fix (confirmed defect)

- Fixture: `calc.py` with injected defect `def display_width(text): return len(text)`. Tests assert `display_width("界") == 2` and `display_width("界a") == 3`. These are two examples with two distinct expected outputs.
- Real CLI result (`--level MAX --full-access --plain --json`): rc 0, `status=passed`, strategy `example-repair`, changed only `calc.py`, diff `return len(text)` -> `return len(text) + 1`, after tests ran 2 tests with 0 failures/errors/skipped, original checkout unchanged.
- Independent check on the edited work copy: `display_width("a")` returns **2** (should be 1), and `display_width("界界")` returns **3** (should be 4). The edit passes both gathered tests but is wrong for other inputs.
- Cause: the guard checks that two expected outputs are distinct but does not require examples that distinguish the real width behavior from a constant `+1` offset; both examples contain exactly one wide character. The hidden holdout `H11` reproduced the same failure. This is a remaining wrong-edit path near the G24 guard.

## Own mutation probes

Ran 32 focused mutations one at a time on a disposable copy `.mut_cli` with the source restored after each mutation; each focused test used `python3 -B -m unittest discover -s tests -p test_naroth_cli.py -k <test> -q`. **29 killed, 3 survived.**

| Surviving mutation | File and line | Focused test | Why it survived |
| --- | --- | --- | --- |
| Disable the permission-bit check `if (info.st_mode & 0o222) == 0:` -> `if False:` | `naroth/naroth_cli/core.py:127` | `test_hardening_read_only_file_and_repo_fail_clearly_without_partial_edit` (line 6872) | The fallback `if not os.access(path, os.W_OK):` at `core.py:129` still reports "not writable by current user"; the resulting error still contains "read-only", "calc.py", and "no files were changed", so the test passes. Defense-in-depth preserved the behavior, but the test does not pin the permission-bit diagnostic. |
| Change wide-character width from `return 2` to `return 1` in `_char_width` | `naroth/naroth_cli/theme.py:125-126` | `test_hardening_wide_non_ascii_and_long_lines_align_panels_and_keep_plain_clean` (line 7099) | The test measures box rows and assertions with the same mutated `theme._display_width`; padding and assertion stay self-consistent at computed width 80, and `"修复" in stdout` still passes. Actual terminal display widths are wrong. |
| Change `VERSION = __version__` to `"0.0.0-audit"` | `naroth/naroth_cli/theme.py:29` | `test_terminal_ui_polish_rendered_banner_prompt_voice_and_version_all_levels` (line 3527) | The test builds expected strings with `theme.VERSION` itself, so changing the constant changes both actual and expected output; it does not pin the real version. |

Killed mutations covered: G24 wrap guard forced true; mixed-raise blocking; missing-branch already-pass report; annotated signature preservation; direct-target `Show the check results` regex; default-value runtime zero; exception-conflict guard; dict gate; empty-branch guard; scan cap 400 -> 80 (both `test_hardening_many_files_scan_cap_is_reported_and_refuses_honestly` and `test_native_planner_module_qualified_targets_and_full_repo_scan` killed); stale-text check; statement-limit constant; comparison gate; f-string gate; `unicodedata` attribute gate; `assertIn` gathering; skipped-reason reporting; both relative and edit symlink checks; interrupt exit 130 -> 1; runner killed-exit branch; Simple greeting; `sanitize_text`; Simple step marker; prompt level name; step row label; auto-scan implicit fallback; implicit Naroth layout check; and `_pad_visible` padding.

## Hidden holdout

Eleven hidden tasks were kept in workspace-only audit tooling and never given to the CLI worker or target branch. They ran against the final tip with the real interactive launcher (`./bin/naroth --level MAX --full-access --plain`, direct-unsandboxed runner):

- **Pass: 4** — `H01` operator repair, `H02` increment repair, `H04` missing `math` import, `H07` f-string argument swap.
- **Honest abstain: 6** — `H03` comparison boundary, `H05` argument addition, `H06` missing empty branch, `H08` conflicting examples, `H09` already-correct missing branch, `H10` single-example width guard.
- **Blocked: 0**
- **Fail: 1** — `H11` two-example width wrong edit (`len(text)` -> `len(text) + 1`), the same new defect described above.

Test execution: for the 4 passes and 1 fail, the CLI actually ran baseline tests (baseline failed) and after tests (`after passed`, `ran=1` for each pass and `ran=2` for `H11`, `failures=0`, `errors=0`, `skipped=0`), and an independent rerun on each work copy exited 0. For the 6 abstains, no tests ran inside the CLI (`tests.baseline.status=not_run`, `tests.after.status=not_run`); those runs changed nothing and left the original checkout clean. All holdout reports had `level=MAX` and `full_access.enabled=true`; the 5 that executed tests used `direct-unsandboxed`.

## Launch, level memory, `/level`, and voice checks

- **Launchers:** `./bin/naroth --help` and `./bin/Naroth --help` both rc 0 with byte-identical usage; `Naroth -> naroth`.
- **Interactive sessions:** launched as `naroth` and `Naroth` with temporary `HOME` (outside the Git workspace):
  - Session 1 (`naroth --level Simple`): greeting and prompt use Simple; `/level` shows `level: Simple`; `/level Super` switches to Super and shows `level: Super`.
  - Session 2 (`Naroth`, no `--level`): starts in saved level Super (`level: Super`, prompt `OMNIVARETH [Super]`).
  - Session 3 (`Naroth --level MAX`): starts in MAX.
  - Session 4 (`naroth`, no `--level`): starts in saved level MAX (`level: MAX`, prompt `OMNIVARETH [MAX]`).
  - State file: `{"level": "MAX"}` at `.naroth/state.json` with mode `0o600`. All sessions exited 0 without traceback.
- **Five level voices (auto-scan repo):** Simple, Smart, Super, Ultra, and MAX each returned rc 0, showed the exact level greeting, the matching `NAROTH // <level>`/`OMNIVARETH // LEVEL <level>` label, prompt `OMNIVARETH [<level>] >`, selected the toy repo automatically, created no `.naroth.json`, and printed no traceback. Greetings matched: Simple "Hello. Naroth is ready. Type /help or give me a task."; Smart "Hi there! Naroth here. Tell me what you'd like to fix, or type /help to see the commands."; Super "Hey, Naroth here. Give me the task and I'll take a look, or hit /help for the command list."; Ultra "Hello. Naroth is ready. State the task, or use /help for the available commands."; MAX "MAX IS ONLINE. GIVE ME THE TASK AND WE'LL GO FULL SEND."
- **Five level voices (empty folder, no repo):** all five returned rc 0 with exact level greeting and prompt, no traceback.
- **Auto-scan reply/configless run:** no `.naroth.json` created; configless task run used default command `["python3", "-B", "-m", "unittest", "discover", "-q"]`, passed after 1 test with 0 skipped, and selected the auto-scanned repo.

## Unverified items and limits

- The exact 36-prompt real-code probe was not independently rerun because its fixture commits/harness are not tracked; only the 55-case audit and 30-case generalization probe were independently rerun.
- Stale-text rejection was verified through tests and the mutation probe, not a live concurrent race.
- The mutation set is targeted, not exhaustive; the three survivors above are the ones found.
- The hidden holdout is a sample of 11 tasks, not exhaustive grammar coverage.
- The first intermediate hash in the request was invalid; the actual `f425f1e...` object was audited instead.
