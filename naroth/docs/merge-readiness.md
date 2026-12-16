# Merge readiness

Status: local review branch only. No push, merge to `main`, deployment, activation, or use of existing secrets has been done.

## What works

- Strict supervisor signing sessions require an Ed25519 private key file at mode `0600`. HMAC shared keys are refused for strict signing sessions.
- The supervisor opens the signing key once with `O_NOFOLLOW`, validates a regular file at exact mode `0600`, and passes only the open descriptor to the child with `pass_fds`. The child resolves `/proc/self/fd/<n>`, rechecks regular-file and mode `0600` on the descriptor target, and removes the descriptor variable from its environment. No key path is placed in `NAROTH_REVIEW_KEY_PATH`, arguments, environment, logs, status output, or evidence output. Key material is not put in arguments, environment, logs, status output, or evidence output.
- The supervisor performs Docker preflight before starting a child. When Docker is present, the daemon answers, and the pinned `python:3.12-slim` image is available, the child runs probes through the container path (`--isolation docker`). When preflight fails, the supervisor falls back to `local_subprocess`, prints `SUPERVISOR_ISOLATION_FALLBACK ...` with the reason and weaker-isolation notice, and records `isolation_fallback`, `isolation_fallback_reason`, `isolation=local_subprocess`, and `isolation_notice` in status.
- Container probes use a digest-bound Python-only `python:3.12-slim` image, `--pull never`, `--network none`, read-only root, dropped capabilities, no-new-privileges, non-root user, one small tmpfs at `/tmp`, and read-only mounts for only the derived view modules (`/work`) and selected checks (`/checks`). The repository, state directory, Git history, and unselected tests are not mounted. The container command includes `TMPDIR=/tmp` and `HOME=/tmp` for temporary work.
- A verify-only supervisor run uses the Ed25519 public key alone (or `--verify-only`) to check existing receipts and evidence chains. It does not sign, does not reserve budget, and does not start a child. With no existing evidence it refuses to start a signing session with a clear reason.
- Receipts, evidence session bundles, evidence-chain results and manifests, supervisor status, observation status, and development summaries report `signature_algorithm` and `key_id`.
- Ed25519 public-key verification works without the private key. The older HMAC-SHA256 signing and verification path still works for old data, including old HMAC bundles without `key_id`.
- The evidence sharing endpoint from the earlier commits keeps publish-time chain verification, versioned history, listing, and owner-only delete. All tests use loopback only.
- `naroth/selfdev_queue100.py` stores `work-queue.json` in the state directory. Seed entries cover live Docker run, single-version delete, history pruning, old-store migration, listing pagination, and non-loopback live TLS. Entries have id, title, target, impact, risk, evidence needed, and state (`open`, `active`, `done`, `blocked`).
- Queue ranking selects the highest-impact open entry with risk at or below the acceptable threshold (default 5), then lower risk, then id. Blocked entries are skipped and their stored blocking reason is printed. High-risk, active, and done entries are also skipped with reasons.
- `selfdev_queue100.py run` takes the top entry, checks supervisor guardrails before starting, records guardrail refusals in `last_refusal` on the queue and entry without starting a cycle, marks an accepted entry active, runs the bounded supervisor self-development cycle, records the result and evidence-chain reference on the entry, and moves it to `done` or `blocked` with a reason. The summary command prints the queue and the top three next picks with reasons.

## What is unverified

- No real two-machine transfer or revocation test was run. Tests use temporary local directories on loopback.
- Non-loopback live TLS binding was not exercised; tests use loopback and temporary certificates.
- TLS pin checks cover the SPKI pin only, not hostname, expiry, or CA chain validation.
- Docker is not installed in this environment (`docker: command not found`). The live container self-development cycle and the live container cannot-read-outside-mount check are unverified; the check is skipped with a clear reason. Docker preflight, fallback selection, descriptor handoff, and command construction were verified with mocked runners and unit tests only.
- A real container run was not executed here. No custom image was built; the container path expects the pre-pulled `python:3.12-slim` image pinned by digest through `docker image inspect`. Container fallback is automatic only when preflight fails; a Docker image missing on the host also selects the labelled weaker local fallback.
- The versioned sharing store does not migrate old single-file `<key-id>.bundle` data. Delete removes all versions for a key id; there is no single-version delete, history pruning, or listing pagination. These gaps are now seeded as open queue entries.
- The queue command orchestrates the existing bounded self-development cycle; it does not add new capability-specific probes or planners for each seeded gap. Queue cycle tests use an injected runner plus a mocked supervisor mapping; no live queue run against a real Docker host was performed here.
- `fcntl.flock` locking is Unix/Linux only.
- No live server, existing secret, production activation, deployment, push, or merge was performed.

## Owner checks before merge

Run from the repository root. Each command must exit `0`:

```sh
cd naroth
python3 -B -m unittest -v test_selfdev_supervisor97 test_self_develop96 test_self_evolve97 test_selfdev_evidence_portability98 test_selfdev_evidence_share99
python3 -B -m unittest -v test_project_patch71 tests.test_acorn_verification test_acorn
python3 -B -m unittest -v test_selfdev_queue100
python3 -B quality_gate98.py --state "$(mktemp -d /tmp/naroth-owner-gate-XXXXXX)"
```

To inspect the seeded queue or run the next task after review:

```sh
cd naroth
python3 -B selfdev_queue100.py init --state <state>
python3 -B selfdev_queue100.py summary --state <state>
python3 -B selfdev_queue100.py run --state <state> --config <supervisor.json> --review-key <ed25519-private>
```

On a Docker host, with `python:3.12-slim` already present locally, run one real container self-development cycle on a temporary repo copy:

```sh
cd naroth
tmp="$(mktemp -d /tmp/naroth-docker-cycle-XXXXXX)"
mkdir -p "$tmp/state"
python3 -B self_evolve97.py run --repo "$PWD/.." --state "$tmp/state" --engine mutation --cycles 1 --session-seconds 180 --agent-seconds 30 --rounds 1 --backoff 0 --isolation docker
```

The run clones the repo into a temporary experimental repo under `$tmp/state` and leaves the source repo untouched. The command must print `SUMMARY97` with container probes passing (no `infrastructure_unavailable` block). Also run the conditional live isolation test on that host to verify the container cannot read a file outside its mount:

```sh
cd naroth
python3 -B -m unittest -v test_self_develop96.ContainerRunnerTests.test_real_container_cannot_read_file_outside_mount
```

Then check the diff and commit scope:

```sh
git status --short
git log --oneline -3
```

Do not merge until the owner has reviewed the diff and chosen whether the unverified items above are acceptable.
