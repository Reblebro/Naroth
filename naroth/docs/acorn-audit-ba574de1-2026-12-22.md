# Acorn audit at ba574de1 (2026-12-22)

## Target

- Branch: `freebuff/acorn-wildcard-shadowing`.
- Audited tip: `ba574de1742a798d0756b7057a06596aefe3ca7a`.
- `cloud_git fetch` returned `FETCH_HEAD` = `ba574de1742a798d0756b7057a06596aefe3ca7a` for branch `freebuff/acorn-wildcard-shadowing`. This confirms it is the fetched branch tip.
- Commit range `13f03eec..ba574de1` has 9 commits: 8 finding commits (A6-01..A6-15 groups) plus `25b2041` ("Align Acorn 006 code and docs with closeout tip 66349c2f").
- The old Acorn 007 README section is gone. `README.md` has Acorn 001 to Acorn 006 and no "Acorn 007" text.
- File path note: the verification fixture is `naroth/tests/test_acorn_verification.py`. There is no root `tests/test_acorn_verification.py` in this commit.

SHA-256 of audited files:

- `naroth/acorn.py`: `5b74881283a20932adea943f5c0e41b8cbd1c482608398d32100bb8c59fe31ef`
- `naroth/test_acorn.py`: `ca8a261388db3f7b5c6fe8af3b09097ebec67d7e851557b38c74af2df0417c43`
- `naroth/tests/test_acorn_verification.py`: `2301e053ac8addabf8807016b39405c080a02b940ea7d475aaa16a83047a8ca0`
- `README.md`: `b0f188c0ac52a1e48e43758c1ce6812950afe44af32967515bd56aafe9f0afa2`

## Test runs in this audit

Run from `.audit-worktrees/acorn-ba574de1/naroth`:

```text
python3 -B -m unittest test_acorn -v
Ran 48 tests in 3.889s
OK

python3 -B -m unittest tests.test_acorn_verification -v
Ran 5 tests in 0.098s
OK
```

Logs: `audit_holdouts/acorn_ba574de1_test_acorn_log.txt` and `audit_holdouts/acorn_ba574de1_verification_log.txt`.

## Hidden holdouts

Files:

- `audit_holdouts/acorn_ba574de1_rows.py`: the 90 holdout rows written for this audit.
- `audit_holdouts/acorn_ba574de1_run.py`: runs each row as a fresh `acorn.py` CLI process.
- `audit_holdouts/acorn_ba574de1_holdouts.json`: row export.
- `audit_holdouts/acorn_ba574de1_results.json`: exact stdout, stderr, exit code, parsed result, and pass/fail for every row.

Counts:

| Area | Passed | Total |
|---|---:|---:|
| Scope rules | 37 | 40 |
| PEP 695 type parameters | 16 | 20 |
| Submodule, unused alias, generator first iterable | 18 | 20 |
| Bad input | 9 | 10 |
| **Total** | **80** | **90** |

All 90 rows ran in a fresh CLI process. A row passes only when the result is right.

### Failed rows

1. **BR08** (scope, same-suite branches): got `unsupported_source`; expected `checked`.

```python
def h(c):
    if c:
        import sample
    else:
        import sample
    sample.f(1)
```

Both branches bind `sample` before the call. Python 3.12 runs this as bound (`2.0 2.0` in a local probe). The tool refuses.

2. **BR09** (scope, same-suite branches): got `unsupported_source`; expected `checked`.

```python
def h():
    try:
        pass
    finally:
        import sample
    sample.f(1)
```

The `finally` import runs before the call after `try`. Python 3.12 runs this as bound (`2.0` in a local probe). The tool refuses.

3. **NS08** (scope, nested class): got `checked`; expected `unsupported_source`.

```python
def h():
    import sample
    class C:
        sample.f(1)
        import sample
h()
```

The class body's own later `import sample` makes `sample` local to the class body and unbound at the call. Python 3.12 raises `NameError` for this shape. The tool returns `checked`. This is the most serious failure: it is a wrong `checked` for a name that can be unbound.

4. **TP15** (PEP 695): got `unsupported_source`; expected `checked`.

```python
import sample
class C[sample]:
    pass
sample.f(1)
```

The type parameter is scoped to `class C`; the top-level call is still bound.

5. **TP16** (PEP 695): got `unsupported_source`; expected `checked`.

```python
import sample
def h[sample]():
    pass
sample.f(1)
```

The type parameter is scoped to `h`; the top-level call is still bound.

6. **TP17** (PEP 695): got `unsupported_source`; expected `checked`.

```python
import sample as s
def h[s]():
    pass
s.f(1)
```

The type parameter is scoped to `h`; the top-level alias call is still bound.

7. **TP18** (PEP 695): got `unsupported_source`; expected `checked`.

```python
import sample
type A[sample] = int
sample.f(1)
```

The type parameter is scoped to the RHS of the type alias; the top-level call is still bound.

8. **UA04** (unused/shadowed alias): got `unsupported_source`; expected `checked`.

```python
import sample as s
def unrelated():
    s = 1
s.f(1)
```

A local variable `s` in an unrelated function does not shadow the top-level alias `s`.

9. **UA05** (unused/shadowed alias): got `unsupported_source`; expected `checked`.

```python
import sample as s
class C:
    s = 1
s.f(1)
```

A class attribute `s` does not shadow the top-level alias `s`.

10. **BI10** (bad input): exit `1` with `MemoryError` traceback; expected exit `2` with `acorn error:` and no traceback.

```python
x = ----------------------------------------...-1  # 10000 minus signs
sample.f(1)
```

`ast.parse` raises `MemoryError: Parser stack overflowed - Python source too complex to parse`. `parse()` catches only `RecursionError`, and `main()` does not catch `MemoryError`, so the CLI prints a traceback and exits 1.

## README against code

- README Acorn 004 says sources over the parser nesting limit are rejected with `ValueError`, and the CLI reports invalid source as a clean `acorn error:` with exit 2 and no traceback. The code does not follow this for parser `MemoryError` (BI10).
- README Acorn 006 says type parameters that bind the audited module name or alias count as shadowing. The code enforces this module-wide: any type parameter with the name in an unrelated function, class, or type alias blocks a bound call (TP15 to TP18). The README does not state that the type parameter scope is ignored.
- README Acorn 006 says only the module name or aliases actually used by matched calls are checked for shadowing. The code checks a used alias in every scope in the file, so a local assignment in an unrelated function or a class attribute blocks a bound top-level call (UA04 and UA05). The README does not state this module-wide shadow check.
- README Acorn 006 says a nested function, method, or class defined after a function-local import inherits that binding. The code returns `checked` for NS08, where the class body's own later import leaves the call unbound. The code does not follow the README's class-body shadowing intent.
- README Acorn 006 precision text says a lambda, generator, or comprehension body never inherits a function-local or class-body import. Without a wildcard, the code returns `checked` for `def h(): import sample; f = lambda: sample.f(1)` and for `class C: import sample; g = (sample.f(1) for _ in range(1))`. The README wording does not match the code's default "module name is bound" model.
- README Acorn 006 says an explicit import in the same executed branch before the call restores the binding, including an `else` or `finally` branch. The code refuses a call after an `if` when both `if` and `else` import the module (BR08), and after `try` when `finally` imports it (BR09). Those calls are bound on every path.

## Verdict

`ba574de1` needs a fix before the owner decides the merge. The claimed fixes pass their own narrow tests, but my hidden holdouts find 10 wrong answers in 90 rows. One returns `checked` for a call that Python raises `NameError` on (NS08). Eight are wrong refusals for bound names (BR08, BR09, TP15 to TP18, UA04, UA05). One is a traceback on deep bad input (BI10).
