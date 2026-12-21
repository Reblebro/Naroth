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

---

# Real unmodified-function family probe — batch 12

Base commit: `2d07fbed0055323f1b0918be9b13603cf91e5700` (`work/laptop-coding-cli`)

Batch 12 uses eight fresh full tracked functions from modules not named in the
earlier CLI repair docs or tests. This environment has no `torch`, so every
chosen module imports with only the standard library and local pure modules.
No tracked function or test file was modified. Each case starts in a
disposable tracked-worktree copy, injects one small defect, writes a literal
`unittest` file, runs the baseline (must fail), runs the planner through
`./bin/naroth run --repo <copy> --task "<prompt>" --level Smart --allow-tests --plain --json`,
and checks the after-test and exact planner diff.

The fixture `.naroth.json` uses:

```json
{"test":["env","PYTHONPATH=naroth","python3","-B","-m","unittest","-q","probe_real_function_families_batch12_test.py"]}
```

The embedded tracked probe in `naroth-cli/regression_gate.py` is
`real-function-families-batch12-probe-8`. Every fixed case carries literal
`expected_edit` and `forbidden_edit` line assertions in addition to the exact
diff shown below. The probe expects all eight fixed cases and zero abstains.

## Batch 12 results

**8 fixed / 0 honest abstain / 0 fail.**

| ID | Tracked file and full function | Family | Planner result | Baseline test | After test | Outcome |
| --- | --- | --- | --- | --- | --- | --- |
| F01 | `naroth/crash_frames.py:compare_runs` | rename-function | `rename-function` | failed (`errors=1`) | `OK` | fixed |
| F02 | `naroth/self_plan.py:digest` | missing-import | `missing-import` | failed (`errors=1`) | `OK` | fixed |
| F03 | `naroth/self_review.py:encode` | missing-import | `missing-import` | failed (`errors=1`) | `OK` | fixed |
| F04 | `naroth/collaboration_mailbox.py:unique` | exception-type | `exception-type` | failed (`errors=1`) | `OK` | fixed |
| F05 | `naroth/self_feedback.py:load` | exception-type | `exception-type` | failed (`errors=1`) | `OK` | fixed |
| F06 | `naroth/repair_review.py:matches` | boundary | `boundary-repair` | failed (`failures=2`) | `OK` | fixed |
| F07 | `naroth/exploration_chat.py:bounded_text` | default-value | `default-value` | failed (`errors=1`) | `OK` | fixed |
| F08 | `naroth/reference_transfer.py:split_pair` | rename-function | `rename-function` | failed (`errors=1`) | `OK` | fixed |

Covered repair kinds: rename-function (2), missing-import (2), exception-type
(2), boundary-repair (1), and default-value (1). No planner or code-gate code
change was needed for these eight cases; the existing planner produced every
exact edit. The only new gate code path is the embedded probe loader, covered
by the focused unit test and loader mutants below.

### F01 — `naroth/crash_frames.py:compare_runs` (rename-function)

Full tracked function at lines 137–148 is unchanged; the fixture renames the
definition and its only same-file call in `report()` to `legacy_compare_runs`.
Prompt: `Rename legacy_compare_runs() to compare_contiguous_runs() across the project.`
The fixture test checks unchanged/increased/absent/new run statuses and that
`legacy_compare_runs` is gone. Baseline: failed (`errors=1`). After: `OK`.
Exact planner diff:

```diff
diff --git a/naroth/crash_frames.py b/naroth/crash_frames.py
index b0038fb..6cfe23a 100644
--- a/naroth/crash_frames.py
+++ b/naroth/crash_frames.py
@@ -134,7 +134,7 @@ def compare(old,new):
     return rows


-def legacy_compare_runs(old,new):
+def compare_contiguous_runs(old,new):
     a = {r['id']:r for r in old['native_frames']['contiguous_frame_runs']}
     b = {r['id']:r for r in new['native_frames']['contiguous_frame_runs']}
     result = []
@@ -153,7 +153,7 @@ def report(current,previous=None):
     out=dict(format=FORMAT,release='0.49',scope='Native relative-PC frame observations and contiguous sequential-index runs only, not unique crashes, complete traces, stack-to-crash attribution or root cause. Interleaved or separated frames may split or mix runs. Exact module path, offset and optional build ID define identity; path changes or rebuilds may change identity. Missing build IDs do not prove equal binaries. Counts depend on log duration and configuration. Inspect excerpts before sharing. No source execution, editing or network requests.',current=now)
     if previous is not None:
         old=read(previous)
-        out.update(previous=old,comparison=logs.compare(old,now),frame_changes=compare(old,now),run_changes=legacy_compare_runs(old,now))
+        out.update(previous=old,comparison=logs.compare(old,now),frame_changes=compare(old,now),run_changes=compare_contiguous_runs(old,now))
     return out


```

Literal assertions: `expected_edit` = `'+def compare_contiguous_runs(old,new):'`;
`forbidden_edit` = `'+def compare_runs('`. Only `naroth/crash_frames.py`
changed. Exact diff match: yes.

### F02 — `naroth/self_plan.py:digest` (missing-import)

Full tracked function at lines 71–72:

```python
def digest(body):
    return hashlib.sha256(body.encode()).hexdigest()
```

The fixture removes `import hashlib`. Prompt:
`Fix self_plan.digest; hashlib is not imported.` The fixture test asserts two
literal SHA-256 digests. Baseline: failed (`errors=1`, `NameError`). After: `OK`.
Exact planner diff:

```diff
diff --git a/naroth/self_plan.py b/naroth/self_plan.py
index f12dfdb..1e6daa3 100644
--- a/naroth/self_plan.py
+++ b/naroth/self_plan.py
@@ -1,4 +1,5 @@
 """Revision-bound maintenance plans. Static evidence only; never executes tests or changes source."""
+import hashlib
 import argparse
 import ast
 from collections import deque
```

Literal assertions: `expected_edit` = `'+import hashlib'`; `forbidden_edit` =
`'+import hashlib\n import json'`. Only `naroth/self_plan.py` changed. Exact diff
match: yes.

### F03 — `naroth/self_review.py:encode` (missing-import)

Full tracked function at lines 25–26:

```python
def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
```

The fixture removes `import json`. Prompt: `Fix self_review.encode; json is not imported.`
The fixture test asserts compact sorted JSON literals. Baseline: failed
(`errors=1`, `NameError`). After: `OK`. Exact planner diff:

```diff
diff --git a/naroth/self_review.py b/naroth/self_review.py
index a1c0aa8..93d93ef 100644
--- a/naroth/self_review.py
+++ b/naroth/self_review.py
@@ -1,6 +1,7 @@
 """Read-only maintainability review of Seth's computational modules.
 No candidate execution, source edits, permission changes, or automatic upgrades.
 """
+import json
 import argparse
 import ast
 import hashlib
```

Literal assertions: `expected_edit` = `'+import json'`; `forbidden_edit` =
`'+import json\n import os'`. Only `naroth/self_review.py` changed. Exact diff
match: yes.

### F04 — `naroth/collaboration_mailbox.py:unique` (exception-type)

Full tracked function at lines 23–29:

```python
def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError('duplicate JSON key')
        result[k] = v
    return result
```

The fixture changes `raise ValueError` to `raise KeyError`. Prompt:
`Fix collaboration_mailbox.unique; duplicate JSON keys should raise ValueError.`
The fixture test checks unique pairs and `assertRaises(ValueError)` on duplicate
keys. Baseline: failed (`errors=1`). After: `OK`. Exact planner diff:

```diff
diff --git a/naroth/collaboration_mailbox.py b/naroth/collaboration_mailbox.py
index 2462b12..1c0e954 100644
--- a/naroth/collaboration_mailbox.py
+++ b/naroth/collaboration_mailbox.py
@@ -24,7 +24,7 @@ def unique(pairs):
     result = {}
     for k, v in pairs:
         if k in result:
-            raise KeyError('duplicate JSON key')
+            raise ValueError('duplicate JSON key')
         result[k] = v
     return result

```

Literal assertions: `expected_edit` = `"+            raise ValueError('duplicate JSON key')"`;
`forbidden_edit` = `"+            raise KeyError('duplicate JSON key')"`. Only
`naroth/collaboration_mailbox.py` changed. Exact diff match: yes.

### F05 — `naroth/self_feedback.py:load` (exception-type)

Full tracked function at lines 92–95:

```python
def load(path):
    with open(path,'rb') as f: raw=f.read(MAX_JSON+1)
    if len(raw)>MAX_JSON: raise ValueError('Review document exceeds size limit')
    return json.loads(raw.decode('utf-8'),object_pairs_hook=behavior.unique_pairs)
```

The fixture changes `raise ValueError` to `raise RuntimeError`. Prompt:
`Fix self_feedback.load; oversized review documents should raise ValueError.`
The fixture test loads a small JSON document and `assertRaises(ValueError)` for
a file one byte over `MAX_JSON`. Baseline: failed (`errors=1`). After: `OK`.
Exact planner diff:

```diff
diff --git a/naroth/self_feedback.py b/naroth/self_feedback.py
index 0749dc0..856f9f4 100644
--- a/naroth/self_feedback.py
+++ b/naroth/self_feedback.py
@@ -91,7 +91,7 @@ def archive(path, issued, reply):

 def load(path):
     with open(path,'rb') as f: raw=f.read(MAX_JSON+1)
-    if len(raw)>MAX_JSON: raise RuntimeError('Review document exceeds size limit')
+    if len(raw)>MAX_JSON: raise ValueError('Review document exceeds size limit')
     return json.loads(raw.decode('utf-8'),object_pairs_hook=behavior.unique_pairs)


```

Literal assertions: `expected_edit` = `"+    if len(raw)>MAX_JSON: raise ValueError('Review document exceeds size limit')"`;
`forbidden_edit` = `"+    if len(raw)>MAX_JSON: raise RuntimeError('Review document exceeds size limit')"`.
Only `naroth/self_feedback.py` changed. Exact diff match: yes.

### F06 — `naroth/repair_review.py:matches` (boundary)

Full tracked function at lines 45–46:

```python
def matches(result, expected):
    return 'value' in result and 'value' in expected and type(result['value']) is type(expected['value']) and result['value']==expected['value']
```

The fixture changes `==` to `!=`. Prompt:
`Fix the equality boundary in repair_review.matches.` The fixture test asserts
`assertTrue` for equal value/type pairs and `assertFalse` for different values,
different types, and a missing `value` key. Baseline: failed (`failures=2`).
After: `OK`. Exact planner diff (canonical `ast.unparse` boundary candidate):

```diff
diff --git a/naroth/repair_review.py b/naroth/repair_review.py
index eac658e..feba6cf 100644
--- a/naroth/repair_review.py
+++ b/naroth/repair_review.py
@@ -43,7 +43,7 @@ def evaluate(params, expr, args):
         return {'error':type(e).__name__}

 def matches(result, expected):
-    return 'value' in result and 'value' in expected and type(result['value']) is type(expected['value']) and result['value']!=expected['value']
+    return 'value' in result and 'value' in expected and (type(result['value']) is type(expected['value'])) and (result['value'] == expected['value'])

 def review(baseline, candidate, reference, function, axes):
     parsed=[behavior.parse_function(body,function) for body in (baseline,candidate,reference)]
```

Literal assertions: `expected_edit` = `"+    return 'value' in result and 'value' in expected and (type(result['value']) is type(expected['value'])) and (result['value'] == expected['value'])"`;
`forbidden_edit` = the same line with `'!='`. Only `naroth/repair_review.py`
changed. Exact diff match: yes.

### F07 — `naroth/exploration_chat.py:bounded_text` (default-value)

Full tracked function at lines 42–47:

```python
def bounded_text(value, limit=MAX_MESSAGE):
    if not isinstance(value, str) or not value.strip() or '\x00' in value:
        raise ValueError('invalid message')
    if len(value.encode('utf-8')) > limit:
        raise ValueError('message too large')
    return value
```

The fixture changes the default to `limit=100`. Prompt:
`Fix the default value of limit in exploration_chat.bounded_text to MAX_MESSAGE.`
The fixture test checks a `MAX_MESSAGE`-length value is accepted by default and
one extra character still raises `ValueError`. Baseline: failed (`errors=1`).
After: `OK`. Exact planner diff:

```diff
diff --git a/naroth/exploration_chat.py b/naroth/exploration_chat.py
index e6edf77..65855cf 100644
--- a/naroth/exploration_chat.py
+++ b/naroth/exploration_chat.py
@@ -39,7 +39,7 @@ def config_model():
     return name


-def bounded_text(value, limit=100):
+def bounded_text(value, limit=MAX_MESSAGE):
     if not isinstance(value, str) or not value.strip() or '\x00' in value:
         raise ValueError('invalid message')
     if len(value.encode('utf-8')) > limit:
```

Literal assertions: `expected_edit` = `'+def bounded_text(value, limit=MAX_MESSAGE):'`;
`forbidden_edit` = `'+def bounded_text(value, limit=100):'`. Only
`naroth/exploration_chat.py` changed. Exact diff match: yes.

### F08 — `naroth/reference_transfer.py:split_pair` (rename-function)

Full tracked function at lines 63–67; the fixture renames the definition and
its only same-file call in `resolve_pair()` to `legacy_split_pair`. Prompt:
`Rename legacy_split_pair() to partition_pair() across the project.` The fixture
test checks two-line splitting, rejection of a one-line prompt, and absence of
the legacy name. Baseline: failed (`errors=1`). After: `OK`. Exact planner diff:

```diff
diff --git a/naroth/reference_transfer.py b/naroth/reference_transfer.py
index cf13900..ba2cee4 100644
--- a/naroth/reference_transfer.py
+++ b/naroth/reference_transfer.py
@@ -60,7 +60,7 @@ def transfer(prompt,reference):
         return result,None
     except (SyntaxError,ValueError,RecursionError,TypeError,UnicodeError) as exc:return None,str(exc)

-def legacy_split_pair(prompt):
+def partition_pair(prompt):
     if not isinstance(prompt,str) or len(prompt.encode())>MAX_BYTES*2:return None
     lines=prompt.splitlines(keepends=True)
     if len(lines)<2 or not lines[0].startswith('def ') or not lines[1].startswith('def '):return None
@@ -68,7 +68,7 @@ def legacy_split_pair(prompt):

 def resolve_pair(prompt,tokens=48):
     if type(tokens)!=int or not 1<=tokens<=80:raise ValueError('tokens must be 1–80')
-    pair=legacy_split_pair(prompt)
+    pair=partition_pair(prompt)
     if pair is None:return dict(status='no_reference',completion=None,verified=False,reason='Expected reference followed by unfinished function')
     target,ref=pair
     return resolve_reference(target,ref,tokens)
```

Literal assertions: `expected_edit` = `'+def partition_pair(prompt):'`;
`forbidden_edit` = `'+def split_pair(prompt):'`. Only
`naroth/reference_transfer.py` changed. Exact diff match: yes.

## Batch 12 tests, mutants, and gate

Focused unit test added:
`tests.test_naroth_cli.NarothCliTests.test_real_function_families_batch12_probe_manifest`
loads the new gate probe through its new loader and asserts eight ids, eight
distinct fresh target modules, the family order, literal `expected_edit` and
`forbidden_edit` assertions, and the expected fixed/abstain manifest.

Mutation checks on the new probe-loader code path (each mutant applied to
`naroth-cli/regression_gate.py`, killed by the focused unit test, and restored):

| Mutation | Result |
| --- | --- |
| Return an empty probe object | killed |
| Drop the last probe case | killed |
| Remove `expected_edit` from every case | killed |

Result: **3 / 3 mutants killed.** No planner or code-gate production code was
changed in this batch.

Two consecutive full CLI suite runs from `naroth/`:

```text
Ran 211 tests in 119.864s
OK
```

```text
Ran 211 tests in 121.623s
OK
```

Full gate output (run from `naroth-cli/` before the final commit, so the gate
reports the base commit):

```text
NAROTH CLI REGRESSION GATE
commit: 2d07fbed0055323f1b0918be9b13603cf91e5700
PASS full-cli-tests: 211 tests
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
PASS equality-neighbor-probe-5: fixed=5 abstain=0 fail=0
PASS real-function-probe-4: fixed=4 abstain=0 fail=0
PASS real-function-families-probe-11: fixed=7 abstain=4 fail=0
PASS real-function-families-batch12-probe-8: fixed=8 abstain=0 fail=0
PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True
PASS real-repo-unchanged: HEAD 2d07fbed0055323f1b0918be9b13603cf91e5700, status and diff unchanged
OVERALL: PASS
exit code: 0
```

Helper, list-sum, argument-handling, single-if guard, for-loop, and while-loop
families were not forced onto these eight fresh functions. A scan of the fresh
pure-stdlib modules found only two simple-return expressions inside the bounded
`code_gate69` grammar (`repair_review.matches`, used for boundary-repair, and
`synthesis.typed`); no fresh pure module had a bounded helper/list-sum/argument
target, a bounded guard body, or a full function matching the strict for/while
shape. The earlier batch already records honest abstains for those strict
shapes. No external holdout harness was rerun; only the deterministic local
planner, unit suite, and regression gate were exercised.

## Batch 13 — fresh real functions for the remaining six families

Batch 13 targeted the repair families not forced by batch 12: helper,
list-sum/list reduction, argument order, single-if guard, for-loop, and
while-loop. It used fresh real tracked functions from modules not yet used as
probe targets, with no planner or code-gate production change. The fresh
fixture `.naroth.json` is:

```json
{"test":["env","PYTHONPATH=naroth:ios-companion","python3","-B","-m","unittest","-q","probe_real_function_families_batch13_test.py"]}
```

The embedded tracked probe in `naroth-cli/regression_gate.py` is
`real-function-families-batch13-probe-6`. All six cases carry literal
`expected_edit` and `forbidden_edit` values, and the focused manifest test
checks their exact literal values. The probe expects one fixed case (`A01`)
and five honest abstains (`H01`, `L01`, `G01`, `F01`, `W01`).

### Method and files checked

An AST scan covered all 181 tracked non-test production Python files (295
tracked Python files total, excluding tests and the gate), applying the
planner shape checks (`_simple_return`, `_try_symbolic65` one-parameter shape,
`_helper_candidates` substitution, `_for_loop_body`, `_while_loop_body`, and
`_single_if_guard_body`) plus import checks on the fresh modules. The
repository has no `torch` or `numpy`, so modules that import `torch` cannot be
run as real behavior tests.

- **helper:** no fresh function had an expression matching a substitution of `_helper_candidates`; checked fresh modules/files `naroth/synthesis.py`, `naroth/dialogue85.py`, `naroth/native_repair94.py`, `naroth/native_repair95.py`, `naroth/parallel_train75.py`, `naroth/multiplicity99.py`, `naroth/native_repair93.py`, `naroth/native_growth73.py`, `naroth/praxis100.py`, `naroth/self_evolve97.py`, `naroth/self_develop96.py`, `naroth/context80.py`, `naroth/transfer79.py`, `ios-companion/server.py`, `ios-companion/monitor.py`, and `ios-companion/updater.py`. `naroth/synthesis.py:typed` is the fresh importable bounded simple-return attempt below.
- **list-sum/list reduction:** no fresh importable one-parameter simple-return function has supported list-reduction semantics for `symbolic65-list`. Checked `naroth/synthesis.py:typed` (returns typed `(type, value)` pairs), `naroth/self_evolve97.py:all_results` (list collector, attempted below), `naroth/multiplicity99.py:count` (takes a model object; module imports `torch`), `naroth/native_growth73.py:count` (takes a model object; imports `torch`), `naroth/continue78.py:accuracy` (two parameters; imports `torch`), `naroth/dialogue85.py:rank` and `prompt_text` (imports `torch`), `naroth/native_repair94.py`, `naroth/native_repair95.py`, `naroth/parallel_train75.py`, `naroth/praxis100.py`, `ios-companion/server.py`, `ios-companion/monitor.py`, and `ios-companion/updater.py`.
- **argument order:** `ios-companion/server.py:bounded_int` is a fresh pure two-parameter simple-return function and was repaired exactly. Other fresh two-parameter candidates such as `naroth/native_repair94.py:batches` and `naroth/naroth_cli/native_planner.py` helpers either import `torch`, exceed planner safety limits, or need not apply here.
- **single-if guard:** the strict valid guard shape exists only in `naroth/multiplicity99.py:require` and `naroth/native_repair95.py:bounded`, whose modules import `torch` and cannot be tested here. Fresh importable guard-shaped candidates `naroth/code_gate69.py:_docstring_body` (attempted below) and `naroth/naroth_cli/native_planner.py:_example_value_equal` (outside the bounded body grammar; scan also skips the oversized planner file) do not fit. Files checked also included `naroth/release_updater.py` (compiled regex guard), `naroth/selfdev_review97.py` (prior batch target), and all other non-test modules from the scan.
- **for-loop:** zero tracked non-test production functions match the strict `_for_loop_body` planner shape. Fresh loop-containing candidates checked were `naroth/hardware.py:memory_values` (attempted below), `naroth/hardware.py:power_sources`, `ios-companion/monitor.py:validate_phone`, `ios-companion/server.py:projects_snapshot`, `naroth/runtime_profile.py:digest`, `naroth/speed_benchmark11.py:median`, and `naroth/self_verify.py:nodes` (prior while-loop abstain).
- **while-loop:** zero tracked non-test production functions match the strict `_while_loop_body` planner shape. Fresh while-loop candidates checked were `naroth/naroth_cli/full_access.py:_has_symlink_component` (attempted below), `naroth/hardware.py:inventory`, `naroth/workflow.py:watch`, and `naroth/self_verify.py:nodes`.

### Results

**1 fixed exact / 5 honest abstain / 0 fail.**

| ID | Fresh tracked target | Family | Planner outcome | Baseline test | After test |
| --- | --- | --- | --- | --- | --- |
| H01 | `naroth/synthesis.py:typed` | helper | `planner_failed` (`planner step budget exhausted` in `add-helper`) | failed (`errors=1`; missing helper) | still failed, no edit |
| L01 | `naroth/self_evolve97.py:all_results` | list-sum | `planner_failed` (synthesis65 unverified; evaluation failed on a gathered example) | failed (`failures=1`) | still failed, no edit |
| A01 | `ios-companion/server.py:bounded_int` | argument-order | `argument-handling` (1 step) | failed (`failures=1`) | `OK` |
| G01 | `naroth/code_gate69.py:_docstring_body` | single-if-guard | `planner_failed` (target body outside bounded grammar) | failed (`failures=1`) | still failed, no edit |
| F01 | `naroth/hardware.py:memory_values` | for-loop | `planner_failed` (target body outside bounded grammar) | failed (`failures=1`) | still failed, no edit |
| W01 | `naroth/naroth_cli/full_access.py:_has_symlink_component` | while-loop | `planner_failed` (target body outside bounded grammar) | failed (`failures=1`) | still failed, no edit |

For abstain cases the CLI returns `planner_failed`, `changed_files == []`, and an
empty diff; the fixture defects remain in the disposable copy, so the after-test
still fails. The baseline failure for each case was also confirmed directly with
the configured `unittest` command before the CLI attempt.

### H01 — `naroth/synthesis.py:typed` (helper, honest abstain)

Full tracked function at lines 30–32:

```python
def typed(values):
    # Python bool and int compare equal, but the behavior evaluator distinguishes them.
    return tuple((type(x),x) for x in values)
```

No source defect patch; the fixture test calls the missing helper
`count_values([1, 2, 3])` and `count_values([])`. Prompt:
`Add a helper function count_values(values) and use it in typed(values).`
Baseline fails with `errors=1` (missing helper). The planner enters
`add-helper`, gathers helper examples, tries the bounded helper expression
candidates within the 8-step budget, and returns `planner step budget
exhausted` with no edit because no helper candidate substitutes to the target
tuple-typed expression. Planner diff: empty. Literal probe assertions:
`expected_edit = '+def count_values(values):'`;
`forbidden_edit = '+def count_values(values):\n+    return sum(values)'`.

### L01 — `naroth/self_evolve97.py:all_results` (list-sum/list, honest abstain)

Full tracked function at lines 97–98:

```python
def all_results(obs):
    return [obs["regression"],*obs["public"].values(),*obs["heldout"].values()]
```

Fixture defect: change `*obs["public"].values()` to `*obs["public"].keys()`.
Prompt: `Fix self_evolve97.all_results; return all values in obs.` The literal
test calls the real function with a mixed observation dictionary and expects
`["r", 1, 2, 3]`. Baseline fails (`failures=1`; collected keys instead of
values). Planner error:

`no safe candidate expression matched the available examples within the step budget; synthesis65 program is unverified: synthesis65 evaluation failed on a gathered example; keyword operator fallback needs a simple two-argument function`

Planner diff: empty. Literal probe assertions:
`expected_edit = '+    return [obs["regression"],*obs["public"].values(),*obs["heldout"].values()]'`;
`forbidden_edit = '+    return [obs["regression"],*obs["public"].keys(),*obs["heldout"].values()]'`.
No fresh real one-parameter simple-return list-reduction function exists; this
fresh list-collector attempt abstains safely.

### A01 — `ios-companion/server.py:bounded_int` (argument-order, fixed exact)

Full tracked function at lines 128–129:

```python
def bounded_int(value, max_value=2**31 - 1):
    return value if type(value) is int and 0 <= value <= max_value else None
```

Fixture defect swaps the two argument names in the return expression:

```diff
-    return value if type(value) is int and 0 <= value <= max_value else None
+    return max_value if type(max_value) is int and 0 <= max_value <= value else None
```

Prompt: `Fix server.bounded_int; swap the arguments back.` Fixture test uses
direct imports (`from server import bounded_int`) with literal bounds examples
`bounded_int(5, 10) == 5`, `bounded_int(11, 10) is None`,
`bounded_int(-1, 10) is None`, and `bounded_int(True, 10) is None`.
Baseline fails (`failures=1`); after the planner edit the test passes (`OK`).
The planner uses `argument-handling` in 1 step and changes only
`ios-companion/server.py`. Exact planner diff:

```diff
diff --git a/ios-companion/server.py b/ios-companion/server.py
index 8476e66..9d670e3 100644
--- a/ios-companion/server.py
+++ b/ios-companion/server.py
@@ -126,7 +126,7 @@ def bounded_document(path: Path, limit=128 * 1024):


def bounded_int(value, max_value=2**31 - 1):
-    return max_value if type(max_value) is int and 0 <= max_value <= value else None
+    return value if type(value) is int and 0 <= value <= max_value else None


def project_summary(project, folder=None, now=None):
```

Literal probe assertions:
`expected_edit = '+    return value if type(value) is int and 0 <= value <= max_value else None'`;
`forbidden_edit = '+    return max_value if type(max_value) is int and 0 <= max_value <= value else None'`.
Exact diff match: yes.

### G01 — `naroth/code_gate69.py:_docstring_body` (single-if guard, honest abstain)

Full tracked function at lines 408–412:

```python
def _docstring_body(body):
    if (body and isinstance(body[0],ast.Expr) and isinstance(body[0].value,ast.Constant)
            and type(body[0].value.value) is str and len(body[0].value.value)<=MAX_TEXT):
        return body[1:]
    return body
```

Fixture defect changes `return body[1:]` to `return body[2:]`. Prompt:
`Fix the guard in code_gate69._docstring_body.` The literal test exercises a
real parsed docstring body plus `_docstring_body([]) == []` so the planner has
one constant gathered example. Baseline fails (`failures=1`); planner error
includes `target function body is outside the bounded function grammar`.
Planner diff: empty. Literal probe assertions:
`expected_edit = '+        return body[1:]'`;
`forbidden_edit = '+        return body[2:]'`.

### F01 — `naroth/hardware.py:memory_values` (for-loop, honest abstain)

Full tracked function at lines 16–26:

```python
def memory_values(text):
    values={}
    for line in (text or '').splitlines():
        fields=line.split()
        if len(fields)>=2 and fields[0] in ('MemTotal:','MemAvailable:'):
            try:
                n=int(fields[1])
            except ValueError:
                continue
            if n>=0:values[fields[0][:-1]]=n*1024
    return values
```

Fixture defect changes the byte factor `n*1024` to `n*512`. Prompt:
`Fix hardware.memory_values; it should convert meminfo values to bytes.` The
literal test passes `"MemTotal: 2048 kB\nMemAvailable: 1024 kB\nSwapTotal: 0 kB\n"`
and expects the two byte values. Baseline fails (`failures=1`); planner error
includes `target function body is outside the bounded function grammar`.
Planner diff: empty. Literal probe assertions:
`expected_edit = '+            if n>=0:values[fields[0][:-1]]=n*1024'`;
`forbidden_edit = '+            if n>=0:values[fields[0][:-1]]=n*512'`.

### W01 — `naroth/naroth_cli/full_access.py:_has_symlink_component` (while-loop, honest abstain)

Full tracked function at lines 20–32:

```python
def _has_symlink_component(path: Path) -> bool:
    """Return True when the path or any parent directory is a symlink."""
    current = Path(os.path.abspath(str(path)))
    while True:
        try:
            if current.is_symlink():
                return True
        except OSError:
            return True
        parent = current.parent
        if parent == current:
            return False
        current = parent
```

Fixture defect changes the symlink branch `return True` to `return False`.
Prompt: `Fix the while loop in naroth_cli.full_access._has_symlink_component so it detects symlinks.`
The literal test creates a real temporary symlink to a directory, checks the
linked child is detected, checks a real path is accepted, and adds a constant
`"/"` example. Baseline fails (`failures=1`); planner error includes
`target function body is outside the bounded function grammar`. Planner diff:
empty. Literal probe assertions:
`expected_edit = '+                return True'`;
`forbidden_edit = '+                return False'`.

### Tests, mutants, and unverified scope

`naroth/tests/test_naroth_cli.py` adds
`test_real_function_families_batch13_probe_manifest`, which loads the new
probe through `_real_function_families_batch13_probe_data()` and asserts the
six ids, six distinct fresh targets, family order, exact literal
`expected_edit` and `forbidden_edit` lists, patch/test literals, and expected
fixed/abstain manifest.

Mutation checks on the new probe-loader code path (each mutant applied to
`naroth-cli/regression_gate.py`, killed by the focused unit test, and restored):

| Mutation | Result |
| --- | --- |
| Return an empty probe object | killed |
| Drop the last probe case | killed |
| Remove `expected_edit` from every case | killed |

Result: **3 / 3 mutants killed.** No planner or code-gate production code was
changed in this batch. Two consecutive full CLI suite runs from `naroth/`:

```text
Ran 212 tests in 119.395s
OK
```

```text
Ran 212 tests in 119.243s
OK
```

No external holdout harness or torch-dependent behavior tests were run;
torch/numpy are not installed. The abstain cases record a literal target
`expected_edit` for audit, but the CLI produced no edit and no after pass,
because the planner safely abstained. Full gate output (run from
`naroth-cli/` before the final commit, so the gate reports the base commit):

```text
NAROTH CLI REGRESSION GATE
commit: 436142e25ff84d4a31cdd7f87431134bf8498f1a
PASS full-cli-tests: 212 tests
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
PASS equality-neighbor-probe-5: fixed=5 abstain=0 fail=0
PASS real-function-probe-4: fixed=4 abstain=0 fail=0
PASS real-function-families-probe-11: fixed=7 abstain=4 fail=0
PASS real-function-families-batch12-probe-8: fixed=8 abstain=0 fail=0
PASS real-function-families-batch13-probe-6: fixed=1 abstain=5 fail=0
PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True
PASS real-repo-unchanged: HEAD 436142e25ff84d4a31cdd7f87431134bf8498f1a, status and diff unchanged
OVERALL: PASS
exit code: 0
```

## Batch 14 — closing the five batch-13 planner gaps

Batch 13 exposed five real planner limits (one exact abstain per family). This
batch fixes those bounded planner paths on the same branch and adds fresh
real-function probes for all five. The wrong-edit checks are unchanged:
fixed cases require `changed_files == [target]`, baseline failed, after passed,
an exact literal `expected_edit` in the diff, and no literal `forbidden_edit`.

### Production changes and bounds

- `naroth/code_gate69.py`: the bounded expression evaluator now accepts
  `html.escape(str, quote=<bool>)` (boolean keyword only; any other keyword,
  non-bool value, extra argument, or shadowed `html` name is refused), plus
  bounded `dict`, `Counter`, and `deque` constructors, tuple comprehension and
  loop bindings, single-clause dict comprehensions, subscript assignment and
  augmented assignment, `.items()`, `.values()`, `.append()`, `.popleft()`, and
  append-only expression statements. Values are deep-copied on function entry.
  Module-local exception names can be supplied through `extra_exceptions` to
  validation and verification; all other grammar refusals remain in place.
- `naroth/naroth_cli/native_planner.py`: `add-helper` now extracts a verifiable
  helper body when the target expression is a one-parameter call argument
  mapping (and still refuses expressions outside the bounded grammar).
  `_statement_candidates` adds bounded augmented-assignment operator
  neighbours and unwraps a negated while condition. Sequential raise guards
  plus a final return are routed through a new `_guard_chain_*` path limited to
  three guards, with boundary-pinned condition candidates, per-case condition
  outcomes, and module-local exception names passed through validation and
  verification.

### Real-function probe results

All five functions are unmodified Naroth module functions. `wiki`,
`report_bridge`, and `naroth_cli.core` are modules not used by earlier probes;
`naroth_cli.theme` and `self_plan` had appeared in earlier probes for other
functions, but `_render_ansi_range` and `impact` were fresh and unmodified.
Each case ran in a disposable copy with fixture tests written to a fresh
`probe_real_function_families_batch14_test.py`:

| ID | Family | Target | Fixture defect / prompt | Planner result | Exact expected edit |
| --- | --- | --- | --- | --- | --- |
| H01 | `add-helper` | `naroth/wiki.py:esc` | Empty patch; prompt: add helper `escape_text(text)` and use it in `esc(s)` | `add-helper`, 1 step; helper body `html.escape(str(text), quote=True)` | `+def esc(s):return escape_text(s)` |
| L01 | list-sum / loop accumulation | `naroth/report_bridge.py:summary` | `+=` changed to `-=`; prompt: group counts should be added to each kind | `example-repair`, 1 step; expression `counts[g['kind']] += g['count']` | `+        counts[g['kind']] += g['count']` |
| G01 | single-if guard chain | `naroth/naroth_cli/core.py:_validate_task_text` | `or` changed to `and`; prompt: reject NUL characters | `example-repair`, 1 step; exact two-guard repair | `+    if len(task) > 4000 or '\x00' in task:` |
| F01 | for-loop body | `naroth/naroth_cli/theme.py:_render_ansi_range` | `>` changed to `<`; prompt: include prefixes only after the first visible character | `example-repair`, 5 steps; evidence expression `index > start` | `+        if index > start:` |
| W01 | while-loop body | `naroth/self_plan.py:impact` | `while queue:` changed to `while not queue:`; prompt: traverse the reverse graph while the queue is nonempty | `example-repair`, 1 step; evidence expression `queue` | `+    while queue:` |

Forbidden literal neighbours pinned by the probe: H01
`+    return html.escape(str(text), quote=False)`; L01
`+        counts[g['kind']] *= g['count']`; G01
`+    if len(task) >= 4000 or '\x00' in task:`; F01
`+        if index >= start:`; W01 `+    while len(queue):`.

Result for `real-function-families-batch14-probe-5`: **fixed=5, abstain=0,
fail=0**. Every case had baseline failed, after passed, changed only its target
file, and produced its exact expected edit without the forbidden neighbour.

### Focused tests and boundaries

`naroth/tests/test_naroth_cli.py` adds five focused tests and one manifest
test:

- `test_native_planner_batch14_helper_html_escape_and_grammar_bounds`: pins
  exact helper body and one-step extraction, `quote=True` and `quote=False`
  outputs, refusal of non-bool `quote=1` and extra keywords, and refusal of an
  outside-grammar target expression (`chr(60)`) with no edit.
- `test_native_planner_batch14_list_accumulation_and_grammar_bounds`: pins
  repeated-kind accumulation (2 + 3 = 5), empty groups, exact augmented
  assignment edit, and grammar refusal of `**=` and nested dict-comprehension
  generators.
- `test_native_planner_batch14_guard_chain_and_exception_bounds`: pins the
  two-guard exact edit, accepted 4000/3999 lengths, rejected 4001/NUL/empty/
  non-str inputs, three-guard neighbour accepted versus four-guard limit
  refused, and module exception validation only with `extra_exceptions`.
- `test_native_planner_batch14_for_loop_range_and_grammar_bounds`: pins the
  range loop repair with middle, tail, empty, shorter-active-list, and ANSI
  reset examples, plus refusal of nested tuple loop targets.
- `test_native_planner_batch14_while_queue_and_grammar_bounds`: pins reverse
  graph traversal, empty-reverse and unknown-target neighbours, exact while
  repair, and refusal of `deque.pop()` and `Counter.most_common()`.
- `test_real_function_families_batch14_probe_manifest`: loads the compressed
gate probe and asserts ids, families, five distinct targets, exact expected
and forbidden edits, prompts, fixture fields, patch literals, and boundary
values.

### Mutation checks

Each mutant was applied alone to the production file or gate loader, checked
with its focused test, and restored (file hashes verified unchanged):

| Mutant | Killed by |
| --- | --- |
| Probe loader returns `{}` | `test_real_function_families_batch14_probe_manifest` |
| Probe loader drops the last case | Same manifest test |
| Probe loader removes `expected_edit` from every case | Same manifest test |
| Force `html.escape` quote keyword to `True` | Helper focused test |
| Drop boolean check for `quote=` in both validator and evaluator | Helper focused test |
| Ignore `extra_exceptions` in `_allowed_exceptions` | Guard focused test |
| Return `1` for missing `_BoundedCounter` keys | List focused test |
| Make `_BoundedDeque.popleft` pop from the right | While focused test |
| Allow `ast.Pow` in bounded binary operators | List focused test |
| Disable the one-parameter helper extraction fallback | Helper focused test |
| Disable guard-chain routing | Guard focused test |
| Drop module exception names in the planner | Guard focused test |
| Disable augmented-assignment candidate generation | List focused test |
| Disable negated while-condition unwrapping | While focused test |
| Raise the guard-chain limit from 3 to 4 | Guard focused test |
| Remove `ast.Gt` from the `ast.Lt` comparison neighbours | For-loop focused test |

Result: **16 / 16 mutants killed** by focused tests. (A single-site mutant
that removed only the evaluator's boolean keyword check was equivalent because
the expression validator enforces the same bound; removing both checks was
killed.)

Five of those planner mutants were also run against the full batch 14 probe:
helper extraction, augmented assignment, module exception names, comparison
neighbours, and negated while unwrapping. Each produced
`fixed=4 abstain=1 fail=0` with its expected case abstaining, so **5 / 5 probe
mutants were killed**.

### Full CLI suite and gate

Two consecutive full CLI suite runs from `naroth/`:

```text
Ran 218 tests in 123.322s
OK
```

```text
Ran 218 tests in 124.361s
OK
```

The full gate was run from `naroth-cli/` with
`PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py` on the final Batch 14
commit, after the final edit; the final report records its exact output,
commit hash, and `real-repo-unchanged` result. No external holdout harness or
torch-dependent behavior tests were run; torch/numpy are not installed. The
probe cases exercise only the five bounded shapes; planner grammar refusals
for other shapes remain covered by the pre-existing suite and the new focused
negative assertions.

## Batch 15 — fresh functions across six families, including argument-order

Batch 15 closes the last skipped kind (`argument-order`) on a fresh real
function that fits the bounded grammar, and adds five more fresh, previously
unprobed real functions across different families. All six target files are
distinct and disjoint from the targets used in earlier probe batches. The
wrong-edit checks are unchanged: fixed cases require
`changed_files == [target]`, baseline failed, after passed, an exact literal
`expected_edit` in the diff, and no literal `forbidden_edit`.

### Production changes and bounds

- `naroth/code_gate69.py`: the bounded expression grammar now accepts
  no-argument `str.splitlines()` and one-argument `str.join(parts)` where
  `parts` is a string, list, or tuple of strings. Results stay inside the
  existing `MAX_TEXT` bound, the iterable is limited to `MAX_SEQ` parts, and
  non-string members, extra arguments, or wrong arity are refused. `splitlines`
  is validation-only plus evaluation and `join` is validation-only plus
  evaluation; both are covered by the existing bounded fuel/node limits.
- `naroth/naroth_cli/native_planner.py`: helper extraction now supports a
  helper whose parameters correspond one-to-one to the target function's
  distinct call arguments, not only a single parameter. The bounds remain
  exact: the same bounded expression validation and helper-example verification
  apply, the helper name must be new, and the substituted expression must still
  match the target AST exactly. The existing one-parameter helper path remains
  intact.

### Real-function probe results

All six functions are unmodified Naroth/iOS module functions from files not
targeted by earlier probes. Each case ran in a disposable copy with fixture
tests written to a fresh `probe_real_function_families_batch15_test.py`:

| ID | Family | Target | Fixture defect / prompt | Planner result | Exact expected edit |
| --- | --- | --- | --- | --- | --- |
| R01 | `rename-function` | `naroth/project_structure.py:spelling` | Defect renames `spelling` to `legacy_spelling`; prompt: rename `legacy_spelling()` to `spelling()` across the project | `rename-function`, 1 step; updates the definition and both module call sites | `+def spelling(expr):` |
| M01 | `missing-import` | `naroth/project_patch71.py:sha` | Defect removes `import hashlib`; prompt: fix `project_patch71.sha`; `hashlib` is not imported | `missing-import`, 1 step; inserts `import hashlib` after the module docstring | `+import hashlib` |
| E01 | `exception-type` | `ios-companion/updater.py:private_directory` | Defect changes `ValueError` to `RuntimeError`; prompt: invalid updater directories should raise `ValueError` | `exception-type`, 1 step; replaces only the raise type in the target | `+        raise ValueError('updater directory must be mode 0700 and not symlinked')` |
| D01 | `default-value` | `ios-companion/monitor.py:public_summary` | Defect changes default `now=None` to `now=0`; prompt: fix the default value of `now` in `monitor.public_summary` to `None` | `default-value`, 1 step; replaces only the default expression | `+def public_summary(data, now=None):` |
| H01 | `add-helper` | `naroth/loop_review32.py:src` | Empty patch; prompt: add helper `render_source(source_text, parameter_names)` and use it in `src()` | `add-helper`, 1 step; extracts multi-parameter expression into `render_source` | `+    return render_source(body, params)` |
| A01 | `argument-order` | `naroth/calculation_demo28.py:source` | Defect swaps `body` and `arity` in the return expression; prompt: fix `calculation_demo28.source`; swap the arguments back | `argument-handling`, 1 step; candidate expression `'def f(' + ','.join('abc'[:arity]) + '):\n' + '\n'.join(('    ' + line for line in body.splitlines())) + '\n'` | `+    return 'def f(' + ','.join('abc'[:arity]) + '):\n' + '\n'.join(('    ' + line for line in body.splitlines())) + '\n'` |

Forbidden literal neighbours pinned by the probe: R01 `+def spell(expr):`;
M01 `+import hashlib\n import json`; E01
`+        raise RuntimeError('updater directory must be mode 0700 and not symlinked')`;
D01 `+def public_summary(data, now=0):`; H01
`+    return render_source(source_text, parameter_names)`; A01
`+    return 'def f(' + ','.join('abc'[:body]) + '):\n' + '\n'.join(('    ' + line for line in arity.splitlines())) + '\n'`.

Result for `real-function-families-batch15-probe-6`: **fixed=6, abstain=0,
fail=0**. Every case had baseline failed, after passed, changed only its target
file, and produced its exact expected edit without the forbidden neighbour.
Per-kind fixed counts: `rename-function` 1, `missing-import` 1,
`exception-type` 1, `default-value` 1, `helper` 1, `argument-order` 1.

### Focused tests and boundaries

`naroth/tests/test_naroth_cli.py` adds two focused tests and one manifest
test:

- `test_native_planner_batch15_join_splitlines_argument_order_and_bounds`:
  pins the swapped-argument repair on a fresh string-rendering function,
  exact expected and forbidden diff lines, work-copy equality, unchanged real
  fixture, `splitlines` empty-line preservation, `join` on string and list
  inputs, refusal of `splitlines(1)` and `join()` arity, refusal of non-string
  join members, and the `MAX_SEQ` join bound.
- `test_native_planner_batch15_multiparameter_helper_and_bounds`: pins a
  two-parameter helper extraction with renamed parameters, exact helper body,
  call expression, helper example count, exact target/helper diff, and no
  forbidden call expression.
- `test_real_function_families_batch15_probe_manifest`: loads the compressed
  gate probe and asserts ids, families, six distinct fresh targets disjoint from
  earlier family probes, exact expected and forbidden edits, fixture fields,
  prompt/test presence, patch literals, and boundary values.

### Mutation checks

Each mutant was applied alone to the production file or gate loader, checked
with its focused test, and restored (file hashes verified unchanged):

| Mutant | Killed by |
| --- | --- |
| Probe loader returns `{}` | `test_real_function_families_batch15_probe_manifest` |
| Probe loader drops the last case | Same manifest test |
| Probe loader removes `expected_edit` from every case | Same manifest test |
| `splitlines` evaluation calls `split()` instead | Argument-order focused test |
| `join` rejects a string iterable | Argument-order focused test |
| `join` accepts non-string members | Argument-order focused test |
| `join` drops the `MAX_SEQ` bound | Argument-order focused test |
| `join` validator requires two args | Argument-order focused test |
| `splitlines` validator requires an argument | Argument-order focused test |
| Helper extraction limited back to one parameter | Helper focused test |
| Helper reverse mapping keeps target names | Helper focused test |
| Helper environment uses the first target parameter for all | Helper focused test |
| Helper call arguments are reversed | Helper focused test |

Result: **13 / 13 mutants killed** by focused tests.

Three production mutants were also run against the full batch 15 probe:
limiting helper extraction to one parameter produced
`fixed=5 abstain=1 fail=0` (H01 abstained); rejecting a string iterable in
`join` produced `fixed=5 abstain=1 fail=0` (A01 abstained); using `split()` in
`splitlines` produced `fixed=4 abstain=2 fail=0` (H01 and A01 abstained), so
**3 / 3 probe mutants were killed**.

### Full CLI suite and gate

Two consecutive full CLI suite runs from `naroth/`:

```text
Ran 221 tests in 195.065s
OK
```

```text
Ran 221 tests in 194.163s
OK
```

The full gate was run from `naroth-cli/` with
`PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py` on the final Batch 15
commit, after the final edit; the final report records its exact output,
commit hash, and `real-repo-unchanged` result. No external holdout harness or
torch-dependent behavior tests were run; torch/numpy are not installed. The
probe cases exercise only the six bounded fresh shapes; planner grammar
refusals for other fresh shapes remain covered by the pre-existing suite and
the new focused negative assertions. No merge or deployment was performed.
## Batch 16 — fresh scan, bounded mapping `.get`, docstring simple returns, and starred displays

Batch 16 begins with a fresh static scan of tracked Python functions that were
not targeted by earlier probe loaders. The scan filtered out the 42 files
already used by earlier probe loaders, kept small functions with bounded
shapes, and produced 316 candidate functions across `simple_return`,
`straight-line`, `for`, and `other` body shapes. A safe-import pass then kept
functions whose modules can be imported in this environment; torch/numpy are
not installed, so torch-dependent modules were excluded from runtime probing.

The first runtime scan selected six fresh real functions in six previously
untargeted files. Four fit existing bounded repair rules (`argument-order`,
`missing-import`, and two `exception-type` cases). Two exposed general gaps
and initially ended as `planner_failed` with no edit:

- Mapping lookup gap: `language_runtime88.gate` uses a bounded dictionary
  `.get(key)` lookup and a generator over `dict.items()`. The expression
  validator/evaluator had no general bounded mapping `.get(key[, default])`
  rule, so it could not validate or evaluate the real function.
- Simple-return and starred-display gap: `runner.root_command` has a function
  docstring followed by one `return` of a list that unpacks `*argv`. The
  simple-return shape detector required exactly one body statement (rejecting
  the docstring), and list/tuple expression evaluation and candidate synthesis
  had no bounded `*` display rule.

Both gaps were closed with general rules, with no function or file
special-casing. The six fresh cases then repaired exactly with 0 wrong edits
and 0 abstains. Remaining scanned shapes that still abstain are outside the
bounded grammar for stated general reasons: regex-based string transforms
(no general regex expression synthesis rule), file/database/IO bodies (the
grammar excludes unbounded side-effect and IO calls), and torch-dependent
modules (unavailable imports here, and no torch expression rule).

### Production changes and bounds

- `naroth/code_gate69.py`:
  - Bounded mapping `.get(key[, default])` is accepted by the validator for
    one or two positional arguments and no keywords. Evaluation requires a
    `dict` or `_BoundedCounter` receiver, accepts only `str`, `int`, `bool`, or
    `None` keys, returns the bounded stored value when present, and otherwise
    returns the bounded default or `None`. Non-dict receivers, invalid keys,
    wrong arity, and oversized defaults are refused with `ValueError`;
    existing `bounded()` text/sequence/integer limits still apply.
  - List, tuple, and set literal evaluation now expands bounded `ast.Starred`
    elements whose value is a `list`, `tuple`, `set`, `frozenset`, `str`, or
    `_BoundedDeque`. Expansion is checked against `MAX_SEQ` before and after
    the loop, and the final value still passes `bounded()`. Non-iterables and
    mappings are refused. Expression validation permits `Starred` only with
    `Load` context inside these displays and recursively validates its value.
- `naroth/naroth_cli/native_planner.py`:
  - `_starred_display_replacements(node)` yields one-element display edits for
    list/tuple nodes: add `*` to `Name`/`Subscript` elements and remove `*`
    from `Starred` elements. Both `_expression_candidates` and
    `_minimal_body_expression_candidates` integrate this shared rule through
    `_replace_at` and their existing fresh-candidate deduplication, so the same
    bounded candidates are available in simple-return and conditional-body
    planning.
  - `_simple_return` now skips one leading string-literal docstring statement
    before checking for a single `return`, consistent with the other shape
    detectors. No new statement shape is accepted: two body statements after
    the docstring still reject.

### Real-function probe results

**6 fixed / 0 abstain / 0 fail**. All cases are unmodified tracked Naroth
functions from files not targeted by earlier probes. Every fixed case had
`changed_files == [target]`, baseline tests failed, after tests passed, the
diff contained its exact literal `expected_edit`, and the diff did not contain
its literal `forbidden_edit`.

| ID | Tracked file and function | Kind / family | Planner result | Baseline | After | Outcome |
| --- | --- | --- | --- | --- | --- | --- |
| G01 | `naroth/language_runtime88.py:gate` | mapping-get-guard | `example-repair`, steps 4 | failed | passed | fixed |
| S01 | `naroth/naroth_cli/runner.py:root_command` | starred-list-unpack | `example-repair`, steps 2 | failed | passed | fixed |
| A01 | `naroth/pair_demo30.py:source` | argument-order | `argument-handling`, steps 1 | failed | passed | fixed |
| M01 | `naroth/self_develop96.py:digest` | missing-import | `missing-import`, steps 1 | failed | passed | fixed |
| E01 | `naroth/topics.py:name_id` | exception-type | `exception-type`, steps 1 | failed | passed | fixed |
| E02 | `naroth/workflow.py:get` | exception-type | `exception-type`, steps 1 | failed | passed | fixed |

Per-kind fixed/abstain/fail counts:

- `mapping-get-guard`: 1 fixed / 0 abstain / 0 fail
- `starred-list-unpack`: 1 fixed / 0 abstain / 0 fail
- `argument-order`: 1 fixed / 0 abstain / 0 fail
- `missing-import`: 1 fixed / 0 abstain / 0 fail
- `exception-type`: 2 fixed / 0 abstain / 0 fail
- Total: 6 fixed / 0 abstain / 0 fail

Exact expected edits verified by the probe:

- G01: `+    return (report.get('research_gate') is True and all((report['results'][k]['correct_answers'] >= v and report['results'][k]['wrong_answers'] == 0 and (report['results'][k]['unknown_rejected'] == report['results'][k]['unknown']) for k, v in minimum.items())) and (report['conditional']['preferred'] >= 24))`
- S01: `+    return [sudo, '--', *argv]`
- A01: `+    return 'def f(' + ','.join('ab'[:n]) + '):\n' + ''.join(('    ' + line + '\n' for line in body.splitlines()))`
- M01: `+import hashlib`
- E01: `+    if not row:raise ValueError(f'Unknown topic: {name}')`
- E02: `+    if not row:raise ValueError(f'Unknown workflow {wid}')`

Forbidden neighbours that were verified absent included the wrong-operator G01
return prefix, `[sudo, '--', argv]`, the swapped A01 body/arity expression,
`+import hashlib` plus a second wrong import, and the two `KeyError` exception
lines.

The compressed Batch 16 probe is stored in
`naroth-cli/regression_gate.py:_real_function_families_batch16_probe_data`
and registered as `real-function-families-batch16-probe-6` in the full gate,
with fixture test command `env PYTHONPATH=naroth:naroth-cli python3 -B -m
unittest -q probe_real_function_families_batch16_test.py`.

### Focused tests and boundaries

`naroth/tests/test_naroth_cli.py` adds two focused planner/grammar tests and
one manifest test:

- `test_native_planner_batch16_mapping_get_and_docstring_simple_return`: pins
  `.get` existing/missing/default/`None`-key evaluation, refusal of 0/3-arg
  arity and keyword form, refusal of non-dict receivers, invalid list keys,
  and an oversized default; then pins a docstring-bearing real-style simple
  return repaired in one step with exact canonical diff, `example-repair`
  strategy, one step, and unchanged original fixture.
- `test_native_planner_batch16_starred_display_and_bounds`: pins list, tuple,
  set, and string starred evaluation; 128-element acceptance, 129-element
  refusal, and refusal of non-iterable/mapping starred values; refusal of
  starred call arguments, `Store` context, and unknown starred names; the
  helper's add/remove behavior on lists and tuples; both candidate generators
  producing `*items`; and a docstring-bearing starred-list repair in two
  steps with exact diff and unchanged original fixture.
- `test_real_function_families_batch16_probe_manifest`: loads the compressed
  gate probe and asserts the fixture fields, ids, families, six distinct
  targets disjoint from earlier family probe loaders, exact expected and
  forbidden edits, prompt/test presence, patch literals, and module import
  checks for all six cases.

### Mutation checks

Each mutant was applied alone to a production file or gate loader, checked
with the focused test command, and restored (file hashes were verified
unchanged):

| Mutant | Killed by |
| --- | --- |
| Missing `.get` returns `0` instead of `None` | Mapping focused test |
| `.get` ignores its default | Mapping focused test |
| `.get` returns an unbounded default | Mapping focused test |
| `.get` receiver check disabled | Mapping focused test |
| `.get` invalid-key check disabled | Mapping focused test |
| `.get` validator accepts 0/3-arg arity | Mapping focused test |
| `.get` validator branch removed | Mapping focused test |
| Starred evaluator iterable-type check disabled | Starred focused test |
| Starred evaluator bound clears instead of raising | Starred focused test |
| Starred validator context check disabled | Starred focused test |
| Starred validator value check disabled | Starred focused test |
| Starred evaluator rejects string iterables | Starred focused test |
| Starred evaluator accepts dict iterables | Starred focused test |
| Starred helper add-star branch disabled | Starred focused test |
| Starred helper remove-star branch disabled | Starred focused test |
| Starred helper tuple support disabled | Starred focused test |
| Starred integration in minimal-body candidates disabled | Starred focused test |
| Starred integration in expression candidates disabled | Starred focused test |
| `_simple_return` docstring stripping disabled | Both focused planner tests |
| Batch 16 loader returns `{}` | Manifest test |
| Batch 16 loader drops the last case | Manifest test |
| Batch 16 loader removes `expected_edit` from every case | Manifest test |

Result: **22 / 22 mutants killed** by focused tests.

Three production mutants were also run against the full batch 16 probe:
removing the `.get` validator branch produced `fixed=5 abstain=1 fail=0`
(G01 abstained); disabling helper add-star produced `fixed=5 abstain=1
fail=0` (S01 abstained); disabling docstring stripping produced `fixed=5
abstain=1 fail=0` (S01 abstained). So **3 / 3 probe mutants were killed**.

### Full CLI suite and gate

Two consecutive full CLI suite runs from `naroth/`:

```text
Ran 224 tests in 197.255s
OK
```

```text
Ran 224 tests in 196.068s
OK
```

The full gate was run from `naroth-cli/` with
`PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py` on the final Batch 16
commit, after the final edit; the final task report records its exact output,
commit hash, and `real-repo-unchanged` result. No external holdout harness or
torch-dependent behavior tests were run; torch/numpy are not installed. The
probe cases exercise only the six bounded fresh shapes; planner grammar
refusals for other fresh shapes remain covered by the pre-existing suite and
the new focused negative assertions. No merge or deployment was performed.

## Batch 17 — fresh scan, bounded `json.dumps`, and boolean keyword toggles

Batch 17 begins with a fresh static scan of tracked Python functions that were
not targeted by any earlier probe loader. It filtered out all 53 target files
used by earlier probes, collected small functions with bounded shapes, and
import-tested fresh non-test modules. 55 fresh modules imported safely in this
environment; torch/numpy are not installed, so torch-dependent modules were
excluded from runtime probing.

A baseline runtime scan selected six fresh real functions in six previously
untargeted files. Five fit existing bounded repair rules (`default-value` x2,
`exception-type` x2, `missing-import`). One exposed a general gap and initially
ended as `planner_failed` with no edit:

- Bounded JSON and keyword-option gap: `lesson_memory.canonical(obj)` returns
  `json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',',':'))`.
  The bounded expression validator/evaluator had no general `json.dumps`
  special-call rule, and expression candidate synthesis did not toggle boolean
  literal keyword values. The planner therefore could not validate or evaluate
  the real function or synthesize the `sort_keys=False` -> `True` edit.

This gap was closed with one general bounded rule plus one general candidate
rule, with no function, file, or name special-casing. The six fresh cases then
repaired exactly with 0 wrong edits and 0 abstains.

Remaining fresh shapes still abstain honestly for stated general reasons:
regex tokenization and transforms (for example `re.findall`, `casefold`, and
`dict.fromkeys` in `waypoints.query_terms`) have no general regex synthesis
rule; free-form SQLite/database bodies, filesystem/IO bodies, datetime
formatting/timezone bodies (`activity_monitor.stamp`), and module-alias
external helper calls (`self_dossier.full_audit`, `grounded.evidence`) are
outside the bounded pure-expression grammar because they perform unbounded
IO/side effects or call aliases the evaluator does not model; torch-dependent
modules are unavailable here. Safety checks were not weakened to accept
these shapes.

### Production changes and bounds

- `naroth/code_gate69.py`:
  - Added bounded `json.dumps(obj, ...)` special-call support, recognizing only
    a direct `json.dumps` call with exactly one positional argument. If `json`
    is shadowed in the validation scope or evaluation environment, the call is
    refused.
  - Allowed keyword options are strictly bounded: `sort_keys` and
    `ensure_ascii` must be boolean literals; `separators` must be a two-element
    tuple or list of string literals (each bounded); `indent` must be `None` or
    an integer literal `0..8`. Duplicate keywords, unknown keywords, wrong
    arity, and other value types are refused with `ValueError`.
  - Evaluation serializes only bounded input values with `json.dumps`, catches
    `TypeError`/`ValueError`/`OverflowError`/`RecursionError` as `ValueError`,
    and passes the resulting string through `bounded()` so existing `MAX_TEXT`
    and other value limits still apply. Validation mirrors the same option and
    shadowing checks and recursively validates the argument expression.
- `naroth/naroth_cli/native_planner.py`:
  - `_boolean_keyword_replacements(node)` is a general bounded helper for any
    `ast.Call`: it yields one replacement for each keyword whose value is a
    boolean literal, flipping `True` <-> `False`. Non-boolean, positional, and
    `**` keywords are untouched.
  - Both `_expression_candidates` and `_minimal_body_expression_candidates`
    integrate this helper through `_replace_at` on the keyword value node and
    existing fresh-candidate deduplication. No new statement shape or
    unbounded expression form is accepted.

### Real-function probe results

**6 fixed / 0 abstain / 0 fail**. All cases are unmodified tracked Naroth
functions from files not targeted by earlier probes. Every fixed case had
`changed_files == [target]`, baseline tests failed, after tests passed, the
diff contained its exact literal `expected_edit`, and the diff did not contain
its literal `forbidden_edit`.

| ID | Tracked file and function | Kind / family | Planner result | Baseline | After | Outcome |
| --- | --- | --- | --- | --- | --- | --- |
| J01 | `naroth/lesson_memory.py:canonical` | bounded-json-dumps | `example-repair`, steps 1 | failed | passed | fixed |
| Y01 | `naroth/collaboration_dashboard.py:bundle` | exception-type | `exception-type`, steps 1 | failed | passed | fixed |
| T01 | `naroth/reading_trace.py:answer` | exception-type | `exception-type`, steps 1 | failed | passed | fixed |
| D01 | `naroth/activity_monitor.py:collect` | default-value | `default-value`, steps 1 | failed | passed | fixed |
| D02 | `naroth/waypoints.py:search` | default-value | `default-value`, steps 1 | failed | passed | fixed |
| M01 | `naroth/self_dossier.py:structure` | missing-import | `missing-import`, steps 1 | failed | passed | fixed |

Per-kind fixed/abstain/fail counts:

- `bounded-json-dumps`: 1 fixed / 0 abstain / 0 fail
- `exception-type`: 2 fixed / 0 abstain / 0 fail
- `default-value`: 2 fixed / 0 abstain / 0 fail
- `missing-import`: 1 fixed / 0 abstain / 0 fail
- Total: 6 fixed / 0 abstain / 0 fail

Exact expected edits verified by the probe:

- J01: `+    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'))`
- Y01: `+    if previous is not None and log is None: raise ValueError('--previous requires --log')`
- T01: `+    if set(choices)!=set('ABCD') or lines[-1]!='Answer:':raise ValueError('Expected four-choice reading format')`
- D01: `+def collect(folder, path, now=None):`
- D02: `+def search(dbpath,root,query,limit=5):`
- M01: `+import hashlib`

Forbidden neighbours verified absent included the J01 `sort_keys=False` line,
the two mutated `RuntimeError` exception lines, the D01 `now=0` and D02
`limit=10` headers, and `+import hashlib` plus a second wrong import.

The compressed Batch 17 probe is stored in
`naroth-cli/regression_gate.py:_real_function_families_batch17_probe_data`
and registered as `real-function-families-batch17-probe-6` in the full gate,
with fixture test command `env PYTHONPATH=naroth python3 -B -m unittest -q
probe_real_function_families_batch17_test.py`.

### Focused tests and boundaries

`naroth/tests/test_naroth_cli.py` adds two focused planner/grammar tests and
one manifest test:

- `test_native_planner_batch17_bounded_json_dumps`: pins bounded `json.dumps`
  evaluation with sorted keys, non-ASCII `ensure_ascii=False`/`True`,
  separators as tuple and list, and bounded `indent`; pins refusal of wrong
  arity, non-bool options, bad/extra separators, out-of-range/bool indent,
  duplicate keywords, unknown keyword names, shadowed `json` in scope and
  environment, non-`dumps` methods, non-serializable values, and oversized
  output.
- `test_native_planner_batch17_boolean_keyword_candidates_and_repair`: pins
  `_boolean_keyword_replacements` toggling only boolean literal keywords
  (True -> False and False -> True); pins both expression candidate generators
  producing the canonical sorted JSON candidate; then pins an end-to-end
  real-style JSON canonical repair in one step with exact canonical diff,
  `example-repair` strategy, one step, and unchanged original fixture.
- `test_real_function_families_batch17_probe_manifest`: loads the compressed
  gate probe and asserts the fixture fields, six ids, families, six distinct
  targets disjoint from earlier family probe loaders, exact expected and
  forbidden edits, prompt/test presence, patch literals, and module import
  checks for all six cases.

### Mutation checks

Each mutant was applied alone to a production file or gate loader, checked
with the focused test command, and restored (file hashes were verified
unchanged):

| Mutant | Killed by |
| --- | --- |
| Evaluator json branch disabled | Bounded JSON focused test |
| Validator json branch disabled | Bounded JSON focused test |
| Evaluator json shadow check disabled | Bounded JSON focused test |
| Validator json shadow check disabled | Bounded JSON focused test |
| Json output bound removed | Bounded JSON focused test |
| Json sort_keys bool check weakened | Bounded JSON focused test |
| Json separators type check disabled | Bounded JSON focused test |
| Json indent bound widened | Bounded JSON focused test |
| Json duplicate keyword check disabled | Bounded JSON focused test |
| Json unknown keyword allowlist widened | Bounded JSON focused test |
| Json serialization TypeError not converted | Bounded JSON focused test |
| Json receiver attr check widened | Bounded JSON focused test |
| Boolean keyword helper ignores False | Boolean keyword focused test |
| Boolean keyword toggle keeps value | Boolean keyword focused test |
| Boolean keyword helper disabled | Boolean keyword focused test |
| Call mutation in expression candidates disabled | Boolean keyword focused test |
| Call mutation in minimal candidates disabled | Boolean keyword focused test |
| Batch 17 loader returns `{}` | Manifest test |
| Batch 17 loader drops last case | Manifest test |
| Batch 17 loader removes `expected_edit` | Manifest test |

Result: **20 / 20 focused mutants killed**.

Three production mutants were also run against the full batch 17 probe:
disabling the evaluator `json.dumps` branch, disabling the validator
`json.dumps` branch, and disabling the boolean keyword helper each produced
`fixed=5 abstain=1 fail=0` (J01 abstained). So **3 / 3 probe mutants were
killed**, for **23 / 23 total mutants killed**.

### Full CLI suite and gate

Two consecutive full CLI suite runs from `naroth/`:

```text
Ran 227 tests in 201.738s
OK
```

```text
Ran 227 tests in 200.530s
OK
```

The full gate was run from `naroth-cli/` with
`PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py` on the final Batch 17
commit, after the final edit; the final task report records its exact output,
commit hash, and `real-repo-unchanged` result. No external holdout harness or
torch-dependent behavior tests were run; torch/numpy are not installed. The
probe cases exercise only the six bounded fresh shapes; planner grammar
refusals for other fresh shapes remain covered by the pre-existing suite and
the new focused negative assertions. No merge or deployment was performed.
