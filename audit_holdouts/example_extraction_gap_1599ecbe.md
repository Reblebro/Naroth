# Example extraction gap for round 117 refused fix rows

Head: `1599ecbebcd61f8afb51aad4bbcff216d5f6a893`. Scope: 24 refused rows in tier1, tier2, tier3.

The CLI extracted an example for 16 of 24 rows. The 8 rows without an example fail the parser's `_call_example` / `_helper_call_example` checks.

## Ranked assertion forms (by rows)

| Rank | Assertion form | Rows | Gap | Single change to extract an example |
| --- | --- | --- | --- | --- |
| 1 | `assertEqual(call, literal)` | 16 | repair | none (parser already extracts; fix repair strategies) |
| 2 | `assertEqual(call(variable), literal)` | 4 | parser | capture the variable's value in the test frame (evaluate test-module bindings) |
| 3 | `assertEqual(call(variable), computed_expr)` | 1 | parser | evaluate the right-hand expression in the test module's namespace |
| 4 | `assertEqual(list_of_calls, literal_list)` | 1 | parser | handle list literals containing function calls |
| 5 | `assertEqual(listcomp_over_call, literal_list)` | 1 | parser | detect function calls inside list comprehensions |
| 6 | `assertEqual(subscript(call), literal)` | 1 | parser | detect function calls inside subscripts |

- **`assertEqual(call, literal)`** (16 rows): gap is in the **repair**. Change: none (parser already extracts; fix repair strategies).
- **`assertEqual(call(variable), literal)`** (4 rows): gap is in the **parser**. Change: capture the variable's value in the test frame (evaluate test-module bindings).
- **`assertEqual(call(variable), computed_expr)`** (1 rows): gap is in the **parser**. Change: evaluate the right-hand expression in the test module's namespace.
- **`assertEqual(list_of_calls, literal_list)`** (1 rows): gap is in the **parser**. Change: handle list literals containing function calls.
- **`assertEqual(listcomp_over_call, literal_list)`** (1 rows): gap is in the **parser**. Change: detect function calls inside list comprehensions.
- **`assertEqual(subscript(call), literal)`** (1 rows): gap is in the **parser**. Change: detect function calls inside subscripts.

## Per row

### tier1/kitchen_units

- Assertion form: `assertEqual(call, literal)`
- Literal expected value exists: True (12)
- Function call: direct
- Verdict: repair (parser and target resolution both work; example extracted; gap is no repair strategy)

Failing test line:
```
self.assertEqual(tablespoons_to_teaspoons(4), 12)
```

Full failing output block:
```
======================================================================
FAIL: test_tablespoons_to_teaspoons (tests.test_conversions.ConversionTests.test_tablespoons_to_teaspoons)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-wvbmh81b/repo/tests/test_conversions.py", line 14, in test_tablespoons_to_teaspoons
    self.assertEqual(tablespoons_to_teaspoons(4), 12)
AssertionError: 7 != 12

----------------------------------------------------------------------
Ran 3 tests in 0.000s

FAILED (failures=1)
```

CLI parse result:
- test_id: `tests.test_conversions.ConversionTests.test_tablespoons_to_teaspoons`
- failing_assertion: `self.assertEqual(tablespoons_to_teaspoons(4), 12)`
- error_line: `AssertionError: 7 != 12`
- example: `{'function': 'tablespoons_to_teaspoons', 'args': [4], 'expected': 12, 'source': 'failure:tests/test_conversions.py:14', 'assertion': 'self.assertEqual(tablespoons_to_teaspoons(4), 12)', 'module_path': 'kitchen/conversions.py'}`
- assertion_calls: `None`
- target_candidates: `None`
- refusal_reason: `None`

### tier1/paged_list

- Assertion form: `assertEqual(call, literal)`
- Literal expected value exists: True (['red', 'green'])
- Function call: direct
- Verdict: repair (parser and target resolution both work; example extracted; gap is no repair strategy)

Failing test line:
```
self.assertEqual(page_slice(["red", "green", "blue"], 1, 2), ["red", "green"])
```

Full failing output block:
```
======================================================================
FAIL: test_page_slice (tests.test_slices.SliceTests.test_page_slice)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-61rhjx_x/repo/tests/test_slices.py", line 11, in test_page_slice
    self.assertEqual(page_slice(["red", "green", "blue"], 1, 2), ["red", "green"])
AssertionError: Lists differ: ['red'] != ['red', 'green']

Second list contains 1 additional elements.
First extra element 1:
'green'

- ['red']
+ ['red', 'green']

----------------------------------------------------------------------
Ran 3 tests in 0.001s

FAILED (failures=1)
```

CLI parse result:
- test_id: `tests.test_slices.SliceTests.test_page_slice`
- failing_assertion: `self.assertEqual(page_slice(['red', 'green', 'blue'], 1, 2), ['red', 'green'])`
- error_line: `AssertionError: Lists differ: ['red'] != ['red', 'green']`
- example: `{'function': 'page_slice', 'args': [['red', 'green', 'blue'], 1, 2], 'expected': ['red', 'green'], 'source': 'failure:tests/test_slices.py:11', 'assertion': "self.assertEqual(page_slice(['red', 'green', 'blue'], 1, 2), ['red', 'green'])", 'module_path': 'paging/slices.py'}`
- assertion_calls: `None`
- target_candidates: `None`
- refusal_reason: `None`

### tier1/retry_schedule

- Assertion form: `assertEqual(call, literal)`
- Literal expected value exists: True ([5, 10, 20])
- Function call: direct
- Verdict: repair (parser and target resolution both work; example extracted; gap is no repair strategy)

Failing test line:
```
self.assertEqual(retry_delays(3), [5, 10, 20])
```

Full failing output block:
```
======================================================================
FAIL: test_default_schedule (tests.test_delays.DelayTests.test_default_schedule)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-tp0ycmo1/repo/tests/test_delays.py", line 8, in test_default_schedule
    self.assertEqual(retry_delays(3), [5, 10, 20])
AssertionError: Lists differ: [1, 2, 4] != [5, 10, 20]

First differing element 0:
1
5

- [1, 2, 4]
+ [5, 10, 20]

----------------------------------------------------------------------
Ran 3 tests in 0.001s

FAILED (failures=1)
```

CLI parse result:
- test_id: `tests.test_delays.DelayTests.test_default_schedule`
- failing_assertion: `self.assertEqual(retry_delays(3), [5, 10, 20])`
- error_line: `AssertionError: Lists differ: [1, 2, 4] != [5, 10, 20]`
- example: `{'function': 'retry_delays', 'args': [3], 'expected': [5, 10, 20], 'source': 'failure:tests/test_delays.py:8', 'assertion': 'self.assertEqual(retry_delays(3), [5, 10, 20])', 'module_path': 'retry/delays.py'}`
- assertion_calls: `None`
- target_candidates: `None`
- refusal_reason: `None`

### tier1/config_exit

- Assertion form: `assertEqual(call, literal)`
- Literal expected value exists: True (0)
- Function call: direct
- Verdict: repair (parser and target resolution both work; example extracted; gap is no repair strategy)

Failing test line:
```
self.assertEqual(config_exit_code({"name": "shop", "port": 8080}), 0)
```

Full failing output block:
```
======================================================================
FAIL: test_valid_config_exits_zero (tests.test_validator.ValidatorTests.test_valid_config_exits_zero)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-8wrx3gr2/repo/tests/test_validator.py", line 8, in test_valid_config_exits_zero
    self.assertEqual(config_exit_code({"name": "shop", "port": 8080}), 0)
AssertionError: 1 != 0

----------------------------------------------------------------------
Ran 4 tests in 0.001s

FAILED (failures=1)
```

CLI parse result:
- test_id: `tests.test_validator.ValidatorTests.test_valid_config_exits_zero`
- failing_assertion: `self.assertEqual(config_exit_code({'name': 'shop', 'port': 8080}), 0)`
- error_line: `AssertionError: 1 != 0`
- example: `{'function': 'config_exit_code', 'args': [{'name': 'shop', 'port': 8080}], 'expected': 0, 'source': 'failure:tests/test_validator.py:8', 'assertion': "self.assertEqual(config_exit_code({'name': 'shop', 'port': 8080}), 0)", 'module_path': 'confcheck/validator.py'}`
- assertion_calls: `None`
- target_candidates: `None`
- refusal_reason: `None`

### tier1/result_summary

- Assertion form: `assertEqual(call, literal)`
- Literal expected value exists: True ('3 passed, 1 failed, 0 skipped (4 total)')
- Function call: direct
- Verdict: repair (parser and target resolution both work; example extracted; gap is no repair strategy)

Failing test line:
```
self.assertEqual(
```

Full failing output block:
```
======================================================================
FAIL: test_summary_with_counts (tests.test_summary.SummaryTests.test_summary_with_counts)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-6kmp1n5h/repo/tests/test_summary.py", line 8, in test_summary_with_counts
    self.assertEqual(
AssertionError: '0 passed, 1 failed, 0 skipped (1 total)' != '3 passed, 1 failed, 0 skipped (4 total)'
- 0 passed, 1 failed, 0 skipped (1 total)
? ^                              ^
+ 3 passed, 1 failed, 0 skipped (4 total)
? ^                              ^


----------------------------------------------------------------------
Ran 3 tests in 0.001s

FAILED (failures=1)
```

CLI parse result:
- test_id: `tests.test_summary.SummaryTests.test_summary_with_counts`
- failing_assertion: `self.assertEqual(summary_line({'passed': 3, 'failed': 1, 'skipped': 0}), '3 passed, 1 failed, 0 skipped (4 total)')`
- error_line: `AssertionError: '0 passed, 1 failed, 0 skipped (1 total)' != '3 passed, 1 failed, 0 skipped (4 total)'`
- example: `{'function': 'summary_line', 'args': [{'passed': 3, 'failed': 1, 'skipped': 0}], 'expected': '3 passed, 1 failed, 0 skipped (4 total)', 'source': 'failure:tests/test_summary.py:8', 'assertion': "self.assertEqual(summary_line({'passed': 3, 'failed': 1, 'skipped': 0}), '3 passed, 1 failed, 0 skipped (4 total)')", 'module_path': 'reports/summary.py'}`
- assertion_calls: `None`
- target_candidates: `None`
- refusal_reason: `None`

### tier1/task_queue

- Assertion form: `assertEqual(listcomp_over_call, literal_list)`
- Literal expected value exists: True (['alert', 'backup', 'cleanup'])
- Function call: not direct (call inside list comprehension)
- Verdict: parser (call wrapped in list comprehension is not detected)

Failing test line:
```
self.assertEqual(
```

Full failing output block:
```
======================================================================
FAIL: test_sort_tasks (tests.test_ordering.OrderingTests.test_sort_tasks)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-84fvs9b5/repo/tests/test_ordering.py", line 13, in test_sort_tasks
    self.assertEqual(
AssertionError: Lists differ: ['backup', 'cleanup', 'alert'] != ['alert', 'backup', 'cleanup']

First differing element 0:
'backup'
'alert'

- ['backup', 'cleanup', 'alert']
+ ['alert', 'backup', 'cleanup']

----------------------------------------------------------------------
Ran 3 tests in 0.001s

FAILED (failures=1)
```

CLI parse result:
- test_id: `tests.test_ordering.OrderingTests.test_sort_tasks`
- failing_assertion: `self.assertEqual([item['name'] for item in sort_tasks(tasks)], ['alert', 'backup', 'cleanup'])`
- error_line: `AssertionError: Lists differ: ['backup', 'cleanup', 'alert'] != ['alert', 'backup', 'cleanup']`
- example: `None`
- assertion_calls: `[{'function': 'sort_tasks', 'module_path': 'queuekit/ordering.py'}]`
- target_candidates: `[]`
- refusal_reason: `failing assertion does not expose a direct literal expected value; expected value is computed, aggregated, or indirect; refusing to guess an oracle`

### tier1/text_utils

- Assertion form: `assertEqual(call, literal)`
- Literal expected value exists: True ('')
- Function call: direct
- Verdict: repair (parser and target resolution both work; example extracted; gap is no repair strategy)

Failing test line:
```
self.assertEqual(first_word(""), "")
```

Full failing output block:
```
======================================================================
ERROR: test_first_word_empty (tests.test_words.WordTests.test_first_word_empty)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-qwkbxlqj/repo/tests/test_words.py", line 14, in test_first_word_empty
    self.assertEqual(first_word(""), "")
                     ^^^^^^^^^^^^^^
  File "/tmp/naroth-test-qwkbxlqj/repo/textkit/words.py", line 11, in first_word
    return text.split()[0]
           ~~~~~~~~~~~~^^^
IndexError: list index out of range

----------------------------------------------------------------------
Ran 3 tests in 0.001s

FAILED (errors=1)
```

CLI parse result:
- test_id: `tests.test_words.WordTests.test_first_word_empty`
- failing_assertion: `self.assertEqual(first_word(''), '')`
- error_line: `IndexError: list index out of range`
- example: `{'function': 'first_word', 'args': [''], 'expected': '', 'source': 'failure:tests/test_words.py:14', 'assertion': "self.assertEqual(first_word(''), '')", 'module_path': 'textkit/words.py'}`
- assertion_calls: `None`
- target_candidates: `None`
- refusal_reason: `None`

### tier1/stock_rows

- Assertion form: `assertEqual(call(variable), literal)`
- Literal expected value exists: True (10)
- Function call: direct
- Verdict: parser (non-literal argument blocks _call_example; target resolution partial)

Failing test line:
```
self.assertEqual(total_units(rows), 10)
```

Full failing output block:
```
======================================================================
ERROR: test_total_units (tests.test_totals.TotalsTests.test_total_units)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-t6yt53qt/repo/tests/test_totals.py", line 9, in test_total_units
    self.assertEqual(total_units(rows), 10)
                     ^^^^^^^^^^^^^^^^^
  File "/tmp/naroth-test-t6yt53qt/repo/stock/totals.py", line 6, in total_units
    return sum(row["units"] for row in rows)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
TypeError: unsupported operand type(s) for +: 'int' and 'str'

----------------------------------------------------------------------
Ran 3 tests in 0.001s

FAILED (errors=1)
```

CLI parse result:
- test_id: `tests.test_totals.TotalsTests.test_total_units`
- failing_assertion: `self.assertEqual(total_units(rows), 10)`
- error_line: `TypeError: unsupported operand type(s) for +: 'int' and 'str'`
- example: `None`
- assertion_calls: `[{'function': 'total_units', 'module_path': 'stock/totals.py'}]`
- target_candidates: `[{'function': 'total_units', 'path': 'stock/totals.py', 'line': 6}]`
- refusal_reason: `failing assertion does not expose a direct literal expected value; expected value is computed, aggregated, or indirect; refusing to guess an oracle`

### tier1/tag_limit

- Assertion form: `assertEqual(call(variable), computed_expr)`
- Literal expected value exists: False (none (computed: tags[:MAX_TAGS]))
- Function call: direct
- Verdict: parser (no literal expected value; example cannot be extracted)

Failing test line:
```
self.assertEqual(trim_tags(tags), tags[:MAX_TAGS])
```

Full failing output block:
```
======================================================================
FAIL: test_trim_tags_limit (tests.test_limits.LimitsTests.test_trim_tags_limit)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-lkb01_y9/repo/tests/test_limits.py", line 15, in test_trim_tags_limit
    self.assertEqual(trim_tags(tags), tags[:MAX_TAGS])
AssertionError: Lists differ: ['tag0', 'tag1', 'tag2', 'tag3', 'tag4'] != ['tag0', 'tag1', 'tag2', 'tag3', 'tag4', 'tag5', 'tag6', 'tag7', 'tag8', 'tag9']

Second list contains 5 additional elements.
First extra element 5:
'tag5'

- ['tag0', 'tag1', 'tag2', 'tag3', 'tag4']
+ ['tag0', 'tag1', 'tag2', 'tag3', 'tag4', 'tag5', 'tag6', 'tag7', 'tag8', 'tag9']

----------------------------------------------------------------------
Ran 3 tests in 0.001s

FAILED (failures=1)
```

CLI parse result:
- test_id: `tests.test_limits.LimitsTests.test_trim_tags_limit`
- failing_assertion: `self.assertEqual(trim_tags(tags), tags[:MAX_TAGS])`
- error_line: `AssertionError: Lists differ: ['tag0', 'tag1', 'tag2', 'tag3', 'tag4'] != ['tag0', 'tag1', 'tag2', 'tag3', 'tag4', 'tag5', 'tag6', 'tag7', 'tag8', 'tag9']`
- example: `None`
- assertion_calls: `[{'function': 'trim_tags', 'module_path': 'tagging/limits.py'}]`
- target_candidates: `[]`
- refusal_reason: `failing assertion does not expose a direct literal expected value; expected value is computed, aggregated, or indirect; refusing to guess an oracle`

### tier2/cart_rounding

- Assertion form: `assertEqual(call, literal)`
- Literal expected value exists: True (120)
- Function call: direct
- Verdict: repair (parser and target resolution both work; example extracted; gap is no repair strategy)

Failing test line:
```
self.assertEqual(tax_from_text("1,200"), 120)
```

Full failing output block:
```
======================================================================
ERROR: test_tax_with_thousands_separator (tests.test_tax.TaxTests.test_tax_with_thousands_separator)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-u4j1p9x3/repo/tests/test_tax.py", line 8, in test_tax_with_thousands_separator
    self.assertEqual(tax_from_text("1,200"), 120)
                     ^^^^^^^^^^^^^^^^^^^^^^
  File "/tmp/naroth-test-u4j1p9x3/repo/cart/charges.py", line 16, in tax_from_text
    return parse_cents(text) * 10 // 100
           ^^^^^^^^^^^^^^^^^
  File "/tmp/naroth-test-u4j1p9x3/repo/cart/money.py", line 6, in parse_cents
    return int(text)
           ^^^^^^^^^
ValueError: invalid literal for int() with base 10: '1,200'

----------------------------------------------------------------------
Ran 3 tests in 0.001s

FAILED (errors=1)
```

CLI parse result:
- test_id: `tests.test_tax.TaxTests.test_tax_with_thousands_separator`
- failing_assertion: `self.assertEqual(tax_from_text('1,200'), 120)`
- error_line: `ValueError: invalid literal for int() with base 10: '1,200'`
- example: `{'function': 'tax_from_text', 'args': ['1,200'], 'expected': 120, 'source': 'failure:tests/test_tax.py:8', 'assertion': "self.assertEqual(tax_from_text('1,200'), 120)", 'module_path': 'cart/charges.py'}`
- assertion_calls: `None`
- target_candidates: `None`
- refusal_reason: `None`

### tier2/agenda_spans

- Assertion form: `assertEqual(call(variable), literal)`
- Literal expected value exists: True (135)
- Function call: direct
- Verdict: parser (non-literal argument blocks _call_example; target resolution partial)

Failing test line:
```
self.assertEqual(total_minutes(events), 135)
```

Full failing output block:
```
======================================================================
ERROR: test_total_minutes_sum (tests.test_agenda.AgendaTests.test_total_minutes_sum)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-3r2vanx4/repo/tests/test_agenda.py", line 14, in test_total_minutes_sum
    self.assertEqual(total_minutes(events), 135)
                     ^^^^^^^^^^^^^^^^^^^^^
  File "/tmp/naroth-test-3r2vanx4/repo/scheduling/agenda.py", line 16, in total_minutes
    return sum(event_span(event) for event in events)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/tmp/naroth-test-3r2vanx4/repo/scheduling/agenda.py", line 16, in <genexpr>
    return sum(event_span(event) for event in events)
               ^^^^^^^^^^^^^^^^^
  File "/tmp/naroth-test-3r2vanx4/repo/scheduling/agenda.py", line 11, in event_span
    return span_minutes(end, start)
           ^^^^^^^^^^^^^^^^^^^^^^^^
  File "/tmp/naroth-test-3r2vanx4/repo/scheduling/spans.py", line 7, in span_minutes
    raise ValueError("end must not be before start")
ValueError: end must not be before start

----------------------------------------------------------------------
Ran 3 tests in 0.001s

FAILED (errors=1)
```

CLI parse result:
- test_id: `tests.test_agenda.AgendaTests.test_total_minutes_sum`
- failing_assertion: `self.assertEqual(total_minutes(events), 135)`
- error_line: `ValueError: end must not be before start`
- example: `None`
- assertion_calls: `[{'function': 'total_minutes', 'module_path': 'scheduling/agenda.py'}]`
- target_candidates: `[{'function': 'span_minutes', 'path': 'scheduling/spans.py', 'line': 7}, {'function': 'event_span', 'path': 'scheduling/agenda.py', 'line': 11}, {'function': '<genexpr>', 'path': 'scheduling/agenda.py', 'line': 16}, {'function': 'total_minutes', 'path': 'scheduling/agenda.py', 'line': 16}]`
- refusal_reason: `failing assertion does not expose a direct literal expected value; expected value is computed, aggregated, or indirect; refusing to guess an oracle`

### tier2/grade_summary

- Assertion form: `assertEqual(subscript(call), literal)`
- Literal expected value exists: True (3)
- Function call: not direct (call inside subscript)
- Verdict: parser (call wrapped in subscript is not detected)

Failing test line:
```
self.assertEqual(summarize([59, 60, 61, 90])["passed"], 3)
```

Full failing output block:
```
======================================================================
FAIL: test_summary_count_with_boundary (tests.test_report.ReportTests.test_summary_count_with_boundary)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-krekqv2n/repo/tests/test_report.py", line 8, in test_summary_count_with_boundary
    self.assertEqual(summarize([59, 60, 61, 90])["passed"], 3)
AssertionError: 2 != 3

----------------------------------------------------------------------
Ran 3 tests in 0.002s

FAILED (failures=1)
```

CLI parse result:
- test_id: `tests.test_report.ReportTests.test_summary_count_with_boundary`
- failing_assertion: `self.assertEqual(summarize([59, 60, 61, 90])['passed'], 3)`
- error_line: `AssertionError: 2 != 3`
- example: `None`
- assertion_calls: `[{'function': 'summarize', 'module_path': 'grades/report.py'}]`
- target_candidates: `[]`
- refusal_reason: `failing assertion does not expose a direct literal expected value; expected value is computed, aggregated, or indirect; refusing to guess an oracle`

### tier2/discount_guard

- Assertion form: `assertEqual(call, literal)`
- Literal expected value exists: True (200)
- Function call: direct
- Verdict: repair (parser and target resolution both work; example extracted; gap is no repair strategy)

Failing test line:
```
self.assertEqual(discount_price(250, 20), 200)
```

Full failing output block:
```
======================================================================
ERROR: test_high_price_discount (tests.test_discounts.DiscountTests.test_high_price_discount)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-kbnur3n3/repo/tests/test_discounts.py", line 8, in test_high_price_discount
    self.assertEqual(discount_price(250, 20), 200)
                     ^^^^^^^^^^^^^^^^^^^^^^^
  File "/tmp/naroth-test-kbnur3n3/repo/pricing/discounts.py", line 7, in discount_price
    raise ValueError("price must be between 0 and 100")
ValueError: price must be between 0 and 100

----------------------------------------------------------------------
Ran 3 tests in 0.001s

FAILED (errors=1)
```

CLI parse result:
- test_id: `tests.test_discounts.DiscountTests.test_high_price_discount`
- failing_assertion: `self.assertEqual(discount_price(250, 20), 200)`
- error_line: `ValueError: price must be between 0 and 100`
- example: `{'function': 'discount_price', 'args': [250, 20], 'expected': 200, 'source': 'failure:tests/test_discounts.py:8', 'assertion': 'self.assertEqual(discount_price(250, 20), 200)', 'module_path': 'pricing/discounts.py'}`
- assertion_calls: `None`
- target_candidates: `None`
- refusal_reason: `None`

### tier2/slug_tools

- Assertion form: `assertEqual(call, literal)`
- Literal expected value exists: True (3)
- Function call: direct
- Verdict: repair (parser and target resolution both work; example extracted; gap is no repair strategy)

Failing test line:
```
self.assertEqual(word_count("one\ttwo\nthree"), 3)
```

Full failing output block:
```
======================================================================
FAIL: test_whitespace_word_count (tests.test_wording.WordingTests.test_whitespace_word_count)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-aghyx_b7/repo/tests/test_wording.py", line 9, in test_whitespace_word_count
    self.assertEqual(word_count("one\ttwo\nthree"), 3)
AssertionError: 1 != 3

----------------------------------------------------------------------
Ran 3 tests in 0.000s

FAILED (failures=1)
```

CLI parse result:
- test_id: `tests.test_wording.WordingTests.test_whitespace_word_count`
- failing_assertion: `self.assertEqual(word_count('one\ttwo\nthree'), 3)`
- error_line: `AssertionError: 1 != 3`
- example: `{'function': 'word_count', 'args': ['one\ttwo\nthree'], 'expected': 3, 'source': 'failure:tests/test_wording.py:9', 'assertion': "self.assertEqual(word_count('one\\ttwo\\nthree'), 3)", 'module_path': 'textops/core.py'}`
- assertion_calls: `None`
- target_candidates: `None`
- refusal_reason: `None`

### tier2/coupon_order

- Assertion form: `assertEqual(call(variable), literal)`
- Literal expected value exists: True (['SAVE25', 'SAVE10', 'SAVE10B'])
- Function call: direct
- Verdict: parser (non-literal argument blocks _call_example; target resolution partial)

Failing test line:
```
self.assertEqual(apply_codes(coupons), ["SAVE25", "SAVE10", "SAVE10B"])
```

Full failing output block:
```
======================================================================
FAIL: test_apply_order (tests.test_engine.EngineTests.test_apply_order)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-budn77wh/repo/tests/test_engine.py", line 13, in test_apply_order
    self.assertEqual(apply_codes(coupons), ["SAVE25", "SAVE10", "SAVE10B"])
AssertionError: Lists differ: ['SAVE10', 'SAVE10B', 'SAVE25'] != ['SAVE25', 'SAVE10', 'SAVE10B']

First differing element 0:
'SAVE10'
'SAVE25'

- ['SAVE10', 'SAVE10B', 'SAVE25']
+ ['SAVE25', 'SAVE10', 'SAVE10B']

----------------------------------------------------------------------
Ran 3 tests in 0.001s

FAILED (failures=1)
```

CLI parse result:
- test_id: `tests.test_engine.EngineTests.test_apply_order`
- failing_assertion: `self.assertEqual(apply_codes(coupons), ['SAVE25', 'SAVE10', 'SAVE10B'])`
- error_line: `AssertionError: Lists differ: ['SAVE10', 'SAVE10B', 'SAVE25'] != ['SAVE25', 'SAVE10', 'SAVE10B']`
- example: `None`
- assertion_calls: `[{'function': 'apply_codes', 'module_path': 'promotions/engine.py'}]`
- target_candidates: `[]`
- refusal_reason: `failing assertion does not expose a direct literal expected value; expected value is computed, aggregated, or indirect; refusing to guess an oracle`

### tier2/order_parser

- Assertion form: `assertEqual(call, literal)`
- Literal expected value exists: True (750)
- Function call: direct
- Verdict: repair (parser and target resolution both work; example extracted; gap is no repair strategy)

Failing test line:
```
self.assertEqual(line_total({"price_cents": 250, "quantity": 3}), 750)
```

Full failing output block:
```
======================================================================
ERROR: test_line_total_with_quantity (tests.test_total.TotalTests.test_line_total_with_quantity)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-q64d96_2/repo/tests/test_total.py", line 9, in test_line_total_with_quantity
    self.assertEqual(line_total({"price_cents": 250, "quantity": 3}), 750)
                     ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/tmp/naroth-test-q64d96_2/repo/orders/normalize.py", line 9, in line_total
    quantity = require_positive(record.get("count"), "quantity")
               ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/tmp/naroth-test-q64d96_2/repo/orders/fields.py", line 6, in require_positive
    if value <= 0:
       ^^^^^^^^^^
TypeError: '<=' not supported between instances of 'NoneType' and 'int'

----------------------------------------------------------------------
Ran 3 tests in 0.001s

FAILED (errors=1)
```

CLI parse result:
- test_id: `tests.test_total.TotalTests.test_line_total_with_quantity`
- failing_assertion: `self.assertEqual(line_total({'price_cents': 250, 'quantity': 3}), 750)`
- error_line: `TypeError: '<=' not supported between instances of 'NoneType' and 'int'`
- example: `{'function': 'line_total', 'args': [{'price_cents': 250, 'quantity': 3}], 'expected': 750, 'source': 'failure:tests/test_total.py:9', 'assertion': "self.assertEqual(line_total({'price_cents': 250, 'quantity': 3}), 750)", 'module_path': 'orders/normalize.py'}`
- assertion_calls: `None`
- target_candidates: `None`
- refusal_reason: `None`

### tier2/report_filter

- Assertion form: `assertEqual(call, literal)`
- Literal expected value exists: True (2)
- Function call: direct
- Verdict: repair (parser and target resolution both work; example extracted; gap is no repair strategy)

Failing test line:
```
self.assertEqual(count_over([10, 45, 80], "40%"), 2)
```

Full failing output block:
```
======================================================================
ERROR: test_count_over_percent_limit (tests.test_metrics.MetricTests.test_count_over_percent_limit)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-lsp2w1zg/repo/tests/test_metrics.py", line 8, in test_count_over_percent_limit
    self.assertEqual(count_over([10, 45, 80], "40%"), 2)
                     ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/tmp/naroth-test-lsp2w1zg/repo/reports/metrics.py", line 8, in count_over
    bound = to_int(limit)
            ^^^^^^^^^^^^^
  File "/tmp/naroth-test-lsp2w1zg/repo/reports/coerce.py", line 6, in to_int
    return int(str(value).strip())
           ^^^^^^^^^^^^^^^^^^^^^^^
ValueError: invalid literal for int() with base 10: '40%'

----------------------------------------------------------------------
Ran 4 tests in 0.001s

FAILED (errors=1)
```

CLI parse result:
- test_id: `tests.test_metrics.MetricTests.test_count_over_percent_limit`
- failing_assertion: `self.assertEqual(count_over([10, 45, 80], '40%'), 2)`
- error_line: `ValueError: invalid literal for int() with base 10: '40%'`
- example: `{'function': 'count_over', 'args': [[10, 45, 80], '40%'], 'expected': 2, 'source': 'failure:tests/test_metrics.py:8', 'assertion': "self.assertEqual(count_over([10, 45, 80], '40%'), 2)", 'module_path': 'reports/metrics.py'}`
- assertion_calls: `None`
- target_candidates: `None`
- refusal_reason: `None`

### tier2/access_guard

- Assertion form: `assertEqual(call, literal)`
- Literal expected value exists: True (4)
- Function call: direct
- Verdict: repair (parser and target resolution both work; example extracted; gap is no repair strategy)

Failing test line:
```
self.assertEqual(access_level("staff", 2), 4)
```

Full failing output block:
```
======================================================================
ERROR: test_access_level_valid (tests.test_access.AccessTests.test_access_level_valid)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-qy_90cew/repo/tests/test_access.py", line 8, in test_access_level_valid
    self.assertEqual(access_level("staff", 2), 4)
                     ^^^^^^^^^^^^^^^^^^^^^^^^
  File "/tmp/naroth-test-qy_90cew/repo/shipping/access.py", line 14, in access_level
    raise ValueError("unknown role: " + str(years))
ValueError: unknown role: 2

----------------------------------------------------------------------
Ran 4 tests in 0.001s

FAILED (errors=1)
```

CLI parse result:
- test_id: `tests.test_access.AccessTests.test_access_level_valid`
- failing_assertion: `self.assertEqual(access_level('staff', 2), 4)`
- error_line: `ValueError: unknown role: 2`
- example: `{'function': 'access_level', 'args': ['staff', 2], 'expected': 4, 'source': 'failure:tests/test_access.py:8', 'assertion': "self.assertEqual(access_level('staff', 2), 4)", 'module_path': 'shipping/access.py'}`
- assertion_calls: `None`
- target_candidates: `None`
- refusal_reason: `None`

### tier2/ranking_pipeline

- Assertion form: `assertEqual(call(variable), literal)`
- Literal expected value exists: True (['1. Ada', '2. Zoe', '3. Mia'])
- Function call: direct
- Verdict: parser (non-literal argument blocks _call_example; target resolution partial)

Failing test line:
```
self.assertEqual(rank_rows(records), ["1. Ada", "2. Zoe", "3. Mia"])
```

Full failing output block:
```
======================================================================
ERROR: test_rank_labels_order (tests.test_ranks.RankTests.test_rank_labels_order)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-yuerflqd/repo/tests/test_ranks.py", line 14, in test_rank_labels_order
    self.assertEqual(rank_rows(records), ["1. Ada", "2. Zoe", "3. Mia"])
                     ^^^^^^^^^^^^^^^^^^
  File "/tmp/naroth-test-yuerflqd/repo/ranking/order.py", line 9, in rank_rows
    return [rank_label(index, item.get("title")) for index, item in enumerate(ordered, 1)]
            ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/tmp/naroth-test-yuerflqd/repo/ranking/formatting.py", line 7, in rank_label
    raise ValueError("name must be a non-empty string")
ValueError: name must be a non-empty string

----------------------------------------------------------------------
Ran 3 tests in 0.001s

FAILED (errors=1)
```

CLI parse result:
- test_id: `tests.test_ranks.RankTests.test_rank_labels_order`
- failing_assertion: `self.assertEqual(rank_rows(records), ['1. Ada', '2. Zoe', '3. Mia'])`
- error_line: `ValueError: name must be a non-empty string`
- example: `None`
- assertion_calls: `[{'function': 'rank_rows', 'module_path': 'ranking/order.py'}]`
- target_candidates: `[{'function': 'rank_label', 'path': 'ranking/formatting.py', 'line': 7}, {'function': 'rank_rows', 'path': 'ranking/order.py', 'line': 9}]`
- refusal_reason: `failing assertion does not expose a direct literal expected value; expected value is computed, aggregated, or indirect; refusing to guess an oracle`

### tier3/two_calls

- Assertion form: `assertEqual(list_of_calls, literal_list)`
- Literal expected value exists: True (['3 items', '1 item'])
- Function call: not direct (calls inside list literal)
- Verdict: parser (list literal containing calls is not handled)

Failing test line:
```
self.assertEqual(
```

Full failing output block:
```
======================================================================
FAIL: test_two_labels (tests.test_items.ItemTests.test_two_labels)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-e9r3nn5b/repo/tests/test_items.py", line 8, in test_two_labels
    self.assertEqual(
AssertionError: Lists differ: ['3 item', '1 items'] != ['3 items', '1 item']

First differing element 0:
'3 item'
'3 items'

- ['3 item', '1 items']
+ ['3 items', '1 item']

----------------------------------------------------------------------
Ran 3 tests in 0.001s

FAILED (failures=1)
```

CLI parse result:
- test_id: `tests.test_items.ItemTests.test_two_labels`
- failing_assertion: `self.assertEqual([item_label(3, 'item'), item_label(1, 'item')], ['3 items', '1 item'])`
- error_line: `AssertionError: Lists differ: ['3 item', '1 items'] != ['3 items', '1 item']`
- example: `None`
- assertion_calls: `[{'function': 'item_label', 'module_path': 'labels/items.py'}]`
- target_candidates: `[]`
- refusal_reason: `failing assertion does not expose a direct literal expected value; expected value is computed, aggregated, or indirect; refusing to guess an oracle`

### tier3/default_delay

- Assertion form: `assertEqual(call, literal)`
- Literal expected value exists: True (20)
- Function call: direct
- Verdict: repair (parser and target resolution both work; example extracted; gap is no repair strategy)

Failing test line:
```
self.assertEqual(wait_seconds(2), 20)
```

Full failing output block:
```
======================================================================
FAIL: test_default_base (tests.test_delay.DelayTests.test_default_base)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-e7vw4ykd/repo/tests/test_delay.py", line 8, in test_default_base
    self.assertEqual(wait_seconds(2), 20)
AssertionError: 4 != 20

----------------------------------------------------------------------
Ran 4 tests in 0.000s

FAILED (failures=1)
```

CLI parse result:
- test_id: `tests.test_delay.DelayTests.test_default_base`
- failing_assertion: `self.assertEqual(wait_seconds(2), 20)`
- error_line: `AssertionError: 4 != 20`
- example: `{'function': 'wait_seconds', 'args': [2], 'expected': 20, 'source': 'failure:tests/test_delay.py:8', 'assertion': 'self.assertEqual(wait_seconds(2), 20)', 'module_path': 'scheduler/delay.py'}`
- assertion_calls: `None`
- target_candidates: `None`
- refusal_reason: `None`

### tier3/empty_input

- Assertion form: `assertEqual(call, literal)`
- Literal expected value exists: True (0)
- Function call: direct
- Verdict: repair (parser and target resolution both work; example extracted; gap is no repair strategy)

Failing test line:
```
self.assertEqual(average([]), 0)
```

Full failing output block:
```
======================================================================
ERROR: test_average_empty (tests.test_stats.StatsTests.test_average_empty)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-c2ty56kn/repo/tests/test_stats.py", line 8, in test_average_empty
    self.assertEqual(average([]), 0)
                     ^^^^^^^^^^^
  File "/tmp/naroth-test-c2ty56kn/repo/stats/aggregate.py", line 7, in average
    raise ValueError("values must not be empty")
ValueError: values must not be empty

----------------------------------------------------------------------
Ran 4 tests in 0.001s

FAILED (errors=1)
```

CLI parse result:
- test_id: `tests.test_stats.StatsTests.test_average_empty`
- failing_assertion: `self.assertEqual(average([]), 0)`
- error_line: `ValueError: values must not be empty`
- example: `{'function': 'average', 'args': [[]], 'expected': 0, 'source': 'failure:tests/test_stats.py:8', 'assertion': 'self.assertEqual(average([]), 0)', 'module_path': 'stats/aggregate.py'}`
- assertion_calls: `None`
- target_candidates: `None`
- refusal_reason: `None`

### tier3/dict_key

- Assertion form: `assertEqual(call, literal)`
- Literal expected value exists: True (10)
- Function call: direct
- Verdict: repair (parser and target resolution both work; example extracted; gap is no repair strategy)

Failing test line:
```
self.assertEqual(stock_total({"warehouse": 4, "store": 6}), 10)
```

Full failing output block:
```
======================================================================
FAIL: test_total_with_store (tests.test_summary.SummaryTests.test_total_with_store)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-phw70ta0/repo/tests/test_summary.py", line 8, in test_total_with_store
    self.assertEqual(stock_total({"warehouse": 4, "store": 6}), 10)
AssertionError: 4 != 10

----------------------------------------------------------------------
Ran 4 tests in 0.000s

FAILED (failures=1)
```

CLI parse result:
- test_id: `tests.test_summary.SummaryTests.test_total_with_store`
- failing_assertion: `self.assertEqual(stock_total({'warehouse': 4, 'store': 6}), 10)`
- error_line: `AssertionError: 4 != 10`
- example: `{'function': 'stock_total', 'args': [{'warehouse': 4, 'store': 6}], 'expected': 10, 'source': 'failure:tests/test_summary.py:8', 'assertion': "self.assertEqual(stock_total({'warehouse': 4, 'store': 6}), 10)", 'module_path': 'inventory/summary.py'}`
- assertion_calls: `None`
- target_candidates: `None`
- refusal_reason: `None`

### tier3/two_edits

- Assertion form: `assertEqual(call, literal)`
- Literal expected value exists: True (4000)
- Function call: direct
- Verdict: repair (parser and target resolution both work; example extracted; gap is no repair strategy)

Failing test line:
```
self.assertEqual(discounted_total("$50", 20), 4000)
```

Full failing output block:
```
======================================================================
FAIL: test_discounted_total (tests.test_pricing.PricingTests.test_discounted_total)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/tmp/naroth-test-egx1mb5d/repo/tests/test_pricing.py", line 9, in test_discounted_total
    self.assertEqual(discounted_total("$50", 20), 4000)
AssertionError: 600 != 4000

----------------------------------------------------------------------
Ran 4 tests in 0.000s

FAILED (failures=1)
```

CLI parse result:
- test_id: `tests.test_pricing.PricingTests.test_discounted_total`
- failing_assertion: `self.assertEqual(discounted_total('$50', 20), 4000)`
- error_line: `AssertionError: 600 != 4000`
- example: `{'function': 'discounted_total', 'args': ['$50', 20], 'expected': 4000, 'source': 'failure:tests/test_pricing.py:9', 'assertion': "self.assertEqual(discounted_total('$50', 20), 4000)", 'module_path': 'pricing/discount.py'}`
- assertion_calls: `None`
- target_candidates: `None`
- refusal_reason: `None`
