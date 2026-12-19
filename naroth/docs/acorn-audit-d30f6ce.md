# Acorn deterministic boundary audit — `d30f6ce`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `freebuff/acorn-wildcard-shadowing` was not edited or pushed. Static review used a detached worktree at the exact commit; verification, focused tests, branch audit, and focused drains ran in fresh clones at the exact commit content.

## Exact commit and diff scope

| Field | Value |
| --- | --- |
| Branch | `freebuff/acorn-wildcard-shadowing` |
| Exact commit | `d30f6cecdd00ef7ff8e723aa2e3bcf9767b40561` |
| Parent | `21a80d5577e245ba2abb80199c7b5d5706a8f7a9` |
| Subject | `Unlock deterministic timing, RSS and lock fixtures for five blocked entries` |
| Diff | 7 files, +186 / -49 |
| Verdict | **PASS** (timing and documentation caveats below) |

| File | Insertions | Deletions |
| --- | ---: | ---: |
| `naroth/_torch_fixtures104.py` | 12 | 7 |
| `naroth/multiplicity99.py` | 3 | 1 |
| `naroth/repair_demo21.py` | 4 | 3 |
| `naroth/selfdev_repair101.py` | 38 | 0 |
| `naroth/speed_benchmark11.py` | 32 | 20 |
| `naroth/test_selfdev_repair101.py` | 79 | 12 |
| `naroth/workflow.py` | 18 | 6 |
| **Total** | **186** | **49** |

No `drain-record` file and no `naroth/docs` file changed in this commit.

## Injectable boundaries and preserved defaults

| Entry | New optional arguments | Production default | Contract checks |
| --- | --- | --- | --- |
| `multiplicity99.py:memory_mib` | `reader=None` | `resource.getrusage(resource.RUSAGE_SELF)` | Returns `usage.ru_maxrss / 1024`; production call with no argument is the same calculation. |
| `repair_demo21.py:paired_timing` | `clock=None` | `time.perf_counter` | Still runs 9 alternating full 24-task rounds, alternates repair/manual-blank order, checks each task status, and returns the same `samples_seconds`, `median_seconds`, `relative_time_reduction_percent`, and scope fields. |
| `speed_benchmark11.py:storage` | `source=None, archive=None, clock=None, usage=None, files=600, functions_per_file=80` | Source directory = module directory; `time.perf_counter`; `resource.getrusage(resource.RUSAGE_SELF)`; 600 files; 80 functions per file | Same indexing, unchanged/edit scan, catalog, search, revision/chunk counts, integrity check, archive scale path, and result keys. Production CLI still calls `storage(a.source, a.archive)`. |
| `speed_benchmark11.py:inference` | `components=None` | Imports `torch`, `native`, `fast_decode`, `batch_decode`, `benchmark`, `retrieval_curriculum`; sets two torch threads; loads `seed/best.pt`; builds the same requests and uses `time.perf_counter` | With no argument, model training/eval setup, request lists, torch version, step, and timing default are unchanged. Injected components supply the model, decoders, requests, torch version, step, and optional clock. Same six methods, five rotated repeats, equality checks, and result fields. |
| `workflow.py:lock` | Path argument unchanged; returns `_WorkflowLock` | Same resolved `<db>.workflow.lock` path, parent creation, `fcntl.LOCK_EX` / `LOCK_UN`, and close behavior | `__enter__` returns `None` as the old context manager did; `__exit__` releases and closes and returns `False`; adds `repr` `<workflow lock>`. Existing production `with lock(path):` callers are unchanged. |

No real production check was removed or weakened. The optional arguments are test/planner seams; no production caller passes fakes.

## Fixtures and regression tests

- `_torch_fixtures104._REFUSE` becomes `{}`. `_catalog` adds args for the five entries using `rusage_reader` for `memory_mib`, `monotonic_clock` for `paired_timing` and `storage`, `inference_components` for `inference`, and `fixture.sqlite` for `lock`.
- `selfdev_repair101.py` adds `rusage_reader` and `inference_components` fixture generation. The inference fixture uses a fake model/decoders and a deterministic clock while still calling the real target function.
- Tests in `test_selfdev_repair101.py`:
  - `test_deterministic_boundary_targets_plan_real_tests` checks all five real targets return `planned` with exact expected test values and generated test host text.
  - `test_deterministic_boundaries_preserve_target_contracts` calls all five boundary functions with injected readers/clocks/components and checks values and the real lock file.
  - `test_torch_fixture_catalog_uses_boundaries_for_former_refusals` checks the catalog entries, empty `_REFUSE`, and generated fixture hooks.
  - Result: **3 tests OK in 32.749 s**, exit `0`, when pinned to a free core. On this 2-vCPU VM, two unpinned runs hit the planner's fixed 20 s candidate-call timeout for `repair_demo21.py:paired_timing` while other CPU work shared the core (`candidate call failed: candidate call timed out`); the same test passed once pinned to a free core. `paired_timing` itself takes about 5–6 s per call here, and the planner candidate guard runs it twice with a 20 s timeout. This is a timing sensitivity, not a wrong plan when the plan completes.

## Fresh-clone verification at `d30f6ce`

Fresh clone content matched the exact worktree (`diff -qr` exit `0`; clone HEAD `d30f6ce`).

- `python3 -B drain-record/verify_drain.py`: exit `0`, `COMMITTED_RECORD_OK`, `VERIFY_DRAIN PASS`.
  - Historical chain: **272 / 272** signatures checked.
  - Corrected full chain: **274 / 274** signatures checked.
  - Entry evidence records: **200**; queue states `done=157`, `blocked=43`.
- `python3 -B -m unittest -q test_drain_record`: **7 tests OK in 26.839 s**, exit `0`.
- Branch audit `python3 -B naroth/audit_review_branch.py <fresh-clone> --require-fixed`: exit `0`, **0 PASS, 50 FIXED, 0 ERROR**.
- Tracked key/temp scan: only `drain-record/review-public-key.txt` is tracked key material. No private key, stage directory, `supervisor.json`, service log, restart log, or focused-run work-queue state is committed. `drain-record/manifest.json` and `drain-record/rebuild-stage-logs.json` both record `"private_key_committed": false`.

## Focused five-entry drain and the 60 s budget

The commit adds no separate proof file and does not update `drain-record`. I reproduced the focused five-entry drain on fresh clones at `d30f6ce` content with fresh Ed25519 keys. The drain script requires a Python that can import `torch` (from `naroth-test-venv`, an explicit interpreter arg, or `PATH`). In this VM, torch was installed only in the chat user site; `selfdev_queue100.py` starts the child with `HOME=<state>`, and the planner probe also resets `HOME`, so a bare system `python3` child could not import torch. I therefore used a venv with torch in its own site-packages, matching the documented torch requirement.

1. **First default 60 s run (bare system Python, heavy gate load):** `storage` finished `done`; `memory_mib` refused with `ModuleNotFoundError: No module named 'torch'`; `paired_timing` hit the 20 s candidate timeout; `inference` and `lock` blocked with `budget_exhausted`. This run was confounded by missing torch in the child environment and 2-vCPU contention.
2. **Second default 60 s run (torch venv, fresh key `bab92c34…`):** 4 of 5 finished `done` (`memory_mib`, `inference`, `storage`, `lock`); `paired_timing` hit the 20 s candidate timeout while the CLI gate shared core 1. Its 5 signed evidence records were valid (`verify-only` exit `0`).
3. **Clean default 60 s run (fresh clone/key `dc179fef…`, gate pinned to core 0, candidate pinned to core 1):** all five finished `done`, reason `capability check passed`, status `verified_candidate`:
   - `multiplicity99.py:memory_mib` → `aef7f7458279c9073a8b34d4da9592a6ffd16c0f`
   - `repair_demo21.py:paired_timing` → `4d091cb156a91c0c2a4596ede2ff235df8093e32`
   - `speed_benchmark11.py:inference` → `a2d0bbbdf919b86d3c7648071451ac856098e812`
   - `speed_benchmark11.py:storage` → `649b966cc0d5e322e93deba461f0e35b04d1895b`
   - `workflow.py:lock` → `2c4668182b31dff9158effa310d4c0b4e0bc4ab0`
   - Chain **5 / 5** verified with the fresh public key (`selfdev_supervisor97.py --verify-only` exit `0`, `chain_length=5`, `signature_status=valid`, key id matches). Head record `3a2911130ab34decb97b3df21705de9c` at index 4, bundle SHA-256 `4a8ea4ca889de79d9cb24087b02e6e0762c33e3716132a8f73b802f6ff7a4199`; all five evidence records are `verified_candidate` with `review_verdict=apply_ready` and 128-character signatures.
   - One snapshot anomaly: the `inference` queue result recorded `phase=awaiting_review`, `audit_passed=false`, `exit_code=2` while its signed evidence had 22/22 recorded test commands at exit 0 and `review_verdict=apply_ready`. A separate fresh-clone/fresh-key single-entry 60 s rerun of `inference` (key id `3543bd98…`, no other load) finished `done`, `phase=completed`, `audit_passed=true`, `exit_code=0`, chain **1 / 1** valid, head `7047f07a951840faab77063be54b04f5`, candidate `9b2eb8d7d1160850644396b8761a7ea08d1b98bd`, bundle `f9f7fc410a3161142e9005bd1ac9ba977ba802ab70c60bc2cb849b987ae6e695`. The anomaly is consistent with CPU contention from a concurrent check during the five-entry run, not a failing candidate.

**Budget conclusion:** the default `session_seconds=60` is enough for these five entries when the intended torch-visible Python is used and each cycle gets a full CPU core. All five finished at 60 with no higher-budget run required. The observed failures at 60 came from a torch-hidden child, the planner's fixed 20 s candidate timeout under CPU contention, and session-budget exhaustion under 2-vCPU contention. A higher budget would not fix the 20 s planner timeout.

## Documentation honesty

- `drain-record/README.md` documents that `rebuild_drain.sh` uses `session_seconds=60` and fails clearly unless its Python can import `torch`; `naroth-test-venv` or an explicit Python argument is documented. That part matches the clean-run requirements.
- The commit changes no documentation, manifest, or `drain-record` results. It does not record the focused five-entry result or the 20 s `paired_timing` timing sensitivity.
- `naroth/docs/merge-readiness.md` is stale after this commit: lines 348, 365, 406, 436, and 463 still say these five entries remain blocked or have nondeterministic deterministic-refusals. That is not an honest description of the new code at `d30f6ce`.

## Unverified / limits

- The full Acorn quality gate was not run. Checks run instead: fresh `verify_drain.py`, full `test_drain_record.py`, the three new focused tests, the 50-case branch audit, tracked key/temp checks, and the focused five-entry signed drain reproduction.
- `verify_rebuild.py` was not re-executed against live stage state (stages are not committed).
- No higher-budget five-entry run was needed or run; the clean 60 s run completed all five. The focused drain proves five entries only, not the full 274/200 corrected drain record.
- No target-branch edit, merge, deployment, or push was done.

## Fetched tips

- `freebuff/acorn-wildcard-shadowing`: `d30f6cecdd00ef7ff8e723aa2e3bcf9767b40561`, audited here; no closeout commit was pushed at fetch time.
- `work/laptop-coding-cli`: `fd2a2e5716d08b7b32faa8d3ddd19147ec7c9f76` is a newer tip after `6a84bf7` (batch 20 auto-scan). Audited separately at `6a84bf715f80efae0570ce163754d9fadb2e02d6`; batch 20 was not audited in this job.
- `work/selfdev-champ`: `d839946a3f90e65584ac86f695085db2d3e1c8be`, audited separately; unchanged.
- `work/suite-doctor`: `1456f7a65ba1f6c9b840c15b37120b6c559b579f` is a newer tip after `fa2d683` (round 26 mutation record). Not audited in this job.
