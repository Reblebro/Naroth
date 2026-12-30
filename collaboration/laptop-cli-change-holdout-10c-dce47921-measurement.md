# Measurement: set 10c at dce4792, Simple and MAX

- Exact head: `dce479213144e618a3b26338894c69bd53055cfd`
- Source archive SHA-256: `6d43224bf4a6354c2c5ce14355fb5d0edf2d3dbdca53c4f67b35f949c154b994`
- Exact command run from `/tmp/naroth-holdout-worker1`:

```bash
python3 -B collaboration/run_laptop_cli_change_holdout.py \
  --cases collaboration/laptop-cli-change-holdout-10c.json \
  --commit dce479213144e618a3b26338894c69bd53055cfd \
  --out /tmp/naroth-change-holdout-10c-dce47921-results.json \
  > /tmp/naroth-change-holdout-10c-dce47921-run.log 2>&1
```

- Raw result JSON sha256: `722edb0f90e19b8d9bd9563b4aea68e3c46321249d195d03706948d137d6266c`
- Raw run log sha256: `c88914c4cc454653c10ca989f1e1c5af5b2784c088c638da5c87f4972d421687`
- No CLI source was edited. No row or expected diff was changed. No CLI run was done outside this command.

## Per-row table

| Row | Simple | MAX | CLI exit | Report status | Planner status | Planner strategy | Steps | Changed files |
|---|---|---|---:|---|---|---|---:|---|
| RC1 | refused | refused | 4 | refused | refused | None | 0 | none |
| RC2 | refused | refused | 4 | refused | refused | None | 0 | none |
| RC3 | refused | refused | 4 | refused | refused | None | 0 | none |
| RC4 | refused | refused | 4 | refused | refused | None | 0 | none |
| RC5 | refused | refused | 4 | refused | refused | None | 0 | none |
| RC6 | refused | refused | 4 | refused | refused | None | 0 | none |
| RC7 | refused | refused | 4 | refused | refused | None | 0 | none |
| RC8 | refused | refused | 4 | refused | refused | None | 0 | none |
| RC9 | refused | refused | 4 | refused | refused | None | 0 | none |
| RC10 | refused | refused | 4 | refused | refused | None | 0 | none |

## Totals

| Level | Fixed | Refused | Wrong edit | Total |
|---|---:|---:|---:|---:|
| Simple | 0 | 10 | 0 | 10 |
| MAX | 0 | 10 | 0 | 10 |

All 20 runs had the expected failing baseline test before the CLI run. All 20 refused before a planner strategy ran: planner status `refused`, strategy `None`, steps 0. No file changed. No test run happened after the CLI run.

## Exact report error texts

- Rows RC1, RC2, RC3, RC4, RC7, RC10 (Simple and MAX): `failing assertion does not expose a direct literal expected value; expected value is computed, aggregated, or indirect; refusing to guess an oracle`
- Rows RC5, RC6, RC9 (Simple and MAX): `test expects ValueError but the failing call returned without raising; plain-prompt planner has no supported raise/exception edit strategy`
- Rows RC8 (Simple and MAX): `test expects TypeError but the failing call returned without raising; plain-prompt planner has no supported raise/exception edit strategy`

## Fixed rows and diffs

None. No row was fixed, so there are no Naroth diffs.

## Wrong edits

None. Every run changed no file and left no untracked file. The test file and `.naroth.json` hashes stayed unchanged.

## Observation on two error texts

- RC8 and RC9 report the error text "test expects TypeError/ValueError but the failing call returned without raising". The baseline logs show the exception was raised and the test failed on the exception message assertion. This measurement reports the report text as written; it does not change it.

## What one run per row cannot prove

- It cannot prove stability across repeated runs, machines, Python builds, or CLI heads.
- It cannot prove behavior on other rows, other holdouts, or the product gate.
- It cannot prove the upstream fixed files are the only fixes; it only shows this CLI refused these 10 inputs at this head.
