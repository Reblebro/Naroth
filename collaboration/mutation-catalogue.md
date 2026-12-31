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
