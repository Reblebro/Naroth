# CLI discovery fix audit — `5ed32b3`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/laptop-coding-cli` was not edited or pushed. This commit landed on top of the previously audited batch 21 commit `f7ad111`.

## Exact commit and diff scope

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Exact commit | `5ed32b37946f08ddcf555648edf4309a7023b845` |
| Parent | `f7ad11117ea705d7619d4e1210f54999f67dead0` |
| Subject | `Fix repo scan ordering and common folder depth` |
| Diff | 3 files, +62 / -7 |
| Verdict | **PASS** — full 81-case holdout has 0 failures; `DISC01`, `DISC02`, and all `B21_01`–`B21_10` pass |

Files: `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/chat.py`, `naroth/tests/test_naroth_cli.py`.

## Fix reviewed

- `scan_repos()` now defers common-folder candidates while walking home, scanning immediate home children first. Common folders (`code`, `src`, `projects`, `repos`, `dev`, `workspace`, `git`) are scanned afterward at depth `0`, so only their immediate children are considered, not grandchildren.
- Repositories are returned nearest-first in order: cwd upward, cwd children, home children, then common-folder children. The shared `MAX_SCAN_ENTRIES` budget and `MAX_SCAN_REPOS` cap remain in force across deferred scans.
- Two focused regression tests were added: `test_chat_auto_scan_direct_home_child_beats_common_folder_repo` and `test_chat_auto_scan_common_folder_checks_immediate_children_only`.

## Holdout run on the exact commit

Command:

```text
python3 -B audit_holdouts/laptop_cli_next_holdouts.py --checkout .audit-cli-5ed32b3
```

Result (exit `0`):

```text
SUMMARY: cases=81 pass=59 honest_abstain=22 unsupported=0 blocked=0 fail=0
OK target-checkout-unchanged: HEAD/status/diff unchanged
```

- **Discovery: all 7 pass**, including `DISC01_home_direct_before_common_nearest` (direct home child selected before common-folder descendant) and `DISC02_common_folder_immediate_only` (common-folder grandchild ignored).
- **Batch 21: all 10 pass**, `B21_01`–`B21_10`, covering level help/status, sources and last-task summary, plain fallback rules, fake-TTY readline gate, missing-readline plain path, and distinct voice content.
- Original 64 cases remain passing or honestly abstaining; no failures.

## Focused tests run

In `.audit-cli-5ed32b3/naroth`:

```text
python3 -B -m unittest -v \
  tests.test_naroth_cli.NarothCliTests.test_chat_auto_scan_direct_home_child_beats_common_folder_repo \
  tests.test_naroth_cli.NarothCliTests.test_chat_auto_scan_common_folder_checks_immediate_children_only
```

Result: **2 tests OK in 1.124 s**, exit `0`.

The detached worktree had a clean `git status` before and after the audit.

## Unverified / limits

- The full CLI test suite was not rerun at `5ed32b3`; the full 81-case hidden holdout and the two focused regression tests were run. Batch 21 focused tests (5 tests, OK) were run earlier on parent `f7ad111`.
- The holdout uses disposable temporary repositories, not real large home directories with thousands of entries.
- No target-branch edit, merge, or push was done.
