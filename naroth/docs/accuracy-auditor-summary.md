# Accuracy auditor handoff

- Branch: `work/accuracy-auditor`
- Base: `da71b3e`
- HEAD before initial handoff: `ee31dca`
- HEAD when results below were re-run: `2c6f3b5`
- Review branch audited: `review/acorn-wildcard-shadowing` at `63ffe56`

## Test results

Full suite command:

```bash
cd naroth && python3 -m unittest discover -s . -t . -p 'test_*.py'
```

Result: `Ran 1009 tests in 21.371s`, `FAILED (errors=12)`.

Counts: 997 passed, 0 failed, 12 errors, 0 skipped.

The 12 errors are not caused by this branch:

- 3 errors are missing generated model files: `neural76-output/digit-brain.pt`, `neural77-output/router.pt`, and `trained76/digit-brain.pt`. These affect `test_neural76`, `test_neural77`, and `test_reason81_weights`.
- 9 errors are in `test_selfdev_import97.py`. That test needs CLI arguments `--artifact --source --digest`; `ART`, `SOURCE`, and `DIGEST` are undefined under unittest discovery. The file is unchanged on this branch and has been CLI-only since migration commit `acb221b`.

Passing commands:

```bash
cd naroth && python3 -m unittest discover -s tests -v
# Ran 154 tests, OK

cd naroth && python3 -m unittest $(git -C .. diff --name-only da71b3e..HEAD -- 'naroth/test_*.py' | sed 's#naroth/##; s#\.py$##' | grep -vE 'test_(neural76|neural77|reason81_weights)$')
# Ran 362 tests, OK

cd ios-companion && python3 -m unittest discover -s tests -v
# Ran 93 tests, OK (skipped=4)

python3 -B naroth/audit_review_branch.py <review-checkout>
# On 63ffe56: 19 PASS, 0 FIXED, 0 ERROR
```

## Behavior changes the owner must know

- Owner-only permissions: state and update directories, and SQLite database files, must be owned by the current user and must not be group- or world-accessible. Symlinked databases and loose directories are refused (`b34702b`). Existing loose files need a permission fix or migration.
- Stricter review and import evidence: full review receipts and unique advancing chain records are required. Chain records must use the mutation backend, include a waypoint checkpoint, and include valid digests. Review records must match the archived record (`090eb18`).
- Release updater: only the announced version tag is staged. Downloads require an expected SHA-256 digest and size. API endpoints are validated. Git source fetches allow HTTPS only, verify TLS, and disable redirects (`ffbc1c0`, `48ff3c7`).
- Wiki: GET requests are read-only. A missing database is not created, and a legacy database is not changed by schema setup (`e3d5b7c`). The local wiki requires the exact loopback `Host` header; other hosts get HTTP 403 (`b5e7677`).
- Phone clear: confirmation must be boolean `true`. Integer `1` is refused (`4e40617`).
- Version identity: server and JavaScript version constants are parsed exactly. Comments cannot satisfy the check. Bundled manifest hashes were updated (`34d515b`).
- Build logs: symbolic-link build logs are refused (`068fead`).
- Logical source names: empty, dot, parent, slash, backslash, and NUL names are refused (`34408f9`).
- Handoff evidence: archived plans with files outside the fixed source, test, and helper scopes are refused (`ea03a47`).
- Archive extraction: the speed benchmark and Atlas/refinement demos reject unsafe paths, non-regular entries, and over-limit counts or bytes (`79cfff8`, `4fcde92`).
- Subprocess environment: the evolve worker, Docker CLI, and native workshop launcher get minimal environments. Host tokens and daemon overrides are not inherited (`c6713b3`, `6ba07ff`).
- Code gate: hardcoded example tables are rejected. Owner-controlled extra cases are added and literal tables in table branches are bounded (`6ee60b2`, `2c6f3b5`).
- Verification gates: missing or malformed suite results, mismatched probe evidence, fake receipt metadata, stale or non-passing summaries, skipped tests, repair plans that target tests, and code-agent edits to tracked tests are refused (`476caa1`, `e5dead2`, `ab9eee9`, `59a989f`, `e22fc1c`, `076ce76`).
- Test-only commits strengthen assertions and do not change production behavior (`1476f1c`, `09c851c`, `82bfebc`, `a32c5ad`, `a2a5989`, `3de195c`, `d1595a4`, `a202009`, `0ba85e3`).

## Open items

- The full suite still has 12 errors from missing generated model files and the CLI-only `test_selfdev_import97.py`. Neither is caused by this branch. Generate the model files or run that test with its required arguments for a clean full-suite run.
- Review branch `63ffe56` still has all 19 audited holes. Acorn Dev owns those fixes. Re-run `audit_review_branch.py` after the fixes; use `--require-fixed` to fail while any hole remains.
- No push, merge, deploy, secrets, or owner data changes were made.

## Commits on this branch

| Commit | Subject | Fix |
| --- | --- | --- |
| `6ee60b2` | Reject hardcoded example tables in the code gate | Code gate rejects hardcoded example tables; adds owner-controlled extra cases and bounds literal tables. |
| `476caa1` | Require complete suite results before verifying a candidate | Missing or malformed suite entries become infrastructure failures. |
| `e5dead2` | Validate probe evidence and receipt metadata in evolution checks | Rejects mismatched probe sets, missing partitions, and fake receipt metadata. |
| `ab9eee9` | Require a fresh passing summary for supervisor completion | Blocks completion when `summary.json` is missing, corrupt, stale, or not passing. |
| `59a989f` | Reject skipped tests in local verification watchdog | Skipped tests no longer count as passing. |
| `e22fc1c` | Stop repair planners from targeting test files | Repair planners refuse test-file targets. |
| `076ce76` | Protect existing tracked test files from code agent edits | Code agent cannot edit existing tracked test files. |
| `090eb18` | Require full review receipts and advancing unique chain records | Review and import require full receipts and unique advancing chain records. |
| `ffbc1c0` | Refuse unannounced release versions and unverified downloads | Only the announced tag is staged; downloads require expected digest and size. |
| `4e40617` | Require boolean true for phone-clear confirmation | Rejects non-boolean confirmation values such as integer `1`. |
| `34d515b` | Verify release version constants instead of substrings | Parses exact version constants; comments cannot satisfy identity checks; updates manifest hashes. |
| `068fead` | Reject symbolic-link build logs | `build_report.read_log` refuses symlink logs with `O_NOFOLLOW`. |
| `34408f9` | Reject empty and parent logical source names | `repo_path` refuses empty, dot, parent, slash, backslash, and NUL names. |
| `e3d5b7c` | Keep wiki requests read-only | Wiki GET uses a read-only SQLite connection and skips schema creation. |
| `b34702b` | Require owner-only state, update, and database files | Refuses loose or linked directories and databases; creates private SQLite files and directories. |
| `ea03a47` | Restrict handoff evidence to fixed archived scope | Rejects archived plans with files outside the fixed source, test, and helper scopes. |
| `b5e7677` | Require loopback Host on local wiki | Returns 403 when the `Host` header is not the exact loopback address and port. |
| `48ff3c7` | Reject option-like release API endpoints and pin Git checks | Validates endpoints before `gh api`; disables Git redirects, requires TLS verification, and allows HTTPS only. |
| `79cfff8` | Bound archive extraction in speed benchmark | Refuses parent paths, non-regular members, and oversized ZIP entries before writing. |
| `c6713b3` | Clear inherited environment for worker and Docker processes | Passes a minimal environment to the evolve worker and Docker CLI. |
| `4fcde92` | Bound archive extraction in Atlas and refinement demos | Refuses over-limit member counts, total bytes, unsafe paths, and non-regular entries. |
| `6ba07ff` | Give native workshop subprocess a minimal environment | Passes only basic runtime settings to the local launcher. |
| `1476f1c` | Tie policy constants to real endpoint and scope behavior | Tests now exercise endpoint and scope behavior, not only constants. |
| `09c851c` | Assert report privacy tests inspect real summaries | Privacy tests require real summaries, not empty or minimal reports. |
| `82bfebc` | Assert no-execution, gate, and synthesis test results | Tests now assert results instead of ignoring or skipping assertions. |
| `a32c5ad` | Fix repair fixture order and assert a verified neural repair | Fixes swapped fixture arguments; the conditional no longer passes when no repair is found. |
| `a2a5989` | Assert real symbolic and session candidate evidence | Requires the symbolic candidate to exist and at least one passing repair row. |
| `3de195c` | Require sampled data tests to assert nonempty batches | Loops fail when generators return no rows. |
| `d1595a4` | Require all composition score groups with nonzero transitions | Empty score maps and zero totals cannot pass the exact-trace loop. |
| `a202009` | Assert exact persisted router counts and totals | Replaces a loose threshold and checks that the report has all 15 examples. |
| `0ba85e3` | Require a valid route before checking rejection paths | Prevents always-abstaining behavior from passing corrupted-weight and digest tests. |
| `ee31dca` | Add reusable review-branch audit script | Adds the 12-case audit script for review-branch findings. |
| `fdcecc4` | Add service and revocation audit cases | Expands the audit script to 19 cases covering service evidence, heartbeat and done rows, revocation crash window, and the user-site Torch owner check. |
| `38a3ed2` | Fail native growth publish when capability gate fails | Stops publishing native growth artifacts when the capability gate fails. |
| `87e30fc` | Use current repository in workflow artifact downloads | Updates workflow artifact downloads from the old repository name to the current repository. |
| `d0299b0` | Only approve language checkpoints after successful v87 run | Restricts language checkpoint approval to successful v87 runs. |
| `2c6f3b5` | Scope literal-table cap to table branches, not arithmetic constants | Applies the literal-table cap only to table branches, not arithmetic constants. |
