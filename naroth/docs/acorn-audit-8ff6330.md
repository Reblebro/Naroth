# Acorn final rebuild-proof audit — `8ff6330`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `freebuff/acorn-wildcard-shadowing` was not edited or pushed. Static review used a detached worktree; fresh-clone verification and tests ran in a fresh bundle clone at the exact commit.

## Exact commit and diff scope

| Field | Value |
| --- | --- |
| Branch | `freebuff/acorn-wildcard-shadowing` |
| Exact commit | `8ff6330a4c91bf3eeae9e7ae9b516534046edd71` |
| Parent | `d7b1df455db94a7a1f9e8a0c513ad1542b7686a4` |
| Subject | `Record fresh staged rebuild proof against corrected queue` |
| Final-commit diff | 4 files, +406/-854 |
| Branch changes since prior corrected-record audit `1ff07b7` | 4 commits, 7 files, +528/-888 |
| Verdict | **PASS** |

Final commit files:

| File | Insertions | Deletions |
| --- | ---: | ---: |
| `drain-record/README.md` | 119 | 13 |
| `drain-record/rebuild-results.json` | 82 | 114 |
| `drain-record/rebuild-stage-logs.json` | 152 | 724 |
| `naroth/docs/merge-readiness.md` | 53 | 3 |

Commits since `1ff07b7`:

- `3eb6997` Resolve rebuild script interpreter safely and build candidate from current tip: `drain-record/rebuild_drain.sh`, `naroth/test_drain_record.py`.
- `b91c042` Update rebuild verifier for corrected manifest and source-tip candidate: `drain-record/verify_rebuild.py`.
- `d7b1df4` Resolve relative rebuild output directory to absolute path: `drain-record/rebuild_drain.sh`.
- `8ff6330` Record fresh staged rebuild proof against corrected queue: proof files and docs above.

## Rebuild script, regression test, and verifier

### `drain-record/rebuild_drain.sh`

Verified interpreter resolution in the exact file:

- If argument 2 is supplied, it is the interpreter candidate.
- Otherwise it checks executable `$ROOT/naroth-test-venv/bin/python`, then sibling `$ROOT/../naroth-test-venv/bin/python`.
- Otherwise it uses bare `python3`, resolves it with `command -v --`, and fails with exit `2` if not found.
- Relative path candidates are converted to absolute paths; the final path must be executable.
- A bare name never resolves to `<clone>/python3`; it resolves through `PATH`.
- `d7b1df4` also canonicalizes the output directory to an absolute path after `mkdir -p`.

### Fresh-clone regression test

`naroth/test_drain_record.py` adds `test_rebuild_script_resolves_bare_python3_from_fresh_clone`:

- Creates an actual fresh clone from a bundle.
- Puts a fake `python3` first on `PATH`.
- Runs `rebuild_drain.sh` twice: with no Python argument and with explicit `python3`.
- Asserts exit `2`, `cannot import torch` in output, the fake interpreter path in output, and no `<clone>/python3` path in output.

### `drain-record/verify_rebuild.py`

- Defaults `--committed-record-commit` to `1ff07b7db7bfab39bc493114f8f30f86ffeb8616`, the corrected record commit.
- Loads the corrected committed manifest and compares all 200 entry IDs, targets, queue states, and reasons against rebuilt stages.
- Reads historical chain length (272) and corrected full-chain length (274), including correction signatures, from the corrected manifest.
- Verifies each stage's full signed evidence chain, fresh public key, digests, and entry references; checks that stages partition the committed 200 IDs exactly once.

## Fresh-clone verification

Fresh clone made from a bundle of `8ff6330`; checkout was clean at that exact hash before and after checks.

`python3 -B drain-record/verify_drain.py` in the fresh clone:

- Exit code `0`; output contains `VERIFY_DRAIN PASS` and `COMMITTED_RECORD_OK`.
- Historical chain: **272 / 272** length and signatures checked.
- Corrected full chain: **274 / 274** length and signatures checked.
- Entry evidence records checked: **200**.
- Queue states: `done=157`, `blocked=43`.
- Run-log rows: `272`.
- Historical head: `e773b175fc6940cd9438e8fb380ab191`, index `271`; `head_signature_status=valid`.
- Committed evidence tree has 275 JSON files: `head.json` plus 274 signed record bundles.

`naroth/test_drain_record.py` in the fresh clone:

```text
Ran 7 tests in 13.802s
OK
```

This includes the new fresh-clone interpreter regression test, committed-chain verification, fresh discovery equality, rebuild support tests, and protected-target checks. The new test also passed alone in 0.674 s.

## Branch audit

Ran the 50-case audit tool from `work/accuracy-auditor` against the fresh clone:

```bash
python3 -B naroth/audit_review_branch.py /tmp/acorn-fresh-8ff6330 --require-fixed
```

Result: exit code `0`; **50 FIXED**, **0 PASS**, **0 ERROR**:

```text
SUMMARY: 0 PASS (hole still present), 50 FIXED (hole closed), 0 ERROR
```

## Recorded rebuild proof files

Internal cross-checks of `rebuild-results.json`, `rebuild-stage-logs.json`, and `manifest.json` found 0 errors:

- `rebuild-results.json`: format `naroth-drain-rebuild-verification-v1`, `errors=[]`, 2 stages, source commit `d7b1df455db94a7a1f9e8a0c513ad1542b7686a4`, candidate policy commit `68539fc0ef56af05cfceffb940eac194e783c047`, committed record commit `1ff07b7...`.
- Aggregate: 200 total entries, 200 in committed record, empty missing/extra lists, queue states `done=157, blocked=43` matching manifest, 200/200 state matches, 195/200 reason matches, 5 reason mismatches (all blocked entries: `activity-monitor`, `repair-demo21`, `speed-benchmark11`, `wiki`, `workflow`), run log 200 rows with outcomes `done=157, blocked=43`.
- Stage 1: 100 entries, `done=77`, `blocked=23`, 100 run rows, chain length 100 / 100 signatures, head `5ef71221d2684ffa8f51865663a01e45`, index 99, key id `912374918e609bea0cf4abeac5bcd4b6a0b6848980e810d73ea360997ac9e894`.
- Stage 2: 100 entries, `done=80`, `blocked=20`, 100 run rows, chain length 100 / 100 signatures, head `acfec0602cf948c28553fe2251329f33`, index 99, key id `e8f7d7996e6f9c5fd4d72cab874c06cf5958002289f390c814b6bfbec2e4d42d`.
- Fresh stage public keys are unique; both stage chains are valid; both stage logs match `rebuild-results.json` counts, digests, and evidence summaries; the union of stage entry IDs equals the 200 manifest entries, with targets and states matching.
- `rebuild-stage-logs.json` records no retries and the single runner restart at `2026-12-19T03:47:19Z` after 91 stage-1 rows and 90 stage-2 rows; both stages resumed from the same state.

## Secrets and temporary state

- No private key is committed. The tracked `drain-record` tree contains only `review-public-key.txt` (header `seth-ed25519-public-v1`, public key only), plus the intentional committed queue, run log, and 274 signed evidence records.
- No `review.key`, `*.key`, `*.pem`, `stage1`/`stage2` directory, `supervisor.json`, `service.log`, or `restarts.log` is tracked.
- Manifest and stage logs record `"private_key_committed": false`.
- Secret scanning of the branch diff found no private key blocks or key material. The stage-log command template contains only the placeholder `<REBUILD_ROOT>/stageN/review.key`; `rebuild-results.json` and `rebuild-stage-logs.json` contain no `/tmp` paths.
- `drain-record/README.md` keeps historical references to earlier `/tmp` proof directories in its older proof sections; no temporary state directory is tracked.

## Fetched tips

- `freebuff/acorn-wildcard-shadowing`: `8ff6330a4c91bf3eeae9e7ae9b516534046edd71`, audited here.
- `work/selfdev-champ`: still `981ada50ee45c1084e03f861485e9ed8a8222d83`; no newer Worker 9 commit.
- `work/laptop-coding-cli`: still `46f30a9d47a22db900ba90124d03f2f49b8d5f8f`; no batch 18 commit at `82e32a9` or later was pushed.

## Unverified / limits

- The full Acorn quality gate was not run in this turn. What ran instead: fresh `verify_drain.py`, full `test_drain_record.py` (7 tests), new fresh-clone regression test, 50-case branch audit, and proof-file cross-checks.
- The live rebuild stage directories are not committed (by design), so `verify_rebuild.py` was not re-executed against live stage state. Its recorded results were cross-checked for internal consistency with the committed manifest and stage logs, and the verifier code was reviewed.
- The runner restart itself and fresh Ed25519 signatures were verified through the recorded proof files, not by rerunning the multi-stage rebuild.
- No merge, deployment, or target-branch edit was done.
