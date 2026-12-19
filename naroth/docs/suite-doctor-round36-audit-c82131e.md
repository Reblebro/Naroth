# Suite-doctor round 36 audit — `c82131e`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/suite-doctor` was not edited or pushed. Review used a detached worktree at the exact commit; gate behavior was checked in temporary copies.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact audited commit | `c82131ee1122dcda5575771f192996a0ea3cee21` |
| Parent | `53c368bc3d27653545474eec682114ffd06255bd` (round 35) |
| Subject | `Run mutation record verifier from local verification self-check` |
| Diff | 3 files, +143 / -4 (`naroth/local_verification66.py`, `naroth/test_backlog_round8.py`, `naroth/test_local_verification66.py`) |
| Verdict | **PASS** — the local verification gate runs the record verifier, a broken record makes the gate fail for that reason, a restored record passes, and absent-record behavior is explicit |

No record file, production verifier, or documentation changed.

## Gate behavior checked

`naroth/local_verification66.py` adds `mutation_record()` to the verification report and makes `main()` return 1 when `mutation_record` status is `fail`. `mutation_record()` looks for `docs/suite-doctor-mutation-record.md` and `tools/verify_mutation_record.py` under `ROOT`, runs the verifier with `--record` and `--root`, requires exit `0` and an `OK: ` summary, and records verifier failures as `status: fail`.

Independent gate audit in a temporary copy of the target worktree, with a dummy local HTTP server serving the website markers and a temporary HOME:

| Case | Gate exit | `mutation_record` result |
| --- | ---: | --- |
| Real record | `0` | `pass`: `OK: verified 1255 mutation rows, 179 modules, 1210 mutants, unswept production Python files: none` |
| Split `R34-SET-01` row | `1` | `fail`, `exit_code: 1`, summary `FAIL: 3 problem(s) ...`, problems include `line 3183: split row: mutation row must be one physical line starting and ending with '|'`; brain and website checks all passed |
| Record restored | `0` | `pass` with the same exact OK summary |
| Record absent, verifier present | `1` | `fail`: `FAIL: cannot read record ... No such file or directory` |
| Record and verifier both absent | `0` | `absent`: `mutation record and verifier not present; check not run`; existing default gate result is unchanged |
| Record present, verifier absent | `1` | `fail`: `mutation record verifier missing: ...` |
| Fake verifier tool | `0` | `pass`: `OK: fake verifier invocation`; the fake tool wrote a marker with `--record <record> --root <root>`, proving the gate really runs the tool |

In every failure case, brain and website checks passed, so the gate failure came from the mutation-record check.

## Diff scope against claims

- `local_verification66.py`: adds `mutation_record()`, includes it in `report()`, and returns 1 when it fails; absent when both files are missing is reported clearly and does not fail the default gate.
- `test_local_verification66.py`: adds `test_gate_fails_on_broken_record_copy_then_passes_when_restored` and `test_gate_reports_absent_record_and_fails_when_present_but_broken`; existing tests retained.
- `test_backlog_round8.py`: existing local verification entry test now lets the real verifier subprocess run while keeping its fake unittest and HTTP behavior.
- Commit message claims match observed behavior; no documentation file changed.

## Checks run

- `python3 -B -m unittest -q test_local_verification66`: **5 tests OK in 3.010 s**, exit `0`.
- `python3 -B -m unittest -q test_backlog_round8.LocalVerificationEntryTests`: **1 test OK in 0.173 s**, exit `0`.
- Independent gate audit script on a temporary copy covering all seven rows above: all assertions passed, exit `0`; brain returned `pass` with 30 tests and website checks returned `pass`.
- `git diff --check HEAD^ HEAD`: OK.
- Target worktree was not edited; temporary copies lived under `/tmp`.

## Not rerun / could not verify

- The full Naroth test discovery suite was not rerun; only the two affected modules/classes above and the gate cases were run.
- Real website pages at port 8766 were replaced by a dummy server serving the expected markers; no real website deployment or browser was tested.
- The verifier itself was not changed in this commit; its real-record check was run through the gate and its broken-record check used a split row.
- No target-branch edit, merge, or push was done.
