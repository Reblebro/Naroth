# Round 119 strategy spec

Head: `1599ecbebcd61f8afb51aad4bbcff216d5f6a893`. Scope: 16 rows with a literal example (strategy spec); 8 parser rows in second section. All 16 hand fixes applied cleanly and their tests pass.

## Ranked strategies (by rows covered)

| Rank | Strategy | Rows | Row ids |
| --- | --- | --- | --- |
| 1 | name or key correction | 5 | tier2/access_guard, tier3/dict_key, tier2/discount_guard, tier2/order_parser, tier1/result_summary |
| 2 | constant or default value change | 4 | tier1/config_exit, tier3/default_delay, tier3/empty_input, tier1/retry_schedule |
| 3 | method or conversion fix | 4 | tier2/cart_rounding, tier2/report_filter, tier2/slug_tools, tier1/text_utils |
| 4 | operator or arithmetic change | 3 | tier1/kitchen_units, tier1/paged_list, tier3/two_edits |

### S2 name or key correction: name or key correction (5 rows)

- Body rule: The function body is one return statement (or a guard ladder) referencing an identifier or string key, and the defect is a wrong name/key/variable.
- Evidence needed: A literal example whose input contains the correct key or name and whose expected value follows from it.
- Edit allowed: Change one identifier or string key in the body to the one present in the example input.
- Refusal rules: refuse unless the example is a literal; refuse unless exactly one identifier or string key in the body differs from a key/name present in the example input; refuse when more than one candidate name/key makes the example pass.

### S1 constant or default value change: constant or default value change (4 rows)

- Body rule: The function body is one return statement (or a guard ladder ending in one return of a constant), and the defect is a wrong literal constant or default argument value.
- Evidence needed: A literal expected value from the failing assertion.
- Edit allowed: Replace one literal constant or default argument value with the literal from the example.
- Refusal rules: refuse unless every example expected value is a literal; refuse unless the body is one return (or a guard ladder with a single constant return); refuse when two candidate constants both make the example pass; refuse when the expected value is computed, not literal.

### S4 method or conversion fix: method or conversion fix (4 rows)

- Body rule: The function body is a single return calling a method or conversion, and the defect is a wrong method call or a missing conversion.
- Evidence needed: An input containing a non-standard token (comma, percent sign, tab, newline, or empty).
- Edit allowed: Change one method call, or wrap one argument in a conversion.
- Refusal rules: refuse unless the example is a literal; refuse unless the body is a single return; refuse when two candidate methods or conversions both pass.

### S3 operator or arithmetic change: operator or arithmetic change (3 rows)

- Body rule: The function body is a single return expression, and the defect is a wrong binary operator or an off-by-one in an index.
- Evidence needed: A literal expected value that differs from the actual only by the operator or by one in an index.
- Edit allowed: Change one binary operator, or add/remove a single +/-1 in an index expression.
- Refusal rules: refuse unless the body is a single return expression; refuse unless exactly one operator or off-by-one change makes the example pass; refuse when two candidate operators both pass.

## Per row (16 strategy rows)

### tier1/config_exit

- Target function: `confcheck.validator.config_exit_code`
- Strategy: S1 constant or default value change
- Hand-fix test command: `python3 -B -m unittest tests.test_validator -q`
- Hand-fix result: `OK`

Current body:
```python
def config_exit_code(config):
    """Return 0 for a valid config, 1 for a missing field, 2 for a non-mapping."""
    if not isinstance(config, dict):
        return 2
    if not config.get("name") or not config.get("port"):
        return 1
    return 1
```

Hand-fixed body (makes the tests pass):
```python
def config_exit_code(config):
    """Return 0 for a valid config, 1 for a missing field, 2 for a non-mapping."""
    if not isinstance(config, dict):
        return 2
    if not config.get("name") or not config.get("port"):
        return 1
    return 0
```

Refusal condition: refuse unless every example expected value is a literal; refuse unless the body is one return (or a guard ladder with a single constant return); refuse when two candidate constants both make the example pass; refuse when the expected value is computed, not literal.

### tier3/default_delay

- Target function: `scheduler.delay.wait_seconds`
- Strategy: S1 constant or default value change
- Hand-fix test command: `python3 -B -m unittest tests.test_delay -q`
- Hand-fix result: `OK`

Current body:
```python
def wait_seconds(attempt, base_seconds=1):
    """Return wait seconds for a zero-based attempt; default base is 5 seconds."""
    return base_seconds * (2 ** attempt)
```

Hand-fixed body (makes the tests pass):
```python
def wait_seconds(attempt, base_seconds=5):
    """Return wait seconds for a zero-based attempt; default base is 5 seconds."""
    return base_seconds * (2 ** attempt)
```

Refusal condition: refuse unless every example expected value is a literal; refuse unless the body is one return (or a guard ladder with a single constant return); refuse when two candidate constants both make the example pass; refuse when the expected value is computed, not literal.

### tier3/empty_input

- Target function: `stats.aggregate.average`
- Strategy: S1 constant or default value change
- Hand-fix test command: `python3 -B -m unittest tests.test_stats -q`
- Hand-fix result: `OK`

Current body:
```python
def average(values):
    """Return the average of values, or 0 for an empty list."""
    if not values:
        raise ValueError("values must not be empty")
    return sum(values) / len(values)
```

Hand-fixed body (makes the tests pass):
```python
def average(values):
    """Return the average of values, or 0 for an empty list."""
    if not values:
        return 0
    return sum(values) / len(values)
```

Refusal condition: refuse unless every example expected value is a literal; refuse unless the body is one return (or a guard ladder with a single constant return); refuse when two candidate constants both make the example pass; refuse when the expected value is computed, not literal.

### tier1/retry_schedule

- Target function: `retry.delays.retry_delays`
- Strategy: S1 constant or default value change
- Hand-fix test command: `python3 -B -m unittest tests.test_delays -q`
- Hand-fix result: `OK`

Current body:
```python
def retry_delays(attempts, base_seconds=DEFAULT_BASE_SECONDS):
    """Return the delay in seconds before each retry attempt."""
    if attempts < 0:
        raise ValueError("attempts must not be negative")
    return [base_seconds * (2 ** index) for index in range(attempts)]
```

Hand-fixed body (makes the tests pass):
```python
def retry_delays(attempts, base_seconds=DEFAULT_BASE_SECONDS):
    """Return the delay in seconds before each retry attempt."""
    if attempts < 0:
        raise ValueError("attempts must not be negative")
    return [base_seconds * (2 ** index) for index in range(attempts)]
```

Refusal condition: refuse unless every example expected value is a literal; refuse unless the body is one return (or a guard ladder with a single constant return); refuse when two candidate constants both make the example pass; refuse when the expected value is computed, not literal.

### tier2/access_guard

- Target function: `shipping.access.access_level`
- Strategy: S2 name or key correction
- Hand-fix test command: `python3 -B -m unittest tests.test_access -q`
- Hand-fix result: `OK`

Current body:
```python
def access_level(role, years):
    """Return an access level for a known role and years of service (0 to 10)."""
    if years not in ROLES:
        raise ValueError("unknown role: " + str(years))
    if not 0 <= role <= 10:
        raise ValueError("years must be between 0 and 10")
    return ROLES[role] + min(years, 3)
```

Hand-fixed body (makes the tests pass):
```python
def access_level(role, years):
    """Return an access level for a known role and years of service (0 to 10)."""
    if role not in ROLES:
        raise ValueError("unknown role: " + str(role))
    if not 0 <= years <= 10:
        raise ValueError("years must be between 0 and 10")
    return ROLES[role] + min(years, 3)
```

Refusal condition: refuse unless the example is a literal; refuse unless exactly one identifier or string key in the body differs from a key/name present in the example input; refuse when more than one candidate name/key makes the example pass.

### tier3/dict_key

- Target function: `inventory.summary.stock_total`
- Strategy: S2 name or key correction
- Hand-fix test command: `python3 -B -m unittest tests.test_summary -q`
- Hand-fix result: `OK`

Current body:
```python
def stock_total(record):
    """Return total units from a record with warehouse and store keys."""
    return record.get("warehouse", 0) + record.get("storage", 0)
```

Hand-fixed body (makes the tests pass):
```python
def stock_total(record):
    """Return total units from a record with warehouse and store keys."""
    return record.get("warehouse", 0) + record.get("store", 0)
```

Refusal condition: refuse unless the example is a literal; refuse unless exactly one identifier or string key in the body differs from a key/name present in the example input; refuse when more than one candidate name/key makes the example pass.

### tier2/discount_guard

- Target function: `pricing.discounts.discount_price`
- Strategy: S2 name or key correction
- Hand-fix test command: `python3 -B -m unittest tests.test_discounts -q`
- Hand-fix result: `OK`

Current body:
```python
def discount_price(price, percent):
    """Return price after a percent discount; percent must be 0 to 100."""
    if price < 0 or price > 100:
        raise ValueError("price must be between 0 and 100")
    return price - price * percent // 100
```

Hand-fixed body (makes the tests pass):
```python
def discount_price(price, percent):
    """Return price after a percent discount; percent must be 0 to 100."""
    if percent < 0 or percent > 100:
        raise ValueError("percent must be between 0 and 100")
    return price - price * percent // 100
```

Refusal condition: refuse unless the example is a literal; refuse unless exactly one identifier or string key in the body differs from a key/name present in the example input; refuse when more than one candidate name/key makes the example pass.

### tier2/order_parser

- Target function: `orders.normalize.line_total`
- Strategy: S2 name or key correction
- Hand-fix test command: `python3 -B -m unittest tests.test_total -q`
- Hand-fix result: `OK`

Current body:
```python
def line_total(record):
    """Return quantity times unit price in cents."""
    price = require_positive(record["price_cents"], "price_cents")
    quantity = require_positive(record.get("count"), "quantity")
    return quantity * price
```

Hand-fixed body (makes the tests pass):
```python
def line_total(record):
    """Return quantity times unit price in cents."""
    price = require_positive(record["price_cents"], "price_cents")
    quantity = require_positive(record["quantity"], "quantity")
    return quantity * price
```

Refusal condition: refuse unless the example is a literal; refuse unless exactly one identifier or string key in the body differs from a key/name present in the example input; refuse when more than one candidate name/key makes the example pass.

### tier1/result_summary

- Target function: `reports.summary.summary_line`
- Strategy: S2 name or key correction
- Hand-fix test command: `python3 -B -m unittest tests.test_summary -q`
- Hand-fix result: `OK`

Current body:
```python
def summary_line(result):
    """Return a short text line for a result mapping with passed, failed, skipped keys."""
    passed = result.get("pass", 0)
    failed = result.get("failed", 0)
    skipped = result.get("skipped", 0)
    total = result.get("total")
    if total is None:
        total = passed + failed + skipped
    return f"{passed} passed, {failed} failed, {skipped} skipped ({total} total)"
```

Hand-fixed body (makes the tests pass):
```python
def summary_line(result):
    """Return a short text line for a result mapping with passed, failed, skipped keys."""
    passed = result.get("passed", 0)
    failed = result.get("failed", 0)
    skipped = result.get("skipped", 0)
    total = result.get("total")
    if total is None:
        total = passed + failed + skipped
    return f"{passed} passed, {failed} failed, {skipped} skipped ({total} total)"
```

Refusal condition: refuse unless the example is a literal; refuse unless exactly one identifier or string key in the body differs from a key/name present in the example input; refuse when more than one candidate name/key makes the example pass.

### tier1/kitchen_units

- Target function: `kitchen.conversions.tablespoons_to_teaspoons`
- Strategy: S3 operator or arithmetic change
- Hand-fix test command: `python3 -B -m unittest tests.test_conversions -q`
- Hand-fix result: `OK`

Current body:
```python
def tablespoons_to_teaspoons(tablespoons):
    """Return teaspoons for a number of tablespoons."""
    return tablespoons + 3
```

Hand-fixed body (makes the tests pass):
```python
def tablespoons_to_teaspoons(tablespoons):
    """Return teaspoons for a number of tablespoons."""
    return tablespoons * 3
```

Refusal condition: refuse unless the body is a single return expression; refuse unless exactly one operator or off-by-one change makes the example pass; refuse when two candidate operators both pass.

### tier1/paged_list

- Target function: `paging.slices.page_slice`
- Strategy: S3 operator or arithmetic change
- Hand-fix test command: `python3 -B -m unittest tests.test_slices -q`
- Hand-fix result: `OK`

Current body:
```python
def page_slice(items, page, per_page):
    """Return the items on a 1-based page."""
    if page < 1 or per_page < 1:
        raise ValueError("page and per_page must be positive")
    start = (page - 1) * per_page
    end = start + per_page - 1
    return items[start:end]
```

Hand-fixed body (makes the tests pass):
```python
def page_slice(items, page, per_page):
    """Return the items on a 1-based page."""
    if page < 1 or per_page < 1:
        raise ValueError("page and per_page must be positive")
    start = (page - 1) * per_page
    end = start + per_page
    return items[start:end]
```

Refusal condition: refuse unless the body is a single return expression; refuse unless exactly one operator or off-by-one change makes the example pass; refuse when two candidate operators both pass.

### tier3/two_edits

- Target function: `pricing.discount.discounted_total`
- Strategy: S3 operator or arithmetic change
- Hand-fix test command: `python3 -B -m unittest tests.test_pricing -q`
- Hand-fix result: `OK`

Current body:
```python
def discounted_total(price_text, percent):
    """Return total cents after a percent discount."""
    return parse_price(price_text) + parse_price(price_text) * percent // 100
```

Hand-fixed body (makes the tests pass):
```python
def discounted_total(price_text, percent):
    """Return total cents after a percent discount."""
    return parse_price(price_text) - parse_price(price_text) * percent // 100
```

Refusal condition: refuse unless the body is a single return expression; refuse unless exactly one operator or off-by-one change makes the example pass; refuse when two candidate operators both pass.

### tier2/cart_rounding

- Target function: `cart.charges.tax_from_text`
- Strategy: S4 method or conversion fix
- Hand-fix test command: `python3 -B -m unittest tests.test_tax -q`
- Hand-fix result: `OK`

Current body:
```python
def tax_from_text(text):
    """Return 10 percent tax in cents, rounded down."""
    return parse_cents(text) * 10 // 100
```

Hand-fixed body (makes the tests pass):
```python
def tax_from_text(text):
    """Return 10 percent tax in cents, rounded down."""
    return parse_cents(text) * 10 // 100
```

Refusal condition: refuse unless the example is a literal; refuse unless the body is a single return; refuse when two candidate methods or conversions both pass.

### tier2/report_filter

- Target function: `reports.metrics.count_over`
- Strategy: S4 method or conversion fix
- Hand-fix test command: `python3 -B -m unittest tests.test_metrics -q`
- Hand-fix result: `OK`

Current body:
```python
def count_over(values, limit):
    """Return how many values are above limit."""
    bound = to_int(limit)
    return sum(1 for value in values if to_int(value) > bound)
```

Hand-fixed body (makes the tests pass):
```python
def count_over(values, limit):
    """Return how many values are above limit."""
    bound = to_int(limit)
    return sum(1 for value in values if to_int(value) > bound)
```

Refusal condition: refuse unless the example is a literal; refuse unless the body is a single return; refuse when two candidate methods or conversions both pass.

### tier2/slug_tools

- Target function: `textops.core.word_count`
- Strategy: S4 method or conversion fix
- Hand-fix test command: `python3 -B -m unittest tests.test_wording -q`
- Hand-fix result: `OK`

Current body:
```python
def word_count(text):
    """Return the number of words in text."""
    return len([part for part in text.split(" ") if part])
```

Hand-fixed body (makes the tests pass):
```python
def word_count(text):
    """Return the number of words in text."""
    return len(text.split())
```

Refusal condition: refuse unless the example is a literal; refuse unless the body is a single return; refuse when two candidate methods or conversions both pass.

### tier1/text_utils

- Target function: `textkit.words.first_word`
- Strategy: S4 method or conversion fix
- Hand-fix test command: `python3 -B -m unittest tests.test_words -q`
- Hand-fix result: `OK`

Current body:
```python
def first_word(text):
    """Return the first word of text, or an empty string when there is none."""
    return text.split()[0]
```

Hand-fixed body (makes the tests pass):
```python
def first_word(text):
    """Return the first word of text, or an empty string when there is none."""
    words = text.split()
    return words[0] if words else ""
```

Refusal condition: refuse unless the example is a literal; refuse unless the body is a single return; refuse when two candidate methods or conversions both pass.

## Parser rows (8, need parser work first)

| Row | Assertion form | Single change needed |
| --- | --- | --- |
| tier2/agenda_spans | `assertEqual(call(variable), literal)` | capture the variable's value in the test frame (evaluate test-module bindings) |
| tier2/coupon_order | `assertEqual(call(variable), literal)` | capture the variable's value in the test frame (evaluate test-module bindings) |
| tier2/grade_summary | `assertEqual(subscript(call), literal)` | detect function calls inside subscripts |
| tier2/ranking_pipeline | `assertEqual(call(variable), literal)` | capture the variable's value in the test frame (evaluate test-module bindings) |
| tier1/stock_rows | `assertEqual(call(variable), literal)` | capture the variable's value in the test frame (evaluate test-module bindings) |
| tier1/tag_limit | `assertEqual(call(variable), computed_expr)` | evaluate the right-hand expression in the test module's namespace |
| tier1/task_queue | `assertEqual(listcomp_over_call, literal_list)` | detect function calls inside list comprehensions |
| tier3/two_calls | `assertEqual(list_of_calls, literal_list)` | handle list literals containing function calls |
