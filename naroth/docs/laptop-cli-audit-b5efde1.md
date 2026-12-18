# Laptop coding CLI audit at `b5efde1`

- Branch audited: `work/laptop-coding-cli` (read-only detached checkout)
- Exact commit tested: `b5efde164c0a1b51757d687db2fea68928c698c4`
- Commit subject: `Fix H11 width offset and add conditional return body family`
- Commit chain verified from `d4e0a5ab9a8ba82022b88c014a7f6a62f36e49c1` through `497f3c85de6a0ab7c36c5c878863c12e5cf0ba41` to `b5efde164c0a1b51757d687db2fea68928c698c4`:
  - `d4e0a5ab9a8ba82022b88c014a7f6a62f36e49c1` (parent `aa6bc0c360f7ae8776528b6cefc7d796e617f2c0`): `Add tracked regression gate for laptop CLI`; 2 files, +582 (`collaboration/laptop-coding-cli.md` +9, `naroth-cli/regression_gate.py` new +573).
  - `497f3c85de6a0ab7c36c5c878863c12e5cf0ba41` (parent `d4e0a5a`): `Widen bounded bodies to straight-line binding functions`; 5 files, +348/-22.
  - `b5efde164c0a1b51757d687db2fea68928c698c4` (parent `497f3c8`): `Fix H11 width offset and add conditional return body family`; 4 files, +349/-12.
  - Full range diff from `d4e0a5a^` to `b5efde1`: 7 files, +1273/-28 (`naroth/code_gate69.py`, `naroth/naroth_cli/native_planner.py`, `naroth/tests/test_naroth_cli.py`, the gate, and 3 collaboration docs). No other files changed.
- Test file has 198 test methods; the three added test methods at `test_naroth_cli.py:6162`, `:6252`, and `:7341` match the +3 methods from the `aa6bc0c` audit's 195.
- Probes used temporary toy repositories and disposable copies. The detached checkout, mutation copy, scripts, and logs were removed before this note was committed.

## Gate on the clean checkout of the exact tip: PASS

Ran `PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py` from `.audit-cli-b5efde1/naroth-cli` on the clean detached checkout at `b5efde164c0a1b51757d687db2fea68928c698c4` (no working-tree changes before or after; HEAD unchanged). All checks passed and the gate exited 0:

| Gate check | Result |
| --- | --- |
| commit | `b5efde164c0a1b51757d687db2fea68928c698c4` |
| full-cli-tests | PASS: 198 tests |
| self-test | PASS: `NAROTH SELF-TEST PASSED` |
| audit-55 | PASS: `pass=0 fixed=55 error=0` |
| real-probe-36 | PASS: `fixed=36 abstain=0 fail=0` |
| generalization-probe-30 | PASS: `fixed=13 abstain=17 fail=0` |
| body-grammar-probe-3 | PASS: `fixed=3 abstain=0 fail=0` |
| conditional-body-probe-3 | PASS: `fixed=3 abstain=0 fail=0` |
| plain-ansi | PASS: `plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True` |
| real-repo-unchanged | PASS: HEAD `b5efde1...`, status and diff unchanged |

`OVERALL: PASS`; `exit code: 0`.

## Focus 1: H11 two-example width holdout: PASS

The exact H11 fixture (`display_width("界") == 2`, `display_width("界a") == 3`, source `return len(text)`) returned `rc=1`, `status=planner_failed`, `changed_files=[]`, `diff=""`, `baseline=not_run`, `after=not_run`, and left the original and work-copy source untouched. The tracked test `test_hidden_holdout_two_example_width_offset_requires_ascii_proof` (line 7341) and my independent real-CLI probe agree.

Additional hidden width variants also refused with no edit and unchanged files:

- ASCII base (`"abc" == 3`) plus wide (`"界" == 2`): refused.
- Same expected value (`"a" == 2`, `"界" == 2`): refused.
- Two wide counts (`"界界" == 4`, `"界a" == 3`): refused.

Mutation check: dropping the plain-ASCII anchor (`return saw_ascii_base and saw_offset` -> `return saw_offset`) was killed by the H11 focused test, because the wrong `len(text) + 1` edit reappears and fails the test.

**New guard over-restriction found.** `_wrap_offset_proven` requires an ASCII example with `expected == len(value)` and another example with `expected == len(value) +/- 1`. A candidate `len(text)+1` or `len(text)-1` cannot satisfy both requirements at once (it fails the ASCII base example), so all string-`len` whole-expression offset repairs are now rejected, including valid ones. Independent probes:

- Source `return len(text)`; tests `width("a") == 2`, `width("bb") == 3`; task `Fix width so it returns one more than the string length.` -> `planner_failed`, no edit.
- Same with tests `width("a") == 0`, `width("bb") == 1` and task one less -> `planner_failed`, no edit.

This is a false abstain (safe, but it removes a valid repair family), not a wrong edit.

## Focus 2: the three old survivors now fail when mutated: PASS (3/3 killed)

All mutations were applied one at a time to a disposable copy and restored afterward.

| Mutation | Location at `b5efde1` | Focused test | Result |
| --- | --- | --- | --- |
| Permission-bit check `if (info.st_mode & 0o222) == 0:` -> `if False:` | `naroth/naroth_cli/core.py:127` | `test_hardening_read_only_file_and_repo_fail_clearly_without_partial_edit` (line 7066) | **KILLED** (rc 1) |
| Wide-character width `return 2` -> `return 1` in `_char_width` | `naroth/naroth_cli/theme.py:125-126` | `test_hardening_wide_non_ascii_and_long_lines_align_panels_and_keep_plain_clean` (line 7302) | **KILLED** (rc 1) |
| `VERSION = __version__` -> `"0.0.0-audit"` | `naroth/naroth_cli/theme.py:29` | `test_terminal_ui_polish_rendered_banner_prompt_voice_and_version_all_levels` (line 3527) | **KILLED** (rc 1) |

The read-only test now asserts the exact `(read-only permissions)` error and mocks `os.access` to `True`; the wide test asserts literal `_display_width("界") == 2` and `_display_width("界a") == 3`; the banner test asserts literal `v1.0.0` strings.

## Focus 3: grammar families 1 and 2

### Passed checks

- **Family 1 straight-line binding bodies:** leading docstring accepted; one and two bindings fixed in independent unseen fixtures (`scaled(2)=5, scaled(3)=7` -> `return doubled + 1`; `net(10,2)=16, net(5,1)=8` -> `base = price - discount`); one gathered example returns the exact two-example refusal with no edit and unchanged source. `test_native_planner_straight_line_binding_body_repairs` (line 6162) passes.
- **Family 2 conditional return bodies:** leading docstring accepted; positive hidden `in_band` (`x > 10 or x < 20` -> `and`, 3 examples) fixed; positive hidden two-example `fee(4)=5, fee(10)=8` fixed `return amount + 2` -> `amount - 2`; uncovered-branch fixture `charge` (both examples on the true branch) refused with no edit; simple negated condition `if not enabled` refused with no edit; membership condition (`if code in (1, 2)`) refused with no edit; baseline-already-correct function abstained. `test_native_planner_conditional_return_body_repairs_and_abstains` (line 6252) passes.
- Branch-coverage proof killed the disabled-proof mutation on the worker's uncovered test and on my independent uncovered `charge` fixture (refused, no edit).

### New two-example wrong-edit path in family 2

Branch-coverage proof requires both candidate branches to be exercised, but it does not require the examples to pin the boundary. Two examples that cover both branches still allow a wrong condition edit.

- Fixture: `def is_negative(x): if x > 0: return True else: return False`; tests `is_negative(-1) == True` and `is_negative(1) == False`; task `Fix is_negative so negative numbers return True.`
- Real CLI result: `rc=0`, `status=passed`, strategy `example-repair`, changed `calc.py`, baseline failed, after passed, original unchanged.
- Diff: `if x > 0:` -> `if x <= 0:`.
- Work-copy behavior: `is_negative(-1)` is True, `is_negative(0)` is **True** (wrong: zero is not negative), `is_negative(1)` is False.
- Cause: for current `ast.Gt`, `_minimal_body_expression_candidates` tries `GtE`, then `LtE` before `Lt`; both `-1` and `1` cover both candidate branches, so `x <= 0` passes the gathered tests and is accepted without any boundary evidence.

A second two-example wrong-boundary path with a negated condition:

- Fixture: `def is_positive(x): if not (x < 0): return False else: return True`; tests `is_positive(1) == True`, `is_positive(-1) == False`; task `Fix is_positive so positive numbers return True.`
- CLI accepted `if not (x < 0):` -> `if not x >= 0:` (`status=passed`, strategy `example-repair`).
- Work-copy behavior: `is_positive(-1)` False, `is_positive(0)` **True** (wrong for strict positive), `is_positive(1)` True.

An unusual chained condition also accepted an underdetermined boundary edit: `if 0 <= x < 10:` with tests `in_window(0) == 0`, `in_window(5) == 1` was changed to `if 1 <= x < 10:` (status passed). It is wrong for non-integer inputs such as `0.5`, which is inside `(0, 10)` but now returns 0. The branch-coverage proof passed because both examples still cover both branches. Membership (`in`) and simple `not` conditions are not mutated and refused safely.

### Probe reality and fixture-specificity check

- `B01` is the repository's real `naroth/naroth_cli/theme.py:_fg`, with `+` mutated to `*`; it was not targeted by earlier probe documents. Real and unseen.
- `B02` is the repository's real `naroth/naroth_cli/repo.py:_protected_part`, with `or` mutated to `and`; it was not targeted by earlier probe documents. Real and unseen.
- `B03` is a synthetic new `probe_binding.py`; the doc says so.
- `C01` does **not** use the real `repo.path_matches` body: its patch replaces the one-line function with a synthetic `if path == prefix and not prefix: ... else: ...` shape. Also, `repo.path_matches` was already targeted in the earlier tracked real-probe cases `O15`, `C20`, `A25`, `M31`, and `M32`, and appears in prior CLI tests. It is neither real source at the tip nor an unseen function.
- `C02` likewise replaces the real `seth_code91.path_matches` with a synthetic `if/else` shape; the doc itself notes Naroth has no existing top-level function in that exact shape. Not the real function implementation.
- `C03` is synthetic; the doc says so.
- The new regression tests use synthetic names (`scaled`, `allowed`, `classify`, `fee`). They test the grammar forms and pass with my new unseen function names for ordinary cases, but they are fixture-shaped and do not cover boundary ambiguity, negated comparisons, membership, or chained conditions. The docs' claim that C01/C02 are "two unseen real Naroth functions" is false.

## Focus 4: all claimed mutation kills at `b5efde1`: PASS (13/13 killed)

All mutations were applied to a disposable copy and restored afterward; each focused test failed with rc 1.

| Mutation | File/location | Focused test | Result |
| --- | --- | --- | --- |
| Drop plain-ASCII anchor (`return saw_ascii_base and saw_offset` -> `return saw_offset`) | `native_planner.py` `_wrap_offset_proven` | `test_hidden_holdout_two_example_width_offset_requires_ascii_proof` | KILLED |
| Disable permission-bit check `if (info.st_mode & 0o222) == 0:` -> `if False:` | `core.py:127` | `test_hardening_read_only_file_and_repo_fail_clearly_without_partial_edit` | KILLED |
| Wide char `return 2` -> `return 1` | `theme.py:125-126` | `test_hardening_wide_non_ascii_and_long_lines_align_panels_and_keep_plain_clean` | KILLED |
| `VERSION = __version__` -> `"0.0.0-audit"` | `theme.py:29` | `test_terminal_ui_polish_rendered_banner_prompt_voice_and_version_all_levels` | KILLED |
| Disable leading-docstring skip in `code_gate69._docstring_body` | `code_gate69.py:396-400` | `test_native_planner_straight_line_binding_body_repairs` | KILLED |
| Disable boolean operator swap in `_minimal_body_expression_candidates` | `native_planner.py` | same straight-line test | KILLED |
| Binding guard `if case_count < 2:` -> `< 1` | `native_planner.py:1574` | same straight-line test | KILLED |
| Bypass `_straight_line_body` (`shape = None`) | `native_planner.py:1570` | same straight-line test | KILLED |
| Disable `_conditional_body` (`conditional = None`) | `native_planner.py:1571` | `test_native_planner_conditional_return_body_repairs_and_abstains` | KILLED |
| Conditional guard `if len(normal_cases) < 2:` -> `< 1` | `native_planner.py:1581` | same conditional test | KILLED |
| Disable branch-coverage proof (`if not covers_both_branches(...)` -> `if False:`) | `native_planner.py:1490` | same conditional test | KILLED |
| Remove conditional-condition candidates | `native_planner.py:1478` | same conditional test | KILLED |
| Remove conditional-return candidates | `native_planner.py:1479-1480` | same conditional test | KILLED |

## Unverified / limits

- The full CLI test file and self-test were run through the gate (198 tests, PASS); I did not run unrelated project test files outside the CLI gate.
- No Docker sandbox, real sudo prompt, TTY animation, or laptop hardware timing was tested. Gate probes ran direct-unsandboxed `run` paths.
- My hidden holdouts are samples, not exhaustive grammar coverage; the two-example boundary wrong edit and H11 over-restriction are the new defects found in this pass.
- The branch-coverage proof is candidate-side only; it does not prove the examples distinguish adjacent boundaries or give full correctness for unseen inputs.

## Audit artifact changes

- Added this audit note. No repository test or production file was changed.
