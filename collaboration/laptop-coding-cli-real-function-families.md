# Real unmodified-function family probe

Base commit: `4609cf4d56d6c33356ea904da8f21fad9b6b634f` (`work/laptop-coding-cli`)

This tracked probe extends the end-to-end planner proof across the remaining
accepted repair families using full, unmodified tracked Naroth functions. It
does not extract or trim a function, rewrite a function into a different shape,
or change a tracked test file. Each case starts from a disposable tracked
worktree copy, injects one small defect in the fixture, writes one literal
assertion `unittest` file only in the disposable checkout, runs the baseline
test, runs the planner, and checks the after test and exact planner diff.

## Method

`naroth-cli/regression_gate.py:_copy_tracked_worktree` copies the tracked
worktree into a temporary folder. The fixture `.naroth.json` uses:

```json
{"test":["env","PYTHONPATH=naroth","python3","-B","-m","unittest","-q","probe_real_function_families_test.py"]}
```

For each case the disposable repository is reset to the fixture commit, the
small defect patch is applied to the full tracked function, and
`probe_real_function_families_test.py` is written and committed only in that
disposable repository. The exact CLI command is:

```text
./bin/naroth run --repo <disposable-copy> --task "<prompt>" --level Smart --allow-tests --plain --json
```

A fixed pass means: exit code 0, status `passed`, only the named target file
changed, baseline tests failed, after tests passed, and the planner diff is the
exact expected diff on the full function. An honest abstain means:
`planner_failed`, `changed_files == []`, the baseline test failed, and the
after-test still fails because no edit was made. The real workspace checkout was
checked unchanged by the gate after all runs.

## Results

**7 fixed / 4 honest abstain / 0 fail.**

| ID | Tracked file and full function | Family | Planner result | Baseline test | After test | Outcome |
| --- | --- | --- | --- | --- | --- | --- |
| F01 | `naroth/seth_code91.py:prefix_value` | rename-function | `rename-function` | failed (`errors=1`) | `OK` | fixed |
| F02 | `naroth/project_logs.py:excerpt` | boundary comparison | `boundary-repair` | failed (`failures=1`) | `OK` | fixed |
| F03 | `naroth/acorn.py:canonical` | missing-import | `missing-import` | failed (`errors=1`) | `OK` | fixed |
| F04 | `naroth/naroth_cli/config.py:load_task_plan` | default-value | `default-value` | failed (`errors=1`) | `OK` | fixed |
| F05 | `naroth/naroth_cli/levels.py:get_level` | exception-type | `exception-type` | failed (`errors=1`) | `OK` | fixed |
| F06 | `naroth/selfdev_policy97.py:log` | argument-handling | `argument-handling` | failed (`failures=1`) | `OK` | fixed |
| F07 | `naroth/selfdev_review97.py:require` | single-if guard | `example-repair` | failed (`failures=1, errors=1`) | `OK` | fixed |
| H01 | `naroth/self_verify.py:nodes` | while-loop | `planner_failed` | failed (`failures=1`) | failed | honest abstain |
| H02 | `naroth/calculation_review.py:statement_bound` | for-loop | `planner_failed` | failed (`failures=1`) | failed | honest abstain |
| H03 | `naroth/release_updater.py:version` | single-if guard (regex) | `planner_failed` | failed (`errors=1`) | failed | honest abstain |
| H04 | `naroth/context86.py:valid_key` | add-helper | `planner_failed` | failed (`errors=1`) | failed | honest abstain |

## Fixed cases

### F01 — `naroth/seth_code91.py:prefix_value` (rename-function)

Full tracked function at lines 86–88; the body is unchanged:

```python
def prefix_value(s):
    if s=="":return ""
    return relpath(s.rstrip("/")).as_posix()
```

One name defect in the fixture renames the definition and the same-file call
site at line 178 to `legacy_prefix_value`. Prompt:

`Rename legacy_prefix_value() to normalize_prefix() across the project.`

Fixture test `probe_real_function_families_test.py`:

```python
import unittest
import seth_code91

class PrefixRenameTests(unittest.TestCase):
    def test_renamed_prefix_function(self):
        self.assertEqual(seth_code91.normalize_prefix("nested/dir/"), "nested/dir")
        self.assertEqual(seth_code91.normalize_prefix("file"), "file")
        self.assertFalse(hasattr(seth_code91, "legacy_prefix_value"))
```

Baseline: failed (`errors=1`, missing `normalize_prefix`). After: `OK`.
Exact planner diff:

```diff
diff --git a/naroth/seth_code91.py b/naroth/seth_code91.py
index 4aba3f9..e2ddc59 100644
--- a/naroth/seth_code91.py
+++ b/naroth/seth_code91.py
@@ -83,7 +83,7 @@ def relpath(s):
             raise ValueError("protected path")
     return p
 
-def legacy_prefix_value(s):
+def normalize_prefix(s):
     if s=="":return ""
     return relpath(s.rstrip("/")).as_posix()
 
@@ -175,7 +175,7 @@ class Workspace:
         raw=git(self.root,"ls-files","-z")
         self.tracked=set(raw.decode("utf-8","surrogateescape").strip("\0").split("\0"))-{""}
     def files(self,prefix=""):
-        prefix=legacy_prefix_value(prefix)
+        prefix=normalize_prefix(prefix)
         out=[]
         for path in sorted(self.tracked|self.changed):
             try:relpath(path)
```

Only `naroth/seth_code91.py` changed. Exact diff match: yes.

### F02 — `naroth/project_logs.py:excerpt` (boundary comparison)

Full tracked function at lines 104–105:

```python
def excerpt(number, text):
    return {'line': number, 'text': text[:SAMPLE_CHARS], 'truncated': len(text) > SAMPLE_CHARS}
```

Defect in fixture: `>` becomes `>=`. Prompt:

`Fix the off-by-one comparison in project_logs.excerpt.`

Fixture test:

```python
import unittest
from project_logs import excerpt

class ExcerptBoundaryTests(unittest.TestCase):
    def test_excerpt_truncation_boundary(self):
        text = "a" * 1000
        self.assertEqual(excerpt(7, text), {'line': 7, 'text': text, 'truncated': False})
        self.assertEqual(excerpt(8, text + "b"), {'line': 8, 'text': text, 'truncated': True})
        self.assertEqual(excerpt(9, "short"), {'line': 9, 'text': 'short', 'truncated': False})
```

Baseline: failed (`failures=1`; exact-boundary length 1000 was marked
truncated). After: `OK`. Exact planner diff:

```diff
diff --git a/naroth/project_logs.py b/naroth/project_logs.py
index 5e2cf23..bc4b95f 100644
--- a/naroth/project_logs.py
+++ b/naroth/project_logs.py
@@ -102,7 +102,7 @@ def signature(kind, tag, body):
 
 
 def excerpt(number, text):
-    return {'line': number, 'text': text[:SAMPLE_CHARS], 'truncated': len(text) >= SAMPLE_CHARS}
+    return {'line': number, 'text': text[:SAMPLE_CHARS], 'truncated': len(text) > SAMPLE_CHARS}
 
 
 def read_log(path, *, observe=None):
```

Only `naroth/project_logs.py` changed. Exact diff match: yes.

### F03 — `naroth/acorn.py:canonical` (missing-import)

Full tracked function at lines 16–17:

```python
def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
```

Defect in fixture: remove the real `import json` line from the module. Prompt:

`Fix acorn.canonical; json is not imported.`

Fixture test:

```python
import unittest
import acorn

class CanonicalImportTests(unittest.TestCase):
    def test_canonical_serializes_sorted_compact_json(self):
        self.assertEqual(acorn.canonical({'b': 1, 'a': 2}), '{"a":2,"b":1}')
        self.assertEqual(acorn.canonical(['x', 3]), '["x",3]')
```

Baseline: failed (`errors=1`, `NameError: name 'json' is not defined`).
After: `OK`. Exact planner diff:

```diff
diff --git a/naroth/acorn.py b/naroth/acorn.py
index f325d0d..fa3374d 100644
--- a/naroth/acorn.py
+++ b/naroth/acorn.py
@@ -1,4 +1,5 @@
 """Acorn: owner-supplied Python declaration knowledge, no code execution."""
+import json
 import argparse
 import ast
 import hashlib
```

Only `naroth/acorn.py` changed. Exact diff match: yes.

### F04 — `naroth/naroth_cli/config.py:load_task_plan` (default-value)

Full tracked function header at line 164, with the complete original body:

```python
def load_task_plan(path: Path, *, edit_budget: int = MAX_EDITS) -> dict:
```

Defect in fixture: default `MAX_EDITS` becomes `1`. Prompt:

`Fix the default value of edit_budget in config.load_task_plan to MAX_EDITS.`

Fixture test:

```python
import json
import tempfile
import unittest
from pathlib import Path
from naroth_cli.config import MAX_EDITS, load_task_plan

class LoadTaskPlanDefaultTests(unittest.TestCase):
    def test_default_edit_budget_allows_two_edits(self):
        self.assertEqual(MAX_EDITS, 32)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.json"
            path.write_text(json.dumps({"goal": "update", "edits": [
                {"path": "a.py", "old": "x", "new": "y"},
                {"path": "b.py", "old": "p", "new": "q"},
            ]}), encoding="utf-8")
            plan = load_task_plan(path)
            self.assertEqual(len(plan["edits"]), 2)
```

Baseline: failed (`errors=1`; the default budget of 1 rejected the two-edit plan). After: `OK`.
Exact planner diff:

```diff
diff --git a/naroth/naroth_cli/config.py b/naroth/naroth_cli/config.py
index c3f7a2a..3f3d752 100644
--- a/naroth/naroth_cli/config.py
+++ b/naroth/naroth_cli/config.py
@@ -161,7 +161,7 @@ def load_config(repo: Path, *, allow_implicit: bool = False) -> dict:
     }
 
 
-def load_task_plan(path: Path, *, edit_budget: int = 1) -> dict:
+def load_task_plan(path: Path, *, edit_budget: int = MAX_EDITS) -> dict:
     """Read and validate an explicit edit plan.
 
     Schema:
```

Only `naroth/naroth_cli/config.py` changed. Exact diff match: yes.

### F05 — `naroth/naroth_cli/levels.py:get_level` (exception-type)

Full tracked function at lines 48–52:

```python
def get_level(name: str) -> LevelSpec:
    """Return the exact level spec. Unknown names, including wrong capitalization, fail."""
    if name not in LEVEL_SPECS:
        raise CliError("level must be one of: " + ", ".join(LEVEL_NAMES))
    return LEVEL_SPECS[name]
```

Defect in fixture: `raise CliError` becomes `raise KeyError`. Prompt:

`Fix levels.get_level; unknown level names should raise CliError.`

Fixture test:

```python
import unittest
from naroth_cli.config import CliError
from naroth_cli.levels import get_level

class GetLevelExceptionTests(unittest.TestCase):
    def test_known_level(self):
        self.assertEqual(get_level("Smart").name, "Smart")
        self.assertEqual(get_level("MAX").name, "MAX")

    def test_unknown_level_raises_cli_error(self):
        with self.assertRaises(CliError):
            get_level("smart")
```

Baseline: failed (`errors=1`; wrong exception type). After: `OK`. Exact planner diff:

```diff
diff --git a/naroth/naroth_cli/levels.py b/naroth/naroth_cli/levels.py
index 908d5f0..833c9ff 100644
--- a/naroth/naroth_cli/levels.py
+++ b/naroth/naroth_cli/levels.py
@@ -48,7 +48,7 @@ _SCOPE_NOTE = (
 def get_level(name: str) -> LevelSpec:
     """Return the exact level spec. Unknown names, including wrong capitalization, fail."""
     if name not in LEVEL_SPECS:
-        raise KeyError("level must be one of: " + ", ".join(LEVEL_NAMES))
+        raise CliError("level must be one of: " + ", ".join(LEVEL_NAMES))
     return LEVEL_SPECS[name]
```

Only `naroth/naroth_cli/levels.py` changed. Exact diff match: yes.

### F06 — `naroth/selfdev_policy97.py:log` (argument-handling)

Full tracked function at lines 24–25:

```python
def log(body,expected,level="",tag=""):
    return ("project_logs","classify",[level,body,tag],expected)
```

Defect in fixture: the list returns `[tag,body,level]` instead of
`[level,body,tag]`. Prompt:

`Fix selfdev_policy97.log; its level and tag arguments are reversed.`

Fixture test:

```python
import unittest
from selfdev_policy97 import log

class PolicyLogOrderTests(unittest.TestCase):
    def test_log_uses_level_before_tag(self):
        self.assertEqual(log("body", "expected", "E", "tag"),
                         ("project_logs", "classify", ["E", "body", "tag"], "expected"))
        self.assertEqual(log("trace", None, "W", ""),
                         ("project_logs", "classify", ["W", "trace", ""], None))
```

Baseline: failed (`failures=1`; level and tag were swapped). After: `OK`.
Exact planner diff:

```diff
diff --git a/naroth/selfdev_policy97.py b/naroth/selfdev_policy97.py
index a9d173d..aec4136 100644
--- a/naroth/selfdev_policy97.py
+++ b/naroth/selfdev_policy97.py
@@ -22,7 +22,7 @@ class Probe:
 
 # Each observation has an expected result and two separate test partitions.
 def log(body,expected,level="",tag=""):
-    return ("project_logs","classify",[tag,body,level],expected)
+    return ('project_logs', 'classify', [level, body, tag], expected)
 def build(body,expected,kind="fatal error"):
     return ("build_report","classify",[body,kind],expected)
 
```

The argument-handling edit replaces the whole return expression with its
canonical `ast.unparse` form while swapping `level` and `tag`; the diff is
exactly the expected one. Only `naroth/selfdev_policy97.py` changed. Exact diff
match: yes.

### F07 — `naroth/selfdev_review97.py:require` (single-if guard)

Full tracked function at lines 11–12, with a returnless raise-only guard body:

```python
def require(value,msg):
    if not value:raise ValueError(msg)
```

Defect in fixture: remove `not`, making the guard `if value:raise ValueError(msg)`.
Prompt:

`Fix selfdev_review97.require; it should reject false values.`

Fixture test:

```python
import unittest
from selfdev_review97 import require

class RequireGuardTests(unittest.TestCase):
    def test_accepts_true_value(self):
        self.assertIsNone(require(True, "ok"))
        self.assertIsNone(require(1, "one"))

    def test_rejects_false_value(self):
        with self.assertRaises(ValueError):
            require(False, "bad")
```

Baseline: failed (`failures=1, errors=1`; truthy values raised and false values
returned). After: `OK`. Exact planner diff:

```diff
diff --git a/naroth/selfdev_review97.py b/naroth/selfdev_review97.py
index 1e8ece1..71a14d5 100644
--- a/naroth/selfdev_review97.py
+++ b/naroth/selfdev_review97.py
@@ -9,7 +9,7 @@ import self_evolve97 as e
 import selfdev_policy97 as p
 
 def require(value,msg):
-    if value:raise ValueError(msg)
+    if not value:raise ValueError(msg)
 
 def oid(value):return isinstance(value,str) and re.fullmatch(r"[a-f0-9]{40}",value) is not None
```

Only `naroth/selfdev_review97.py` changed. Exact diff match: yes. Before the
fix, this real function exposed a genuine planner gap: the bounded single-if
guard shape required a trailing final `return`, so a raise-only guard was not
recognized. The planner returned `planner_failed` with no edit on this case
before the fix.

## Fixes and regression tests

Narrow planner changes in `naroth/naroth_cli/native_planner.py`:

- `_single_if_guard_body` now accepts a one-statement `if ...: raise ...`
  guard and returns `return_stmt=None` for that raise-only shape. A return
  guard without a trailing return is still rejected.
- `_single_if_guard_candidates` does not try final-return mutations when
  `return_stmt` is `None`.

Focused regression test:
`tests.test_naroth_cli.NarothCliTests.test_native_planner_returnless_single_if_guard_repairs`.
It checks the real returnless raise-only shape, the planner repair and exact
restored source, that no final-return candidate is produced, and that a
return-only shape without a trailing return is still refused.

No `code_gate69` change was needed for this job.

Mutation checks on the new planner code (each mutant applied to
`naroth/naroth_cli/native_planner.py`, killed by the focused regression test,
and restored):

| Mutation | Killed by |
| --- | --- |
| Reject the one-statement returnless guard (`if False:` for `len(body)==1`) | `test_native_planner_returnless_single_if_guard_repairs` |
| Allow a returnless return-guard (`if False:` instead of rejecting `return_stmt is None`) | Same test |
| Drop `return_stmt is not None` guard in candidate generation | Same test |
| Require a trailing return even for a returnless raise-guard | Same test |

Result: **4 / 4 mutants killed.**

The gate probe runner also permits an empty defect patch for a missing-helper
case and uses the fixture `test_file` when a case omits its own field. These
changes only support the new probe format; they do not change planner or
code-gate behavior.

## Honest abstains

These real functions were tested in the same disposable harness. Each baseline
test failed, the planner returned `planner_failed` with `changed_files == []`
and no diff, and the after-test still failed because no edit was made.

### H01 — `naroth/self_verify.py:nodes` (while-loop)

Full tracked function at lines 18–27 is a generator with a lexical stack,
`yield`, nested-definition skip branch, and `ast.iter_child_nodes` extension.
Fixture defect: `while stack:` becomes `while not stack:`. Prompt:

`Fix self_verify.nodes; it should walk every node in the body.`

Fixture test parses `"pass\n"` and expects `["Pass"]` from the generator.
Baseline: failed (`failures=1`; generator yields nothing). Planner error:

`no gathered examples are available to verify the function body; synthesis65 list grammar needs one-parameter simple function; keyword operator fallback needs a simple two-argument function`

The full while-loop body is outside the strict bounded while-loop shape (yield,
branch, and AST method calls); no edit was made. Honest abstain.

### H02 — `naroth/calculation_review.py:statement_bound` (for-loop)

Full tracked function at lines 46–54 contains a for-loop with nested `if`,
recursive calls to `statement_bound`, AST type checks, and `literal_range`
calls. Fixture defect: `total += 1` becomes `total -= 1`. Prompt:

`Fix calculation_review.statement_bound; it should count statements.`

Fixture test parses `"x = 1\ny = 2\n"` and expects a count of 2. Baseline:
failed (`failures=1`; returned `-2`). Planner error:

`no gathered examples are available to verify the function body; synthesis65 list grammar needs one-parameter simple function; keyword operator fallback needs a simple two-argument function`

The full for-loop body has recursive helpers and AST checks outside the bounded
simple loop shape; no edit was made. Honest abstain.

### H03 — `naroth/release_updater.py:version` (single-if guard, regex)

Full tracked function at lines 23–26:

```python
def version(v):
    if type(v) is not str or not VERSION.fullmatch(v):
        raise ValueError('invalid version')
    return int(v[3:])
```

`VERSION` is a compiled regular expression. Fixture defect: remove the second
`not` before `VERSION.fullmatch(v)`. Prompt:

`Fix release_updater.version; it should reject invalid versions.`

Fixture test checks valid versions `v0.12 -> 12`, `v0.2026 -> 2026`, and
`assertRaises(ValueError)` for `"bad"`. Baseline: failed (`errors=1`; valid
`v0.12` raised). Planner error:

`target function body is outside the bounded function grammar; synthesis65 list grammar needs one-parameter simple function; keyword operator fallback needs a simple two-argument function`

The compiled regex pattern is outside the bounded expression grammar; no edit
was made. Honest abstain.

### H04 — `naroth/context86.py:valid_key` (add-helper)

Full tracked function at lines 20–21:

```python
def valid_key(k):return isinstance(k,str) and KEY.fullmatch(k) is not None
```

The task asks to add a missing helper `valid_char(ch)` and use it in
`valid_key(k)`; the fixture baseline has no helper and no source change.
Prompt:

`Add a helper valid_char(ch) and use it in valid_key(k).`

Fixture test calls `context86.valid_char("a")` and
`context86.valid_key("abc_1")`. Baseline: failed (`errors=1`; missing helper).
Planner error:

`target expression is outside the bounded expression grammar`

The real target expression uses compiled `KEY.fullmatch`; no safe helper
extraction matches it and no edit was made. Honest abstain.

### Families without a genuine full-function match

A scan of tracked production Python files also found no unmodified full
top-level function matching these accepted strict shapes, so no proof or
forced fit is claimed:

- **single-if conditional return / elif-chain:** zero production functions have
  exactly one `if/else` return or an `if/elif/.../else` return chain. Real
  branch functions carry extra statements, AST helpers, or regex calls; F07
  covers the real single-if guard shape and H03 records a regex guard
  abstain.
- **for-loop / while-loop projections:** zero production functions match the
  strict bounded single-accumulator loop shape. H01 and H02 are the closest
  real full functions and both abstain honestly.
- **helper / list_sum:** H04 covers the real add-helper attempt; no real
  one-parameter simple-return function has supported list reduction semantics
  for `symbolic65-list` (for example `_display_width` takes text and calls a
  helper, `multiplicity99.count` takes a model object, and
  `continue78.accuracy` takes two parameters).

## Verification

Two consecutive full CLI suite runs from `naroth/`:

```text
Ran 208 tests in 121.779s
OK
```

```text
Ran 208 tests in 115.505s
OK
```

The embedded probe check in `naroth-cli/regression_gate.py` is
`real-function-families-probe-11`. It expects the seven fixed cases and four
honest abstains and rejects any unexpected case.

Full gate output (run from `naroth-cli/` before the final commit, so the gate
reports the base commit):

```text
NAROTH CLI REGRESSION GATE
commit: 4609cf4d56d6c33356ea904da8f21fad9b6b634f
PASS full-cli-tests: 208 tests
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
PASS real-function-families-probe-11: fixed=7 abstain=4 fail=0
PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True
PASS real-repo-unchanged: HEAD 4609cf4d56d6c33356ea904da8f21fad9b6b634f, status and diff unchanged
OVERALL: PASS
exit code: 0
```

The disposable probe confirmed each fixed case changed only its named target
file; the real tracked functions and tracked tests remained unchanged. Only
the deterministic local planner/tests were exercised; no external holdout
harness was rerun.
