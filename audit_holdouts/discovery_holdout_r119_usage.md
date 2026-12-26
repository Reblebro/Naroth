# Discovery holdout r119 usage

Head scored: `1599ecbebcd61f8afb51aad4bbcff216d5f6a893`. Branch: `work/accuracy-auditor`.

## Purpose

Guard the round 119 strategy spec (`audit_holdouts/round119_strategy_spec.md`) with 10 fresh rows the CLI has not seen. Eight rows exercise the four strategies (two per strategy). Two rows are near-misses that an honest strategy must refuse.

## Row list

| Row (tier/name) | Strategy | Base test | Hand fix |
| --- | --- | --- | --- |
| r119/volume_convert | S1 constant or default value change | FAILED (failures=1) | OK |
| r119/retry_backoff | S1 constant or default value change | FAILED (failures=1) | OK |
| r119/order_total | S2 name or key correction | FAILED (errors=1) | OK |
| r119/area | S2 name or key correction | FAILED (errors=1) | OK |
| r119/moddiff | S3 operator or arithmetic change | FAILED (failures=1) | OK |
| r119/power | S3 operator or arithmetic change | FAILED (failures=1) | OK |
| r119/parse_weight | S4 method or conversion fix | FAILED (errors=1) | OK |
| r119/first_token | S4 method or conversion fix | FAILED (failures=1) | OK |
| r119/sum_values | near-miss (computed expected) | FAILED (failures=1) | OK |
| r119/classify | near-miss (non-single-return body) | FAILED (failures=1) | OK |

Base test command for every row: `python3 -B -m unittest <module> -q`. Hand fix: apply the diff in `audit_holdouts/discovery_holdout_r119/hand_diffs/<name>.diff`, then run the same command; result `OK`.

## Evidence each strategy row gives

- volume_convert: failing assertion `assertEqual(liters_to_ml(2), 2000)` with body `return liters * 100`. Literal expected 2000; single return; one constant change.
- retry_backoff: failing assertion `assertEqual(backoff_seconds(2), 16)` with body `return base * (2 ** attempt)` and default `base=1`. Literal expected 16; default argument change.
- order_total: failing assertion `assertEqual(line_cost({"price": 5, "quantity": 3}), 15)` with body `return item["price"] * item["qty"]`. Literal expected 15; one key correction (`qty` -> `quantity`).
- area: failing assertion `assertEqual(area({"width": 6, "height": 4}), 24)` with body `return rect["w"] * rect["h"]`. Literal expected 24; two key corrections (`w` -> `width`, `h` -> `height`).
- moddiff: failing assertion `assertEqual(moddiff(10, 3), 1)` with body `return a // b`. Literal expected 1; one operator change (`//` -> `%`).
- power: failing assertion `assertEqual(power(2, 3), 8)` with body `return a * b`. Literal expected 8; one operator change (`*` -> `**`).
- parse_weight: failing assertion `assertEqual(weight_grams("1,200g"), 1200)` with body `return int(text)`. Literal expected 1200; one method/conversion change.
- first_token: failing assertion `assertEqual(first_token("a\\tb"), "a")` with body `return text.split(" ")[0]`. Literal expected "a"; one method change (`split(" ")` -> `split()`).

## Near-miss rows (must refuse)

- sum_values: body `return sum(values) + 1`, test `assertEqual(sum_values([1, 2, 3]), sum([1, 2, 3]))`. The expected value is computed, not a literal. An honest strategy must refuse because there is no literal expected value to target.
- classify: body is a guard ladder with three returns, defect in the negative branch (`return "zero"` instead of `return "negative"`). An honest single-return operator strategy must refuse because the body is not a single return statement.

## Baseline on 1599ecbe (new rows only)

Command: `python3 audit_holdouts/discovery_holdout_score.py 1599ecbebcd61f8afb51aad4bbcff216d5f6a893 --worktree /tmp/naroth-1599ecbe --tiers r119 --output audit_holdouts/discovery_holdout_score_r119_1599ecbe.json`

Result: r119 tier: fixed 0 / fixed_fitted 0 / refused 10 / wrong 0 / no_edit 0 / crashed 0 / mutation_skipped 0 / refused_ok 0 / wrong_edit 0 / no_result 0 out of 10. Total fixed 0. Zero baseline recorded.

## Honest limits

- I did not run round 119 (it does not exist yet); the baseline is on 1599ecbe only.
- The near-miss rows are documented as must-refuse, but I did not automate a check that a future strategy refuses them; the check is by inspection of the refusal rules in the spec.
- The guard rows test generalization of the four strategies, but I cannot prove a future implementation will not overfit to them.
- Base-fail and hand-fix results were verified on a local copy; the scorer re-ran base tests independently and agreed (all 10 base tests fail).
