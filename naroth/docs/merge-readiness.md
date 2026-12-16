# Merge readiness

Status: local review branch only. No push, merge to `main`, deployment, activation, or use of existing secrets has been done.

## What works

- Strict supervisor signing sessions require an Ed25519 private key file at mode `0600`. HMAC shared keys are refused for strict signing sessions.
- The supervisor gives the child session only the key path in `NAROTH_REVIEW_KEY_PATH`. The child reads that file at mode `0600`. Key material is not put in arguments, environment, logs, status output, or evidence output. The key path is not in the child command line or audit/status files.
- A verify-only supervisor run uses the Ed25519 public key alone (or `--verify-only`) to check existing receipts and evidence chains. It does not sign, does not reserve budget, and does not start a child. With no existing evidence it refuses to start a signing session with a clear reason.
- Receipts, evidence session bundles, evidence-chain results and manifests, supervisor status, observation status, and development summaries report `signature_algorithm` and `key_id`.
- Ed25519 public-key verification works without the private key. The older HMAC-SHA256 signing and verification path still works for old data, including old HMAC bundles without `key_id`.
- The evidence sharing endpoint from the earlier commits keeps publish-time chain verification, versioned history, listing, and owner-only delete. All tests use loopback only.

## What is unverified

- No real two-machine transfer or revocation test was run. Tests use temporary local directories on loopback.
- Non-loopback live TLS binding was not exercised; tests use loopback and temporary certificates.
- TLS pin checks cover the SPKI pin only, not hostname, expiry, or CA chain validation.
- The key path is present in the child process environment as `NAROTH_REVIEW_KEY_PATH` (the key material is not). Same-user processes may see the path, but the key file mode `0600` protects the key itself.
- The versioned sharing store does not migrate old single-file `<key-id>.bundle` data. Delete removes all versions for a key id; there is no single-version delete, history pruning, or listing pagination.
- `fcntl.flock` locking is Unix/Linux only.
- No live server, existing secret, production activation, deployment, push, or merge was performed.

## Owner checks before merge

Run from the repository root. Each command must exit `0`:

```sh
cd naroth
python3 -B -m unittest -v test_selfdev_supervisor97 test_self_develop96 test_self_evolve97 test_selfdev_evidence_portability98 test_selfdev_evidence_share99
python3 -B -m unittest -v test_project_patch71 tests.test_acorn_verification test_acorn
python3 -B quality_gate98.py --state "$(mktemp -d /tmp/naroth-owner-gate-XXXXXX)"
```

Then check the diff and commit scope:

```sh
git status --short
git log --oneline -3
```

Do not merge until the owner has reviewed the diff and chosen whether the unverified items above are acceptable.
