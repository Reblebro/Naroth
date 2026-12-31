# Mutation catalogue for the 16 defect rows

Kinds are ordered by rows covered, most first. Line numbers in examples are from each row's defect branch: set two at `6715cafc02fda1d3b61cd5bec9c4fd8c14fea6b7`, set one at `9cafb8fd5f4ec5b261e8160990a2a2f355089be9`.

## 1. Literal leaf replacement — 4 rows
1. **Name:** Replace one wrong literal leaf with the canonical value or name.
2. **AST shape:** One `Constant` leaf in a `FunctionDef` argument default, a `Slice` lower or upper bound, the first argument of a `dict.get` `Call`, or the value of a `Return`.
3. **Exact change:** In a parameter default, replace `Constant(1)` with `Name("MAX_EDITS")`. In a slice bound, replace `Constant(1)` with `UnaryOp(USub, Constant(1))`. In a `dict.get` key, replace `Constant("evidence_label")` with `Constant("evidence")`. In a `Return`, replace `Constant("")` with `Constant(None)`.
4. **Must not fire:** When the literal is a protocol sentinel, an external schema key, or an intentional empty string, or when the line has more than one literal and the failing clue does not name this slot.
5. **Covers:** `s1_config_load_task_plan`, `s1_skills_is_test_file`, `s1_runner_evidence_label`, `s1_session_resume_repo_number_token`.
6. **Worked example:** `s1_config_load_task_plan`: before `def load_task_plan(path: Path, *, edit_budget: int = 1) -> dict:`; after `def load_task_plan(path: Path, *, edit_budget: int = MAX_EDITS) -> dict:`.
7. **Ranking:** Try last on a line; first only when the failing clue points at a literal default, slice bound, lookup key, or returned constant and no comparison, guard, or type rule explains the failure.

## 2. Boundary comparison operator swap — 3 rows
1. **Name:** Swap a comparison operator between its strict and inclusive neighbour.
2. **AST shape:** A `Compare` node with one operator, or one operator inside a chained `Compare`; the node is in an `If` test, a `Return`, or a condition expression.
3. **Exact change:** Replace one boundary operator in place: `Lt` (`<`) becomes `LtE` (`<=`), `LtE` becomes `Lt`, `Gt` (`>`) becomes `GtE` (`>=`), or `GtE` becomes `Gt`. Apply in the direction shown by the boundary failure.
4. **Must not fire:** When the specification says the current bound is already inclusive or exclusive, or when the failing input is not exactly at the boundary.
5. **Covers:** `s2_levels_resolve_budgets`, `s1_gap_discovery__compare_literals`, `s1_repo_scan__path_boundaries`.
6. **Worked example:** `s2_levels_resolve_budgets`: before `if type(test_timeout) is not int or not 1 <= test_timeout < spec.timeout_cap:`; after `if type(test_timeout) is not int or not 1 <= test_timeout <= spec.timeout_cap:`.
7. **Ranking:** Try first on any line with a `Compare` when the failing value is at a limit; before truthiness, string normalization, and literal leaf changes.

## 3. String normalization call — 2 rows
1. **Name:** Add a string-normalizing method call to a string expression.
2. **AST shape:** One string-valued `Name`, `Call`, or `Attribute` used in a `Call`, assignment, or comprehension; add a `Call` with `Attribute(expr, "strip")` or `Attribute(expr, "lower")` around it.
3. **Exact change:** Replace `expr` with `expr.strip()` for whitespace failures, or with `expr.lower()` for case failures.
4. **Must not fire:** When whitespace or case is significant, when the value can be `None`, or when the expression is not a string.
5. **Covers:** `s2_undo_command__history_too_old`, `s2_repo_has_protected_path`.
6. **Worked example:** `s2_undo_command__history_too_old`: before `if isinstance(changed, (list, tuple)) and any(str(item) for item in changed):`; after `if isinstance(changed, (list, tuple)) and any(str(item).strip() for item in changed):`.
7. **Ranking:** Try after boundary and guard fixes; before literal leaf replacement when the line handles strings and the failure involves whitespace or case.

## 4. Built-in type or callable name swap — 2 rows
1. **Name:** Replace a built-in conversion or exception name with the contract's type.
2. **AST shape:** One `Call` whose function is `Name("int")`, `Name("float")`, `Name("TypeError")`, or `Name("ValueError")`; the call is an expression or the body of a `Raise`.
3. **Exact change:** Replace the call name: `int` becomes `float`, `float` becomes `int`; `TypeError` becomes `ValueError`, or `ValueError` becomes `TypeError`, according to the signature, docstring, or expected exception.
4. **Must not fire:** When integer truncation is required, when the current exception matches the documented contract, or when the call name is `str` or another unrelated built-in.
5. **Covers:** `s2_presenter_SessionPresenter.__init__`, `s1_full_access_resolve_external_path`.
6. **Worked example:** `s2_presenter_SessionPresenter.__init__`: before `self.frame_interval = max(0.001, int(frame_interval))`; after `self.frame_interval = max(0.001, float(frame_interval))`.
7. **Ranking:** Try when the failing value has the wrong numeric type or the wrong exception type; after comparison and guard fixes, before literal leaf replacement.

## 5. Missing guard repair — 2 rows
1. **Name:** Restore a missing boolean guard condition.
2. **AST shape:** Either one `If.test` expression that needs one extra `BoolOp(And)` term, or a function body that needs one new early `If` with a `Return` of `False` before its existing statements.
3. **Exact change:** For an existing test, replace `test` with `BoolOp(And, [test, Compare(item, NotIn, collection)])`. For a missing early return, insert `If(test=..., body=[Return(Constant(False))])` before the first statement that reads the guarded value. The predicate is the duplicate membership check or the plain/no-color flag check named by the failing clue.
4. **Must not fire:** When duplicates or the tested state are allowed, when a later check already enforces the same condition, or when the line is a blank/None validation guard with no membership or flag clue.
5. **Covers:** `s2_voice_approve_paths_line`, `s1_theme_spinner_enabled`.
6. **Worked example:** `s2_voice_approve_paths_line`: before `if text:`; after `if text and text not in cleaned:`.
7. **Ranking:** Try first on an `If` line with no comparison when the failure names a duplicate, a flag, or a missing exclusion; before string normalization and literal leaf replacement.

## 6. Sort wrapper on an iterable — 1 row
1. **Name:** Wrap an iterable argument in `sorted(...)`.
2. **AST shape:** One `Name` or iterable expression used as the argument of a consumer `Call` (for example `join`) where order is missing; wrap that argument in a new `Call(Name("sorted"), [expr])`.
3. **Exact change:** Replace the iterable argument `expr` with `sorted(expr)`.
4. **Must not fire:** When the consumer requires insertion order, when elements are not comparable, or when the call is not an ordering or joining consumer.
5. **Covers:** `s2_selfdev__goal_key`.
6. **Worked example:** `s2_selfdev__goal_key`: before `return " ".join(kept)`; after `return " ".join(sorted(kept))`.
7. **Ranking:** Try after guard and string normalization fixes; before literal leaf replacement when the line combines or returns an ordered collection.

## 7. Null check to truthiness check — 1 row
1. **Name:** Replace explicit `None` checks with truthiness checks for strings or collections.
2. **AST shape:** One `BoolOp(Or)` of `Compare(Is, None)` checks over names, or one `Compare(Is, None)` in an `If.test`.
3. **Exact change:** Replace each `Compare(Name, Is, Constant(None))` with `UnaryOp(Not, Name)`; keep the surrounding `BoolOp` or `If.test` position.
4. **Must not fire:** When `None` must stay distinct from `""`, `[]`, or `0`, or when the value is not a string or collection.
5. **Covers:** `s2_symbol_graph__clean_pair`.
6. **Worked example:** `s2_symbol_graph__clean_pair`: before `if module_text is None or function_text is None:`; after `if not module_text or not function_text:`.
7. **Ranking:** Try after boundary comparison swap when the comparison is `is None`; before literal leaf replacement.

## 8. Constant to count-dependent conditional — 1 row
1. **Name:** Replace a fixed label string with a count-dependent singular or plural choice.
2. **AST shape:** One string `Constant` assigned to a label or noun variable, or returned, in a function that has a count or length available.
3. **Exact change:** Replace the constant with an `IfExp`: test `Compare(Call(Name("len"), [collection]), Eq, Constant(1))`; body is the singular constant; orelse is the original plural constant.
4. **Must not fire:** When the label does not depend on a count, when the plural form is irregular or supplied by a translation table, or when the clue does not name a count of one.
5. **Covers:** `s2_repo_format__arguments_body`.
6. **Worked example:** `s2_repo_format__arguments_body`: before `noun = "arguments"`; after `noun = "argument" if len(params) == 1 else "arguments"`.
7. **Ranking:** Try last; only when a constant string label is wrong and a count or `len` is available in the same function.

## 16-row table

| Row | Kind | Kind number |
|---|---|---|
| `s2_levels_resolve_budgets` | Boundary comparison operator swap | 2 |
| `s2_undo_command__history_too_old` | String normalization call | 3 |
| `s2_repo_has_protected_path` | String normalization call | 3 |
| `s2_presenter_SessionPresenter.__init__` | Built-in type or callable name swap | 4 |
| `s2_selfdev__goal_key` | Sort wrapper on an iterable | 6 |
| `s2_symbol_graph__clean_pair` | Null check to truthiness check | 7 |
| `s2_repo_format__arguments_body` | Constant to count-dependent conditional | 8 |
| `s2_voice_approve_paths_line` | Missing guard repair | 5 |
| `s1_config_load_task_plan` | Literal leaf replacement | 1 |
| `s1_gap_discovery__compare_literals` | Boundary comparison operator swap | 2 |
| `s1_skills_is_test_file` | Literal leaf replacement | 1 |
| `s1_runner_evidence_label` | Literal leaf replacement | 1 |
| `s1_full_access_resolve_external_path` | Built-in type or callable name swap | 4 |
| `s1_theme_spinner_enabled` | Missing guard repair | 5 |
| `s1_repo_scan__path_boundaries` | Boundary comparison operator swap | 2 |
| `s1_session_resume_repo_number_token` | Literal leaf replacement | 1 |

On a line with a comparison, try **Boundary comparison operator swap** first; if the comparison is `is None`, try **Null check to truthiness check** next; use the other kinds only after those. On a line with no comparison, try **Missing guard repair** first on an `If`, then **String normalization call** on a string expression, then **Built-in type or callable name swap**, **Sort wrapper on an iterable**, and **Constant to count-dependent conditional**; try **Literal leaf replacement** last, only when the clue points at a literal default, slice bound, lookup key, or returned constant.

## Audit: unsafe as written against the 16 rows
- **Boundary comparison operator swap (row 10):** `gap_discovery._compare_literals` has two identical `return left <= right` lines; the rule must also read the enclosing `isinstance(op, ast.Lt)` branch, or it can change the `ast.LtE` line instead.
- **String normalization call (rows 2 and 3):** `.strip()` and `.lower()` are not interchangeable; choosing the wrong method fails both rows, so the method must be chosen from the failing value or assertion.
- **Built-in type or callable name swap (row 2):** the line has a `str(item)` call; the rule must stay limited to the `int`/`float` and `TypeError`/`ValueError` pairs, or it could touch `str`.
- **Missing guard repair (row 6):** as written it can match any `If.test`; it must require a duplicate or flag clue, or it can add an unrelated term to the `is None` blank check in `symbol_graph._clean_pair`.
- **Sort wrapper on an iterable (rows 2 and 8):** as written it matches too many calls, such as `str(item)` and `cleaned.append(text)`; it must require a joining or ordering consumer and a collection argument.
- **Constant to count-dependent conditional (row 16):** as written it matches any assigned or returned string constant, so it could try to turn `return ""` in `repo_number_token` into a conditional; it must require a plural or noun clue and an available count.
- **Literal leaf replacement (rows 9 and 11):** both rows use the literal `1` in different slots; the rule must check the slot (default versus slice bound) or it can apply the other row's replacement.

## Safe firing conditions

### 1. Literal leaf replacement
1. **Condition:** Fire only when the candidate line has exactly one literal slot and the failing test picks that slot's replacement: a parameter default whose docstring names a canonical constant and whose exception message repeats the literal bound; a slice upper bound for a parent-directory list when the test path has a matching test directory and expects `True`; a `dict.get` key literal when the test or recorded call contains exactly one literal key whose value equals the expected value; or a `Return` constant when the expected value is `None` and the docstring says `None` for this input. Otherwise skip or try another literal only if the test names another literal value.
2. **Evidence:** failing test line and expected value; recorded call arguments; target signature and docstring; AST slot; exception message and type.
3. **When not met:** Skip the kind for that literal; do not guess between two slots on the same line.
4. **Examples:** Fires on `s1_runner_evidence_label` because the test passes `{"evidence": PASS_VERIFIED}` and expects `PASS_VERIFIED`, so the key must become `"evidence"`. Quiet on `s2_levels_resolve_budgets` because its `1` is a comparison bound, not a default, slice, lookup key, or Return.

### 2. Boundary comparison operator swap
1. **Condition:** Fire only when the failing test line, recorded call arguments, or exception message gives an input value exactly equal to one side of the candidate comparison and the expected result or message states the required side of that boundary; when the comparison sits in an operator-class branch such as `isinstance(op, ast.Lt)`, the branch class must equal the operator object in the recorded or test arguments.
2. **Evidence:** failing test arguments and expected value; recorded call arguments; exception message; target function body and the enclosing `If` branch; AST `Compare` operator.
3. **When not met:** Skip this operator; do not swap a different comparison on the same line or in a sibling branch.
4. **Examples:** Fires on `s1_gap_discovery__compare_literals` because the recorded call has `ast.Lt()` and two equal values with expected `False`. Quiet on the `ast.LtE` branch in the same function because the recorded operator is `ast.Lt`, not `ast.LtE`.

### 3. String normalization call
1. **Condition:** Fire `.strip()` only when the failing input or recorded argument is whitespace-only or differs from the expected value only by leading or trailing whitespace; fire `.lower()` only when the failing input contains uppercase letters and the expected value or body lookup matches its lowercase form; if neither comparison holds, skip.
2. **Evidence:** failing test literals and expected value; recorded call arguments; target body lookup and docstring; AST string expression.
3. **When not met:** Skip normalization; do not substitute one method for the other.
4. **Examples:** Fires on `s2_undo_command__history_too_old` with `.strip()` because the test passes `["   "]` and expects `False`. Quiet on `s1_runner_evidence_label` because neither `"evidence_label"` nor `PASS_VERIFIED` differs by whitespace or case.

### 4. Built-in type or callable name swap
1. **Condition:** Fire only when the call name is one of `int`, `float`, `TypeError`, or `ValueError` and the evidence selects the exact target: a fractional recorded or test argument with a float signature or default selects `int` to `float`; an expected truncated integer selects `float` to `int`; the expected exception type in a `pytest.raises` line or the docstring selects `TypeError` to `ValueError` or the reverse.
2. **Evidence:** failing test line and expected exception or value; recorded call arguments; signature annotation and default; docstring; AST `Call` name and `Raise` body.
3. **When not met:** Skip the swap; never touch `str` or another built-in.
4. **Examples:** Fires on `s2_presenter_SessionPresenter.__init__` because the recorded argument is `0.5` and the signature says `frame_interval: float`. Quiet on `s2_undo_command__history_too_old` because its `str(item)` call name is not in the allowed set.

### 5. Missing guard repair
1. **Condition:** Fire only in one of two cases. First, the failing test or recorded call passes duplicate collection items, the target `If.test` is a bare truthiness or name test inside a loop, and the loop body appends that same item to a named list; then add the membership exclusion for that list. Second, the signature has a boolean `plain` or `color` flag, the failing call or recorded arguments set it so the result must be disabled, the docstring says the feature is disabled in that state, and the body reads environment or terminal state without an early guard; then insert the early return guard before that read.
2. **Evidence:** failing test arguments and expected value; recorded call arguments; signature, docstring, and body; AST `If` test and loop append or function body order.
3. **When not met:** Skip guard repair; do not add a term to an unrelated validation guard such as a blank or `None` check.
4. **Examples:** Fires on `s2_voice_approve_paths_line` because the test passes `["a.py", "a.py"]` and the loop appends to `cleaned`. Quiet on `s2_symbol_graph__clean_pair` because its `is None` check has no duplicate or flag clue.

### 6. Sort wrapper on an iterable
1. **Condition:** Fire only when the candidate is the single `Name` argument of a `.join` or other ordering consumer, the argument list is built immediately before the call, the expected string contains the same tokens in sorted order while the input order is different, and the function body shows the list is not already sorted.
2. **Evidence:** failing test input and expected string; recorded call arguments; target body and AST `Call`; expected token order.
3. **When not met:** Skip the wrapper; do not wrap arguments of `any`, `append`, or other non-ordering calls.
4. **Examples:** Fires on `s2_selfdev__goal_key` because the test expects `"alpha beta"` from input `"fix beta alpha"` and the line is `" ".join(kept)`. Quiet on `s2_undo_command__history_too_old` because `any(str(item) for item in changed)` is not a joining or ordering consumer.

### 8. Constant to count-dependent conditional
1. **Condition:** Fire only when the candidate is an assignment or return of a plural label string, the function body already computes or can compute `len(...)` over a parameter count, and the failing test expected string uses the singular form for exactly one item while the observed string uses the plural form; the expected and observed strings must differ only in that singular or plural word.
2. **Evidence:** failing test line and expected literal; recorded call arguments showing the collection length; signature parameter and body `len` usage; AST assignment or `Return` constant.
3. **When not met:** Skip the conditional; do not rewrite an empty-string return or another constant with no plural clue or available count.
4. **Examples:** Fires on `s2_repo_format__arguments_body` because the test expects `"takes 1 argument:"` for one argument and the line assigns `noun = "arguments"`. Quiet on `s1_session_resume_repo_number_token` because the line is `return ""`, the expected value is `None`, and there is no plural clue or count.

## Return recorder spec

1. **What to record:** For each wrapped call of the target, record the call index, the target name, the return value as a bounded `repr` string, and the return value's type name (use the class `__qualname__` when available, otherwise `type(value).__name__`). Keep the recorded values beside the recorded arguments so a return can be paired with the call that produced it. A return record is data, not an expected value.
2. **How:** Wrap the target so the wrapper calls the original function, stores `repr(result)` and the result type in the return list when the call returns normally, and then returns the original result unchanged. If the original raises, record no return for that call and let the exception propagate unchanged. The test harness must still catch the test's own failure outside the wrapper; the wrapper must not swallow exceptions or alter the return value.
3. **Bounds and non-serialisable values:** Stop recording returns after 20 returns per test run, and stop the wrapped test after 20 seconds wall-clock time, keeping any returns already recorded. For a value whose `repr` raises, record `<unrepresentable: TYPE>` with the type name and continue. For a value whose `repr` is longer than 500 characters, store the first 500 characters plus `...` and still record the type. Never let recording failure change the test outcome.
4. **Gate distinction:** Classify every literal in a candidate diff against two separate sets: expected literals from the failing test's assertion or exception are **forbidden**, and observed return literals from the recorder are **allowed**. Check a diff literal against both sets. If it matches an expected literal, reject it even when it also matches an observed return. If it matches an observed return and no expected literal, allow it. If it matches neither, treat it as unexplained and reject it unless the edit adds no literal at all.
5. **Traps:**
   - **Generator or coroutine returns:** record the generator or coroutine object's type and repr as returned; do not iterate, await, or consume it, because doing so changes execution and can raise inside the wrapper.
   - **Return that is the failing value itself:** store the return before returning the same object unchanged; do not copy, mutate, or replace it, and do not record the wrapper's own return again as a recursive call.
   - **Return of a large object:** cap the stored repr at 500 characters and keep only the type name beyond the cap; do not serialise the full object, walk large containers, or trigger expensive `__repr__` work.

## Tightened conditions for kinds 3 and 7

### Kind 3 — String normalization call
- **Testable rule:** Select only the outermost string expression on the line: skip a `Name` or `Attribute` whose parent AST node is a `Call` to `str`, `repr`, or another string-conversion call, and apply `.strip()` or `.lower()` to the outermost `Call`, `Name`, or `Attribute` instead. For `any(str(item) for item in changed)`, the inner `item` has parent `Call(str)`, so it is skipped; the outer `str(item)` is selected and becomes `str(item).strip()`. Fire `.strip()` only for whitespace-only input or whitespace-only difference from expected; fire `.lower()` only for uppercase input with lowercase expected value or lookup.
- **Evidence it reads:** AST parent map of the failing line; test line and expected value; recorded call arguments; target body lookup.

### Kind 7 — Null check to truthiness check
- **Testable rule:** Fire only when the variable in `Compare(Name, Is, None)` is assigned in the same function from a string expression, a `.strip()` or `.lower()` call, or is annotated `str`, and the failing test or recorded argument is a blank string with expected value `None`. Do not fire for a tuple, list, dict, or variable assigned from a helper that returns a pair or optional tuple. Thus `if pair is None:` is skipped because `pair` is a tuple or a `_clean_pair` result, while `module_text = module.strip()` followed by `module_text is None` is eligible.
- **Evidence it reads:** AST assignments and annotations in the target function; AST parent and `Compare` shape; test line and expected `None`; recorded call arguments; target body.
