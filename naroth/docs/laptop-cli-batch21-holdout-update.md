# CLI holdout expansion — discovery and batch 21

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. The holdout file `audit_holdouts/laptop_cli_next_holdouts.py` was updated only on this branch; no target branch was edited or pushed. The holdout remains hidden from the CLI worker.

## Cases added

The harness now has **81 cases**: the original 64 cases are unchanged, plus 7 repository-discovery cases and 10 batch 21 UI/TTY cases.

### Repository discovery cases (`DISC01`–`DISC07`)

- `DISC01_home_direct_before_common_nearest`: empty cwd with direct home repo `home/zeta-home` and common-folder repo `home/code/alpha-code`; expects the direct home child to be selected at startup.
- `DISC02_common_folder_immediate_only`: only `home/code/sub/nested-code` exists as a repo; expects no repo because common-folder scanning must stop at immediate children.
- `DISC03_four_parent_limit`: repo at exactly 4 parents is found; repo at 5 parents is rejected.
- `DISC04_stop_before_home`: home nested inside an outer repo; upward walk stops at home, reports no repo, leaks no outer path, and writes no `.naroth` state under the unsafe home.
- `DISC05_shared_entry_cap_truncation`: 299 cwd entries plus one home repo finds the repo at entry 300; 300 cwd entries fill the shared cap so the home repo is never listed or returned.
- `DISC06_symlink_loop_skipped`: directory symlink loops and symlinks to an outside repo in cwd and home/common folder are skipped without hangs or crashes.
- `DISC07_no_repo_reply_all_levels`: Simple, Smart, Super, Ultra, and MAX all show the no-repo voice reply with scanned home and `home/code` locations and no task run.

### Batch 21 UI/TTY cases (`B21_01`–`B21_10`)

- `B21_01_help_status_simple` through `B21_05_help_status_max`: `/help` lists `/repo`, `/level`, `/status`, `/help`, `/exit`; `/status` shows level, repo path, how the repo was chosen, and an empty last-task field before any task; output is clean plain text.
- `B21_06_status_sources_and_task`: `/status` reports an explicit `--repo` choice, a cwd choice, and an auto-scan choice; after a real passing task, `/status` shows a passed last-task summary.
- `B21_07_plain_fallback_rules`: non-TTY pipe, `--plain`, `NO_COLOR=1`, and `TERM=dumb` all use clean plain fallback with no ANSI escapes, no carriage returns, and working `/help` and `/status`.
- `B21_08_tty_gate_injected_fake`: a Python probe injects fake TTY stdin/stdout streams and a fake `readline` module. Fake TTY with normal environment enables readline history/completion setup; plain, `NO_COLOR`, `TERM=dumb`, and non-TTY keep readline setup off. No real terminal is used.
- `B21_09_missing_readline_plain`: runs the CLI under a `sitecustomize` import blocker that makes `import readline` fail; plain piped `/help`, `/status`, and `/exit` still work without traceback or ImportError.
- `B21_10_help_status_voice_distinct`: `/help` and `/status` content is distinct across all five level voices after normalizing level names and repo paths.

## Baseline run on batch 20 (`fd2a2e5`)

Command:

```text
python3 -B audit_holdouts/laptop_cli_next_holdouts.py --checkout .audit-cli-cur
```

Result on `fd2a2e5716d08b7b32faa8d3ddd19147ec7c9f76`:

```text
SUMMARY: cases=81 pass=49 honest_abstain=22 unsupported=0 blocked=0 fail=10
OK target-checkout-unchanged: HEAD/status/diff unchanged
```

- All original 64 cases still passed or honestly abstained (no failures).
- Discovery: `DISC01` and `DISC02` failed as expected, pinning the two batch 20 failures; `DISC03`–`DISC07` passed.
- Batch 21 cases: `B21_01`–`B21_06`, `B21_08`, and `B21_10` failed on the old commit because `/status` did not exist and readline gating/voice content did not exist; `B21_07` and `B21_09` passed because clean plain fallback and missing-readline plain input already worked.

## Status against batch 21

No batch 21 or batch 20 fix commit was pushed on `work/laptop-coding-cli` at the last check; its tip remained `fd2a2e5716d08b7b32faa8d3ddd19147ec7c9f76`. The batch 21 cases are therefore not yet verified against a batch 21 implementation.

## Unverified / limits

- The batch 21 cases check required observable content and behavior, not exact undocumented wording; if the batch 21 implementation uses different command wording, those cases may need a wording alignment while preserving the required behavior.
- The expanded holdout was not run against a fixed discovery or batch 21 commit in this job because no newer CLI commit was present.
- No other branch was edited or pushed.
