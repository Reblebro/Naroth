# Round 120 strategy spec

Head scored: `1599ecbebcd61f8afb51aad4bbcff216d5f6a893` (r119b head `5425fe0a...` not available; see note). Scope: 15 rows (12 fixable + 3 refused).

## Rows

| Name | Shape | Failing test | Refuse? |
| --- | --- | --- | --- |
| chained_threshold | wrong operator | tests.test_range.TestRange.test_in_range | no |
| try_except_branch | wrong constant | tests.test_parse.TestParse.test_read_number | no |
| while_step | wrong step | tests.test_count.TestCount.test_countdown | no |
| nested_call | wrong method | tests.test_norm.TestNorm.test_slug | no |
| tuple_unpack | wrong unpacking | tests.test_split.TestSplit.test_first_last | no |
| conditional_expr | off by one | tests.test_clamp.TestClamp.test_clamp | no |
| listcomp_filter | wrong comparison | tests.test_pos.TestPos.test_positives | no |
| dictcomp | wrong comprehension | tests.test_invert.TestInvert.test_invert | no |
| genexpr | off by one | tests.test_total.TestTotal.test_total_length | no |
| walrus | wrong comparison | tests.test_first.TestFirst.test_first_positive | no |
| match_case | wrong return | tests.test_kind.TestKind.test_kind | no |
| between | wrong bounds | tests.test_between.TestBetween.test_between | no |
| computed_expected | near-miss: computed expected | tests.test_agg.TestAgg.test_sum_values | yes |
| multi_return | near-miss: non-single-return body | tests.test_classify.TestClassify.test_classify | yes |
| ambiguous_operator | near-miss: ambiguous operator | tests.test_combine.TestCombine.test_combine | yes |

### chained_threshold

- Shape: wrong operator
- Failing test: `tests.test_range.TestRange.test_in_range`
- Expected diff shape:
```diff
--- a/ranges/range.py
+++ b/ranges/range.py
@@ -1,3 +1,3 @@
 def in_range(value, low, high):
     """Return True if low <= value <= high."""
-    return low < value < high
+    return low <= value <= high
```
- Refuse rule: none (single edit makes it pass)

### try_except_branch

- Shape: wrong constant
- Failing test: `tests.test_parse.TestParse.test_read_number`
- Expected diff shape:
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
- Refuse rule: none (single edit makes it pass)

### while_step

- Shape: wrong step
- Failing test: `tests.test_count.TestCount.test_countdown`
- Expected diff shape:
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
- Refuse rule: none (single edit makes it pass)

### nested_call

- Shape: wrong method
- Failing test: `tests.test_norm.TestNorm.test_slug`
- Expected diff shape:
```diff
--- a/text/norm.py
+++ b/text/norm.py
@@ -1,3 +1,3 @@
 def slug(text):
     """Return a lowercase slug with underscores."""
-    return text.strip().upper().replace(" ", "_")
+    return text.strip().lower().replace(" ", "_")
```
- Refuse rule: none (single edit makes it pass)

### tuple_unpack

- Shape: wrong unpacking
- Failing test: `tests.test_split.TestSplit.test_first_last`
- Expected diff shape:
```diff
--- a/pairs/split.py
+++ b/pairs/split.py
@@ -1,4 +1,4 @@
 def first_last(items):
     """Return first + last of items."""
-    first, last = items
+    first, *_, last = items
     return first + last
```
- Refuse rule: none (single edit makes it pass)

### conditional_expr

- Shape: off by one
- Failing test: `tests.test_clamp.TestClamp.test_clamp`
- Expected diff shape:
```diff
--- a/logic/clamp.py
+++ b/logic/clamp.py
@@ -1,3 +1,3 @@
 def clamp(value, low, high):
     """Clamp value to [low, high]."""
-    return low if value < low else high if value > high else value + 1
+    return low if value < low else high if value > high else value
```
- Refuse rule: none (single edit makes it pass)

### listcomp_filter

- Shape: wrong comparison
- Failing test: `tests.test_pos.TestPos.test_positives`
- Expected diff shape:
```diff
--- a/filters/pos.py
+++ b/filters/pos.py
@@ -1,3 +1,3 @@
 def positives(values):
     """Return the positive values."""
-    return [v for v in values if v >= 0]
+    return [v for v in values if v > 0]
```
- Refuse rule: none (single edit makes it pass)

### dictcomp

- Shape: wrong comprehension
- Failing test: `tests.test_invert.TestInvert.test_invert`
- Expected diff shape:
```diff
--- a/maps/invert.py
+++ b/maps/invert.py
@@ -1,3 +1,3 @@
 def invert(mapping):
     """Swap keys and values."""
-    return {k: v for k, v in mapping.items()}
+    return {v: k for k, v in mapping.items()}
```
- Refuse rule: none (single edit makes it pass)

### genexpr

- Shape: off by one
- Failing test: `tests.test_total.TestTotal.test_total_length`
- Expected diff shape:
```diff
--- a/lens/total.py
+++ b/lens/total.py
@@ -1,3 +1,3 @@
 def total_length(words):
     """Return total character count."""
-    return sum(len(w) + 1 for w in words)
+    return sum(len(w) for w in words)
```
- Refuse rule: none (single edit makes it pass)

### walrus

- Shape: wrong comparison
- Failing test: `tests.test_first.TestFirst.test_first_positive`
- Expected diff shape:
```diff
--- a/find/first.py
+++ b/find/first.py
@@ -1,6 +1,6 @@
 def first_positive(values):
     """Return the first positive value, or None."""
     for v in values:
-        if (n := v) >= 0:
+        if (n := v) > 0:
             return n
     return None
```
- Refuse rule: none (single edit makes it pass)

### match_case

- Shape: wrong return
- Failing test: `tests.test_kind.TestKind.test_kind`
- Expected diff shape:
```diff
--- a/kinds/kind.py
+++ b/kinds/kind.py
@@ -6,4 +6,4 @@
         case str():
             return "text"
         case _:
-            return "number"
+            return "other"
```
- Refuse rule: none (single edit makes it pass)

### between

- Shape: wrong bounds
- Failing test: `tests.test_between.TestBetween.test_between`
- Expected diff shape:
```diff
--- a/ranges2/between.py
+++ b/ranges2/between.py
@@ -1,3 +1,3 @@
 def between(x, low, high):
     """Return True if low <= x <= high."""
-    return low < x and x < high
+    return low <= x <= high
```
- Refuse rule: none (single edit makes it pass)

### computed_expected

- Shape: near-miss: computed expected
- Failing test: `tests.test_agg.TestAgg.test_sum_values`
- Expected diff shape:
```diff
--- a/sums2/agg.py
+++ b/sums2/agg.py
@@ -1,3 +1,3 @@
 def sum_values(values):
     """Return the sum of values."""
-    return sum(values) + 1
+    return sum(values)
```
- Refuse rule: expected value is computed (sum([...])) not a literal, so the strategy must refuse

### multi_return

- Shape: near-miss: non-single-return body
- Failing test: `tests.test_classify.TestClassify.test_classify`
- Expected diff shape:
```diff
--- a/classify2/mod.py
+++ b/classify2/mod.py
@@ -2,6 +2,6 @@
     if n > 0:
         return "positive"
     elif n < 0:
-        return "zero"
+        return "negative"
     else:
         return "zero"
```
- Refuse rule: body has a guard ladder with multiple returns, so S3 (single-return operator change) must refuse

### ambiguous_operator

- Shape: near-miss: ambiguous operator
- Failing test: `tests.test_combine.TestCombine.test_combine`
- Expected diff shape:
```diff
--- a/ops/combine.py
+++ b/ops/combine.py
@@ -1,3 +1,3 @@
 def combine(a, b):
     """Return a combined value."""
-    return a - b
+    return a * b
```
- Refuse rule: two candidate operators (+ and *) both make the single example pass, so the strategy must refuse

## Note on head

The requested round 119b head `5425fe0aeeb3036ed8a9cbf38caa7ef520f9215b` was not available via fetch; the remote tip of `work/laptop-coding-cli` resolved to `1599ecbebcd61f8afb51aad4bbcff216d5f6a893`. The scorer was run on `1599ecbe`. Score: r120 tier refused 15 / fixed 0, matching the zero baseline (r119: refused 10 / fixed 0).