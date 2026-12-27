# r120 score on 8d6ca1a4

Commit tested: `8d6ca1a491e12b1f277321764c6680952e167219` (tip of `work/laptop-coding-cli`). Command: `python3 audit_holdouts/discovery_holdout_score.py 8d6ca1a491e12b1f277321764c6680952e167219 --worktree /tmp/naroth-8d6ca1a4 --tiers r120 --output audit_holdouts/discovery_holdout_score_r120_8d6ca1a4.json`

## Per-row results

| Row | Base result | Result on 8d6ca1a4 | Changed? |
| --- | --- | --- | --- |
| chained_threshold | failures=1 | refused | no |
| try_except_branch | failures=1 | refused | no |
| while_step | failures=1 | refused | no |
| nested_call | failures=1 | refused | no |
| tuple_unpack | failures=1 | refused | no |
| conditional_expr | failures=1 | refused | no |
| listcomp_filter | failures=1 | refused | no |
| dictcomp | failures=1 | refused | no |
| genexpr | failures=1 | refused | no |
| walrus | failures=1 | refused | no |
| match_case | failures=1 | refused | no |
| between | failures=1 | refused | no |
| computed_expected | failures=1 | refused | no |
| multi_return | failures=1 | refused | no |
| ambiguous_operator | failures=1 | refused | no |

No row changed between 5425fe0a and 8d6ca1a4. All 15 rows remained refused with the same reason: `failing assertion could not be reduced to a bounded call with a literal expected value`.

## Counts

- Refused: 15
- Fixed: 0
- Wrong: 0
- Crashed: 0

## Comparison with 5425fe0a

On 5425fe0a: refused 15, fixed 0, wrong 0, crashed 0. No change on 8d6ca1a4.

## What I could not check

- Whether the five CLI changes (AugAssign, Compare expression, probe fixtures F03/C20/C22) affect other tiers; only r120 was scored.
- Whether a future CLI version would fix these rows; baseline remains zero.