# Round 96 independent check

Checked head: `5a0784cd844321ac2d0064843155ae84214dd4dc` (parent `7038ea86b7dbe0a2b9b079972e92f4e86dcacd96`).
Checked on branch `work/accuracy-auditor` in a clean detached R96 worktree at `/tmp/naroth-cli-head-r96-24405f95`.
No edit was made to `work/laptop-coding-cli`. No push, merge, or deploy was done.
`gap_discovery.py` SHA-256 is `5dbd61f21bb1f0ba38d43f883625210a53599e5d0073702a424167a5ddd9d9c5` (unchanged).
Changed files in the R96 diff: 6 (`collaboration/laptop-coding-cli.md`, `selfdev.py`, `symbol_graph.py`, `cli_phase2_round95_tests.py`, `cli_phase2_round96_tests.py` new, `test_naroth_cli.py`).

## Verdict

**SHIP IT**

No blocking defect found. All four Round 95 defects are fixed and pinned by tests. Three non-blocking limits are recorded in section 7. The self-development result is `passed_unverified`, not a verified receipt.

## 1. Own gate

Command:

```text
cd /tmp/naroth-cli-head-r96-24405f95/naroth-cli && PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py --expect-commit 5a0784cd844321ac2d0064843155ae84214dd4dc
```

Result: **23/23 PASS, `OVERALL: PASS`, exit 0, wrapper exit 0**.

```text
PASS full-cli-tests: 571 tests in 890.881s; limit 1800s
OVERALL: PASS
exit code: 0
```

- Printed suite time: **890.881 s**, 571 tests (limit 1800 s). My Round 95 run printed 566 tests in 812.868 s, so the R96 suite is +5 tests and +78.013 s.
- Real wall time: **2342 s** (start epoch 1798059143, end epoch 1798061485). My gate ran with no attack or probe scripts in parallel.
- `test_naroth_cli.py` size is 1,048,556 B; cap 1,048,576 B; margin **20 B**.
- Evidence: `gate_r96.json`, `gate_r96.log`, `round96_gate_summary.py`.

## 2. Defect 1 fixed: call-count gate closes on any counted passing caller

Command: `PYTHONDONTWRITEBYTECODE=1 python3 -B round96_attacks.py` (30 checks: **28 PASS, 0 FAIL, 2 LIMIT**). Evidence: `round96_attacks.json`.

Re-ran the R95 defect 1 case: full repo copy with 18 `test_*.py` files (17 repo files plus added `test_round95_theme_fg.py`), full `test_naroth_cli.py`, theme regression planted, clip pre-fixed to select `theme-fg-operator-regression`, and two `theme._fg` callers (fixture method plus added real test).

- **Graph:** cold default build 1101 parse calls (18 test files + 1083 embedded strings) in 3.405 s; warm 0 parses in 0.0038 s; `who_calls('theme', '_fg')` equals fresh probe callers: `tests.test_naroth_cli.NarothCliTests.test_self_check_known_gap_and_self_develop_real_copy_loop` and `tests.test_round95_theme_fg.Round95ThemeTests.test_fg_combines_prefix`.
- **Direct gate, both callers: PASS.** `_call_count_gate` returns still_open=`False` in **2.448 s**. Detail: `_fg is called by tests.test_round95_theme_fg.Round95ThemeTests.test_fg_combines_prefix and the test passes with 2 counted calls; tests.test_naroth_cli.NarothCliTests.test_self_check_known_gap_and_self_develop_real_copy_loop ignored: did not pass: FAIL: test_self_check_known_gap_and_self_develop_real_copy_loop (...)`. Real caller only: still_open=`False` in 0.590 s. Fixture caller alone fails at `test_naroth_cli.py:19130` (`AssertionError: 'repo-clip-nonpositive-limit' not found in []`, 0.798 s).
- **Full `self_develop` on a fresh 18-file copy: PASS.** **15.103 s**; status **`passed_unverified`**; gap `theme-fg-operator-regression`; strategy `example-repair`; `real_pass=True`, `gap_closed=True`, `applied=True`; changed `naroth/naroth_cli/theme.py`; callers = `[fixture, real]`; `call_count_detail` is 407 characters and names the real caller with `2 counted calls` and the fixture caller as `ignored` / `did not pass`; `error` is `Tests reported success, but this run is not verified.`; report planner callers are both; `step_cap=4`, `steps=1`, `attempts=1`; plan row and rendered report include both callers and `step cap=4`. This result remains an unverified pass, not a verified receipt.
- **Honesty cases: PASS.**
  - Failing caller + passing caller with 0 counted calls: still_open=`True` in both orders `[failure, no_call]` and `[no_call, failure]`; detail names both callers as ignored with reasons `did not pass` and `saw no call`, and contains no `passes with`.
  - Failing caller + passing caller with 1 counted call: still_open=`False`; detail names the real caller with `1 counted call` and the failing caller as ignored `did not pass`. Same for `[no_call, real]` and `[failure, no_call, real]`.
  - Erroring caller, caller that fails only under the wrapper, empty caller list, and one failing caller all keep the gap open with a named reason.
  - Unloadable caller id keeps the gap open when alone and is named ignored when a real counted caller also exists.
- **Clip is 600 characters: PASS.** One `call_count_detail, 600` in the result (`selfdev.py:1902`) and one `_clean_text(data.get('call_count_detail'), 600)` in `format_self_develop` (`selfdev.py:2267`); `_clean_text("A"*800, 600)` is 600 chars ending in `...`; full-tree stored detail is 407 chars.
- Code: `selfdev.py:1601-1666`.

## 3. Defects 2 and 3 fixed: prune root is the resolved tests scan directory

- **Nested tree live entry: PASS.** Inner cold cache `['test_inner.py']`; outer build leaves cache `['test_inner.py', 'test_outer.py']`; inner live key present after outer build=`True`; inner warm build parses 0 files.
- **Symlinked tests directory: PASS.** Cold key is the resolved external `.../test_linked.py`; after deleting the file through the symlink, live files `[]`, build calls `[]`, cache keys `[]`, pairs `[]`, edges `[]`.
- **Prune regression numbers: PASS.** Delete both base files -> 2 entries to 0, sibling tree entry stays; 20 renames -> entries `[1]*20`, final `test_r020.py`; 300 files: cold 300 parses in 0.156 s, warm 0 parses in 0.017 s, cache 300, delete one -> 299 and 0 parses; 2000 files: cold 2000 parses in 1.138 s, warm 0 parses in 0.114 s, cache 2000, delete one -> 1999 and 0 parses; sibling trees with the same file name both stay live; a symlinked leaf test file is ignored.
- Code: `symbol_graph.py:243-254`.

## 4. Defect 4 fixed: docstring names all four caller kinds

- Docstring `symbol_graph.py:26-33` names nested `def`, `lambda`, reference-only, and embedded-string-only callers; says `who_calls` returns `[]`, calls it a false negative, and says tests pin it.
- Non-strict-only pair fixture: fresh probe call sites are the four callers `test_lambda`, `test_nested`, `test_ref`, `test_string`; `called_functions` pairs `[]`; build pairs `[]`; `who_calls('alpha', 'two') == []`; cold parse calls `['test_a.py', '<embedded>']`; warm build 0 parses; warm `who_calls` still `[]`.
- B5 strict pair still returns all five caller kinds cold and warm, with warm 0 parses and graph edges equal to fresh probe edges.

## 5. New tests, loader, old bodies

- New file `naroth/tests/cli_phase2_round96_tests.py`: `R96Mixin` at line 58, helper `_r96_full_theme_copy` at line 59, exactly five `test_round96_*` methods at lines 109, 140, 189, 234, 269; no skips. Evidence: `round96_new_tests.py`, `round96_new_tests.json`.
- `R95Mixin` now inherits `R96Mixin` (`cli_phase2_round95_tests.py:12` import, `:68` class base). Round 95 test bodies are unchanged (AST function dumps: missing `[]`, added `[]`, altered `[]`; diff added 2 lines, removed 1 line). Round 94, 93, and 92 test files are byte-identical.
- `test_naroth_cli.py`: size 1,048,556 B under 1,048,576 B cap; 526 functions unchanged; only `EXPECTED_CLI_TEST_COUNT` changed 566 -> 571 (`test_naroth_cli.py:43`; one added and one removed line).
- Loader: new count 571 and expected 571; old count 566 and expected 566; exactly 5 added `test_round96_*` IDs; none removed; `R96Mixin` in MRO; bases `R95Mixin -> R96Mixin`, `R94Mixin -> R95Mixin`, `R93Mixin -> R94Mixin`, `R92Mixin -> R93Mixin`.
- Hygiene: changed product modules use only stdlib/local imports; added product lines have no network/Ollama/secret tokens; R96 worktree stayed clean; `gap_discovery.py` SHA-256 unchanged.

## 6. New Round 96 tests on both heads

5/5 PASS on `5a0784cd`; 0/5 PASS on old `7038ea86` (all five fail):

| Test | New | Old | Old failure |
| --- | --- | --- | --- |
| `test_round96_self_develop_ignores_failing_caller_and_closes_with_passing_caller` | PASS 10.61 s | FAIL 9.53 s | line 121: `'gap_remains' != 'passed_unverified'` |
| `test_round96_call_count_gate_needs_a_passing_caller_with_counted_call` | PASS 2.30 s | FAIL 1.25 s | line 175: `tests.test_no_call.T.test_no_call` not found in old detail (old reports only the first failed caller) |
| `test_round96_symbol_graph_prunes_against_resolved_tests_scan_root` | PASS 1.03 s | FAIL 1.06 s | line 223: `AssertionError: 0 != 1` inner cache entries |
| `test_round96_symbol_graph_symlinked_tests_prune_drops_external_key` | PASS 1.06 s | FAIL 1.18 s | external key list remained instead of `[]` |
| `test_round96_symbol_graph_known_limit_names_four_caller_kinds` | PASS 1.05 s | FAIL 1.01 s | old docstring lacks `reference-only` and `embedded-string-only` |

Both worktrees stayed clean after the runs.

## 7. Known limits

- **No full clean-repo `self_develop` with the whole 571-test command.** The full-tree run used 18 test files, a targeted test command, and clip pre-fixed to select the theme gap. Untouched clean HEAD still has `repo.clip` as the first gap with empty callers.
- **Prune limit: nested tree under the outer `tests` directory.** If a nested tree is at `outer/tests/inner/naroth/tests/test_inner.py`, the outer scan's prune root `(outer/tests).resolve()` still contains it, so the inner live key is dropped (key present=`False`; inner warm build reparses `test_inner.py`; cache after outer `['test_outer.py']`). Normal nested layout (`outer/naroth`) passes. `symbol_graph.py:243-254`. If wanted later: document that a nested tree must not sit under the outer `tests` directory, or track nested scan roots.
- **Prune limit: retargeted tests symlink.** Retargeting `base/tests` from external dir A to external dir B leaves A's key (`test_a.py`) beside B's new key (`test_b.py`): cache 2 vs 1 live file. Delete through a symlink does not leak. `symbol_graph.py:243-254`. If wanted later: remember the previous resolved tests root per base and prune it too.
- **Detail limit: callers after the first counted pass are not run or named.** `_call_count_gate` returns at `selfdev.py:1663` on the first counted pass. `[real, failure]` closes (open=`False`) with detail naming only the real caller (`later failing caller named=False`). In the required full-tree case the failing fixture caller sorts first and is named ignored; the claimed honesty cases pass. If exact wording is required, keep scanning to name later ignored callers or say "callers tried before a counted pass".
- The full-tree fixture failure depends on clip being pre-fixed; on untouched clean HEAD the first gap has no callers.
- Prune edge cases and 300/2,000-file trees are synthetic POSIX fixtures; no Windows tests.
- No interactive TUI session; callers are checked in `format_self_develop` and `render_task_report` output.
- I ran my gate with no parallel probes; I cannot prove the writer's environment had no parallel probes.
- Network/secret check is static imports and added-line tokens, not a socket-blocked end-to-end run.
- Self-development output is `passed_unverified`; no verified receipt is claimed.

## 8. Regression set at R96

- Round 96 attacks: **28 PASS, 0 FAIL, 2 LIMIT** (`round96_attacks.json`).
- Cap regression C0-C5: **6/6 PASS** (`round96_cap_regression.json`); C0 confirms `native_planner.py` is unchanged from parent `7038ea86`.
- Round 89 probes: **34/34 PASS** (`round96_probes_r89.json`).
- Round 89/90/91 probes: **23/23 PASS** (`round96_probes_r91.json`).
- Round 91 call-count attacks: **30/30 PASS** (`round96_count_attack.json`), no false close.

## 9. What I need from you

Nothing. If you want the prune edge limits or later-caller naming closed, send another commit; otherwise this ships.

## Evidence files

- Gate: `gate_r96.json`, `gate_r96.log`, `round96_gate_summary.py`
- R96 attacks and honesty/limit probes: `round96_attacks.py`, `round96_attacks.json`
- New tests on old/new heads: `round96_new_tests.py`, `round96_new_tests.json`
- Cap regression C0-C5: `round96_cap_regression.py`, `round96_cap_regression.json`
- Round 89 probes: `round96_probes_r89.py`, `round96_probes_r89.json`
- Round 89/90/91 probes: `round96_probes_r91.py`, `round96_probes_r91.json`
- Call-count attacks: `round96_count_attack.py`, `round96_count_attack.json`
