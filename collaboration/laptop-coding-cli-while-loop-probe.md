# Bounded simple while-loop return shape

Base commit: `893701ff1f2d8fb1e20eea7b6637df271f5f973d` (`work/laptop-coding-cli`)

## Remaining generalization abstains analyzed

The 30-prompt generalization set currently stays at `13 fixed / 17 abstain /
0 fail`. The remaining honest abstains were re-checked from the embedded
`generalization-probe-30` cases:

| ID | Target | Gathered examples | Why it remains an honest abstain |
| --- | --- | --- | --- |
| G13 | `naroth/acorn.py:declaration` | 1 | `+1` inside a dict literal return; raises, list comprehension, and multi-branch body are outside the bounded body shapes, and one example cannot pin the change. |
| G14 | `naroth/naroth_cli/theme.py:_clip_visible` | 1 | `<`/`<=` boundary inside a helper-call and loop body; no bounded shape and one example cannot pin it. |
| G15 | `naroth/naroth_cli/levels.py:resolve_budgets` | 1 | Timeout cap comparison in a function with early raises and nested branches; outside simple shapes and one example cannot pin the boundary. |
| G16 | `naroth/acorn.py:canonical` | 1 | `json.dumps` separator/sort options are library-helper semantics outside the bounded evaluator; no safe candidate. |
| G17 | `naroth/acorn.py:digest` | 1 | `hashlib.sha256` helper call is outside the bounded evaluator; no safe candidate. |
| G18 | `naroth/naroth_cli/repo.py:has_protected_path` | 2 | Needs replacing membership `part in _PROTECTED_NAMES` with helper call `_protected_part(part)` inside a generator; helper-call semantics are not pinned by the bounded gate. |
| G19 | `naroth/naroth_cli/voice.py:classify_small_talk` | 1 | Missing tuple entry in a classification loop; outside the supported simple function and shape candidates. |
| G20 | `naroth/naroth_cli/theme.py:_pad_visible` | 1 | Reversed `text`/`width` needs four coordinated name edits across a string expression; one example cannot pin it. |
| G21 | `naroth/naroth_cli/theme.py:_visible_len` | 1 | ANSI regex helper `_ANSI.sub` is outside the bounded evaluator; no safe candidate. |
| G22 | `naroth/naroth_cli/voice.py:_normalize` | 1 | Regex emoticon substitution is outside the bounded evaluator; no safe candidate. |
| G23 | `naroth/naroth_cli/voice.py:candidate_target_name` | 1 | Helper call subscript index change in a non-simple body; not pinned by one example. |
| G24 | `naroth/naroth_cli/theme.py:_display_width` | 1 | Generator width sum versus `len`; one example cannot safely determine the expression (previously converted from wrong edit to abstain). |
| G25 | `naroth/naroth_cli/theme.py:step_marker` | 0 | `assertEqual` sits in a loop over variables, so no direct literal call examples are gathered. |
| G26 | `naroth/naroth_cli/theme.py:render_prompt` | 0 | Only an `assertIn` substring check; no direct equality example and the body uses level/spec formatting outside simple shapes. |
| G27 | `naroth/naroth_cli/runner.py:_parse_unittest_output` | 0 | `assertEqual` is on an indexed call result, so no direct call example is gathered; parser body has many branches. |
| G29 | `naroth/selfdev_supervisor97.py:day` | 1 | `datetime`/`strftime` library semantics are outside the bounded evaluator; one example cannot pin a format-string candidate. |
| G30 | `naroth/selfdev_review97.py:oid` | 2 | Regex pattern narrowing requires regex semantics outside bounded candidates; only two examples pin it. |

The bounded while-loop shape was chosen because it adds a new structural proof
surface with zero/nonzero loop coverage and observed condition boundaries, and
the repo has four unseen real functions with while loops suitable for bounded
projections. The two-example G18/G30 cases still require helper or regex
semantics beyond the bounded proof, so they remain abstains rather than guessed
edits.

## Family 6: bounded simple while-loop return

`_while_loop_body` accepts an optional leading docstring, one or two simple
`Assign` bindings to new names, one `while` statement, and one final `return`.
The while statement must have no `else` clause, one or two simple `Assign`
statements to pre-bound names (never parameters), a condition containing a
comparison and referencing a bound name, and at least one bound name updated in
the body that the condition tests. The return expression must reference a bound
name. Parameter shadowing, unexpected statements, extra bindings, extra body
statements, non-comparison conditions, and leaked returns are refused.

`code_gate69` now validates and evaluates bounded `While` statements. It rejects
`while ... else`, caps loop iterations at `MAX_LOOP_ITERATIONS = 64` in addition
to bounded fuel, and supports bounded list/tuple concatenation for simple
accumulator loops. Infinite and over-limit loops fail bounded verification.

Proof is strict:

1. At least two gathered normal examples are required.
2. Baseline simulation evaluates bindings and records per-site snapshots for
   every binding, condition check, loop body statement, and return environment.
   At least one example must execute zero iterations and at least one must
   execute one or more. Unsupported values, failed evaluation, and loops over
   the iteration bound are refused with explicit reasons.
3. One-node candidate mutations cover bindings, condition, body statements, and
   return. Every site must have non-empty snapshots. Return candidates must
   reference a bound name.
4. Changed comparisons at any site must use a recognized variable-versus-
   integer boundary whose old and new boundary values are unchanged and whose
   boundary plus an adjacent neighbor are pinned by observed snapshots.
   Range-to-equality transitions also require the directional neighboring
   value. Condition candidates allow only comparison-operator changes; boolean
   operator, name, and arithmetic changes in the loop condition are refused,
   and condition candidates must also pass the condition boundary proof.
5. Every candidate is verified with `code_gate69.verify_function` on all
   gathered examples. Shape and proof failures return immediately without
   falling back to general statement candidates.

## Regression tests

- `test_code_gate69_bounded_while_loop_limits` covers valid bounded list-building
  while loops, infinite-loop refusal, `while ... else` refusal, invalid list
  addition refusal, acceptance up to the iteration cap, and refusal beyond the
  cap.
- `test_native_planner_while_loop_return_body_repairs_and_abstains` covers:
  - Exact repaired source for `total = total - values[i]` to
    `total = total + values[i]` with exact zero/nonzero examples.
  - Exact single-example refusal with the two-example reason.
  - Exact all-zero-iterations (`[]`, `()`) and all-nonzero-iterations refusals.
  - Condition-header defect refusal with no edit.
  - Shape parsing acceptance with docstring and refusals for `else`, extra body
    statement, non-comparison condition, unbound return, and extra binding.
  - Per-site snapshot presence, absence of condition-header mutations, return
    bound-name enforcement, no body candidates when body snapshots are empty,
    and loop iteration-bound proof refusal.
  - Boundary-neighbor proof assertions for pinned versus unpinned comparisons,
    range-to-equality directional neighbor proof, condition boolean-operator
    refusal, and condition boundary proof acceptance/refusal.

## While-loop probe

Four unseen real Naroth functions in the embedded `while-loop-probe-4` gate spec
(`probe_while_test.py`); W01-W03 are fixed bounded projections and W04 is an
honest abstain outside the bounded grammar. Fixture tests run with
`PYTHONPATH=naroth`.

| ID | Real function | Inputs / expected | New outcome |
| --- | --- | --- | --- |
| W01 | `naroth/project_triage70.py:affected` | `([], "c") -> []`, `([("a", "c")], "c") -> ["a"]`, `([("a", "b"), ("b", "c")], "c") -> ["a", "b"]` | fixed; `edges[i * 0][0]` becomes `edges[i + 0][0]` |
| W02 | `naroth/naroth_cli/theme.py:_wrap_visible_ranges` | `("abc", 0) -> [(0, 3)]`, `("ab", 1) -> [(0, 1), (1, 2)]`, `("abc", 1) -> [(0, 1), (1, 2), (2, 3)]` | fixed; `(i, i * 1)` becomes `(i, i + 1)` |
| W03 | `naroth/naroth_cli/chat.py:_inside_git_repo` | `"" -> False`, `"repo/sub" -> False`, `"repo/.git" -> True` | fixed; `found and ...` becomes `found or (path.split('/') if path else [])[i] == '.git'` |
| W04 | `naroth/self_verify.py:nodes` | `[Pass node] -> [Pass node]` | abstain; target body outside bounded function grammar, no edit |

The fixture sources are bounded loop projections of each real function's tested
behavior: W01 accumulates edge source nodes for inputs inside the reverse
closure; W02 covers width-zero early wrap and width-one single-line wrapping;
W03 covers string paths with a literal `.git` component; W04 keeps the real
source shape with a seeded `yield node` to `continue` defect. W04's baseline
test fails (the mutated function is no longer a generator, so `list(None)`
raises `TypeError`), the expected original source passes, and the planner
refuses because the body contains `continue`/expression statements outside the
bounded grammar.

The gate probe checker compares outcome classes, so this produces
`3 fixed / 1 abstain / 0 fail`.

## Mutations

All mutations were applied to `naroth/naroth_cli/native_planner.py` or
`naroth/code_gate69.py`, killed by the listed focused test, and restored:

| Mutation | Killed by |
| --- | --- |
| Skip two-example proof in while-loop branch | `test_native_planner_while_loop_return_body_repairs_and_abstains` |
| Skip zero-iterations / nonzero-iterations proof | Same test |
| Skip while-loop proof iteration-bound guard | Same test |
| Skip per-site snapshot check | Same test |
| Skip while boundary plus neighbor pinning | Same test |
| Skip range-to-equality neighbor proof | Same test |
| Allow boolean-operator change in while condition | Same test |
| Skip condition boundary proof call | Same test |
| Skip condition candidate filter | Same test |
| Allow return candidate without a bound while-loop name | Same test |
| Allow more than two while-loop body statements | Same test |
| Allow while-loop else clause | Same test |
| Allow non-comparison while-loop condition | Same test |
| Allow while-loop return without a bound name | Same test |
| Allow three while-loop bindings | Same test |
| Allow while-loop else clause in `code_gate69` validation | `test_code_gate69_bounded_while_loop_limits` |
| Remove bounded list concatenation support | Same test |
| Remove `code_gate69` while-loop iteration cap | Same test |

Result: `18 / 18` new while-loop mutants killed.

## Full suite and gate

Two consecutive full `tests.test_naroth_cli` runs both passed:

- `206 tests` OK in `117.438s`
- `206 tests` OK in `118.914s`

Final gate (from `naroth-cli/`, at base commit
`893701ff1f2d8fb1e20eea7b6637df271f5f973d`):

```
NAROTH CLI REGRESSION GATE
commit: 893701ff1f2d8fb1e20eea7b6637df271f5f973d
PASS full-cli-tests: 206 tests
PASS self-test: NAROTH SELF-TEST PASSED
PASS audit-55: pass=0 fixed=55 error=0
PASS real-probe-36: fixed=36 abstain=0 fail=0
PASS generalization-probe-30: fixed=13 abstain=17 fail=0
PASS body-grammar-probe-3: fixed=3 abstain=0 fail=0
PASS conditional-body-probe-3: fixed=3 abstain=0 fail=0
PASS elif-chain-probe-3: fixed=3 abstain=0 fail=0
PASS condition-boundary-probe-6: fixed=3 abstain=3 fail=0
PASS for-loop-probe-4: fixed=3 abstain=1 fail=0
PASS single-if-guard-probe-4: fixed=3 abstain=1 fail=0
PASS while-loop-probe-4: fixed=3 abstain=1 fail=0
PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True
PASS real-repo-unchanged: HEAD 893701ff1f2d8fb1e20eea7b6637df271f5f973d, status and diff unchanged
OVERALL: PASS
exit code: 0
```

## Audit follow-up: equality condition neighbor direction

The `03852f3` audit found that `count_to_five` accepted `while i != 5:` from
`while i == 5:` with examples `1->5, 5->5`, and that adding `6->6` made the
CLI abstain while still blocking the correct `while i < 5:` because the old
snapshots lacked neighbor `4`. `_while_loop_snapshots` now has a candidate
condition simulator (`_while_loop_candidate_snapshots`). Any transition
involving `!=` requires boundary `b` and both neighbors `b-1` and `b+1` in the
candidate snapshots. Equality-to-range transitions check the directional
inside neighbor in candidate snapshots, and the range-equality neighbor
direction now honors operand order. Full CLI regression tests cover examples
`1->5, 5->5` and `1->5, 5->5, 6->6`; both produce exact `while i < 5:` with no
`!=` edit, and a hidden value `6` returns `6`. The existing while proof and
orientation assertions remain. See
[laptop-coding-cli-equality-neighbor-probe.md](laptop-coding-cli-equality-neighbor-probe.md)
and gate probe `equality-neighbor-probe-5`. All 6 new mutants were killed.

Unverified: the four probe sources are bounded projections of the real
functions, so they do not claim full original-function equivalence outside the
listed fixture inputs. No external holdout harness was rerun in this job.
