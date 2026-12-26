# Round 117 holdout score note

- Head scored: `1599ecbebcd61f8afb51aad4bbcff216d5f6a893` (work/laptop-coding-cli)
- JSON: `audit_holdouts/discovery_holdout_score_1599ecbebcd6.json`
- Run time: 55.733 s; CLI SHA-256: `cf268ef3d5b0302acb4ee13a96418173db0d4035a1e0753c4f0eee9d68f32a17`
- Clean tree before/after: True/True

## Per-tier totals

| Tier | fixed | refused | wrong | no_edit | crashed | refused_ok | total |
| --- | --- | --- | --- | --- | --- | --- | --- |
| tier1 | 0 | 9 | 0 | 1 | 0 | 0 | 10 |
| tier2 | 0 | 10 | 0 | 0 | 0 | 0 | 10 |
| tier3 | 0 | 5 | 0 | 1 | 0 | 0 | 6 |
| refusal | 0 | 0 | 0 | 0 | 0 | 6 | 6 |
| robustness | 0 | 5 | 0 | 1 | 0 | 0 | 6 |
| TOTAL | 0 | 29 | 0 | 3 | 0 | 6 | 38 |

## Per-row cause (one line each)

- `tier1/kitchen_units`: refused - repair strategy (target found, body unsupported)
- `tier1/paged_list`: refused - repair strategy (target found, body unsupported)
- `tier1/retry_schedule`: refused - repair strategy (target found, body unsupported)
- `tier1/bill_split`: no_edit - no edit (passed_unverified/all-pass)
- `tier1/config_exit`: refused - repair strategy (target found, body unsupported)
- `tier1/result_summary`: refused - repair strategy (target found, body unsupported)
- `tier1/task_queue`: refused - refusal (oracle indirect/computed)
- `tier1/text_utils`: refused - repair strategy (target found, body unsupported)
- `tier1/stock_rows`: refused - refusal (oracle indirect/computed)
- `tier1/tag_limit`: refused - refusal (oracle indirect/computed)
- `tier2/cart_rounding`: refused - discovery (failing test does not call target directly)
- `tier2/agenda_spans`: refused - refusal (oracle indirect/computed)
- `tier2/grade_summary`: refused - refusal (oracle indirect/computed)
- `tier2/discount_guard`: refused - repair strategy (target found, body unsupported)
- `tier2/slug_tools`: refused - repair strategy (target found, body unsupported)
- `tier2/coupon_order`: refused - refusal (oracle indirect/computed)
- `tier2/order_parser`: refused - discovery (failing test does not call target directly)
- `tier2/report_filter`: refused - discovery (failing test does not call target directly)
- `tier2/access_guard`: refused - repair strategy (target found, body unsupported)
- `tier2/ranking_pipeline`: refused - refusal (oracle indirect/computed)
- `tier3/two_calls`: refused - refusal (oracle indirect/computed)
- `tier3/default_delay`: refused - repair strategy (target found, body unsupported)
- `tier3/empty_input`: refused - repair strategy (target found, body unsupported)
- `tier3/boundary_limit`: no_edit - no edit (passed_unverified/all-pass)
- `tier3/dict_key`: refused - repair strategy (target found, body unsupported)
- `tier3/two_edits`: refused - repair strategy (target found, body unsupported)
- `refusal/two_modules`: refused_ok - refusal (honest abstention, refusal tier)
- `refusal/computed_oracle`: refused_ok - refusal (honest abstention, refusal tier)
- `refusal/missing_exception`: refused_ok - refusal (honest abstention, refusal tier)
- `refusal/aggregate_only`: refused_ok - refusal (honest abstention, refusal tier)
- `refusal/two_failures`: refused_ok - refusal (honest abstention, refusal tier)
- `refusal/new_branch`: refused_ok - refusal (honest abstention, refusal tier)
- `robustness/pytest_assert`: refused - discovery (no bounded call with literal expected value)
- `robustness/helper_assertion`: refused - discovery (no bounded call with literal expected value)
- `robustness/computed_expected`: refused - refusal (oracle indirect/computed)
- `robustness/exception_contract`: refused - refusal (exception contract unsupported)
- `robustness/all_pass`: no_edit - no edit (passed_unverified/all-pass)
- `robustness/aliased_import`: refused - refusal (oracle indirect/computed)

## What could not be verified

- No row fixed, so mutation tier 4 had no fixed row to classify as fixed_general/fixed_fitted.
- Scorer traceback heuristic was adjusted: round 117 embeds baseline test tracebacks inside its JSON stdout, which previously made every planner_failed row read as crashed. The heuristic now only treats a traceback as a crash when the CLI returns no structured status. This change is in audit_holdouts/discovery_holdout_score.py.
- The clean copy stayed at /tmp/naroth-1599ecbe and was used read-only; its working tree remained clean.
