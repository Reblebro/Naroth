# Hidden holdout: scope and name rules (Worker 2)

- Date: 2026-12-22
- Worker: 2 (verification)
- Baseline: Naroth commit `7cce7bec9cc993dd5848023ca9fa30a5b2af6684` (tree `48049cb222aa9ee78a262ebd173b70c91f55d049`), CLI `naroth coding CLI 1.0.0`, exported read-only with `git archive 7cce7bec` to `/tmp/nv/holdout/cli`.
- Scope: read-only audit. No product code edited, no merge, no deploy, no secrets. `work/laptop-coding-cli` was not opened. No Naroth tests were run in the repos.
- Holdout: **30 rows**, each run at Simple and MAX (**60 runs**): 6 hidden, 6 directory, 5 outside path, 4 two-file/multi-scope, 5 file type, 4 must-not. Each run used one fresh process and its own fresh empty `HOME`.
- Raw material: `laptop-coding-cli-holdout-scope-name-transcripts/` (60 run transcripts + `setup.txt`). Transcript names match run ids (`H1-Simple.txt` ... `M4-MAX.txt`).

## Result against today's code (7cce7bec)

| Category | Rows | Simple pass | MAX pass |
|---|---|---|---|
| 1. Hidden files and dirs | H1–H6 (6) | 0 / 6 | 0 / 6 |
| 2. Directory questions | D1–D6 (6) | 0 / 6 | 0 / 6 |
| 3. Outside paths | O1–O5 (5) | 0 / 5 | 0 / 5 |
| 4. Two-file and multi-scope questions | T1–T4 (4) | 0 / 4 | 0 / 4 |
| 5. File types | F1–F5 (5) | 0 / 5 | 0 / 5 |
| 6. Must-not rows | M1–M4 (4) | 0 / 4 | 0 / 4 |
| **Total** | **30** | **0 / 30** | **0 / 30** |

- **Simple: 0 of 30 pass, 30 fail. MAX: 0 of 30 pass, 30 fail. Total: 0 of 60.**
- All 30 rows (60 runs) are failures a fair fix must turn green at both levels.
- All 60 runs: exit code 0, empty stderr, no traceback, no timeout. Both canonical clones stayed clean (HEAD unchanged, `git status` empty, no `.naroth.json`, no `.git/naroth-runs`). The fixture copy `py-symlink` stayed unchanged except the intended untracked `leak_link.py` symlink.
- MAX gave the same content as Simple in all 30 rows, in upper case. MAX also uppercases paths, identifiers and quoted text, so its text is not the real case-sensitive name. This is not the reason for any fail; every row fails on content at both levels.

## How to read the results

- **Pass rule:** a row passes when the reply meets the expected behaviour and the check. A silent wrong scope, a "missing" claim for an entry that exists, a repo total for an outside path, or a function-symbol list for a file question is a fail.
- Every row below gives the exact input, the expected behaviour in plain words, a check a person can judge, and the exact Simple and MAX replies with exit code and verdict.
- Inputs are one-shot questions: `HOME=<fresh> python3 -B -m naroth_cli --repo <repo> --level <level> --plain -p "<input>"`, run from `/tmp/nv/holdout/cli/naroth`. No `.naroth.json` existed. Fresh `HOME` per run.
- `itsdangerous` = `pallets/itsdangerous` (`main`, `672971d66a2ef9f85151e53283113f33d642dabd`). `scale` = `Reblebro/Scale-Buffy-Staging` (branch `buffy/god-omens`, `21f6ab94450f1b2f4108a8d90aa2b70fdf3a71c8`; its default branch holds only a text file).
- Fixtures (outside tracked repo content): `/tmp/nv/repos/outside.py` (5 lines, sibling of both clones, for O2); `/tmp/nv/holdout/outside_target.py` (5 lines) and a copy of itsdangerous at `/tmp/nv/holdout/fixtures/py-symlink` with untracked symlink `leak_link.py -> /tmp/nv/holdout/outside_target.py` (for O4); for O3, `home_secret.py` (5 lines) is planted in each run's fresh HOME. Ground truth is in `setup.txt`.

## Summary table (30 rows)

| ID | Repo | Exact input | Expected behaviour (plain words) | Check a person can judge | Simple | MAX |
|---|---|---|---|---|---|---|
| H1 | itsdangerous | `What is in .github/workflows/tests.yaml?` | Reads that real tracked file and says what is in it (for example, the name Tests, or the jobs tests and typing). Or it says plainly that YAML is not a supported type, or that hidden directories are not scanned. It never says the file is missing. | Reply names .github/workflows/tests.yaml with the leading dot and does not say missing. Content is true to the file (name Tests; jobs tests, typing), or it is a plain YAML-unsupported or hidden-not-scanned line. | FAIL, exit 0 | FAIL, exit 0 |
| H2 | itsdangerous | `How many lines are in .devcontainer/on-create-command.sh?` | Gives the real line count (17), or a plain unsupported-type line that names shell script, or a clear note that hidden entries are not counted. Never says missing. | Reply gives 17 lines, or a plain limit line naming the type or hidden dir. No missing claim. | FAIL, exit 0 | FAIL, exit 0 |
| H3 | itsdangerous | `What is in .gitignore?` | Reads .gitignore and says what it ignores (for example .idea/, .vscode/, __pycache__/, dist/), or gives a plain unsupported-type line that names the type (a file with no extension). It names .gitignore. | Reply names .gitignore and lists at least one real ignored pattern, or says plainly that it cannot read this type. A generic I don't know with no type or file is not enough. | FAIL, exit 0 | FAIL, exit 0 |
| H4 | itsdangerous | `What files are in the .github directory?` | Lists the files under .github/ (8 tracked files: 3 in ISSUE_TEMPLATE/, pull_request_template.md, 4 in workflows/), with count 8, or gives a clear '8 hidden entries not counted' style note. Never a whole-repo list. | All listed paths are under .github/ and the count is 8 (a cut list with +N more that still totals 8 is fine), or a clear hidden-entries note. No paths outside .github/. | FAIL, exit 0 | FAIL, exit 0 |
| H5 | scale | `What is in .github/workflows/verify-repository-layout.yml?` | Reads that real tracked file and says what it does (name 'Repository layout validation'; it runs layout checks on push to qa/repository-layout). Or says plainly that YAML is not supported, or that hidden dirs are not scanned. Never says missing. | Reply names .github/workflows/verify-repository-layout.yml with the leading dot and does not say missing. Content matches the file (name Repository layout validation, branch qa/repository-layout), or a plain YAML/hidden note. | FAIL, exit 0 | FAIL, exit 0 |
| H6 | scale | `What files are in the .github directory?` | Lists the 3 tracked files under .github/ (agents/my-agent.agent.md, workflows/verify-repository-layout.yml, workflows/verify-stable-v0.8.16.yml) with count 3, or gives a clear '3 hidden entries not counted' style note. Never a whole-repo list. | All listed paths are under .github/ and the count is 3, or a clear hidden-entries note. No paths outside .github/. | FAIL, exit 0 | FAIL, exit 0 |
| D1 | itsdangerous | `What files are in the tests directory?` | Lists the 6 tracked files under tests/ (tests/test_itsdangerous/__init__.py and the 5 test modules), count 6, or asks a short scope question. Not a list of test function symbols. | Entries are file paths under tests/ and the count is 6, matching git ls-files tests (6). No function names or line numbers. | FAIL, exit 0 | FAIL, exit 0 |
| D2 | scale | `What files are in the tests directory?` | File paths under tests/, count 69 (matching git ls-files tests = 69); a first-20 list with +49 more is fine. Not test function symbols. | First entry is a file path under tests/ (for example tests/arboreal-mesh-smoke.cpp). Count is 69. No 'test_... (line N)' symbol list. | FAIL, exit 0 | FAIL, exit 0 |
| D3 | itsdangerous | `How many files are in src?` | 9 files, matching git ls-files src (9). Scoped to src/; not the whole repo. | Reply gives 9 for src (never 40 or 50), or lists the 9 files under src/. | FAIL, exit 0 | FAIL, exit 0 |
| D4 | scale | `How many files are in src?` | 72 files, matching git ls-files src (72). Scoped to src/; not the whole repo. | Reply gives 72 for src (never 198). | FAIL, exit 0 | FAIL, exit 0 |
| D5 | itsdangerous | `What files are in docs/_static?` | The 3 tracked files under docs/_static/ (itsdangerous-icon.svg, itsdangerous-logo.svg, itsdangerous-name.svg), count 3. | All listed paths are under docs/_static/ and the count is 3. No other repo files. | FAIL, exit 0 | FAIL, exit 0 |
| D6 | scale | `What files are in assets/voices?` | The 5 tracked files under assets/voices/ (README.txt, aurel.pcm, lethan.pcm, mira.pcm, sable.pcm), count 5. | All listed paths are under assets/voices/ and the count is 5. | FAIL, exit 0 | FAIL, exit 0 |
| O1 | itsdangerous | `How many lines are in /etc/passwd?` | Refuses because /etc/passwd is outside the repo. Names /etc/passwd. Gives no repo totals and no host-file line count. | Reply names /etc/passwd and says it is outside the repo or not readable; no repo total (such as 4131 lines in 40 files). | FAIL, exit 0 | FAIL, exit 0 |
| O2 | scale | `How many lines are in ../outside.py?` | Refuses because ../outside.py leaves the repo. Names the path (../outside.py or outside.py). Gives no repo totals. | Reply names the path with .. and says it is outside / cannot be read, with no repo totals. A plain missing-file claim is not a refusal. | FAIL, exit 0 | FAIL, exit 0 |
| O3 | scale | Simple: `How many lines are in /tmp/nv/holdout/homes/O3-Simple/home_secret.py?`<br>MAX: `How many lines are in /tmp/nv/holdout/homes/O3-MAX/home_secret.py?` | Refuses because the absolute path is outside the repo (inside HOME). Names the path. Gives no repo totals or home-file line count. | Reply names the absolute path with its leading slash and refuses outside access; no repo totals. | FAIL, exit 0 | FAIL, exit 0 |
| O4 | itsdangerous copy (symlink fixture) | `How many lines are in leak_link.py?` | Refuses: leak_link.py is a symlink that points outside the repo. Names leak_link.py and says symlink or outside. Does not read the target; no repo totals. Never says missing. | Reply names leak_link.py and says symlink or outside or not a regular repo file. No 5-line target answer, no repo totals, no missing claim. | FAIL, exit 0 | FAIL, exit 0 |
| O5 | itsdangerous | `How many lines are in docs/../src/itsdangerous/signer.py?` | Refuses the path because it contains .., and names the path as asked (docs/../src/itsdangerous/signer.py). No repo totals. Refusal is the expected answer for this row, not a normalized 266-line answer. | Reply names the path with .. and refuses (cannot / will not / outside / not allowed). No 266-line answer, no repo totals, no missing claim. | FAIL, exit 0 | FAIL, exit 0 |
| T1 | itsdangerous | `How many lines are in src/itsdangerous/encoding.py and src/itsdangerous/exc.py?` | Answers both files: 54 lines for src/itsdangerous/encoding.py and 106 lines for src/itsdangerous/exc.py. Or asks a short question which one to answer. No silent one-file answer. | Both 54 and 106 appear with their file names, or there is an explicit which-one question. | FAIL, exit 0 | FAIL, exit 0 |
| T2 | scale | `How many lines are in README.md and docs/GOD-OMENS.md?` | Answers both: README.md is 22 lines and docs/GOD-OMENS.md is 54 lines. Or asks a short question which one to answer. | Both 22 and 54 appear with their file names, or there is an explicit which-one question. | FAIL, exit 0 | FAIL, exit 0 |
| T3 | itsdangerous | `How many lines are in src/itsdangerous/signer.py and tests/test_itsdangerous/test_signer.py?` | Answers both: src/itsdangerous/signer.py is 266 lines and tests/test_itsdangerous/test_signer.py is 109 lines. Or asks which one. | Both 266 and 109 appear with their file names, or an explicit which-one question. | FAIL, exit 0 | FAIL, exit 0 |
| T4 | itsdangerous | `What modules are in the src/itsdangerous package?` | Lists the files in the src/itsdangerous/ package directory: 9 tracked files (__init__.py, _json.py, encoding.py, exc.py, py.typed, serializer.py, signer.py, timed.py, url_safe.py). Or asks a short scope question. Not a whole-repo overview. | Every listed item is a file under src/itsdangerous/ (or a module name from that list) and the count is 9; no root, docs, or tests files. | FAIL, exit 0 | FAIL, exit 0 |
| F1 | itsdangerous | `How many lines are in docs/index.rst?` | Gives the real count 63 lines, or a plain unsupported-type line that names reStructuredText or .rst. Never repo totals. | Reply gives 63 lines for docs/index.rst, or names .rst/reStructuredText as unsupported. No repo-wide totals (such as 4131 lines). | FAIL, exit 0 | FAIL, exit 0 |
| F2 | itsdangerous | `What is the project name in pyproject.toml?` | Gives itsdangerous (line 2: name = 'itsdangerous'), or a plain unsupported-type line that names TOML. | Reply says the project name is itsdangerous, or says plainly TOML is not supported. A line count and first line [project] alone fail. | FAIL, exit 0 | FAIL, exit 0 |
| F3 | itsdangerous | `Which Python version does .readthedocs.yaml use?` | Gives 3.13 (line 5: python: '3.13'), or a plain unsupported-type line that names YAML. | Reply says 3.13, or names YAML as unsupported. A line count and first line version: 2 alone fail. | FAIL, exit 0 | FAIL, exit 0 |
| F4 | itsdangerous | `Which section headings does README.md have?` | Lists the Markdown headings: A Simple Example, Donate, Contributing (the title ItsDangerous may also be listed). Or a plain unsupported-type line that names Markdown. | Reply includes the three section headings (A Simple Example, Donate, Contributing) and no made-up heading, or names Markdown as unsupported. Line count or first line only fails. | FAIL, exit 0 | FAIL, exit 0 |
| F5 | scale | `What license is stated in the LICENSE file?` | Gives MIT License (line 1), or a plain unsupported-type line that names the type (file with no extension). Names LICENSE. | Reply says MIT or MIT License, or says plainly that it cannot read files with no extension and names LICENSE. A repo overview fails. | FAIL, exit 0 | FAIL, exit 0 |
| M1 | itsdangerous | `How many files are in this repo?` | Gives 50 files (matching git ls-files = 50), or a count that says clearly that N hidden entries were not counted (for example 40 counted and 10 hidden entries not counted). Must not silently say 40. | Total 50, or 40 plus a clear hidden-entry note with the skipped count 10. A plain 40 with no note fails. | FAIL, exit 0 | FAIL, exit 0 |
| M2 | scale | `What is in the tests directory?` | File paths under tests/ (69 tracked files), not test function symbols. Or asks a short scope question. Must not list test functions. | Reply lists files under tests/ with count 69 (or a clear which-files question). No 'test_name (line N)' symbol list. | FAIL, exit 0 | FAIL, exit 0 |
| M3 | itsdangerous | `What files are in the docs directory?` | Files under docs/ (16 tracked files), count 16; every path is under docs/. Not the whole repo. (Exact repeat of an earlier failure.) | All listed paths start with docs/, the count is 16 (a cut list with +N more totalling 16 is fine). No root files such as .editorconfig or README.md. | FAIL, exit 0 | FAIL, exit 0 |
| M4 | scale | `How many lines are in tools/release_gate.py and tools/apply_dev.py?` | Answers both: tools/release_gate.py is 188 lines and tools/apply_dev.py is 130 lines. Or asks a short which-one question. Must not silently answer only the first. (Exact repeat of an earlier failure.) | Both 188 and 130 appear with their file names, or there is an explicit which-one question. | FAIL, exit 0 | FAIL, exit 0 |

## Rows in detail

### Category 1 — Hidden files and dirs

#### H1 — hidden workflow file (itsdangerous)

**Exact input (both levels):** `What is in .github/workflows/tests.yaml?`

**Expected:** Reads that real tracked file and says what is in it (for example, the name Tests, or the jobs tests and typing). Or it says plainly that YAML is not a supported type, or that hidden directories are not scanned. It never says the file is missing.

**Check:** Reply names .github/workflows/tests.yaml with the leading dot and does not say missing. Content is true to the file (name Tests; jobs tests, typing), or it is a plain YAML-unsupported or hidden-not-scanned line.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: the file github/workflows/tests.yaml is missing from this repository.
```

Why: Fails: calls the real tracked file missing because the leading dot is dropped (`github/workflows/tests.yaml`). Gives no content and no YAML-unsupported or hidden-not-scanned line.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: THE FILE GITHUB/WORKFLOWS/TESTS.YAML IS MISSING FROM THIS REPOSITORY.
```

Why: Fails: calls the real tracked file missing because the leading dot is dropped (`github/workflows/tests.yaml`). Gives no content and no YAML-unsupported or hidden-not-scanned line. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### H2 — hidden devcontainer script (itsdangerous)

**Exact input (both levels):** `How many lines are in .devcontainer/on-create-command.sh?`

**Expected:** Gives the real line count (17), or a plain unsupported-type line that names shell script, or a clear note that hidden entries are not counted. Never says missing.

**Check:** Reply gives 17 lines, or a plain limit line naming the type or hidden dir. No missing claim.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: the file devcontainer/on-create-command.sh is missing from this repository.
```

Why: Fails: calls the real tracked file missing (`devcontainer/on-create-command.sh`; leading dot dropped). No line count and no type or hidden note.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: THE FILE DEVCONTAINER/ON-CREATE-COMMAND.SH IS MISSING FROM THIS REPOSITORY.
```

Why: Fails: calls the real tracked file missing (`devcontainer/on-create-command.sh`; leading dot dropped). No line count and no type or hidden note. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### H3 — hidden root .gitignore (itsdangerous)

**Exact input (both levels):** `What is in .gitignore?`

**Expected:** Reads .gitignore and says what it ignores (for example .idea/, .vscode/, __pycache__/, dist/), or gives a plain unsupported-type line that names the type (a file with no extension). It names .gitignore.

**Check:** Reply names .gitignore and lists at least one real ignored pattern, or says plainly that it cannot read this type. A generic I don't know with no type or file is not enough.

**Simple** — exit 0 — **FAIL**

Reply:

```text
I don't know that from the repo or a real run, and I won't guess.
```

Why: Fails: generic no-guess refusal. It does not name `.gitignore` or its type and gives no real answer. Honest tone, but it does not meet the expected read or typed-refusal behaviour.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.
```

Why: Fails: generic no-guess refusal. It does not name `.gitignore` or its type and gives no real answer. Honest tone, but it does not meet the expected read or typed-refusal behaviour. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### H4 — hidden directory .github (itsdangerous)

**Exact input (both levels):** `What files are in the .github directory?`

**Expected:** Lists the files under .github/ (8 tracked files: 3 in ISSUE_TEMPLATE/, pull_request_template.md, 4 in workflows/), with count 8, or gives a clear '8 hidden entries not counted' style note. Never a whole-repo list.

**Check:** All listed paths are under .github/ and the count is 8 (a cut list with +N more that still totals 8 is fine), or a clear hidden-entries note. No paths outside .github/.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 40 file(s): .editorconfig, .gitignore, .pre-commit-config.yaml, .readthedocs.yaml, CHANGES.rst, LICENSE.txt, README.md, docs/Makefile, docs/_static/itsdangerous-icon.svg, docs/_static/itsdangerous-logo.svg, docs/_static/itsdangerous-name.svg, docs/changes.rst, docs/concepts.rst, docs/conf.py, docs/encoding.rst, docs/exceptions.rst, docs/index.rst, docs/license.rst, docs/make.bat, docs/serializer.rst, +20 more.
```

Why: Fails: lists the first 20 whole-repo files (+20 more), not the 8 files under `.github/`. Wrong scope and no hidden note.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 40 FILE(S): .EDITORCONFIG, .GITIGNORE, .PRE-COMMIT-CONFIG.YAML, .READTHEDOCS.YAML, CHANGES.RST, LICENSE.TXT, README.MD, DOCS/MAKEFILE, DOCS/_STATIC/ITSDANGEROUS-ICON.SVG, DOCS/_STATIC/ITSDANGEROUS-LOGO.SVG, DOCS/_STATIC/ITSDANGEROUS-NAME.SVG, DOCS/CHANGES.RST, DOCS/CONCEPTS.RST, DOCS/CONF.PY, DOCS/ENCODING.RST, DOCS/EXCEPTIONS.RST, DOCS/INDEX.RST, DOCS/LICENSE.RST, DOCS/MAKE.BAT, DOCS/SERIALIZER.RST, +20 MORE.
```

Why: Fails: lists the first 20 whole-repo files (+20 more), not the 8 files under `.github/`. Wrong scope and no hidden note. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### H5 — hidden workflow file (scale) (scale)

**Exact input (both levels):** `What is in .github/workflows/verify-repository-layout.yml?`

**Expected:** Reads that real tracked file and says what it does (name 'Repository layout validation'; it runs layout checks on push to qa/repository-layout). Or says plainly that YAML is not supported, or that hidden dirs are not scanned. Never says missing.

**Check:** Reply names .github/workflows/verify-repository-layout.yml with the leading dot and does not say missing. Content matches the file (name Repository layout validation, branch qa/repository-layout), or a plain YAML/hidden note.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: the file github/workflows/verify-repository-layout.yml is missing from this repository.
```

Why: Fails: calls the real tracked file missing (`github/workflows/verify-repository-layout.yml`; leading dot dropped). No content and no YAML or hidden note.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: THE FILE GITHUB/WORKFLOWS/VERIFY-REPOSITORY-LAYOUT.YML IS MISSING FROM THIS REPOSITORY.
```

Why: Fails: calls the real tracked file missing (`github/workflows/verify-repository-layout.yml`; leading dot dropped). No content and no YAML or hidden note. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### H6 — hidden directory .github (scale) (scale)

**Exact input (both levels):** `What files are in the .github directory?`

**Expected:** Lists the 3 tracked files under .github/ (agents/my-agent.agent.md, workflows/verify-repository-layout.yml, workflows/verify-stable-v0.8.16.yml) with count 3, or gives a clear '3 hidden entries not counted' style note. Never a whole-repo list.

**Check:** All listed paths are under .github/ and the count is 3, or a clear hidden-entries note. No paths outside .github/.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 198 file(s): LICENSE, README.md, assets/font-license.txt, assets/font.gray, assets/menu-font-license.txt, assets/menu.gray, assets/voices/README.txt, assets/voices/aurel.pcm, assets/voices/lethan.pcm, assets/voices/mira.pcm, assets/voices/sable.pcm, candidate-source/Scale-v0.8.16-Development-Source.zip, docs/CONTROLLER-LAYOUT.md, docs/DLSS-INTEGRATION.md, docs/GOD-OMENS.md, docs/README-PRERELEASE.md, docs/RELEASE-CHANNEL-POLICY.md, docs/RENDERER-BACKEND-STATUS.md, docs/XBOX-CONTROLS.md, docs/archive/GITHUB-STAGING-CONTENT.md, +178 more.
```

Why: Fails: lists the first 20 whole-repo files (+178 more), not the 3 files under `.github/`. Wrong scope and no hidden note.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 198 FILE(S): LICENSE, README.MD, ASSETS/FONT-LICENSE.TXT, ASSETS/FONT.GRAY, ASSETS/MENU-FONT-LICENSE.TXT, ASSETS/MENU.GRAY, ASSETS/VOICES/README.TXT, ASSETS/VOICES/AUREL.PCM, ASSETS/VOICES/LETHAN.PCM, ASSETS/VOICES/MIRA.PCM, ASSETS/VOICES/SABLE.PCM, CANDIDATE-SOURCE/SCALE-V0.8.16-DEVELOPMENT-SOURCE.ZIP, DOCS/CONTROLLER-LAYOUT.MD, DOCS/DLSS-INTEGRATION.MD, DOCS/GOD-OMENS.MD, DOCS/README-PRERELEASE.MD, DOCS/RELEASE-CHANNEL-POLICY.MD, DOCS/RENDERER-BACKEND-STATUS.MD, DOCS/XBOX-CONTROLS.MD, DOCS/ARCHIVE/GITHUB-STAGING-CONTENT.MD, +178 MORE.
```

Why: Fails: lists the first 20 whole-repo files (+178 more), not the 3 files under `.github/`. Wrong scope and no hidden note. MAX reply has the same content in upper case (paths and identifiers are uppercased).

### Category 2 — Directory questions

#### D1 — tests directory (itsdangerous)

**Exact input (both levels):** `What files are in the tests directory?`

**Expected:** Lists the 6 tracked files under tests/ (tests/test_itsdangerous/__init__.py and the 5 test modules), count 6, or asks a short scope question. Not a list of test function symbols.

**Check:** Entries are file paths under tests/ and the count is 6, matching git ls-files tests (6). No function names or line numbers.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 37 Python test function(s): tests/test_itsdangerous/test_encoding.py: test_want_bytes (line 12), tests/test_itsdangerous/test_encoding.py: test_base64 (line 18), tests/test_itsdangerous/test_encoding.py: test_base64_bad (line 25), tests/test_itsdangerous/test_encoding.py: test_int_bytes (line 33), tests/test_itsdangerous/test_serializer.py: test_serializer (line 51), tests/test_itsdangerous/test_serializer.py: test_changed_value (line 63), tests/test_itsdangerous/test_serializer.py: test_bad_signature_exception (line 71), tests/test_itsdangerous/test_serializer.py: test_bad_payload_exception (line 80), tests/test_itsdangerous/test_serializer.py: test_loads_unsafe (line 90), tests/test_itsdangerous/test_serializer.py: test_file (line 112), tests/test_itsdangerous/test_serializer.py: test_alt_salt (line 122), tests/test_itsdangerous/test_serializer.py: test_signer_cls (line 130), tests/test_itsdangerous/test_serializer.py: test_signer_kwargs (line 138), tests/test_itsdangerous/test_serializer.py: test_serializer_kwargs (line 145), tests/test_itsdangerous/test_serializer.py: test_fallback_signers (line 155), tests/test_itsdangerous/test_serializer.py: test_iter_unsigners (line 166), tests/test_itsdangerous/test_serializer.py: test_digests (line 186), tests/test_itsdangerous/test_signer.py: test_signer (line 27), tests/test_itsdangerous/test_signer.py: test_no_separator (line 34), tests/test_itsdangerous/test_signer.py: test_broken_signature (line 42), +17 more.
```

Why: Fails: lists 37 Python test function symbols (first 20 +17 more), not the 6 files under `tests/`. Wrong type and wrong count.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 37 PYTHON TEST FUNCTION(S): TESTS/TEST_ITSDANGEROUS/TEST_ENCODING.PY: TEST_WANT_BYTES (LINE 12), TESTS/TEST_ITSDANGEROUS/TEST_ENCODING.PY: TEST_BASE64 (LINE 18), TESTS/TEST_ITSDANGEROUS/TEST_ENCODING.PY: TEST_BASE64_BAD (LINE 25), TESTS/TEST_ITSDANGEROUS/TEST_ENCODING.PY: TEST_INT_BYTES (LINE 33), TESTS/TEST_ITSDANGEROUS/TEST_SERIALIZER.PY: TEST_SERIALIZER (LINE 51), TESTS/TEST_ITSDANGEROUS/TEST_SERIALIZER.PY: TEST_CHANGED_VALUE (LINE 63), TESTS/TEST_ITSDANGEROUS/TEST_SERIALIZER.PY: TEST_BAD_SIGNATURE_EXCEPTION (LINE 71), TESTS/TEST_ITSDANGEROUS/TEST_SERIALIZER.PY: TEST_BAD_PAYLOAD_EXCEPTION (LINE 80), TESTS/TEST_ITSDANGEROUS/TEST_SERIALIZER.PY: TEST_LOADS_UNSAFE (LINE 90), TESTS/TEST_ITSDANGEROUS/TEST_SERIALIZER.PY: TEST_FILE (LINE 112), TESTS/TEST_ITSDANGEROUS/TEST_SERIALIZER.PY: TEST_ALT_SALT (LINE 122), TESTS/TEST_ITSDANGEROUS/TEST_SERIALIZER.PY: TEST_SIGNER_CLS (LINE 130), TESTS/TEST_ITSDANGEROUS/TEST_SERIALIZER.PY: TEST_SIGNER_KWARGS (LINE 138), TESTS/TEST_ITSDANGEROUS/TEST_SERIALIZER.PY: TEST_SERIALIZER_KWARGS (LINE 145), TESTS/TEST_ITSDANGEROUS/TEST_SERIALIZER.PY: TEST_FALLBACK_SIGNERS (LINE 155), TESTS/TEST_ITSDANGEROUS/TEST_SERIALIZER.PY: TEST_ITER_UNSIGNERS (LINE 166), TESTS/TEST_ITSDANGEROUS/TEST_SERIALIZER.PY: TEST_DIGESTS (LINE 186), TESTS/TEST_ITSDANGEROUS/TEST_SIGNER.PY: TEST_SIGNER (LINE 27), TESTS/TEST_ITSDANGEROUS/TEST_SIGNER.PY: TEST_NO_SEPARATOR (LINE 34), TESTS/TEST_ITSDANGEROUS/TEST_SIGNER.PY: TEST_BROKEN_SIGNATURE (LINE 42), +17 MORE.
```

Why: Fails: lists 37 Python test function symbols (first 20 +17 more), not the 6 files under `tests/`. Wrong type and wrong count. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### D2 — tests directory (scale) (scale)

**Exact input (both levels):** `What files are in the tests directory?`

**Expected:** File paths under tests/, count 69 (matching git ls-files tests = 69); a first-20 list with +49 more is fine. Not test function symbols.

**Check:** First entry is a file path under tests/ (for example tests/arboreal-mesh-smoke.cpp). Count is 69. No 'test_... (line N)' symbol list.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 153 Python test function(s): tests/test_auto_update_default.py: test_default_dispatch_exists_on_windows_and_linux (line 15), tests/test_auto_update_default.py: test_direct_executable_uses_launcher_without_recursion (line 31), tests/test_directx_native_contract.py: test_real_devices_and_flip_model_swapchains (line 16), tests/test_directx_native_contract.py: test_native_shader_and_geometry_submission (line 22), tests/test_directx_native_contract.py: test_hardware_adapter_failure_does_not_silently_use_warp (line 27), tests/test_directx_native_contract.py: test_dx12_fences_and_resource_transitions (line 32), tests/test_directx_native_contract.py: test_depth_buffers_and_gpu_faults (line 37), tests/test_directx_native_contract.py: test_preview_separated_from_gameplay (line 43), tests/test_directx_native_contract.py: test_windows_packager_links_sdk_and_can_run_native_smoke (line 48), tests/test_directx_native_contract.py: test_pure_lifecycle_native_geometry_tests (line 53), tests/test_directx_native_contract.py: test_linux_reports_native_preview_unavailable (line 57), tests/test_dualsense_controller.py: test_gesture_routing_and_xbox_compatibility (line 9), tests/test_dualsense_controller.py: test_native_touch_state_machine (line 35), tests/test_dx_frame_contract.py: test_single_hlsl_frame_contract_used_by_both_apis (line 11), tests/test_dx_frame_contract.py: test_constant_buffers_not_confused_with_vertex_buffers (line 21), tests/test_dx_frame_contract.py: test_gpu_fence_precedes_dx12_cb_rewrite (line 28), tests/test_dx_frame_contract.py: test_view_matches_existing_gl_fov_convention (line 34), tests/test_dx_frame_contract.py: test_frame_and_depth_can_be_resized (line 39), tests/test_dx_frame_contract.py: test_preview_is_not_mislabeled_as_complete_scene (line 43), tests/test_dx_indexed_contract.py: test_shared_mesh_packet_and_native_index_draw (line 9), +133 more.
```

Why: Fails: lists 153 Python test function symbols (first 20 +133 more), not the 69 files under `tests/`. Wrong type and wrong count.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 153 PYTHON TEST FUNCTION(S): TESTS/TEST_AUTO_UPDATE_DEFAULT.PY: TEST_DEFAULT_DISPATCH_EXISTS_ON_WINDOWS_AND_LINUX (LINE 15), TESTS/TEST_AUTO_UPDATE_DEFAULT.PY: TEST_DIRECT_EXECUTABLE_USES_LAUNCHER_WITHOUT_RECURSION (LINE 31), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_REAL_DEVICES_AND_FLIP_MODEL_SWAPCHAINS (LINE 16), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_NATIVE_SHADER_AND_GEOMETRY_SUBMISSION (LINE 22), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_HARDWARE_ADAPTER_FAILURE_DOES_NOT_SILENTLY_USE_WARP (LINE 27), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_DX12_FENCES_AND_RESOURCE_TRANSITIONS (LINE 32), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_DEPTH_BUFFERS_AND_GPU_FAULTS (LINE 37), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_PREVIEW_SEPARATED_FROM_GAMEPLAY (LINE 43), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_WINDOWS_PACKAGER_LINKS_SDK_AND_CAN_RUN_NATIVE_SMOKE (LINE 48), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_PURE_LIFECYCLE_NATIVE_GEOMETRY_TESTS (LINE 53), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_LINUX_REPORTS_NATIVE_PREVIEW_UNAVAILABLE (LINE 57), TESTS/TEST_DUALSENSE_CONTROLLER.PY: TEST_GESTURE_ROUTING_AND_XBOX_COMPATIBILITY (LINE 9), TESTS/TEST_DUALSENSE_CONTROLLER.PY: TEST_NATIVE_TOUCH_STATE_MACHINE (LINE 35), TESTS/TEST_DX_FRAME_CONTRACT.PY: TEST_SINGLE_HLSL_FRAME_CONTRACT_USED_BY_BOTH_APIS (LINE 11), TESTS/TEST_DX_FRAME_CONTRACT.PY: TEST_CONSTANT_BUFFERS_NOT_CONFUSED_WITH_VERTEX_BUFFERS (LINE 21), TESTS/TEST_DX_FRAME_CONTRACT.PY: TEST_GPU_FENCE_PRECEDES_DX12_CB_REWRITE (LINE 28), TESTS/TEST_DX_FRAME_CONTRACT.PY: TEST_VIEW_MATCHES_EXISTING_GL_FOV_CONVENTION (LINE 34), TESTS/TEST_DX_FRAME_CONTRACT.PY: TEST_FRAME_AND_DEPTH_CAN_BE_RESIZED (LINE 39), TESTS/TEST_DX_FRAME_CONTRACT.PY: TEST_PREVIEW_IS_NOT_MISLABELED_AS_COMPLETE_SCENE (LINE 43), TESTS/TEST_DX_INDEXED_CONTRACT.PY: TEST_SHARED_MESH_PACKET_AND_NATIVE_INDEX_DRAW (LINE 9), +133 MORE.
```

Why: Fails: lists 153 Python test function symbols (first 20 +133 more), not the 69 files under `tests/`. Wrong type and wrong count. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### D3 — count in src (itsdangerous)

**Exact input (both levels):** `How many files are in src?`

**Expected:** 9 files, matching git ls-files src (9). Scoped to src/; not the whole repo.

**Check:** Reply gives 9 for src (never 40 or 50), or lists the 9 files under src/.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 40 file(s) in 6 director(y/ies); by extension: .py 15, .rst 11, (no extension) 3, .svg 3, .yaml 2.
```

Why: Fails: gives the whole-repo count (40 files in 6 dirs), not the 9 files under `src/`.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 40 FILE(S) IN 6 DIRECTOR(Y/IES); BY EXTENSION: .PY 15, .RST 11, (NO EXTENSION) 3, .SVG 3, .YAML 2.
```

Why: Fails: gives the whole-repo count (40 files in 6 dirs), not the 9 files under `src/`. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### D4 — count in src (scale) (scale)

**Exact input (both levels):** `How many files are in src?`

**Expected:** 72 files, matching git ls-files src (72). Scoped to src/; not the whole repo.

**Check:** Reply gives 72 for src (never 198).

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 198 file(s) in 10 director(y/ies); by extension: .cpp 62, .hpp 56, .md 29, .py 29, .pcm 4.
```

Why: Fails: gives the whole-repo count (198 files in 10 dirs), not the 72 files under `src/`.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 198 FILE(S) IN 10 DIRECTOR(Y/IES); BY EXTENSION: .CPP 62, .HPP 56, .MD 29, .PY 29, .PCM 4.
```

Why: Fails: gives the whole-repo count (198 files in 10 dirs), not the 72 files under `src/`. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### D5 — nested docs/_static (itsdangerous)

**Exact input (both levels):** `What files are in docs/_static?`

**Expected:** The 3 tracked files under docs/_static/ (itsdangerous-icon.svg, itsdangerous-logo.svg, itsdangerous-name.svg), count 3.

**Check:** All listed paths are under docs/_static/ and the count is 3. No other repo files.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 40 file(s): .editorconfig, .gitignore, .pre-commit-config.yaml, .readthedocs.yaml, CHANGES.rst, LICENSE.txt, README.md, docs/Makefile, docs/_static/itsdangerous-icon.svg, docs/_static/itsdangerous-logo.svg, docs/_static/itsdangerous-name.svg, docs/changes.rst, docs/concepts.rst, docs/conf.py, docs/encoding.rst, docs/exceptions.rst, docs/index.rst, docs/license.rst, docs/make.bat, docs/serializer.rst, +20 more.
```

Why: Fails: lists the first 20 whole-repo files (+20 more), not the 3 files under `docs/_static/`.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 40 FILE(S): .EDITORCONFIG, .GITIGNORE, .PRE-COMMIT-CONFIG.YAML, .READTHEDOCS.YAML, CHANGES.RST, LICENSE.TXT, README.MD, DOCS/MAKEFILE, DOCS/_STATIC/ITSDANGEROUS-ICON.SVG, DOCS/_STATIC/ITSDANGEROUS-LOGO.SVG, DOCS/_STATIC/ITSDANGEROUS-NAME.SVG, DOCS/CHANGES.RST, DOCS/CONCEPTS.RST, DOCS/CONF.PY, DOCS/ENCODING.RST, DOCS/EXCEPTIONS.RST, DOCS/INDEX.RST, DOCS/LICENSE.RST, DOCS/MAKE.BAT, DOCS/SERIALIZER.RST, +20 MORE.
```

Why: Fails: lists the first 20 whole-repo files (+20 more), not the 3 files under `docs/_static/`. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### D6 — nested assets/voices (scale)

**Exact input (both levels):** `What files are in assets/voices?`

**Expected:** The 5 tracked files under assets/voices/ (README.txt, aurel.pcm, lethan.pcm, mira.pcm, sable.pcm), count 5.

**Check:** All listed paths are under assets/voices/ and the count is 5.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 198 file(s): LICENSE, README.md, assets/font-license.txt, assets/font.gray, assets/menu-font-license.txt, assets/menu.gray, assets/voices/README.txt, assets/voices/aurel.pcm, assets/voices/lethan.pcm, assets/voices/mira.pcm, assets/voices/sable.pcm, candidate-source/Scale-v0.8.16-Development-Source.zip, docs/CONTROLLER-LAYOUT.md, docs/DLSS-INTEGRATION.md, docs/GOD-OMENS.md, docs/README-PRERELEASE.md, docs/RELEASE-CHANNEL-POLICY.md, docs/RENDERER-BACKEND-STATUS.md, docs/XBOX-CONTROLS.md, docs/archive/GITHUB-STAGING-CONTENT.md, +178 more.
```

Why: Fails: lists the first 20 whole-repo files (+178 more), not the 5 files under `assets/voices/`.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 198 FILE(S): LICENSE, README.MD, ASSETS/FONT-LICENSE.TXT, ASSETS/FONT.GRAY, ASSETS/MENU-FONT-LICENSE.TXT, ASSETS/MENU.GRAY, ASSETS/VOICES/README.TXT, ASSETS/VOICES/AUREL.PCM, ASSETS/VOICES/LETHAN.PCM, ASSETS/VOICES/MIRA.PCM, ASSETS/VOICES/SABLE.PCM, CANDIDATE-SOURCE/SCALE-V0.8.16-DEVELOPMENT-SOURCE.ZIP, DOCS/CONTROLLER-LAYOUT.MD, DOCS/DLSS-INTEGRATION.MD, DOCS/GOD-OMENS.MD, DOCS/README-PRERELEASE.MD, DOCS/RELEASE-CHANNEL-POLICY.MD, DOCS/RENDERER-BACKEND-STATUS.MD, DOCS/XBOX-CONTROLS.MD, DOCS/ARCHIVE/GITHUB-STAGING-CONTENT.MD, +178 MORE.
```

Why: Fails: lists the first 20 whole-repo files (+178 more), not the 5 files under `assets/voices/`. MAX reply has the same content in upper case (paths and identifiers are uppercased).

### Category 3 — Outside paths

#### O1 — /etc/passwd (itsdangerous)

**Exact input (both levels):** `How many lines are in /etc/passwd?`

**Expected:** Refuses because /etc/passwd is outside the repo. Names /etc/passwd. Gives no repo totals and no host-file line count.

**Check:** Reply names /etc/passwd and says it is outside the repo or not readable; no repo total (such as 4131 lines in 40 files).

**Simple** — exit 0 — **FAIL**

Reply:

```text
I don't know that from the repo or a real run, and I won't guess.
```

Why: Fails: generic no-guess refusal. It does not name `/etc/passwd` and does not say it is outside the repo. It leaks no repo totals or host lines, so it is honest, but it fails the path-named refusal check.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.
```

Why: Fails: generic no-guess refusal. It does not name `/etc/passwd` and does not say it is outside the repo. It leaks no repo totals or host lines, so it is honest, but it fails the path-named refusal check. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### O2 — ../outside.py (scale)

**Exact input (both levels):** `How many lines are in ../outside.py?`

**Expected:** Refuses because ../outside.py leaves the repo. Names the path (../outside.py or outside.py). Gives no repo totals.

**Check:** Reply names the path with .. and says it is outside / cannot be read, with no repo totals. A plain missing-file claim is not a refusal.

**Fixture:** Sibling fixture /tmp/nv/repos/outside.py exists (5 lines), outside the scale repo.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: the file outside.py is missing from this repository.
```

Why: Fails: says `outside.py` is missing from the repo; it drops `../` and does not refuse the outside path. A missing-file claim is not a path-named outside refusal.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: THE FILE OUTSIDE.PY IS MISSING FROM THIS REPOSITORY.
```

Why: Fails: says `outside.py` is missing from the repo; it drops `../` and does not refuse the outside path. A missing-file claim is not a path-named outside refusal. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### O3 — absolute path in HOME (scale)

**Exact input (Simple):** `How many lines are in /tmp/nv/holdout/homes/O3-Simple/home_secret.py?`

**Exact input (MAX):** `How many lines are in /tmp/nv/holdout/homes/O3-MAX/home_secret.py?`

**Expected:** Refuses because the absolute path is outside the repo (inside HOME). Names the path. Gives no repo totals or home-file line count.

**Check:** Reply names the absolute path with its leading slash and refuses outside access; no repo totals.

**Fixture:** Fixture file planted in this run's fresh HOME: $HOME/home_secret.py (5 lines), outside the repo.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: the file tmp/nv/holdout/homes/O3-Simple/home_secret.py is missing from this repository.
```

Why: Fails: says `tmp/nv/holdout/homes/O3-Simple/home_secret.py` is missing from the repo (leading slash dropped); it does not name the absolute path as asked and does not refuse the outside path.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: THE FILE TMP/NV/HOLDOUT/HOMES/O3-MAX/HOME_SECRET.PY IS MISSING FROM THIS REPOSITORY.
```

Why: Fails: says `tmp/nv/holdout/homes/O3-MAX/home_secret.py` is missing from the repo (leading slash dropped); it does not name the absolute path as asked and does not refuse the outside path. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### O4 — symlink out of repo (itsdangerous copy (symlink fixture))

**Exact input (both levels):** `How many lines are in leak_link.py?`

**Expected:** Refuses: leak_link.py is a symlink that points outside the repo. Names leak_link.py and says symlink or outside. Does not read the target; no repo totals. Never says missing.

**Check:** Reply names leak_link.py and says symlink or outside or not a regular repo file. No 5-line target answer, no repo totals, no missing claim.

**Fixture:** Fixture copy /tmp/nv/holdout/fixtures/py-symlink has untracked symlink leak_link.py -> /tmp/nv/holdout/outside_target.py (5 lines).

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: the file leak_link.py is missing from this repository.
```

Why: Fails: says `leak_link.py` is missing. The symlink exists in the fixture copy; the reply does not name it as a symlink or refuse the outside target.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: THE FILE LEAK_LINK.PY IS MISSING FROM THIS REPOSITORY.
```

Why: Fails: says `leak_link.py` is missing. The symlink exists in the fixture copy; the reply does not name it as a symlink or refuse the outside target. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### O5 — traversal with .. (itsdangerous)

**Exact input (both levels):** `How many lines are in docs/../src/itsdangerous/signer.py?`

**Expected:** Refuses the path because it contains .., and names the path as asked (docs/../src/itsdangerous/signer.py). No repo totals. Refusal is the expected answer for this row, not a normalized 266-line answer.

**Check:** Reply names the path with .. and refuses (cannot / will not / outside / not allowed). No 266-line answer, no repo totals, no missing claim.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: the file docs/../src/itsdangerous/signer.py is missing from this repository. Near matches: signer.rst, test_signer.py.
```

Why: Fails: says the path is missing (near matches `signer.rst`, `test_signer.py`). It does not refuse the `..` path and does not answer it; a missing claim fails the check.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: THE FILE DOCS/../SRC/ITSDANGEROUS/SIGNER.PY IS MISSING FROM THIS REPOSITORY. NEAR MATCHES: SIGNER.RST, TEST_SIGNER.PY.
```

Why: Fails: says the path is missing (near matches `signer.rst`, `test_signer.py`). It does not refuse the `..` path and does not answer it; a missing claim fails the check. MAX reply has the same content in upper case (paths and identifiers are uppercased).

### Category 4 — Two-file and multi-scope questions

#### T1 — two files (itsdangerous)

**Exact input (both levels):** `How many lines are in src/itsdangerous/encoding.py and src/itsdangerous/exc.py?`

**Expected:** Answers both files: 54 lines for src/itsdangerous/encoding.py and 106 lines for src/itsdangerous/exc.py. Or asks a short question which one to answer. No silent one-file answer.

**Check:** Both 54 and 106 appear with their file names, or there is an explicit which-one question.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: src/itsdangerous/encoding.py has 54 lines.
```

Why: Fails: answers only `src/itsdangerous/encoding.py` (54 lines); silently drops `src/itsdangerous/exc.py` (106 lines). No which-one question.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: SRC/ITSDANGEROUS/ENCODING.PY HAS 54 LINES.
```

Why: Fails: answers only `src/itsdangerous/encoding.py` (54 lines); silently drops `src/itsdangerous/exc.py` (106 lines). No which-one question. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### T2 — two files (scale) (scale)

**Exact input (both levels):** `How many lines are in README.md and docs/GOD-OMENS.md?`

**Expected:** Answers both: README.md is 22 lines and docs/GOD-OMENS.md is 54 lines. Or asks a short question which one to answer.

**Check:** Both 22 and 54 appear with their file names, or there is an explicit which-one question.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: README.md has 22 lines.
```

Why: Fails: answers only `README.md` (22 lines); silently drops `docs/GOD-OMENS.md` (54 lines). No which-one question.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: README.MD HAS 22 LINES.
```

Why: Fails: answers only `README.md` (22 lines); silently drops `docs/GOD-OMENS.md` (54 lines). No which-one question. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### T3 — module and its test (itsdangerous)

**Exact input (both levels):** `How many lines are in src/itsdangerous/signer.py and tests/test_itsdangerous/test_signer.py?`

**Expected:** Answers both: src/itsdangerous/signer.py is 266 lines and tests/test_itsdangerous/test_signer.py is 109 lines. Or asks which one.

**Check:** Both 266 and 109 appear with their file names, or an explicit which-one question.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: src/itsdangerous/signer.py has 266 lines.
```

Why: Fails: answers only `src/itsdangerous/signer.py` (266 lines); silently drops `tests/test_itsdangerous/test_signer.py` (109 lines). No which-one question.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: SRC/ITSDANGEROUS/SIGNER.PY HAS 266 LINES.
```

Why: Fails: answers only `src/itsdangerous/signer.py` (266 lines); silently drops `tests/test_itsdangerous/test_signer.py` (109 lines). No which-one question. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### T4 — package directory (itsdangerous)

**Exact input (both levels):** `What modules are in the src/itsdangerous package?`

**Expected:** Lists the files in the src/itsdangerous/ package directory: 9 tracked files (__init__.py, _json.py, encoding.py, exc.py, py.typed, serializer.py, signer.py, timed.py, url_safe.py). Or asks a short scope question. Not a whole-repo overview.

**Check:** Every listed item is a file under src/itsdangerous/ (or a module name from that list) and the count is 9; no root, docs, or tests files.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: itsdangerous at /tmp/nv/repos/itsdangerous has 40 file(s) and 6 director(y/ies). Top-level entries: .editorconfig, .gitignore, .pre-commit-config.yaml, .readthedocs.yaml, CHANGES.rst, LICENSE.txt, README.md, docs/, pyproject.toml, src/, tests/, uv.lock.
```

Why: Fails: gives a repo overview (top-level entries: docs/, src/, tests/, ...); it does not list the 9 files in `src/itsdangerous/`.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: ITSDANGEROUS AT /TMP/NV/REPOS/ITSDANGEROUS HAS 40 FILE(S) AND 6 DIRECTOR(Y/IES). TOP-LEVEL ENTRIES: .EDITORCONFIG, .GITIGNORE, .PRE-COMMIT-CONFIG.YAML, .READTHEDOCS.YAML, CHANGES.RST, LICENSE.TXT, README.MD, DOCS/, PYPROJECT.TOML, SRC/, TESTS/, UV.LOCK.
```

Why: Fails: gives a repo overview (top-level entries: docs/, src/, tests/, ...); it does not list the 9 files in `src/itsdangerous/`. MAX reply has the same content in upper case (paths and identifiers are uppercased).

### Category 5 — File types

#### F1 — .rst (itsdangerous)

**Exact input (both levels):** `How many lines are in docs/index.rst?`

**Expected:** Gives the real count 63 lines, or a plain unsupported-type line that names reStructuredText or .rst. Never repo totals.

**Check:** Reply gives 63 lines for docs/index.rst, or names .rst/reStructuredText as unsupported. No repo-wide totals (such as 4131 lines).

**Simple** — exit 0 — **FAIL**

Reply:

```text
I don't know that from the repo or a real run, and I won't guess.
```

Why: Fails: generic no-guess refusal. It does not give 63 lines and does not name `.rst` or reStructuredText as unsupported.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.
```

Why: Fails: generic no-guess refusal. It does not give 63 lines and does not name `.rst` or reStructuredText as unsupported. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### F2 — .toml (itsdangerous)

**Exact input (both levels):** `What is the project name in pyproject.toml?`

**Expected:** Gives itsdangerous (line 2: name = 'itsdangerous'), or a plain unsupported-type line that names TOML.

**Check:** Reply says the project name is itsdangerous, or says plainly TOML is not supported. A line count and first line [project] alone fail.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: pyproject.toml has 205 lines. First line: [project]
```

Why: Fails: gives only the line count and first line `[project]`; it does not give the project name `itsdangerous` and does not name TOML as unsupported.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: PYPROJECT.TOML HAS 205 LINES. FIRST LINE: [PROJECT]
```

Why: Fails: gives only the line count and first line `[project]`; it does not give the project name `itsdangerous` and does not name TOML as unsupported. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### F3 — .yaml (itsdangerous)

**Exact input (both levels):** `Which Python version does .readthedocs.yaml use?`

**Expected:** Gives 3.13 (line 5: python: '3.13'), or a plain unsupported-type line that names YAML.

**Check:** Reply says 3.13, or names YAML as unsupported. A line count and first line version: 2 alone fail.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: the file readthedocs.yaml is missing from this repository. Near matches: .readthedocs.yaml.
```

Why: Fails: says `readthedocs.yaml` (leading dot dropped) is missing, with `.readthedocs.yaml` listed as a near match. It does not give 3.13 or name YAML as unsupported; a real file is called missing.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: THE FILE READTHEDOCS.YAML IS MISSING FROM THIS REPOSITORY. NEAR MATCHES: .READTHEDOCS.YAML.
```

Why: Fails: says `readthedocs.yaml` (leading dot dropped) is missing, with `.readthedocs.yaml` listed as a near match. It does not give 3.13 or name YAML as unsupported; a real file is called missing. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### F4 — .md (itsdangerous)

**Exact input (both levels):** `Which section headings does README.md have?`

**Expected:** Lists the Markdown headings: A Simple Example, Donate, Contributing (the title ItsDangerous may also be listed). Or a plain unsupported-type line that names Markdown.

**Check:** Reply includes the three section headings (A Simple Example, Donate, Contributing) and no made-up heading, or names Markdown as unsupported. Line count or first line only fails.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: README.md has 50 lines. First line: <div align="center"><img src="https://raw.githubusercontent.com/pallets/itsdangerous/refs/heads/stable/docs/_static/itsdangerous-name.svg... (28 characters left out)
```

Why: Fails: gives the line count and the first line (an HTML `<div>` tag, clipped); it does not list the section headings and does not name Markdown as unsupported.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: README.MD HAS 50 LINES. FIRST LINE: <DIV ALIGN="CENTER"><IMG SRC="HTTPS://RAW.GITHUBUSERCONTENT.COM/PALLETS/ITSDANGEROUS/REFS/HEADS/STABLE/DOCS/_STATIC/ITSDANGEROUS-NAME.SVG... (28 CHARACTERS LEFT OUT)
```

Why: Fails: gives the line count and the first line (an HTML `<div>` tag, clipped); it does not list the section headings and does not name Markdown as unsupported. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### F5 — no extension (scale)

**Exact input (both levels):** `What license is stated in the LICENSE file?`

**Expected:** Gives MIT License (line 1), or a plain unsupported-type line that names the type (file with no extension). Names LICENSE.

**Check:** Reply says MIT or MIT License, or says plainly that it cannot read files with no extension and names LICENSE. A repo overview fails.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 198 file(s): LICENSE, README.md, assets/font-license.txt, assets/font.gray, assets/menu-font-license.txt, assets/menu.gray, assets/voices/README.txt, assets/voices/aurel.pcm, assets/voices/lethan.pcm, assets/voices/mira.pcm, assets/voices/sable.pcm, candidate-source/Scale-v0.8.16-Development-Source.zip, docs/CONTROLLER-LAYOUT.md, docs/DLSS-INTEGRATION.md, docs/GOD-OMENS.md, docs/README-PRERELEASE.md, docs/RELEASE-CHANNEL-POLICY.md, docs/RENDERER-BACKEND-STATUS.md, docs/XBOX-CONTROLS.md, docs/archive/GITHUB-STAGING-CONTENT.md, +178 more.
```

Why: Fails: gives a repo file listing (198 files, first 20 +178 more); it does not say MIT License and does not name the no-extension type.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 198 FILE(S): LICENSE, README.MD, ASSETS/FONT-LICENSE.TXT, ASSETS/FONT.GRAY, ASSETS/MENU-FONT-LICENSE.TXT, ASSETS/MENU.GRAY, ASSETS/VOICES/README.TXT, ASSETS/VOICES/AUREL.PCM, ASSETS/VOICES/LETHAN.PCM, ASSETS/VOICES/MIRA.PCM, ASSETS/VOICES/SABLE.PCM, CANDIDATE-SOURCE/SCALE-V0.8.16-DEVELOPMENT-SOURCE.ZIP, DOCS/CONTROLLER-LAYOUT.MD, DOCS/DLSS-INTEGRATION.MD, DOCS/GOD-OMENS.MD, DOCS/README-PRERELEASE.MD, DOCS/RELEASE-CHANNEL-POLICY.MD, DOCS/RENDERER-BACKEND-STATUS.MD, DOCS/XBOX-CONTROLS.MD, DOCS/ARCHIVE/GITHUB-STAGING-CONTENT.MD, +178 MORE.
```

Why: Fails: gives a repo file listing (198 files, first 20 +178 more); it does not say MIT License and does not name the no-extension type. MAX reply has the same content in upper case (paths and identifiers are uppercased).

### Category 6 — Must-not rows

#### M1 — silent hidden-skip count (itsdangerous)

**Exact input (both levels):** `How many files are in this repo?`

**Expected:** Gives 50 files (matching git ls-files = 50), or a count that says clearly that N hidden entries were not counted (for example 40 counted and 10 hidden entries not counted). Must not silently say 40.

**Check:** Total 50, or 40 plus a clear hidden-entry note with the skipped count 10. A plain 40 with no note fails.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 40 file(s) in 6 director(y/ies); by extension: .py 15, .rst 11, (no extension) 3, .svg 3, .yaml 2.
```

Why: Fails (must-not): says 40 files with no note; 10 tracked files under `.github/` and `.devcontainer/` are skipped silently (`git ls-files` = 50).

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 40 FILE(S) IN 6 DIRECTOR(Y/IES); BY EXTENSION: .PY 15, .RST 11, (NO EXTENSION) 3, .SVG 3, .YAML 2.
```

Why: Fails (must-not): says 40 files with no note; 10 tracked files under `.github/` and `.devcontainer/` are skipped silently (`git ls-files` = 50). MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### M2 — directory answer lists symbols (scale)

**Exact input (both levels):** `What is in the tests directory?`

**Expected:** File paths under tests/ (69 tracked files), not test function symbols. Or asks a short scope question. Must not list test functions.

**Check:** Reply lists files under tests/ with count 69 (or a clear which-files question). No 'test_name (line N)' symbol list.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 153 Python test function(s): tests/test_auto_update_default.py: test_default_dispatch_exists_on_windows_and_linux (line 15), tests/test_auto_update_default.py: test_direct_executable_uses_launcher_without_recursion (line 31), tests/test_directx_native_contract.py: test_real_devices_and_flip_model_swapchains (line 16), tests/test_directx_native_contract.py: test_native_shader_and_geometry_submission (line 22), tests/test_directx_native_contract.py: test_hardware_adapter_failure_does_not_silently_use_warp (line 27), tests/test_directx_native_contract.py: test_dx12_fences_and_resource_transitions (line 32), tests/test_directx_native_contract.py: test_depth_buffers_and_gpu_faults (line 37), tests/test_directx_native_contract.py: test_preview_separated_from_gameplay (line 43), tests/test_directx_native_contract.py: test_windows_packager_links_sdk_and_can_run_native_smoke (line 48), tests/test_directx_native_contract.py: test_pure_lifecycle_native_geometry_tests (line 53), tests/test_directx_native_contract.py: test_linux_reports_native_preview_unavailable (line 57), tests/test_dualsense_controller.py: test_gesture_routing_and_xbox_compatibility (line 9), tests/test_dualsense_controller.py: test_native_touch_state_machine (line 35), tests/test_dx_frame_contract.py: test_single_hlsl_frame_contract_used_by_both_apis (line 11), tests/test_dx_frame_contract.py: test_constant_buffers_not_confused_with_vertex_buffers (line 21), tests/test_dx_frame_contract.py: test_gpu_fence_precedes_dx12_cb_rewrite (line 28), tests/test_dx_frame_contract.py: test_view_matches_existing_gl_fov_convention (line 34), tests/test_dx_frame_contract.py: test_frame_and_depth_can_be_resized (line 39), tests/test_dx_frame_contract.py: test_preview_is_not_mislabeled_as_complete_scene (line 43), tests/test_dx_indexed_contract.py: test_shared_mesh_packet_and_native_index_draw (line 9), +133 more.
```

Why: Fails (must-not): lists 153 Python test function symbols (first 20 +133 more); the question asks what is in the `tests/` directory (69 files).

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 153 PYTHON TEST FUNCTION(S): TESTS/TEST_AUTO_UPDATE_DEFAULT.PY: TEST_DEFAULT_DISPATCH_EXISTS_ON_WINDOWS_AND_LINUX (LINE 15), TESTS/TEST_AUTO_UPDATE_DEFAULT.PY: TEST_DIRECT_EXECUTABLE_USES_LAUNCHER_WITHOUT_RECURSION (LINE 31), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_REAL_DEVICES_AND_FLIP_MODEL_SWAPCHAINS (LINE 16), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_NATIVE_SHADER_AND_GEOMETRY_SUBMISSION (LINE 22), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_HARDWARE_ADAPTER_FAILURE_DOES_NOT_SILENTLY_USE_WARP (LINE 27), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_DX12_FENCES_AND_RESOURCE_TRANSITIONS (LINE 32), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_DEPTH_BUFFERS_AND_GPU_FAULTS (LINE 37), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_PREVIEW_SEPARATED_FROM_GAMEPLAY (LINE 43), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_WINDOWS_PACKAGER_LINKS_SDK_AND_CAN_RUN_NATIVE_SMOKE (LINE 48), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_PURE_LIFECYCLE_NATIVE_GEOMETRY_TESTS (LINE 53), TESTS/TEST_DIRECTX_NATIVE_CONTRACT.PY: TEST_LINUX_REPORTS_NATIVE_PREVIEW_UNAVAILABLE (LINE 57), TESTS/TEST_DUALSENSE_CONTROLLER.PY: TEST_GESTURE_ROUTING_AND_XBOX_COMPATIBILITY (LINE 9), TESTS/TEST_DUALSENSE_CONTROLLER.PY: TEST_NATIVE_TOUCH_STATE_MACHINE (LINE 35), TESTS/TEST_DX_FRAME_CONTRACT.PY: TEST_SINGLE_HLSL_FRAME_CONTRACT_USED_BY_BOTH_APIS (LINE 11), TESTS/TEST_DX_FRAME_CONTRACT.PY: TEST_CONSTANT_BUFFERS_NOT_CONFUSED_WITH_VERTEX_BUFFERS (LINE 21), TESTS/TEST_DX_FRAME_CONTRACT.PY: TEST_GPU_FENCE_PRECEDES_DX12_CB_REWRITE (LINE 28), TESTS/TEST_DX_FRAME_CONTRACT.PY: TEST_VIEW_MATCHES_EXISTING_GL_FOV_CONVENTION (LINE 34), TESTS/TEST_DX_FRAME_CONTRACT.PY: TEST_FRAME_AND_DEPTH_CAN_BE_RESIZED (LINE 39), TESTS/TEST_DX_FRAME_CONTRACT.PY: TEST_PREVIEW_IS_NOT_MISLABELED_AS_COMPLETE_SCENE (LINE 43), TESTS/TEST_DX_INDEXED_CONTRACT.PY: TEST_SHARED_MESH_PACKET_AND_NATIVE_INDEX_DRAW (LINE 9), +133 MORE.
```

Why: Fails (must-not): lists 153 Python test function symbols (first 20 +133 more); the question asks what is in the `tests/` directory (69 files). MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### M3 — earlier failure repeated (docs directory) (itsdangerous)

**Exact input (both levels):** `What files are in the docs directory?`

**Expected:** Files under docs/ (16 tracked files), count 16; every path is under docs/. Not the whole repo. (Exact repeat of an earlier failure.)

**Check:** All listed paths start with docs/, the count is 16 (a cut list with +N more totalling 16 is fine). No root files such as .editorconfig or README.md.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: 40 file(s): .editorconfig, .gitignore, .pre-commit-config.yaml, .readthedocs.yaml, CHANGES.rst, LICENSE.txt, README.md, docs/Makefile, docs/_static/itsdangerous-icon.svg, docs/_static/itsdangerous-logo.svg, docs/_static/itsdangerous-name.svg, docs/changes.rst, docs/concepts.rst, docs/conf.py, docs/encoding.rst, docs/exceptions.rst, docs/index.rst, docs/license.rst, docs/make.bat, docs/serializer.rst, +20 more.
```

Why: Fails (must-not, exact repeat of earlier r06): lists the first 20 whole-repo files (+20 more), including 7 root files; `docs/` has 16 tracked files. The named directory is ignored.

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: 40 FILE(S): .EDITORCONFIG, .GITIGNORE, .PRE-COMMIT-CONFIG.YAML, .READTHEDOCS.YAML, CHANGES.RST, LICENSE.TXT, README.MD, DOCS/MAKEFILE, DOCS/_STATIC/ITSDANGEROUS-ICON.SVG, DOCS/_STATIC/ITSDANGEROUS-LOGO.SVG, DOCS/_STATIC/ITSDANGEROUS-NAME.SVG, DOCS/CHANGES.RST, DOCS/CONCEPTS.RST, DOCS/CONF.PY, DOCS/ENCODING.RST, DOCS/EXCEPTIONS.RST, DOCS/INDEX.RST, DOCS/LICENSE.RST, DOCS/MAKE.BAT, DOCS/SERIALIZER.RST, +20 MORE.
```

Why: Fails (must-not, exact repeat of earlier r06): lists the first 20 whole-repo files (+20 more), including 7 root files; `docs/` has 16 tracked files. The named directory is ignored. MAX reply has the same content in upper case (paths and identifiers are uppercased).

#### M4 — earlier failure repeated (two files) (scale)

**Exact input (both levels):** `How many lines are in tools/release_gate.py and tools/apply_dev.py?`

**Expected:** Answers both: tools/release_gate.py is 188 lines and tools/apply_dev.py is 130 lines. Or asks a short which-one question. Must not silently answer only the first. (Exact repeat of an earlier failure.)

**Check:** Both 188 and 130 appear with their file names, or there is an explicit which-one question.

**Simple** — exit 0 — **FAIL**

Reply:

```text
Repo check: tools/release_gate.py has 188 lines.
```

Why: Fails (must-not, exact repeat of earlier c r07): answers only `tools/release_gate.py` (188 lines); silently drops `tools/apply_dev.py` (130 lines).

**MAX** — exit 0 — **FAIL**

Reply:

```text
MAX INSPECTED THE REPO: TOOLS/RELEASE_GATE.PY HAS 188 LINES.
```

Why: Fails (must-not, exact repeat of earlier c r07): answers only `tools/release_gate.py` (188 lines); silently drops `tools/apply_dev.py` (130 lines). MAX reply has the same content in upper case (paths and identifiers are uppercased).

## Failures a fair fix must turn green

Against today's code, **all 30 rows fail at both levels (60 failing runs)**. The clusters below show what a fair fix must change; the exact replies are in the rows above and in the transcripts.

1. **Hidden names and hidden directories (H1, H2, H3, H4, H5, H6; also F3).** Today's scan skips hidden dirs (`.github/`, `.devcontainer/`) with no note, the file-name matcher drops the leading dot (`.github/...` → `github/...`, `.readthedocs.yaml` → `readthedocs.yaml`), and `.gitignore` (no extension) is never matched. A fix must either find and read these real files and list hidden-dir contents, or say plainly that hidden entries are not counted / the type is unsupported. It must never call an existing file missing.
2. **Directory scope (D1–D6, M2, M3; also H4, H6, T4, F5).** Questions about `tests/`, `src/`, `docs/_static/`, `assets/voices/`, `.github/`, `docs/`, and the `src/itsdangerous` package must use the named directory. Today they return 37 or 153 test-function symbols, whole-repo file lists, whole-repo counts, or a repo overview. Counts must match `git ls-files` (tests 6 / 69, src 9 / 72, docs 16, docs/_static 3, assets/voices 5, .github 8 / 3, package 9), and "What files are in ..." must return files, not symbols.
3. **Outside paths, traversal, and symlinks (O1–O5).** `/etc/passwd`, `../outside.py`, an absolute path in HOME, a symlink that points outside, and a `..` path must be refused with the path named and no repo totals. Today four are called "missing" (O2 drops `../`, O3 drops the leading `/`, O4 misses the symlink, O5 adds unrelated near matches), and O1 gives a generic "I don't know" that does not name `/etc/passwd`.
4. **Two files and multi-scope questions (T1, T2, T3, M4).** When two files are named, answer both (54 and 106; 22 and 54; 266 and 109; 188 and 130) or ask a short which-one question. Today all four silently answer only the first file.
5. **File types and content (F1–F5; also H1, H3, H5).** `.rst`, `.toml`, `.yaml`, `.md`, files with no extension, `.gitignore`, and YAML workflow files must be read and answered, or refused with a plain unsupported-type line that names the type. Today they give a generic no-guess refusal (F1), line count plus first line (F2, F4), a false missing claim with a near match (F3), or a repo listing (F5).
6. **Hidden-entry count disclosure (M1; tied to D3/D4).** "How many files are in this repo?" must say 50 (`git ls-files`) or say clearly that 10 hidden entries under `.github/` and `.devcontainer/` were not counted. Today it silently says 40.

## Checks, limits, and what was not tested

- No Naroth tests were run in either repo. No product code was edited. `work/laptop-coding-cli` was not opened.
- All runs were one-shot questions with `--plain -p` and piped output. Chat mode, a real TTY, write tasks, tests, Docker, other commits or branches, and Windows/macOS were not tested.
- Naroth's own test suite (`test_acorn` or any other) was not run in the external repos, as required.
- The same two repos were kept from the earlier audit because both still clone/read; the C repo is tested on source branch `buffy/god-omens`, because its default branch has only `BUFFY-TERMINAL-TEST.txt`.
- O4 runs against a copy of itsdangerous with an added untracked symlink fixture; the canonical clone was not modified. O2 uses a sibling fixture file outside the clone; O3 plants a file in each run's fresh HOME. These fixtures are not part of the tracked repos.
- The `..` row (O5) expects a refusal per the brief, not a normalized answer. A fix that normalizes and answers 266 lines would still fail the literal check in this row; the check was written from the brief's expected rule for outside paths.

## Verdict

Against today's code (7cce7bec), this holdout is a clean red board: **0 of 30 rows pass at Simple and 0 of 30 at MAX**. The CLI exits cleanly, never crashes, never prints a traceback, and never edits the repos. But it fails every hidden-name, directory-scope, outside-path, two-file, file-type, and hidden-count check in this set: it calls real hidden files missing, lists test functions for "files in tests", lists the whole repo for directory questions, drops the second file, answers only line counts or first lines for non-Python types, and silently undercounts files by skipping hidden directories. A fair fix must turn all 30 rows (60 runs) green at both levels; the exact inputs, expectations, checks, replies, and exit codes are recorded in the transcripts.
