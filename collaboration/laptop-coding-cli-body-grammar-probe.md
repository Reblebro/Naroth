# Laptop coding CLI bounded body grammar probe

Date: 2026-12-18
Branch: `work/laptop-coding-cli`

This is a fresh probe set for the bounded straight-line binding-body family. It
does not edit the tracked 36-prompt or 30-prompt probe sets. The disposable
fixture is created from the current tracked worktree, with the probe regression
test in `probe_generalization_test.py` and the same `.naroth.json` test command
as the existing generalization probe.

## Family 1: straight-line local binding bodies

The family is a body with an optional leading docstring, one or two simple
`name = expr` bindings, and one final `return expr`. The planner must prove any
candidate edit against at least two gathered examples before writing; a single
example that cannot distinguish a proposed fix from another candidate must
produce an honest abstain. Candidate expression mutations include binary,
unary, boolean, comparison, name, and integer constant changes.

| ID | Target | Prompt | Baseline | Final |
| --- | --- | --- | --- | --- |
| B01 | `naroth/naroth_cli/theme.py` (`theme._fg`) | Fix theme._fg; combine the prefix and color sequence with addition. | honest abstain (no safe function-body candidate) | fixed (example-repair) |
| B02 | `naroth/naroth_cli/repo.py` (`repo._protected_part`) | Fix repo._protected_part; protected names and private key names should both count. | honest abstain (no safe function-body candidate) | fixed (example-repair) |
| B03 | `probe_binding.py` (`probe_binding.combine`) | Fix probe_binding.combine so it returns twice a plus b. | honest abstain (body outside bounded function grammar) | fixed (example-repair) |

B01 and B02 are real Naroth functions not targeted by the earlier probes. B03
is a small synthetic drop-in function used to exercise the leading-docstring
rule on a function otherwise in the same binding-body family.

Baseline on the pre-change planner (commit `d4e0a5ab9a8ba82022b88c014a7f6a62f36e49c1`
code): 0 fixed, 3 honest abstains, 0 wrong edits, 0 fail.
After this family: 3 fixed, 0 abstain, 0 fail.

## Regression and mutation checks

Regression test: `tests.test_naroth_cli.NarothCliTests.test_native_planner_straight_line_binding_body_repairs`.
It checks exact values for the docstring acceptance path, exact repaired source
for B01/B02-style fixtures, rejection of a non-docstring expression statement,
and honest refusal when only one gathered example is available.

Mutation checks (each failed the focused regression test and was restored):

- Disable the leading-docstring skip in `code_gate69._docstring_body` -> test fails on `verify_function`.
- Disable the boolean operator swap in `_minimal_body_expression_candidates` -> boolean binding-body repair fails.
- Change the binding-body example guard from `< 2` to `< 1` -> ambiguous single-example fixture is no longer refused.
- Bypass `_straight_line_body` -> binding-body repair falls back to the old limited candidate path and fails.
