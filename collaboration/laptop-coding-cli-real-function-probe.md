# Real unmodified-function end-to-end probe

Base commit: `03852f3a72ee38b6a8d0c50ac10da407cd734521` (`work/laptop-coding-cli`)

This tracked probe closes the bounded-projection gap with four real tracked
functions. The probe does not extract or trim any function: the disposable
checkout starts from the tracked worktree files, and each case changes one
operator inside the full original function before running the planner. The
test file is a real `unittest` file committed in the disposable checkout; it
imports the real modules and calls the real functions. No tracked repository
function or tracked test file is changed in the working checkout.

## Method

The gate helper `naroth-cli/regression_gate.py:_copy_tracked_worktree` copies
the tracked worktree to a temporary folder. The fixture `.naroth.json` runs:

```json
{"test": ["env", "PYTHONPATH=naroth", "python3", "-B", "-m", "unittest", "-q", "probe_real_function_test.py"]}
```

For each case the disposable repository is reset to the fixture commit, the
one-line defect patch is applied to the full tracked function, and
`probe_real_function_test.py` is written and committed only in the disposable
repository. The planner then runs:

```text
./bin/naroth run --repo <disposable-copy> --task "<prompt>" --level Smart --allow-tests --plain --json
```

A pass means: exit code 0, status `passed`, only the named target file changed,
baseline tests failed, after tests passed, and the planner diff is on the real
function. All four cases produced the exact diff shown below.

## Results

| ID | Tracked file and full function | Shape | Planner result | Baseline test | After test | Result |
| --- | --- | --- | --- | --- | --- | --- |
| RF1 | `naroth/naroth_cli/theme.py:_fg` | Family 1 binding-return | `example-repair`, 2 steps, 3 repository examples | failed (`errors=1`) | `OK` | fixed |
| RF2 | `naroth/naroth_cli/repo.py:_protected_part` | Family 1 binding-return | `example-repair`, 3 steps, 6 repository examples | failed (`failures=1`) | `OK` | fixed |
| RF3 | `naroth/synthesis65.py:checked_input` | Family 5 single-if raise guard | `example-repair`, 1 step | failed (`failures=1`) | `OK` | fixed |
| RF4 | `naroth/atlas.py:bound` | Family 5 single-if raise guard | `example-repair`, 5 steps | failed (`errors=1`) | `OK` | fixed |

Counts: **4 fixed / 0 honest abstain / 0 fail**.

## RF1 — `naroth/naroth_cli/theme.py:_fg`

Full tracked function at lines 94–96 (no extraction or trimming):

```python
def _fg(rgb, bright=False):
    prefix = "\x1b[1m" if bright else ""
    return prefix + f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m"
```

Defect injected in the disposable copy (one operator on the real return line):

```diff
--- a/naroth/naroth_cli/theme.py
+++ b/naroth/naroth_cli/theme.py
@@ -93,7 +93,7 @@ _ECLIPSE_FRAMES = [
 def _fg(rgb, bright=False):
     prefix = "\x1b[1m" if bright else ""
-    return prefix + f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m"
+    return prefix - f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m"
```

Prompt: `Fix theme._fg so it combines the prefix and truecolor escape sequence.`

Real test file `probe_real_function_test.py` in the disposable checkout:

```python
import unittest
from naroth_cli import theme

class T(unittest.TestCase):
    def test_fg(self):
        self.assertEqual(theme._fg((236, 188, 72)), "\x1b[38;2;236;188;72m")
        self.assertEqual(theme._fg((104, 214, 156)), "\x1b[38;2;104;214;156m")
        self.assertEqual(theme._fg((58, 16, 92), True), "\x1b[1m\x1b[38;2;58;16;92m")
```

Baseline test output:

```text
======================================================================
ERROR: test_fg (probe_real_function_test.T.test_fg)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "<disposable>/probe_real_function_test.py", line 6, in test_fg
    self.assertEqual(theme._fg((236, 188, 72)), "\x1b[38;2;236;188;72m")
  File "<disposable>/naroth/naroth_cli/theme.py", line 96, in _fg
    return prefix - f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m"
TypeError: unsupported operand type(s) for -: 'str' and 'str'
----------------------------------------------------------------------
Ran 1 test in 0.000s

FAILED (errors=1)
```

After test output:

```text
----------------------------------------------------------------------
Ran 1 test in 0.000s

OK
```

Exact planner diff:

```diff
@@ -93,7 +93,7 @@ _ECLIPSE_FRAMES = [
 def _fg(rgb, bright=False):
     prefix = "\x1b[1m" if bright else ""
-    return prefix - f"\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m"
+    return prefix + f'\x1b[38;2;{rgb[0]};{rgb[1]};{rgb[2]}m'
```

## RF2 — `naroth/naroth_cli/repo.py:_protected_part`

Full tracked function at lines 73–80 (no extraction or trimming):

```python
def _protected_part(part: str) -> bool:
    low = part.lower()
    return (
        low in _PROTECTED_NAMES
        or low in _PRIVATE_KEY_NAMES
        or low.startswith(".env.")
        or low.endswith((".pem", ".key", ".p12", ".pfx", ".ppk"))
    )
```

Defect injected in the disposable copy (one `or` token becomes `and` inside the
full multiline Boolean expression):

```diff
--- a/naroth/naroth_cli/repo.py
+++ b/naroth/naroth_cli/repo.py
@@ -75,7 +75,7 @@ def _protected_part(part: str) -> bool:
     return (
         low in _PROTECTED_NAMES
         or low in _PRIVATE_KEY_NAMES
-        or low.startswith(".env.")
+        and low.startswith(".env.")
         or low.endswith((".pem", ".key", ".p12", ".pfx", ".ppk"))
     )
```

Prompt: `Fix repo._protected_part so protected names, private keys, env suffixes, and key extensions all return True.`

Real test file `probe_real_function_test.py` in the disposable checkout:

```python
import unittest
from naroth_cli.repo import _protected_part

class T(unittest.TestCase):
    def test_protected_parts(self):
        self.assertTrue(_protected_part(".env"))
        self.assertTrue(_protected_part(".env.local"))
        self.assertTrue(_protected_part("id_rsa"))
        self.assertTrue(_protected_part("certificate.PEM"))
        self.assertFalse(_protected_part("config.json"))
        self.assertFalse(_protected_part("notes.txt"))
```

Baseline test output:

```text
======================================================================
FAIL: test_protected_parts (probe_real_function_test.T.test_protected_parts)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "<disposable>/probe_real_function_test.py", line 7, in test_protected_parts
    self.assertTrue(_protected_part(".env.local"))
AssertionError: False is not true
----------------------------------------------------------------------
Ran 1 test in 0.000s

FAILED (failures=1)
```

After test output:

```text
----------------------------------------------------------------------
Ran 1 test in 0.000s

OK
```

Exact planner diff:

```diff
@@ -73,10 +73,7 @@ def clip(text: str, n: int = MAX_OUTPUT) -> str:
 def _protected_part(part: str) -> bool:
     low = part.lower()
     return (
-        low in _PROTECTED_NAMES
-        or low in _PRIVATE_KEY_NAMES
-        and low.startswith(".env.")
-        or low.endswith((".pem", ".key", ".p12", ".pfx", ".ppk"))
+        low in _PROTECTED_NAMES or (low in _PRIVATE_KEY_NAMES or low.startswith('.env.')) or low.endswith(('.pem', '.key', '.p12', '.pfx', '.ppk'))
     )
```

## RF3 — `naroth/synthesis65.py:checked_input`

Full tracked function at lines 40–43 (no extraction or trimming):

```python
def checked_input(xs):
    if type(xs) not in (list, tuple) or len(xs)>16 or any(type(x) is not int or abs(x)>100 for x in xs):
        raise ValueError('expected at most 16 integers in [-100,100]')
    return tuple(xs)
```

Defect injected in the disposable copy (one Boolean operator):

```diff
--- a/naroth/synthesis65.py
+++ b/naroth/synthesis65.py
@@ -38,7 +38,7 @@ def step(op, values):
 def checked_input(xs):
-    if type(xs) not in (list, tuple) or len(xs)>16 or any(type(x) is not int or abs(x)>100 for x in xs):
+    if type(xs) not in (list, tuple) and len(xs)>16 or any(type(x) is not int or abs(x)>100 for x in xs):
         raise ValueError('expected at most 16 integers in [-100,100]')
     return tuple(xs)
```

Prompt: `Fix the boolean operator in synthesis65.checked_input's size check.`

Real test file `probe_real_function_test.py` in the disposable checkout:

```python
import unittest
from synthesis65 import checked_input

class T(unittest.TestCase):
    def test_checked_input(self):
        self.assertEqual(checked_input([1, 2]), (1, 2))
        self.assertEqual(checked_input((3, 4)), (3, 4))
        with self.assertRaises(ValueError):
            checked_input([0] * 17)
        with self.assertRaises(ValueError):
            checked_input([101])
```

Baseline test output:

```text
======================================================================
FAIL: test_checked_input (probe_real_function_test.T.test_checked_input)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "<disposable>/probe_real_function_test.py", line 8, in test_checked_input
    with self.assertRaises(ValueError):
AssertionError: ValueError not raised
----------------------------------------------------------------------
Ran 1 test in 0.000s

FAILED (failures=1)
```

After test output:

```text
----------------------------------------------------------------------
Ran 1 test in 0.000s

OK
```

Exact planner diff:

```diff
@@ -38,7 +38,7 @@ def step(op, values):
 def checked_input(xs):
-    if type(xs) not in (list, tuple) and len(xs)>16 or any(type(x) is not int or abs(x)>100 for x in xs):
+    if (type(xs) not in (list, tuple) or len(xs) > 16) or any((type(x) is not int or abs(x) > 100 for x in xs)):
         raise ValueError('expected at most 16 integers in [-100,100]')
     return tuple(xs)
```

## RF4 — `naroth/atlas.py:bound`

Full tracked function at lines 38–41 (no extraction or trimming):

```python
def bound(limit):
    if type(limit) is not int or not 1 <= limit <= 200:
        raise ValueError('Limit must be 1–200')
    return limit
```

Defect injected in the disposable copy (one chained comparison operator):

```diff
--- a/naroth/atlas.py
+++ b/naroth/atlas.py
@@ -36,7 +36,7 @@ def scalar(db, query, args=()):
 def bound(limit):
-    if type(limit) is not int or not 1 <= limit <= 200:
+    if type(limit) is not int or not 1 <= limit < 200:
         raise ValueError('Limit must be 1–200')
     return limit
```

Prompt: `Fix atlas.bound so values from 1 through 200 are accepted.`

Real test file `probe_real_function_test.py` in the disposable checkout:

```python
import unittest
from atlas import bound

class T(unittest.TestCase):
    def test_bound(self):
        self.assertEqual(bound(1), 1)
        self.assertEqual(bound(200), 200)
        with self.assertRaises(ValueError):
            bound(0)
        with self.assertRaises(ValueError):
            bound(201)
```

Baseline test output:

```text
======================================================================
ERROR: test_bound (probe_real_function_test.T.test_bound)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "<disposable>/probe_real_function_test.py", line 7, in test_bound
    self.assertEqual(bound(200), 200)
  File "<disposable>/naroth/atlas.py", line 40, in bound
    raise ValueError('Limit must be 1–200')
ValueError: Limit must be 1–200
----------------------------------------------------------------------
Ran 1 test in 0.000s

FAILED (errors=1)
```

After test output:

```text
----------------------------------------------------------------------
Ran 1 test in 0.000s

OK
```

Exact planner diff:

```diff
@@ -36,7 +36,7 @@ def scalar(db, query, args=()):
 def bound(limit):
-    if type(limit) is not int or not 1 <= limit < 200:
+    if type(limit) is not int or not 1 <= limit <= 200:
         raise ValueError('Limit must be 1–200')
     return limit
```

## Planner and code-gate defects exposed and fixed

The full real functions exposed three gaps that the earlier projected probes
missed:

1. **Omitted positional defaults were not gathered as examples.**
   `_repo_examples` required `len(call.args) == len(params)`, so real calls such
   as `theme._fg((236, 188, 72))` were ignored even though `bright=False` is a
   constant default. The planner now resolves bounded positional defaults with
   `_positional_default_values` and fills missing trailing arguments in
   `_repo_examples`. Regression coverage is in
   `naroth/tests/test_naroth_cli.py:test_native_planner_real_function_shapes_use_default_bool_and_sequence_evidence`
   using the full `_fg` shape with two omitted-default calls and one explicit
   `bright=True` call.

2. **`assertTrue` / `assertFalse` assertions were not gathered as examples.**
   `_repo_examples` gathered `assertEqual`, `assertIsNone`, and `assertIn`, but
   ignored boolean assertions. The full bool-returning `_protected_part` shape
   naturally uses `assertTrue` / `assertFalse`; these now record `True` / `False`
   examples. The same regression test covers the full `_protected_part` shape
   and a conflicting `assertTrue`/`assertFalse` case that must honestly refuse
   with `planner_failed` and no changed files.

3. **Bounded sequence repetition was rejected.**
   The real length-limit test uses `checked_input([0] * 17)`. The bounded
   evaluator rejected list/tuple/string repetition as `non-integer`, so the
   raise example was silently dropped and `checked_input` looked already
   correct. `code_gate69.evaluate` now supports bounded `list`/`tuple`/`str`
   repetition by an integer count, rejects negative/empty safely, and enforces
   `MAX_SEQ`/`MAX_TEXT` before allocating. Regression coverage is in
   `test_code_gate69_bounded_function_and_fstring_limits` and the checked-input
   case in `test_native_planner_real_function_shapes_use_default_bool_and_sequence_evidence`.

No real function needed an honest abstain in this probe, so the result is
4 fixed / 0 abstain / 0 fail.

## Mutation checks

All mutations were applied one at a time to `naroth/naroth_cli/native_planner.py`
or `naroth/code_gate69.py`, killed by the listed focused test, and restored:

| Mutation | Killed by |
| --- | --- |
| Remove bounded sequence repetition support | `test_code_gate69_bounded_function_and_fstring_limits` |
| Drop right-hand sequence repetition (`2 * (1, 2)`) | Same test |
| Drop string repetition support | Same test |
| Drop repetition size bound | Same test |
| Drop empty-sequence shortcut | Same test |
| Disable default map at the `_repo_examples` call | `test_native_planner_real_function_shapes_use_default_bool_and_sequence_evidence` |
| Return an empty default map from `_positional_default_values` | Same test |
| Compute the wrong positional default index | Same test |
| Refuse to fill missing default arguments | Same test |
| Drop `assertFalse` gathering | Same test |
| Drop `assertTrue` gathering | Same test |
| Record `assertTrue`/`assertFalse` as always `True` | Same test |

Result: `12 / 12` new mutants killed.

## Gate check

`naroth-cli/regression_gate.py` embeds the four-case spec in
`REAL_FUNCTION_PROBE_DATA_B64` and adds the `real-function-probe-4` check. It
runs through the same disposable-copy `_check_probe` path and expects all four
cases fixed with no abstains or failures.

## Full suite and gate

Two consecutive full `tests.test_naroth_cli` runs both passed:

- `207 tests` OK in `152.682s`
- `207 tests` OK in `121.598s`

Final gate from `naroth-cli/` (run at base commit
`03852f3a72ee38b6a8d0c50ac10da407cd734521` with the new changes in the working
tree):

```text
NAROTH CLI REGRESSION GATE
commit: 03852f3a72ee38b6a8d0c50ac10da407cd734521
PASS full-cli-tests: 207 tests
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
PASS real-function-probe-4: fixed=4 abstain=0 fail=0
PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True
PASS real-repo-unchanged: HEAD 03852f3a72ee38b6a8d0c50ac10da407cd734521, status and diff unchanged
OVERALL: PASS
exit code: 0
```

Unverified: no external holdout harness was rerun. The real-function tests are
literal-assertion `unittest` files committed only in disposable checkouts; the
tracked repository test files and tracked function sources were not edited by
the probe. The gate was run before the final commit, so its printed `commit:`
line is the base commit while the tested planner and code-gate changes were in
the working tree.
