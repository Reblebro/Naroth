# Drain record

This directory is the tracked, reproducible record for the 200-entry drain on
`freebuff/acorn-wildcard-shadowing` after Worker 7's three findings were fixed.
The historical 272-record drain record was produced at commit
`db2f1cb9b9fdd8fd8c940031002fb6dc091b9868`. It was corrected on 2026-12-18 after
Worker 7 found that fresh discovery no longer matched the old queue; see
"Post-drain correction" below.

- `manifest.json` records the exact drain service command, candidate repo commit,
  per-entry states and outcomes, SHA-256 digests of the corrected queue, run log,
  historical evidence head and bundle, correction head and public key, and the
  correction details. It contains no private key.
- `evidence/head.json` is the unchanged historical head at chain index 271 and
  `evidence/<record_id>.json` contains all 274 signed evidence records committed
  from the drain state: the 272 historical records unchanged, plus 2 new signed
  planner-refusal correction records at chain indices 272 and 273.
  `correction-head.json` is the head of the full 274-record chain.
  `review-public-key.txt` is the Ed25519 public key used only to verify
  signatures; no private key is committed.
- `state/work-queue.json` and `state/work-queue-runs.jsonl` are the corrected raw
  queue and run log. The run log keeps all 270 historical rows as its prefix and
  appends the two real correction rows. The queue matches fresh discovery of the
  current branch HEAD exactly (including `self_evolve97.py:publish_status` and
  excluding `self_develop96.py:guarded_local_run`).
- `verify_drain.py` verifies the full historical 272-record chain and the full
  274-record corrected chain from the committed evidence files, every manifest
  entry's signed evidence record and chain index, every committed queue entry,
  and the run-log row and outcome counts and digests. It needs no old temporary
  state or private key. Add `--state <drain-state-dir>` to also confirm that a
  live corrected drain state directory matches the committed manifest.
- `rebuild_drain.sh <new-output-dir> [python]` rebuilds the drain from a clean
  checkout: it clones base `e41b9a96`, recreates the strict signing-policy commit
  `0e6c655`, creates a fresh temporary Ed25519 key, discovers the 200 entries on
  an empty queue (no seeded `init` entries), and starts the same service command.
  It prefers a Python that can import `torch` (`naroth-test-venv/bin/python` or
  the given Python argument) and fails clearly otherwise. Set
  `REBUILD_STAGE_INDEX=1..N REBUILD_STAGE_COUNT=N` to slice the 200 entries into
  deterministic balanced stages with `stage-slice.json`; `DRAIN_SETUP_ONLY=1`
  stops after setup. `REPO_SOURCE=<path>` clones from another readable checkout.
  A rebuilt run has a new key, timestamps and evidence hashes; it is a
  reproduction recipe, not a claim that the hashes must be identical.
- `rebuild_support.py` provides the deterministic stage-slice helper and is
  covered by `naroth/test_drain_record.py` (included in the quality gate).
- `verify_rebuild.py --root <stage-root> --stages N [--write-summary <file>]`
  verifies every stage's full evidence chain and signatures with its fresh
  public key, recomputes all stage digests, checks that the stages partition the
  committed 200 entry ids exactly once, and compares per-entry states and
  reasons with the committed manifest.
- `rebuild-results.json` is the output of `verify_rebuild.py` for the fresh
  rebuild. `rebuild-stage-logs.json` records the exact stage entry ids/targets,
  stage counts, digests, evidence heads, retries and sanitized service summaries.

Verify the committed record locally from the repository root:

```sh
python3 -B drain-record/verify_drain.py
python3 -B drain-record/verify_drain.py --state <path-to-drain-state>
```

## Post-drain correction (2026-12-18)

Worker 7 found that the old committed queue did not match real fresh discovery on
the current branch: it was missing
`discovery:uncovered_public_function:self_evolve97.py:publish_status` and had an
extra `discovery:uncovered_public_function:self_develop96.py:guarded_local_run`.
It also had protected `self_evolve97.py:observe` marked `done` from the old
bare-name coverage check, before commit
`17294cd7e788708a95d1b139fffae4ed5c862512` made uncovered-function coverage
module-scoped. The current finder finds `publish_status` uncovered, considers
`guarded_local_run` covered by `test_self_develop96`, and refuses protected
`observe` and `publish_status` with
`repair planner refused: source path is outside repair scope`.

No old signed history was forged or rewritten:

- The historical `evidence/head.json` and head bundle remain byte-for-byte the
  same; all 272 historical evidence record files are byte-for-byte unchanged.
- Two new real signed planner-refusal records were created by running the real
  queue/supervisor cycle on a copy of the historical drain state with the
  historical review key (the key is not committed):
  `7dbf9402a5344e0aa1623e091d6d7ac2` at chain index 272 for `publish_status`
  and `c6d5f8c28d724a91899927d536440dec` at chain index 273 for `observe`.
  They extend the same chain to 274 records, all valid, and both entries are
  `blocked` with the real planner refusal reason and signed evidence.
- `guarded_local_run` was removed from the corrected queue because current
  module-scoped discovery finds it covered;
  `publish_status` is the new clearly labeled correction entry (with its old
  replacement metadata in the manifest). Old run-log rows stay as history and
  two new correction rows were appended.
- The corrected queue has 200 entries: 157 `done`, 43 `blocked` (31 protected
  entries blocked for outside-repair-scope and 12 other real refusals). All 200
  entries have signed evidence records in the committed chain.
- All 274 evidence files, the historical head, the correction head, the
  corrected raw queue and run log, and the public key are committed so Worker 7
  can verify the 272-record historical chain, the 274-record full chain and
  every entry's signed evidence from a fresh clone alone. No private key is
  committed.

`naroth/test_drain_record.py` now includes tests that (1) run fresh discovery in
an actual fresh clone and fail if the committed queue targets or ids differ,
(2) run `verify_drain.py` from a fresh clone and check the 272 historical and
274 full chain signature counts and all 200 entry evidence records, and
(3) check that every protected target in the committed queue is blocked with the
real refusal reason and agrees with the manifest. The earlier fresh rebuild
proof below used base `e41b9a96` as its candidate repo, so its queue has the old
pre-module-scoped targets; it is kept as the historical rebuild proof.

## Fresh end-to-end rebuild proof (2026-12-18)

The fresh rebuild used a disposable clone of the branch HEAD created from a git
bundle, `/tmp/naroth-rebuild-proof`, with fresh state directories for two bounded
stages (the service has a hard-coded 60-second cooldown between cycles, so 200
entries in one state would take about 3.4 hours). No state from
`/tmp/naroth-drain-final7/state` was reused.

```sh
git bundle create <BUNDLE> HEAD
git clone <BUNDLE> <CLEAN_CHECKOUT>
REBUILD_STAGE_INDEX=1 REBUILD_STAGE_COUNT=2 \
  <CLEAN_CHECKOUT>/drain-record/rebuild_drain.sh <REBUILD_ROOT>/stage1 <TORCH_PYTHON>
REBUILD_STAGE_INDEX=2 REBUILD_STAGE_COUNT=2 \
  <CLEAN_CHECKOUT>/drain-record/rebuild_drain.sh <REBUILD_ROOT>/stage2 <TORCH_PYTHON>
<TORCH_PYTHON> -B drain-record/verify_rebuild.py \
  --root <REBUILD_ROOT> --stages 2 \
  --write-summary drain-record/rebuild-results.json
```

The initial run used clean checkout `6dffce532a0b538a64aa807651f2499fdda8e943`.
The cloud runner restarted once after 25 recorded rows per stage; each service was
restarted with the same committed service command, which recovered the
interrupted active entry to `open`. The two affected targets
(`context80.py:short` and `context80.py:context_score`) then hit the 300-second
discovery backoff; they were reopened with `selfdev_queue100.py reopen` after the
backoff expired.

Both stages completed all 100 assigned entries. Four heavier entries
(`praxis100.py:guard_row`, `praxis100.py:construct_row`,
`praxis_select100.py:compact`, `praxis100.py:stable`) hit the 70-second session
deadline when two services ran on two CPUs; they were reopened and completed
successfully when retried one service at a time. Two remaining uncovered
targets (`develop.py:validate` and `multiplicity_eval99.py:validate`) were
revealed by the module-scoped coverage fix in `17294cd7`; real rebuild-safe
fixtures for them were added in `cb9ead5db508f83ab3ce301eb7951d65720af7c6`
(with a unit test) and both then completed on retry. All retries and reopen
reasons are recorded in `rebuild-stage-logs.json`.

### Rebuilt results

| Stage | Assigned entries | Queue done | Queue blocked | Run-log rows | Run-log done | Run-log blocked | Evidence chain length | Signatures valid |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 100 | 77 | 23 | 107 | 77 | 30 | 106 | 106 |
| 2 | 100 | 80 | 20 | 103 | 80 | 23 | 101 | 101 |
| Total | 200 | 157 | 43 | 210 | 157 | 53 | 207 | 207 |

- All 207 full-chain records verify with each stage's fresh Ed25519 public key
  (`chain_status=valid`, `signature_status=valid`, head index 105 and 100).
- The 200 entry ids in the two stage queues are disjoint and cover the committed
  200 entry ids exactly. Current queue entries all have valid signed evidence
  references in their stage chain.
- 199 of 200 per-entry states match the committed manifest. All 43 rebuilt
  blocked entries match the current protected/refusal outcomes except the one
  difference below.
- 7 blocked/current reason strings differ from the committed manifest: 6 are
  current repair-planner wording changes for entries still blocked, and 1 is the
  state difference below. All are listed in `rebuild-results.json`.

### Digest comparison

| Digest | Committed record | Stage 1 | Stage 2 | Match? |
| --- | --- | --- | --- | --- |
| Queue | `3080d51b60c5ec20b113ea7ab9d19288f18907081eb392dae4e502795d553d2b` | `eb673d205f231f64d8a23f71c3c1df2d76711d47f8149d2297636010d54a0950` | `70d11f2140571c5175262db24ae82780f71756f99a0181dcabe5c0d93ac8d5c3` | No |
| Run log | `e446b2535e0b221cb8913da8de0e99b21f9de19fc2b581e94fbbf3707c0227eb` | `8f09811192b87139647d3979bb7723d2fa2eb157333a7923a98cc9d1db8c3a44` | `ef54b1b505032a158c3acc804169c5d828cb841a29e80833ce52107dbb16dc0c` | No |
| Evidence head file | `1ab11843df21f7399e0aa98d2d170becb7a887716fcb9e72a9f797e011b69599` | `819be21c9248ec260e299a58284642464f4dc72ce8ed90ea4e1c3fbaefae2dd1` | `c1ec2d65519d81e0eb148aaeeebfe081ddef05352c06d9d248fdcef8126c9b3f` | No |
| Evidence bundle file | `3b46840976a73051743196038ff2fb7d2a2b7881639593a2ab6858c5f2cd3c18` | `111d119da1dcc2b051e014b892628f5e235aa6130816e2c6f3470a752f960ebb` | `63674c542407fa9f99ed68c617971cac0e140d3ebf7ce7d9b195fe48e4591a6b` | No |

The committed queue may not equal either stage queue because it is one state;
each stage is a fresh half. The committed run log is 270 historical rows from
earlier reopens, while the fresh rebuild has 210 rows (200 entries plus retries)
with new timestamps. The evidence head/bundle differ because each stage has a
fresh Ed25519 key/key id, fresh session/record ids, its own timestamps, and a
different chain index/prefix. Within each stage, every recorded digest equals
recomputed file bytes, and canonical bundle hashes (`2c4bc21a...` stage 1 and
`799d60b1...` stage 2) equal the signed heads. See `rebuild-results.json` for all
digest values and `expected_differences`.

### One committed-record difference found by the fresh rebuild

`disc-uncovered-public-function-self-evolve97-63e6f938fd01`
(`discovery:uncovered_public_function:self_evolve97.py:observe`) is `done` in
the committed manifest but `blocked` in the fresh rebuild with reason
`repair planner refused: source path is outside repair scope`.

The committed drain ran before commit `17294cd7` made uncovered-function
coverage checks module-scoped. The old check matched a same-named `observe()`
reference in another module and marked this protected-file target done. The
current check correctly requires a module-scoped test reference; `self_evolve97.py`
is a protected source prefix and the repair planner refuses to edit it, so a
fresh current rebuild blocks it. The rebuild does not fake or bypass this
protected-path refusal. The historical signed head and records were left
unchanged; the queue and state correction that followed is recorded in
"Post-drain correction" above and in `manifest.json` and
`rebuild-stage-logs.json`.
