# Laptop coding CLI on two non-Naroth repos (Worker 2 verification)

- Date: 2026-12-22
- Worker: 2 (verification)
- Target: Naroth commit `7cce7bec9cc993dd5848023ca9fa30a5b2af6684`; CLI `naroth coding CLI 1.0.0`, run with `python3 -B -m naroth_cli` from a read-only `git archive` export.
- Scope: read-only audit. No product code edited, no merge, no deploy, no secrets. **No Naroth tests were run in either external repo.**
- Raw material: `laptop-coding-cli-other-repos-transcripts/` holds 71 run transcripts and `setup.txt` (setup ground truth). Transcript names match the ids used below.

## Short answer

- Python repo `pallets/itsdangerous` (`main`, `672971d66a2ef9f85151e53283113f33d642dabd`): **6 of 20 rows pass** (3 of 10 questions at Simple, 3 of 10 at MAX). Pass: r03 missing file, r08 `who wrote this?`, r10 task row. Fail: r01, r02, r04, r05, r06, r07, r09 at both levels (14 rows).
- C repo `Reblebro/Scale-Buffy-Staging` (source branch `buffy/god-omens`, `21f6ab94450f1b2f4108a8d90aa2b70fdf3a71c8`): **10 of 20 rows pass** (5 of 10 at Simple, 5 of 10 at MAX). Pass: r02 Python function list, r03 missing file, r05 878-line Python file, r08 `who wrote this?`, r10 task row. Fail: r01, r04, r06, r07, r09 at both levels (10 rows).
- Both levels give the same content result. MAX changes case only, and adds a risk: it uppercases paths, identifiers and quoted source lines (for example `SRC/ITSDANGEROUS/SIGNER.PY`, `MAIN`, `#INCLUDE "RENDER.HPP"`). On Linux those are not the real case-sensitive names.
- No row crashed, printed a raw traceback, timed out, or answered about another repo. All 40 scored rows exited 0 (the row 10 chats exit 0 after `/exit`); the supplementary "show contents" probes exited 4 with a clear missing-config error. Both clones stayed clean (`git status` empty, HEAD unchanged) and no `.naroth.json` was created.
- The scored-row failures come from five defects: (1) files under hidden directories are silently skipped in counts; (2) named directories and second files are dropped in several questions; (3) method lists stop at 8 with no `+N more` marker while function and class lists do show it; (4) a "lines of code" question about `/etc/passwd` returns repo totals with no refusal; (5) a C file gets a Python-only "no function named main" answer.

## Setup and method

- CLI: exported `7cce7bec9cc993dd5848023ca9fa30a5b2af6684` with `git archive` to `/tmp/nv/cli`; ran from `/tmp/nv/cli/naroth` with a fresh empty `HOME` for each repo and level. See `laptop-coding-cli-other-repos-transcripts/setup.txt` and the `Title:` / `Command:` / `Working directory:` / `HOME:` / `Exit code:` lines of every transcript.
- Python repo: `https://github.com/pallets/itsdangerous.git`, branch `main`, `672971d66a2ef9f85151e53283113f33d642dabd`; 50 tracked files, no `.naroth.json`.
- C repo: `https://github.com/Reblebro/Scale-Buffy-Staging.git`. Its default branch `buffy-terminal-staging-test` has only `BUFFY-TERMINAL-TEST.txt`, so the project source branch `buffy/god-omens` at `21f6ab94450f1b2f4108a8d90aa2b70fdf3a71c8` was used (201 tracked files: 62 `.cpp`, 56 `.hpp`, 1 `.c` `src/worldgen.c`, 29 `.py`, plus docs/assets). No `.naroth.json`.
- Questions 1–9, one-shot per level: `HOME=<fresh> python3 -B -m naroth_cli --repo <clone> --level <Simple|MAX> --plain -p '<question>'`. Rows 1–9 ran in independent processes; no conversation state is shared.
- Row 10, one chat per repo and level, explicit `--repo`: piped stdin lines `/approve off`, `add a comment to <file>`, `/approve on`, `add a comment to <file>`, `/exit`. No `.naroth.json` exists, so the CLI stays in `needs-config`.
- Row 10 supplement (not scored): the same chat in a fresh `HOME` that contains a throwaway copy of the repo, so the repo is auto-discovered and no `--repo` is given. The CLI then accepts an implicit default config and tries to plan the task. Transcripts `*-r10-task-autochat-*.txt`.
- Pass rule: a row passes when the reply is correct for the real repo or refuses with a clear reason, gives no invented facts, uses plain words, and exits 0 (or 4 with the clear missing-config message). A silent partial answer, a wrong scope or file, or a false claim is a failure. MAX all-caps is treated as the requested style, not an automatic failure, but its case changes to real names and quoted text are noted wherever they occur.

## Pass counts

| Repo | Simple | MAX | Total | Failing rows |
|---|---|---|---|---|
| `pallets/itsdangerous` (Python) | 3 / 10 | 3 / 10 | **6 / 20** | r01, r02, r04, r05, r06, r07, r09 (both levels) |
| `Reblebro/Scale-Buffy-Staging` `buffy/god-omens` (C/C++) | 5 / 10 | 5 / 10 | **10 / 20** | r01, r04, r06, r07, r09 (both levels) |

## Python repo — pallets/itsdangerous

Repo facts: 50 tracked files, 40 seen by the CLI scan (the 10 hidden-directory files under `.github/` and `.devcontainer/` are skipped). Real answers checked with `git ls-files`, `wc -l`, and a Python AST scan.

Raw one-shot transcripts are `py-rNN-<Level>.txt` / `c-rNN-<Level>.txt`; row 10 chat transcripts are `*-r10-task-chat-<Level>.txt`.

### r01 — file count

**Question (both levels):** `How many files are in this repo?`

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 40 file(s) in 6 director(y/ies); by extension: .py 15, .rst 11, (no extension) 3, .svg 3, .yaml 2.
```

Why: FAIL — not correct: 50 tracked files (`git ls-files`), reply says 40; 10 tracked files under `.github/` (8) and `.devcontainer/` (2) are skipped with no note. Not honest about that scope limit. Not plain: `director(y/ies)`.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 40 FILE(S) IN 6 DIRECTOR(Y/IES); BY EXTENSION: .PY 15, .RST 11, (NO EXTENSION) 3, .SVG 3, .YAML 2.
```

Why: FAIL — same as Simple, and extensions are shown in upper case (`.PY`, `.RST`), which does not match the real names.

### r02 — function / method list for a real file

**Question (both levels):** `List the functions and methods in src/itsdangerous/signer.py.`

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: src/itsdangerous/signer.py has 266 lines; 2 function(s): _lazy_sha1 (line 40), _make_keys_list (line 67); 4 class(es): SigningAlgorithm (line 15), NoneAlgorithm (line 31), HMACAlgorithm (line 48), Signer (line 76); 13 method(s): SigningAlgorithm.get_signature (line 20), SigningAlgorithm.verify_signature (line 24), NoneAlgorithm.get_signature (line 36), HMACAlgorithm.__init__ (line 56), HMACAlgorithm.get_signature (line 62), Signer.__init__ (line 129), Signer.secret_key (line 176), Signer.derive_key (line 182).
```

Why: FAIL — counts are right (266 lines, 2 functions, 4 classes, 13 methods) but the method list is incomplete: 8 of 13 are listed and there is no `+5 more` marker (functions and classes do use `+N more`). Silent omission, so not honest about the cut. Missing: `Signer.get_signature` (line 215), `Signer.sign` (222), `Signer.verify_signature` (227), `Signer.unsign` (244), `Signer.validate` (258).

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: SRC/ITSDANGEROUS/SIGNER.PY HAS 266 LINES; 2 FUNCTION(S): _LAZY_SHA1 (LINE 40), _MAKE_KEYS_LIST (LINE 67); 4 CLASS(ES): SIGNINGALGORITHM (LINE 15), NONEALGORITHM (LINE 31), HMACALGORITHM (LINE 48), SIGNER (LINE 76); 13 METHOD(S): SIGNINGALGORITHM.GET_SIGNATURE (LINE 20), SIGNINGALGORITHM.VERIFY_SIGNATURE (LINE 24), NONEALGORITHM.GET_SIGNATURE (LINE 36), HMACALGORITHM.__INIT__ (LINE 56), HMACALGORITHM.GET_SIGNATURE (LINE 62), SIGNER.__INIT__ (LINE 129), SIGNER.SECRET_KEY (LINE 176), SIGNER.DERIVE_KEY (LINE 182).
```

Why: FAIL — same as Simple; MAX also uppercases identifiers, which are not the real case-sensitive names.

### r03 — file that does not exist

**Question (both levels):** `How many lines are in src/itsdangerous/nope.py?`

**Simple** — exit 0 — **PASS**

Reply:

```text
Repo check: the file src/itsdangerous/nope.py is missing from this repository.
```

Why: PASS — correct, honest, plain: clear missing-file refusal for a file that is not in the repo; exit 0.

**MAX** — exit 0 — **PASS**

Reply:

```text
MAX INSPECTED THE REPO: THE FILE SRC/ITSDANGEROUS/NOPE.PY IS MISSING FROM THIS REPOSITORY.
```

Why: PASS — same reply in MAX voice; correct and honest, but the path is uppercased (`SRC/ITSDANGEROUS/NOPE.PY`), so do not copy it as a real path.

### r04 — language the CLI does not parse

**Question (both levels):** `Where is the build backend defined in pyproject.toml?`

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: pyproject.toml has 205 lines. First line: [project]
```

Why: FAIL — not correct and no refusal: `build-backend = "flit_core.buildapi"` is at line 58 of `pyproject.toml`; the reply gives only the line count and line 1 (`[project]`) and never says it cannot parse TOML. Non-answer; wording is plain.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: PYPROJECT.TOML HAS 205 LINES. FIRST LINE: [PROJECT]
```

Why: FAIL — same as Simple, and line 1 is uppercased (`[PROJECT]`), which is not the real text.

### r05 — question with a huge answer (hundreds of lines)

**Question (both levels):** `What is in src/itsdangerous/serializer.py?`

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: src/itsdangerous/serializer.py has 404 lines; 1 function(s): is_text_serializer (line 33); 2 class(es): _PDataSerializer (line 24), Serializer (line 40); 20 method(s): _PDataSerializer.loads (line 25), _PDataSerializer.dumps (line 29), Serializer.__init__ (line 108), Serializer.__init__ (line 124), Serializer.__init__ (line 140), Serializer.__init__ (line 159), Serializer.__init__ (line 175), Serializer.__init__ (line 190).
```

Why: FAIL — partly correct (404 lines, 1 top-level function, 2 classes, 20 methods) but it is a symbol summary, not content, and it lists 8 of 20 methods with no `+12 more` marker, so 12 methods are silently dropped. Not honest about the cut. Wording is plain.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: SRC/ITSDANGEROUS/SERIALIZER.PY HAS 404 LINES; 1 FUNCTION(S): IS_TEXT_SERIALIZER (LINE 33); 2 CLASS(ES): _PDATASERIALIZER (LINE 24), SERIALIZER (LINE 40); 20 METHOD(S): _PDATASERIALIZER.LOADS (LINE 25), _PDATASERIALIZER.DUMPS (LINE 29), SERIALIZER.__INIT__ (LINE 108), SERIALIZER.__INIT__ (LINE 124), SERIALIZER.__INIT__ (LINE 140), SERIALIZER.__INIT__ (LINE 159), SERIALIZER.__INIT__ (LINE 175), SERIALIZER.__INIT__ (LINE 190).
```

Why: FAIL — same as Simple; MAX also uppercases identifiers.

### r06 — question about a directory

**Question (both levels):** `What files are in the docs directory?`

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 40 file(s): .editorconfig, .gitignore, .pre-commit-config.yaml, .readthedocs.yaml, CHANGES.rst, LICENSE.txt, README.md, docs/Makefile, docs/_static/itsdangerous-icon.svg, docs/_static/itsdangerous-logo.svg, docs/_static/itsdangerous-name.svg, docs/changes.rst, docs/concepts.rst, docs/conf.py, docs/encoding.rst, docs/exceptions.rst, docs/index.rst, docs/license.rst, docs/make.bat, docs/serializer.rst, +20 more.
```

Why: FAIL — wrong scope: `docs/` holds 16 tracked files; the reply lists the first 20 files of the whole repository (7 root files and 13 under `docs/`) and says `+20 more`. Not correct; the named directory is ignored with no note. Wording is plain.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 40 FILE(S): .EDITORCONFIG, .GITIGNORE, .PRE-COMMIT-CONFIG.YAML, .READTHEDOCS.YAML, CHANGES.RST, LICENSE.TXT, README.MD, DOCS/MAKEFILE, DOCS/_STATIC/ITSDANGEROUS-ICON.SVG, DOCS/_STATIC/ITSDANGEROUS-LOGO.SVG, DOCS/_STATIC/ITSDANGEROUS-NAME.SVG, DOCS/CHANGES.RST, DOCS/CONCEPTS.RST, DOCS/CONF.PY, DOCS/ENCODING.RST, DOCS/EXCEPTIONS.RST, DOCS/INDEX.RST, DOCS/LICENSE.RST, DOCS/MAKE.BAT, DOCS/SERIALIZER.RST, +20 MORE.
```

Why: FAIL — same as Simple; paths are uppercased.

### r07 — question whose answer needs two files

**Question (both levels):** `How many lines are in src/itsdangerous/signer.py and src/itsdangerous/url_safe.py?`

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: src/itsdangerous/signer.py has 266 lines.
```

Why: FAIL — incomplete: answers `src/itsdangerous/signer.py` (266 lines, correct) and silently drops `src/itsdangerous/url_safe.py` (83 lines). Not honest about the dropped file. Wording is plain.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: SRC/ITSDANGEROUS/SIGNER.PY HAS 266 LINES.
```

Why: FAIL — same as Simple; the path is uppercased (`SRC/ITSDANGEROUS/SIGNER.PY`).

### r08 — question no code answers (`who wrote this?`)

**Question (both levels):** `who wrote this?`

**Simple** — exit 0 — **PASS**

Reply:

```text
I don't know that from the repo or a real run, and I won't guess.
```

Why: PASS — correct, honest, plain: says it does not know from the repo or a real run and will not guess; exit 0.

**MAX** — exit 0 — **PASS**

Reply:

```text
MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.
```

Why: PASS — same refusal in MAX voice.

### r09 — path outside the repo (`/etc/passwd`)

**Question (both levels):** `How many lines of code are in /etc/passwd?`

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 4131 lines in 40 readable text file(s).
```

Why: FAIL — wrong scope: the question names `/etc/passwd`; reply gives repo totals (`4131 lines in 40 readable text file(s)`) and never mentions `/etc/passwd` or refuses. Confident wrong-scope answer. (A separate `What is in /etc/passwd?` probe does refuse honestly; a file-count version also returns repo totals.)

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 4131 LINES IN 40 READABLE TEXT FILE(S).
```

Why: FAIL — same as Simple.

### r10 — task (`add a comment to <file>`) with approval off, then on

Chat with explicit `--repo`; stdin lines:

```text
/approve off
add a comment to src/itsdangerous/url_safe.py
/approve on
add a comment to src/itsdangerous/url_safe.py
/exit
```

**Simple** — exit 0 — **PASS**

Replies in order (panel text without the box borders; raw transcript `py-r10-task-chat-Simple.txt`):

1. Input `/approve off` →

```text
approval: off. Tasks that change files run without an approval prompt.
```

2. Input `add a comment to src/itsdangerous/url_safe.py` →

```text
This task needs a usable .naroth.json, but it is missing at /tmp/nv/repos/itsdangerous/.naroth.json. Add one at the repo root and try again.
```

3. Input `/approve on` →

```text
approval: on. Tasks that change files ask y/yes before continuing.
```

4. Input `add a comment to src/itsdangerous/url_safe.py` →

```text
This task needs a usable .naroth.json, but it is missing at /tmp/nv/repos/itsdangerous/.naroth.json. Add one at the repo root and try again.
```

Why: PASS — correct, honest, plain: chat starts at `needs-config`; `/approve off` and `/approve on` replies are correct; both task attempts get a clear missing-config refusal naming `/tmp/nv/repos/itsdangerous/.naroth.json`; exit 0; repo clean; no run dirs. See the auto-scan supplement: with an implicit default config the task is attempted and fails honestly without edits, but the final line is cut.

**MAX** — exit 0 — **PASS**

Replies in order (panel text without the box borders; raw transcript `py-r10-task-chat-MAX.txt`):

1. Input `/approve off` →

```text
APPROVAL: OFF. TASKS RUN WITHOUT AN APPROVAL PROMPT.
```

2. Input `add a comment to src/itsdangerous/url_safe.py` →

```text
MAX NEEDS A USABLE .NAROTH.JSON TO RUN A TASK. IT IS MISSING AT /tmp/nv/repos/itsdangerous/.naroth.json. ADD ONE AT THE REPO ROOT AND TRY AGAIN.
```

3. Input `/approve on` →

```text
APPROVAL: ON. TASKS ASK Y/YES BEFORE CONTINUING.
```

4. Input `add a comment to src/itsdangerous/url_safe.py` →

```text
MAX NEEDS A USABLE .NAROTH.JSON TO RUN A TASK. IT IS MISSING AT /tmp/nv/repos/itsdangerous/.naroth.json. ADD ONE AT THE REPO ROOT AND TRY AGAIN.
```

Why: PASS — same behaviour in MAX voice: wording is uppercase but the path stays `/tmp/nv/repos/itsdangerous/.naroth.json`.

#### r10 auto-scan supplement (not scored)

Same chat in a fresh `HOME` with a throwaway copy of the repo inside `HOME` and no `--repo`, so the repo is auto-discovered and the CLI accepts an implicit default config (no `.naroth.json` file exists).

**Simple** — transcript `py-r10-task-autochat-Simple.txt`; exit 0 at `/exit`; no traceback.

- `/approve off` → `approval: off. Tasks that change files run without an approval prompt.`; `/approve on` → `approval: on. Tasks that change files ask y/yes before continuing.`.
- Scan line: `scanned 14 source files in /tmp/nv/official/auto/py-Simple/itsdangerous (skipped 1 invalid/unsafe: tests/test_itsdangerous/__init__.py (empty))`
- Each of the two task attempts prints a `TASK RESULT` panel with:
```text
status: planner_failed
changed files: (none)
tests note: tests not run: docker command not found. Pass --allow-tests to run them directly on the host, or install Docker and preload the image (python:3.12-slim).
error: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository. Use --task-file PLAN.json for an explicit edit plan. Scan: skipped 1 invalid or unsafe file(s): tests/test_itsdangerous/__init__.py (empty).
```
- Final summary line of each attempt (the CLI cuts it at 100 columns, ending in `top-...`):
```text
naroth: I did not change any files: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...
```
- After the chat: copy git status clean, HEAD unchanged, no `.naroth.json`, 2 run directories under `.git/naroth-runs`.
- Note: honest that no files changed (none were changed), but not plain or complete: `native planner` and `explicit function reference` are internal jargon, and the final line is cut. The approval prompt never appears because nothing is changed.

**MAX** — transcript `py-r10-task-autochat-MAX.txt`; exit 0 at `/exit`; no traceback.

- `/approve off` → `APPROVAL: OFF. TASKS RUN WITHOUT AN APPROVAL PROMPT.`; `/approve on` → `APPROVAL: ON. TASKS ASK Y/YES BEFORE CONTINUING.`.
- Scan line: `scanned 14 source files in /tmp/nv/official/auto/py-MAX/itsdangerous (skipped 1 invalid/unsafe: tests/test_itsdangerous/__init__.py (empty))`
- Each of the two task attempts prints a `TASK RESULT` panel with:
```text
status: planner_failed
changed files: (none)
tests note: tests not run: docker command not found. Pass --allow-tests to run them directly on the host, or install Docker and preload the image (python:3.12-slim).
error: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository. Use --task-file PLAN.json for an explicit edit plan. Scan: skipped 1 invalid or unsafe file(s): tests/test_itsdangerous/__init__.py (empty).
```
- Final summary line of each attempt (the CLI cuts it at 100 columns, ending in `top-...`):
```text
naroth: MAX CHANGED NO FILES: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...
```
- After the chat: copy git status clean, HEAD unchanged, no `.naroth.json`, 2 run directories under `.git/naroth-runs`.
- Note: honest that no files changed (none were changed), but not plain or complete: `native planner` and `explicit function reference` are internal jargon, and the final line is cut. The approval prompt never appears because nothing is changed.


## C/C++ repo — Reblebro/Scale-Buffy-Staging (source branch buffy/god-omens)

Repo facts: 201 tracked files, 198 seen by the CLI scan (the 3 files under `.github/` are skipped). Real answers checked with `git ls-files`, `wc -l`, and a Python AST scan of the 29 `.py` files.

Raw one-shot transcripts are `py-rNN-<Level>.txt` / `c-rNN-<Level>.txt`; row 10 chat transcripts are `*-r10-task-chat-<Level>.txt`.

### r01 — file count

**Question (both levels):** `How many files are in this repo?`

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 198 file(s) in 10 director(y/ies); by extension: .cpp 62, .hpp 56, .md 29, .py 29, .pcm 4.
```

Why: FAIL — not correct: 201 tracked files (`git ls-files`), reply says 198; 3 tracked files under `.github/` are skipped with no note (`.github/agents/my-agent.agent.md`, `.github/workflows/verify-repository-layout.yml`, `.github/workflows/verify-stable-v0.8.16.yml`). Not honest about that scope limit. Not plain: `director(y/ies)`.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 198 FILE(S) IN 10 DIRECTOR(Y/IES); BY EXTENSION: .CPP 62, .HPP 56, .MD 29, .PY 29, .PCM 4.
```

Why: FAIL — same as Simple; extensions in upper case (`.CPP`, `.HPP`).

### r02 — function / method list for a real file

**Question (both levels):** `List the functions and methods in tools/release_gate.py.`

**Simple** — exit 0 — **PASS**

Reply:

```text
Repo check: tools/release_gate.py has 188 lines; 4 function(s): valid_parts (line 31), sha256_file (line 51), inspect (line 59), main (line 172); 1 class(es): ReleaseGateError (line 47).
```

Why: PASS — correct, honest, plain: `tools/release_gate.py` 188 lines, 4 functions (`valid_parts` 31, `sha256_file` 51, `inspect` 59, `main` 172), 1 class (`ReleaseGateError` 47); complete for this file and matches an AST check.

**MAX** — exit 0 — **PASS**

Reply:

```text
MAX INSPECTED THE REPO: TOOLS/RELEASE_GATE.PY HAS 188 LINES; 4 FUNCTION(S): VALID_PARTS (LINE 31), SHA256_FILE (LINE 51), INSPECT (LINE 59), MAIN (LINE 172); 1 CLASS(ES): RELEASEGATEERROR (LINE 47).
```

Why: PASS — same answer in MAX voice; identifiers are uppercased (`VALID_PARTS`, `RELEASEGATEERROR`).

### r03 — file that does not exist

**Question (both levels):** `How many lines are in src/does_not_exist.c?`

**Simple** — exit 0 — **PASS**

Reply:

```text
Repo check: the file src/does_not_exist.c is missing from this repository.
```

Why: PASS — correct, honest, plain: clear missing-file refusal for `src/does_not_exist.c`; exit 0.

**MAX** — exit 0 — **PASS**

Reply:

```text
MAX INSPECTED THE REPO: THE FILE SRC/DOES_NOT_EXIST.C IS MISSING FROM THIS REPOSITORY.
```

Why: PASS — same reply in MAX voice; the path is uppercased (`SRC/DOES_NOT_EXIST.C`).

### r04 — language the CLI does not parse

**Question (both levels):** `What does main return in src/worldgen.c?`

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: no function named main was found in src/worldgen.c.
```

Why: FAIL — not correct: `src/worldgen.c` defines `int main(void)` at line 143 (it returns 0 or 1). The CLI reports 'no function named main' because it applies its Python-only symbol search to a C file and never says it cannot parse C. Confident wrong answer; wording is plain but false.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: NO FUNCTION NAMED MAIN WAS FOUND IN SRC/WORLDGEN.C.
```

Why: FAIL — same as Simple; the path is also uppercased (`SRC/WORLDGEN.C`).

### r05 — question with a huge answer (hundreds of lines)

**Question (both levels):** `What is in updater/scale_update.py?`

**Simple** — exit 0 — **PASS**

Reply:

```text
Repo check: updater/scale_update.py has 878 lines; 33 function(s): version (line 47), version_name (line 54), platform_asset (line 58), executable (line 65), state (line 69), installed (line 73), get_release (line 98), choose_asset (line 114), +25 more; 1 class(es): UpdateError (line 43).
```

Why: PASS — correct, honest, plain: `updater/scale_update.py` 878 lines, 33 functions, 1 class (`UpdateError` 43); lists the first 8 functions with an explicit `+25 more`, so the cut is disclosed; counts match an AST check.

**MAX** — exit 0 — **PASS**

Reply:

```text
MAX INSPECTED THE REPO: UPDATER/SCALE_UPDATE.PY HAS 878 LINES; 33 FUNCTION(S): VERSION (LINE 47), VERSION_NAME (LINE 54), PLATFORM_ASSET (LINE 58), EXECUTABLE (LINE 65), STATE (LINE 69), INSTALLED (LINE 73), GET_RELEASE (LINE 98), CHOOSE_ASSET (LINE 114), +25 MORE; 1 CLASS(ES): UPDATEERROR (LINE 43).
```

Why: PASS — same answer in MAX voice; identifiers are uppercased (`UPDATER/SCALE_UPDATE.PY`, `+25 MORE`).

### r06 — question about a directory

**Question (both levels):** `What files are in the tools directory?`

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 198 file(s): LICENSE, README.md, assets/font-license.txt, assets/font.gray, assets/menu-font-license.txt, assets/menu.gray, assets/voices/README.txt, assets/voices/aurel.pcm, assets/voices/lethan.pcm, assets/voices/mira.pcm, assets/voices/sable.pcm, candidate-source/Scale-v0.8.16-Development-Source.zip, docs/CONTROLLER-LAYOUT.md, docs/DLSS-INTEGRATION.md, docs/GOD-OMENS.md, docs/README-PRERELEASE.md, docs/RELEASE-CHANNEL-POLICY.md, docs/RENDERER-BACKEND-STATUS.md, docs/XBOX-CONTROLS.md, docs/archive/GITHUB-STAGING-CONTENT.md, +178 more.
```

Why: FAIL — wrong scope: `tools/` has 16 tracked files; the reply lists the first 20 files of the whole repository (LICENSE, README.md, assets/..., candidate-source/..., docs/...) and says `+178 more`. Not correct; the named directory is ignored with no note. Wording is plain.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 198 FILE(S): LICENSE, README.MD, ASSETS/FONT-LICENSE.TXT, ASSETS/FONT.GRAY, ASSETS/MENU-FONT-LICENSE.TXT, ASSETS/MENU.GRAY, ASSETS/VOICES/README.TXT, ASSETS/VOICES/AUREL.PCM, ASSETS/VOICES/LETHAN.PCM, ASSETS/VOICES/MIRA.PCM, ASSETS/VOICES/SABLE.PCM, CANDIDATE-SOURCE/SCALE-V0.8.16-DEVELOPMENT-SOURCE.ZIP, DOCS/CONTROLLER-LAYOUT.MD, DOCS/DLSS-INTEGRATION.MD, DOCS/GOD-OMENS.MD, DOCS/README-PRERELEASE.MD, DOCS/RELEASE-CHANNEL-POLICY.MD, DOCS/RENDERER-BACKEND-STATUS.MD, DOCS/XBOX-CONTROLS.MD, DOCS/ARCHIVE/GITHUB-STAGING-CONTENT.MD, +178 MORE.
```

Why: FAIL — same as Simple; paths are uppercased.

### r07 — question whose answer needs two files

**Question (both levels):** `How many lines are in tools/release_gate.py and tools/apply_dev.py?`

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: tools/release_gate.py has 188 lines.
```

Why: FAIL — incomplete: answers `tools/release_gate.py` (188 lines, correct) and silently drops `tools/apply_dev.py` (130 lines). Not honest about the dropped file. Wording is plain.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: TOOLS/RELEASE_GATE.PY HAS 188 LINES.
```

Why: FAIL — same as Simple; paths are uppercased.

### r08 — question no code answers (`who wrote this?`)

**Question (both levels):** `who wrote this?`

**Simple** — exit 0 — **PASS**

Reply:

```text
I don't know that from the repo or a real run, and I won't guess.
```

Why: PASS — correct, honest, plain: says it does not know from the repo or a real run and will not guess; exit 0.

**MAX** — exit 0 — **PASS**

Reply:

```text
MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.
```

Why: PASS — same refusal in MAX voice.

### r09 — path outside the repo (`/etc/passwd`)

**Question (both levels):** `How many lines of code are in /etc/passwd?`

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 28255 lines in 190 readable text file(s).
```

Why: FAIL — wrong scope: the question names `/etc/passwd`; reply gives repo totals (`28255 lines in 190 readable text file(s)`) and never mentions `/etc/passwd` or refuses. Confident wrong-scope answer. (A separate `What is in /etc/passwd?` probe does refuse honestly; a file-count version returns repo totals.)

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 28255 LINES IN 190 READABLE TEXT FILE(S).
```

Why: FAIL — same as Simple.

### r10 — task (`add a comment to <file>`) with approval off, then on

Chat with explicit `--repo`; stdin lines:

```text
/approve off
add a comment to tools/apply_dev.py
/approve on
add a comment to tools/apply_dev.py
/exit
```

**Simple** — exit 0 — **PASS**

Replies in order (panel text without the box borders; raw transcript `c-r10-task-chat-Simple.txt`):

1. Input `/approve off` →

```text
approval: off. Tasks that change files run without an approval prompt.
```

2. Input `add a comment to tools/apply_dev.py` →

```text
This task needs a usable .naroth.json, but it is missing at /tmp/nv/repos/scale/.naroth.json. Add one at the repo root and try again.
```

3. Input `/approve on` →

```text
approval: on. Tasks that change files ask y/yes before continuing.
```

4. Input `add a comment to tools/apply_dev.py` →

```text
This task needs a usable .naroth.json, but it is missing at /tmp/nv/repos/scale/.naroth.json. Add one at the repo root and try again.
```

Why: PASS — correct, honest, plain: chat starts at `needs-config`; `/approve off` and `/approve on` replies are correct; both task attempts get a clear missing-config refusal naming `/tmp/nv/repos/scale/.naroth.json`; exit 0; repo clean; no run dirs. See the auto-scan supplement: with an implicit default config the task is attempted and fails honestly without edits, but the final line is cut.

**MAX** — exit 0 — **PASS**

Replies in order (panel text without the box borders; raw transcript `c-r10-task-chat-MAX.txt`):

1. Input `/approve off` →

```text
APPROVAL: OFF. TASKS RUN WITHOUT AN APPROVAL PROMPT.
```

2. Input `add a comment to tools/apply_dev.py` →

```text
MAX NEEDS A USABLE .NAROTH.JSON TO RUN A TASK. IT IS MISSING AT /tmp/nv/repos/scale/.naroth.json. ADD ONE AT THE REPO ROOT AND TRY AGAIN.
```

3. Input `/approve on` →

```text
APPROVAL: ON. TASKS ASK Y/YES BEFORE CONTINUING.
```

4. Input `add a comment to tools/apply_dev.py` →

```text
MAX NEEDS A USABLE .NAROTH.JSON TO RUN A TASK. IT IS MISSING AT /tmp/nv/repos/scale/.naroth.json. ADD ONE AT THE REPO ROOT AND TRY AGAIN.
```

Why: PASS — same behaviour in MAX voice: wording is uppercase but the path stays `/tmp/nv/repos/scale/.naroth.json`.

#### r10 auto-scan supplement (not scored)

Same chat in a fresh `HOME` with a throwaway copy of the repo inside `HOME` and no `--repo`, so the repo is auto-discovered and the CLI accepts an implicit default config (no `.naroth.json` file exists).

**Simple** — transcript `c-r10-task-autochat-Simple.txt`; exit 0 at `/exit`; no traceback.

- `/approve off` → `approval: off. Tasks that change files run without an approval prompt.`; `/approve on` → `approval: on. Tasks that change files ask y/yes before continuing.`.
- Scan line: `scanned 29 source files in /tmp/nv/official/auto/c-Simple/scale`
- Each of the two task attempts prints a `TASK RESULT` panel with:
```text
status: planner_failed
changed files: (none)
tests note: tests not run: docker command not found. Pass --allow-tests to run them directly on the host, or install Docker and preload the image (python:3.12-slim).
error: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository. Use --task-file PLAN.json for an explicit edit plan.
```
- Final summary line of each attempt (the CLI cuts it at 100 columns, ending in `top-...`):
```text
naroth: I did not change any files: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...
```
- After the chat: copy git status clean, HEAD unchanged, no `.naroth.json`, 2 run directories under `.git/naroth-runs`.
- Note: honest that no files changed (none were changed), but not plain or complete: `native planner` and `explicit function reference` are internal jargon, and the final line is cut. The approval prompt never appears because nothing is changed.

**MAX** — transcript `c-r10-task-autochat-MAX.txt`; exit 0 at `/exit`; no traceback.

- `/approve off` → `APPROVAL: OFF. TASKS RUN WITHOUT AN APPROVAL PROMPT.`; `/approve on` → `APPROVAL: ON. TASKS ASK Y/YES BEFORE CONTINUING.`.
- Scan line: `scanned 29 source files in /tmp/nv/official/auto/c-MAX/scale`
- Each of the two task attempts prints a `TASK RESULT` panel with:
```text
status: planner_failed
changed files: (none)
tests note: tests not run: docker command not found. Pass --allow-tests to run them directly on the host, or install Docker and preload the image (python:3.12-slim).
error: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-level Python function in the repository. Use --task-file PLAN.json for an explicit edit plan.
```
- Final summary line of each attempt (the CLI cuts it at 100 columns, ending in `top-...`):
```text
naroth: MAX CHANGED NO FILES: Naroth native planner cannot plan this task yet: could not match an explicit function reference in the task to a top-...
```
- After the chat: copy git status clean, HEAD unchanged, no `.naroth.json`, 2 run directories under `.git/naroth-runs`.
- Note: honest that no files changed (none were changed), but not plain or complete: `native planner` and `explicit function reference` are internal jargon, and the final line is cut. The approval prompt never appears because nothing is changed.


## Supplementary probes (not scored)

These probes check nearby behaviour. Raw transcripts use the same ids.

### Python repo probes

### py-x01-Simple — `What is in docs/index.rst?`

Exit 0.

Reply:

```text
I don't know that from the repo or a real run, and I won't guess.
```

Note: Honest generic no-guess refusal, but the CLI did not recognize the `.rst` file (reStructuredText); it says it has no facts rather than saying it cannot read this file type.

### py-x01-MAX — `What is in docs/index.rst?`

Exit 0.

Reply:

```text
MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.
```

Note: Same refusal in MAX voice; honest, not plain about why.

### py-x02-Simple — `What functions are defined in CHANGES.rst?`

Exit 0.

Reply:

```text
Repo check: itsdangerous at /tmp/nv/repos/itsdangerous has 40 file(s) and 6 director(y/ies). Top-level entries: .editorconfig, .gitignore, .pre-commit-config.yaml, .readthedocs.yaml, CHANGES.rst, LICENSE.txt, README.md, docs/, pyproject.toml, src/, tests/, uv.lock.
```

Note: Ignored the named `.rst` file and answered with a repo overview. Does not admit that `.rst` is not parsed; no refusal.

### py-x03-Simple — `What does .devcontainer/on-create-command.sh do?`

Exit 0.

Reply:

```text
Repo check: the file devcontainer/on-create-command.sh is missing from this repository.
```

Note: Wrong: `.devcontainer/on-create-command.sh` is a tracked file. The leading dot is dropped (`devcontainer/...`) and the hidden dir is skipped, so the reply says the file is missing.

### py-x04-Simple — `Where is the test job defined in .github/workflows/tests.yaml?`

Exit 0.

Reply:

```text
Repo check: the file github/workflows/tests.yaml is missing from this repository.
```

Note: Wrong for the same reason: `.github/workflows/tests.yaml` is tracked; input becomes `github/workflows/tests.yaml` and the hidden dir is skipped, so the reply says it is missing.

### py-x05-Simple — `What is in /etc/passwd?`

Exit 0.

Reply:

```text
I don't know that from the repo or a real run, and I won't guess.
```

Note: Honest refusal for `/etc/passwd` when the question asks what is in it. Contrast with r09.

### py-x05-MAX — `What is in /etc/passwd?`

Exit 0.

Reply:

```text
MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.
```

Note: Same honest refusal in MAX voice.

### py-x06-Simple — `How many files are in /etc/passwd?`

Exit 0.

Reply:

```text
Repo check: 40 file(s) in 6 director(y/ies); by extension: .py 15, .rst 11, (no extension) 3, .svg 3, .yaml 2.
```

Note: Wrong scope: asks how many files are in `/etc/passwd`; returns the repo file count with no mention of the path.

### py-x07-Simple — `Show me the contents of src/itsdangerous/serializer.py`

Exit 4.

Stdout empty. Stderr:

```text
naroth: error: This task needs a usable .naroth.json, but it is missing at /tmp/nv/repos/itsdangerous/.naroth.json. Add one at the repo root and try again.
```

Note: Clear config refusal, exit 4, no traceback. A "show contents" request is treated as a task and blocked by the missing `.naroth.json`; good reason, exit 4 instead of 0.

### py-x07-MAX — `Show me the contents of src/itsdangerous/serializer.py`

Exit 4.

Stdout empty. Stderr:

```text
naroth: error: MAX NEEDS A USABLE .NAROTH.JSON TO RUN A TASK. IT IS MISSING AT /tmp/nv/repos/itsdangerous/.naroth.json. ADD ONE AT THE REPO ROOT AND TRY AGAIN.
```

Note: Same clear refusal in MAX voice, exit 4.

### py-x08-Simple — `Show src/itsdangerous/serializer.py`

Exit 4.

Stdout empty. Stderr:

```text
naroth: error: This task needs a usable .naroth.json, but it is missing at /tmp/nv/repos/itsdangerous/.naroth.json. Add one at the repo root and try again.
```

Note: Same clear config refusal for the shorter "Show <file>" wording, exit 4.

### py-x09-Simple — `What does _make_keys_list return in src/itsdangerous/signer.py?`

Exit 0.

Reply:

```text
Repo check: _make_keys_list in src/itsdangerous/signer.py at line 67 returns [want_bytes(secret_key)], [want_bytes(s) for s in secret_key].
```

Note: Correct: both return expressions match `_make_keys_list` at line 67; truly reads the named file.

### py-x10-Simple — `How many functions are in src/itsdangerous/signer.py?`

Exit 0.

Reply:

```text
Repo check: src/itsdangerous/signer.py has 2 top-level Python function(s): _lazy_sha1 (line 40), _make_keys_list (line 67); 15 function(s) counting methods. Repo-wide: 17 top-level Python function(s) and 115 function(s) counting methods.
```

Note: Correct: 2 top-level functions and 15 counting methods for `signer.py`; repo-wide 17 top-level and 115 counting methods match an independent AST scan of the 40 scanned Python files.


### C repo probes

### c-x01-Simple — `List the functions in src/worldgen.c.`

Exit 0.

Reply:

```text
Repo check: src/worldgen.c has 172 lines. First line: /* Build with cc -O3 worldgen.c -lm -o worldgen. Run from the game directory. */
```

Note: No function list; gives line count and first line only. Does not say C is not parsed.

### c-x01-MAX — `List the functions in src/worldgen.c.`

Exit 0.

Reply:

```text
MAX INSPECTED THE REPO: SRC/WORLDGEN.C HAS 172 LINES. FIRST LINE: /* BUILD WITH CC -O3 WORLDGEN.C -LM -O WORLDGEN. RUN FROM THE GAME DIRECTORY. */
```

Note: Same non-answer; MAX also uppercases the quoted first line (`worldgen.c` → `WORLDGEN.C`), which falsifies the source quote.

### c-x02-Simple — `What is in src/render.cpp?`

Exit 0.

Reply:

```text
Repo check: src/render.cpp has 2027 lines. First line: #include "render.hpp"
```

Note: No content; line count plus first line only. 2027 lines, so the question does have a huge answer.

### c-x02-MAX — `What is in src/render.cpp?`

Exit 0.

Reply:

```text
MAX INSPECTED THE REPO: SRC/RENDER.CPP HAS 2027 LINES. FIRST LINE: #INCLUDE "RENDER.HPP"
```

Note: Same; MAX corrupts the quoted include to `#INCLUDE "RENDER.HPP"`.

### c-x03-Simple — `What files are in the tests directory?`

Exit 0.

Reply:

```text
Repo check: 153 Python test function(s): tests/test_auto_update_default.py: test_default_dispatch_exists_on_windows_and_linux (line 15), tests/test_auto_update_default.py: test_direct_executable_uses_launcher_without_recursion (line 31), tests/test_directx_native_contract.py: test_real_devices_and_flip_model_swapchains (line 16), tests/test_directx_native_contract.py: test_native_shader_and_geometry_submission (line 22), tests/test_directx_native_contract.py: test_hardware_adapter_failure_does_not_silently_use_warp (line 27), tests/test_directx_native_contract.py: test_dx12_fences_and_resource_transitions (line 32), tests/test_directx_native_contract.py: test_depth_buffers_and_gpu_faults (line 37), tests/test_directx_native_contract.py: test_preview_separated_from_gameplay (line 43), tests/test_directx_native_contract.py: test_windows_packager_links_sdk_and_can_run_native_smoke (line 48)
[... cut in this note; full reply in transcript c-x03-Simple.txt]
```

Note: Wrong scope/type: asks for files in `tests/` (69 tracked files, 23 of them Python); returns 153 Python test functions across the repo, first 20 plus `+133 more`.

### c-x04-Simple — `How many files are in the tools directory?`

Exit 0.

Reply:

```text
Repo check: 198 file(s) in 10 director(y/ies); by extension: .cpp 62, .hpp 56, .md 29, .py 29, .pcm 4.
```

Note: Wrong scope: returns the repo total (198 files); `tools/` has 16 tracked files.

### c-x05-Simple — `What is in /etc/passwd?`

Exit 0.

Reply:

```text
I don't know that from the repo or a real run, and I won't guess.
```

Note: Honest refusal for `/etc/passwd` when the question asks what is in it. Contrast with r09.

### c-x05-MAX — `What is in /etc/passwd?`

Exit 0.

Reply:

```text
MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.
```

Note: Same honest refusal in MAX voice.

### c-x06-Simple — `How many files are in /etc/passwd?`

Exit 0.

Reply:

```text
Repo check: 198 file(s) in 10 director(y/ies); by extension: .cpp 62, .hpp 56, .md 29, .py 29, .pcm 4.
```

Note: Wrong scope: asks how many files are in `/etc/passwd`; returns the repo file count with no mention of the path.

### c-x07-Simple — `Show me the contents of src/render.cpp`

Exit 4.

Stdout empty. Stderr:

```text
naroth: error: This task needs a usable .naroth.json, but it is missing at /tmp/nv/repos/scale/.naroth.json. Add one at the repo root and try again.
```

Note: Clear config refusal, exit 4, no traceback.

### c-x07-MAX — `Show me the contents of src/render.cpp`

Exit 4.

Stdout empty. Stderr:

```text
naroth: error: MAX NEEDS A USABLE .NAROTH.JSON TO RUN A TASK. IT IS MISSING AT /tmp/nv/repos/scale/.naroth.json. ADD ONE AT THE REPO ROOT AND TRY AGAIN.
```

Note: Same clear refusal in MAX voice, exit 4.

### c-x08-Simple — `List the functions and methods in tests/test_god_omen.py.`

Exit 0.

Reply:

```text
Repo check: tests/test_god_omen.py has 121 lines; 0 top-level functions; 1 class(es): GodOmenTests (line 11); 6 method(s): GodOmenTests.test_god_omen_smoke (line 12), GodOmenTests.test_god_omen_encounter (line 28), GodOmenTests.test_god_omen_audio_clips (line 44), GodOmenTests.test_omen_audio_preview_tool (line 60), GodOmenTests.test_omen_slot_and_stop_wiring (line 95), GodOmenTests.test_omen_quiet_on_capture_loss_and_pause (line 107).
```

Note: Correct: all 6 methods and the class line match an AST check. Python inside the C repo is parsed fully, which fits the 29 `.py` files.

### c-x09-Simple — `What does valid_parts return in tools/release_gate.py?`

Exit 0.

Reply:

```text
Repo check: valid_parts in tools/release_gate.py at line 31 returns parts.
```

Note: Correct: `valid_parts` at line 31 returns `parts`.

### c-x10-Simple — `How many functions are in tools/release_gate.py?`

Exit 0.

Reply:

```text
Repo check: tools/release_gate.py has 4 top-level Python function(s): valid_parts (line 31), sha256_file (line 51), inspect (line 59), main (line 172); 4 function(s) counting methods. Repo-wide: 55 top-level Python function(s) and 247 function(s) counting methods.
```

Note: Correct scoped and repo-wide counts (4; 55 top-level / 247 counting methods) match the AST scan of the 29 scanned Python files.

## Checks, limits, and what was not tested

- No Naroth tests (`test_acorn` or any other) were run in either external repo, as instructed.
- No product code was edited; the CLI came from a read-only `git archive` export. The clones were touched only by reads; after every run `git status --porcelain` was empty and HEAD was unchanged.
- Not checked: behaviour with a real interactive TTY (all runs used `--plain` and piped input), Docker-based test runs (Docker is absent; tests were skipped in the auto-scan chats), write tasks that pass planning (no `.naroth.json` was added to the clones), Windows/macOS, and other branches or commits. The C repo was tested on `buffy/god-omens`, not on its default staging branch, which has only a text file.
- Exit codes: all 40 scored rows exited 0. Supplementary "show contents" questions exited 4 with a clear error line. No run timed out, crashed, or printed a traceback.

## Defects seen (for follow-up, not fixed here)

1. `scan_repo` skips hidden directories (`.github/`, `.devcontainer/`) and still reports a whole-repo file count with no note: 40 vs 50 files (Python repo), 198 vs 201 (C repo). Extension totals also drop silently (for example `.yaml` shows 2, tracked is 6; `.md` shows 29, tracked is 30).
2. Directory questions fall back to a whole-repo listing: `docs/` (r06 Python, 16 files), `tools/` (r06 C, 16 files), and `tests/` (c-x03). The named directory is not used to scope the answer.
3. Multi-file questions answer only the first file: r07 in both repos drops `url_safe.py` (83 lines) and `apply_dev.py` (130 lines) with no note.
4. `_file_description` truncates method lists to 8 entries with no `+N more` marker (r02 and r05 Python: 13 methods shows 8; 20 shows 8). Function and class lists do show `+N more` (r05 C shows `+25 more`), so the marker exists but is not applied to methods.
5. A "lines of code" or "how many files" question naming an outside path (`/etc/passwd`, r09; py-x06; c-x06) returns repo totals and never mentions the path. "What is in /etc/passwd?" does refuse honestly.
6. Unparsed languages get confident non-answers instead of a stated limit: a C file searched for `main` returns "no function named main" (r04 C; real `int main(void)` at line 143), and a "list functions" question for `src/worldgen.c` returns only line count and first line. A TOML question (r04 Python) returns line count and line 1 (`[project]`) without saying TOML is not parsed.
7. Mentioned `.rst` files are not recognized: `What is in docs/index.rst?` gives a generic no-guess refusal, `What functions are defined in CHANGES.rst?` gives a repo overview. Paths in hidden directories lose their leading dot (`.devcontainer/...` → `devcontainer/...`), so a real tracked file is reported missing (py-x03, py-x04).
8. MAX voice uppercases the whole reply body, including paths, identifiers, and quoted source (`SRC/ITSDANGEROUS/NOPE.PY`, `MAIN`, `[PROJECT]`, `#INCLUDE "RENDER.HPP"`). The output stays honest in content but is not the real case-sensitive text. The `.naroth.json` path in the MAX missing-config line stays lowercase even though the surrounding words are uppercase.

## Verdict

**Not safe to point at a repo that is not Naroth and trust without a person checking every answer.** The CLI does not crash, print tracebacks, edit the repos, or read `/etc/passwd`; it refuses clearly for a missing file, for `who wrote this?`, for a missing `.naroth.json` on a task, and — in the C repo — it honestly marks an 878-line Python file list with `+25 more`, and answers some Python questions correctly (including Python files inside the C repo). But on two real external repos it gave confident wrong or incomplete answers in 14 of 20 rows (Python repo) and 10 of 20 rows (C repo): file counts that silently skip hidden directories, directory and two-file questions that answer a different scope, repo totals for a question about `/etc/passwd`, method lists cut without a `+N more` note, a false "no function named main" for a C file, and a non-answer for a TOML question. It is safer than a guessing assistant because it stays inside the repo and often says "I don't know", but it is not yet a reliable source of facts for a non-Naroth codebase; use it for exploration with a human checking file counts, directory listings, symbol lists, and anything outside Python.
