# Acorn closeout audit — `5de68fb`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `freebuff/acorn-wildcard-shadowing` was not edited or pushed. Static review used a detached worktree at the exact commit. Follow-up `13f03eec558db36607be3e08efe0f3847d6955a4` resolves both flagged gaps; see `acorn-closeout-followup-audit-13f03ee.md`.

## Exact commit and diff scope

| Field | Value |
| --- | --- |
| Branch | `freebuff/acorn-wildcard-shadowing` |
| Exact commit | `5de68fbe60968062773630eb2547c9488bde3b23` |
| Parent | `d30f6cecdd00ef7ff8e723aa2e3bcf9767b40561` |
| Subject | `Record final merge-readiness proof and protected backlog` |
| Diff | 1 file, +88 / -0 (`naroth/docs/merge-readiness.md` only) |
| Verdict | **FAIL for closeout completeness**: missing CPU-core and 20 s timeout timing sensitivity; stale earlier sections remain; other required facts present |

The commit is documentation-only. It adds a "Final merge-readiness closeout: full 200-entry fresh rebuild (2026-12-19)" section at the end of `naroth/docs/merge-readiness.md`.

## Closeout requirements checked

| Requirement | Result | Evidence in the closeout |
| --- | --- | --- |
| States the torch requirement | **PASS** | Fresh rebuild ran from a local venv with torch `2.6.0+cpu` and numpy `2.5.5`; unverified section says two 100-entry stages used a local venv with test-only torch/numpy. |
| States CPU core and 20 s timeout timing sensitivity | **FAIL** | No mention of CPU core, a full core, the 20 s planner candidate-call timeout, or `paired_timing` timing sensitivity in the added section or elsewhere in the file. The prior `d30f6ce` audit found `paired_timing` takes about 5-6 s per call, the planner candidate guard runs it twice with a 20 s fixed timeout, and unpinned runs hit that timeout under CPU contention. |
| States done/blocked partition | **PASS** | States the actual fresh partition is **169 done / 31 blocked**, lists stage totals 85/15 and 84/16, explains the old committed manifest is 157/43 because it predates fixes in `928d5abe`, `21a80d55`, and `d30f6cec`, lists the 12 newly done entries, lists the 31 protected blocked entries, and notes `verify_rebuild.py` failed only against the older manifest. |
| States unverified items | **PASS** | Lists no Docker image/container run, no two-physical-machine or SSH-tunnel transfer, no public-CA/hostname TLS, no systemd boot service or production activation; notes local subprocess runner, two 100-entry stages not one combined state, test-only torch/numpy, and removed private keys. |
| `merge-readiness.md` is no longer stale | **PARTIAL / FAIL** | The new final section gives the current 169/31 result, but earlier sections were not edited or marked historical and still contain stale claims: line 336 says 7 functions remain blocked; line 348 says `multiplicity99.py:memory_mib` and `speed_benchmark11.py:inference` remain deterministic refusals; line 365 says four torch catalog functions are blocked; line 406 lists `speed_benchmark11.py:storage`, `repair_demo21.py:paired_timing`, and `workflow.py:lock` among blocked entries; line 436 says the two torch functions remain blocked; line 463 lists 42 blocked entries including 12 non-protected refusals. |

## Limits / unverified

- No quality gate, full 200-entry fresh rebuild, `verify_drain.py`, or `verify_rebuild.py` was rerun in this job; this commit changes one documentation file only. The closeout's quality-gate assertion (`919 passed, 0 failed, 0 skipped, 4/4 commands, 720.043s`) and fresh-rebuild results are accepted as recorded, not re-executed here.
- The detached worktree had a clean `git status`; diff from parent is only `naroth/docs/merge-readiness.md`.
- No target-branch edit, merge, deployment, or push was done.
