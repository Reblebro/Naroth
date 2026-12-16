# Naroth

**Naroth (formerly Seth) · native local intelligence and autonomous development research**

Naroth is an experimental local AI built from original neural weights, Waypoint knowledge storage, verified software repair and a bounded experimental development controller. The repository was renamed to Reblebro/Naroth. Existing checkpoint formats, service names, local directories and update channels retain their historical identifiers for compatibility.

## Current evidence

- [Cognition checkpoint](collaboration/cognition-checkpoint.md): native broad benchmark v1 measured 25% before and after refinement; six genuine neural repair attempts produced no accepted patch.
- [Forge checkpoint](collaboration/forge-checkpoint.md): five verified deterministic repairs, independently reconstructed review tree and 192 passing cumulative source tests.
- [Naroth reserve benchmark](collaboration/naroth-benchmark-reserve.md): frozen independent-of-training evaluation for the next native research candidate.
- [Native generalization workflow](.github/workflows/naroth-native98.yml): real weight updates, option-permutation consistency and coding replay. Results are only established by completed workflow evidence.

The deterministic evolution engine is software, not evidence of native neural intelligence. The separately configured Ollama coding agent is optional and is not the native model. No external model is required for native training.

## Repository and deployment

See [published releases](https://github.com/Reblebro/Naroth/releases). Current source, experimental artifacts, authorized releases and installed runtime are distinct. The existing [update channel](collaboration/update-channel.json) and [activation channel](collaboration/runtime-activation.json) remain unchanged. Existing downloads, Waypoint storage, Dropbox bridge paths and service identifiers are not migrated automatically. No production activation is implied by this rename.

- [Experimental development controller](naroth/self_evolve97.py)
- [Bounded supervisor](naroth/selfdev_supervisor97.py)
- [Legacy coding agent](naroth/seth_code91.py)
- [Brain regression](.github/workflows/seth-regression.yml)
- [Full changelog](CHANGELOG.md)

### Portable evidence bundles

Evidence records and chains can move between machines as local ZIP archives with `naroth/selfdev_evidence_portability98.py`:

```sh
cd naroth
python3 -B selfdev_evidence_portability98.py export --state <state-A> --output <chain.zip> --review-key <key-A> --require-signed
python3 -B selfdev_evidence_portability98.py import --archive <chain.zip> --target <state-B> --review-key <key-B> --require-signed
python3 -B selfdev_evidence97.py verify --state <state-B> --record <record-id> --review-key <key-B> --require-signed
```

Records use HMAC-SHA256 or Ed25519 signatures. New receipts and bundles record `signature_algorithm` and `key_id` (the SHA-256 hex digest of the public key for Ed25519), and status outputs show both fields. HMAC-SHA256 remains the default for raw key files, so old HMAC bundles without `key_id` still verify. For HMAC evidence to verify on another machine, both machines must hold the same review signing key (a shared trust root); each machine can keep it at its own path, but it must be private (mode 0600). For Ed25519, create a private key at mode 0600 and its public key beside it as `<private-path>.pub`:

```sh
cd naroth
python3 -B ed25519_98.py keygen --private-key <key-A>
```

Signing with an Ed25519 private key writes the public key beside it if it is missing. Standard OpenSSL PEM Ed25519 private keys are also accepted, and the sibling public key uses the same marker or PEM style as the private key. A machine that does not sign can verify evidence, receipts, and imported archives with only the public key file:

```sh
python3 -B selfdev_evidence_portability98.py import --archive <chain.zip> --target <state-B> --public-key <key-A>.pub --require-signed
python3 -B selfdev_evidence97.py verify --state <state-B> --record <record-id> --public-key <key-A>.pub --require-signed
python3 -B project_patch71.py receipt-status <base> <bundle.json> <receipt.json> --public-key <key-A>.pub --require-signed
```

A different public key is refused with `evidence record signature mismatch` or `receipt signature invalid`. Private key permission checks still refuse group or other read or write bits with the same messages as before. The archive also carries SHA-256 digests, so a changed record or manifest field is refused before import or verification; a tampered signed bundle refused during verification still reports the key metadata it was checked with. No network transfer is performed; move the ZIP file yourself.

Private local runtime data, credentials and raw diagnostics should not be committed.

### Regression test layout

Standalone regression tests are being organized under `naroth/tests/`. Run the relocated suite from `naroth/` with `python3 -m unittest discover -s tests -v` using an environment with the native runtime dependencies installed. Legacy tests with fixed-path consumers remain at the source directory root. The desktop installer preserves the existing flat installed test layout.

## Source organization

- `naroth/`: existing Python runtime, research, data, weights, examples and tests, preserving their relative layout.
- `collaboration/`: coordination and update channels, retained at their existing public API paths.
- `deployment/`, `ios-companion/`, `mobile_acceptance/`: existing deployment and mobile integration paths.
- Root shell entry points delegate to their original scripts under `naroth/`.

**Layout migration:** existing releases and activation records are unchanged. Historical proof bundles remain tied to their original commits and controller digests; old receipts must not be accepted as proof of a changed controller. The pre-migration source is retained at `archive/pre-compact-root-20261203`. New mobile integration configuration uses the `naroth/` source directory, while existing flat installations remain unchanged. The repository layout does not itself authorize installation or activation. Open worker branches must be reconciled with this layout before integration.

## Acorn 001

The local `naroth/acorn.py` module records explicitly supplied Python declarations with exact source hashes and immutable Waypoint evidence, then checks simple positional call shapes against those declarations. It never imports or runs supplied source. This is a static observation and retrieval capability, not proof of runtime behavior, neural learning, or autonomous development. The regression suite compares cold and warm calls in separate processes and rejects stale or altered evidence. No external AI service or network access is required.

### Acorn 002

`learn-signature` and `inspect-binding` add explicit positional and keyword argument binding against stored source declarations, including positional-only and keyword-only parameters. Existing Acorn 001 evidence remains usable. Dynamic unpacking and unresolved runtime behavior remain outside the static contract; source is never executed.

### Acorn 003

`inspect-binding` accepts bounded tuple/list `*` expansions and dict `**` expansions with literal string keys. All expansions in one call share a 64-item raw entry limit. Repeated keys in one dict literal keep one key in its original position, while duplicate keywords across separate argument sources still fail. Source is never executed.

### Acorn 004

`inspect-calls` checks all direct calls to a recorded module in an explicitly supplied Python source file. It reports each call's line, column, function, binding status and exact evidence without executing the source. Dynamic or oversized expansions remain unsupported. Sources that rebind or shadow the module name are rejected. More than 128 matching calls is rejected as an unsupported source. Existing Acorn evidence remains usable.

### Acorn 005

`inspect-calls` also checks calls made through a top-level `import <module> as <alias>` alias. Module aliases must be top-level and must not be rebound or shadowed. Bare calls imported with `from ... import ...` remain outside this static contract. Existing Acorn evidence remains usable; source is never executed.

### Acorn 006

`inspect-calls` rejects sources where a wildcard import could shadow an audited module name or alias. It returns `unsupported_source` without executing the source. Existing expansion budgets and stale-evidence checks are unchanged.

### Acorn 007

`inspect-calls` also checks bare calls made through a top-level `from <module> import <name>` or `from <module> import <name> as <alias>` binding. Imported names must be top-level and must not be rebound or shadowed. A wildcard import from the audited module is rejected because the caller source cannot prove which names it binds. Existing Acorn evidence remains usable; source is never executed.
