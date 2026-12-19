# Acorn closeout docs follow-up audit — `13f03ee`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `freebuff/acorn-wildcard-shadowing` was not edited or pushed. Static review used a detached worktree at the exact commit. This is a docs-only diff, so no code tests were run.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `freebuff/acorn-wildcard-shadowing` |
| Exact commit | `13f03eec558db36607be3e08efe0f3847d6955a4` |
| Parent | `5de68fbe60968062773630eb2547c9488bde3b23` |
| Subject | `Record CPU and timing limits and mark old proof sections historical` |
| Diff | 1 file, +21 / -13 (`naroth/docs/merge-readiness.md` only) |
| Verdict | **PASS** — both previously flagged gaps are fixed |

The detached worktree had a clean `git status`; no code, test, workflow, or config file changed.

## Gap 1 — CPU core, 20 s timeout, and `paired_timing`: PASS

The added section `#### CPU, timing and paired_timing limits for merge review` (lines 786-790) states:

- **Dedicated CPU core requirement:** run at most one queue service per dedicated CPU core; two services on two CPUs hit the 70-second session deadline on four heavy entries, while the final 2026-12-19 rebuild ran two concurrent stages with 0 retries but still depends on one free core per service and can time out on a slower or overloaded host.
- **20-second planner candidate timeout:** `selfdev_repair101.py` line 827 calls `guarded_local_run(..., timeout=20, ...)`; lines 831-832 return `candidate call timed out`; it is wall-clock time, not CPU time, not retried in place, and a timeout under CPU load must not be treated as a deterministic planner refusal.
- **`paired_timing` timing sensitivity:** earlier proofs refused it as non-deterministic; `d30f6cec` adds a deterministic fake `monotonic_clock` fixture, but that proves only deterministic behavior with an injected clock, not real timer accuracy or performance, and no speedup claim should be made. The note states the injected-clock result does not change with CPU load.

## Gap 2 — stale sections corrected or marked historical: PASS

- Line 5 adds a current-result notice: the authoritative result is the 2026-12-19 final fresh rebuild, **169 done / 31 blocked**, all 31 blocked protected; all earlier dated sections are historical proof records and their counts, blocked lists, and non-deterministic refusal lists are superseded.
- Earlier stale section headers are marked historical/superseded at lines 332, 345, 359, 371, and 454.
- The old counts/lists from the prior audit are now covered by historical section markers or inline historical notes: the 58/142 list has an inline note pointing to 169/31; the 53-blocked list has an inline historical note; the 42-blocked / 12 non-protected refusals list has an inline historical note; the 2026-12-18 158/42 list is marked historical. No old blocked/non-deterministic list is left as an unmarked current claim.

## Unverified / limits

- No quality gate, fresh 200-entry rebuild, or verification script was rerun; this commit changes one documentation file only. The earlier code proof and quality-gate results are accepted as recorded, not re-executed here.
- Old proof sections remain in the file as explicitly marked historical records; they were not rewritten or deleted.
- No target-branch edit, merge, deployment, or push was done.
