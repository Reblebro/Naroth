# Laptop coding CLI conditional-body probe and audit fixes

Date: 2026-12-18
Branch: `work/laptop-coding-cli`
Base commit: `497f3c85de6a0ab7c36c5c878863c12e5cf0ba41`

This document records the fixes from Worker 7's audit and grammar family 2.
The tracked 36-prompt and 30-prompt probe sets are not changed. The new
`conditional-body-probe-3` check runs in `naroth-cli/regression_gate.py` on a
disposable copy of the tracked worktree.

## Audit fixes

- **H11 whole-expression width offset:** A string `len(...)` offset wrap now
  requires both a plain printable ASCII example where the expected value equals
  `len(text)` and an example where the expected value differs from `len(text)`
  and matches the proposed `+1` or `-1` offset. With only `display_width("界")
  == 2` and `display_width("界a") == 3`, the planner now returns an honest
  `planner_failed` with no edit instead of writing `return len(text) + 1`.
  Non-string `len()` examples such as the existing list `last_index` behavior
  retain their existing two-example proof.
- **Permission-bit check:** The read-only test now asserts the exact
  `(read-only permissions)` error and also mocks `os.access` to return writable
  while the file mode has no write bits, so the permission-bit check itself is
  required.
- **Wide-character width:** The hardening wide-output test now asserts exact
  literal widths: `_display_width("界") == 2` and `_display_width("界a") == 3`.
- **Version banner:** The terminal UI tests now assert the literal
  `v1.0.0` strings instead of interpolating `theme.VERSION`.

## Grammar family 2: single `if`/`else` return body

The supported body is an optional leading docstring followed by exactly one
`if cond: return a` / `else: return b` statement. A function must have at least
two gathered normal examples. Every candidate edit is checked against all
gathered examples and must cover both the true and false branches of its
condition on those normal examples; otherwise the planner refuses honestly.
Candidates mutate one expression node at a time in the condition or either
return expression, including boolean, comparison, arithmetic, unary, name, and
integer-constant changes.

| ID | Target | Prompt | Baseline | Final |
| --- | --- | --- | --- | --- |
| C01 | `naroth/naroth_cli/repo.py` (`path_matches`) | Fix repo.path_matches; a path equals its prefix or starts with the prefix slash. | honest abstain | fixed (example-repair) |
| C02 | `naroth/seth_code91.py` (`path_matches`) | Fix seth_code91.path_matches; a path equals its prefix or starts with the prefix slash. | honest abstain | fixed (example-repair) |
| C03 | `probe_conditional.py` (`fee`, leading docstring) | Fix probe_conditional.fee so amounts of ten or more have a two-unit fee. | honest abstain | fixed (example-repair) |

C01 and C02 use two unseen real Naroth functions from different files. Naroth
has no existing top-level function in the exact single-`if`/`else`-return
shape, so the defect fixture puts each real function's behavior in that shape
with a wrong boolean operator. C03 is a small synthetic drop-in function that
exercises the leading-docstring rule.

Baseline on commit `497f3c85de6a0ab7c36c5c878863c12e5cf0ba41`: 0 fixed,
3 honest abstains, 0 fail. After family 2: 3 fixed, 0 abstain, 0 fail.

## Regression and mutation checks

Regression tests: `test_hidden_holdout_two_example_width_offset_requires_ascii_proof`,
`test_native_planner_conditional_return_body_repairs_and_abstains`, and the
strengthened read-only, wide-width, and literal-version assertions in
`naroth/tests/test_naroth_cli.py`.

Focused mutations (each killed its focused test and was restored):

- Drop the plain-ASCII anchor requirement from `_wrap_offset_proven` -> H11 test fails (wrong `len(text) + 1` edit reappears).
- Disable the permission-bit check in `_writability_problem` -> read-only test fails on exact error and mocked `os.access`.
- Change wide-character width `return 2` to `return 1` -> hardening wide test fails with `1 != 2`.
- Change `VERSION = __version__` to `"0.0.0-audit"` -> terminal UI version test fails literal `v1.0.0` assertion.
- Disable `_conditional_body` shape detection -> conditional repair test fails.
- Relax the conditional two-example guard from `< 2` to `< 1` -> single-example refusal assertion fails.
- Disable conditional branch-coverage proof -> uncovered-branch case is wrongly edited and test fails.
- Disable conditional condition-expression candidates -> docstring condition repair test fails.
- Disable conditional return-branch candidates -> return-branch repair test fails.
