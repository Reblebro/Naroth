# Drain record

This directory is the tracked, reproducible record for the 200-entry drain on
`freebuff/acorn-wildcard-shadowing` after Worker 7's three findings were fixed.

- `manifest.json` records the exact drain service command, candidate repo commit,
  per-entry states and outcomes, and SHA-256 digests of the queue, run log,
  evidence head, evidence head bundle and public key. It contains no private key,
  raw run log or `/tmp`/`/workspace` absolute path.
- `evidence/head.json` and `evidence/<record_id>.json` are the small signed head
  evidence record from the drain. `review-public-key.txt` is the Ed25519 public
  key used only to verify signatures; the private key is not committed.
- `verify_drain.py` verifies the committed evidence head signature and all
  recorded digests. Add `--state <drain-state-dir>` to also confirm that a live
  drain state directory matches the committed manifest (queue and run-log
  hashes, per-entry statuses, outcomes and evidence head).
- `rebuild_drain.sh <new-output-dir>` rebuilds the drain from a clean checkout of
  this branch: it clones base `e41b9a96`, recreates the strict signing-policy
  commit `0e6c655`, creates a fresh temporary Ed25519 key and starts the same
  service command. Set `DRAIN_SETUP_ONLY=1` to stop after the clean setup check,
  and `REPO_SOURCE=<path>` to clone from a path other than this checkout (for
  example a readable clean clone when this checkout is a Git worktree). A rebuilt
  run has a new key and new evidence hashes; it is a reproduction recipe, not a
  claim that the hashes must be identical.

Verify locally from the repository root:

```sh
python3 -B drain-record/verify_drain.py
python3 -B drain-record/verify_drain.py --state <path-to-drain-state>
```

The drain service command recorded in `manifest.json` is:

```sh
python3 -B selfdev_queue100.py service --state <state> --config <supervisor.json> --review-key <review.key> --local-runner --discover --discover-limit 200 --discover-tests --discover-test-module test_selfdev_import97 --max-runs 40 --daily-limit 1000 --cooldown-seconds 0 --refusal-wait 0
```

It was run from `naroth/` with the workspace Python and a private
`supervisor.json` matching the schema shown by `rebuild_drain.sh`.
