# Round 120 strategy spec

Head scored: `5425fe0aeeb3036ed8a9cbf38caa7ef520f9215b`. Scope: 12 fixable rows grouped into 4 strategies, plus 3 refused rows.

## Strategies ranked by row count

| Rank | Strategy | Rows | Count |
| --- | --- | --- | --- |
| 1 | S1 comparison operator change | chained_threshold, between, listcomp_filter, walrus | 4 |
| 2 | S2 arithmetic offset or step change | while_step, conditional_expr, genexpr | 3 |
| 3 | S3 method or call transformation | nested_call, dictcomp, tuple_unpack | 3 |
| 4 | S4 constant in branch or case | try_except_branch, match_case | 2 |

### S1 comparison operator change (4 rows)

- Shape: A return or condition contains a comparison operator (<, <=, >, >=, and/or) that is wrong; the fix changes exactly one comparison operator.
- Example hand fix:
```diff
--- a/ranges/range.py
+++ b/ranges/range.py
@@ -1,3 +1,3 @@
 def in_range(value, low, high):
     """Return True if low <= value <= high."""
-    return low < value < high
+    return low <= value <= high
```
- Passing test: `tests.test_range.TestRange.test_in_range` -> OK after fix
- Refusal rule: Refuse unless the body is a single return or single condition; refuse when two candidate comparison operators both make the example pass; refuse when the expected value is not a literal.

### S2 arithmetic offset or step change (3 rows)

- Shape: A loop step or an arithmetic expression contains a wrong offset (+1, -2, etc.); the fix changes one +/-1 or step value.
- Example hand fix:
```diff
--- a/seq/count.py
+++ b/seq/count.py
@@ -4,5 +4,5 @@
     i = n
     while i > 0:
         result.append(i)
-        i -= 2
+        i -= 1
     return result
```
- Passing test: `tests.test_count.TestCount.test_countdown` -> OK after fix
- Refusal rule: Refuse unless the body is a single return or a single while-loop step; refuse when two candidate offsets both pass.

### S3 method or call transformation (3 rows)

- Shape: A method call, comprehension key/value, or unpacking is wrong; the fix changes one method name, swaps keys and values, or adds a starred unpack target.
- Example hand fix:
```diff
--- a/text/norm.py
+++ b/text/norm.py
@@ -1,3 +1,3 @@
 def slug(text):
     """Return a lowercase slug with underscores."""
-    return text.strip().upper().replace(" ", "_")
+    return text.strip().lower().replace(" ", "_")
```
- Passing test: `tests.test_norm.TestNorm.test_slug` -> OK after fix
- Refusal rule: Refuse unless the body is a single return or comprehension; refuse when two candidate methods or unpackings both pass.

### S4 constant in branch or case (2 rows)

- Shape: A branch or case returns a wrong constant; the fix replaces one constant in one branch.
- Example hand fix:
```diff
--- a/safe/parse.py
+++ b/safe/parse.py
@@ -3,4 +3,4 @@
     try:
         return int(text)
     except ValueError:
-        return 0
+        return -1
```
- Passing test: `tests.test_parse.TestParse.test_read_number` -> OK after fix
- Refusal rule: Refuse unless the body is a single branch return; refuse when the body has multiple returns (guard ladder) unless only one branch is defective and the fix is a single constant.

## Refused rows (exact refusal conditions)

### computed_expected

- The failing assertion's expected value is a computed expression (e.g. sum([...])) rather than a literal. The strategy must refuse because there is no literal expected value to target.

### multi_return

- The function body is a guard ladder with multiple return statements. A single-return strategy must refuse because the body is not a single return.

### ambiguous_operator

- The failing assertion admits more than one operator that makes it pass (e.g. combine(2,2)==4 can be satisfied by + or *). The strategy must refuse because the fix is not unique.
