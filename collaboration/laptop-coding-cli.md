# Naroth local coding CLI for Pop!_OS

This document explains how to run Naroth as a local coding assistant on a Linux laptop. It needs no API key and no cloud service. The first version is a terminal command. It has no GUI.

The CLI keeps the owner's checkout separate from the edit. It makes a working copy inside the target repository, on a new branch. It writes a patch, runs the repository's configured test command under the rules below, records the before and after diffs, and reports pass or fail. It never commits or pushes.

## What already existed

The repository already has useful parts, but none of them did this full job for a real project.

- `naroth/seth_code91.py` is a real coding loop. It can list, search, read, replace, create, show a diff, run owner-approved tests, and finish. It uses a separate local Ollama model. It works in a scratch clone of committed HEAD, not in the owner's current working tree. It does not apply a patch or run a repository test command by itself. Its test runner needs Bubblewrap.
- `naroth/native_chat_adapter.py` and `naroth/synthesis65.py` make small function suggestions from a strict grammar. They do not edit a repository or run tests. They are not general coding agents.
- `naroth/acorn.py`, `naroth/topics.py`, and `naroth/waypoints.py` record static Python declarations and persistent knowledge. They do not edit files or run code.
- `naroth/project_triage70.py`, `naroth/project_patch71.py`, `naroth/development.py`, `naroth/repair.py`, and `naroth/code_gate69.py` do static checks and bounded repair proposals. They do not make live edits or run project tests.
- `naroth/self_develop96.py`, `naroth/self_evolve97.py`, and `naroth/selfdev_supervisor97.py` run bounded experiments on fixed Naroth diagnostic files with Docker. They are not a general coding assistant for other repositories. Ollama is optional there.
- The development queue and worker in `ios-companion/monitor.py` and `ios-companion/server.py` are durable and bounded. The worker only does read-only observations and records inert review intent. It does not edit code or run commands.
- The neural and language modules (`neural76.py`, `neural77.py`, `language87.py`, `language89.py`, `language_runtime88.py`, `native_reason81.py`, `code_reading.py`) are narrow specialists. Most need PyTorch. They do not plan repository edits.

The missing part was one local command that opens a real repository, makes an isolated edit, runs the configured test command with clear consent, saves before and after diffs, and reports an honest result. The new `naroth_cli` package adds that part. It reuses `seth_code91` helpers for safe paths, Git snapshots, text reads/writes, and the optional loopback Ollama connector.

## Install on Pop!_OS

You need Python 3.10 or newer and Git. Pop!_OS normally has both. Check them:

```bash
python3 --version
git --version
```

You do not need `apt`, `pip`, PyTorch, or NumPy for the structured edit-plan mode. You do not need an API key or a cloud service.

Use the Naroth checkout directly:

```bash
cd /path/to/Naroth
./bin/naroth --help
./bin/naroth self-test
```

If the wrapper file lost its execute bit, run `chmod +x bin/naroth` once.

To use the `naroth` command from any directory, add the wrapper directory to `PATH`:

```bash
export PATH="/path/to/Naroth/bin:$PATH"
naroth --help
```

You can also make a symlink in your own bin directory:

```bash
ln -s /path/to/Naroth/bin/naroth "$HOME/.local/bin/naroth"
```

The wrapper starts Python with `-B`, so it does not write `__pycache__` files into the Naroth checkout. You can also run the package without the wrapper from the `naroth` directory:

```bash
cd /path/to/Naroth/naroth
python3 -B -m naroth_cli --help
```

Optional extras:

- **Docker:** Install it separately if you want container test runs. Preload the image you want, for example `docker pull python:3.12-slim`. The CLI never pulls an image. It only uses an image that already exists on the laptop. Set `"docker_image"` in `.naroth.json` if your project needs another image.
- **Free-text tasks:** Install and start a local Ollama server yourself if you want `--task "..."` mode. This feature does not install Ollama or download a model. It only connects to `http://127.0.0.1:11434`. There is no cloud endpoint and no API key. The model is an external local model, not native Naroth.

## Start on a sample repository

These commands make a small Git repository in your home directory. The toy test fails before the edit and passes after it.

```bash
mkdir -p "$HOME/naroth-sample"
cd "$HOME/naroth-sample"
git init
cat > calc.py <<'EOF'
def add(a, b):
    return a - b
EOF
cat > test_calc.py <<'EOF'
import unittest
from calc import add

class CalcTests(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)
EOF
cat > .naroth.json <<'EOF'
{"test": ["python3", "-m", "unittest", "-q"]}
EOF
cat > task.json <<'EOF'
{
  "goal": "Fix add() so 2 + 3 = 5.",
  "edits": [
    {"path": "calc.py", "old": "    return a - b\n", "new": "    return a + b\n"}
  ]
}
EOF
git add .
git -c user.name="Sample Owner" -c user.email="owner@example.invalid" commit -m "sample repo"
```

Run Naroth on the sample. `--allow-tests` is required here when Docker is not available:

```bash
naroth run --repo "$HOME/naroth-sample" \
  --task-file "$HOME/naroth-sample/task.json" \
  --allow-tests
```

If `naroth` is not on `PATH`, use `/path/to/Naroth/bin/naroth` in place of `naroth`.

You should see a warning that the test command will run without a sandbox, a unified diff that changes `a - b` to `a + b`, `baseline=failed after=passed`, and `result: PASSED`. The exit code is 0.

After the run:

- `$HOME/naroth-sample/calc.py` is still `return a - b`. The original checkout is not edited.
- No new commit exists in the sample repository.
- A new working copy and patch are under `$HOME/naroth-sample/.git/naroth-runs/<run-id>/`.
- `changes.patch` is the real patch. It passes `git apply --check` against the sample checkout.
- `report.json` records the before and after diffs, test results, and paths.

Run the built-in smoke check at any time. It creates a temporary toy repository and runs the real CLI as a subprocess:

```bash
naroth self-test
```

## Commands

```text
naroth run --repo PATH --task-file PLAN.json [--allow-tests] [--test-timeout SECONDS] [--json]
naroth run --repo PATH --task "free-text task" [--allow-tests] [--model NAME] [--rounds N] [--json]
naroth self-test [--keep]
```

- `--repo PATH` is the target Git checkout. You can pass a subdirectory; the top-level Git root is used.
- `--task-file PLAN.json` reads an explicit edit plan. This mode uses no model and no network.
- `--task TEXT` asks an optional local Ollama model to work on a free-text task. The default model is `qwen3.5:9b-codex-32k`. If Ollama is not running or the model is missing, the CLI stops with status `planner_failed` and no fake patch.
- `--allow-tests` explicitly allows the configured test command to run directly on the host if Docker is not usable. If Docker is usable, tests still run in Docker.
- `--test-timeout` sets the test timeout. The range is 1 to 900 seconds. The default is 120.
- `--json` prints only the JSON report on stdout. Warnings still go to stderr.
- `self-test --keep` keeps the toy repository for inspection.

Exit codes:

- `0`: patch made, after-edit tests passed.
- `1`: failure. This includes a rejected plan, no patch, a planner or model error, a failed or timed-out test, or a runner error.
- `3`: patch made, but tests were not run because Docker was not usable and `--allow-tests` was not given.
- `2`: command-line usage error from the argument parser.

## Test flag and warning behavior

The target repository configures its test command in `.naroth.json` at the repository root:

```json
{
  "test": ["python3", "-m", "pytest", "-q"],
  "docker_image": "python:3.12-slim"
}
```

`"test"` is required and must be a JSON list of 1 to 64 nonempty strings. The tokens are passed directly as an argument vector. The CLI does not use a shell. `"docker_image"` is optional. The default is `python:3.12-slim`.

The CLI runs the configured command in a disposable copy of the working copy. It runs it once before edits (`baseline-tests.txt`) and once after edits (`after-tests.txt`). Test side effects cannot change the recorded patch or the retained working copy.

Rules for running tests:

1. If Docker is installed and the configured image exists locally, the CLI runs the test command in Docker. This works without `--allow-tests`. The CLI never pulls an image.
2. Docker runs use the image ID, `--pull never`, `--network none`, a read-only root, a read-only test copy, a non-root user, `--cap-drop ALL`, `--security-opt no-new-privileges`, and CPU, memory, PID, file, and time limits.
3. If Docker is not usable and `--allow-tests` is not given, the CLI skips tests. It still makes the patch and records the diff. Status is `tests_not_run` and exit code is 3. This is not a pass.
4. If Docker is not usable and `--allow-tests` is given, the CLI runs the configured command directly on the host. It prints a clear warning first:

   `WARNING: running project tests directly on the host WITHOUT a sandbox: <command>. This executes repository code with your user permissions and can read or write files outside the working copy. The code is not trusted.`

5. If Docker is usable, a Docker warning is printed before the run. The warning names the command and image ID. It says that Docker reduces risk but does not prove the code is safe.
6. A baseline failing assertion does not stop the task. It is recorded, and the edit goes ahead. A baseline timeout or runner error stops before edits. A failed, timed-out, or errored test after the edit stops the task with a failing status. The CLI does not retry or auto-fix.

The warning is honest about what runs. Direct test execution is not sandboxed. Docker is a reduced-risk container, not a security proof against hostile code, test spoofing, or kernel and container escape. Do not run hostile repository code just because this CLI adds limits. The existing Naroth test guards were not changed or weakened.

## Working copy, diffs, and patches

Each run gets a private directory inside the target repository:

```text
<target>/.git/naroth-runs/<run-id>/
  repo/                  working copy on branch naroth/<run-id>, no remote
  task.json or task.txt  the task that was given
  before.patch           diff from HEAD to the owner's state at the start
  changes.patch          diff made by this task (baseline to after)
  after.patch            diff from HEAD to the final working copy
  baseline-tests.txt     baseline test log when tests ran
  after-tests.txt        after-edit test log when tests ran
  report.json            machine-readable result
```

- The CLI copies committed HEAD into the working copy and overlays the owner's current tracked changes and non-ignored untracked files. So edits build on what the owner sees now. Ignored files are not copied.
- The working copy has a new branch `naroth/<run-id>`. The CLI removes its `origin` remote. It makes no commit and no push.
- `before.patch` records pre-existing changes against HEAD. `changes.patch` contains only the task's edit. `after.patch` combines both.
- The original checkout keeps its files, branch, and HEAD. Only the run directory under `.git` is added. `git status` in the target stays clean if it was clean before.
- The CLI writes only inside the target repository's `.git/naroth-runs` directory. It reads a task file passed from outside the repository, but it does not write there.
- A direct test run can still write outside the target repository because it is not sandboxed. The warning says this. Only use `--allow-tests` with code you choose to run.
- To review and apply a patch by hand:

  ```bash
  run="$HOME/naroth-sample/.git/naroth-runs/<run-id>"
  cat "$run/changes.patch"
  git -C "$HOME/naroth-sample" apply --check "$run/changes.patch"
  git -C "$HOME/naroth-sample" apply "$run/changes.patch"
  ```

  The CLI never runs these apply commands for you. Runs stay on disk until you remove them.

Protected paths stay blocked by the existing `seth_code91` path checks. This includes `.git`, `.env`, SSH and cloud credentials, private keys, and symlink paths. `.naroth.json` is the test configuration and cannot be edited by a task. The CLI checks that it did not change before it runs tests.

## Task formats

### Explicit edit plan (`--task-file`)

A plan is a JSON object:

```json
{
  "goal": "What the task should do.",
  "edits": [
    {"path": "relative/file.py", "old": "exact old text", "new": "replacement text"}
  ]
}
```

Rules:

- `goal` is required, nonempty, and at most 4000 characters.
- `edits` has 1 to 32 edits. Each edit needs `path`, `old`, and `new`.
- A file must be tracked in Git and be UTF-8 text of at most 256 KiB.
- Each `old` text must occur exactly once in that file at the time of the edit.
- All edits are checked against the evolving text before any file is written. A rejected plan makes no edit.
- A plan that changes nothing returns `no_patch`.
- Plan mode cannot create or delete files. Free-text model mode can create files through the existing `seth_code91` tool protocol.

This is deterministic. It is useful for small, known edits and for smoke tests. It does not understand arbitrary natural language.

### Free-text task (`--task`)

This mode reuses the existing `seth_code91` tool loop and its loopback Ollama connector. The model can list, search, read, replace, create, show a diff, and finish. It cannot run shell commands or tests during generation. After it finishes, the CLI records the real diff and runs the configured tests according to the rules above.

Limits:

- The model runs on `127.0.0.1:11434`. No cloud endpoint and no API key are used.
- The model is an external local model, not native Naroth. The report sets `native_naroth_coding_model: false`.
- If Ollama is not running, the model is missing, the model errors, or it does not finish, the CLI returns `planner_failed` or `no_patch`. It never invents a model reply or patch.
- The model does not see test output in this version. It patches once; the CLI tests once and stops on failure. There is no automatic repair loop.
- Live free-text inference was not available in the test environment. The code path reuses tested `seth_code91` helpers, but real Ollama coding quality on the laptop is unverified.

## What Naroth can do now

- Run a local CLI on Linux without `apt`, `pip`, PyTorch, an API key, or a cloud service.
- Make a real isolated working copy and branch inside a target Git repository.
- Apply a validated explicit edit plan, or use an optional local Ollama model for a free-text task.
- Record before, task, and after patches, plus a JSON report.
- Run the repository's configured test command with an explicit `--allow-tests` flag or in Docker when a local image is usable.
- Print a clear warning about what test command runs and whether it is sandboxed.
- Report pass, test failure, skipped tests, no patch, rejected task, or planner failure honestly.
- Stop on test failure. Never auto-commit or auto-push.
- Run `naroth self-test` to prove the loop on a temporary toy repository.

## What Naroth cannot do yet

- Naroth's own neural and language modules cannot plan general repository edits. They are narrow specialists. Without optional local Ollama, only explicit edit plans work.
- There is no GUI.
- Plan mode cannot create or delete files, edit untracked files, edit binary or oversized files, or follow symlinks.
- There is no automatic retry or repair after a failed test.
- Free-text model mode is not verified with live Ollama in this environment.
- Docker mode needs a locally preloaded image with your project's tools. Tests that need to write inside the repository may fail because the test copy is read-only.
- Linked Git worktrees (a `.git` file instead of a directory) are refused.
- It does not apply the patch to your checkout. You must review and apply it yourself.
- It is not a security boundary for untrusted code.

## Checks

Run the new tests and the self-test from the Naroth checkout:

```bash
cd /path/to/Naroth
./bin/naroth self-test
cd naroth
python3 -B -m unittest -v tests.test_naroth_cli
```

Relevant existing tests (no PyTorch or Docker needed):

```bash
cd /path/to/Naroth/naroth
python3 -B -m unittest -v test_seth_code91 test_acorn test_selfdev_supervisor97 \
  test_self_develop96 test_selfdev_rollback96 test_self_evolve97 \
  test_chat65 test_language_runtime88 test_topics
```

The real Docker runner path and live local Ollama inference were not run in the build container because Docker and Ollama were not available there. Their command construction and failure handling are covered by unit tests, but the owner should verify them on the laptop.
