# Laptop coding CLI elif-chain body probe

Date: 2026-12-18
Branch: `work/laptop-coding-cli`
Base commit: `b5efde164c0a1b51757d687db2fea68928c698c4`

This document records grammar family 3: a bounded `if`/`elif`/`else`
return-chain body. The tracked 30-prompt and 36-prompt probe sets are not
changed. The new `elif-chain-probe-3` check runs in
`naroth-cli/regression_gate.py` on a disposable copy of the tracked worktree.

## Why no tracked abstain group was fixed

All 17 tracked abstains (`G13`-`G27`, `G29`, `G30`) were run against `b5efde1`.
Their exact refusal reasons form six groups, and none is one safe shared
bounded body shape:

| Refusal reason | Count | Cases | Why not fixed here |
| --- | --- | --- | --- |
| target function body is outside the bounded function grammar | 6 | G13, G14, G18, G19, G22, G23 | distinct large bodies with loops, comprehensions, helpers, regex, or dict/string logic |
| no safe candidate expression matched the available examples within the step budget | 5 | G16, G17, G21, G24, G29 | unsupported stdlib calls (`json`, `hashlib`, `strftime`) or diverse single-expression shapes; G24 keeps its single-example guard |
| no gathered examples are available to verify the function body | 2 | G25, G27 | no proof examples are available to distinguish candidates |
| target function ... is not a supported simple function | 2 | G15, G26 | non-simple bodies/signatures outside the bounded grammar |
| argument candidate failed bounded validation | 1 | G20 | argument handling is outside a safe bounded body shape |
| no supported synthesis65 list wording matched the target function | 1 | G30 | regex constant/validation wording, not list synthesis |

The next grammar family is therefore added instead.

## Grammar family 3: `if`/`elif`/`else` return chain

The supported body is an optional leading docstring followed by exactly one
two-to-four-condition `if`/`elif`/`else` return chain. Each branch body is one
`return expr`, and the final `else` is one `return expr`; the chain is linked
only through `elif` and the final `else`, with no other statements.

The planner requires at least two gathered normal examples. Every candidate
edit is checked against all gathered examples, and the examples must exercise
every branch path of the proposed chain (each condition path and the final
`else`) under the proposed condition expressions; otherwise the planner
refuses honestly. Candidates mutate one expression node at a time in a
condition or a branch return expression: boolean, comparison, arithmetic,
unary, name, and integer-constant changes. Candidate ordering prioritizes
boolean operator, arithmetic operator, comparison, unary, name, and constant
changes so the bounded 8-step budget reaches the real defect first; all
candidates still pass `code_gate69.verify_function` on the gathered examples.

| ID | Target | Prompt | Baseline | Final |
| --- | --- | --- | --- | --- |
| D01 | `naroth/project_triage70.py` (`safe_value`) | Fix project_triage70.safe_value; a list is safe only when its length is at most 32 and every item is a bounded integer. | honest abstain | fixed (example-repair) |
| D02 | `naroth/seth_code91.py` (`clip`) | Fix seth_code91.clip; truncated output should join both slices with addition. | honest abstain | fixed (example-repair) |
| D03 | `naroth/naroth_cli/voice.py` (`_is_placeholder_name`) | Fix voice._is_placeholder_name; placeholder function names should be recognized. | honest abstain | fixed (example-repair) |

D01-D03 are three real Naroth functions not targeted by the earlier tracked or
fresh probes. The defect fixtures put each real function's behavior in the
elif-chain return shape: D01 changes the list-item Boolean `or` in the chain
branch, D02 changes the final return join operator, and D03 changes a Boolean
`and` between placeholder membership checks in the first condition. D03 uses
lowercase normalization in the chain fixture so the real placeholder-name
behavior is tested through the bounded expression grammar.

Baseline on commit `b5efde164c0a1b51757d687db2fea68928c698c4` code: 0 fixed,
3 honest abstains, 0 fail. After family 3: 3 fixed, 0 abstain, 0 fail.

## Regression and mutation checks

Regression test:
`tests.test_naroth_cli.NarothCliTests.test_native_planner_elif_chain_return_body_repairs_and_abstains`.
It checks exact values and exact repaired source for a docstring chain whose
condition has a wrong Boolean operator and for a three-branch fee chain whose
first return has a wrong arithmetic operator, plus honest refusal when only one
example is gathered or when examples do not cover every branch.

Focused mutations (each killed the focused test and was restored):

- Disable the leading-docstring skip in `_elif_chain_body` -> docstring chain fixture fails.
- Disable `_elif_chain_body` shape detection -> both chain repairs fail.
- Relax the two-example guard from `< 2` to `< 1` -> single-example refusal assertion fails.
- Disable the all-branch path coverage proof in `_elif_chain_candidates` -> uncovered-branch case is wrongly edited and fails.
- Disable condition-expression candidates in `_elif_chain_candidates` -> condition Boolean-operator repair fails.
- Disable return-expression candidates in `_elif_chain_candidates` -> return arithmetic repair fails.
- Disable candidate priority sorting -> bounded fee repair needs more than the expected step and fails the exact step assertion.
