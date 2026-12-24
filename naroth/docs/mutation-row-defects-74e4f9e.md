# Mutation-row defects at 74e4f9e

**Date:** 2026-12-20  
**Auditor branch:** `work/accuracy-auditor`  
**Base commit:** `74e4f9e16bd55f3168d1d4b7423216c888ebdee1` (`work/selfdev-champ`, detached copy)  
**Scope:** the 6 survivor rows and 69 error rows from the full 1029-row sweep at `004d23fb0db276145f278c6a125f880f4f91094c`. No target branch edit, merge, commit, or push was made. The runner and per-batch logs in `audit_mutation_runs/` were not changed.

## Part A: the 6 survivors

Each row was applied to a fresh disposable copy of `74e4f9e1`. The named test was run by hand with `python3 -B -m unittest -q tests.test_naroth_cli.NarothCliTests.test_native_planner_missing_return_repair_and_refusal_guards`. A separate probe then called `native_planner.plan()` on the row's bad case in the same mutated copy. All six named tests returned `Ran 1 test` and `OK`; all six probes still returned `status=unsupported`, `plan=null`, `refusal_kind=missing-return-refused`.

### `MR-target-redefined`

Mutant diff:
```diff
--- old
+++ new
@@ -1,2 +1,2 @@
-    if len(entries) > 1:
+    if False:
         return None, f"function {name} is redefined or defined more than once; refusing missing-return repair"
```
Mutated code:
```text
1757: def _missing_return_target(files: dict, functions: dict, name: str) -> tuple[dict | None, str]:
1758:     entries = functions.get(name, [])
1759:     if False:
1760:         return None, f"function {name} is redefined or defined more than once; refusing missing-return repair"
1761:     if len(entries) == 1:
```
Manual named test: `Ran 1 test in 1.930s` / `OK` (rc 0).

Public planner probe: `status="unsupported"`, `plan=null`, `refusal_kind="missing-return-refused"`, summary: `function f is redefined or defined more than once; refusing missing-return repair`.

Verdict: **row defect**. The public `plan()` wrapper sends the missing-return task to `missing_return_repair.plan()`. Its `_target()` rejects duplicate definitions before the mutated legacy `_missing_return_target()` can be reached. The test passes because the bad case is still refused. Owner action: **row fix** (retarget the row to the active `missing_return_repair` guard or remove the stale legacy row). Holdout file: none; no source defect was found.

### `MR-target-decorated`

Mutant diff:
```diff
--- old
+++ new
@@ -2,5 +2,5 @@
         target = entries[0]
         node = target["node"]
         tree = target["data"].get("tree")
-        if node.decorator_list:
+        if False:
             return None, f"function {name} is decorated; refusing missing-return repair"
```
Mutated code:
```text
1761:     if len(entries) == 1:
1762:         target = entries[0]
1763:         node = target["node"]
1764:         tree = target["data"].get("tree")
1765:         if False:
1766:             return None, f"function {name} is decorated; refusing missing-return repair"
```
Manual named test: `Ran 1 test in 2.166s` / `OK` (rc 0).

Public planner probe: `status="unsupported"`, `plan=null`, `refusal_kind="missing-return-refused"`, summary: `function is decorated in a way that cannot be checked; refusing missing-return repair`.

Verdict: **row defect**. `missing_return_repair._target()` has its own decorated-function guard and refuses before the legacy helper is used. The test passes because the bad case is still refused. Owner action: **row fix** (retarget the row to the active `missing_return_repair` guard or remove the stale legacy row). Holdout file: none; no source defect was found.

### `MR-target-nested`

Mutant diff:
```diff
--- old
+++ new
@@ -1,2 +1,2 @@
-    if found:
+    if False:
         return None, f"function {name} is nested; refusing missing-return repair"
```
Mutated code:
```text
1782:     for node in found:
1783:         if node.decorator_list:
1784:             return None, f"function {name} is decorated; refusing missing-return repair"
1785:     if False:
1786:         return None, f"function {name} is nested; refusing missing-return repair"
1787:     return None, f"could not match missing-return target function {name} in repository"
```
Manual named test: `Ran 1 test in 4.086s` / `OK` (rc 0).

Public planner probe: `status="unsupported"`, `plan=null`, `refusal_kind="missing-return-refused"`, summary: `function inner is nested; refusing missing-return repair`.

Verdict: **row defect**. `missing_return_repair._target()` checks whether the definition is top-level and refuses the nested function first. The mutated legacy fallback is not the active path. The test passes because the bad case is still refused. Owner action: **row fix** (retarget the row to the active `missing_return_repair` guard or remove the stale legacy row). Holdout file: none; no source defect was found.

### `MR-target-async`

Mutant diff:
```diff
--- old
+++ new
@@ -1,2 +1,2 @@
-            if isinstance(node, ast.AsyncFunctionDef) and node.name == name:
+            if False:
                 return None, f"function {name} is async; refusing missing-return repair"
```
Mutated code:
```text
1775:         if tree is None:
1776:             continue
1777:         for node in ast.walk(tree):
1778:             if False:
1779:                 return None, f"function {name} is async; refusing missing-return repair"
1780:             if isinstance(node, ast.FunctionDef) and node.name == name:
1781:                 found.append(node)
```
Manual named test: `Ran 1 test in 2.184s` / `OK` (rc 0).

Public planner probe: `status="unsupported"`, `plan=null`, `refusal_kind="missing-return-refused"`, summary: `function is a generator or async; refusing missing-return repair`.

Verdict: **row defect**. `missing_return_repair._target()` rejects `ast.AsyncFunctionDef` directly. The test expects the substring `async`, which is present in the new refusal. The test passes because the bad case is still refused. Owner action: **row fix** (retarget the row to the active `missing_return_repair` guard or remove the stale legacy row). Holdout file: none; no source defect was found.

### `MR-plan-explicit-several`

Mutant diff:
```diff
--- old
+++ new
@@ -1,2 +1,2 @@
-        if len(explicit_names) > 1:
+        if False:
             detail = "several functions could match missing-return repair: " + ", ".join(explicit_names)
```
Mutated code:
```text
11332:     missing_target = None
11333:     if missing_return_task:
11334:         explicit_names = _task_function_names(task, files)
11335:         if False:
11336:             detail = "several functions could match missing-return repair: " + ", ".join(explicit_names)
```
Manual named test: `Ran 1 test in 5.083s` / `OK` (rc 0).

Public planner probe: `status="unsupported"`, `plan=null`, `refusal_kind="missing-return-refused"`, summary: `several functions could match missing-return repair: a, b`.

Verdict: **row defect**. The public wrapper calls `missing_return_repair.plan()` before the legacy `_original_plan()` body. That new module has its own `len(explicit_names) > 1` refusal, so the mutated legacy guard is never needed. The test passes because the bad case is still refused. Owner action: **row fix** (retarget the row to the active `missing_return_repair` guard or remove the stale legacy row). Holdout file: none; no source defect was found.

### `MR-try-not-examples`

Mutant diff:
```diff
--- old
+++ new
@@ -1,3 +1,3 @@
-    if not examples:
+    if False:
         info["reason"] = "configured tests do not cover the new return value with literal assertions; refusing missing-return repair"
         return None, info
```
Mutated code:
```text
2086:     if problem:
2087:         info["reason"] = problem + "; refusing missing-return repair"
2088:         return None, info
2089:     if False:
2090:         info["reason"] = "configured tests do not cover the new return value with literal assertions; refusing missing-return repair"
2091:         return None, info
```
Manual named test: `Ran 1 test in 2.044s` / `OK` (rc 0).

Public planner probe: `status="unsupported"`, `plan=null`, `refusal_kind="missing-return-refused"`, summary: `caller ignores the result so the change cannot be observed; tests do not cover literal return assertions; refusing missing-return repair`.

Verdict: **row defect**. The test's no-assertion fixture is refused in `missing_return_repair._plan_target()` before the legacy `_try_missing_return()` runs. The mutated legacy no-examples guard is not the active path. The test passes because the bad case is still refused. Owner action: **row fix** (retarget the row to the active `missing_return_repair` guard or remove the stale legacy row). Holdout file: none; no source defect was found.

No source defect was found in the six survivors, so no Part A holdout file was written. The correct behavior for all six bad cases is already present on the public path: `native_planner.plan()` returns `status="unsupported"`, `plan=null`, and a missing-return refusal.

## Part B: the 69 errors

- **Module raise (20 rows):** the mutant makes a module function reached through `plan()` or `discover()` raise before a result is returned. Rows: `E8-import-allowlist-evidence`, `MR-discovery-expr-guard`, `MR-try-expr-none`, `CB-structure-no-compare`, `CB-structure-assign-guard`, `B-struct-notbool`, `B-struct-unpack`, `AA-plan-target-select`, `SL-plan-target-select`, `SL-eval-passing-none`, `SM-plan-target-select`, `SM-eval-passing-none`, `SM-plan-name-select`, `AD-discovery-accepted-metadata`, `AD-explicit-refusal-return`, `CS-plan-attempt-return`, `DG-structure-base-name-guard`, `DG-eval-no-passing-guard`, `MN-struct-membership-empty-guard`, `MR-task-problem-guard`.
- **Fixture builder raise (16 rows):** the mutant makes a module structure or runner helper raise when the test calls it directly to build or exercise a local fixture. Rows: `CB-structure-op-not-boundary`, `RB-runtime-expr-skip`, `RB-runtime-pass-guard`, `AA-struct-target-simple`, `AA-struct-body-len`, `AA-struct-acc-simple`, `AA-struct-op-type`, `AA-struct-unpack`, `SL-struct-param-count`, `SL-struct-return-slice`, `SL-struct-slice-base`, `SM-struct-return-attribute`, `SM-struct-return-call`, `SM-struct-base`, `SM-run-arg-count`, `SM-run-nonstring`.
- **Test errors before it reaches an assertion (33 rows):** the mutant returns a result with a missing key or list entry, or `None` into `assertIn`, so the test raises `KeyError`, `IndexError`, `TypeError`, or `AttributeError` while reading the result instead of ending in a clean assertion failure. Rows: `R1-dunder-guard`, `R1-keyword-guard`, `R1-builtin-guard`, `Q-refusal-evidence-field`, `CB-structure-while-parent`, `CB-sim-while-compare`, `B-struct-if`, `B-struct-while`, `B-eval-trace`, `B-exec-if-bnode`, `B-exec-while-bnode`, `RB-nested-top-guard`, `B-exec-loop-bound`, `AA-struct-nested`, `AA-eval-current-add`, `SL-struct-nested`, `SM-struct-nested`, `CS-plan-edits`, `CS-request-discovery-gate`, `CS-plan-evidence`, `DG-request-discovery-gate`, `DG-plan-evidence`, `DG-plan-edits`, `SC-plan-edits`, `SC-plan-evidence`, `SR-plan-edits`, `SR-plan-evidence`, `MN-gate-off`, `MN-plan-edits`, `MN-plan-evidence`, `NI-plan-edit-empty`, `SP-plan-edit-empty`, `MR-plan-edits-empty`.

All 69 rows are still kills, but each is an `errored` kill, not a `caught` kill. **Rows that need their record entry changed from `Caught` to `errored` (69):** `E8-import-allowlist-evidence`, `R1-dunder-guard`, `R1-keyword-guard`, `R1-builtin-guard`, `Q-refusal-evidence-field`, `MR-discovery-expr-guard`, `MR-try-expr-none`, `CB-structure-while-parent`, `CB-structure-no-compare`, `CB-sim-while-compare`, `CB-structure-assign-guard`, `CB-structure-op-not-boundary`, `B-struct-if`, `B-struct-notbool`, `B-struct-while`, `B-eval-trace`, `B-exec-if-bnode`, `B-struct-unpack`, `B-exec-while-bnode`, `RB-nested-top-guard`, `RB-runtime-expr-skip`, `B-exec-loop-bound`, `RB-runtime-pass-guard`, `AA-struct-nested`, `AA-struct-target-simple`, `AA-struct-body-len`, `AA-struct-acc-simple`, `AA-struct-op-type`, `AA-struct-unpack`, `AA-plan-target-select`, `AA-eval-current-add`, `SL-struct-nested`, `SL-struct-param-count`, `SL-struct-return-slice`, `SL-struct-slice-base`, `SL-plan-target-select`, `SL-eval-passing-none`, `SM-struct-nested`, `SM-struct-return-attribute`, `SM-struct-return-call`, `SM-struct-base`, `SM-run-arg-count`, `SM-plan-target-select`, `SM-run-nonstring`, `SM-eval-passing-none`, `SM-plan-name-select`, `AD-discovery-accepted-metadata`, `CS-plan-edits`, `CS-request-discovery-gate`, `CS-plan-evidence`, `AD-explicit-refusal-return`, `CS-plan-attempt-return`, `DG-request-discovery-gate`, `DG-plan-evidence`, `DG-plan-edits`, `DG-structure-base-name-guard`, `SC-plan-edits`, `SC-plan-evidence`, `DG-eval-no-passing-guard`, `SR-plan-edits`, `SR-plan-evidence`, `MN-gate-off`, `MN-plan-edits`, `MN-plan-evidence`, `NI-plan-edit-empty`, `SP-plan-edit-empty`, `MR-plan-edits-empty`, `MN-struct-membership-empty-guard`, `MR-task-problem-guard`.

The three `R1-*` rows have one clean subtest failure and one subtest error; because `errors=1`, the row outcome is still `errored`, not `caught`.

## Defect table

| Row id | Kind | Cause | Owner action | Holdout file |
| --- | --- | --- | --- | --- |
| `MR-target-redefined` | survivor | row defect: legacy native_planner._missing_return_target `if len(entries) > 1:` guard shadowed by missing_return_repair._target; public planner still refuses | row fix | none |
| `MR-target-decorated` | survivor | row defect: legacy native_planner._missing_return_target decorator guard shadowed by missing_return_repair._target; public planner still refuses | row fix | none |
| `MR-target-nested` | survivor | row defect: legacy native_planner._missing_return_target nested guard shadowed by missing_return_repair._target; public planner still refuses | row fix | none |
| `MR-target-async` | survivor | row defect: legacy native_planner._missing_return_target async guard shadowed by missing_return_repair._target; public planner still refuses | row fix | none |
| `MR-plan-explicit-several` | survivor | row defect: legacy native_planner._original_plan explicit-multiple guard shadowed by missing_return_repair.plan; public planner still refuses | row fix | none |
| `MR-try-not-examples` | survivor | row defect: legacy native_planner._try_missing_return no-examples guard shadowed by missing_return_repair._plan_target; public planner still refuses | row fix | none |
| `E8-import-allowlist-evidence` | error | module raise: KeyError: 'helper' at native_planner.py:10443 discover: "import": {"module": _IMPORT_SOURCES[symbol], "symbol": symbol}, | record fix | none |
| `R1-dunder-guard` | error | test errors before assertion: TypeError: argument of type 'NoneType' is not iterable at case.py:1149 assertIn after test | record fix | none |
| `R1-keyword-guard` | error | test errors before assertion: TypeError: argument of type 'NoneType' is not iterable at case.py:1149 assertIn after test | record fix | none |
| `R1-builtin-guard` | error | test errors before assertion: TypeError: argument of type 'NoneType' is not iterable at case.py:1149 assertIn after test | record fix | none |
| `Q-refusal-evidence-field` | error | test errors before assertion: KeyError: 'refusal_kind' at test line 3606: self.assertEqual(report["planner"]["evidence"]["refusal_kind"], "test-only-change") | record fix | none |
| `MR-discovery-expr-guard` | error | module raise: AttributeError: 'NoneType' object has no attribute '_fields' at ast.py:262 iter_fields after native_planner.py:9787 discover | record fix | none |
| `MR-try-expr-none` | error | module raise: AttributeError: 'NoneType' object has no attribute '_fields' at ast.py:262 iter_fields after native_planner.py:2107 _try_missing_return | record fix | none |
| `CB-structure-while-parent` | error | test errors before assertion: KeyError: 'countdown' at test line 3861: self.assertEqual(while_found["countdown"]["comparison"]["kind"], "while") | record fix | none |
| `CB-structure-no-compare` | error | module raise: IndexError: list index out of range at native_planner.py:2399 _comparison_boundary_structure: comp = compare_nodes[0] | record fix | none |
| `CB-sim-while-compare` | error | test errors before assertion: KeyError: 'countdown' at test line 3861: self.assertEqual(while_found["countdown"]["comparison"]["kind"], "while") | record fix | none |
| `CB-structure-assign-guard` | error | module raise: AttributeError: 'Tuple' object has no attribute 'id' at native_planner.py:2508 _comparison_execute_block: env[stmt.targets[0].id] = value | record fix | none |
| `CB-structure-op-not-boundary` | error | fixture builder raise: KeyError: <class 'ast.Eq'> at native_planner.py:2458 _comparison_boundary_structure: alt_type = _COMPARISON_BOUNDARY_ALT[op_type] | record fix | none |
| `B-struct-if` | error | test errors before assertion: KeyError: 'both_ready' at test line 5273: self.assertEqual(if_found["both_ready"]["task"], | record fix | none |
| `B-struct-notbool` | error | module raise: IndexError: list index out of range at native_planner.py:2959 _boolean_operator_structure: bnode = bool_nodes[0] | record fix | none |
| `B-struct-while` | error | test errors before assertion: KeyError: 'ready' at test line 5342: self.assertEqual(while_found["ready"]["boolean"]["kind"], "while") | record fix | none |
| `B-eval-trace` | error | test errors before assertion: KeyError: 'both_ready' at test line 5273: self.assertEqual(if_found["both_ready"]["task"], | record fix | none |
| `B-exec-if-bnode` | error | test errors before assertion: KeyError: 'both_ready' at test line 5273: self.assertEqual(if_found["both_ready"]["task"], | record fix | none |
| `B-struct-unpack` | error | module raise: AttributeError: 'Tuple' object has no attribute 'id' at native_planner.py:3096 _boolean_execute_block: env[stmt.targets[0].id] = value | record fix | none |
| `B-exec-while-bnode` | error | test errors before assertion: KeyError: 'ready' at test line 5342: self.assertEqual(while_found["ready"]["boolean"]["kind"], "while") | record fix | none |
| `RB-nested-top-guard` | error | test errors before assertion: KeyError: 'reason' at test line 6031: native_planner._range_boundary_structure(nested_target)["reason"]) | record fix | none |
| `RB-runtime-expr-skip` | error | fixture builder raise: ValueError: unsupported statement at native_planner.py:3699 _range_run_simple: raise ValueError("unsupported statement") | record fix | none |
| `B-exec-loop-bound` | error | test errors before assertion: KeyError: 'ready' at test line 5342: self.assertEqual(while_found["ready"]["boolean"]["kind"], "while") | record fix | none |
| `RB-runtime-pass-guard` | error | fixture builder raise: ValueError: unsupported statement at native_planner.py:3557 _range_statement_problem: return None | record fix | none |
| `AA-struct-nested` | error | test errors before assertion: KeyError: 'reason' at test line 6498: native_planner._accumulator_operator_structure(nested_target)["reason"]) | record fix | none |
| `AA-struct-target-simple` | error | fixture builder raise: AttributeError: 'Tuple' object has no attribute 'id' at native_planner.py:3929 _accumulator_operator_structure: loop_target = for_node.target.id | record fix | none |
| `AA-struct-body-len` | error | fixture builder raise: AttributeError: 'Pass' object has no attribute 'target' at native_planner.py:3938 _accumulator_operator_structure: if not isinstance(aug.target, ast.Name): | record fix | none |
| `AA-struct-acc-simple` | error | fixture builder raise: AttributeError: 'Subscript' object has no attribute 'id' at native_planner.py:3940 _accumulator_operator_structure: acc_name = aug.target.id | record fix | none |
| `AA-struct-op-type` | error | fixture builder raise: KeyError: <class 'ast.Mult'> at native_planner.py:3951 _accumulator_operator_structure: from_text, to_text = _ACCUMULATOR_OP_TEXT[type(aug.op)] | record fix | none |
| `AA-struct-unpack` | error | fixture builder raise: AttributeError: 'Tuple' object has no attribute 'id' at native_planner.py:3978 _accumulator_operator_structure: target_name = stmt.targets[0].id | record fix | none |
| `AA-plan-target-select` | error | module raise: TypeError: 'NoneType' object is not subscriptable at native_planner.py:11423 plan: result["target"] = {"function": name, "path": target["path"], "line": target["no | record fix | none |
| `AA-eval-current-add` | error | test errors before assertion: IndexError: list index out of range at test line 6365: diff_defect = native_planner.discover(diff_repo, test_command=test_command)["defects"][0] | record fix | none |
| `SL-struct-nested` | error | test errors before assertion: KeyError: 'reason' at test line 6934: native_planner._slice_boundary_structure(nested_target)["reason"]) | record fix | none |
| `SL-struct-param-count` | error | fixture builder raise: IndexError: list index out of range at native_planner.py:4284 _slice_boundary_structure: bound_param = params[1] | record fix | none |
| `SL-struct-return-slice` | error | fixture builder raise: AttributeError: 'BoolOp' object has no attribute 'value'. Did you mean: 'values'? at native_planner.py:4279 _slice_boundary_structure: if not isinstance(expr.value, ast.Name) or expr.value.id not in params or not is | record fix | none |
| `SL-struct-slice-base` | error | fixture builder raise: AttributeError: 'List' object has no attribute 'id' at native_planner.py:4281 _slice_boundary_structure: if expr.value.id != params[0]: | record fix | none |
| `SL-plan-target-select` | error | module raise: TypeError: 'NoneType' object is not subscriptable at native_planner.py:11423 plan: result["target"] = {"function": name, "path": target["path"], "line": target["no | record fix | none |
| `SL-eval-passing-none` | error | module raise: IndexError: list index out of range at native_planner.py:4400 _slice_boundary_evaluate: alt_offset, alt_values = passing[0] | record fix | none |
| `SM-struct-nested` | error | test errors before assertion: KeyError: 'reason' at test line 8801: native_planner._string_method_structure(nested_target)["reason"]) | record fix | none |
| `SM-struct-return-attribute` | error | fixture builder raise: AttributeError: 'Name' object has no attribute 'value' at native_planner.py:4552 _string_method_structure: if not isinstance(expr.func.value, ast.Name) or expr.func.value.id not in params | record fix | none |
| `SM-struct-return-call` | error | fixture builder raise: AttributeError: 'BinOp' object has no attribute 'func' at native_planner.py:4550 _string_method_structure: if not isinstance(expr.func, ast.Attribute): | record fix | none |
| `SM-struct-base` | error | fixture builder raise: AttributeError: 'Constant' object has no attribute 'id' at native_planner.py:4559 _string_method_structure: param = expr.func.value.id | record fix | none |
| `SM-run-arg-count` | error | fixture builder raise: IndexError: tuple index out of range at native_planner.py:4570 _string_method_run: value = args[0] | record fix | none |
| `SM-plan-target-select` | error | module raise: TypeError: 'NoneType' object is not subscriptable at native_planner.py:11423 plan: result["target"] = {"function": name, "path": target["path"], "line": target["no | record fix | none |
| `SM-run-nonstring` | error | fixture builder raise: TypeError: descriptor 'rstrip' for 'str' objects doesn't apply to a 'list' object at native_planner.py:4573 _string_method_run: return _STRING_METHOD_APPLY[method](value) | record fix | none |
| `SM-eval-passing-none` | error | module raise: IndexError: list index out of range at native_planner.py:4627 _string_method_evaluate: alt_method, alt_values = passing[0] | record fix | none |
| `SM-plan-name-select` | error | module raise: TypeError: decoding to str: need a bytes-like object, NoneType found at __init__.py:262 escape after native_planner.py:262 _task_examples | record fix | none |
| `AD-discovery-accepted-metadata` | error | module raise: KeyError: 'reason' at native_planner.py:9735 discover: "observed": argument_result["reason"], | record fix | none |
| `CS-plan-edits` | error | test errors before assertion: IndexError: list index out of range at test line 4386: self.assertEqual(planned["plan"]["edits"][0]["new"], expected_new, label) | record fix | none |
| `CS-request-discovery-gate` | error | test errors before assertion: KeyError: 'request_path' at test line 4410: self.assertEqual(request_defect["request_path"], "TASK.md") | record fix | none |
| `CS-plan-evidence` | error | test errors before assertion: KeyError: 'kind' at test line 4373: (evidence["kind"], evidence["swap_kind"], evidence["from"], | record fix | none |
| `AD-explicit-refusal-return` | error | module raise: KeyError: 'result' at native_planner.py:10894 plan: res = attempt["result"] | record fix | none |
| `CS-plan-attempt-return` | error | module raise: KeyError: 'from' at native_planner.py:11198 plan: result["evidence"]["expression"] = f"{res['from']} -> {res['to']}" | record fix | none |
| `DG-request-discovery-gate` | error | test errors before assertion: KeyError: 'request_path' at test line 4849: self.assertEqual(request_defect["request_path"], "TASK.md") | record fix | none |
| `DG-plan-evidence` | error | test errors before assertion: KeyError: 'from' at test line 4810: (evidence["from"], evidence["to"], evidence["kind"], | record fix | none |
| `DG-plan-edits` | error | test errors before assertion: IndexError: list index out of range at test line 4823: self.assertEqual(planned["plan"]["edits"][0]["new"], expected_new, label) | record fix | none |
| `DG-structure-base-name-guard` | error | module raise: AttributeError: 'Dict' object has no attribute 'id' at native_planner.py:5782 _dict_get_default_structure: base_name = base_node.id | record fix | none |
| `SC-plan-edits` | error | test errors before assertion: IndexError: list index out of range at test line 7252: self.assertEqual(planned["plan"]["edits"][0]["new"], expected_new, label) | record fix | none |
| `SC-plan-evidence` | error | test errors before assertion: KeyError: 'from' at test line 7239: (evidence["from"], evidence["to"], evidence["method"], | record fix | none |
| `DG-eval-no-passing-guard` | error | module raise: IndexError: list index out of range at native_planner.py:6021 _dict_get_default_evaluate: candidate, alt_values = passing[0] | record fix | none |
| `SR-plan-edits` | error | test errors before assertion: IndexError: list index out of range at test line 7736: self.assertEqual(planned["plan"]["edits"][0]["new"], expected_new, label) | record fix | none |
| `SR-plan-evidence` | error | test errors before assertion: KeyError: 'from' at test line 7723: (evidence["from"], evidence["to"], evidence["from_value"], | record fix | none |
| `MN-gate-off` | error | test errors before assertion: KeyError: 'request_path' at test line 8264: self.assertEqual(request_defect["request_path"], "TASK.md") | record fix | none |
| `MN-plan-edits` | error | test errors before assertion: IndexError: list index out of range at test line 8238: self.assertEqual(planned["plan"]["edits"][0]["new"], expected_new, label) | record fix | none |
| `MN-plan-evidence` | error | test errors before assertion: KeyError: 'from' at test line 8225: (evidence["from"], evidence["to"], evidence["context"], | record fix | none |
| `NI-plan-edit-empty` | error | test errors before assertion: IndexError: list index out of range at test line 10354: self.assertEqual(planned["plan"]["edits"][0]["path"], "calc.py") | record fix | none |
| `SP-plan-edit-empty` | error | test errors before assertion: IndexError: list index out of range at test line 10581: self.assertEqual(planned["plan"]["edits"][0]["path"], "calc.py") | record fix | none |
| `MR-plan-edits-empty` | error | test errors before assertion: IndexError: list index out of range at test line 10840: edit = planned["plan"]["edits"][0] | record fix | none |
| `MN-struct-membership-empty-guard` | error | module raise: IndexError: list index out of range at native_planner.py:7764 _membership_negation_structure: comp, index, op = membership[0] | record fix | none |
| `MR-task-problem-guard` | error | module raise: AttributeError: 'NoneType' object has no attribute '_fields' at ast.py:262 iter_fields after missing_return_repair.py:1006 _plan_target | record fix | none |
