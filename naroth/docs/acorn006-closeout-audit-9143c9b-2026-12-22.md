# Acorn 006 closeout audit: function-local import over wildcard (2026-12-22)

Target: `fleet/acorn-literal-unpacking` at
`9143c9b2c97e448851f173712b7c99090ba83bd0` (`9143c9b2`).
`git -C /tmp/a71/target rev-parse HEAD` and `git rev-parse FETCH_HEAD` both
returned this hash. The target worktree was clean and was never edited.

Parent: `b23ce94abcd9f42cf4fff4971b07095f1f326793` (`b23ce94a`).
Base main: `da71b3e4f8120b3f9249ac35601e5718f8a3ba2f`.
`git merge-base --is-ancestor da71b3e4... HEAD` returned 0.
History in order: `ada3aac5` (alias calls), `a524d3f4` (wildcard shadowing),
`bf6fa418` (binding order), `b23ce94a` (evaluation time), `9143c9b2`
(function-local import wins over module wildcard; README precision limit).
Commit title: `Acorn 006: allow function-local import over module wildcard`.
Diff from parent: 3 files, `+46/-1` (`README.md` 6, `naroth/acorn.py` 21,
`naroth/test_acorn.py` 20).

All work stayed on `work/accuracy-auditor`. No merge, deploy, secrets, push
to main, or edit to `fleet/acorn-literal-unpacking`, the Acorn dev branch, or
any worker branch.

## Holdout

The holdout was written before reading target source:
`audit_holdouts/acorn006_closeout_holdout.py`. The pre-read copy is
`/tmp/a71/holdout_original_before_source_read.py`.

First target run: **37/38 PASS** (`/tmp/a71/holdout_first.log`). The one
failure was `AC06_class_body_call_before_later_wildcard`: a wildcard inside
the class body after the call is a nested-scope wildcard, so the checker
returns `unsupported_source` (`module name shadowed`) conservatively. The
expectation was corrected from `checked` to `unsupported_source`.

After source review, two rows were added: the top-level-wildcard class-body
control and a defect probe for a class-body local import after the call. No
other expectation changed. Final target run: **39/40 PASS**, `RC=1`
(`/tmp/a71/holdout_final.log`). The single failure is the new defect:
`AC06_class_body_call_before_class_local_import` returns `checked` when it
must refuse.

| Row | Expected | Actual |
| --- | --- | --- |
| `AC06_plain_control` | `checked` | `checked` PASS |
| `AC06_alias_plain_control` | `checked` | `checked` PASS |
| `AC06_wildcard_before_bare_call` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_wildcard_after_alias_import` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_wildcard_between_import_and_call` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_wildcard_in_nested_scope` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_wildcard_in_try` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_wildcard_in_with` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_wildcard_in_if` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_class_body_wildcard_before_call` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_class_body_call_before_later_wildcard` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_class_body_call_before_top_wildcard` | `checked` | `checked` PASS |
| `AC06_decorator_before_later_wildcard` | `checked` | `checked` PASS |
| `AC06_decorator_after_wildcard` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_default_before_later_wildcard` | `checked` | `checked` PASS |
| `AC06_default_after_wildcard` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_lazy_generator_documented_refusal` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_lambda_documented_refusal` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_eager_comprehension_before_wildcard` | `checked` | `checked` PASS |
| `AC06_eager_comprehension_after_wildcard` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_function_call_before_restoring_import` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_top_call_before_restoring_import` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_function_defined_after_restore` | `checked` | `checked` PASS |
| `AC06_top_restore_after_wildcard` | `checked` | `checked` PASS |
| `AC06_call_before_later_wildcard_top` | `checked` | `checked` PASS |
| `AC06_local_import_module_wildcard_before` | `checked` | `checked` PASS |
| `AC06_local_import_module_wildcard_after` | `checked` | `checked` PASS |
| `AC06_local_import_module_wildcard_before_and_after` | `checked` | `checked` PASS |
| `AC06_local_import_after_call_in_function` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_class_body_call_before_class_local_import` | `unsupported_source` | `checked` FAIL (defect) |
| `AC06_shadow_module_store` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_shadow_module_class` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_shadow_alias_store` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_shadow_alias_class` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_shadow_alias_except` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_shadow_alias_match` | `unsupported_source` | `unsupported_source` PASS |
| `AC06_nested_alias` | `unsupported_source` | `unsupported_source` PASS |
| `AC03_literal_star_unpack_control` | `checked` | `checked` PASS |
| `AC03_literal_dict_unpack_control` | `checked` | `checked` PASS |
| `AC05_alias_shadowed_control` | `unsupported_source` | `unsupported_source` PASS |

## Findings

1. **Hash, parent, base, history, and clean target: CONFIRMED.** See header.
   Worker claim for bare `local_import_binds` at `naroth/acorn.py:306` is
   **CONFIRMED for a direct function body call**: with a module wildcard
   before, after, or both before and after the function, a direct
   `sample.f(1)` after `import sample` returns `checked`, one matched call.
   A local import after the call is refused. The alias form
   `import sample as s` inside a function is refused conservatively as
   `module alias must be top-level`; that is a refusal, not a defect.

2. **Two documented refusals: CONFIRMED, README matches code.**
   `README.md:65-67` describes a lambda created under a wildcard and called
   only after a restoring `import`, and a lazy generator created under a
   wildcard and iterated only after a restoring `import`. Probes of both
   exact forms return `unsupported_source`, reason `module name shadowed`,
   no `calls`, `source_executed=false`. Alias forms return
   `unsupported_source`, reason `module alias shadowed`. The code at
   `naroth/acorn.py:364-369` sets a `deferred_boundary` at the lambda or
   generator expression, refuses if a later top-level wildcard exists, and
   otherwise uses events before creation; this matches the README text.
   Observation, not a defect: the checker also refuses conservatively for a
   function-body call with any later top-level wildcard, and for a lambda or
   generator with any later top-level wildcard even when used before it.
   Those are refusals, not wrong `checked`; the README "two remaining"
   wording is narrower than the checker's full conservatism.

3. **Wrong `checked` defect found in the function-local import exception.**
   `local_import_binds` (`naroth/acorn.py:306-323`) climbs from the call to
   an enclosing `FunctionDef`, scans earlier direct `ast.Import` statements,
   and returns `True`. `wildcard_shadowed` (`naroth/acorn.py:361-362`)
   returns `False` at once on that result and skips the wildcard events.
   It does not account for a class-body local import that makes the name
   local to the class body and hides the enclosing function-local import
   before that class-body import executes.

   Reproducer (`AC06_class_body_call_before_class_local_import`):

   ```
   from other import *
   def h():
       import sample
       class C:
           sample.f(1)
           import sample
   h()
   ```

   Target result: `status="checked"`, `matched_calls=1`, call at line 5,
   `status="binding_matches_declaration"`, `source_executed=false`.
   Expected: `unsupported_source` with reason `module name shadowed`.

   Runtime check on Python 3.12.3 with `sample.py` defining `f`, and
   `other.py` defining a different `sample` object and `f`: the earlier
   class-body call resolved the top-level wildcard `sample` (printed
   `other`), not the enclosing function's local `import sample`. The class
   body executes at `h()` after the top-level wildcard; its later
   `import sample` makes `sample` local to the class body, so the earlier
   load does not see `h`'s local import. Thus a wildcard can rebind the
   name at the call, and `checked` is wrong.

   Line references: `naroth/acorn.py:306-323` (`local_import_binds`),
   bypass at `naroth/acorn.py:361-362` (`wildcard_shadowed`).
   Fix direction: stop or return `False` when the call is in a class body
   whose own binding rules hide the enclosing function import (for example,
   the class body has a local import of that name after the call), or treat
   class body local bindings in the same binding-order check.

4. **Shadowing kinds, nested alias, and Acorn 003/004/005: CONFIRMED.**
   Holdout rows confirm Store and class shadowing for module names, and
   Store, class, `except ... as`, and `match case` shadowing for aliases.
   Additional probes confirm parameter (`ast.arg`), async function def,
   `import other as sample`, `from other import sample`, augmented
   assignment, `del`, `MatchStar`, and `MatchMapping.rest` refusals, plus
   nested alias refusal (`module alias must be top-level`). The holdout
   Acorn 003 literal star/dict unpack controls return `checked`; the Acorn
   005 alias-shadowed control returns `unsupported_source`. The full
   `test_acorn` file at this commit includes the Acorn 003 literal
   unpacking tests, Acorn 004 source call audit tests, and Acorn 005 alias
   tests, and all 35 tests pass.

5. **Test summary lines.**
   - `test_acorn`: `Ran 35 tests in 4.027s`, `OK`, `RC=0`
     (`/tmp/a71/test_acorn.log`). The command was
     `cd /tmp/a71/target/naroth && env PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -q test_acorn`.
     Worker reported 35 tests OK in 18.822s. The count and OK match; the
     timing differs by environment.
   - 5-test verification fixture: **NOT VERIFIED.** No such fixture exists
     in the target commit tree (the only Acorn target files are
     `naroth/acorn.py` and `naroth/test_acorn.py`; no 5-test verification
     file is present). I did not run a 5-test fixture in 2.501s.
   - Full repository suite: **NOT RUN.** This bounded audit ran the full
     `test_acorn` file and the holdout probes only. I did not run the full
     Naroth repository suite.

## Verdict

**NOT fit to be the Acorn 006 closeout tip.** The two documented refusals
match the README, the required wildcard and shadowing rows pass, and
Acorn 003/004/005 still hold. One wrong `checked` hole remains in the new
function-local import exception: a class-body local import after the call
hides the enclosing function-local import, so a top-level wildcard can
rebind the name and the checker still returns `checked`.

## Readiness

Previous overall score: **978/1000** (round 71 audit).

- Acorn 006 closeout adds one wrong `checked` hole in wildcard shadowing
  (class-body scope with a later class-local import), violating the
  explicit rule that a refusal is chosen over a wrong `checked`: **-2**.
- No other new defect found; documented refusals and conservative refusals
  are not deductions: **0**.

**976/1000** (`978 - 2 = 976`).

## Commands

```
cd /workspace/chats/eb582d49656218e72cab2998
git -C /tmp/a71/target rev-parse HEAD
git -C /tmp/a71/target status --short
git rev-parse FETCH_HEAD
git -C /tmp/a71/target rev-parse HEAD^
git -C /tmp/a71/target merge-base --is-ancestor da71b3e4f8120b3f9249ac35601e5718f8a3ba2f HEAD
git -C /tmp/a71/target diff --stat b23ce94abcd9f42cf4fff4971b07095f1f326793 HEAD
cd /tmp/a71/target/naroth && env PYTHONDONTWRITEBYTECODE=1 \
  python3 -B -m unittest -q test_acorn
cd /workspace/chats/eb582d49656218e72cab2998
python3 -B audit_holdouts/acorn006_closeout_holdout.py --checkout /tmp/a71/target
```

## What could not be verified

- The 5-test verification fixture and its 2.501s timing: no such fixture is
  in the target commit tree.
- The full repository suite: not run in this bounded audit.
- The worker's exact `test_acorn` timing (18.822s): our run was 35 tests OK
  in 4.027s; count and result match.
- The worker's local working tree: this audit checked the clean detached
  target worktree only.
