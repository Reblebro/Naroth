# CLI batch 20 audit — `fd2a2e5`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/laptop-coding-cli` was not edited or pushed. Static review used a detached worktree at the exact commit; focused tests, holdout, and edge-case checks ran against that exact worktree and left it unchanged.

## Exact commit and diff scope

| Field | Value |
| --- | --- |
| Branch | `work/laptop-coding-cli` |
| Exact commit | `fd2a2e5716d08b7b32faa8d3ddd19147ec7c9f76` |
| Parent | `6a84bf715f80efae0570ce163754d9fadb2e02d6` |
| Subject | `Widen bounded automatic repository discovery` |
| Tree | `0ade8f44d9716abb5f95dca60e99803b91906487` |
| Diff | 4 files, +369 / -35 |
| Verdict | **FAIL** (nearest-first ordering and common-folder depth failures below) |

| File | Insertions | Deletions |
| --- | ---: | ---: |
| `collaboration/laptop-coding-cli.md` | 4 | 2 |
| `naroth/naroth_cli/__main__.py` | 1 | 1 |
| `naroth/naroth_cli/chat.py` | 147 | 31 |
| `naroth/tests/test_naroth_cli.py` | 217 | 1 |
| **Total** | **369** | **35** |

The commit changes discovery and `/repo` help text plus documentation and tests. It adds `MAX_SCAN_PARENTS = 4` and `MAX_SCAN_ENTRIES = 300`; `MAX_SCAN_DIRS = 300` and `MAX_SCAN_REPOS = 50` remain. Keyword scoring and selection code in `chat.py` (`task_keywords`, `repo_keyword_score`, `choose_repo_for_task`) is unchanged. The `/repo` command handler is unchanged.

## Reproduced discovery failures

These were reproduced against the exact commit with small Git repositories and direct calls to `chat.scan_repos` and `ChatSession`:

1. **Nearest-first ordering fails for a direct home child versus a common-folder descendant.** With an empty cwd, a direct home repo `home/zeta-home`, and a repo at `home/code/alpha-code`:
   - `scan_repos(home=home, cwd=empty_cwd)` returned `[home/code/alpha-code, home/zeta-home]`.
   - `ChatSession(home=home, cwd=empty_cwd)` selected `home/code/alpha-code`, not the nearer immediate home child `home/zeta-home`.
   - Cause: `scan_dir(home, common_children=True)` walks home entries in alphabetical order and recurses into `code` at its sorted position, appending deeper common-folder repos before later direct home entries. This contradicts the requirement and documentation that candidates are ordered nearest-first and that startup picks the nearest candidate.
2. **Common-folder scanning goes deeper than immediate children.** With `home/code/sub/nested-code` as a repository:
   - `scan_repos` returned `home/code/alpha-code` and `home/code/sub/nested-code` (grandchild under the common folder `code`), along with the other candidates.
   - Cause: common folders are scanned with `depth=1`; non-repo children at depth 1 recurse with `depth=0`, and that scan still lists entries and adds their repo children. This is two levels below the common folder, not an immediate-child scan. The parent `6a84bf7` had the same depth recursion, so this is pre-existing behavior; the new commit's documentation and this batch requirement describe an immediate-child scan of common folders.

## Other checks that passed

- **Upward walk bounds:** a repo at exactly 4 parents above cwd was found; a repo at 5 parents was not found (`_cwd_repo` returned `None`, `scan_repos` returned `[]`). With home nested inside an outer repo, `_cwd_repo` returned `None` at the home boundary and `ChatSession` reported `STATE needs-repo` without leaking the outer repo.
- **Immediate cwd and home children:** a cwd sibling repo was returned first; a home direct child and a home/code repo were found. `scanned` included home and `home/code`. Failure details for ordering/depth are above.
- **Skip rules:** hidden repos (`.hidden-repo`, `.hidden-home`), `node_modules`, `venv`, and `Downloads` repos were skipped. Symlinks in cwd and home (including a symlink to an outside repo, a symlink in `home/code`, and a directory symlink loop) were skipped.
- **Shared 300-entry cap:** with 200 entries in cwd and 200 in home and a counting `os.scandir` wrapper, exactly 300 entries were yielded in total and the scan returned no repos. With 300 entries in cwd filling the cap, a repo in home was not listed or returned. With 300 sorted files before a late repo in the same cwd, the cap stopped at 300 yielded entries before the repo and returned no repos.
- **Permission errors:** as non-root, an unreadable home common folder (`chmod 000`) and an unreadable cwd did not raise; scanning continued and found a readable home repo.
- **Home containment:** a symlink in home to an outside repo was skipped. A normal `.git` directory placed in home whose `core.worktree` made `git rev-parse --show-toplevel` resolve to an outside worktree was also skipped by `scan_repos`; the outside target was not returned. A repo in a cwd child outside home was discovered, which matches the documented allowance for cwd walk/children.
- **`.git` file (linked worktree):** a real linked worktree with a `.git` file was skipped by both `_cwd_repo` and `scan_repos`. Explicit `core.resolve_repo` refuses it with `target repository must use a normal .git directory; linked worktrees are not supported`, matching the documented refusal at `collaboration/laptop-coding-cli.md:514`. It is not treated as a candidate.
- **Remembered repo preference:** with order `[cwd/near-repo, home/remember-repo]`, `_pick_startup_repo` returned `home/remember-repo` when remembered; `choose_repo_for_task` also preferred the remembered repo for the matching task.
- **No-repo reply at all five levels:** the focused five-level test and holdout UX11–UX15 passed for Simple, Smart, Super, Ultra, and MAX.

## Focused tests, holdout, and checks run

Seven new focused tests in `naroth/tests/test_naroth_cli.py`:

- `test_chat_auto_scan_walks_up_to_nearest_repo_and_caps_parents`
- `test_chat_auto_scan_walk_stops_at_home_boundary`
- `test_chat_auto_scan_checks_immediate_cwd_and_home_children`
- `test_chat_auto_scan_skips_hidden_skip_dirs_and_symlink_loops`
- `test_chat_auto_scan_caps_entries_visited_across_cwd_and_home`
- `test_chat_auto_scan_remembers_repo_and_slash_repo_overrides`
- `test_chat_auto_scan_no_repo_reply_each_level_after_widening`

Focused run at `fd2a2e5`:

```text
Ran 7 tests in 6.178s
OK
exit code: 0
```

- Two existing auto-scan tests were also run: `test_chat_auto_scan_single_repo_autopicks_shows_status_and_runs_task` and `test_chat_auto_scan_multiple_repos_keyword_pick_and_last_repo_memory`: `Ran 2 tests in 4.852s`, `OK`, exit `0`.
- 64-case holdout (`python3 -B audit_holdouts/laptop_cli_next_holdouts.py --checkout .audit-cli-fd2a2e5`): `cases=64 pass=42 honest_abstain=22 unsupported=0 blocked=0 fail=0`, exit `0`. UX01–UX15 passed, including auto-scan single/multiple keyword/memory and all five no-repo voices. Target checkout HEAD, status, and diff stayed unchanged.
- Static test method count in `naroth/tests/test_naroth_cli.py` is 243, matching the documentation's batch 20 claim (`236` from batch 19 plus `7` new).

## Unverified / limits

- The full 243-test CLI suite, regression gate, and full-suite run were not rerun in this audit; only the 7 focused tests, 2 existing auto-scan tests, and the 64-case holdout were executed. The 243 test-method count was checked statically.
- Edge-case checks were an ad hoc script of direct `scan_repos`, `_cwd_repo`, `ChatSession`, and temporary Git repositories; they were not added to the repository.
- Real TTY rendering and animation were not checked; this commit only changes discovery, help text, docs, and tests.
- No target-branch edit, merge, deployment, or push was done.

## Fetched tips

Last checked 2026-12-19 after the audit via the GitHub branch API; no newer commits were present:

- `work/laptop-coding-cli`: `fd2a2e5716d08b7b32faa8d3ddd19147ec7c9f76` (audited here; no CLI batch 21 pushed).
- `work/suite-doctor`: `1456f7a65ba1f6c9b840c15b37120b6c559b579f` (round 26; audited separately; no round 27 pushed).
- `work/selfdev-champ`: `d839946a3f90e65584ac86f695085db2d3e1c8be` (unchanged; previously audited; no next kind pushed).
- `freebuff/acorn-wildcard-shadowing`: `d30f6cecdd00ef7ff8e723aa2e3bcf9767b40561` (unchanged; no Acorn closeout commit pushed).
