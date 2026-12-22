# Acorn 006 final audit: deferred expression bodies under wildcard (2026-12-22)

Target: `fleet/acorn-literal-unpacking` at
`c5aeb48026b473c900e641b316aa266549d90dda` (`c5aeb48`).
`git rev-parse FETCH_HEAD` and `git -C /tmp/a73/target rev-parse HEAD` both
returned this hash. The detached target worktree was clean and was never
edited. All work stayed on `work/accuracy-auditor`.

Parent: `bf81755cca093e36a3356801222f747442661e28` (`bf81755`).
Commit title: `Acorn 006: refuse deferred expression bodies under wildcard`.
Diff from parent: 3 files, `+67/-2`:
- `README.md`: precision-limit heading and text updated at lines 65-67.
- `naroth/acorn.py`: 14 lines added; `expression_body` at lines 306-316 and
  the wildcard check at line 373.
- `naroth/test_acorn.py`: 51 lines added; new tests at lines 532 and 559.

## Holdouts

The new deferred-body holdout was written before reading target source:
`audit_holdouts/acorn006_deferred_body_holdout.py`. The pre-read copy is
`/tmp/a73/holdout_original_before_source_read.py`.

First run: **26/27 PASS**. The one failure was
`AC06_DEF_lambda_default_expr_wild`, whose initial source had a restoring
`import sample` before the function definition. A lambda default expression
is evaluated eagerly when the enclosing statement runs, so that call is
checked correctly after the restore. That row was changed to the active
wildcard shape (now refused), and eager restore/after-wildcard controls were
added. Final deferred holdout run: **SUMMARY 30/30 PASS**, `RC=0`
(`/tmp/a73/deferred_final.log`).

Unchanged 40-row closeout holdout:
`audit_holdouts/acorn006_closeout_holdout.py` -> **SUMMARY 39/40 PASS**,
`RC=1` (`/tmp/a73/closeout.log`). The single failing row is
`AC06_eager_comprehension_before_wildcard`:
- source: `import sample\nx = [sample.f(1) for _ in range(1)]\nfrom other import *\n`
- old expectation: `checked`
- actual: `unsupported_source`, reason `module name shadowed`.

This is a conservative refusal under the new rule: any matched call inside
a comprehension body is refused when a wildcard exists anywhere in the
module, even when the call text comes before the later wildcard. It is not a
wrong `checked`; the new README precision section documents this refusal.

Unchanged 15-row class-body scope holdout:
`audit_holdouts/acorn006_classbody_scope_holdout.py` -> **SUMMARY 15/15
PASS**, `RC=0` (`/tmp/a73/scope.log`). Its three previous defect rows
(class-body lambda, generator, list comprehension with a class-body import)
now all refuse.

## Claims checked

1. **Previous class-body lambda reproducer: CONFIRMED.**
   `AC06_DEF_class_body_lambda_reproducer` returns `unsupported_source`,
   reason `module name shadowed`, no calls. `PASS` (fixed).

2. **Deferred expression refusal: CONFIRMED.** `expression_body`
   (`naroth/acorn.py:306-316`) returns true when the call is in a `Lambda`
   body or under `GeneratorExp`, `ListComp`, `SetComp`, or `DictComp`.
   `wildcard_shadowed` (`:373-374`) returns true when that call has any
   top-level wildcard event (`kind==0`), before `local_import_binds` at
   `:375`. Thus a function or class import cannot accept a deferred body
   under a wildcard. All adjacent shapes below were refused when a wildcard
   was present anywhere in the module.

3. **Adjacent shapes: 30/30 PASS.**
   - Lambda inside a method: refused with wildcard; checked without.
   - Lambda inside a function with local import: refused with wildcard;
     this is a conservative refusal, checked without wildcard.
   - Comprehension inside a class inside a function: refused with wildcard;
     checked without.
   - Lambda as a default argument: `def g(cb=lambda: sample.f(1))` refused
     with wildcard, checked without. An eager lambda default expression
     `def g(cb=lambda x=sample.f(1): x)` is refused when a wildcard is active
     before the definition, checked when a restoring `import` is before it,
     checked when a later wildcard is after it, and checked with no wildcard.
   - Comprehension in a decorator: refused with wildcard; checked without.
   - Nested comprehension: refused with wildcard; checked without.
   - Async comprehension in an async function: refused with wildcard;
     checked without.
   - Deferred body with a wildcard after it: lambda, generator expression,
     and list comprehension are all refused; no-wildcard controls are
     checked.
   - Set and dict comprehensions: refused with wildcard; checked without.
   - Direct module-level call after a restoring import: `checked`.
   - Direct class-body call with its own explicit import under a top-level
     wildcard: `checked`.

4. **False-refusal checks: PASS.**
   All tested deferred bodies with no wildcard stay `checked` with one
   matched call: lambda in a method, lambda default body and default
   expression, comprehension in a class inside a function, decorator
   comprehension, nested comprehension, async comprehension, lambda,
   generator, set comprehension, dict comprehension, and class-body lambda.
   The module-level direct call after a restoring import also stays
   `checked`.

## Observations

1. **Old closeout row expectation changed by the new precision rule.**
   `AC06_eager_comprehension_before_wildcard` expected `checked`, but the
   new rule refuses any comprehension body when a wildcard exists anywhere.
   This is a conservative refusal, documented in `README.md:67`, not a wrong
   `checked`.
2. **README wording tension.** `README.md:63` still says a call evaluated
   before a later wildcard stays `checked` and that comprehensions follow
   their evaluation time. `README.md:67` now says any matched call inside a
   comprehension body is refused when a wildcard exists anywhere. The new
   behavior follows line 67; line 63 is narrower than the new conservative
   rule for comprehensions before a later wildcard.
3. **Conservative eager-iterable refusal.** A call in the first iterable of
   a list comprehension (for example `[i for i in sample.f()]`) under a
   wildcard is also refused by `expression_body`, even though that iterable
   is eager. This is a refusal, not a wrong `checked`.

No new wrong `checked` defect was found.

## Tests and fixture

- `test_acorn` at this exact commit:
  `Ran 39 tests in 2.912s`, `OK`, `ACORN_RC=0`
  (`/tmp/a73/test_acorn.log`), plus the normal transfer and binding summary
  lines. New tests are at `naroth/test_acorn.py:532` and `:559`; 37 + 2 = 39.
  Worker reported 39 tests in 19.356s; count and OK match, timing differs.
- Committed fixture: `naroth/tests/test_acorn_verification.py` is present in
  the commit tree, 113 lines, 5 tests. Command:
  `cd /tmp/a73/target/naroth && env PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v tests.test_acorn_verification`.
  Exact summary: `Ran 5 tests in 0.069s`, then `OK`, `FIXTURE_RC=0`
  (`/tmp/a73/fixture.log`). Worker reported 5 tests in 2.693s; count and OK
  match, timing differs.

## Verdict

**Fit as the Acorn 006 closeout tip.** The prior class-body wrong `checked`
defect is fixed. Deferred bodies under any wildcard are refused
conservatively; no wrong `checked` was found in the adjacent shapes. The
unchanged 40-row closeout holdout is 39/40 because its old eager-comprehension
row now gets the documented conservative refusal; all required no-wildcard
and restoring-import controls stay checked.

## Readiness

Baseline from the round 72 audit: **978/1000**.

- Acorn work does not change the overall score from 978: **+0**.
- The final Acorn commit closes the earlier class-body wrong `checked`
  deduction (Acorn had reached 976 after that finding), restoring to 978
  rather than adding beyond the 978 baseline.
- No new wrong `checked` defect; only documented conservative refusals and
  two wording observations: **0**.

**978/1000** (`978 + 0 = 978`). Acorn work does not change it.

## What could not be verified

- Worker timings (`19.356s` for `test_acorn`, `2.693s` for the fixture): our
  runs were `2.912s` and `0.069s`; counts and `OK` match.
- Full Naroth repository suite: not run in this bounded Acorn audit; the
  full `test_acorn` file, committed fixture, and holdouts were run.
- Worker local working tree: checked the clean detached target worktree
  only.

## Commands

```
cd /workspace/chats/eb582d49656218e72cab2998
git rev-parse FETCH_HEAD
git worktree add --detach /tmp/a73/target c5aeb48026b473c900e641b316aa266549d90dda
git worktree add --detach /tmp/a73/target_parent bf81755cca093e36a3356801222f747442661e28
python3 -B audit_holdouts/acorn006_deferred_body_holdout.py --checkout /tmp/a73/target
python3 -B audit_holdouts/acorn006_closeout_holdout.py --checkout /tmp/a73/target
python3 -B audit_holdouts/acorn006_classbody_scope_holdout.py --checkout /tmp/a73/target
cd /tmp/a73/target/naroth
env PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -q test_acorn
env PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v tests.test_acorn_verification
```
