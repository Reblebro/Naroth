# Round 102 check report

## Verdict: SHIP IT

Exact head `72f54eb6a19657f41bd6862046f455714171566c` (parent `a33dec39`) does what Round 102 claims. `repo_answers.py` is split into three parts with matching node counts (`repo_answers.py` 14,132, `repo_scan.py` 5,886, `repo_format.py` 5,520; `chat.py` untouched at 15,995). Every public name still imports from `repo_answers` with the same value or source. All 130 old definitions and constants keep identical ASTs, and all 61 moved names are re-exported as the same objects. Answers match `a33dec3` exactly on 90 fixture questions across all five levels, on five multi-turn CLI transcripts, and on 18 same-tree real-repo cases. All 37 Round 101 rechecks pass. The new Round 102 test fails on `a33dec3` with `AST node limit exceeded` and passes on this head. The loader goes from 606 to 607 tests. The gate passes 23/23 checks with exit 0. `project_structure` now accepts all three `repo_answers` modules, but it still does not accept the whole Naroth source tree: `native_planner.py`, `selfdev.py`, and `test_naroth_cli.py` still fail the node limit.

## Scope and exact heads

- Branch `work/laptop-coding-cli`, fetched and confirmed at `72f54eb6a19657f41bd6862046f455714171566c`.
- Parent `a33dec3927a8c30896c397029fea4cc7c12b9838`; parent before that `4cf5a84b25acb50e8d36b63e35a246d61ebba43c`.
- Worktrees: `/tmp/naroth-cli-head-r102-24405f95` (head), `/tmp/naroth-cli-old-r102-24405f95` (parent `a33dec3`). Both clean before and after.
- Own branch `work/accuracy-auditor` only. No edit to `work/laptop-coding-cli`, no push to main, no merge, no deploy, no secrets.

## 1. Gate on exact head

Command:

```
cd /tmp/naroth-cli-head-r102-24405f95/naroth-cli && \
PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py \
  --expect-commit 72f54eb6a19657f41bd6862046f455714171566c
```

Result: **OVERALL: PASS**, exit code 0, wrapper exit 0, **23 checks: 23 PASS, 0 FAIL**.

- `PASS full-cli-tests: 607 tests in 1003.013s; limit 1800s`
- Writer claim: 702.211s with 607 tests. Test count matches. **Suite time did not reproduce:** my run was **300.802s slower** (+42.8%). It passed the 1800s limit. The gap matches Round 101 (+295.509s on the same VM). I ran audit probes while the suite was running, which may add load.
- Wall time: **2767s** (start epoch 1798102060, end epoch 1798104827).
- `PASS real-repo-unchanged: HEAD 72f54eb6a19657f41bd6862046f455714171566c (target 72f54eb6...), status and diff unchanged`.

Every check:

| # | Result | Check | Detail |
|---|--------|-------|--------|
| 1 | PASS | full-cli-tests | 607 tests in 1003.013s; limit 1800s |
| 2 | PASS | self-test | NAROTH SELF-TEST PASSED |
| 3 | PASS | audit-55 | pass=0 fixed=55 error=0 |
| 4 | PASS | real-probe-36 | fixed=36 abstain=0 fail=0 |
| 5 | PASS | generalization-probe-30 | fixed=13 abstain=17 fail=0 |
| 6 | PASS | body-grammar-probe-3 | fixed=3 abstain=0 fail=0 |
| 7 | PASS | conditional-body-probe-3 | fixed=3 abstain=0 fail=0 |
| 8 | PASS | elif-chain-probe-3 | fixed=3 abstain=0 fail=0 |
| 9 | PASS | condition-boundary-probe-6 | fixed=3 abstain=3 fail=0 |
| 10 | PASS | for-loop-probe-4 | fixed=3 abstain=1 fail=0 |
| 11 | PASS | single-if-guard-probe-4 | fixed=3 abstain=1 fail=0 |
| 12 | PASS | while-loop-probe-4 | fixed=3 abstain=1 fail=0 |
| 13 | PASS | equality-neighbor-probe-5 | fixed=5 abstain=0 fail=0 |
| 14 | PASS | real-function-probe-4 | fixed=4 abstain=0 fail=0 |
| 15 | PASS | real-function-families-probe-11 | fixed=7 abstain=4 fail=0 |
| 16 | PASS | real-function-families-batch12-probe-8 | fixed=8 abstain=0 fail=0 |
| 17 | PASS | real-function-families-batch13-probe-6 | fixed=1 abstain=5 fail=0 |
| 18 | PASS | real-function-families-batch14-probe-5 | fixed=5 abstain=0 fail=0 |
| 19 | PASS | real-function-families-batch15-probe-6 | fixed=6 abstain=0 fail=0 |
| 20 | PASS | real-function-families-batch16-probe-6 | fixed=6 abstain=0 fail=0 |
| 21 | PASS | real-function-families-batch17-probe-6 | fixed=6 abstain=0 fail=0 |
| 22 | PASS | plain-ansi | plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True |
| 23 | PASS | real-repo-unchanged | HEAD 72f54eb6..., status and diff unchanged |

## 2. Node counts and changed files

Static hygiene: **25 checks: 24 PASS, 0 FAIL, 1 LIMIT**.

- Exactly **7 files** changed from `a33dec3` to `72f54eb6`: `collaboration/laptop-coding-cli.md` (M), `naroth/naroth_cli/repo_answers.py` (M), new `naroth/naroth_cli/repo_format.py` (A), new `naroth/naroth_cli/repo_scan.py` (A), new `naroth/tests/cli_phase2_round102_tests.py` (A), `naroth/tests/cli_phase2_round97_tests.py` (M), `naroth/tests/test_naroth_cli.py` (M).
- Head is one commit on top of `a33dec3`.
- Every changed and new file, against the 16,000-node limit:

| File | Status | Nodes old -> new | Bytes old -> new | Limit | Blob |
|---|---|---|---|---|---|
| `naroth/naroth_cli/repo_answers.py` | M | 25,430 -> **14,132** | 135,710 -> 83,393 | 16,000 (1,868 below) | `e98c8d02` |
| `naroth/naroth_cli/repo_scan.py` | A | - -> **5,886** | - -> 28,392 | 16,000 (10,114 below) | `66489ea7` |
| `naroth/naroth_cli/repo_format.py` | A | - -> **5,520** | - -> 26,081 | 16,000 (10,480 below) | `f6bd0716` |
| `naroth/tests/cli_phase2_round102_tests.py` | A | - -> **279** | - -> 1,624 | 16,000 | `7b33084a` |
| `naroth/tests/cli_phase2_round97_tests.py` | M | 1,684 -> 1,684 | 11,166 -> 11,166 | 16,000 | `653d2bab` |
| `naroth/tests/test_naroth_cli.py` | M | 165,543 -> 165,543 | 1,048,556 -> 1,048,556 | **over limit** (unchanged) | `8de801ab` |
| `collaboration/laptop-coding-cli.md` | M | not Python | 145,146 -> 145,959 | n/a | n/a |

- Untouched key files (byte-identical, same nodes): `chat.py` **15,995** (5 nodes below limit; blob `c86cac93`), `talk.py` 5,052, `native_planner.py` 58,067 (over limit), `symbol_graph.py` 7,675, `gap_discovery.py` 13,314, `selfdev.py` 16,749 (over limit).
- `gap_discovery.py` SHA-256 `5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5` on both heads.
- `test_naroth_cli.py` diff is only `EXPECTED_CLI_TEST_COUNT` 606 -> 607; byte size stays 1,048,556 (20 below 1 MiB).
- Round 97 test diff is only the 4 mixin lines (`R101Mixin` -> `R102Mixin`). All other **41** test files are byte-identical from `a33dec3`.
- Round 102 test file has exactly 1 test (`test_round102_project_structure_accepts_repo_answers_modules`), no skips, stdlib/local imports only (279 nodes).
- Round 102 doc paragraph has the claimed tokens and no hard-coded test count (0 occurrences of `607`, unchanged 0 occurrences of `606`).

## 3. Public names and re-exports

- **All 19 public names** from `a33dec3` are still on `repo_answers` with the same canonical value or source. All 140 shared non-dunder names match; there are no extra names on head.
- **All 130 top-level definitions and constants** from old `repo_answers.py` keep identical ASTs. They are split 69 in `repo_answers.py`, 37 in `repo_scan.py`, 24 in `repo_format.py`.
- `repo_answers.py` imports **37 names from `repo_scan` and 24 from `repo_format`** explicitly (no star import). All **61 re-exported names are the same objects** as in the new modules (`is` identity checked in a fresh process). 45 of them are functions/classes whose `__module__` moved (22 to `repo_scan`, 23 to `repo_format`).
- Runtime namespace: 143 names on `a33dec3`, 140 on head. The only missing names are three private loop leftovers: `_lang_ext`, `_lang_key`, `_lang_value` (old module-level `for` loop at old `repo_answers.py` lines 1641-1643; now the same loop at `repo_scan.py` lines 552-554). No `.py` file in the repo references them.
- Referenced names found by AST across all `.py` files: `answer_question`, `is_repo_question`, `normalize_question_text`, `_is_pronoun_call_site_question`. All exist on head and existed on `a33dec3`. No file uses `from naroth_cli.repo_answers import ...`.
- Failure/limit: with `naroth/naroth_cli` on `sys.path` as a flat directory, old `import repo_answers` worked (151 names) and new raises `ImportError: attempted relative import with no known parent package` because of the relative imports. Every repo caller and test uses package import (`from naroth_cli import repo_answers`), which works.

## 4. Behaviour parity and real repo probes

`round102_compare.json`: **7 checks: 7 PASS, 0 FAIL**.

- **Fixture API parity:** 90 `answer_question` cases across `Simple`, `Smart`, `Super`, `Ultra`, `MAX`, covering returns, definitions, ambiguity, callers, file/README/JSON/doctest topics, counts, unknown names, and test command. Old and new replies are **identical: 0 diffs**. Sample: `Repo check: ember in one.py at line 1 returns 1.`; `Repo check: the name label matches 2 symbols: Alpha.label in scopes.py at line 2; Beta.label in scopes.py at line 6. Which one do you mean?`
- **CLI transcript parity:** 5 multi-turn sequences (`/level` leak, `/repo` leak, pending choice, file topic, bare phrases) gave **identical flat transcripts old vs new: 0 diffs**.
- **Same real tree parity:** old code vs new code on the same Naroth tree for 9 real questions, on both the new tree and the old tree (18 cases). **0 diffs.** Probes on head include:
  - `What does route_chat return in talk.py?` -> `Repo check: route_chat in naroth/naroth_cli/talk.py at line 715 returns 'follow_up', 'test_run', 'repo_question', 'repo_question', 'change_request', +1 more.`
  - `Where is answer_question defined in repo_answers.py?` -> `Repo check: answer_question is defined in naroth/naroth_cli/repo_answers.py at line 1117: def answer_question(repo, text: str, level: str = "Smart", *, context=None) -> str: Doc: Answer a repository question from a fresh bounded scan of real files.`
  - `Where is scan_repo defined in repo_scan.py?` -> `Repo check: scan_repo is defined in naroth/naroth_cli/repo_scan.py at line 149: def scan_repo(repo) -> dict | None: Doc: Return a bounded read-only inventory of real repository files.`
  - `Who calls answer_question?` -> real direct call sites in `__main__.py`, `repo_answers.py` (`answer_question.rewritten`), `talk.py`, and tests.
  - `How many functions are in the repo?` -> `Repo check: 1760 top-level Python function(s) and 3699 function(s) counting methods.`
  - `How many python files are in the repo?` -> `Repo check: 337 Python file(s): ... +317 more.`
  - `How many lines are in repo_answers.py?` -> `Repo check: naroth/naroth_cli/repo_answers.py has 1843 lines.`
  - `What is the test command?` -> `Repo check: No .naroth.json test command is configured. 0 test file(s) in the repo.`
  - `What does this project do?` -> `Repo check: README.md has 63 lines; Naroth: **Naroth (formerly Seth) · native local intelligence and autonomous development research**. The repo has 513 file(s) in 21 director(y/ies).`
- **Real repo CLI probe:** a normal (non-worktree) copy of the head tree exits 0 and answers all six questions without a traceback. The CLI rejects a linked git worktree as `--repo` (`target repository must use a normal .git directory; linked worktrees are not supported`), so a normal copy was used.
- **Old tree vs new tree:** 7 of 9 questions differ, all explained by the split:
  1. `answer_question` definition line 2476 -> 1117.
  2. `scan_repo` is now defined in the new file `repo_scan.py` line 149 (old tree: missing file, near match `repo_answers.py`).
  3. `Who calls answer_question?`: the only change is the self-call line 2504 -> 1145 (answer length stays 10,351 chars).
  4. Function counts: top-level 1760 both; counting methods 3698 -> 3699 (+1 new test method in the new Round 102 test file).
  5. Python files 334 -> 337 (+3 new files).
  6. `repo_answers.py` line count 3202 -> 1843.
  7. Project file count 510 -> 513 (+3 new files).
  No other differences.

## 5. Router, planner, and `/level` rechecks (Round 101)

`round102_rechecks_r101.json`: **37 checks: 37 PASS, 0 FAIL, 0 LIMIT**. This re-ran the full Round 101 attack suite on exact head `72f54eb6`:

- Both Round 100 leaks, file topics (notes/README), doctest string-only use, bare call phrases, and fenced-text attacks pass.
- `/level Simple -> MAX -> Simple`, `/level MAX -> Simple -> MAX`, `/repo <same path>` twice, `/repo P -> P3 -> P`, `/repo` away/back, and same-name newer answers all resolve correctly.
- Stale pending choices are ignored for pronoun questions after `/level` and `/repo`; `/level` keeps pending choices for normal choice replies (all 4 level combinations).
- `talk.py`, `chat.py`, and `native_planner.py` are byte-identical to `a33dec3`, and the full gate suite (607 tests) passes.

## 6. New Round 102 test and loader

- **New head:** test PASS (`RESULT 1 0 0 True`, 1.31s wall).
- **Old head `a33dec3`:** test FAIL (`RESULT 1 1 0 False`, 1.18s wall) with `AssertionError: 'unsupported' != 'ok' ... repo_answers.py: AST node limit exceeded`. The new test file was copied into a temporary old checkout; no worktree was changed.
- **Loader:** 607 tests on head, 606 on `a33dec3`; exactly 1 added ID (`tests.test_naroth_cli.NarothCliTests.test_round102_project_structure_accepts_repo_answers_modules`), 0 removed.
- **MRO:** `... -> R95Mixin -> R97Mixin -> R102Mixin -> R101Mixin -> R100Mixin -> R99Mixin -> ...`.
- New test file has 1 test, 279 nodes, no skips, local/stdlib imports.

## 7. What `project_structure` accepts

- **The three `repo_answers` modules pass:** `project_structure.report` on `repo_answers.py`, `repo_scan.py`, `repo_format.py` returns `status=ok` for all 3, `parsed=3`, definitions 103, imports 97, call sites 1,716. On `a33dec3`, `repo_answers.py` alone returned `unsupported: AST node limit exceeded`.
- **The whole Naroth source tree is still not accepted.** Of **337 `.py` files** in the repo, **334 are `ok`** and **3 fail** `unsupported: AST node limit exceeded` (all unchanged from `a33dec3`):
  - `naroth/naroth_cli/native_planner.py`: 58,067 nodes, 303,442 B (also over the 256 KiB read limit).
  - `naroth/naroth_cli/selfdev.py`: 16,749 nodes, 99,926 B.
  - `naroth/tests/test_naroth_cli.py`: 165,543 nodes, 1,048,556 B (also over the 256 KiB read limit).
- `project_structure.report` on the 26 selectable `naroth_cli` files (<=256 KiB) parses 25/26; `selfdev.py` is rejected. Including `native_planner.py` raises `ValueError: source must be a regular file, at most 256 KiB`.
- `report` limits are `MAX_FILES=40`, unique basenames, 256 KiB per file, 16,000 nodes. The whole repo has 337 `.py` files and 1 duplicate basename, so it cannot be selected in one call.

## Remaining limits

- The writer's exact suite time did not reproduce: **1003.013s vs claimed 702.211s (+300.802s)**, still well below the 1800s limit. Wall time was 2767s. The gap matches Round 101 (+295.509s); audit probes ran during the suite.
- `chat.py` still has only **5 AST nodes** of margin below 16,000; it was untouched in this round.
- `repo_answers.py` is fixed (1,868 nodes below limit), but `native_planner.py` (58,067), `selfdev.py` (16,749), and `test_naroth_cli.py` (165,543) still fail the node limit, and two also fail the 256 KiB read limit. The whole tree is not readable by `project_structure`.
- Flat non-package `import repo_answers` now fails because of relative imports; all repo callers/tests use package import. Three unused private loop variables (`_lang_ext`, `_lang_key`, `_lang_value`) are no longer attributes of `repo_answers` (they remain in `repo_scan`).
- `repo_answers.py` has a stray bare string literal after the imports (lines 41-46) that repeats the old module docstring, and compact spacing between some definitions. It has no runtime effect and `project_structure` accepts the file.
- Direct `repo_answers.answer_question` library calls with a hand-built stale context still use the older level/repo string match; the epoch filter is in `talk.route_chat` (Round 101 limit, unchanged).
- No verified Docker test receipt; the gate suite is an in-band run, and self-development results remain `passed_unverified`. No full clean-repo self-development run was done.
- TUI output was checked as rendered text only, no visual review; POSIX only, Windows paths not tested.
- Synthetic fixtures plus the real Naroth repo tree were used; no external network or secret values were used.

## Evidence

- `gate_r102.log`, `gate_r102.json`, `round102_gate_summary.py` - exact-head gate run (23/23 PASS, exit 0, 607 tests in 1003.013s, wall 2767s).
- `round102_hygiene.py`, `round102_hygiene.json` - changed files, node counts, hashes, AST preservation, re-exports, references, doc checks (24 PASS, 1 LIMIT).
- `round102_new_tests.py`, `round102_new_tests.json` - Round 102 test on `a33dec3` (FAIL node limit) and head (PASS), loader 606 -> 607, MRO.
- `round102_compare.py`, `round102_compare.json` - fixture API parity (90 cases), CLI transcript parity (5 sequences), same-tree real-repo parity (18 cases), old/new tree differences, real CLI probe (7/7 PASS).
- `round102_rechecks_r101.py`, `round102_rechecks_r101.json` - full Round 101 attack suite re-run on head (37/37 PASS).

## Need from you

Nothing blocking for this round. Ship it. Separately, the standing limits above remain for later work: `project_structure` still rejects `native_planner.py`, `selfdev.py`, and `test_naroth_cli.py`; `chat.py` has a 5-node margin; the suite time is about 300s slower here than claimed; and there is no verified Docker receipt.
