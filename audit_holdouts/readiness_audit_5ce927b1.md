# Readiness math audit on `5ce927b1`

- Target commit: `5ce927b1efbd379518b0e5779e350d3a94408f65`.
- Claimed score: `425 / 1000` (gate/tests 150 + known repairs 0 + generalisation 125 + hidden fixes 150).
- Audit is read-only for code and test fixtures. I ran only the unittest loader to count tests. I did not run the full CLI suite.
- No round 129 material was read.

## 1. Gate and tests: claimed 150, all or nothing

**Result: right, supported by the committed test receipt.**

- Test count: `naroth/tests/test_naroth_cli.py:43` has `EXPECTED_CLI_TEST_COUNT = 688`. The unittest loader at `5ce927b1` also reports 688 tests.
- Pass and time receipt: commit `5ce927b1` message line 11 says `Tests: 688 passed in 2548.296s.`
- Timeout: `naroth-cli/regression_gate.py:42` has `FULL_CLI_TEST_TIMEOUT = 3600`. The full gate step at lines 860-875 runs `tests.test_naroth_cli` and accepts only exit 0 with `OK`.
- `2548.296s < 3600s`, so the run fits inside the gate timeout.
- Limitation: no separate test-summary log or gate receipt file exists for this run. The pass and time come from the commit message, not from a run I executed. I did not independently re-run the full 688-test suite.

## 2. Known repairs: claimed 0

**Result: 0 is not contradicted, but the ledger could not be verified.**

- I found no known-repairs ledger file in the workspace or in any git ref. Searches for `ledger`, `known repairs`, `known-repairs`, and similar names found no such ledger.
- Because the claim is 0, this part adds no points either way.
- I could not verify that "no fix in the known-repairs ledger is both landed and proven" without the ledger file itself. If that ledger exists outside this repository, it is not checked here.

## 3. Generalisation probe: claimed 125

**Result: right.**

- `audit_holdouts/r128_probe_5ce927b1.md:14` records 15 fixed / 15 refused / 0 fail on `5ce927b1`.
- `audit_holdouts/r128_probe_5ce927b1.md:16` gives `250 x 15 / 30 = 125`.
- All 15 fixed rows ran their baseline test (`ran=1`, failed) and after test (`ran=1`, `passed_unverified`) at lines 55-71. Each changed only the target file and reversed the probe defect patch.
- `G20` quote style: the diff swaps the reversed arguments correctly and uses single quotes instead of double quotes around the space string; behavior is the same and the row test passes (`r128_probe_5ce927b1.md:71,74`). This does **not** reduce the count.
- `passed_unverified`: tests really ran (`ran=1`); only Docker sandbox verification is missing (`r128_probe_5ce927b1.md:90`). The agreed rule requires the row's own tests to run, not sandbox verification. This does **not** reduce the count, but the evidence is weaker than `passed_verified`.

## 4. Hidden unseen fixes: claimed 150

**Result: right; no point rests on a worker patch.**

- `audit_holdouts/r127_score_5ce927b1.md:6` records fixed 5 / refused 9 / fail 1 out of 15.
- `audit_holdouts/r127_score_5ce927b1.md:7` records that the after-test ran on the 5 fixed rows (`ran=1`, OK). The 5 fixed rows are `chained_threshold`, `listcomp_filter`, `dictcomp`, `genexpr`, and `computed_expected` (`r127_score_5ce927b1.md:13-29`).
- The rule is `450 x fixed / 15`: `450 x 5 / 15 = 150`.
- `audit_holdouts/r127_score_5ce927b1.md:287` says all six applied edits (5 fixed + 1 wrong) were written by Naroth alone, in its isolated work copy; no hand edit was made by the auditor. Line 315 repeats that the 5 fixed rows are fixed by Naroth alone.
- `ambiguous_operator` is counted as `fail` because its edit is wrong (`r127_score_5ce927b1.md:260-283`), so it is not part of the 5.
- These 5 fixes also use `passed_unverified`; as in part 3, the tests ran, so the count holds under the stated rule.

## Total

- Gate/tests: **150**
- Known repairs: **0**
- Generalisation: **125**
- Hidden fixes: **150**

**Total I get: 425 / 1000.** This matches the reported score.

## What I could not verify

- I did not execute the full `tests.test_naroth_cli` run. The 688-pass and 2548.296s claim is taken from the commit message at `5ce927b1`; no separate log/receipt was found.
- I found no known-repairs ledger file, so the 0 claim for known repairs could not be checked against a ledger.
- All probe and hidden fixed rows have `passed_unverified` evidence, not `passed_verified` Docker evidence.
