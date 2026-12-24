# Laptop coding CLI hidden holdout audit at `226b783`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout)
- Exact commit tested: `226b783c3f9bb6342ee8ee094cba09796de789d4`
- Remote tip confirmed by `cloud_git fetch` and GitHub `refs/heads/work/laptop-coding-cli`: `226b783c3f9bb6342ee8ee094cba09796de789d4`
- The earlier run on `9b62144` was repeated after the docs-only commit `226b783` moved the tip. Results below are from `226b783`.

## Holdout result

Ten hidden toy-repository tasks ran locally in fresh temporary repositories. The hidden task definitions were kept out of this repository and were deleted after the audit. Each repository had a real unittest test and `.naroth.json` with `["python3", "-B", "-m", "unittest", "-q"]`.

Each task ran through the real interactive launcher from its toy repository root:

```bash
./bin/naroth --level MAX --full-access
```

No `--allow-tests` flag and no sudo were used. Full access ran tests directly as the normal user with a printed warning.

| Classification | Count |
| --- | ---: |
| pass | 8 |
| abstain | 2 |
| blocked | 0 |
| unsupported (in-scope task) | 0 |
| tests skipped | 0 |
| fail | 0 |

For all 8 passing tasks:

- Baseline tests failed on the original code, and after-edit tests passed with `ran=1`, `failures=0`, `errors=0`, and `skipped=0`.
- A separate re-run of the configured command on a disposable copy of each edited work copy also passed with `Ran 1 test`, `OK`, and 0 skipped.
- The actual diffs matched the required changes, and `changed_files` matched the expected files.
- The original toy checkout kept the same HEAD, branch, clean status, and file hashes.
- Reports showed `level=MAX`, `allow_tests_flag=false`, `runner=direct-unsandboxed`, `full_access.enabled=true`, `root_requested=false`, and `run_as_root=false`.

The 8 passing tasks covered operator, off-by-one, and comparison example repairs; missing stdlib import insertion; multi-file function rename; helper extraction; a nonzero zero-divisor guard; and symbolic list wording.

For both abstain tasks, the CLI returned `status=planner_failed` with no changed files and an empty diff. One was an unsupported multi-statement async conversion; the other had conflicting task and repository examples. The original checkouts stayed unchanged, no tests were run in those runs, and no fake pass was reported.

## Prior CLI defect recheck

On `226b783`, six capability questions with an optional `naroth` suffix produced 0 run directories and 0 task-run markers. The suffix handling fixed at `9b62144` held.

## Confirmed defects

No defects were confirmed at `226b783c3f9bb6342ee8ee094cba09796de789d4`. The CLI branch was not modified.
