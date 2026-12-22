# Naroth

**Naroth (formerly Seth) · native local intelligence and autonomous development research**

Naroth is an experimental local AI built from original neural weights, Waypoint knowledge storage, verified software repair and a bounded experimental development controller. The repository was renamed to Reblebro/Naroth. Existing checkpoint formats, service names, local directories and update channels retain their historical identifiers for compatibility.

## Current evidence

- [Cognition checkpoint](collaboration/cognition-checkpoint.md): native broad benchmark v1 measured 25% before and after refinement; six genuine neural repair attempts produced no accepted patch.
- [Forge checkpoint](collaboration/forge-checkpoint.md): five verified deterministic repairs, independently reconstructed review tree and 192 passing cumulative source tests.
- [Naroth reserve benchmark](collaboration/naroth-benchmark-reserve.md): frozen independent-of-training evaluation for the next native research candidate.
- [Native generalization workflow](.github/workflows/naroth-native98.yml): real weight updates, option-permutation consistency and coding replay. Results are only established by completed workflow evidence.

The deterministic evolution engine is software, not evidence of native neural intelligence. No external model or network service is required for native training or for the local coding CLI.

## Repository and deployment

See [published releases](https://github.com/Reblebro/Naroth/releases). Current source, experimental artifacts, authorized releases and installed runtime are distinct. The existing [update channel](collaboration/update-channel.json) and [activation channel](collaboration/runtime-activation.json) remain unchanged. Existing downloads, Waypoint storage, Dropbox bridge paths and service identifiers are not migrated automatically. No production activation is implied by this rename.

- [Experimental development controller](naroth/self_evolve97.py)
- [Bounded supervisor](naroth/selfdev_supervisor97.py)
- [Legacy tool loop](naroth/seth_code91.py)
- [Brain regression](.github/workflows/seth-regression.yml)
- [Full changelog](CHANGELOG.md)

Private local runtime data, credentials and raw diagnostics should not be committed.

### Regression test layout

Standalone regression tests are being organized under `naroth/tests/`. Run the relocated suite from `naroth/` with `python3 -m unittest discover -s tests -v` using an environment with the native runtime dependencies installed. Legacy tests with fixed-path consumers remain at the source directory root. The desktop installer preserves the existing flat installed test layout.

## Source organization

- `naroth/`: existing Python runtime, research, data, weights, examples and tests, preserving their relative layout.
- `collaboration/`: coordination and update channels, retained at their existing public API paths.
- `deployment/`, `ios-companion/`, `mobile_acceptance/`: existing deployment and mobile integration paths.
- Root shell entry points delegate to their original scripts under `naroth/`.

**Layout migration:** existing releases and activation records are unchanged. Historical proof bundles remain tied to their original commits and controller digests; old receipts must not be accepted as proof of a changed controller. The pre-migration source is retained at `archive/pre-compact-root-20261203`. New mobile integration configuration uses the `naroth/` source directory, while existing flat installations remain unchanged. The repository layout does not itself authorize installation or activation. Open worker branches must be reconciled with this layout before integration.

## Local coding CLI

`naroth/naroth_cli` is a local coding CLI for real Git repositories. It uses only Naroth code and the Python standard library; no pip package, third-party library, network call, or external model service is needed.

Run `naroth`, `Naroth`, or `naroth chat` with no `run` subcommand to open an interactive Omnivareth chat. It shows the current level and target repository, runs the real CLI task flow for each task line, and supports `/level [NAME]`, `/repo [PATH]`, `/help`, and `/exit`. Startup supports `--repo PATH` and `--level LEVEL`. It makes a working copy on a branch inside the target repository, applies an explicit edit plan or a narrow native deterministic plan made from a free-text task, runs the repository's configured test command under the test rules, and records before/after patches and a report. Free-text planning uses Naroth's stdlib-only `project_structure`, `code_gate69`, and `synthesis65` modules for small evidence-backed cases. If it cannot plan, it fails honestly with `planner_failed` and tells you to use `--task-file`. It has an Omnivareth terminal theme with deep purple, crimson, and gold accents, an eclipse banner, and an `OMNIVARETH` wordmark. Plain fallback is automatic when color or animation is unavailable.

The five levels are `Simple`, `Smart`, `Super`, `Ultra`, `MAX`, in that order. Each level has real edit, planner step, planner fallback, and test timeout budgets plus distinct effects. `MAX` is always written in capitals and gives the largest budgets and full animated effects on a color TTY.

For unittest commands, the CLI parses the summary and only marks a pass when at least 1 test ran with 0 failures, 0 errors, and 0 skipped. Skipped, zero-test, and incomplete runs fail and do not unlock `--apply-patch`. Tests run in a disposable copy outside the target repository, so relative writes cannot reach the retained work copy or patches. Plain output escapes terminal control bytes in report data. The native planner enforces its step budget, gathers assertions only from test files or configured test targets, abstains on example overflow or conflict, and requires clear operator intent plus gathered examples before applying fallback or symbolic expressions. Full-access mode still refuses symlink paths and protected secret or key names, including private-key filenames such as `id_rsa` and `id_ed25519`. The interactive chat gives each level a distinct deterministic local voice for greetings and small talk, and shows rounded panels, a compact status bar, a slash-command menu, and a TTY progress spinner. Plain, `NO_COLOR`, non-TTY, and JSON output stay clean with no animation.

In repo-answer questions, a `..` path that stays inside the repository (for example `docs/../src/itsdangerous/signer.py`) is normalized and answered; a path outside the repository (for example `../outside.py` or `/etc/passwd`) is refused.

In repo-answer conversations, follow-up questions, pronouns, and answers to ambiguity choices use the last turns of the same chat session: a count or file question can switch files, `it` refers to the previous subject, `the second one` picks from the CLI's own choice list, `/level` keeps that context, common question typos are understood, and missing context gets one short level-voice question instead of an invented answer.

Default mode stays limited and keeps edits inside the working copy. Optional `--full-access` permits edits and direct host test commands outside the target repository with a plain warning. `--root` runs tests as root through a normal sudo prompt and requires `--full-access`. Optional `--apply-patch` applies the repository patch to the original checkout after a real passing test run. In the chat, these optional flags stay off unless passed at startup. No commit, push, API key, or cloud service is used. Use `naroth run ...` for one-shot runs and `naroth self-test` for the smoke test. See [laptop setup and usage](collaboration/laptop-coding-cli.md) for Pop!_OS install commands that put both `naroth` and `Naroth` on `PATH` with `~/.local/bin` symlinks and no `sudo`.

## Acorn 001

The local `naroth/acorn.py` module records explicitly supplied Python declarations with exact source hashes and immutable Waypoint evidence, then checks simple positional call shapes against those declarations. It never imports or runs supplied source. This is a static observation and retrieval capability, not proof of runtime behavior, neural learning, or autonomous development. The regression suite compares cold and warm calls in separate processes and rejects stale or altered evidence. No external AI service or network access is required.

### Acorn 002

`learn-signature` and `inspect-binding` add explicit positional and keyword argument binding against stored source declarations, including positional-only and keyword-only parameters. Existing Acorn 001 evidence remains usable. Dynamic unpacking and unresolved runtime behavior remain outside the static contract; source is never executed.
