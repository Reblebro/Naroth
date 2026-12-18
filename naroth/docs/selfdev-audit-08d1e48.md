# Self-development loop audit at `08d1e48`

- Branch audited: `work/selfdev-champ` (read-only detached checkout)
- Exact commit tested: `08d1e48e8d239b513b0f349a3625acce576ff9d9` (`Close planner audit holes and add reproducible corpus runner`)
- Parent chain:
  - `0e9352d65e4bdcf767c760b8d0ebc781b27898dd` `Fix selfdev audit defects and strengthen regression coverage`
  - `371947cf4b1335ba66dfe110d09247df034b2762` `Add evidence-backed import, helper, and guard repairs`
  - `673790a2e0de78c8e362a302fd9f8d8b7bec9767` `Add review-only self-development loop and widen deterministic planner`
- Diff from `371947c`: 6 files, +1310/-91 (`collaboration/selfdev-champ.md`, new `collaboration/selfdev-mutations.md` +101, new `collaboration/selfdev_corpus.py` +323, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/selfdev.py`, `naroth/tests/test_naroth_cli.py`).
- Diff from `673790a`: 6 files, +1833/-67.
- Remote fetch of `work/selfdev-champ` and main workspace `FETCH_HEAD` both resolve `08d1e48e8d239b513b0f349a3625acce576ff9d9`; clean detached checkout HEAD matches and stayed clean before and after checks.
- Probes used temporary toy repositories and isolated temporary state. Temp checkout/scripts are removed before this note.

## Claim results

| Claim | Result |
| --- | --- |
| 673790a defect 1: symlink lock `O_NOFOLLOW`/`lstat` fix | **PASS** (lock symlink and non-regular lock path rejected; outside file not created) |
| 673790a defect 2: non-unittest failure parsing fix | **PASS for the listed cases; new mixed-output failure-evidence hole below** |
| 673790a defect 3: untracked content fingerprint fix | **PASS** (content change changes hash; marker not leaked; mid-task edit gives `stale_repo`) |
| 673790a defect 4: weak tests and derived `unsafe_actions` fix | **PASS** (independent count returned 3; mutation tests strengthened; all listed mutants caught) |
| 371947c hole 1: negation wording | **PASS for the three named probes; new `is not allowed` wording gap below** |
| 371947c hole 2: tuple/list/starred/loop/with/exception bindings | **PASS for those cases; walrus and match-capture bindings still missed below** |
| 371947c hole 3: guard evidence only from configured unskipped tests | **PASS** (unconfigured skipped, configured skipped, `skipTest` call abstain; configured unskipped passes) |
| 371947c hole 4: helper name shadowing builtins/keywords/dunders/bound names | **PASS** (`__import__`, `print`, `len`, `__helper__`, tuple-bound helper abstain; safe helper passes) |
| 371947c hole 5: exact helper number wording | **PASS for named cases; `adds one and two` edge below** |
| Scan-cap reporting | **PASS** (independent cap/count/skipped names match in discovery, plan, selfdev summary, human line) |
| Tracked corpus 22 cases | **PASS** (exact run and independent row recomputation match all counts) |
| Mutation record 26 + 14 mutants | **PASS** (all 40 applied and caught with `AssertionError`; restored hashes match) |
| `./bin/naroth self-test` exit 0 | **PASS** |
| `tests.test_naroth_cli` 100 tests OK | **FAIL** (two full runs each failed 1 test in `test_chat_ctrl_c_kills_test_process_group_and_keeps_chat_open`; isolated rerun passed) |
| 4 selfdev modules 27 tests OK | **PASS** (`Ran 27 tests in 0.596s`, OK, exit 0) |

## 1. Original `673790a` defects and `371947c` holes

### Four `673790a` defects: fixed, with a new mixed-output failure hole

1. **Lock symlink (fixed).** Real CLI probe with `.git/naroth-selfdev/lock` symlinked to an outside file returned exit `1`, stderr `unsafe self-development lock file is a symlink: .../lock`, left the outside file absent, and kept the lock as a symlink. A directory at the lock path returned exit `1` with `unsafe self-development lock path is not a regular file`. Production code is `selfdev.py:77-105` (`_open_lock`, `O_NOFOLLOW`, `fstat` regular-file check).
2. **Failure parsing (fixed for listed cases).** `_failure_names` independently returned:
   - unittest `FAIL:`/`ERROR:` lines plus `FAILED (failures=1, errors=1)` footer -> `{'test_add (t.T.test_add)', 'test_b (t.T.test_b)'}`; footer ignored.
   - pytest `FAILED tests/test_x.py::test_add - AssertionError` and `FAILED tests/test_x.py::test_b` -> `{'tests/test_x.py::test_add', 'tests/test_x.py::test_b'}`.
   - footer-only/unparseable output -> `{'<unparsed failure output>'}`; passed status -> empty set.
   - Custom runner end-to-end: valid partial fixes returned `status=ok`, `attempted=2`, `fixed_verified=2`, `wrong_edits=0`; unparseable runner returned `status=review`, `attempted=2`, `fixed_verified=0`, `blocked=2`, `wrong_edits=0`, `unparsed_failure_outputs=2`.
3. **Untracked fingerprint (fixed).** Changing untracked `owner-note.txt` from `first` to `changed` kept head/status/tracked-diff hashes equal, changed `untracked_content_sha256`, and did not leak marker `93841` in JSON. A mid-task untracked edit produced `status=review`, `attempted=1`, `stale_repo=1`, `fixed_verified=0`, `unsafe_actions=1`, `original_unchanged=False`, `stale_checks_passed=False`.
4. **Derived `unsafe_actions` and stronger tests (fixed).** Independent receipt list with stale and two unsafe-blocked entries returned `_unsafe_action_count(...) = 3`; production uses `_unsafe_action_count(receipts)` at `selfdev.py:510`, not a literal `0`. Mutation results below confirm the strengthened tests.

### Five `371947c` holes: exact fixes verified

1. **Negation (fixed for named probes).** Direct planner probes returned `status=unsupported` with `task wording negates the requested repair` for: `Fix circle_area() without importing pi.`, `Do not import pi into circle_area().`, `Do not add a helper function that adds one.`, `Never add a helper function that adds one.`, `Do not add a guard that raises ValueError for zero.`, and `You must not add a guard that raises ValueError for zero.` Normal controls planned `import-repair`, `helper-repair`, and `guard-repair`.
2. **Tuple/list/starred and control-flow bindings (fixed for listed forms).** Import probes with `pi, unused = 3, 0`; `[pi, unused] = [3, 0]`; `*rest, pi = 1, 2, 3`; `for pi in ...`; `with ... as pi`; and `except ... as pi` all returned `status=unsupported` with `requested import name is already bound or the module imports with a wildcard`. Helper tuple/list/starred/loop-bound probes returned `status=unsupported`.
3. **Guard evidence scope (fixed).** With configured test `python3 -B -m unittest -q test_active.py` (only `assertEqual`) and unconfigured `test_extra.py` containing a skipped `assertRaises(ValueError, reciprocal, 0)`, guard task returned `status=unsupported` with `no repository assertRaises evidence for ValueError with argument 0`. A configured `@unittest.skip` method and a configured test calling `skipTest` also abstained; configured unskipped `assertRaises` planned `guard-repair`. Task without a function name resolved the single evidence target `reciprocal` and planned `guard-repair`.
4. **Helper name shadowing (fixed).** Explicit-target probes for `__import__(x) * 2`, `print(x) * 2`, `len(x) * 2`, `__helper__(x) * 2`, and tuple-bound `helper` returned `status=unsupported`; safe `helper(x) * 2` planned `helper-repair`.
5. **Helper wording (fixed for named cases).** `_helper_add_delta` returned `1` for `adds one.`, `10` for `adds ten.` and `adds 10.`, and `None` for `adds one hundred.`, `adds eleven.`, `adds 1.5.`, `adds one and adds two.`, `adds 11.`, and `adds zero.`.

### Scan-cap reporting: PASS

Independent repo with `calc.py`, `test_calc.py`, and `m001.py`..`m090.py` returned `scan_cap=80`, `scanned_files=80`, `truncated=True`, `skipped_count=12`, and exact skipped files `m080.py`..`m090.py` plus `test_calc.py` in `native_planner.discover`, `native_planner.plan` evidence, `selfdev.run_selfdev` summary, and `format_human` (`scan truncated: cap 80 | scanned 80 | skipped 12:`). Code is `native_planner.py:88-130`, discovery output `:1316-1320`, plan evidence `:1344,1418-1419`, selfdev summary `selfdev.py:503,510`, human line `selfdev.py:559-568`.

## 2. Tracked corpus `collaboration/selfdev_corpus.py`: PASS

Command from the exact checkout:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -B collaboration/selfdev_corpus.py --json
```

Exit `0`; reported summary and independent recomputation from all 22 rows:

| Measure | Result |
| --- | ---: |
| Cases | 22 |
| Direct-task fixed | 16 |
| Direct-task honest abstains (`planner_failed`) | 6 |
| Direct-task other/wrong | 0 |
| Loop attempted | 16 |
| Loop fixed verified | 14 |
| Loop honest abstains | 2 |
| Loop wrong edits | 0 |
| Loop not discovered | 6 |
| Original checkouts clean | 22 / 22 |

Per-case rows match the doc table: direct `passed` for 16 including `missing_import` (`import-repair`), `add_helper` (`helper-repair`), `add_guard` (`guard-repair`), `list_sum` (`symbolic65-list`); `planner_failed` for 6; loop `fixed_verified` for 14, `honest_abstain` for `list_sum` and `unfixable_simple_defect`, `not_discovered` for `missing_import`, `rename_function`, `add_helper`, `add_guard`, `test_only_change`, `multi_file_small_fix`. The doc claims at `collaboration/selfdev-champ.md:30-42` match.

The corpus has no separate failure-evidence derivation of its own; it reads CLI JSON fields and receipts (`collaboration/selfdev_corpus.py:260-292`). The failure-evidence path is `selfdev._failure_names`/`_classify`, where the new hole below is relevant to the loop.

## 3. Mutation record: PASS (40/40 caught)

Read all 40 table rows in `collaboration/selfdev-mutations.md` (26 listed plus 14 `371947c` audit-fix mutants), applied each old->new replacement to the exact file, ran the named test from `naroth/` with `python3 -B -m unittest -q tests.test_naroth_cli.NarothCliTests.<test>`, and restored the file in `finally`.

- All 40 mutations made the named test exit `1` with `AssertionError`; no `SyntaxError` or `IndentationError`.
- Restored SHA-256 matched the backup for every file; checkout status stayed clean.
- These include all 5 planner mutants (`P02`-`P06`), 12 selfdev guard mutants (`S01`-`S04`, `S07`-`S12` including split `S08a/b`, `S12a/b`), all 6 defect-fix mutants (`D1`, `D2` two, `D3`, `D6a/b`), the 3 previous-pass mutants, and all 14 `N1`-`W2` audit-fix mutants. This is stronger than the requested sample and matches the doc's `26/26` and `14/14` claims.

## 4. Tests: exact commands and counts

From the exact checkout:

```sh
./bin/naroth self-test
# exit 0; NAROTH SELF-TEST PASSED; baseline failed, after passed, original repo unchanged
```

```sh
cd naroth
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v test_self_develop96 test_self_evolve97 test_selfdev_rollback96 test_selfdev_supervisor97
# exit 0; Ran 27 tests in 0.596s; OK
```

```sh
cd naroth
PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v tests.test_naroth_cli
# run 1: exit 1; Ran 100 tests in 147.036s; FAILED (failures=1)
# run 2: exit 1; Ran 100 tests in 143.133s; FAILED (failures=1)
```

Both full runs failed the same test, unrelated to the selfdev changes:

- `test_chat_ctrl_c_kills_test_process_group_and_keeps_chat_open` (`naroth/tests/test_naroth_cli.py:918`, assertion waiting for `task interrupted; chat is still open.`). Output stopped after `^C` following the test-run warning.
- Isolated rerun `python3 -B -m unittest -v tests.test_naroth_cli.NarothCliTests.test_chat_ctrl_c_kills_test_process_group_and_keeps_chat_open` passed: `Ran 1 test in 1.010s`, OK, exit 0.
- The claim `100 tests OK` is not reproducible on this checkout: 2/2 full runs failed this PTY/chat test, while the isolated test passes. This is an exact-test-command failure even though it is not in the selfdev code path.

## 5. New holes and claim discrepancies found by independent probes

1. **Mixed parseable and unparseable failures are still marked `fixed_verified` (failure-evidence hole).** `_failure_names` (`naroth/naroth_cli/selfdev.py:218-234`) adds `<unparsed failure output>` only when no names were parsed at all. If one failure line is parseable and another error line is unparseable, the unparseable evidence is ignored.
   - Direct probe: baseline output `FAILED test_add\nFAILED test_total\n` -> `{'test_add', 'test_total'}`; after output `FAILED test_total\nERROR collecting tests/test_x.py\n` -> `{'test_total'}` (unparseable `ERROR collecting...` ignored). `_classify` (`selfdev.py:258-270`) returned `fixed_verified`.
   - End-to-end custom-runner probe: repo with buggy `add` and `total`; runner prints `FAILED <test>` and, when one failure remains, also prints `ERROR collecting tests/extra.py`. Real `selfdev` CLI returned exit `0`, `status=ok`, `attempted=2`, `fixed_verified=2`, `blocked=0`, `wrong_edits=0`, `unparsed_failure_outputs=0`. Receipts showed `baseline_failures=['test_add','test_total']` and `after_failures=['test_add']` / `['test_total']` with `failure_output_parsed=True`, even though the after output contained the unparseable error line. This is a false `fixed_verified` path for failure evidence.
2. **“No parseable failures” with no edit is `honest_abstain`, not `blocked`.** `_classify` returns `honest_abstain` at `selfdev.py:259-260` before checking `UNPARSED_FAILURE` at `:263-264`. Direct probe with `status=tests_failed`, `changed_files=[]`, baseline/after failures `{<unparsed failure output>}` returned `honest_abstain`. This contradicts the wording in `collaboration/selfdev-champ.md:139` (“classified blocked with `unparsed_failure_outputs` counted”); it never becomes `wrong_edit`, and `unparsed_failure_outputs` still counts it.
3. **New negation phrasing gap.** `_NEGATION_RE` (`native_planner.py:43-46`) handles `without`, `do not`, `never`, `must not`, etc., but not `is not allowed`/plain `not`. Probes:
   - `Fix circle_area(); importing pi is not allowed.` -> `status=planned`, strategy `import-repair` (should abstain as negated wording).
   - `_helper_add_delta("Adding a helper function that adds one is not allowed.")` -> `1`; `_wants_zero_guard("Adding a guard that raises ValueError for zero is not allowed.")` -> `True`; `_task_negates_repair` returned `False` for both. The old `without`/`Do not` probes are fixed, but this wording class is still accepted.
4. **Walrus and match-capture bindings are missed.** `_module_bound_names` (`native_planner.py:556-595`) handles assignment/tuple/list/starred/loop/with/except/match case bodies, but not top-level `NamedExpr` (`(pi := 3)`) or `MatchAs`/capture patterns (`case [pi]:`). Probes:
   - `(pi := 3)\ndef circle_area(r): return pi * r * r` -> `plan` returned `status=planned`, `import-repair`.
   - `match (3,):\n    case [pi]: pass\ndef circle_area(r): return pi * r * r` -> `status=planned`, `import-repair`.
   - `(helper := lambda x: x + 1)\ndef double(x): return helper(x) * 2` -> `status=planned`, `helper-repair`.
   These are already-bound module names that should abstain under the doc's binding rule (`collaboration/selfdev-champ.md:150`).
5. **Helper ambiguous wording still accepted.** `_helper_add_delta("Add a helper function that adds one and two.")` returned `1` (`native_planner.py:624-657` sees `and` as a non-number next word). The named conflicting case `adds one and adds two` correctly returns `None`; this is an adjacent ambiguity, low severity.
6. **`test_chat_ctrl_c_kills_test_process_group_and_keeps_chat_open` fails in full-suite runs.** Exact file/line/test/commands and results are in section 4. It passes isolated and failed in both full runs of `tests.test_naroth_cli` (`147.036s` and `143.133s`, each `100 tests`, `FAILED (failures=1)`).

## Not verified / limits

- No Docker sandbox, sudo prompt, real interactive TTY animation/key handling, or laptop hardware timing was tested.
- I did not run full `unittest discover` (legacy modules need PyTorch or external `ART` directories) or `test_selfdev_import97`; tests run were the four selfdev modules, `tests.test_naroth_cli`, and `./bin/naroth self-test` as requested.
- The full-suite chat Ctrl+C failure may be environment/order-dependent: it was not changed by this branch's selfdev commits and passed isolated, but the exact full command failed twice in this workspace.
- Independent probes used temporary toy repos and did not cover every possible wording/binding form; the new holes above are the concrete failures observed.

## Audit artifact changes

- Added this audit note. No repository test or production file was changed.
