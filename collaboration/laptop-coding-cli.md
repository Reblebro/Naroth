# Naroth local coding CLI for Pop!_OS

This document explains how to run Naroth as a local coding assistant on a Linux laptop. It needs no API key, no cloud service, and no network service. It is a terminal command-line tool with an interactive Omnivareth chat. It has no GUI.

Run `naroth`, `Naroth`, or `naroth chat` with no `run` subcommand to open the chat. It shows the current level and target repo, runs the real CLI task flow for each task line, and stays open for the next input. It also has `/repo`, `/repos`, `/level`, `/help`, `/status`, and `/exit`.

The CLI keeps the owner's checkout separate from the edit by default. It makes a working copy inside the target repository on a new branch. It writes patches, runs the repository's configured test command under the rules below, records before and after diffs, and reports pass or fail. It never commits or pushes. Full access, root tests, and applying a patch to the original checkout each need a separate explicit flag.

The shipped CLI uses only Naroth's own code and the Python standard library. It uses no pip packages and no third-party libraries. Free-text planning uses Naroth's small deterministic native planner. It needs no external model service and makes no network calls. Docker is optional and is used only when available and selected by the rules below.

## What already existed and what changed

The repository already had useful pieces, but none of them did this full job for a real project.

- `naroth/seth_code91.py` is an older coding loop with a separately configured service connector. The shipped CLI does not import or use it. Its local path, Git, and text helpers were copied into `naroth/naroth_cli/repo.py` as Naroth-owned standard-library code.
- `naroth/synthesis65.py` turns strict list-operation wording into bounded small Python functions. The native planner uses it for supported list-function tasks.
- `naroth/project_structure.py` builds a static syntax inventory of selected Python files without executing them. The native planner uses it to find top-level function definitions.
- `naroth/code_gate69.py` is a bounded AST interpreter and verifier for pure return expressions and small pure function bodies, including safe test values, f-strings, and pure same-module helpers. The native planner uses it to check candidate expressions against gathered examples without executing repository code.
- `naroth/acorn.py`, `naroth/topics.py`, and `naroth/waypoints.py` record static Python declarations and persistent knowledge. They do not edit files or run code.
- `naroth/project_triage70.py`, `naroth/project_patch71.py`, `naroth/development.py`, `naroth/repair.py` do static checks and bounded repair proposals. They do not make live edits or run project tests.
- `naroth/self_develop96.py`, `naroth/self_evolve97.py`, and `naroth/selfdev_supervisor97.py` run bounded experiments on fixed Naroth diagnostic files with Docker. They are not a general coding assistant for other repositories and are not used by this CLI.
- The development queue and worker in `ios-companion/monitor.py` and `ios-companion/server.py` are durable and bounded. The worker only does read-only observations and records inert review intent. It does not edit code or run commands.
- The neural and language modules (`neural76.py`, `neural77.py`, `language87.py`, `language89.py`, `language_runtime88.py`, `native_reason81.py`, `code_reading.py`) are narrow specialists. Most need PyTorch. The shipped CLI does not import them and does not use PyTorch.

The missing part was one local command that opens a real repository, makes an isolated edit, runs the configured test command with clear consent, saves before and after diffs, and reports an honest result. The `naroth_cli` package adds that part. It uses Naroth-owned standard-library helpers for safe paths, Git snapshots, text reads and writes, and local test execution. Default-mode guards are unchanged. The CLI does not import `seth_code91` and contains no external model or network client.

## Install on Pop!_OS

You need Python 3.10 or newer, Git, and bash. Pop!_OS normally has all three. Check them:

```bash
python3 --version
git --version
```

You do not need `apt`, `pip`, PyTorch, NumPy, or any third-party package. You do not need an API key, cloud service, or network service. The terminal theme uses ANSI escape codes and the Python standard library only.

Use the Naroth checkout directly:

```bash
cd /path/to/Naroth
./bin/naroth --help
./bin/Naroth --help
./bin/naroth self-test
```

If a wrapper file lost its execute bit, run `chmod +x bin/naroth` once. `bin/Naroth` is a symlink to `bin/naroth`.

To put both launch names on your `PATH` without `sudo`, link them into your own `~/.local/bin` directory and make sure that directory is on `PATH`. The first command creates `~/.local/bin` if it does not exist. Replace `/path/to/Naroth` with the real checkout path and run:

```bash
mkdir -p "$HOME/.local/bin"
ln -sfn /path/to/Naroth/bin/naroth "$HOME/.local/bin/naroth"
ln -sfn /path/to/Naroth/bin/Naroth "$HOME/.local/bin/Naroth"
grep -qxF 'export PATH="$HOME/.local/bin:$PATH"' "$HOME/.bashrc" || \
  echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.bashrc"
export PATH="$HOME/.local/bin:$PATH"
hash -r
naroth --help
Naroth --help
```

Open a new terminal, or run `export PATH="$HOME/.local/bin:$PATH"` in the current one. Then typing `naroth` or `Naroth` from any terminal starts the chat. The wrapper resolves symlinks with `readlink -f`, so both names start the same launcher. You can also run the two launch names directly from the checkout: `./bin/naroth` and `./bin/Naroth`. If you use `zsh`, add the same `export PATH` line to `~/.zshrc` instead of `~/.bashrc`. The install uses no `sudo` and no pip packages.

The wrapper starts Python with `-B`, so it does not write `__pycache__` files into the Naroth checkout. You can also run the package without the wrapper from the `naroth` directory:

```bash
cd /path/to/Naroth/naroth
python3 -B -m naroth_cli --help
```

Optional extras:

- **Docker:** Install it separately if you want container test runs in default mode. Preload the image you want, for example `docker pull python:3.12-slim`. The CLI never pulls an image. It only uses an image that already exists on the laptop. Set `"docker_image"` in `.naroth.json` if your project needs another image.
- **Free-text tasks:** No extra install is needed. `--task "..."` uses Naroth's native deterministic planner inside the CLI. It has a narrow supported set; for anything else use `--task-file` with an explicit edit plan.
- **Root tests:** `--root` uses the normal `sudo` command from your system. Naroth never stores a password and never captures one. It only runs `sudo -v` to let sudo prompt on your terminal, then runs the configured test command with `sudo --`.

## First-run repository config

A repository with a regular `.naroth.json` file at its root holds the test command. If a repository selected from the current directory or by `--repo` is missing that file, the chat shows `needs-config`, keeps the chat open, and prints the no-overwrite setup step. An automatically scanned repository with no `.naroth.json` uses a validated built-in default test command instead: Naroth's exact test list for the Naroth checkout, or `python3 -B -m unittest discover -q` for other repositories. The chat never creates or overwrites `.naroth.json` itself.

For Naroth itself, run this from the repository root. It creates `.naroth.json` only when no file or symlink exists:

```bash
if [ ! -e .naroth.json ] && [ ! -L .naroth.json ]; then printf '%s\n' '{"test":["env","PYTHONPATH=naroth","python3","-B","-m","unittest","discover","-s","naroth/tests","-p","test_naroth_cli.py","-q"]}' > .naroth.json; fi
```

The exact config test list is:

```json
["env","PYTHONPATH=naroth","python3","-B","-m","unittest","discover","-s","naroth/tests","-p","test_naroth_cli.py","-q"]
```

Do not overwrite an existing `.naroth.json`. A directory or symlink at `.naroth.json` gives a wrong-file-type error. An empty file and invalid JSON each give their own clear error. Use `/repo <path>` to switch to another repository. The chat shows `STATE ready` only after the config passes validation.

## Verified state and worker safety

The verified interactive launch from the repository root is:

```bash
./bin/naroth --level MAX --full-access
```

No `--allow-tests` flag and no sudo are used. `--full-access` runs configured tests directly with real user permissions, not in Docker. Use it only on trusted toy or test repositories. Each worker must use its own worktree and must not share a folder with another worker or edit the live `~/Naroth` checkout.

The 20-task set is practice, not proof of general capability. Worker 7 keeps separate hidden holdout tasks. Do not chase a 20/20 practice score. Honest abstain is fine. Blocked, unsupported, and tests-skipped runs are never passes.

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

Run Naroth on the sample with an explicit plan. The default level is `Smart`. `--allow-tests` is required here when Docker is not available. Without it, tests are skipped and the exit code is 3.

```bash
naroth run --repo "$HOME/naroth-sample" \
  --task-file "$HOME/naroth-sample/task.json" \
  --allow-tests \
  --level Smart
```

You can also try the narrow native free-text planner on the same sample:

```bash
naroth run --repo "$HOME/naroth-sample" \
  --task "Fix add() so 2 + 3 = 5." \
  --allow-tests \
  --level Smart
```

If `naroth` is not on `PATH`, use `/path/to/Naroth/bin/naroth` in place of `naroth`.

You should see the Omnivareth wordmark and status lines, a warning that the test command will run without a sandbox, a unified diff that changes `a - b` to `a + b`, `level: Smart`, `baseline=failed after=passed_unverified`, and `result: PASSED_UNVERIFIED`. The exit code is 0, and because this is an in-band run it awards no test skill. The planner line shows `explicit-edit-plan` for a task file and `native-naroth-planner (deterministic, no external service)` for free text.

After the run:

- `$HOME/naroth-sample/calc.py` is still `return a - b`. The original checkout is not edited.
- No new commit exists in the sample repository.
- A new working copy and patches are under `$HOME/naroth-sample/.git/naroth-runs/<run-id>/`.
- `changes.patch` is the real patch. It passes `git apply --check` against the sample checkout.
- `report.json` records the level, budgets, planner details, before and after diffs, test results, and paths.

Run the built-in smoke check at any time. It creates a temporary toy repository and runs the real CLI as a subprocess:

```bash
naroth self-test
```

## Interactive chat

With no `run` subcommand, `naroth` or `Naroth` starts the Omnivareth chat. From the sample repository:

```bash
cd "$HOME/naroth-sample"
naroth --allow-tests
```

Or choose the repository and starting level at startup:

```bash
naroth --repo "$HOME/naroth-sample" --level Ultra --allow-tests
```

The startup line shows the current level and repository. The prompt shows the current level, for example `OMNIVARETH [Smart] > `. If the current directory is inside a Git repository, the nearest repository root is the default target. If not, the chat walks upward from the current directory for up to 4 parents and stops at home, then checks immediate child directories of the current directory, then immediate children of home, then immediate children of the common folders under home (one level only). Hidden and ignored directories are skipped and symlinks are never followed. Total visited directory entries are capped at 300, with at most 50 repositories, and candidates are ordered nearest-first. The chat picks the nearest candidate at startup, or the remembered last-used repo when it is still a candidate, and says which repo it picked in the current level voice. With several candidate repos, a task picks the best task keyword match as before. `/repos` lists the repositories the auto-scan found with a number, name, path, and a marker on the current target. `/repo NUMBER` selects a repo from the most recent `/repos` list in the current level voice; an unknown or stale number, or a number used before `/repos`, is rejected in voice and does not rescan. `/repo PATH` still overrides. Repositories found from the current-directory walk and its immediate children can be outside home; home candidates must resolve inside home. The auto-picked repo appears in the status bar. The chat remembers the last level and last repo in `~/.naroth/state.json`, outside any repo, so the saved level works before a repo is chosen. Saved state and auto-scan require an absolute home directory other than `/` and outside any Git repository; relative or empty `HOME` values are rejected, and a symlinked `~/.naroth` directory is neither read nor written. The chat keeps the chosen repository and level for the rest of the session. It validates `.naroth.json` at startup and after `/repo` and `/level` changes. A current-directory or explicit repository without `.naroth.json` stays `needs-config` (or `needs-repo` with no repository), never `ready`; an automatically scanned repository with no config uses the built-in default described above and can show `STATE ready`. Enter a clear coding task line to run the real CLI task flow: native planner, isolated working copy, configured tests, diff, and honest report. Leading context such as `In calc.py, fix add() so 2 + 3 = 5.` and polite request wording such as `Can you fix add() so 2 + 3 = 5.` still run through the task flow. Imperative small talk and non-coding text such as `fix me`, `make me a sandwich`, and `write a poem` get in-voice replies and start no run. If a real task needs a repo and none is found, the chat replies in the current level voice, says what it scanned, asks for one path or suggests one, and does not start a run. The chat stays open after a task and after failures. Each state change prints one status bar, and task output includes one result status bar without a duplicate.

Each level has its own deterministic local voice for greetings and small talk such as `Hello :3`, `hi`, `thanks`, `who are you`, and `what can you do`. `Simple` is quiet and plain-spoken, `Smart` is a warm helpdesk voice, `Super` is sharp and chatty, `Ultra` is a calm senior engineer, and `MAX` is dramatic and full-send with `MAX` always in capitals. Any non-command input gets a real in-character reply, including `help me`, `Bruh`, random words, questions, and unclear input. Small talk and unclear input never start a task or create a run directory, and the chat never dead-ends with a bare no-repository error. Switching `/level` changes the voice for the next reply. The chat shows rounded panels for the banner, task result, diff, and test summary, a compact status bar with level, repo, and state, a short prompt hint, and a slash-command menu on `/help` or `/`. At startup, one launch status panel in the current level voice shows the Naroth CLI name and version, the exact level casing, the repo name and path (or `repo: no repo yet`), the Git branch and clean or dirty tree when the repo is a Git repository, and one hint line naming `/repos`, `/level`, and `/help`. A non-Git folder, a missing Git command, a gone repo path, or a Git error shows a short line instead and never crashes startup. A spinner runs while a task is active on a color TTY; plain mode, `NO_COLOR`, non-TTY, and JSON output stay clean with no animation.

Commands start with `/`:

- `/help` shows the command list and usage note in the current level's voice and layout. `/` alone also shows the command menu, and empty input shows a short hint.
- `/status` shows the current level, selected repository, how it was chosen (`remembered`, `scan`, or `explicit`), state, and the last task result summary when a task has run.
- `/repo` shows the current repository. `/repo PATH` changes it. Quotes around a path with spaces are accepted. `/repo NUMBER` selects the repository with that number from the most recent `/repos` list; an unknown or stale number, or a number used before `/repos`, gets a clear error in the current level voice and no rescan.
- `/repos` lists the repositories the auto-scan found with a number, name, and path, and marks the current target, in every level voice.
- `/level` shows the current level. `/level Simple`, `/level Smart`, `/level Super`, `/level Ultra`, or `/level MAX` switches it for the rest of the session and saves it as the level to start on next time. Names are exact and case-sensitive. `MAX` is always all capitals. A wrong name such as `max` is refused with a clear message and the level stays as it was. Switching to `MAX` prints the full banner and animation on a color TTY; `Ultra` prints the strong banner. Switching back prints the chosen level's banner.
- `/exit` leaves the chat. `/quit` is an alias. `Ctrl+D` also leaves cleanly.
- `Ctrl+C` while a prompt is waiting clears the line and keeps the chat open. `Ctrl+C` during a task interrupts the task and keeps the chat open. A second `Ctrl+C` that reaches the outer handler closes the chat with exit code 130.

In a real interactive TTY, the chat enables readline line editing: Up and Down recall command history, and Tab completes slash commands such as `/he` to `/help`, `/st` to `/status`, and `/re` to `/repo` or `/repos`. The readline setup is injectable with `readline_module` for tests and is skipped for `--plain`, non-TTY input and output, `NO_COLOR`, and `TERM=dumb`; those modes, and a missing `readline` module, keep the simple input path with no escape codes. Each session clears history and restores the prior readline completer, delimiters, Tab binding, and history so no readline state leaks between sessions.

The chat accepts the startup flags `--repo`, `--level`, `--allow-tests`, `--full-access`, `--root`, `--apply-patch`, `--test-timeout`, `--rounds`, `--plain`, and `--color`. They keep the same meaning as for `run`. Full access, root, apply-patch, and allow-tests are off in chat unless you pass them at startup; a task line never turns them on by itself. `naroth run ...` and `naroth self-test` keep their existing behavior. `naroth chat` is an explicit alias for the chat mode.

## Commands

```text
naroth [--repo PATH] [--level LEVEL] [chat options]
naroth chat [--repo PATH] [--level LEVEL] [chat options]
naroth run --repo PATH --task-file PLAN.json [options]
naroth run --repo PATH --task "free-text task" [options]
naroth self-test [--keep]
```

With no subcommand, `naroth` and `Naroth` open the interactive chat. `naroth chat` is the explicit form. Options for chat:

- `--repo PATH` sets the starting target Git checkout. Without it, the chat finds the nearest repository by walking upward from the current directory (bounded by home and 4 parents), checks immediate child directories of the current directory and home, and picks the nearest repo; it starts with no repository when none is found.
- `--level LEVEL` sets the starting level and saves it. Without it, the chat starts on the saved level; the default is `Smart` if no level is saved. The names are `Simple`, `Smart`, `Super`, `Ultra`, `MAX` in that order and are case-sensitive.
- `--allow-tests`, `--full-access`, `--root`, `--apply-patch`, `--test-timeout SECONDS`, and `--rounds N` have the same meaning and guards as for `run`. They apply to task lines in the chat and stay off unless you pass them at startup.
- `--plain` forces plain chat output with no ANSI color and no animation.
- `--color` forces ANSI color output. Animation still needs a real color TTY and level `MAX`.

Chat exit codes: `0` on `/exit`, `/quit`, or `Ctrl+D`; `130` if an outer `Ctrl+C` closes the chat; `2` for a startup argument error such as a bad level or `--root` without `--full-access`; `1` for a startup repository error.

Options for `run`:

- `--repo PATH` is the target Git checkout. You can pass a subdirectory; the top-level Git root is used.
- `--task-file PLAN.json` reads an explicit edit plan. This mode uses no planner and no network.
- `--task TEXT` uses Naroth's native deterministic planner on a free-text task. It reads the repository locally with Naroth's static and symbolic modules and makes a real edit plan for narrow supported cases. It makes no network call and uses no external service. If the task is outside its supported set, the CLI stops with status `planner_failed`, makes no edit, and tells you to use `--task-file` for an explicit edit plan.
- `--level LEVEL` sets one of `Simple`, `Smart`, `Super`, `Ultra`, `MAX`. The names are case-sensitive. `MAX` is always all capitals. The default is `Smart`. See the Levels section.
- `--allow-tests` explicitly allows the configured test command to run directly on the host if Docker is not usable. If Docker is usable in default mode, tests still run in Docker.
- `--full-access` opts in to full host access. It allows edits outside the target repo in explicit plans and runs configured tests directly on the host. It prints a plain warning. See the Full access section.
- `--root` runs configured tests as root via a normal `sudo` prompt. It requires `--full-access`. Naroth never stores a password and never escalates by itself.
- `--apply-patch` applies `changes.patch` to the original checkout after tests pass. It still makes no commit and no push. It must be given explicitly. See the Apply section.
- `--test-timeout SECONDS` sets the test timeout. The default and cap depend on the level. `MAX` allows up to 900 seconds.
- `--rounds N` overrides the native planner step budget for free-text `--task` for this run. It must be within the level step cap. `MAX` allows up to 80.
- `--plain` forces plain output with no ANSI color and no animation.
- `--color` forces ANSI color output. Animation still needs a real color TTY and level `MAX`.
- `--json` prints only the JSON report on stdout. It never prints the banner or animation to stdout. Warnings still go to stderr.

Exit codes:

- `0`: patch made, after-edit tests passed. If `--apply-patch` was given and there is a repository patch, the patch was applied.
- `1`: failure. This includes a rejected plan, no patch, a planner failure, a failed or timed-out test, a runner error, root authentication failure, or a patch apply error.
- `3`: patch made, but tests were not run because Docker was not usable and neither `--allow-tests` nor `--full-access` was given. This is not a pass.
- `2`: command-line usage error from the argument parser, such as a bad level name or `--root` without `--full-access`.

## Levels

There are five levels in this exact order and spelling: `Simple`, `Smart`, `Super`, `Ultra`, `MAX`. `MAX` always uses all capitals in code, help, docs, and terminal output. The default level is `Smart` when no saved level exists. Use `--level` at startup to set and save the initial level, and `/level [NAME]` inside the chat to show or change it and save it for next time. Switching levels prints the new level's banner, including the full effects for `MAX` and the strong look for `Ultra`, and switches cleanly back to lower levels.

| Level | Plan edit budget | Planner step budget | Planner fallback budget | Test timeout default / cap | Omnivareth effects |
| --- | ---: | ---: | ---: | ---: | --- |
| Simple | 4 | 4 | 0 | 30 / 60 s | quiet: wordmark and plain status lines, no animation |
| Smart | 8 | 8 | 1 | 120 / 180 s | quiet: compact eclipse and wordmark, no animation |
| Super | 16 | 20 | 2 | 180 / 300 s | accent: full eclipse, wordmark, one accent rule, colored diff headers |
| Ultra | 24 | 40 | 3 | 300 / 600 s | strong: full eclipse, block wordmark, strong rule, colored diff lines, real caps below MAX |
| MAX | 32 | 80 | 5 | 480 / 900 s | full: animated banner on a color TTY, block wordmark, strong rule, all effects |

How the budgets work, and where they do not apply:

- **Edit budget** applies to every run. It is the number of edits allowed in an explicit plan. The native free-text planner returns one edit in its current supported cases. A plan with more edits is rejected before any edit. `Simple` allows 4 edits. `Smart` allows 8. `Super` allows 16. `Ultra` allows 24. `MAX` allows 32, the global limit in `config.MAX_EDITS`.
- **Test timeout** applies to every test run when tests run. If `--test-timeout` is omitted, the level default is used. If it is above the level cap, the CLI refuses the run before edits. `Ultra` has a real cap of 600 seconds, one step below `MAX` at 900 seconds.
- **Planner step budget** applies only to free-text `--task` mode. It caps the total planner probes across example-backed candidate checks, symbolic list probes, and the fallback operator check. The reported `planner.steps` value never exceeds the budget; once the budget is spent, later probes do not run. Explicit plan mode uses no planner, so this budget cannot change plan mode. `MAX` uses 80, the global cap.
- **Planner fallback budget** applies only to free-text `--task` mode. At `Simple` the value is 0, so only the primary evidence-backed pass and the symbolic list pass run. Each retry unit unlocks one deterministic fallback pass, up to five: direct two-argument operator wording (`Smart`), absolute difference (`Super`), average (`Ultra`), double/twice, and negated-operator wording (`MAX`). Every fallback candidate must validate with `code_gate69` and match all gathered examples. Values above five have no extra passes. There is no external model retry logic.
- **Project tests are never retried automatically** at any level. A failed test stops the task. Only the native planner fallback passes depend on the fallback budget.
- **Effects** change presentation only. They do not change correctness, tests, or permissions.
- In explicit plan mode, the level changes the edit budget, test timeout cap and default, and terminal effects. It does not change planner step or fallback budgets or test retry behavior. This is stated in every report under `level_budgets.applies` and `level_budgets.note`.
- `MAX` gives the largest configured edit budget, planner step budget, planner fallback budget, test timeout cap, and full animated effects on a color TTY. `Ultra` is one step below `MAX` and keeps real resource caps below it. Full access, root tests, and `--apply-patch` are explicit launch flags. They are available at every level and are not hidden by the level choice.

## Omnivareth terminal theme

Human output uses the Omnivareth theme. It uses deep purple, crimson, and gold accents with ANSI truecolor escape codes only. It uses no third-party UI library. The banner has an eclipse figure and an `OMNIVARETH` wordmark made with plain ASCII characters. Status lines show the current level as `level: <Level>`, plus status, goal, paths, planner, access mode, diff, tests, patches, apply status, and result.

Effects scale with the level:

- `Simple`: quiet. A plain wordmark line and clean status lines. No banner art and no animation.
- `Smart`: quiet. A compact eclipse mark and wordmark. No animation.
- `Super`: some accent. Full eclipse banner, wordmark, one accent rule, colored banner and diff headers.
- `Ultra`: stronger. Full eclipse, block wordmark, strong rule, colored diff lines, and a level bar. Still no animation.
- `MAX`: full effects. The full eclipse banner animates when the output is a color TTY. On a color TTY that cannot animate, or when `--color` is used on a pipe, it prints the full static colored banner. `MAX` also has the strongest bar, rule, and diff colors.

Plain fallback is automatic when stdout is not a terminal, when the `NO_COLOR` environment variable is set, when `TERM=dumb`, or when `--plain` is passed. Plain output contains no ANSI escape sequences and no animation. Terminal control bytes in report data, including ESC sequences in the task goal, changed file text, error text, or paths, are escaped as visible `\xNN` text before rendering. Plain output therefore contains no raw ESC or other control bytes from report data. Colored output adds only the theme's own ANSI codes around the sanitized text. `--color` forces ANSI colors, but animation still requires a real TTY and level `MAX`. `--json` output is pure JSON on stdout and never uses the theme.

Each level also has pure text renderers that return strings: its own banner, prompt marker, status-line marker and separator, spinner frame tuple, and task-report panel order and extra panels. `Simple` puts tests before the diff, `Smart` keeps the diff before tests, `Super` adds a `LEVEL PROFILE` panel, `Ultra` adds an `ULTRA FOCUS` panel and puts the diff before the task result, and `MAX` adds uppercase `MAX PROFILE` and `MAX SIGNALS` panels with the strongest effects. `MAX` keeps its level voice, style line, and extra report panels in uppercase; `Ultra` stays one step below `MAX` without animation. The static colored output strips to the same text as plain output. Tests capture the rendered strings for all five levels and check the clean plain fallback for non-TTY, `NO_COLOR`, `TERM=dumb`, and `--plain`.

## Test flag and warning behavior

The target repository configures its test command in `.naroth.json` at the repository root:

```json
{
  "test": ["python3", "-m", "pytest", "-q"],
  "docker_image": "python:3.12-slim"
}
```

`"test"` is required and must be a JSON list of 1 to 64 nonempty strings. The tokens are passed directly as an argument vector. The CLI does not use a shell. `"docker_image"` is optional. The default is `python:3.12-slim`.

The CLI runs the configured command in a disposable copy of the working copy. It runs it once before edits (`baseline-tests.txt`) and once after edits (`after-tests.txt`). Test side effects in the copy cannot change the recorded repository patch or the retained working copy. In `--full-access` mode, the command still starts in that copy, but it is not isolated from the host.

Rules for running tests in default mode (no `--full-access`):

1. If Docker is installed and the configured image exists locally, the CLI runs the test command in Docker. This works without `--allow-tests`. The CLI never pulls an image.
2. Docker runs use the image ID, `--pull never`, `--network none`, a read-only root, a read-only test copy, a non-root user, `--cap-drop ALL`, `--security-opt no-new-privileges`, and CPU, memory, PID, file, and time limits.
3. If Docker is not usable and neither `--allow-tests` nor `--full-access` is given, the CLI skips tests. It still makes the patch and records the diff. Status is `tests_not_run` and exit code is 3. This is not a pass.
4. If Docker is not usable and `--allow-tests` is given, the CLI runs the configured command directly on the host. It prints a clear warning first:

   `WARNING: running project tests directly on the host WITHOUT a sandbox: <command>. This executes repository code with your user permissions and can read or write files outside the working copy. The code is not trusted.`

5. If Docker is usable, a Docker warning is printed before the run. The warning names the command and image ID. It says that Docker reduces risk but does not prove the code is safe.
6. A baseline failing assertion does not stop the task. It is recorded, and the edit goes ahead. A baseline timeout or runner error stops before edits. A baseline skipped, no-test, or incomplete unittest run is recorded honestly. A failed, timed-out, skipped, zero-test, or incomplete test run after the edit stops the task with a failing status. The CLI does not retry or auto-fix.

For unittest commands (`python3 -m unittest` or a Python test script), the CLI does not trust exit code 0 alone. It parses the unittest summary. A test phase is successful only when the summary reports at least 1 executed test and a plain `OK` with 0 failures, 0 errors, and 0 skipped. Skipped-only or partly skipped runs get `tests_skipped`; zero-test runs get `no_tests`; exit 0 without a complete `Ran N tests ...` plus `OK` summary, such as an early `os._exit(0)`, gets `incomplete_tests`. The CLI wraps real unittest runs with a wrapper in the test child and a supervisor process. The test child receives no token, no result descriptor, and no challenge descriptor; descriptors above 2 are closed before exec. The supervisor process reads the test child's stdout marker lines (the `_naroth_supervise` loop in `runner.py`) and keeps its own record copy, but the child controls that stdout, so test code can print a fake summary and the completion marker lines. This boundary is not tamper-proof: no in-process secret, descriptor split, or echo challenge can prevent that. The in-band challenge handshake is not proof of test execution. The parent counts test methods in the configured unittest sources with an AST scan; a report whose count does not match the source count gets `passed_untrusted` with exit 1, no test skill, and no apply. Every test run result carries an evidence label. `passed_verified` means the evidence comes from outside the test process: the isolated Docker runner, where a supervisor process reads the test child's stdout marker lines and keeps its own record copy, but the child still controls that stdout, so this is a separation boundary, not an unbreakable proof. `naroth verify-ci` does not yield `passed_verified`: it reads only a runs JSON file or stdin supplied by the caller, and a file anyone can write proves nothing. Local or hand-written evidence cannot prove a test ran, so it earns no verified label and no skill. No test process can ever prove its own pass, because anything it can print, a fake test can print too. `passed_unverified` means the tests reported success from inside their own process, including every direct host, root, and sudo run. Both labels may exit 0 and print the summary, but they print and store different status words. A test skill is awarded only for `passed_verified`; a `passed_unverified` run gives no test skill and prints: "Tests reported success. I cannot prove the test code ran, so no test skill is awarded." `tests_failed` gives exit 1 and no test skill in every path. `passed_untrusted` always exits 1, is never counted as a pass, never records a test skill, and never unlocks `--apply-patch`. Other non-pass statuses (`tests_skipped`, `no_tests`, `incomplete_tests`, `ci_unverified`, and `failed`) also fail with exit 1, never count as passed, and never unlock `--apply-patch`. Other configured commands still use their exit code. A baseline with one of those non-pass statuses is recorded honestly; the after-edit run must still meet the success rule. The limit is plain: in-band evidence is never a verified pass. The isolated Docker runner is the only path that yields `passed_verified` (Docker was not available in the build container, so that path was not run here). The `verify-ci` command has no verified path: it reports `ci_unverified` with exit 1 and no skill for a matching success claim (see the `verify-ci` section). Honest in-band pass reports `passed_unverified` with exit 0 and no test skill; honest fail reports `tests_failed` with exit 1 and no test skill in every path; marker forgery in-band reports `passed_unverified` with exit 0 and no test skill.

The warning is honest about what runs. Direct test execution is not sandboxed. Docker is a reduced-risk container, not a security proof against hostile code, test spoofing, or kernel and container escape. Do not run hostile repository code just because this CLI adds limits. Default mode still keeps edits inside the working copy and the original checkout untouched.

## Full access, root, and applying patches

Default mode stays limited. Without `--full-access`:

- A plan edit or native free-text edit outside the working copy is rejected. Paths like `../file` or `/abs/file` fail.
- Free-text native planner reads tracked files inside the working copy only. It has no arbitrary file tool and no shell tool.
- Tests use Docker when usable. Otherwise tests need `--allow-tests` and run directly with a warning. `--root` is refused.
- The original checkout is never edited. No patch is applied without `--apply-patch`.
- No commit or push is made at any time.

### `--full-access`

`--full-access` is an explicit opt-in at launch. It prints a plain warning on stderr and records `full_access.enabled: true` in the report. It does these things:

- **Edits outside the target repo:** In explicit plan mode, an edit path can be absolute or use `..` to point outside the target repository. The outside file must be an existing regular UTF-8 text file of at most 256 KiB, and the old text must occur exactly once. The edit is written directly to the real outside file. Outside edits are recorded in `outside.patch` and in the report under `full_access.outside_edits`. They are not part of the Git repository patch. An absolute path that points into the target repo is mapped to the matching working-copy path, so the original checkout stays untouched unless `--apply-patch` is used. Outside paths with any symlink component are refused before reading or writing. Protected names stay refused even in full-access mode, including `.git`, `.env`, `.env.*`, SSH and cloud credential paths, and private-key filenames such as `id_rsa`, `id_ed25519`, `ssh_host_*_key`, and `.pem`, `.key`, `.p12`, `.pfx`, `.ppk` files.
- **Free-text planner scope:** The native free-text planner only plans edits to tracked Python files inside the working copy, even when `--full-access` is enabled. Use an explicit `--task-file` plan with `--full-access` for edits outside the target repository.
- **Commands outside the target repo:** Configured tests and commands run directly on the host, not in Docker. They keep the test copy as the starting directory, but they are not sandboxed and can read or write other host paths with your permissions. Docker isolation is bypassed even when Docker is installed. The flag itself is the explicit test authorization, so `--allow-tests` is not needed with `--full-access`.
- **Root capability:** If you launch the whole CLI with `sudo` (effective user ID 0) and pass `--full-access`, the configured tests run as root without another prompt. The warning says `AS ROOT`. Alternatively, pass `--root` with `--full-access`. If the CLI is not already root, Naroth finds `sudo`, runs `sudo -v` with your normal terminal so sudo can prompt, then runs the configured test command as `sudo -- <command>`. Naroth never reads or stores a password, never uses `sudo -S`, and never escalates without `--root` or an already-root launch. If sudo authentication fails or is cancelled, the run stops with `baseline_test_error` before any edit is applied. Root runs may reset environment variables through sudo, and created files or run artifacts may be owned by root.

Full-access risks, stated plainly:

- Full access bypasses the target repository boundary and the Docker sandbox. A plan or test command can change or delete files anywhere your user or root can reach.
- Outside file edits are written directly. Naroth saves a unified diff in `outside.patch`, but it does not automatically roll those files back if tests fail.
- Full access does not disable protected-name or symlink checks. Outside symlink paths and protected secret or key names are refused and never written.
- A test command runs repository code. Only use `--full-access` on repositories and commands you choose to trust.
- The native planner has no arbitrary shell tool. Full access applies to explicit plan edits and to the configured test command.
- The warning is plain text so it stays readable in every terminal and in logs.

### `--root`

`--root` requires `--full-access`. Without it, the CLI stops with an error and default mode stays limited. With it, the configured test command runs as root through a normal sudo prompt if needed. If you launch the CLI itself with `sudo naroth run --full-access ...`, the process is already root, so tests run as root directly. Naroth never stores a password and never escalates by itself.

### `--apply-patch`

`--apply-patch` is a separate explicit flag. It works with or without `--full-access`. It applies `changes.patch` to the original checkout only after the after-edit tests report a pass (`passed_verified` or `passed_unverified`). It still makes no commit and no push. The original checkout then shows an uncommitted change. If tests are skipped or fail, or the task is rejected, the patch is not applied and the report records why. If `git apply --check` or `git apply` fails, the status is `apply_failed`, the exit code is 1, and the original checkout is left as it was. Apply the patch by hand if you prefer to review it first.

Apply rule: in-band evidence may apply a patch because the user asked for a code change, but an applied patch is never proof that tests passed. An applied patch never promotes a skill, never commits or pushes, and never counts as self-development evidence. The report records `apply.evidence`, `apply.verified`, and `apply.counts_as_self_development: false`, and only a `passed_verified` report may promote a skill or count as a self-development pass. `--apply-patch` stays locked for `tests_failed`, `passed_untrusted`, `tests_skipped`, `no_tests`, `incomplete_tests`, and other non-pass statuses.

### `verify-ci`

`naroth verify-ci --commit <40-hex> --workflow <exact-full-workflow-path-or-exact-workflow-name> --runs-json <file-or-> [--json]` inspects a GitHub Actions workflow-runs JSON document that the caller supplies from a file or stdin. The command makes no network call and reads no token, so no token is ever read or stored in the repo. It reads untrusted input: a file anyone can write proves nothing, and the command has no authenticated GitHub read because that needs network access or a stored token. It therefore never claims verification: a matching finished run for the exact commit and workflow with `status == "completed"` and `conclusion == "success"` is labelled `ci_unverified`, exits 1, awards no skill, and sets `authenticated: false` and `verified: false`. Local or hand-written evidence cannot prove a test ran, so it earns no verified label and no skill.

The command still checks the input exactly. The commit must be a full 40-character hex SHA that equals the run `head_sha`. If `head_commit` is present, its `id` must equal that exact commit; any mismatch gives `incomplete_tests` with exit 1. The workflow argument must be an exact full path such as `.github/workflows/naroth-cli.yml`, or an exact workflow name with no slash and no `.yml`/`.yaml` suffix; a basename-only argument is refused and no basename match is accepted. The run must carry `path` or `name`: a path request must equal `path` exactly, and a name request must equal `name` exactly; missing fields give `incomplete_tests` with exit 1. A run for any other commit, an unfinished run, a cancelled, skipped, timed-out, or missing-CI run, or no matching run gives `incomplete_tests` with exit 1 and no skill. `failure` maps to `tests_failed` with exit 1 and no skill. When several runs match, the newest run decides. A receipt whose `evidence` label is missing is treated as `passed_unverified`. The command stays off unless `verify-ci` is called. Each run records its caller-supplied result in `~/Naroth/ci-verification.json` (owner-only `0600`) and in self-development memory as an unverified record; that file is a local record of caller input, not proof of a CI run. A `passed_verified` label read from self-development memory is honored only when a CLI-written backing record exists in `~/Naroth/verified-evidence.json` (owner-only `0600`) with a random per-pass id that matches the memory record. For a verify-ci record the CLI also checks the `ci-verification.json` receipt (`0600`, shape, and a 40-hex commit match after trimming outer whitespace and ignoring letter case), but no verify-ci receipt can back a `passed_verified` label because `verify-ci` never writes a verified receipt. A hand-edited memory file alone therefore gives `passed_unverified`, `successes: 0`, `known: false`, and no promotion. This proves only that the CLI code path wrote the matching record; it does not stop a user who can write both owner-only files from forging both together. Fake-client tests cover the rules with no network; there was no authenticated live CI read for round 62, round 63, or round 64.

## Working copy, diffs, and patches

Each run gets a private directory inside the target repository:

```text
<target>/.git/naroth-runs/<run-id>/
  repo/                  working copy on branch naroth/<run-id>, no remote
  task.json or task.txt  the task that was given
  before.patch           diff from HEAD to the owner's state at the start
  changes.patch          diff made by this task (baseline to after)
  after.patch            diff from HEAD to the final working copy
  outside.patch          full-access diffs for files outside the target repo (empty when unused)
  baseline-tests.txt     baseline test log when tests ran
  after-tests.txt        after-edit test log when tests ran
  report.json            machine-readable result
```

- The CLI copies committed HEAD into the working copy and overlays the owner's current tracked changes and non-ignored untracked files. So edits build on what the owner sees now. Ignored files are not copied.
- The working copy has a new branch `naroth/<run-id>`. The CLI removes its `origin` remote. It makes no commit and no push.
- `before.patch` records pre-existing changes against HEAD. `changes.patch` contains only the task's edit inside the repository. `after.patch` combines both.
- The original checkout keeps its files, branch, and HEAD unless `--apply-patch` is given. Only the run directory under `.git` is added. `git status` in the target stays clean if it was clean before.
- Default mode writes only inside the target repository's `.git/naroth-runs` directory. It reads a task file passed from outside the repository, but it does not write there. Full-access mode can write outside files as described above. Tests run in a disposable copy created in a separate temporary directory outside the target repository, so relative paths such as `../repo/...` cannot reach the retained working copy or patches. A direct test run can still write elsewhere on the host because it is not sandboxed. The warning says this.
- To review and apply a patch by hand:

  ```bash
  run="$HOME/naroth-sample/.git/naroth-runs/<run-id>"
  cat "$run/changes.patch"
  cat "$run/outside.patch"
  git -C "$HOME/naroth-sample" apply --check "$run/changes.patch"
  git -C "$HOME/naroth-sample" apply "$run/changes.patch"
  ```

  The CLI never commits or pushes. Runs stay on disk until you remove them. `--apply-patch` is the only way the CLI applies the repository patch to the original checkout.

Protected paths stay blocked by the Naroth-owned path checks in `naroth_cli/repo.py`. This includes `.git`, `.env`, `.env.*`, SSH and cloud credential paths, `credentials`, `secrets`, private-key filenames such as `id_rsa`, `id_dsa`, `id_ecdsa`, `id_ed25519`, their `_sk` variants, `ssh_host_rsa_key`, `ssh_host_dsa_key`, `ssh_host_ecdsa_key`, `ssh_host_ed25519_key`, and `.pem`, `.key`, `.p12`, `.pfx`, `.ppk` files, plus any symlink path. `.naroth.json` is the test configuration and cannot be edited by a task in the repository. The CLI checks that the working copy `.naroth.json` did not change before it runs tests. In full-access mode, outside paths are limited to existing regular UTF-8 text files for explicit plan edits, and protected names and symlink paths are still refused before any read or write. The original target `.naroth.json` stays protected because an absolute path into the original repo is mapped to the working copy.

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
- `edits` has at least 1 edit and at most the selected level's edit budget: 4 for `Simple`, 8 for `Smart`, 16 for `Super`, 24 for `Ultra`, 32 for `MAX`.
- Each edit needs `path`, `old`, and `new`.
- By default, a file must be tracked in Git and be UTF-8 text of at most 256 KiB. With `--full-access`, a path outside the repo can also be an existing regular UTF-8 text file of at most 256 KiB.
- Each `old` text must occur exactly once in that file at the time of the edit.
- All edits are checked against the evolving text before any file is written. A rejected plan makes no edit.
- A plan that changes nothing returns `no_patch`.
- Plan mode cannot create or delete files. It cannot edit untracked files inside the repo.
- With `--full-access`, outside files are edited directly. Inside edits still go to the working copy, and the original checkout stays untouched unless `--apply-patch` is given.

This is deterministic. It is useful for small, known edits and for smoke tests. It does not understand arbitrary natural language.

### Free-text task (`--task`)

`--task` uses Naroth's own native deterministic planner. It reads tracked Python files with `project_structure`, checks candidate return expressions with `code_gate69`, and can use `synthesis65` for supported list wording. It does not call any network or external service, does not use PyTorch, and does not execute repository code while planning. After it makes a plan, the CLI applies the edit in the working copy and runs the configured tests under the rules above.

What the native planner can do now:

- **Explicit named-function matching:** Match explicit repository functions in request, bug-report, defect, operator, and test-pass wording such as `i want add to work`, `there's a bug in add`, `add is buggy`, `add should use + not -`, `use + in add`, and `get the add test passing`, including module-qualified names such as `repo.clip` to disambiguate duplicate function names. It still refuses ambiguous matches and does not match bare English words.
- **Example-backed single-return repair:** Match an explicitly named top-level Python function (for example `add(...)`, `fix add`, or `the add function`) and gather numeric, string, boolean, and `None` examples from the task (for example `2 + 3 = 5`, `return 201`, or `return "v2"`) and literal assertions in real test files (`test_*.py`, `*_test.py`, files under `tests/`, or files targeted by the configured test command). Gathering also resolves module-attribute calls imported from the same file (including dotted module aliases), wrapped `str(...)` results, and `with assertRaises(...)` expected exception examples. Bounded literal `assertIn` substring constraints are gathered only for explicit argument-handling swaps. It tries a bounded set of safe expression changes and accepts one only when `code_gate69` verifies it against every gathered example. It then proposes the minimal text edit from the real file contents. The bounded candidates include operator changes, comparison boundary changes, integer `+1`/`-1` changes, whole-expression `+1`/`-1` wrappers with simple arithmetic simplification, and expected literal constants or strings when the task or signature supports them. Test-facing prompts such as `make the add test pass` use the same repository-assertion evidence path.
- **Explicit return expression:** When the task states a bounded return expression (for example `get add to return a + b` or `Make combine return a + b + 1`), it validates the expression with `code_gate69`, requires it to match every gathered example, and edits only the target function. Conflicts return `planner_failed` with no edit.
- **Default value repair:** Requests such as `Fix the default value of n in repo.clip to MAX_OUTPUT.` use `default-value` to change only the named parameter default in the named function. It supports bounded literal and module-constant defaults, checks omitted-argument repository test calls, and returns `planner_failed` on missing, ambiguous, or conflicting default evidence.
- **Exception type repair:** Requests such as `Fix acorn.parse; invalid source should raise ValueError.` use `exception-type` to replace the exception type in the named function's simple `raise` statements only. It uses task wording and `assertRaises` repository evidence, validates the exception name, and abstains on conflicts, multiple raised types, or missing evidence.
- **Boundary repair:** Off-by-one and comparison requests use `boundary-repair` to try bounded candidates for path-boundary slashes, integer constant offsets, and comparison-neighbor operators. Candidates are verified with `code_gate69` against gathered examples, including string operations, dictionaries, and module constants; missing or conflicting examples return `planner_failed`.
- **Argument handling:** Ordinal argument requests (for example `Make pick handle the second argument`), named/reversed argument wording, and argument swaps (`Swap the arguments in diff`) use `argument-handling`, require gathered evidence agreement, and edit only the named function's expression, including multi-parameter functions with defaults and bounded f-string expressions. A bounded literal `assertIn` check on a direct target call or a local variable bound directly to one target call is verified as a substring constraint and is never treated as an exact return value. The planner abstains on non-literal or indirect assertions, on any failed substring, and when the current expression already satisfies all gathered substrings.
- **Missing branch:** Conditional requests such as `Make bonus work when streak is zero`, `Make maybe handle None`, `Fix repo.path_matches; it is missing the empty prefix case.`, or `... when the path equals the prefix.` use `missing-branch` to insert a single verified guard branch when examples or the task provide the branch return value, preserving the function header, annotations, and defaults. For a multi-statement single-parameter function whose module imports `unicodedata` and whose task names `combining`, it can insert `if unicodedata.combining(<param>): return <example value>` when gathered examples verify it. The bounded evaluator allows only the pure one-character calls `unicodedata.combining`, `unicodedata.category`, and `unicodedata.east_asian_width`. Branch-intent tasks in the multi-statement example path skip integer-constant changes to avoid overfitting. Missing or conflicting branch evidence returns `planner_failed` with no edit, and it abstains when gathered examples already pass.
- **Symbolic list wording:** Match a one-argument function to wording accepted by `synthesis65` (for example `sum of even integers in values`). Before applying a symbolic program, the CLI checks it with the bounded `synthesis65` evaluator against every gathered task and repository example. If there are no examples or any example disagrees, it abstains and records the program as unverified instead of applying it. A program is applied only after it matches all gathered examples.
- **Clear operator wording fallback:** At level `Smart` or higher, if the earlier passes do not produce an edit, it can handle a simple two-argument single-return function when the task has clear operator intent (`sum`/`add` -> `+`, `subtract` -> `-`, `multiply` -> `*`, `divide` -> `//`, `remainder` -> `%`) or explicit symbol wording (`use +`, `add should use + not -`, `switch add to use +`, `replace - with + in add`, `swap - for + in add`) and at least one gathered example. It checks the candidate with `code_gate69` and requires the expression to match every gathered example. It abstains on prose tasks, on tasks with no gathered examples, and when any example disagrees.
- **Missing standard-library import:** When the task asks for a missing import and the target function uses an unimported standard-library module (for example `math` or `re`), it inserts the missing `import` line near the top of the tracked file, after any module docstring or `__future__` imports. It refuses non-standard-library modules and reports the reason instead of guessing a dependency.
- **Safe function rename:** When the task says to rename a function (for example `Rename total_price() to grand_total().`), it renames the top-level definition and AST-verified references across tracked Python files, including imports and attribute calls. It refuses ambiguous local-variable or alias uses, existing names, builtin names, and repositories that hit the 400-file scan limit.
- **Small helper extraction:** When the task asks to add a helper and use it in an existing function (for example `Add a helper square(n) and use it in area(radius).`), it gathers helper examples from repository tests, finds a bounded helper expression verified by `code_gate69`, requires the helper expression to match the target expression after parameter substitution, verifies target examples when present, appends the helper, and replaces the target expression with the helper call. It refuses when helper examples are missing or disagree.
- **Zero-divisor guard:** When the task asks for a guard on a simple division or modulo expression (for example `Add a guard to safe_ratio(a, b) so dividing by zero returns 0.`), it adds an `if <divisor> == 0: return <value>` guard using the task or example value, then verifies every gathered example with the bounded evaluator. It refuses conflicting values or unsupported expressions.

What the native planner cannot do yet:

- It is not a general coding agent. It does not claim to understand arbitrary requests or plans outside the narrow cases above.
- It does not handle classes or methods, arbitrary multi-statement function bodies outside the bounded pure subset, decorators, general default-argument expressions (it can repair one named default value), `*args`/`**kwargs`, non-Python files, file creation or deletion, or edits outside the working copy. Multi-statement repairs change one bounded condition expression, extend a literal membership tuple from a failing example, or insert the narrow bounded `unicodedata.combining` branch inside the named function. The zero-divisor guard and missing-branch guards are the only new statements it creates.
- It skips protected paths and tracked symlinks before reading file content, so a symlink cannot expose a file outside the working copy. It reads at most 400 tracked regular Python files, gathers at most 24 examples, and abstains if more examples or conflicting examples are found. It checks only a bounded number of candidate expressions controlled by `--rounds` and the level step budget. The total reported planner steps never exceed the step budget.
- It does not call a neural model or use the PyTorch-dependent `code_reading.py`. The shipped path stays Naroth-owned standard-library code.
- If it cannot make an evidence-backed plan, it stops honestly with status `planner_failed`, no changed files, and an error that tells you to use `--task-file` explicit plans.
- It does not see test output and there is no automatic repair loop after a failed test. A failed test stops the task.

## What Naroth can do now

- Run a local CLI on Linux with no `apt`, `pip`, PyTorch, API key, cloud service, external model service, or third-party package. It uses only Naroth code and the Python standard library.
- Open an interactive Omnivareth chat from `naroth`, `Naroth`, or `naroth chat`, with `/level` switching, `/repo`, `/repos`, numbered `/repo NUMBER` selection, `/help`, `/exit`, and `/` menu, using the real CLI task flow and keeping optional flags off by default.
- Give each level a distinct deterministic local voice for greetings and small talk, and change the voice when `/level` changes. Route each typed line by intent: repo questions get answers from real inspected files, change requests plan, edit, test, and explain in plain words, test-run requests run the configured tests only, and general questions that cannot be answered from the repo or a real run get one clear no-guess line.
- Keep a small plain self-development memory at `~/Naroth/self-development.json` with runs, failures, lessons, and skills, and reuse it so a failed task type gets a different plan and repeated real successes become known skills. Run `naroth self-check` to inspect its own code and tests, report gaps and skills, and optionally run its own real test suite with `--run-tests`.
- Show a rounded banner with the Naroth version, a prompt line with the target repo, level, and `OMNIVARETH` name, rounded panels for run steps, task result, diff, and test summary, a compact status bar with level, repo, and state, tidy colored diffs with jade additions and crimson removals, a short help panel, and a TTY progress spinner. Simple, Smart, Super, Ultra, and MAX keep distinct effects and step markers; MAX stays bold, animated, and all caps in voice. Plain mode, `NO_COLOR`, `TERM=dumb`, non-TTY, and JSON output stay clean with no raw escape codes or animation.
- Show readable `scan`, `plan`, `edit`, `test`, and `result` step lines in reports and in chat after a task, derived from the real report data. Interactive chat keeps the startup banner once instead of repeating it above every task report.
- Run `naroth self-test` to prove the loop on a temporary toy repository.
- Make a real isolated working copy and branch inside a target Git repository by default.
- Apply a validated explicit edit plan, or use the narrow native deterministic planner for supported free-text tasks with no network calls. The planner enforces its step budget and verifies example-backed, explicit-return, default-value, exception-type, boundary-repair, argument-handling, missing-branch, symbolic, fallback, import, rename, helper, and guard plans against gathered evidence and examples before applying them.
- Choose one of five levels in this order: `Simple`, `Smart`, `Super`, `Ultra`, `MAX`. Each level has real budgets and distinct Omnivareth effects.
- Show the current level, clean status lines, eclipse banner, and `OMNIVARETH` wordmark. Fall back to plain text when color or animation is unavailable. Escape terminal control bytes in goal, diff, error, path, and other report data before human output, so `--plain` has no raw ESC or control injection.
- Record before, task, and after patches, plus a JSON report.
- Run the repository's configured test command with an explicit `--allow-tests` flag or in Docker when a local image is usable in default mode. For unittest commands, require a complete `OK` summary with at least 1 executed test and 0 failures, 0 errors, and 0 skipped; skipped, zero-test, and incomplete runs fail and do not unlock apply.
- Print a clear warning about what test command runs and whether it is sandboxed.
- Opt in to `--full-access` for explicit plan edits and configured commands outside the target repo, and opt in to `--root` for tests as root via a normal sudo prompt. Launching the CLI with `sudo` and `--full-access` runs tests as root directly. Protected names and symlink paths stay refused.
- Apply `changes.patch` to the original checkout only with explicit `--apply-patch`, only after a real passing test run. Still no auto-commit and no auto-push.
- Report pass, test failure, skipped tests, no tests, incomplete test runs, no patch, rejected task, planner failure, root auth failure, or apply failure honestly.

## Interface notes for Worker 9

The CLI interface stays stable for the self-development work on Worker 9's branch. No existing command, flag, report field, or planner strategy name was removed. The new planner strategy names are additive: `missing-import`, `rename-function`, `add-helper`, `add-guard`, `explicit-return`, `argument-handling`, `missing-branch`, `default-value`, `exception-type`, `boundary-repair`, `keyword-absolute-difference`, `keyword-average`, `keyword-double`, and `keyword-negated`. Existing `example-repair`, `symbolic65-list`, and `keyword-operator` remain. `--full-access` still requires an explicit flag, runs configured tests directly without `--allow-tests`, and never requests sudo unless `--root` is also given. The native planner still edits only tracked Python files in the working copy and still abstains with `planner_failed` and no edit when evidence is missing or conflicting. The tracked 21-prompt probe list is in `collaboration/laptop-coding-cli-probe-21.md`, and the fresh 36-prompt real-code probe list is in `collaboration/laptop-coding-cli-real-probe.md`.

## Terminal UI polish verification

On December 18, 2026, the terminal UI pass was reviewed at Simple, Smart, Super, Ultra, and MAX. Real CLI output tests in `naroth/tests/test_naroth_cli.py` now cover the banner and version, prompt with level and repo, all five voices and greetings, the run-step lines and status bar, aligned boxes, short help, and plain/`NO_COLOR`/`TERM=dumb` fallback with no ANSI leaks. Seven focused rendering mutations (banner version, prompt repo, step result label, plain color gate, step sanitization, level markers, and MAX-only animation) were all killed. The full CLI test suite, `./bin/naroth self-test`, and the 55-case audit passed.

On December 19, 2026, Batch 18 made the terminal look pure string rendering per level: each level has its own banner, prompt marker, status-line marker and separator, spinner frames, style line, and task-report panel order or extra panels. `MAX` keeps its level name, voice, style line, and extra panels in uppercase and keeps the strongest effects; `Ultra` stays one step below `MAX` without animation. The clean plain fallback covers non-TTY output, `NO_COLOR`, `TERM=dumb`, and `--plain`. Retry budgets now add up to five real, example-verified fallback passes (direct operator, absolute difference, average, double/twice, and negated operator). The full CLI suite (232 tests) passed twice, and 33 focused mutants on the new code were all killed. Real TTY colors, spinner motion, and MAX animation still were not judged by eye in the build container; fake-TTY tests cover the rendered strings, gates, and frame selection.

On December 19, 2026, Batch 19 added `naroth/naroth_cli/presenter.py` with the deterministic `SessionPresenter`. The presenter takes an injectable clock and output writer. During one live chat session it prints the level banner at start, returns prompts with the level marker, writes the level status line, advances the level spinner frames from the clock only while work is in progress and stops on done, and writes the level task report layout at the end. The report now shows the real planner `attempts` and `steps` counts. `ChatSession` routes banner, status, prompt, step output, task spinner, and final report through the presenter, and accepts `clock`, `writer`, `env`, `width`, and `presenter` injection. Plain fallback output is identical in content for non-TTY, `NO_COLOR`, `TERM=dumb`, and `--plain`. `MAX` keeps the strongest banner animation and longest spinner frame set; `Ultra` stays one step below with no banner animation. Four focused tests cover fake-clock/fake-writer start, mid-work, done, fallback, every level, a live chat session, and a real end-to-end level run (test count: see the loader). Eighteen focused mutants on the presenter, chat wiring, and report counts were all killed. Real TTY colors, spinner motion, and MAX animation still were not judged by eye in the build container.

On December 19, 2026, Batch 20 widened automatic repository discovery. The chat checks cwd upward to the nearest Git repository, stopping at home or after `MAX_SCAN_PARENTS` (4) parents. It also checks immediate child directories of cwd, then immediate children of home and the common folders under home. The scan skips hidden directories, `SCAN_SKIP_DIRS`, and symlinks, including symlink loops. The total directory entries visited across the scan share `MAX_SCAN_ENTRIES` (300), with `MAX_SCAN_DIRS` (300) as a directory cap and `MAX_SCAN_REPOS` (50) as a repository cap. Repositories are returned nearest-first, and startup picks the remembered last repo when it is still a candidate. Seven focused tests cover the upward walk, the parent cap, the home boundary, immediate cwd and home children, skip rules and symlink loops, the entry cap, remembered repo and `/repo` behavior, and the no-repo reply at every level (test count: see the loader).

On December 19, 2026, Batch 21 added interactive terminal conveniences. `/help` now renders the command list in each level's voice and layout. `/status` shows the current level, selected repository, how it was chosen (`remembered`, `scan`, or `explicit`), state, and the last task result summary when a task has run. In a real interactive TTY, readline enables Up and Down command history recall and Tab slash-command completion (`/help`, `/status`, `/repo`, `/level`, `/exit`, `/quit`). The readline setup is injectable through `ChatSession(readline_module=...)`, restores the previous completer, delimiters, Tab binding, and history at session end, and is skipped with no escape codes for `--plain`, non-TTY input or output, `NO_COLOR`, and `TERM=dumb`; a missing `readline` module also falls back to the simple input path. Five focused tests cover level help layouts, status repo choices and last task summaries, readline history/completion registration and state restore, the TTY gate, and plain paths (test count: see the loader). Real interactive TTY keys and colors were not judged by eye in the build container.

On December 19, 2026, Batch 22 fixed two repository discovery bugs from the Batch 20 audit. Direct children of home now come before repositories inside home common folders, so distance from home and cwd decides the order first; ties stay alphabetical. Common folders are scanned for immediate children only, so a repository two levels below a common folder is not discovered. The existing parent, entry, directory, repository, skip, home-boundary, and symlink rules are unchanged. Two focused tests cover the ordering and the one-level common-folder limit (test count: see the loader).

On December 19, 2026, `/repos` and numbered `/repo NUMBER` selection were added to the chat. `/repos` lists the repositories the auto-scan found with a number, name, path, and current-target marker in every level voice. `/repo NUMBER` selects from the most recent `/repos` list, updates the target and status, remembers the repo, and keeps that choice for later tasks. Unknown or stale numbers, and numbers used before `/repos`, get a level-voice error and no rescan. `/repo PATH` keeps its existing behavior, and Tab completion now includes `/repos`. Discovery rules, caps, and skip rules are unchanged. Five focused tests cover list output at all levels, selection by number, unknown, stale, no-list, and empty-list errors at all levels, path selection, and help/completion (test count: see the loader).

On December 19, 2026, the startup launch panel was extended in place (the existing `OMNIVARETH CHAT` panel; no second panel). It shows the CLI name and version, exact level casing, repo name and path or `repo: no repo yet`, Git branch and clean or dirty tree, and one hint line naming `/repos`, `/level`, and `/help`, in each level voice. Git info uses one bounded read-only status call; a non-Git folder, missing Git, gone path, error, or timeout shows a short line instead of crashing or delaying startup. Existing level voices, colors, prompt, and discovery rules are unchanged. Four focused tests cover panel lines and level voices, the no-repo case, non-Git, path-gone, missing-Git, and timeout cases, and the dirty-tree case (test count: see the loader).

## Disposable checkout verification

On December 17, 2026, a fresh temporary clone of `work/laptop-coding-cli` was checked outside the live `~/Naroth` checkout. The exact no-overwrite setup step above created `.naroth.json` with the exact test list. A temporary tracked task fixture was added only inside that disposable checkout.

The exact interactive launch command was run from the disposable checkout root:

```bash
./bin/naroth --level MAX --full-access
```

No `--allow-tests` flag and no sudo were used. Full access ran the configured tests directly on the host as the normal user (`root_requested: false`, `run_as_root: false`).

- Startup validated the config and showed `STATE ready`.
- `Hello`, `Who are you`, and `What are your current capabilities` each got the MAX voice reply and made no run directory.
- The real task `Fix add() so 2 + 3 = 5.` ran the exact configured test command. Baseline tests failed on the disposable fixture, after-edit tests passed (`Ran 81 tests`, `OK`), report status was `passed`, level was `MAX`, and the original checkout stayed unchanged.
- The disposable checkout and temporary files were removed afterward.

A separate 20-task practice run used disposable toy repositories with the exact configured test list and the same interactive launch (`./bin/naroth --level MAX --full-access`, no `--allow-tests`, no sudo). Before the planner fixes, 5 tasks passed and 15 abstained honestly. After the fixes, 16 tasks passed, 4 abstained honestly (comment-only, docstring-only, test-only, and an unsupported authentication task), and 0 failed. Every abstain left the original checkout unchanged. All 16 passing tasks ran the configured tests directly as the normal user with `root_requested: false` and `run_as_root: false`. This practice result is not proof of general capability; Worker 7 keeps separate hidden holdout tasks.

## What Naroth cannot do yet

- The native free-text planner cannot plan general repository edits. It handles only the narrow evidence-backed cases listed above. For other tasks, write an explicit `--task-file` plan.
- There is no GUI.
- Plan mode and the native free-text planner cannot create or delete files, edit untracked files inside the repo, edit binary or oversized files, or follow symlinks. Native free-text edits are limited to tracked Python source in the working copy. Outside plan edits require `--full-access` and an existing regular text file.
- There is no arbitrary shell command tool. Full access applies to explicit plan edits and the configured test command.
- There is no automatic repair loop after a failed test. Project tests are never retried automatically.
- Planner step and fallback budgets do not change explicit plan mode. The planner retry budget adds one real fallback pass per unit up to five, and every pass still requires gathered examples and bounded verification.
- Root sudo prompt behavior, real interactive TTY line input, Ctrl+C/Ctrl+D key handling, and real TTY animation and spinner were not verified in the build container. They need a terminal on the laptop. The chat loop, piped input, level banners, fake-TTY animation and spinner, and both launcher names are covered by tests.
- Docker mode needs a locally preloaded image with your project's tools. Tests that need to write inside the repository may fail because the test copy is read-only. Full access bypasses Docker.
- Linked Git worktrees (a `.git` file instead of a directory) are refused.
- Default mode does not apply the patch or edit outside the repo. Full access and `--apply-patch` are explicit owner opt-ins.
- It is not a security boundary for untrusted code.

## Checks

Run the tracked regression gate from `naroth-cli/` before every push:

```bash
cd /path/to/Naroth/naroth-cli
PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py
```

The gate runs the full CLI tests, `./bin/naroth self-test`, the frozen 55-case audit, the 36-prompt real-code probe, the 30-prompt generalization probe, the bounded body/guard/loop probes, the 5-case equality-neighbor probe, the 4-case real unmodified-function probe, the 11-case real unmodified-function family probe, and a plain/ANSI output check. It prints one PASS/FAIL line per check, the exact commit hash, the test count, and the probe fixed/abstain/fail counts. It exits 0 only when every check passes. All probes run only in disposable copies, and the gate confirms the real checkout has the same HEAD, status, and diff afterwards.

Run the CLI tests and the self-test from the Naroth checkout:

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

## Real unmodified-function probe

The tracked probe [laptop-coding-cli-real-function-probe.md](laptop-coding-cli-real-function-probe.md) runs the planner end to end on four full tracked functions without projection or trimming: `theme._fg`, `repo._protected_part`, `synthesis65.checked_input`, and `atlas.bound`. In disposable checkouts it changed one operator in each full function, ran real `unittest` files before and after, and produced the exact planner diff: 4 fixed / 0 abstain / 0 fail. This exposed and fixed three narrow gaps: gathering omitted positional default arguments, gathering `assertTrue`/`assertFalse` boolean assertions, and bounded `list`/`tuple`/`str` repetition in the evaluator. The focused regression test killed all 12 new mutants, two full CLI runs passed (207 tests each), and gate `real-function-probe-4` passed 4/0/0.

## Real unmodified-function family probe

The tracked probe [laptop-coding-cli-real-function-families.md](laptop-coding-cli-real-function-families.md) covers 11 full tracked functions from different files without projection or trimming: `seth_code91.prefix_value` (rename-function), `project_logs.excerpt` (boundary comparison), `acorn.canonical` (missing-import), `config.load_task_plan` (default-value), `levels.get_level` (exception-type), `selfdev_policy97.log` (argument-handling), and `selfdev_review97.require` (single-if guard). In disposable checkouts all seven produced exact expected planner diffs with baseline failure and after-test pass: 7 fixed / 4 abstain / 0 fail. Four more real functions (`self_verify.nodes` while-loop, `calculation_review.statement_bound` for-loop, `release_updater.version` regex guard, and `context86.valid_key` add-helper) were honest abstains with no edit and recorded reasons. The real returnless raise-only guard in `selfdev_review97.require` exposed a narrow planner gap: single-if guard shape now accepts a lone `if ...: raise ...` with no trailing return, while still refusing a return guard without a final return. The focused regression test killed all 4 new mutants, two full CLI runs passed (208 tests each), and gate `real-function-families-probe-11` passed 7/4/0.

## Equality-neighbor audit fixes

The audit follow-up [laptop-coding-cli-equality-neighbor-probe.md](laptop-coding-cli-equality-neighbor-probe.md) closes two wrong-edit cases still present at `5424e3a`: chained lower-bound equality neighbor pinning (`0 <= x <= 10` and `5 <= x <= 10` accepted `0 == x <= 10` / `5 == x <= 10`) and while-loop equality (`count_to_five` accepted `while i != 5:`). Both reproduced at the tip before the fix. Operand-aware neighbor direction now covers both operand orders and both bounds, including `10 >= x >= 0`; while-loop candidate condition snapshots now reject `!=` unless both neighbors are pinned, and accept the correct `while i < 5:` when examples support it. New exact-diff regression tests and the tracked gate probe `equality-neighbor-probe-5` verify five cases; the probe supports optional expected/forbidden edit checks. All 6 new mutants were killed, two full CLI runs passed (210 tests each), and gate `equality-neighbor-probe-5` passed 5/0/0.

The real Docker runner path, real sudo prompts, and real TTY animation and key handling on the owner's laptop were not run in the build container because Docker was not available and the container is not the owner's ThinkPad terminal. Their command construction, gating, and failure handling are covered by unit tests. The chat uses real subprocess tests with piped stdin, fake input for Ctrl+C/Ctrl+D, and both `bin/naroth` and `bin/Naroth` launchers. The MAX interactive launch was also run in a PTY on a disposable checkout. Regression tests cover first-run config states (missing, directory, symlink, empty, invalid JSON, valid), the exact no-overwrite setup step and test list, one status bar per state change, CJK display-width alignment, plain startup and run errors sanitized on stderr, skipped, zero-test, and early-exit test runs not passing or applying; test-copy side effects not reaching the work copy or patch; control-byte sanitization in plain output; planner step caps at every level with `--rounds 1`; tracked symlink and symlink-chain scan refusal; prose fallback refusal and example verification; test-file-only assertion evidence and configured test targets; example overflow and conflict abstention; full-access symlink, symlinked-parent, `.git/config`, and protected-name refusal; protected private-key filenames; setup commands in a fresh HOME; level voices and level-switch voice changes; rounded panels, status bar, slash menu, and diff markers; fake-TTY spinner and MAX animation; and plain, `NO_COLOR`, non-TTY, and JSON cleanliness. The native free-text planner was tested on real local toy repositories through the real CLI, but broad repository tasks remain unsupported and untested. The owner should verify Docker, sudo, animated output, the TTY spinner, interactive key handling, and their own real repositories on the laptop.

On December 19, 2026, Batch 24 added read-only post-task usage output to the chat. `/diff` prints the last task run's recorded unified diff, reading the in-session report or the newest recorded `report.json` under `.git/naroth-runs` (and `changes.patch` when the report diff is empty) without writing to the repo. It shows at most 200 diff lines and 20 files and prints a clear `more lines not shown` line in level voice when cut; no task yet and changed-nothing cases get level-voice replies. Every task report now ends with one short usage line using real report values: files changed, lines added, lines removed, planner steps, and test commands actually run (baseline and after phases with a recorded command). `/diff` is listed in `/help` and Tab completion. Plain fallback (non-TTY, `NO_COLOR`, `TERM=dumb`, and `--plain`) keeps the same usage line and `/diff` content with no color or cursor control, and all five levels have distinct voices. Five focused tests cover a real changed task, a no-change task, no task yet, line and file cuts, and plain fallback modes with a fake writer and temporary repos (test count: see the loader).

On December 19, 2026, Batch 25 added an opt-in edit approval gate to the chat. `/approve on` and `/approve off` switch the gate in every level voice, default off, and save the setting with the level in the existing user state file; the setting restores on launch. With approval on, a task that records file changes shows the proposed unified diff with the same 200-line and 20-file limits as `/diff`, then asks a short level-voice yes/no question. `y` or `yes` continues normally (and applies the patch to the original checkout only when `--apply-patch` was requested; that apply is deferred until approval); any other answer, empty input, or end of input cancels, removes the task's run directory, writes nothing to the repo, and says so. No-edit tasks run without a prompt. Plain mode keeps the prompt and diff free of color and cursor control. A non-interactive input stream cancels without waiting and explains why. `/help` and `/status` show the current approval setting, and Tab completion includes `/approve`. Seven focused tests use a fake writer and scripted input for yes, no, other, empty, end of input, no-edit tasks, saved and restored settings, plain modes, non-interactive streams, diff cuts, and a real cancelled task with a clean temp repo (test count: see the loader).

On December 19, 2026, Batch 26 added `/compact` to keep chat context bounded. The chat records completed task and conversation turns in the user session file `.naroth/session.json` under HOME (owner-only permissions, same safety checks as the state file). `/compact` folds older turns into one short `Summary: folded N turns into one line (...)` line and keeps the newest six turns whole; the turn budget target is explicit in the `context: N folded, M kept (turn budget target: keep newest 6)` line shown after compacting. The folded summary and counts are saved to the session file, so a relaunch restores the short form and does not keep or replay dropped turns; startup shows the restored summary and context counts when a fold exists. `/status` shows the kept and folded counts in every level layout, and `/help` plus Tab completion list `/compact` in every level. When there are six or fewer turns, `/compact` says there is nothing to fold in the level voice and changes nothing. Five focused chat tests cover folding eight turns in every level voice, the saved session file with dropped turns removed, relaunch restoration, nothing-to-fold with an untouched session file, `/help` and `/status` lines, and repo HEAD, status, and diffs remaining unchanged on dirty and untracked fixture files (test count: see the loader).

On December 19, 2026, Batch 27 added `/new` to start a fresh conversation without leaving the chat. `/new` clears recorded turns, folded counts, the folded summary, and the last-task status, then rewrites the user session file empty, so a relaunch starts with zero kept and zero folded turns and does not replay old turns. The current level, approval setting, chosen repository (including an auto-scanned repository without a new scan), state file, and repository files stay as they are. `/new` prints one level-voice line (MAX: `fresh board. same tools. go.`), `/status` shows `context: 0 folded, 0 kept`, and `/help` plus Tab completion list `/new` in every level. When there is no conversation yet, `/new` says so in the level voice and changes nothing. Five focused chat tests cover resetting turns and folded counts in every level voice, empty `/new` with an untouched session file, relaunch with no old-turn replay, preserved level and auto-scanned repo without rescanning, zero `/status` counts, `/help` lines, and repo HEAD, status, and diffs remaining unchanged on dirty and untracked fixture files (test count: see the loader).

On December 19, 2026, Batch 28 added `/init` to write a short project instruction file. `/init` scans the current repository without editing sources and writes `NAROTH.md` at its root with four fixed sections: what the project is, entry points, how to run the tests, and detected conventions. The file stays under 40 lines and plainly says `Not detected: could not detect ...` when the README, manifest, entry point, test command, or source/test layout is missing. On every launch, if `NAROTH.md` exists, the CLI loads it read-only as session context, prints `instruction: NAROTH.md loaded as session context (N lines)`, and shows the same line in `/status`; if the file is absent, startup and status are unchanged. `/init` asks a level-voice yes/no question before overwriting an existing `NAROTH.md`; only `y` or `yes` overwrites, while no, an empty answer, end of input, or non-interactive input leaves the file untouched. `/help` and Tab completion list `/init` in every level. Five focused chat tests cover writing on a repo without the file, refusing overwrite on no/empty/EOF, overwriting on yes, loading at launch with the `/status` line and absent-file no-change, `/help` in all five levels, and HEAD, status, and diff showing only the new `NAROTH.md` with no source edits (test count: see the loader).

On December 19, 2026, Batch 29 added `/undo` to take back the most recent Naroth turn safely. Before Naroth writes a file, it records one journal entry per edited file in `~/.naroth/undo.json` (owner-only `0600`, directory `0700`) with the pre-edit bytes in base64, their SHA-256, the new file SHA-256, existence flag, and mode. The journal covers core `--apply-patch` writes, chat-approved patch apply, full-access outside-plan edits, and `/init` writes, and keeps turns bounded with an oldest-first drop counter. `/undo` preflights the newest journal turn and refuses with one level-voice line and no changes when no repository is selected, the journal is empty, the turn is too old to have a journal, a path is outside the current repo, or a path is protected (including `.git`). For an allowed turn it processes files newest-first, restores old bytes atomically only when the disk file still hashes to the recorded new hash, prints each path with its restored line count, and skips edited-since, missing, created, non-regular, or write-failed files with a level-voice reason while leaving them untouched. It never deletes files, never touches `.git`, and consumes the turn after processing. `/help` lists `/undo` and Tab completion includes it in every level, while `/status` shows `undo: N step(s) available`. Six focused chat tests cover exact byte/SHA restoration for one file through the CLI, several files in one turn newest-first with per-file line counts, skipping an edited-since file while restoring another, empty and too-old refusals in all five levels, outside-repo and full-access outside-path refusals with the journal kept, no `.git` writes or protected-path writes, `/status` counts, and `/help` in all five levels (test count: see the loader).

On December 19, 2026, Batch 30 added `/redo` as the partner to `/undo`. When `/undo` restores a turn, it keeps that turn in the journal's redo stack with the post-edit bytes in base64, the new file hash, and the hash of the file after the restore. `/redo` restores the newest undone turn byte for byte after checking that every file still hashes to the post-undo hash, and pushes the turn back onto the undo stack so `/undo` and `/redo` can alternate. `/redo` refuses with one level-voice line and no changes when there is nothing to redo, when a file changed or disappeared since the undo, when a turn belongs to another repo or contains a path outside the current repo, or when a path is protected (including `.git`). Redo never deletes files, never writes files Naroth did not write, and never touches `.git`. Undo and redo history stays bounded at 10 turns with oldest-first pruning, and `/status` now shows both counts as `undo: N  redo: M`. `/help` and Tab completion list `/redo` in every level, with distinct help lines for all five voices. Five focused chat tests cover undo/redo/undo/redo in a row with exact byte hashes and status counts, nothing-to-redo in all levels, changed-since-undo and missing-file refusal, outside-repo refusal plus protected `.git` refusal with git snapshots unchanged, bounded history pruning, and `/help` in all five levels (test count: see the loader).

On December 19, 2026, Batch 31 rebuilt `/diff` as a read-only repository diff. `/diff` compares the current work tree against the base commit Naroth recorded for the latest task and prints a bounded unified diff with per-file headers, old and new line numbers, and marked added and removed lines. It uses only read-only Git commands with `--no-pager`, no pager process, no prompts, and stdin closed, and it never adds, checks out, or stashes. `/diff <path>` filters to one repo-relative or absolute in-repo file. `/diff --stat` prints only per-file change counts and the summary total. The handler falls back to the recorded task diff after `/undo` when the work tree is back at the base state, so `/undo`, `/redo`, and step-back/forward show the same diff for a restore. Refusals print one level-voice message and no diff when nothing changed, the path is outside the repo, the path is protected (including `.git`), the target is not a Git repo, or Naroth has no base commit to compare with. Binary changes show Git's `Binary files ... differ` line and a `Bin` count in `--stat`, never raw NUL bytes. `/status` now shows `diff: N file(s)`. `/help` lists `/diff [PATH]` and `--stat` with one distinct line per voice in all five levels, and Tab completion already includes `/diff`. Eight focused tests cover a one-file applied diff with status and unchanged `.git`, a two-file diff with single-path filters, `--stat` counts and totals, equal diffs and stats after `/undo` and `/redo`, a tracked working-tree binary and a recorded-report binary, no-task/no-change/non-Git/no-repo/no-base refusals, outside and protected path refusals plus an unchanged-file path refusal, and `/help` in all five levels (test count: see the loader).

On December 20, 2026, Batch 32 added `/clear` to reset the chat context and shown history while keeping the current level, target repository, and undo/redo history. `/clear` clears recorded turns, folded counts, the folded summary, and the last-task summary from memory and the user session file, then prints one level-voice confirmation. It refuses with a clear level-voice line and leaves history unchanged while an approval prompt is waiting, while a task command is still running, or when extra arguments are given; `/clear` typed at an approval prompt is refused and the prompt stays open. `/status` now shows `history: N turn(s)` before and after clearing in every level layout. `/clear` never writes target repository files or the undo journal. `/help` and Tab completion list `/clear` in all five levels with distinct help lines. Six focused chat tests cover status history counts, saved empty session and repo snapshot, extra-argument refusal, pending-approval refusal (callback and typed at the prompt), running-command refusal, kept undo and redo history through undo/redo after clearing, last-level voice greeting and reply, help lines, and completion (test count: see the loader).

On December 20, 2026, Batch 33 added session resume with `naroth --continue` and the chat command `/resume`. The chat saves a small bounded JSON file at `~/Naroth/.naroth-session.json` on a clean exit and after each turn; it holds the version, last level, resolved repository path, the undo/redo journal path, undo and redo counts, and up to six recent prompt/reply pairs as short plain text. It never stores environment values, secrets, file contents, or diffs. `naroth --continue` (or `naroth chat --continue`) loads it, prints one short level-voice line naming the repository and level, and applies the repository and level like `/repo` and `/level`, restoring the saved history. A launch with no flag does not load or delete the saved file; an untouched fresh start leaves an existing file byte-for-byte unchanged. Corrupt JSON, wrong shape or missing fields, files over the 16 KiB limit, and saved repository paths that are missing or not Git repositories are refused with one plain message that explains why and starts fresh without crashing. `/resume` runs the same load and application inside an open chat. `/help` lists `/resume` and `--continue` in all five level voices, Tab completion includes `/resume`, and the CLI help lists `--continue`. Eleven focused tests cover save and resume of level, repository, journal reference and history in all five levels, clean-exit save, missing and non-Git repositories, corrupt JSON, wrong shape or missing fields, oversized files, no saved session, fresh starts leaving the saved file unchanged, no secrets/env/file contents/diffs in the file, and `/resume` inside a chat (test count: see the loader).

On December 20, 2026, Batch 34 made chat sessions a small numbered list under `~/Naroth/sessions/`. Each session lives in its own bounded `session-<n>.json` file (16 KiB max, mode `0600`), with the same level, repo, journal, counts, and short prompt/reply history fields as before. A small bounded owner-only index at `~/Naroth/.naroth-sessions.json` holds `version`, `count`, and the last used number. `naroth --continue` resumes the last session, `naroth --continue <n>` resumes session `n`, `/sessions` lists up to 10 sessions newest first with number, level, repo name, and the first short line of the first prompt, and `/sessions <n>` restores that session like `/resume`. `/sessions remove <n>` deletes one saved session and refuses to remove the session in use with plain words and no traceback. The list is capped at 20 sessions; a new session over the cap is refused with a plain message naming the number to free with `/sessions remove <n>`. When the legacy `~/Naroth/.naroth-session.json` exists and the new sessions folder is empty, it is imported once as session 1 with a one-time notice; the legacy file is never deleted. Batch 33 refusals for missing repo, non-Git repo, corrupt JSON, wrong shape or missing fields, oversized files, and no saved session still apply to both legacy migration and numbered session files. Saved session files and `.bak` backups store only bounded prompt/reply history, folded summary/counts, and session metadata (level, repo, journal path, undo/redo counts), while the index stores only version, count, and last; recognized credential shapes (tokens, bearer headers, JWTs, PEM private-key blocks across joined stored lines, secret-like `key=value` entries) and non-benign environment values of six or more characters are replaced with `[redacted]` on the save path, in task-report rows (including the `goal:` box) and status `last goal` text, and in task routing; existing old and numbered session files are scrubbed in place on start, old-file `.bak` backups are written only after scrubbing at mode 0600, legacy `~/.naroth/session.json` is imported once into session 1 without deletion, and task-run diff and file-content fields are not stored. `/help` and completion list `/sessions` in all five level voices, with MAX uppercase. Seven focused tests cover list ordering and the 10-line cap, numbered resume by CLI and `/sessions <n>`, the 20-session cap and freeing a slot, remove and remove-in-use refusal, legacy migration with the old file kept, help/completion/five voices, and no secrets in any saved file (test count: see the loader).

On December 20, 2026, Batch 35 added real terminal talk, small self-development memory, `naroth self-check`, and level accents in place. The CLI reads each typed line and routes it as a repo question, change request, test run, general question, small talk, or unclear input. Repo questions use a fresh bounded scan and Python AST inventory to answer with real files, paths, line counts, symbols, test counts, and the configured test command, with no task run and no canned lines; an unknown general question gets one clear no-guess line in the current level voice (Smart: `I can't answer that from the repo or a real run, and I won't guess.`; MAX is uppercase with `MAX`) and no invented facts. Change requests plan, show live thinking, reading, editing, and running-test status, run the configured tests, and explain in one plain line what file changed and why the result changed; test-run requests run the configured tests only with no edit plan and report pass or failure honestly. All five levels keep their voices. A small pretty-printed JSON memory at `~/Naroth/self-development.json` (owner-only `0600`, bounded, atomic) records real runs, task types, tests, failures, and lessons; a failure records the failed strategy so the next run of that type skips it and takes a different plan, and two `passed_verified` task or test passes make a known skill; a missing evidence label counts as unverified. `naroth self-check` inspects the package modules and test file, reports module and line counts, code and test gaps, known and pending skills, lessons, and memory runs without faking progress, and `--run-tests` executes the real CLI test suite and records a skill only when that run carries the `passed_verified` evidence label from an isolated Docker run (a `verify-ci` receipt never yields `passed_verified`); in-band runs give no test skill. The launch panel adds a header line with the Naroth name, `OMNIVARETH` wordmark, level, and repo; each level has its own accent color, the diff uses jade additions and crimson removals, MAX is bold with a deep-purple background on prompt, panel bars, and diff lines, and all plain modes remain free of raw escape codes and tracebacks. Current module sizes: `naroth/naroth_cli/chat.py` 2315 lines, `core.py` 1055 lines, `native_planner.py` 6023 lines, `theme.py` 1117 lines, `presenter.py` 257 lines, `voice.py` 2380 lines, `__main__.py` 632 lines, `repo_answers.py` 603 lines, `selfdev.py` 716 lines, and `talk.py` 438 lines. Focused tests cover intent routing, real repo questions at all five levels, a real change request with live phases and plain explanation, passing and failing test-run requests, the exact general-question line at all five levels, memory persistence and failure-driven plan reuse, self-check inspection and real/fake test recording, and distinct level accents, header, and colored diff (test count: see the loader).

On December 20, 2026, one-shot mode added `naroth -p/--prompt TASK` and `--prompt -` for a task on standard input. It runs one task through the chat task path and exits: 0 when the task ran and tests passed, 1 when the task ran and tests failed, 2 for usage errors, 3 when no repository was found, and 4 when the run could not finish (an incomplete run or a blocked path). `--json` prints one JSON object to stdout with level, repo, status, changed files, tests run, tests passed, tests failed, exit code, and message, and no other stdout text. It uses the remembered level, or `--level <name>` for that run only without changing the remembered level, records the session with redaction before saving, prints a level-voice summary line in human mode, and prints each non-zero reason on standard error (test count: see the loader).

On December 21, 2026, round 59 closed the follow-up and self-development work and bounded F3a. Follow-up turns in chat keep the last task context in every level: `why did that fail?` explains the real recorded failure (including `planner_failed` with its planner reason), `run them again` reruns the last test command, `what did you change?` lists the real changed files and diff from the last report, and `show that file` prints the file just changed or named in the request, bounded to 80 lines and 64 KiB with a level-voice cut line and no-file line; the session file keeps only a short reply summary, never file contents. With no last run, all four replies say so in the level voice and run nothing. Tests cover show-file on changed and named files, bounded large-file output, level-voice no-last-run in all five levels, and the saved session not holding file contents. The self-development loop uses a fixed known-gap list in `selfdev.py`: `repo-clip-nonpositive-limit` (`repo.clip` with `n <= 0` or `n == 1`, verified by a subprocess behavior probe and fixed by an explicit edit plan in `repo.py`) and `theme-fg-operator-regression` (`theme._fg` using `-` instead of `+`, verified by an AST source probe and fixed through the native planner `example-repair` path). `naroth self-check` reports open known gaps in its output and `naroth self-check --fix` runs the self-development loop. The loop picks an open gap, refuses a strategy recorded as failed for that gap in `~/Naroth/self-development.json` (`blocked`, no new run directory), plans and applies a real fix in a work copy through `core.run_task`, runs the configured real tests through the unittest runner and source-count cross-check, records the skill only when the report carries the `passed_verified` evidence label (isolated Docker only; `verify-ci` never yields `passed_verified`) and the gap probe now closes, and records `avoid_strategy` with no skill on any failure. `self-check --run-tests` uses the same runner and evidence rule, so an in-band run gives `passed_unverified` and no skill, and a fake `OK` plus `os._exit(0)` is rejected and records no skill. Focused tests prove the whole loop end to end on copies of `naroth/naroth_cli`: the explicit `repo.clip` fix passes, is applied, closes the probe, records the skill, and a second call returns `no_gap`; the injected `theme._fg` gap is fixed by the native planner and records the skill; a fake-pass copy prints `OK` and calls `os._exit(0)`, ends not passed with the file unchanged and no skill, and the second call is `blocked` with no new run directory. The four hands-on defects from `a855331` are verified fixed at this head by existing focused tests: `Run the tests again.` no longer ends `planner_failed` or writes a false test skill failure, `Why did that fail?` after a real `planner_failed` explains the real planner reason, `What did you change?` after a passing rename lists the real diff files, and a fresh repo with no `.naroth.json` starts with a calm `needs-config` line instead of suggesting Naroth's own test command. Worker 7 round 58 holdouts were 10/11 with `F3a_both_invented_post` the one failure at that round; the one-design parent-nonce experiment did not close F3a, and the round 59 limit was reworked in round 60 by the supervisor process split and in round 61 as described at line 321 (test count: see the loader).

On December 21, 2026, rounds 60 and 61 moved child records behind a supervisor and removed proof tokens, result descriptors, and challenge descriptors from the test child. That work stopped the live SUP3 and GC1 paths and added the AST source-count check, but the in-band completion marker still cannot prove test execution. The earlier wording in this file treated the challenge handshake and a plain `passed` result as proof; that was wrong and is superseded by the label split above: in-band runs are `passed_unverified` with no test skill, and only isolated Docker runs are `passed_verified`; `verify-ci` reads caller-supplied input and never yields `passed_verified`.

On December 21, 2026, round 61 attacked the two live F3a paths against `28f1f3a`. The test child receives no proof token, result descriptor, or challenge descriptor; descriptors above 2 are closed before exec, and the supervisor process reads the test child's stdout marker lines and writes the parent records after validating them; the child controls that stdout, so this is not tamper-proof. The supervisor sets `PR_SET_DUMPABLE` to 0 so a same-user test child cannot open `/proc/<supervisor pid>/fd/*`; a different-user supervisor was not possible because this environment is not root and `sudo` is blocked by the no-new-privileges flag. The parent counts unittest methods in the configured sources with an AST scan and turns a count mismatch into `passed_untrusted` with exit 1 and no test skill. SUP3 and GC1 now fail honestly as `incomplete_tests` with exit 1 and no skill. The earlier claim that the challenge handshake or an in-band marker could prove a pass is removed; those paths are in-band evidence at best.
On December 21, 2026, the test result split into `passed_verified` and `passed_unverified`. Only one path yields `passed_verified`: the isolated Docker runner, where a supervisor process reads the test child's stdout marker lines and keeps its own record copy, but the child still controls that stdout, so this boundary is not tamper-proof. `naroth verify-ci` reads only caller-supplied JSON and never yields `passed_verified`. Local or hand-written evidence cannot prove a test ran, so it earns no verified label and no skill. Every direct host, root, and sudo run reports `passed_unverified`, exits 0, and awards no test skill; it prints the one-line limit sentence from the test-result section above. `tests_failed` stays exit 1 with no skill in every path, and the AST test-count cross-check still turns a mismatch into `passed_untrusted` with exit 1 and no skill. Honest in-band pass, honest in-band fail, marker forgery in-band, and the no-skill rule are covered by focused tests; the isolated Docker path was not run in the build container because Docker is unavailable (test count: see the loader).

On December 21, 2026, round 62 added the `verify-ci` path, carried the `evidence` label into every receipt, report, session history file, self-development run, skill and promotion record, and made a missing label count as `passed_unverified`. A promotion, a skill and a `"descended"` record now require `passed_verified`; a hand-edited record without the label cannot award a skill. In-band evidence may still apply a patch under the apply rule in the `--apply-patch` section, but applied is not proof that tests passed: it never promotes, commits, or counts as self-development evidence. The follow-up chat test now reads flattened panel text so it does not depend on terminal width.

On December 21, 2026, round 63 closed the `verify-ci` trust boundary and exactness holes from the round 62 audit. Caller-supplied runs JSON (a file or stdin) can never earn `passed_verified` or a skill: a valid-looking success now returns `ci_unverified` with exit 1, `authenticated: false`, `verified: false`, and no skill entry; a claimed `passed_verified` receipt is downgraded to `passed_unverified`. The command still makes no network call and reads no token, and it now states in its output that it cannot authenticate GitHub. Exact checks now refuse a run whose present `head_commit.id` does not equal the exact 40-hex commit and a run with no `path` or `name`, require exact path or name matching, and refuse a basename-only workflow argument, all as `incomplete_tests` with exit 1 and no skill. The round 60 and 61 refusal rows A1-A4, E1, E2, F1, F2, SUP3, and GC1 stay refused as `incomplete_tests` with exit 1 and `skills={}`, and the apply rule and label split are unchanged (test count: see the loader).

On December 21, 2026, round 64 closed the memory-file trust hole from the round 63 audit. A `passed_verified` label in self-development memory is now honored only when a CLI-written backing record exists in `~/Naroth/verified-evidence.json` (owner-only `0600`, bounded, atomic) with a random per-pass id that matches the run's kind and type or the skill's name and success count; verify-ci records are refused even with a `0600` receipt of the right shape and commit, because `verify-ci` reads only caller-supplied input and never writes a verified receipt. A hand-edited memory file alone downgrades on load to `evidence: passed_unverified`, `successes: 0`, `known: false`, and `passed: false`, with no skill, no promotion, and no non-zero exit from that path; the repaired state is written back and repeated `self-check --fix` stays the same. A real CLI-recorded isolated or Docker pass still mints its backing record and counts in the same run. This backs only what the CLI code path wrote: it does not stop a user who can write both owner-only files from forging them together. The workflow help text and the `verify-ci` section now use the same wording for exact path or exact name matching and no basename match (test count: see the loader).

On December 21, 2026, round 65 closed the remaining audit items from `1b8950a`. A failure record in self-development memory that carries `evidence: passed_verified` now downgrades to `passed_unverified` and is written back; repeated loads stay the same. Kind checks now trim and compare without regard to letter case, so a ledger entry with `kind` in any casing of `verify-ci` never backs a verified run or skill, and a skill named `verify-ci` in any casing is always refused. The `verify-ci` doc synopsis now says exact full workflow path or exact workflow name, and the memory backing text now says that the receipt commit check trims outer whitespace and ignores letter case (test count: see the loader).

On December 21, 2026, round 66 closed the remaining `verify-ci` type casing hole from the round 65 audit. A memory run whose `type` trims and folds to `verify-ci` is never backed under any `kind`, even with a matching forged ledger entry; the run downgrades to `evidence: passed_unverified`, `status: passed_unverified`, and `passed: false`, is written back, and stays the same on the next load. The prepare pass also refuses to mint a backing receipt for such a run. Other labels, rules, and limits are unchanged (test count: see the loader).

On December 21, 2026, round 67 closed the `verify-ci` type whitespace and control-character hole from the round 66 audit. The `verify-ci` check now runs on the raw stored value before sanitizing, removes all whitespace and control characters, also removes `\x..` escape forms from sanitized text, and folds letter case. A run type with a tab, a newline, spaces, or a NUL byte that then reads as `verify-ci` is never backed under any `kind`; the run downgrades to `evidence: passed_unverified`, `status: passed_unverified`, and `passed: false`, is written back, and stays the same on the next load. The prepare pass also refuses to mint a backing receipt for such a run. Other labels, rules, and limits are unchanged (test count: see the loader).

On December 21, 2026, round 68 closed the `verify-ci` Unicode look-alike hole from the round 67 audit. A run `type` may back verified evidence only when it is plain ASCII, after trimming only `[A-Za-z0-9._-]` characters, and contains no backslash or `\x`/`\u` escape text. NFKC plus casefold is used only to refuse look-alikes such as fullwidth letters, Unicode hyphens, Cyrillic letters, and mixed ASCII-plus-Cyrillic labels. The same rule runs in run backing, the prepare pass, and ledger loading, so a matching forged ledger entry never backs such a run under any `kind`; the run downgrades to `evidence: passed_unverified`, `status: passed_unverified`, and `passed: false`, is written back, and stays the same on the next load, with no skill and no receipt. Other labels, rules, and limits are unchanged (test count: see the loader).

On December 21, 2026, round 69 closed the separator and length holes from the round 68 audit. A run `type` may back verified evidence only when, after lowercase, it matches `[a-z0-9]+([._-][a-z0-9]+)*` whole, with no leading, trailing, or doubled separator, and its length is at most 64 characters. A longer type is refused, never cut to fit. The same rule runs in run backing, the prepare pass, and ledger loading, so `verify-ci.`, `.verify-ci`, `verify..ci`, `verify--ci`, `-verify-ci`, a 65-character type, and a 20000-character type never back a run even with a matching forged ledger entry; each downgrades to `evidence: passed_unverified`, `status: passed_unverified`, and `passed: false`, is written back, and stays the same on the next load, with no skill and no receipt. Plain types such as `implement`, `rename-function`, `verify_ci`, `self-check`, `nav2.core`, and `a_b-c.d` keep their verified label. Other labels, rules, and limits are unchanged (test count: see the loader).

On December 21, 2026, round 70 closed the run-type truncation hole from the round 69 audit. The 64-character limit now applies to the raw run type before any cleaning, and a valid type is stored exactly as given, never cut to 60 characters. A valid 64-character type keeps its own label and its verified label. A 65-character type is refused with no verified label and is stored uncut, and two distinct long types that share their first 60 characters stay distinct. Shorter labels keep working. The same rule runs in ledger loading, the prepare pass, state normalization, and run recording for runs and their matching skill names (test count: see the loader).

On December 22, 2026, round 71 closed the outer-whitespace, gap-id, and failure-key holes from the round 70 audit. A run type is stripped of outer whitespace before the 64-character rule, and a valid padded type keeps its verified label and is stored stripped like the unpadded type; inner whitespace and separator rules are unchanged. A padded memory against a stripped ledger stays verified. `record_self_develop` applies the raw 64-character rule to the gap id and stores it whole, never shortened to 60 characters; an invalid or over-long gap id is refused with the `invalid_gap_id` error. Failure record keys use the same raw 64-character rule, so two 64-character types that share the first 60 characters keep distinct failure keys, and a refused type is not stored as a cut key (test count: see the loader).

On December 22, 2026, round 72 aligned the gap-id consistency from the round 71 audit. `record_self_develop` now refuses an invalid or over-long gap id with the same coded `invalid_gap_id` reason as `_attempt_known_gap`, including the step, the raw value, and the rule that refused it, and it still writes nothing. `_attempt_known_gap` uses the normalized gap id for the accept check, the known-gap plan check, and the known probe lookup, so a padded built-in gap id reaches its known probe. The 64-character rule and refused values are unchanged (test count: see the loader).

On December 22, 2026, round 73 fixed the one-shot dead end when a repo has no `.naroth.json`. One-shot `-p` now classifies the prompt with the same chat classifier before it checks config. A general question gets the same honest no-guess line in the current level voice as chat, at exit code 0, and no config error. A repo question answers from real files at exit code 0 even when `.naroth.json` is missing. A change task or test run still needs a usable config; when `.naroth.json` is missing, one plain level-voice line names the missing config path and exits with code 4. Chat behavior and the round 72 gap-id rules are unchanged (test count: see the loader).

On December 22, 2026, round 74 fixed two chat-mode defects on repos without `.naroth.json`. A chat change or test task with no `.naroth.json` now uses the round 73 level-voice `voice.config_required_reply` line with the config path instead of a raw config exception, and `naroth: error:` is not printed for a missing config there. A repo question that names a file path that does not exist now answers in one level-voice line that the file is missing with its path, before any repo listing or inventory, with near-match file names only when present, and no invented file content. Honest general-question refusals with five distinct voices including all-caps MAX, real repo answers, `/level`, empty-line reprompt, and greetings are unchanged (test count: see the loader).

On December 22, 2026, round 75 fixed five repo-answer accuracy defects on a named file. When a question names a path, function, class, test, and line facts come from that file, and a repo-wide total may follow only in a second sentence labelled `Repo-wide:`. `what does X return` reads the real Python function body and reports its literal return values, or the return expression when it is not a literal; unclear syntax names the file. An ambiguous name such as `label` in two classes never guesses: the reply names every match with its class or file and line and asks which one is meant. A shortened line shows its start and states how many characters were left out instead of a bare `...`. An empty-file question names the empty file and says it is empty (0 bytes). Empty-file content, non-ASCII content, config value, README heading, missing-file and missing-config replies, honest refusal, exit codes, and level voices are unchanged (test count: see the loader).
On December 22, 2026, round 76 fixed the approval-audit safety defect where a task naming `../outside.py` planned a change to `maths.py`. When a task names a path, the planned change must be in that path or the CLI refuses in the level voice with the reason; a task path outside the repo root, relative or absolute, is refused in one level-voice line with the path and a non-zero exit in one-shot or a clear task_rejected status in chat, and no outside file is read for a plan or written. The approval prompt now shows the exact path that will change, and warns before asking if a plan path differs from the named path. Existing approval cancellation, full-access asking, real tests, `passed_unverified`, distinct voices including all-caps MAX, and rounds 73 to 75 are unchanged (test count: see the loader).
On December 22, 2026, round 77 fixed two remaining repo-answer defects. For a named non-code file, a JSON question now answers with the asked key and its real JSON value, naming every matching key, and a Markdown heading or section question answers with the real heading text and its line, naming every heading when several match; a specific value question is not answered with a file summary. A shortened line now shows its head and tail with the omitted character count and says the omitted text is in the middle, so a fact at the end of a long line is still answered. Existing scoped returns, ambiguity, repo-wide counts, empty-file answers, honest missing-key refusals, five distinct voices with MAX capitals, and rounds 73 to 76 are unchanged (test count: see the loader).
On December 22, 2026, round 78 fixed the task-honesty defects from Worker 5's 25-row holdout. A task that names a file not in the repository, a directory, an outside path, or a near-miss name now stops before planning and writes nothing with a plain level-voice line and next step. Secret requests now refuse in the level voice, write nothing, and point to an environment variable instead. The final task line now says the change is in a work copy and the checkout is unchanged unless it was applied, and the approval question says the same. Owner-visible output no longer shows raw internal names; planner failures and vague replies are complete plain sentences with a next step. Worker 5's 25 rows are copied into the collaboration folder with a runner; all 125 runs pass, along with the five new focused rule tests. Existing path matching, approval cancel on no and empty, full-access asking, five voices with MAX capitals, and rounds 73 to 77 are unchanged (test count: see the loader).

On December 22, 2026, round 79 fixed ordinary edits on repositories other than Naroth. A named file now resolves against the tracked tree: exact path first, then a unique basename anywhere in the repo, then a near-miss which-file question. Trailing sentence period, comma, and closing brackets are stripped from path tokens, and a `..` path that stays inside the repo is normalized; only paths that leave the repo are refused. The planner now adds a docstring to every public function in one file, changes a string constant and the test that asserts it, adds a test function to an existing test file, and renames a function with its callers, with every code edit running the repository test command from `.naroth.json` and showing the command, exit code, and last lines. Destructive and wide tasks ask first and name the exact files before the question. Exit codes are 0 for a pass, 1 for a failure including tests not run, and 4 when the task needs config or a human. Existing path refusals, approval cancellation, five voices with MAX capitals, and rounds 73 to 78 are unchanged (test count: see the loader).

On December 22, 2026, round 80 fixed repo-answer scope and file-name handling. Dot files and hidden directories are counted and readable, VCS metadata is skipped silently, and files under other skipped hidden directories are reported as hidden entries not counted; directory questions answer only files in that directory; a path outside the repo, including `/etc/passwd`, is refused like `../outside.py`, while an in-repo `..` path is normalized and answered; `.rst`, `.toml`, and `.yaml` are recognized; two-file questions answer both files; literal named paths match longest first with boundaries before loose mentions, so `my notes.txt`, `weird (draft) [v2].txt`, and `notes.txt` each answer about the right file and a missing `release checklist.txt` names its closest real match with no file content; and Ctrl-C during startup exits cleanly in the level voice with code 130 while mid-task Ctrl-C still keeps the chat open. Existing repo answers, five voices with MAX capitals, and rounds 73 to 79 are unchanged (test count: see the loader).

On December 22, 2026, round 81 made repo-answer chat conversational. The CLI passes the last turns of the same session and any pending ambiguity choice into the answer path; a count or file follow-up like `And in maths.py?` answers for the new file, pronoun follow-ups like `What does it take as arguments?` answer for the previous function or file, `the second one` or a candidate name picks from the ambiguity list and an unmatched answer lists the candidates again and asks, `/level` keeps the context and pending choice, common question typos such as `hwo many functions in names.py` are understood, and missing context asks one short level-voice question (which function, which file, or what to check) without inventing facts. Thanks and small talk, honest answers, scoped answers, MAX capitals, and rounds 73 to 80 are unchanged (test count: see the loader).

On December 22, 2026, round 82 made the CLI fit real terminal sizes. The spinner now stops and clears before any other output, falls back to a plain `naroth: ...` line when its frame does not fit, and never shares a row with planner or task output or leaves a fragment in scrollback; the prompt uses width-aware tiers (compact repo and marker levels) that fit 20, 40, 80, 120, and 200 columns without splitting paths, commands, or words; MAX start-up draws one compact banner that fits 40x24 with no repeated animation frames at any size; piped input gets a newline after the prompt and no escape codes; `/help` keeps its description hanging indent at 40 and typed `/help` is not split; panels and status lines at 200 columns drop internal right padding, `› result` is not clipped, and `› scan` wraps at word boundaries with a hanging indent. The five voices with MAX capitals, 120-column panels, report scroll, resize without crash, and rounds 73 to 81 are unchanged (test count: see the loader).

On December 22, 2026, round 83 fixed the prompt row when the fixed typed line is present at narrow widths and proved plain-status scrollback is clean at 80 columns. At 20, 40, and 80 columns, the prompt drops or shortens the repo path more aggressively (`› Smart > ` at 20 and `› repo …/repo │ ...` at 40 and 80), and real TTY input echoes and wraps typed text on word boundaries with a two-space continuation indent so no word, command, or path splits across rows. The 120 and 200 prompt rows keep the full repo path and fit the typed line on one row. Complete plain `naroth: ...` work lines at 80 remain one clean write per line with no partial spinner frame before a line or fragment after it; the saved-scrollback test allows complete plain lines and rejects any row that holds a spinner glyph together with other text. Rounds 73 to 82 are unchanged (test count: see the loader).

On December 22, 2026, round 84 made the cbreak prompt redraw on terminal resize. The real TTY prompt reader catches `SIGWINCH` and also polls the terminal width, so a mid-chat resize from 80 to 40 to 120 columns clears the old prompt rows and redraws the prompt and typed text at the new width. The typed text stays on word boundaries with the two-space continuation indent, the prompt re-fits its repo path and level label at the new width, Smart and MAX both redraw with uppercase only on MAX words, and the old rows are cleared with no stale fragment or scrollback text lost. Up/Down history, Tab completion, and the round 83 prompt rows and plain `naroth:` status lines are unchanged. Rounds 73 to 83 are unchanged (test count: see the loader).

On December 22, 2026, round 85 fixed the stale prompt row after a terminal shrink on a terminal that reflows long rows. Before a resize redraw, the prompt reader measures the old prompt's visible display width at the new width and clears the larger of the stored row count and the rows the old text needs at the new width, then draws the new prompt. The 80 to 40 and 120 to 40 resizes with typed text now clear every reflowed old row, with no stale fragment left on screen. Word-boundary wrap, the two-space continuation indent, history, Tab completion, plain `naroth:` status lines, and the Smart and MAX case rules are unchanged. A resize during a running task still does not clear task output. Rounds 73 to 84 are unchanged (test count: see the loader).

On December 22, 2026, round 86 stopped the resize redraw from erasing lines above the prompt in terminals that do not reflow rows. A terminal reflow setting is read from the `NAROTH_TERMINAL_REFLOW` environment variable (`1` default, reflow assumed; `0` off), or from the same key or `terminal_reflow` in the Naroth settings file (`~/.naroth/state.json`) or the repository `.naroth.json`, and the environment variable wins. With reflow on, the 80 to 40 and 120 to 40 clear bytes stay exactly as in round 85. With reflow off, the redraw clears only the stored prompt rows, so no content row above the prompt is erased and the old prompt row is still gone. `/status` shows one short `reflow: on` or `reflow: off` line (MAX uppercase) so the owner can tell which mode is active. Long typed text that wraps at 40 columns keeps the prompt start and leaves no stray row in reflow mode. Word-boundary wrap, the two-space continuation indent, history, Tab completion, plain `naroth:` status lines, and the Smart and MAX case rules are unchanged. Rounds 73 to 85 are unchanged (test count: see the loader).

On December 23, 2026, round 87 made the self-development gap queue dynamic. `selfdev.dynamic_gaps` now lists open fixed `KNOWN_GAPS` first, then failing unittest tests mined from live output, then untested public functions from `_inspect_code()` (skipping private helpers and pure print/display wrappers), then abstained task signatures seen at least twice in `~/.naroth/abstained-tasks.jsonl`. Each dynamic gap carries its own callable probe that flips when the named test passes, and `_attempt_known_gap` verifies it like a fixed gap. Dedupe is by id, and blocked strategies from memory are skipped. Free-text planner failures append one sanitized, masked, bounded JSON line to the abstention log; task-file runs never log there, and a logging error never changes the run result (test count: see the loader).

On December 23, 2026, round 88 made the untested-function probe and the gate honest. The untested-function probe and `selfdev._inspect_code()` now use `ast` to count a function as tested only when a test method body really calls it as `fn(...)` or `module.fn(...)`; comments, docstrings, string literals, and imports alone do not count. The probe runs the specific calling test and closes the gap only when that test passes, and it reports the call site and the test result. The regression gate's full CLI test step now has an 1800-second limit shown on its result line, reports a cut-off step as `TIMEOUT` instead of a test failure, and prints `OVERALL: FAIL (TIMEOUT)` when a step times out. Rounds 73 to 87 are unchanged (test count: see the loader).

On December 23, 2026, round 89 closed the remaining false-close routes in the untested-function probe. A call now counts only when its receiver resolves to the imported target module (including import aliases and `self.<module>` aliases) and when the call can run in the test body. Same-named test-class methods, local objects, shadowed names, literal-dead branches such as `if False:`, and nested `def` or `lambda` bodies no longer close a gap. Real `module.fn(...)` and imported `fn(...)` calls in a passing test still close it. Rounds 73 to 88 are unchanged (test count: see the loader).

On December 23, 2026, round 90 ended the untested-function shape hunt with a runtime check. The static parse still finds candidate module calls, and the untested-function probe now runs the passing test again under a stdlib `sys.settrace` subprocess with a small timeout and closes the gap only when the trace reports that call line as executed. A call after `return`, `raise`, or `break`, an uncovered loop, a top-level module reassignment, and a local name that shadows `self.<module>` no longer close a gap. When the trace cannot run or does not confirm the line, the gap stays open. Rounds 73 to 89 are unchanged (test count: see the loader).

On December 23, 2026, round 91 replaced the trace-line check with a real call count. The untested-function probe still uses the static parse to name candidate sites, and now runs the passing test again in a subprocess where the target function is replaced by a wrapper that keeps the real name, doc, and signature, passes `*args, **kwargs` through, catches nothing, appends one byte to a counter file, calls the real function, and restores the original when done. The gap closes only when the wrapped test passes and the counter is above zero. A thread call, a nested subprocess call (through a temporary `sitecustomize.py` on the child `PYTHONPATH`), and two functions on one line are counted per function. Built-in or C targets, missing modules, import errors, wrapper test failures, and zero counts keep the gap open. Rounds 73 to 90 are unchanged (test count: see the loader).
