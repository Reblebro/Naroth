# Refusal work card: 8 refused rows of change-task holdout CT1-CT10 on 5ce927b1

Worker: holdout worker 1. Branch: `work/holdout-worker1`.

Read-only evidence:
- Baseline result JSON: `collaboration/laptop-cli-change-holdout-5ce927b1-results.json` (20 runs: 10 rows x Simple and MAX).
- Patch-check result JSON: `collaboration/laptop-cli-change-holdout-5ce927b1-port-r128-results.json` (same outcomes).
- Worker 7 card: `audit_holdouts/r128_refused_work_card.md` on `work/accuracy-auditor` at `5db837be`. I read only its capability groups (lines 28-48), not its fixture rows.
- Planner source read at base `5ce927b1`: `naroth/naroth_cli/native_planner.py` (line numbers below are from that file).

Baseline on `5ce927b1` at Simple and MAX: 2 rows fixed (CT1, CT4), 8 rows refused, 0 wrong edits.
All 8 refused rows: outcome `planner_failed`, planner status `unsupported`, CLI exit 1, no file change, no test run. Error text is the same at Simple and MAX, except that MAX adds extra fallback reasons listed after the table.
No new CLI run was done for this card. All refusal strings below are copied from the executed baseline result JSON.

## 8 refused rows

| Row | File / shape | Exact refusal text from Simple log | Candidate path reached | Where it stops | One capability that would fix it |
|---|---|---|---|---|---|
| CT2 | `beacon.py`, `flash_gap`; simple single return (`return seconds * 6`). | `Naroth native planner cannot plan this task yet: target has no supported positional default argument; target function has no simple division or modulo divisor to guard; planner step budget exhausted; no safe candidate expression matched the available examples within the step budget; planner step budget exhausted. Use --task-file PLAN.json for an explicit edit plan.` | `_try_example_repair` (`native_planner.py:4686`) -> `_expression_candidates` (`:4081`). | Uses 4/4 steps. No candidate proposes `seconds * 9`. Generator only changes integer constants by +/-1, swaps operators, or rewrites names. Returns no safe candidate expression and step budget exhausted. | Failure-example numeric expression synthesis in `_expression_candidates`: fit a new integer constant from the failing input/output (e.g. factor 9). |
| CT3 | `shelf.py`, `last_slot`; simple single return (`return start + width`). | `Naroth native planner cannot plan this task yet: target has no supported positional default argument; target function has no simple division or modulo divisor to guard; planner step budget exhausted; no safe candidate expression matched the available examples within the step budget; planner step budget exhausted. Use --task-file PLAN.json for an explicit edit plan.` | `_try_example_repair` (`native_planner.py:4686`) -> `_expression_candidates` (`:4081`). | Uses 4/4 steps. No candidate reaches verification with `start + width - 1`. Budget is spent before a failure-driven offset can match. Returns no safe candidate expression and step budget exhausted. | Failure-example numeric expression synthesis in `_expression_candidates`: derive an additive integer offset from the failing output delta and try it early (e.g. `start + width - 1`). |
| CT5 | `lock.py`, `lock_minutes`; binding + return body (`total = boats * 4; return total`), needs bool branch for emergency fee +15. | `Naroth native planner cannot plan this task yet: argument-default repair needs one return statement; target function is not a simple single-return function; empty-input guard needs one simple parameter; planner step budget exhausted; planner step budget exhausted. Use --task-file PLAN.json for an explicit edit plan.` | Single-return check fails -> `_try_example_repair` -> `_try_multi_statement_repair` (`:2919`) -> `_straight_line_body` (`:1478`) -> `_straight_line_candidates` (`:2530`) / `_minimal_body_expression_candidates` (`:2426`). | Uses 4/4 steps. No candidate adds a missing conditional branch. Returns reason: planner step budget exhausted. | Missing-branch synthesis for straight-line binding-return bodies: add a bool-parameter conditional surcharge branch. |
| CT6 | `change.py`, `change_due`; binding + return body (`change = cost - paid; return change - 2`); needs `paid - cost` and no `- 2` on return. | `Naroth native planner cannot plan this task yet: argument-default repair needs one return statement; target function is not a simple single-return function; empty-input guard needs one simple parameter; planner step budget exhausted; planner step budget exhausted. Use --task-file PLAN.json for an explicit edit plan.` | Single-return check fails -> `_try_example_repair` -> `_try_multi_statement_repair` -> `_straight_line_body` -> `_straight_line_candidates` / `_minimal_body_expression_candidates`. | Uses 4/4 steps. Generator mutates one expression node per candidate. It cannot change the assignment and the return expression together. Returns reason: planner step budget exhausted. | Joint multi-line expression-edit candidates in `_straight_line_candidates`: compose edits across binding and return statements. |
| CT7 | `schedule.py`, `departure_slots`; two bindings + return f-string (`hours = ...; minutes = ...; return f"{hours}h {minutes}m"`). | `Naroth native planner cannot plan this task yet: argument-default repair needs one return statement; target function is not a simple single-return function; empty-input guard needs one assignment and one return; planner step budget exhausted; planner step budget exhausted. Use --task-file PLAN.json for an explicit edit plan.` | Single-return check fails -> `_try_example_repair` -> `_try_multi_statement_repair` -> `_straight_line_body` -> `_straight_line_candidates` / `_minimal_body_expression_candidates`. | Uses 4/4 steps. Both assignment lines need changed operators (`// 60` and `% 60`). Single-expression candidates cannot cover both lines at once. Returns reason: planner step budget exhausted. | Joint multi-line expression-edit candidates in `_straight_line_candidates`: edit both binding statements together in one candidate. |
| CT8 | `labels.py`, `price_tag`; optional defaults (`currency="USD"`, amount `cents / 100`); needs default `EUR` and `/ 10`. | `Naroth native planner cannot plan this task yet: conflicting examples for arguments (1250, 'USD'): 'EUR 12.50' and 'USD 12.50'. Use --task-file PLAN.json for an explicit edit plan.` | Example gathering in `_plan_impl` before any repair strategy. `_repo_examples` (`native_planner.py:901`, `:926-928`) fills omitted positional args with the current default `"USD"`; conflict check in `_plan_impl` (`:7066-7135`, message around `:7092-7116`). | Stops immediately with conflicting examples for arguments (1250, USD): omitted call `price_tag(1250)` expected EUR 12.50 vs explicit `price_tag(1250, "USD")` expected USD 12.50. Planner steps 0. No strategy runs. | Default-argument example normalization: keep omitted arguments symbolic instead of binding them to the old default; resolve the default-change conflict before strategy selection. |
| CT9 | `tours.py`, `tour_price`; assignment + if update + return body (`total = visitors * 12; if visitors >= 10: total -= 20; return total`); needs missing `if guide: total += 30` branch. | `Naroth native planner cannot plan this task yet: argument-default repair needs one return statement; target function is not a simple single-return function; empty-input guard needs one simple parameter; planner step budget exhausted; planner step budget exhausted. Use --task-file PLAN.json for an explicit edit plan.` | Single-return check fails -> `_try_example_repair` -> `_try_multi_statement_repair`. Shape detectors reject the body (straight-line/conditional/elif/for/while/guard-chain/single-if-guard all None) -> else fallback `_statement_candidates` (`:1222`). | Uses 4/4 steps. Statement candidates mutate existing comparisons/constants only. No candidate inserts a new conditional branch. Returns reason: planner step budget exhausted. | Multi-statement body shape/candidate support: accept assignment-if-return bodies and synthesize a missing conditional branch. |
| CT10 | `pump.py`, `pump_cycles`; assignment + if update + return body (`cycles = litres // tank; if litres > tank: cycles += 1; return cycles`); needs ceiling/remainder guard instead of `>`. | `Naroth native planner cannot plan this task yet: argument-default repair needs one return statement; target function is not a simple single-return function; empty-input guard needs one simple parameter; no safe function-body candidate matched the gathered examples within the step budget; planner step budget exhausted. Use --task-file PLAN.json for an explicit edit plan.` | Single-return check fails -> `_try_example_repair` -> `_try_multi_statement_repair`. Shape detectors reject the body -> else fallback `_statement_candidates` (`:1222`). | Uses 4/4 steps. Candidates change `>` to neighbor comparisons or change constants. No candidate tests the division remainder. Returns, in order: no safe function-body candidate matched the gathered examples within the step budget; planner step budget exhausted. | Multi-statement conditional body repair: accept assignment-if-return bodies and synthesize ceiling/remainder condition candidates. |

### Exact MAX refusal additions

MAX has the same Simple refusal text plus the text below, inserted before `Use --task-file PLAN.json for an explicit edit plan.`

| Row | MAX extra text |
|---|---|
| CT2 | `; no supported synthesis65 list wording matched the target function; keyword operator fallback needs a simple two-argument function; absolute difference fallback needs a simple two-argument function; average fallback needs a simple two-argument function; double fallback needs a simple two-argument function; negated operator fallback needs a simple two-argument function` |
| CT3 | `; synthesis65 list grammar needs one-parameter simple function; no clear operator intent found; task does not ask for an absolute or positive difference; task does not ask for an average or mean; task does not ask for twice or double; task does not ask to negate the operator result` |
| CT5 | `; planner step budget exhausted` |
| CT6 | `; planner step budget exhausted` |
| CT7 | `; planner step budget exhausted` |
| CT8 | none (MAX text equals Simple text) |
| CT9 | `; planner step budget exhausted` |
| CT10 | `; planner step budget exhausted` |

## Cross-set cause table

Worker 7 rows are the row IDs from its capability groups only. Cause names for Worker 7 come from its grouped-causes table, not from its fixture rows.

| Cause | Rows in my set (8 refused) | Rows in Worker 7 set (15 refused) | Shared cause? | Single capability that would fix rows in both sets |
|---|---|---|---|---|
| Multi-statement body shape and candidate coverage | CT5, CT6, CT7, CT9, CT10 (5) | G13, G18, G19, G22, G23 (5) - Worker 7 group 2: "Multi-statement body grammar and shape support" | Yes. Same cause and same target code. | Extend multi-statement body shape detectors and candidate generation in `native_planner.py` (`_try_multi_statement_repair`, `_straight_line_candidates`, `_statement_candidates`) plus `code_gate69.validate_function` to accept these bodies and generate candidates: missing branches, joint multi-line edits, and remainder/ceiling conditions. **This is the real target.** |
| Expression candidate coverage in `_expression_candidates` | CT2, CT3 (2) - numeric constant/offset fitting for single-return numeric functions | G16, G17, G21, G24, G29, G30 (6) - Worker 7 group 1: "Call-expression repair candidate coverage" | Partly. Same function and stage, but different candidate kinds: my rows need numeric constants/offsets; Worker 7 rows need call-expression edits. | Extend `_expression_candidates` example-driven candidate coverage to include both numeric fitting and call-expression shapes. A build of only one candidate kind fixes only one side, not both. |
| Default-argument example normalization / example conflict | CT8 (1) - conflict between omitted-arg call and explicit default-value call | None in Worker 7 grouped causes | No. Worker 7 group 3 is example extraction from tests (loop assertions, subscripted results), not default-argument normalization. | No shared single capability found. Building default-argument example normalization fixes CT8 only. |
| Example gathering from tests (`_repo_examples`) | None of my 8. CT8 stops in example gathering, but its cause is default-argument normalization, not missing test extraction. | G25, G27 (2) - Worker 7 group 3 | No. | `_repo_examples` extraction expansion would fix Worker 7 rows only, not my refused rows. |
| Keyword-only signature gate (`_simple_params`) | None | G15, G26 (2) - Worker 7 group 4 | No. | Keyword-only signature support would fix Worker 7 rows only, not my refused rows. |

Counts: multi-statement 5 mine + 5 Worker 7 = 10 rows; expression candidate coverage 2 mine + 6 Worker 7 = 8 rows, but with different candidate kinds; default-argument conflict 1 mine + 0 = 1 row.

## One capability worth building first

Build **multi-statement body grammar and shape support** first.

Why:
- It is the largest cause in my set: 5 of 8 refused rows (CT5, CT6, CT7, CT9, CT10).
- It matches Worker 7 group 2 exactly (5 of 15 rows: G13, G18, G19, G22, G23).
- It is the largest cross-set cause: 10 rows total. The expression path has 8 rows total, but my 2 need numeric fitting while Worker 7 6 need call-expression edits.
- It is one capability with one target area: accept more multi-statement function shapes and generate bounded candidates over their bodies. The body shapes in the 10 rows still need several candidate kinds: missing branch, joint multi-line edits, and remainder/ceiling condition.

## Prediction (willing to be wrong)

Cause: bodies with more than one statement do not fit the planner shape detectors or do not get the needed body candidate: missing branch, joint multi-line edits, or remainder/ceiling condition.

Prediction: if the next CLI round builds multi-statement body grammar and shape support (accept binding-return bodies and assignment-if-return bodies; add missing-branch, joint multi-line edit, and remainder/ceiling condition candidates), then:
- My set: CT5, CT6, CT7, CT9, CT10 will flip from refused to fixed at both Simple and MAX (5/5). CT1 and CT4 stay fixed. CT2, CT3, CT8 stay refused. No wrong edit on any of the 10 rows.
- Worker 7 set: G13, G18, G19, G22, G23 will flip from refused to fixed at both Simple and MAX (5/5), and no new wrong edit appears in its 15 rows.

This prediction is wrong if any of CT5, CT6, CT7, CT9, CT10 stays refused, or any of G13, G18, G19, G22, G23 stays refused, or any row gets a wrong edit.

Check after the next CLI round lands:
1. Record the new CLI head commit without changing the CLI branch (read-only).
2. Run the same 10-row runner against that head with git archive extraction, Simple and MAX: `python3 -B collaboration/run_laptop_cli_change_holdout.py --commit <new_head_sha>`.
3. Compare each row with the baseline: fixed, refused, or wrong edit. Check the five predicted rows flip to fixed and the other five keep their baseline class.
4. Read Worker 7 result/card at the same new head for G13, G18, G19, G22, G23 only (capability group result rows), or use Worker 7 report of the recheck. Do not read their fixture rows here.
5. Mark the prediction true only if all 10 predicted rows flip to fixed and no wrong edit appears in either set.

## What this card does not claim

- It does not claim a new CLI run. No new CLI run was executed for this card.
- It does not claim that the build will fix all 10 rows with one candidate kind. The body shapes differ; the prediction names the rows and the check that can falsify it.
