# Acorn 006 class-body re-audit at bf81755 (2026-12-22)

Target: `fleet/acorn-literal-unpacking` at
`bf81755cca093e36a3356801222f747442661e28` (`bf81755`).
`git rev-parse FETCH_HEAD`, `git -C /tmp/a72/target rev-parse HEAD`, and the
new worktree both returned this hash. The target worktree was clean and was
never edited. All work stayed on `work/accuracy-auditor`.

Parent: `9143c9b2c97e448851f173712b7c99090ba83bd0` (`9143c9b2`).
Base main `da71b3e4f8120b3f9249ac35601e5718f8a3ba2f` is an ancestor (`rc=0`).
Commit title: `Acorn 006: keep class-body calls in class scope`.
Diff from parent: 3 files, `+145/-1`:
- `naroth/acorn.py`: 1 line changed; `ast.ClassDef` added at line 311.
- `naroth/test_acorn.py`: 31 lines added; new tests at lines 501 and 516.
- `naroth/tests/test_acorn_verification.py`: new 113-line, 5-test fixture.

## 1. Exact last-audit reproducer

The row `AC06_class_body_call_before_class_local_import` from the last audit
now returns `unsupported_source`, reason `module name shadowed`, no `calls`,
`source_executed=false`. **PASS** (fixed).

```
from other import *
def h():
    import sample
    class C:
        sample.f(1)
        import sample
h()
```

## 2. Full 40-row holdout, unchanged

`audit_holdouts/acorn006_closeout_holdout.py` was not changed. Target run:
**SUMMARY 40/40 PASS**, `RC=0` (`/tmp/a72/holdout_final.log`). No row fails.
The previous failing row `AC06_class_body_call_before_class_local_import` now
passes.

## 3. Class-body scope probes

New probe file: `audit_holdouts/acorn006_classbody_scope_holdout.py`.
Target run: **SUMMARY 12/15 PASS**, `RC=1`
(`/tmp/a72/scope_holdout.log`). The 12 passing rows cover the requested
class-body scope checks:

| Condition | Expected | Actual |
| --- | --- | --- |
| Nested class in function, class's own import before call | `checked` | `checked` PASS |
| Nested class in function, class's own import after call | `unsupported_source` | refused PASS |
| Nested class in function, no class import, wildcard before | `unsupported_source` | refused PASS |
| Class inside class, no inner import, outer class import | `unsupported_source` | refused PASS |
| Class inside class, inner class's own import before call | `checked` | `checked` PASS |
| Class inside class, inner import after call | `unsupported_source` | refused PASS |
| Global import, no wildcard, call in class body | `checked` | `checked` PASS |
| Top wildcard, restore global `import sample`, call in class body | `checked` | `checked` PASS |
| Top wildcard, class's own import before call | `checked` | `checked` PASS |
| Class body wildcard before explicit class-body import | `unsupported_source` | refused PASS |
| Class's own import, call in method body | `unsupported_source` | refused PASS |
| Class's own import, call in method default | `checked` | `checked` PASS |

Note: a wildcard inside the class body before an explicit class-body import
is refused conservatively as a nested-scope wildcard (`README.md:63`, `:67`).
This is a refusal, not a defect.

### New wrong `checked` defect found

The last three rows fail. A class-body explicit import before a lambda body,
a generator-expression body, or a comprehension body returns `checked`, but
those bodies do not see the class-body binding and resolve the name in global
scope. A top-level wildcard can rebind that global name. Commit `bf81755`
changed these from conservative refusal at parent `9143c9b` to wrong
`checked`.

Reproducer (`AC06_cb_class_own_import_lambda_body`):

```
from other import *
class C:
    import sample
    f = lambda: sample.f(1)
```

Target result: `status="checked"`, `matched_calls=1`, call at line 4,
`binding_matches_declaration`, `source_executed=false`.

Same result and runtime mismatch for:

```
from other import *
class C:
    import sample
    g = (sample.f(1) for _ in range(1))
```

and:

```
from other import *
class C:
    import sample
    x = [sample.f(1) for _ in range(1)]
```

Runtime check on Python 3.12.3 with `sample.py` defining `f` and `other.py`
defining a different `sample` object and `f`: `C.f()` printed `other`,
`list(C.g)` printed `['other']`, and `C.x` printed `['other']`. The wildcard
`sample` is used, not `C`'s `import sample`. A method body is refused
conservatively because the `FunctionDef` boundary stops the climb; a method
default is correctly `checked` because the default is evaluated in the class
body (`('sample',)` at runtime). Parent `9143c9b` refused all three failing
forms (`module name shadowed`).

Cause: `local_import_binds` (`naroth/acorn.py:306-323`) now treats
`ast.ClassDef` as a scope boundary at line 311. The parent climb passes
through `ast.Lambda`, `ast.GeneratorExp`, and comprehension nodes, reaches
`ast.ClassDef`, scans a class-body `import sample` before the call line, and
returns `True`. `wildcard_shadowed` (`naroth/acorn.py:361-362`) returns
`False` before checking top-level wildcard events. The class-body import
must not satisfy a call whose evaluation occurs in a lambda body or
comprehension/generator scope, because Python resolves those bodies in the
global scope, not the class namespace. Fix direction: accept a class-body
import only for calls evaluated directly in the class body (including
defaults and decorators evaluated there), not for lambda/comprehension
bodies nested under the class body.

## 4. Fixture

`naroth/tests/test_acorn_verification.py` is present in the commit tree
(new file, 113 lines). It has 5 tests:

- `test_starred_scalar_is_not_an_approved_literal`
- `test_mixed_raw_expansion_budget_boundary`
- `test_legacy_acorn_001_evidence_accepts_literal_binding`
- `test_source_audit_checks_top_level_module_alias`
- `test_source_audit_rejects_wildcard_import_shadowing`

Command:
`cd /tmp/a72/target/naroth && env PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v tests.test_acorn_verification`

Exact summary lines:

```
Ran 5 tests in 0.091s

OK
```

`FIXTURE_RC=0` (`/tmp/a72/fixture.log`). Worker reported 5 tests OK in
1.933s; the count and `OK` match, timing differs by environment. The file
content matches Worker 1's description and covers Acorn 003/004/005
candidates. I did not have a separate snapshot text in my inputs, so I
could not compare byte-for-byte against such a snapshot; the tree file is
the 113-line fixture above.

## 5. `test_acorn`

Command:
`cd /tmp/a72/target/naroth && env PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -q test_acorn`

Result: `Ran 37 tests in 3.822s`, `OK`, `ACORN_RC=0`
(`/tmp/a72/test_acorn.log`), plus the two normal transfer/binding summary
lines. Worker reported 37 tests OK in 17.808s; count and result match,
timing differs by environment. The commit adds two class-body tests at
`naroth/test_acorn.py:501` and `:516`, giving 35 + 2 = 37 tests.

## Verdict

**NOT fit as the Acorn 006 closeout tip.** The previous exact reproducer is
fixed and the unchanged 40-row holdout is 40/40, but the new class-body scope
logic introduces wrong `checked` results for lambda, generator, and
comprehension bodies that use a class-body import under a top-level
wildcard. The stated rule "a class body is `checked` only with its own
explicit import before the call or when no wildcard can rebind the name" is
not met for those bodies: the class-body import is before the call text, but
the wildcard can still rebind the name that the body resolves at runtime.

## Readiness

Previous score: **976/1000** (last class-body audit, after `-2` for the
fixed class-body wrong `checked` hole).

- Prior class-body reproducer and unchanged 40-row holdout now pass: **+2**.
- New wrong `checked` hole for class-body lambda/generator/comprehension
  bodies, introduced by this commit and confirmed against parent refusal:
  **-2**.

**976/1000** (`976 + 2 - 2 = 976`).

## What could not be verified

- Byte-for-byte comparison to an external fixture snapshot: none was
  provided in my inputs; the committed 113-line file is present and passes.
- Worker timings (`17.808s`, `1.933s`): our runs were `3.822s` and `0.091s`;
  counts and `OK` results match.
- Full repository suite: not run in this bounded re-audit.
- Worker local working tree: this audit checked the clean detached target
  worktree only.

## Commands

```
cd /workspace/chats/eb582d49656218e72cab2998
git -C /tmp/a72/target rev-parse HEAD
git -C /tmp/a72/target rev-parse HEAD^
git -C /tmp/a72/target status --short
git -C /tmp/a72/target diff --stat 9143c9b2c97e448851f173712b7c99090ba83bd0 HEAD
python3 -B audit_holdouts/acorn006_closeout_holdout.py --checkout /tmp/a72/target
python3 -B audit_holdouts/acorn006_classbody_scope_holdout.py --checkout /tmp/a72/target
cd /tmp/a72/target/naroth
env PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -v tests.test_acorn_verification
env PYTHONDONTWRITEBYTECODE=1 python3 -B -m unittest -q test_acorn
```
