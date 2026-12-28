# Worker 9 patch check on 10 hidden change-task rows (5ce927b1 + port-r128 patch)

## Patch and method

- Base head: `5ce927b1efbd379518b0e5779e350d3a94408f65`.
- Fresh read-only archive: `git archive` of commit `5ce927b1efbd379518b0e5779e350d3a94408f65` into `/tmp/naroth-port-r128-src`. Archive sha256: `6ea867dc9382379f2aa5b9507b49988bd5b9a1d9e99f6a34d9c16c1608d81be5`.
- Patch source: `work/selfdev-champ` at `c94fbbaf`, file `collaboration/selfdev-straight-line-port-r128.patch`. Only this file was read. No round 129 or round 130 material was opened.
- Patch sha256: `e3144d5ff61785afc88f317ee7357fa8e46a59be1e8cde69a49f4602925bd3ab`.
- Patch touches one file: `naroth/naroth_cli/native_planner.py`. After apply, file sha256 is `c6776b245d53dcc5513abda90c52aa3fcc0c85f09806e20be44d19cba688526a`.
- `git apply --check` exit code: 0. `git apply` exit code: 0. Apply ran only inside `/tmp/naroth-port-r128-src`.
- The CLI source was read from the patched `/tmp` copy only. The CLI branch and all branches were not modified.
- Same 10 rows, same prompt `One of the tests fails. Fix the code.`, same levels Simple and MAX, same scoring rule as the baseline. Runner: `collaboration/run_laptop_cli_change_holdout.py` run on the `/tmp` patched tree.

## Per row before and after (Simple and MAX have the same result)

| Row | Repo | Shape | Before | After | Changed? | Diff if changed |
|---|---|---|---|---|---|---|
| CT1 | kiln_studio | wrong operator | fixed | fixed | no | no new diff; same one-line `-` to `+` fix in `glaze.py` |
| CT2 | harbor_beacon | wrong constant | refused | refused | no | none |
| CT3 | archive_shelf | off-by-one | refused | refused | no | none |
| CT4 | orchard_crates | wrong default | fixed | fixed | no | no new diff; same `bonus=2` to `bonus=6` fix in `crate.py` |
| CT5 | canal_lock | missing branch | refused | refused | no | none |
| CT6 | bakery_ledger | multi-line wrong operator and constant | refused | refused | no | none |
| CT7 | ferry_schedule | multi-line wrong operator and constant | refused | refused | no | none |
| CT8 | apiary_labels | multi-line wrong default and constant | refused | refused | no | none |
| CT9 | museum_tours | missing branch | refused | refused | no | none |
| CT10 | solar_pump | wrong comparison boundary | refused | refused | no | none |

All 20 runs have the same outcome, same changed files, same diff text, and same report error text before and after the patch.

## Totals

| Level | Fixed before | Fixed after | Refused before | Refused after | Fail before | Fail after |
|---|---|---|---|---|---|---|
| Simple | 2/10 | 2/10 | 8 | 8 | 0 | 0 |
| MAX | 2/10 | 2/10 | 8 | 8 | 0 | 0 |

- Rows that got worse: none.
- Wrong edits: 0 before, 0 after.
- Rows unchanged: all 10 at both levels.
- Fixed before and after: CT1, CT4.
- Refused before and after: CT2, CT3, CT5, CT6, CT7, CT8, CT9, CT10.

## What this proves and does not prove

- Proves: this patch changes no result on these 10 hidden rows at Simple or MAX. It does not add a fix and does not cause a wrong edit.
- Does not prove: the patch's intended behavior on other repos or task shapes. This is only the 10-row set.
- The 8 refused rows still fail because the planner returns `planner_failed` with planner status `unsupported`, no file change, and no test run.
