# 64-case holdout at CLI `46f30a9`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/laptop-coding-cli` was not edited.

## Target and command

- CLI exact commit: `46f30a9d47a22db900ba90124d03f2f49b8d5f8f` (batch 17; parent `03241f2b45d5078a89e3e7982a45141d24674b85`).
- Worktree: detached worktree at the exact commit; removed after the run.
- Command:

```bash
python3 -B audit_holdouts/laptop_cli_next_holdouts.py --checkout .audit-cli-46f30a9
```

- Run exit code: `0`.
- Target checkout result: `OK target-checkout-unchanged: HEAD/status/diff unchanged`.

## Summary

```text
SUMMARY: cases=64 pass=42 honest_abstain=22 unsupported=0 blocked=0 fail=0
```

| CLI commit | Cases | PASS | HONEST_ABSTAIN | UNSUPPORTED | BLOCKED | FAIL |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `03241f2` | 64 | 42 | 22 | 0 | 0 | 0 |
| `46f30a9` | 64 | 42 | 22 | 0 | 0 | 0 |
| Change | 0 | 0 | 0 | 0 | 0 | 0 |

Comparison with the saved `03241f2` run:

- All 64 cases parsed in both runs.
- **0 label changes** between `03241f2` and `46f30a9`.
- **64 / 64 results and detail strings are identical**.
- All 15 product-goal chat cases still pass.
- `NH10_boolean_or_to_and_condition` still passes.
- `NH12_and_wording_arithmetic_fix` still passes.

## `NH11` (`return a and b`)

`NH11_boolean_return_fix_or_abstain` still gives **HONEST_ABSTAIN**:

```text
HONEST_ABSTAIN NH11_boolean_return_fix_or_abstain [boolean_return]: abstain rc=1 tests=not_run no edit; fixture baseline ran=4 failures=2 failed; expected source ran=4 passed
```

The batch 17 commit adds bounded `json.dumps` evaluation and boolean keyword toggling. It does not add direct boolean-operator repair for a `return a and b` shape, so `NH11` still abstains cleanly with no edit.

## Unverified / limits

- This run covers only the 64 hidden holdout cases; the full CLI gate was run separately in the batch 17 audit and passed 227 tests.
- Chat cases use piped `--plain` input with isolated homes and `COLUMNS=1000`; real TTY color and animation were not visually inspected.
- No merge, deployment, or target-branch edit was done.
