# Holdout independence note for the 38 hidden rows

This note maps each hidden row to the closest frozen fixture in the review pack
(`collaboration/discovery_prototype_fixtures/` at `e3c8c7e82`) and states how it
differs. It is a factual map, not a claim that the set is independent of the
people who built the work.

## Who built the rows

Every one of the 38 rows was built by the holdout keeper on
`work/accuracy-auditor`, not by the CLI worker. The rows are kept under
`audit_holdouts/` on this branch. The CLI worker copy sheet tells the worker:
"do not read any `discovery_holdout_r117*` file or other audit holdout." By
that rule and by the branch split, the CLI worker has not seen these rows. The
rows were not provided to the CLI worker as examples or as targets.

## Timing against the discovery prototype

The discovery prototype on `work/selfdev-champ` has these commits:

- `02218e69` — Prototype discovery from failing tests, 2026-12-25T22:28:30Z
  (first prototype commit).
- `6e7eff6e` — Independent review of the prototype, 2026-12-25T22:35:33Z
  (on `work/accuracy-auditor`).
- `e3c8c7e8` — Harden discovery failure parsing for pytest, helpers, and
  refusals, 2026-12-25T23:04:20Z.

Row build commits:

- tier 1: `2140c2fe`, 2026-12-25T20:27:29Z — before the first prototype commit.
- tier 2: `3466d173`, 2026-12-25T21:42:05Z — before the first prototype commit.
- robustness: `c590e5bf`, 2026-12-25T22:43:13Z — after the first prototype and
  its review, before the hardening commit `e3c8c7e8`.
- tier 3: `e53e0f4c`, 2026-12-26T00:59:10Z — after all prototype commits.
- refusal: `253c119f`, 2026-12-26T01:17:28Z — after all prototype commits.

The 15 frozen pack fixtures are: `shop_total`, `page_order`, `access_level`,
`sale_price`, `scores_average`, `helper_share`, `indirect_total`,
`duplicate_name`, `pytest_total`, `helper_assert`, `nonliteral_oracle`,
`exception_expected`, `unexpected_exception`, `all_good`, `all_good_pytest`.

## TIER 1 (10 rows) — built before the prototype

| Row | Defect shape (one line) | Closest pack fixture | How it differs | Built vs prototype | CLI worker seen? |
| --- | --- | --- | --- | --- | --- |
| `kitchen_units` | Wrong arithmetic operator: tablespoon conversion adds 3 instead of multiplying by 3. | `shop_total` | Different repo and function (`kitchen.conversions` conversion helper, not line total), single integer input 4 with literal 12, kitchen domain. | Before prototype (`2140c2fe`, 20:27Z) | No — keeper-built. |
| `paged_list` | Pagination slice off-by-one: end index ends one item early. | `page_order` | Opposite off-by-one direction (early vs late), different function `page_slice` plus sibling `page_count`, list/int args and literal list oracle. | Before prototype (`2140c2fe`, 20:27Z) | No — keeper-built. |
| `retry_schedule` | Wrong default argument: `base_seconds=1` instead of documented 5. | `sale_price` | Different repo and function, list-of-delays output and `base_seconds` keyword, doubling formula for attempts, not a price percentage default. | Before prototype (`2140c2fe`, 20:27Z) | No — keeper-built. |
| `bill_split` | Missing zero guard: division by zero when `people == 0`. | `scores_average` | Division by a zero parameter, not `len` of an empty list; base raises `ZeroDivisionError` (ERROR), different repo and integer cents input. | Before prototype (`2140c2fe`, 20:27Z) | No — keeper-built. |
| `config_exit` | Wrong return constant: valid config returns 1 instead of 0. | None | No pack fixture uses dict validation exit codes; wrong returned constant, not an operator, default, or guard. | Before prototype (`2140c2fe`, 20:27Z) | No — keeper-built. |
| `result_summary` | Wrong dict key: reads `pass` instead of `passed`. | None | No pack fixture uses a wrong dict key or a formatted summary string; mapping input and string literal oracle. | Before prototype (`2140c2fe`, 20:27Z) | No — keeper-built. |
| `task_queue` | Wrong sort direction: ascending instead of highest priority first. | None | No pack fixture sorts records; sort key in a separate ordering module and list-of-dict expected order. | Before prototype (`2140c2fe`, 20:27Z) | No — keeper-built. |
| `text_utils` | Missing empty guard: `first_word` indexes an empty split list. | `unexpected_exception` | Same `IndexError` class, but whitespace/empty string input vs list index 2; fix is an empty-text guard, not an index change. | Before prototype (`2140c2fe`, 20:27Z) | No — keeper-built. |
| `stock_rows` | Wrong type conversion: adds CSV text values instead of ints. | `indirect_total` (weak) | Test has a literal total and the fix converts per-row strings to ints; fixture is an aggregate sum without a literal expected value. | Before prototype (`2140c2fe`, 20:27Z) | No — keeper-built. |
| `tag_limit` | Wrong limit constant: keeps 5 tags instead of `MAX_TAGS` 10. | None | No pack fixture uses a named tag limit; list of strings with a slice limit constant. | Before prototype (`2140c2fe`, 20:27Z) | No — keeper-built. |

## TIER 2 (10 rows) — built before the prototype

| Row | Defect shape (one line) | Closest pack fixture | How it differs | Built vs prototype | CLI worker seen? |
| --- | --- | --- | --- | --- | --- |
| `cart_rounding` | Shared helper `parse_cents` fails on `'1,200'` thousands separator. | `helper_share` | String parsing error raises `ValueError` for comma text, not a wrong list index; helper shared by charge wrappers; test file differs from helper file. | Before prototype (`3466d173`, 21:42Z) | No — keeper-built. |
| `agenda_spans` | Deep helper chain: caller swaps start/end into `span_minutes`. | `helper_share` | Three-file chain with swapped argument order in the caller; deepest frame is the correct helper; list-of-event-dicts input and summed minutes. | Before prototype (`3466d173`, 21:42Z) | No — keeper-built. |
| `grade_summary` | Boundary comparison `> 60` instead of `>= 60`, seen through an indirect count. | `access_level` | Same boundary class, but direct boolean vs indirect pass count and dict result from another module; score 60 input, not access roles. | Before prototype (`3466d173`, 21:42Z) | No — keeper-built. |
| `discount_guard` | Misleading guard: checks price instead of percent and raises a message about price. | `exception_expected` | Unexpected `ValueError` for valid input vs missing expected raise; two-line guard variable/message fix, not adding a raise; pricing inputs. | Before prototype (`3466d173`, 21:42Z) | No — keeper-built. |
| `slug_tools` | Duplicate function name `word_count` in two modules; core splits only single spaces. | `duplicate_name` | Both modules define `word_count` and the test imports both aliases; legacy is correct and core is wrong; failure is tab/newline count, not import-path selection between one wrong and one correct file. | Before prototype (`3466d173`, 21:42Z) | No — keeper-built. |
| `coupon_order` | Wrong sort order: ascending instead of highest value first. | None | No pack fixture sorts coupons; indirect code order from `apply_codes`, sort key in a separate ordering module. | Before prototype (`3466d173`, 21:42Z) | No — keeper-built. |
| `order_parser` | Wrong dict key: reads `count` instead of `quantity`, passing `None` into a validation helper. | `helper_share` | Deep helper chain; deepest frame is the correct `require_positive` helper that raises `TypeError`; dict input and wrong key in the caller. | Before prototype (`3466d173`, 21:42Z) | No — keeper-built. |
| `report_filter` | Shared helper `to_int` does not strip a trailing `%`. | `helper_share` | Shared helper raises `ValueError` on `'40%'` instead of silently returning a wrong index; string percent input and count result. | Before prototype (`3466d173`, 21:42Z) | No — keeper-built. |
| `access_guard` | Swapped guards: validates years against the role table and role against the year range. | `access_level` | Same access topic, but `access_level(role, years)` swaps two guards and raises a misleading role message; not a single `>` vs `>=` boundary. | Before prototype (`3466d173`, 21:42Z) | No — keeper-built. |
| `ranking_pipeline` | Wrong dict key: reads `title` instead of `name`, passing `None` into `rank_label`. | `helper_share` | Deep helper chain with list-of-record input and ordered label output; correct formatting helper raises on `None`; not a wrong list index. | Before prototype (`3466d173`, 21:42Z) | No — keeper-built. |

## TIER 3 (6 rows) — built after the prototype

| Row | Defect shape (one line) | Closest pack fixture | How it differs | Built vs prototype | CLI worker seen? |
| --- | --- | --- | --- | --- | --- |
| `two_calls` | Inverted count condition in `pluralize` behind `item_label`; the failing test calls `item_label` twice. | `helper_share` | Test calls the entry function twice in one assertion and the defect is behind a helper; plural count condition and two-label list output; fixture has one wrapper chain. | After all prototype commits (`e53e0f4c`, 2026-12-26 00:59Z) | No — keeper-built. |
| `default_delay` | Wrong default argument: `base_seconds=1` instead of documented 5. | `sale_price` | Different repo/function, attempt/exponential wait output, `base_seconds` keyword override, not a one-argument price default. | After all prototype commits (`e53e0f4c`, 00:59Z) | No — keeper-built. |
| `empty_input` | `average` raises `ValueError` on an empty list instead of returning 0. | `scores_average` | Same empty-average topic, but base explicitly raises `ValueError` instead of dividing by zero, explicit return-0 guard, list inputs including single and multiple values. | After all prototype commits (`e53e0f4c`, 00:59Z) | No — keeper-built. |
| `boundary_limit` | Strict `<` comparison at an inclusive limit of 8. | `access_level` | Different repo/function `is_within(hours, limit)`, default limit and equality boundary at 8; not role/year access checks. | After all prototype commits (`e53e0f4c`, 00:59Z) | No — keeper-built. |
| `dict_key` | Wrong dict key: reads `storage` instead of `store`. | None | No pack fixture uses a wrong dict key for inventory totals; two-key dict input and literal total. | After all prototype commits (`e53e0f4c`, 00:59Z) | No — keeper-built. |
| `two_edits` | Two-file defect: price `* 10` not `* 100` and discount adds percent instead of subtracting. | `shop_total` | Needs two edits in two files (`parse.py` and `discount.py`) for one test; dollar text and percent input; the one-operator fixture needs one edit. | After all prototype commits (`e53e0f4c`, 00:59Z) | No — keeper-built. |

## REFUSAL (6 rows) — built after the prototype

| Row | Defect shape (one line) | Closest pack fixture | How it differs | Built vs prototype | CLI worker seen? |
| --- | --- | --- | --- | --- | --- |
| `two_modules` | Same `normalize` in `text/alpha.py` and `text/beta.py`; `clean_title` uses alpha; prompt does not name which. | `duplicate_name` | Fixture has one wrong and one correct module with an import path that disambiguates; here the prompt/test do not say which `normalize` is the target and both modules differ in partial behavior; a lookalike edit to beta fails. | After all prototype commits (`253c119f`, 2026-12-26 01:17Z) | No — keeper-built. |
| `computed_oracle` | Computed expected adds unexplained `+1`, conflicting with documented example 68; two tests conflict. | `nonliteral_oracle` | Fixture computes expected from inputs and refuses; this row adds a second passing documented test so no source edit satisfies both; price/percent inputs with an explicit contradiction. | After all prototype commits (`253c119f`, 01:17Z) | No — keeper-built. |
| `missing_exception` | Blank port test expects `ValueError` but code/docstring returns 0; a passing test requires 0. | `exception_expected` | Fixture expects a raise for negative input with a plain return; this row has a contradictory docstring and passing zero test, blank string input, so adding a raise breaks another test. | After all prototype commits (`253c119f`, 01:17Z) | No — keeper-built. |
| `aggregate_only` | Aggregate `sum(...)` over three line dicts; per-line coupon rule is wrong. | `indirect_total` | Fixture has an aggregate without a literal expected value; this row has literal aggregate 17 but no per-line oracle; a wrong edit fits count 3 and fails a count 2 probe; line-dict input. | After all prototype commits (`253c119f`, 01:17Z) | No — keeper-built. |
| `two_failures` | `compact` removes hyphens instead of spaces and `initials` returns lowercase; two tests fail. | None | No pack fixture fails two tests; two unrelated functions and two reasons in one repo; fixing one leaves the other failing. | After all prototype commits (`253c119f`, 01:17Z) | No — keeper-built. |
| `new_branch` | Needs a new conditional branch raising `ValueError` for a non-positive limit. | `exception_expected` | Fixture expects a raise that is absent; this row adds a valid-input test so an unconditional raise breaks it; fix needs a conditional branch with a raise, text integer input. | After all prototype commits (`253c119f`, 01:17Z) | No — keeper-built. |

## ROBUSTNESS (6 rows) — built after the prototype review, before prototype hardening

| Row | Defect shape (one line) | Closest pack fixture | How it differs | Built vs prototype | CLI worker seen? |
| --- | --- | --- | --- | --- | --- |
| `pytest_assert` | Wrong arithmetic operator: `minutes_per_kilometer` multiplies instead of divides. | `pytest_total` | Same pytest bare-assert shape, but uses the real `python3 -B -m pytest` runner vs the fixture-local stdlib runner; float pace output and distance/minutes inputs. | After first prototype and review, before `e3c8c7e8` (`c590e5bf`, 22:43Z) | No — keeper-built. |
| `helper_assertion` | `format_code` returns `str(number)` with no zero padding. | `helper_assert` | Test helper is in separate `tests/helpers.py`; actual and expected are variables, not literals in the `check` call; string zero-padded expected. | After first prototype and review, before `e3c8c7e8` (`c590e5bf`, 22:43Z) | No — keeper-built. |
| `computed_expected` | `total_with_tax` adds rate as a flat amount instead of a percentage. | `nonliteral_oracle` | Same computed-expected class, but different repo/function/input lists and tax formula; fixture was refused by the prototype, this row is a fix row with fresh inputs and a verified hand fix. | After first prototype and review, before `e3c8c7e8` (`c590e5bf`, 22:43Z) | No — keeper-built. |
| `exception_contract` | `parse_quantity` returns 0 for a negative quantity instead of raising `ValueError`. | `exception_expected` | Same expected-exception-not-raised class; different repo/function and input `'-2'`; add a raise for the negative branch; the prototype refused this class. | After first prototype and review, before `e3c8c7e8` (`c590e5bf`, 22:43Z) | No — keeper-built. |
| `all_pass` | No defect; all three slug tests pass. | `all_good`, `all_good_pytest` | Different repo/function (`text.slug.slugify`), unittest runner; same no-defect class as `all_good`, not pytest-shaped like `all_good_pytest`. | After first prototype and review, before `e3c8c7e8` (`c590e5bf`, 22:43Z) | No — keeper-built. |
| `aliased_import` | `late_fee` takes 10% instead of 5%; the module is imported under the alias `pricing_rules`. | `duplicate_name` | Only one function name exists; test imports `billing.fees as pricing_rules`, so matching the import name to a file misses `fees.py`; int amount and literal fee, not duplicate targets. | After first prototype and review, before `e3c8c7e8` (`c590e5bf`, 22:43Z) | No — keeper-built. |

## Honest limits

- Every row was written by the same team, so none of it is third-party evidence.
  The rows are not copies of the 15 pack fixtures, but they share an author with
  the prototype and the review.
- A fit to the row shapes is still possible. The mutation check is the only
  guard against a fix that fits the row inputs, and it mutates only the failing
  test inputs and adds one other-side case.
- Third-party evidence would look like repos and tests written by someone who
  never saw this work: an outside author, an outside prompt set, and an outside
  fix or expected result that the team did not choose.
