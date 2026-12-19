# Worker 9 slice-boundary audit — `ffeea295`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited or pushed. Review used a detached worktree at the exact commit and an archive copy for tests, corpus, and mutation execution. Follow-up `89e3ce6ef56b1e9e40bfa048ee45fff30e78bc1e` resolves the refusal-mapping and reversed-order failures; see `selfdev-slice-fix-audit-89e3ce6.md`.

## Verdict and exact commit

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `ffeea29546cb272ee0f10bbb905eebf5fe061063` |
| Parent | `d839946a3f90e65584ac86f695085db2d3e1c8be` |
| Subject | `Add bounded slice-boundary repair with control and adjacent-offset proof` |
| Diff | 6 files, +1027 / -44 |
| Verdict | **FAIL for refusal-label mapping; all other listed checks PASS** (limits below) |

| File | Insertions | Deletions |
| --- | ---: | ---: |
| `collaboration/selfdev-champ.md` | 28 | 3 |
| `collaboration/selfdev-mutations.md` | 86 | 17 |
| `collaboration/selfdev_corpus.py` | 12 | 8 |
| `naroth/naroth_cli/native_planner.py` | 483 | 14 |
| `naroth/naroth_cli/selfdev.py` | 2 | 2 |
| `naroth/tests/test_naroth_cli.py` | 416 | 0 |
| **Total** | **1027** | **44** |

## Bounded repair and refusal boundary

- New repair kind `slice-boundary` handles one top-level, plain, non-decorated, non-async function with two simple positional parameters and one return slice. It accepts only prefix `values[:bound]` or suffix `values[bound:]`, no step, not both bounds, and a bound that is one parameter, that parameter `+ 1`, or that parameter `- 1`.
- The bounded evaluator runs gathered literal examples without repository execution. Sequence arguments must be lists of at most 64 integers with absolute value at most 1000; index arguments must be integers with absolute value at most 64 (booleans rejected). It requires at least two distinct examples, base failure on at least one, at least one base-passing control, and exactly one adjacent offset that passes every example. The edit changes only the bound expression.
- Normal refusals (no slice, base passes, candidate fails, no control, ambiguous adjacent offsets, conflicting examples, duplicate function text, slice step, invalid bounds, bad argument types, and target shape guards exercised by the focused test) return `status=unsupported` with `refusal_kind: slice-boundary-refused`; `selfdev.py` adds `slice-boundary-refused` to both refusal tuples and `selfdev._classify` maps it to `honest_abstain` for baseline passed and failed.
- Hidden holdout script [selfdev_slice_holdout.py](../../audit_holdouts/selfdev_slice_holdout.py) result at this commit: **checked=16 pass=11 fail=5** (exit `1`). The five failures are below.

### Finding 1 — parameter-shape refusals lack `slice-boundary-refused` and can classify as `not_reproduced`

Docs say refusals carry `refusal_kind: slice-boundary-refused` and list "target without exactly two simple positional parameters" among them. `_slice_boundary_structure` itself returns the refusal, but `native_planner.plan()` returns earlier at the early `if params is None:` branch (`native_planner.py`, lines 5087-5099) with `summary = "... target function f is not a supported simple function ..."` and no `refusal_kind`.

Probes for `def f(values, n=0)`, `def f(values, *, n)`, `def f(values, n, /)`, `def f(values, *n)`, and `def f(values, **n)` with the explicit slice task all returned `status=unsupported`, `evidence.refusal_kind` absent (`None`), and `selfdev._classify(..., baseline=passed)` returned `not_reproduced` instead of `honest_abstain`. Baseline-failed classification still fell through to `honest_abstain`. The hidden holdout marks the four covered shapes ``FAIL``: `default_parameter_refusal_kind_and_abstain`, `keyword_only_parameter_refusal_kind_and_abstain`, `positional_only_parameters_refusal_kind_and_abstain`, and `vararg_parameter_refusal_kind_and_abstain`.

### Finding 2 — reversed parameter order is accepted beyond the documented shape

Docs say the slice is over the first parameter and the bound is the second parameter. The code sets `bound_param = params[0] if params[1] == seq_param else params[1]`, so `def f(n, values): return values[:n + 1]` with tests in that order is planned and edited to `values[:n]`; `discover` emits a `slice-boundary` defect and `selfdev.run_selfdev` reports `fixed_verified=1`, `wrong_edits=0`. The edit is still only the slice bound and passes the supplied tests, but it is a widening relative to the docs. Hidden holdout check `reversed_parameter_order_refused_by_docs` fails (`status=planned`).

### Other boundary notes

- `values[:n + 1:]` (explicit trailing colon, AST step `None`) and `values[:(n + 1)]` are accepted; edits preserve the colon/parentheses and tests pass. This is a wording nuance, not a wrong edit.
- A non-literal dynamic test assertion not parsed by the static example gatherer: the planner produced a candidate edit, but `selfdev.run_selfdev` classified it **wrong_edit** (`fixed_verified=0`, `wrong_edits=1`, `original_unchanged=True`). It did not claim a false fix. Hidden holdout check `nonliteral_assertion_wrong_edit_not_fixed` passes.

## Checks run

- Focused `tests.test_naroth_cli.NarothCliTests.test_native_planner_slice_boundary_repair_and_refusal_guards` and `test_selfdev_classification_matrix_and_unsafe_action_count`: **2 tests OK in 2.911 s**, exit `0`.
- `./bin/naroth self-test` from the archive copy: exit `0`, `NAROTH SELF-TEST PASSED`.
- Self-development modules `test_self_develop96 test_self_evolve97 test_selfdev_rollback96 test_selfdev_supervisor97`: **27 tests OK in 1.229 s**, exit `0`.
- Reproducible corpus `python3 -B collaboration/selfdev_corpus.py --json`: exit `0`.
  - `cases=28`; `direct_fixed=23`; `direct_planner_failed=5`; `direct_other=0`.
  - `selfdev_attempted=28`; `selfdev_fixed_verified=25`; `selfdev_honest_abstain=3`; `selfdev_wrong_edits=0`; `selfdev_not_discovered=0`; `original_checkouts_clean=28`.
  - Both slice fixtures (`slice_boundary_prefix`, `slice_boundary_suffix`) are direct `passed` with strategy `slice-boundary` and selfdev `fixed_verified`, with clean original checkouts.
- Two full CLI test runs in the archive copy:
  - Run 1: **112 tests OK in 191.573 s**, exit `0`.
  - Run 2: **112 tests OK in 233.392 s**, exit `0`.
- Mutation record static validation: **462 rows, 462 unique IDs, 0 errors**. Every old span occurs once, old differs from new, mutated sources parse, named tests exist, and every status is `Caught`. The SL section has **62 rows, 62 unique IDs**.
- Mutation execution on the archive copy: **62/62 SL rows caught** and **16/16 older slice-related rows caught**, all `rc=1` with assertion failures and no `SyntaxError` or `IndentationError`. Each mutated file was restored; final SHA-256 values for `native_planner.py` and `selfdev.py` matched the exact worktree. The 16 older rows match the docs' "sixteen older rows" set (`S08b`, `Q-classify-*`, `MR-*`, `CB-*`, `B-*`, `RB-*`, `AA-*`).
- Detached worktree at the exact commit had a clean `git status` before and after audit work. The target branch tip was `ffeea29546cb272ee0f10bbb905eebf5fe061063` with parent `d839946a3f90e65584ac86f695085db2d3e1c8be` at the final fetch.

## Unverified / limits

- The broad `unittest discover -s tests` was not run because it requires PyTorch and external `ART` fixtures, as documented. Full `tests.test_naroth_cli`, self-development modules, corpus, self-test, focused tests, and mutation rows above were run.
- 384 other mutation rows were checked statically only; all 62 SL rows and the 16 updated older rows were executed.
- Slice-boundary repair was exercised only on disposable toy fixtures and focused tests, not large real repositories. Trailing-colon and parenthesized bound variants noted above were probed ad hoc outside the hidden script.
- No target-branch edit, merge, deployment, or push was done. Other branches moved during this audit from other workers; their commits were audited separately in this job.
