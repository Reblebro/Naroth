# Worker 6 round 22 audit — `c53446c`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. No target branch was edited, merged, or pushed. Target work was done in a fresh detached worktree at the exact commit and in a disposable archive copy for shell tests and mutants.

## Verdict

| Branch | Exact commit | Parent | Diff scope | Verdict |
| --- | --- | --- | --- | --- |
| `work/suite-doctor` | `c53446cca4cbede1767ab11036e50c5a3ff0754c` | `cb896a363ed9ffb149fe9ffcc83596aa7df70e9c` | 2 files, +945/-4 | PASS |
| `work/selfdev-champ` | No new commit | Tip `67d27f69f25320c0ceb0d8d09e34d957594960fa` | — | No new commit after `67d27f6` to audit |
| `work/laptop-coding-cli` | No new commit | Tip `03241f2b45d5078a89e3e7982a45141d24674b85` | — | No new commit after `03241f2` to audit |

Worker 9 and the CLI were fetched again during this job. The Worker 9 boolean-operator work and CLI batch 17 were not pushed. Only Worker 6 round 22 was new and audited.

## Worker 6 diff scope — `c53446cca4cbede1767ab11036e50c5a3ff0754c`

Subject: `Round 22: sweep all shell scripts with 63 killed mutants`.

Per-file changes from parent `cb896a3…`:

- `ios-companion/tests/test_shell_scripts.py`: +791/-0
- `naroth/docs/suite-doctor-mutation-record.md`: +154/-4
- Total: 2 files, +945/-4.

The commit changes no production shell scripts and no production Python code. It adds shell-script tests and records the round 22 mutation results.

## 63 recorded mutants checked against committed source

- All 63 round 22 rows were checked against the exact committed files and the record table. The 63 IDs are unique and cover all 9 tracked `.sh` files: root `install.sh`, `setup_desktop.sh`, `setup_updates.sh`, `setup_verification.sh`; `naroth/install.sh`, `naroth/setup_desktop.sh`, `naroth/setup_updates.sh`, `naroth/setup_verification.sh`; and `ios-companion/install_service.sh`. There are 7 rows per script.
- Every stated old span matches the committed source at the stated lines. Sixty-two match literally; `R22-NI-01` matches after newline interpretation. `R22-SV-07` uses the literal backslash-`n` span as committed. Each old span is unique in its file, and no old span equals its new span.
- Every mutated script passes `/bin/bash -n`. All 63 rows are recorded as `KILLED`.
- The running total table lists **92 distinct modules and 588 mutants**. The parent `cb896a3` table listed 83 modules and 525 mutants, so round 22 adds 9 modules and 63 mutants. The 9 module paths in the new rows are exactly the 9 tracked shell scripts.

## New shell tests and host safety

`ios-companion/tests/test_shell_scripts.py` adds 19 tests. Inspection found that the tests run on temporary copies and do not modify the real checkout or host service state:

- Each test uses `tempfile.TemporaryDirectory`, copies scripts or small fixture files into it, and uses a temporary fake `HOME` and controlled `PATH`.
- The controlled `PATH` uses symlinks to needed coreutils plus recording stubs for `systemctl`, `gh`, `dropbox`, `xdg-open`, `xdg-user-dir`, and `python3`. No real systemd, GitHub CLI, Dropbox, opener, or user home is invoked.
- `install_service.sh` tests run real Python only against the disposable copy, with the loopback probe stubbed.
- Running the focused tests in a disposable archive copy left the target worktree clean.

## Focused tests and mutant sample

Ran at the exact commit in a disposable copy created with `git archive`:

- `python3 -m unittest tests.test_shell_scripts` from `ios-companion/`: **19 tests passed in 2.044 s** (`exit 0`).
- A 15-mutant sample across all 9 scripts was applied one at a time and checked with the focused shell tests: **15/15 killed**. Every mutated file was restored and matched its before hash; the copy was clean afterward.
- Sample IDs: `R22-install.sh-01`, `R22-setup_desktop.sh-03`, `R22-setup_updates.sh-04`, `R22-setup_verification.sh-05`, `R22-SV-03`, `R22-SV-07`, `R22-SU-01`, `R22-SU-04`, `R22-SD-04`, `R22-SD-07`, `R22-NI-02`, `R22-NI-06`, `R22-IS-02`, `R22-IS-04`, `R22-IS-07`.

## Unverified / limits

- The full 1461-test suite was not rerun, as instructed. Only the 19 focused shell tests and the 15-mutant sample were executed.
- All 63 rows were checked statically against source/record and `/bin/bash -n`; only the 15 sample mutants were applied and executed here. The record's other 48 `KILLED` results were not independently re-run.
- Worker 9 and CLI had no new commits, so no new Worker 9 or CLI commit audit was done in this job.
