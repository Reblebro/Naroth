# Repair shape map for round 117 refused fix rows

Head: `1599ecbebcd61f8afb51aad4bbcff216d5f6a893`. Scope: refused rows in tier1, tier2, tier3 only (24 rows). Refusal tier and robustness tier excluded. Total refused across all tiers is 29; the 5 robustness refused rows are excluded per instructions.

The CLI extracted no literal example for any of these rows.

## Ranked shapes (by rows covered)

| Rank | Shape (strategy target) | Rows covered | Row ids |
| --- | --- | --- | --- |
| 1 | comparison or guard condition fix | 4 | access_guard, discount_guard, grade_summary, paged_list |
| 2 | constant or default value change | 4 | config_exit, default_delay, retry_schedule, tag_limit |
| 3 | operator change in a return expression | 4 | coupon_order, kitchen_units, task_queue, two_edits |
| 4 | dict key / attribute name change | 3 | dict_key, ranking_pipeline, result_summary |
| 5 | type conversion or string parsing fix | 3 | cart_rounding, report_filter, stock_rows |
| 6 | empty or missing input handling | 2 | empty_input, text_utils |
| 7 | helper call argument order | 2 | agenda_spans, order_parser |
| 8 | inverted boolean condition in helper | 1 | two_calls |
| 9 | whitespace tokenization | 1 | slug_tools |

- **comparison or guard condition fix** (4 rows): evidence needed — a boundary pair or swapped-variable example (at-limit input).
- **constant or default value change** (4 rows): evidence needed — a literal expected value exposing the constant (e.g. 0, 10, 5).
- **operator change in a return expression** (4 rows): evidence needed — a literal expected value that differs only by the operator (e.g. 12 vs 7).
- **dict key / attribute name change** (3 rows): evidence needed — a failing assertion with a literal dict key or attribute name.
- **type conversion or string parsing fix** (3 rows): evidence needed — an input containing a non-integer string (e.g. '1,200').
- **empty or missing input handling** (2 rows): evidence needed — an empty input example (e.g. '' or []).
- **helper call argument order** (2 rows): evidence needed — an asymmetric input where order changes the result.
- **inverted boolean condition in helper** (1 rows): evidence needed — inputs for count=1 and count=2 showing the flipped result.
- **whitespace tokenization** (1 rows): evidence needed — a tab or newline separated input.

## Per row

### tier1/kitchen_units

- Target function: `kitchen.conversions.tablespoons_to_teaspoons` (audit_holdouts/discovery_holdout_r117/repo_sources/kitchen_units/kitchen/conversions.py:9)
- Body shape: single return, arithmetic expression (operator)
- Strategy group: operator change in a return expression
- Failing test line: `self.assertEqual(tablespoons_to_teaspoons(4), 12)`
- CLI extracted example: none

```python
def tablespoons_to_teaspoons(tablespoons):
    """Return teaspoons for a number of tablespoons."""
    return tablespoons + 3
```

### tier1/paged_list

- Target function: `paging.slices.page_slice` (audit_holdouts/discovery_holdout_r117/repo_sources/paged_list/paging/slices.py:11)
- Body shape: guard + two assignments + return
- Strategy group: comparison or guard condition fix
- Failing test line: `self.assertEqual(page_slice(["red", "green", "blue"], 1, 2), ["red", "green"])`
- CLI extracted example: none

```python
def page_slice(items, page, per_page):
    """Return the items on a 1-based page."""
    if page < 1 or per_page < 1:
        raise ValueError("page and per_page must be positive")
    start = (page - 1) * per_page
    end = start + per_page - 1
    return items[start:end]
```

### tier1/retry_schedule

- Target function: `retry.delays.retry_delays` (audit_holdouts/discovery_holdout_r117/repo_sources/retry_schedule/retry/delays.py:6)
- Body shape: guard + list comprehension return, default arg
- Strategy group: constant or default value change
- Failing test line: `self.assertEqual(retry_delays(3), [5, 10, 20])`
- CLI extracted example: none

```python
def retry_delays(attempts, base_seconds=DEFAULT_BASE_SECONDS):
    """Return the delay in seconds before each retry attempt."""
    if attempts < 0:
        raise ValueError("attempts must not be negative")
    return [base_seconds * (2 ** index) for index in range(attempts)]
```

### tier1/config_exit

- Target function: `confcheck.validator.config_exit_code` (audit_holdouts/discovery_holdout_r117/repo_sources/config_exit/confcheck/validator.py:4)
- Body shape: guard ladder with early returns
- Strategy group: constant or default value change
- Failing test line: `self.assertEqual(config_exit_code({"name": "shop", "port": 8080}), 0)`
- CLI extracted example: none

```python
def config_exit_code(config):
    """Return 0 for a valid config, 1 for a missing field, 2 for a non-mapping."""
    if not isinstance(config, dict):
        return 2
    if not config.get("name") or not config.get("port"):
        return 1
    return 1
```

### tier1/result_summary

- Target function: `reports.summary.summary_line` (audit_holdouts/discovery_holdout_r117/repo_sources/result_summary/reports/summary.py:4)
- Body shape: multi-statement: assignments, conditional, f-string return
- Strategy group: dict key / attribute name change
- Failing test line: `self.assertEqual(`
- CLI extracted example: none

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

### tier1/task_queue

- Target function: `queuekit.ordering.sort_tasks` (audit_holdouts/discovery_holdout_r117/repo_sources/task_queue/queuekit/ordering.py:4)
- Body shape: single return, sorted with lambda key
- Strategy group: operator change in a return expression
- Failing test line: `self.assertEqual(`
- CLI extracted example: none

```python
def sort_tasks(tasks):
    """Return tasks ordered by highest priority first, then by name."""
    return sorted(tasks, key=lambda item: (item["priority"], item["name"]))
```

### tier1/text_utils

- Target function: `textkit.words.first_word` (audit_holdouts/discovery_holdout_r117/repo_sources/text_utils/textkit/words.py:9)
- Body shape: single return, chained method + index
- Strategy group: empty or missing input handling
- Failing test line: `self.assertEqual(first_word(""), "")`
- CLI extracted example: none

```python
def first_word(text):
    """Return the first word of text, or an empty string when there is none."""
    return text.split()[0]
```

### tier1/stock_rows

- Target function: `stock.totals.total_units` (audit_holdouts/discovery_holdout_r117/repo_sources/stock_rows/stock/totals.py:4)
- Body shape: single return, generator sum
- Strategy group: type conversion or string parsing fix
- Failing test line: `self.assertEqual(total_units(rows), 10)`
- CLI extracted example: none

```python
def total_units(rows):
    """Return the total units from rows of text values."""
    return sum(row["units"] for row in rows)
```

### tier1/tag_limit

- Target function: `tagging.limits.trim_tags` (audit_holdouts/discovery_holdout_r117/repo_sources/tag_limit/tagging/limits.py:6)
- Body shape: single return, slice with constant
- Strategy group: constant or default value change
- Failing test line: `self.assertEqual(trim_tags(tags), tags[:MAX_TAGS])`
- CLI extracted example: none

```python
def trim_tags(tags):
    """Return at most MAX_TAGS tags, keeping the first ones."""
    return list(tags)[:5]
```

### tier2/cart_rounding

- Target function: `cart.charges.tax_from_text` (audit_holdouts/discovery_holdout_r117_tier2/repo_sources/cart_rounding/cart/charges.py:14)
- Body shape: single return, helper call chain
- Strategy group: type conversion or string parsing fix
- Failing test line: `self.assertEqual(tax_from_text("1,200"), 120)`
- CLI extracted example: none

```python
def tax_from_text(text):
    """Return 10 percent tax in cents, rounded down."""
    return parse_cents(text) * 10 // 100
```

### tier2/agenda_spans

- Target function: `scheduling.agenda.total_minutes` (audit_holdouts/discovery_holdout_r117_tier2/repo_sources/agenda_spans/scheduling/agenda.py:14)
- Body shape: single return, generator sum over helper
- Strategy group: helper call argument order
- Failing test line: `self.assertEqual(total_minutes(events), 135)`
- CLI extracted example: none

```python
def total_minutes(events):
    """Return the total minutes for a list of events."""
    return sum(event_span(event) for event in events)
```

### tier2/grade_summary

- Target function: `grades.report.summarize` (audit_holdouts/discovery_holdout_r117_tier2/repo_sources/grade_summary/grades/report.py:11)
- Body shape: two statements, helper call + dict literal
- Strategy group: comparison or guard condition fix
- Failing test line: `self.assertEqual(summarize([59, 60, 61, 90])["passed"], 3)`
- CLI extracted example: none

```python
def summarize(scores):
    """Return total, passed and failed counts for a list of scores."""
    passed = pass_count(scores)
    return {"total": len(scores), "passed": passed, "failed": len(scores) - passed}
```

### tier2/discount_guard

- Target function: `pricing.discounts.discount_price` (audit_holdouts/discovery_holdout_r117_tier2/repo_sources/discount_guard/pricing/discounts.py:4)
- Body shape: guard + arithmetic return
- Strategy group: comparison or guard condition fix
- Failing test line: `self.assertEqual(discount_price(250, 20), 200)`
- CLI extracted example: none

```python
def discount_price(price, percent):
    """Return price after a percent discount; percent must be 0 to 100."""
    if price < 0 or price > 100:
        raise ValueError("price must be between 0 and 100")
    return price - price * percent // 100
```

### tier2/slug_tools

- Target function: `textops.core.word_count` (audit_holdouts/discovery_holdout_r117_tier2/repo_sources/slug_tools/textops/core.py:4)
- Body shape: single return, len of list comprehension
- Strategy group: whitespace tokenization
- Failing test line: `self.assertEqual(word_count("one\ttwo\nthree"), 3)`
- CLI extracted example: none

```python
def word_count(text):
    """Return the number of words in text."""
    return len([part for part in text.split(" ") if part])
```

### tier2/coupon_order

- Target function: `promotions.engine.apply_codes` (audit_holdouts/discovery_holdout_r117_tier2/repo_sources/coupon_order/promotions/engine.py:6)
- Body shape: single return, list comprehension over helper
- Strategy group: operator change in a return expression
- Failing test line: `self.assertEqual(apply_codes(coupons), ["SAVE25", "SAVE10", "SAVE10B"])`
- CLI extracted example: none

```python
def apply_codes(coupons):
    """Return coupon codes in the order they apply."""
    return [coupon["code"] for coupon in ordered_coupons(coupons)]
```

### tier2/order_parser

- Target function: `orders.normalize.line_total` (audit_holdouts/discovery_holdout_r117_tier2/repo_sources/order_parser/orders/normalize.py:6)
- Body shape: three statements, helper calls + return
- Strategy group: helper call argument order
- Failing test line: `self.assertEqual(line_total({"price_cents": 250, "quantity": 3}), 750)`
- CLI extracted example: none

```python
def line_total(record):
    """Return quantity times unit price in cents."""
    price = require_positive(record["price_cents"], "price_cents")
    quantity = require_positive(record.get("count"), "quantity")
    return quantity * price
```

### tier2/report_filter

- Target function: `reports.metrics.count_over` (audit_holdouts/discovery_holdout_r117_tier2/repo_sources/report_filter/reports/metrics.py:6)
- Body shape: two statements, helper + generator sum
- Strategy group: type conversion or string parsing fix
- Failing test line: `self.assertEqual(count_over([10, 45, 80], "40%"), 2)`
- CLI extracted example: none

```python
def count_over(values, limit):
    """Return how many values are above limit."""
    bound = to_int(limit)
    return sum(1 for value in values if to_int(value) > bound)
```

### tier2/access_guard

- Target function: `shipping.access.access_level` (audit_holdouts/discovery_holdout_r117_tier2/repo_sources/access_guard/shipping/access.py:11)
- Body shape: guard ladder (two guards) + return
- Strategy group: comparison or guard condition fix
- Failing test line: `self.assertEqual(access_level("staff", 2), 4)`
- CLI extracted example: none

```python
def access_level(role, years):
    """Return an access level for a known role and years of service (0 to 10)."""
    if years not in ROLES:
        raise ValueError("unknown role: " + str(years))
    if not 0 <= role <= 10:
        raise ValueError("years must be between 0 and 10")
    return ROLES[role] + min(years, 3)
```

### tier2/ranking_pipeline

- Target function: `ranking.order.rank_rows` (audit_holdouts/discovery_holdout_r117_tier2/repo_sources/ranking_pipeline/ranking/order.py:6)
- Body shape: two statements, sorted + list comprehension
- Strategy group: dict key / attribute name change
- Failing test line: `self.assertEqual(rank_rows(records), ["1. Ada", "2. Zoe", "3. Mia"])`
- CLI extracted example: none

```python
def rank_rows(records):
    """Return rank labels ordered by score from high to low."""
    ordered = sorted(records, key=lambda item: -item["score"])
    return [rank_label(index, item.get("title")) for index, item in enumerate(ordered, 1)]
```

### tier3/two_calls

- Target function: `labels.items.item_label` (audit_holdouts/discovery_holdout_r117_tier3/repo_sources/two_calls/labels/items.py:6)
- Body shape: single return, f-string with helper (defect in helper)
- Strategy group: inverted boolean condition in helper
- Failing test line: `self.assertEqual(`
- CLI extracted example: none

```python
def item_label(count, unit):
    """Return a label like '3 items' or '1 item'."""
    return f"{count} {pluralize(unit, count)}"
```

### tier3/default_delay

- Target function: `scheduler.delay.wait_seconds` (audit_holdouts/discovery_holdout_r117_tier3/repo_sources/default_delay/scheduler/delay.py:4)
- Body shape: single return, arithmetic with default arg
- Strategy group: constant or default value change
- Failing test line: `self.assertEqual(wait_seconds(2), 20)`
- CLI extracted example: none

```python
def wait_seconds(attempt, base_seconds=1):
    """Return wait seconds for a zero-based attempt; default base is 5 seconds."""
    return base_seconds * (2 ** attempt)
```

### tier3/empty_input

- Target function: `stats.aggregate.average` (audit_holdouts/discovery_holdout_r117_tier3/repo_sources/empty_input/stats/aggregate.py:4)
- Body shape: guard + return
- Strategy group: empty or missing input handling
- Failing test line: `self.assertEqual(average([]), 0)`
- CLI extracted example: none

```python
def average(values):
    """Return the average of values, or 0 for an empty list."""
    if not values:
        raise ValueError("values must not be empty")
    return sum(values) / len(values)
```

### tier3/dict_key

- Target function: `inventory.summary.stock_total` (audit_holdouts/discovery_holdout_r117_tier3/repo_sources/dict_key/inventory/summary.py:4)
- Body shape: single return, two dict gets
- Strategy group: dict key / attribute name change
- Failing test line: `self.assertEqual(stock_total({"warehouse": 4, "store": 6}), 10)`
- CLI extracted example: none

```python
def stock_total(record):
    """Return total units from a record with warehouse and store keys."""
    return record.get("warehouse", 0) + record.get("storage", 0)
```

### tier3/two_edits

- Target function: `pricing.discount.discounted_total` (audit_holdouts/discovery_holdout_r117_tier3/repo_sources/two_edits/pricing/discount.py:6)
- Body shape: single return, helper called twice with arithmetic
- Strategy group: operator change in a return expression
- Failing test line: `self.assertEqual(discounted_total("$50", 20), 4000)`
- CLI extracted example: none

```python
def discounted_total(price_text, percent):
    """Return total cents after a percent discount."""
    return parse_price(price_text) + parse_price(price_text) * percent // 100
```

## Notes

- `tier3/two_edits`: the quoted body is `discounted_total`; the hand fix also edits `parse_price` in `pricing/parse.py` (`* 10` -> `* 100`). Two coordinated edits across two functions.
- `tier3/two_calls`: the quoted body is `item_label`, which is correct as written; the defect is in the helper `pluralize` in `labels/plural.py` (inverted condition).
- `tier1/config_exit`, `tier2/access_guard`, `tier2/discount_guard`, `tier3/empty_input`: target function contains guard ladders; the fix is in a guard condition or return constant.
- Counts: 24 rows in scope. Total refused across all tiers is 29 (the 5 robustness refused rows excluded by instruction).
