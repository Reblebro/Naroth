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

Private local runtime data, credentials and raw diagnostics should not be committed.

### Regression test layout

Standalone regression tests are being organized under `naroth/tests/`. Run the relocated suite from `naroth/` with `python3 -m unittest discover -s tests -v` using an environment with the native runtime dependencies installed. Legacy tests with fixed-path consumers remain at the root until their callers are migrated. The desktop installer preserves the existing flat installed test layout.

## Source organization (migration candidate)

- `naroth/`: existing Python runtime, research, data, weights, examples and tests, preserving their relative layout.
- `collaboration/`: coordination and update channels, retained at their existing public API paths.
- `deployment/`, `ios-companion/`, `mobile_acceptance/`: existing deployment and mobile integration paths.
- Root shell entry points delegate to their original scripts under `naroth/`.

**Migration status:** review-only. Full CI, sparse checkout paths, source-archive consumers, exact Git-path repair/recovery policies, historical proof replay, desktop service paths and open worker branches must be migrated and validated before merging to main or activating any runtime. Existing authorization and security gates are unchanged. No release or activation is implied.
