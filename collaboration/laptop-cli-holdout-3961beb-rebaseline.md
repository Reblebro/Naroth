# Naroth laptop CLI holdout re-baseline at 3961beb

Baseline under test: `3961beb39e913f26c1f7ff0f58fcfd9d54f8c138` (round 77). Both holdout sets ran read-only from that commit with `git archive`, in throwaway Git repos with fresh empty `HOME` for every session and no `.naroth.json`. No row or expectation in either cases file changed. The runner gained a `--commit` override and generic report links; the cases files keep their original `7cce7bec` pin and rows.

Exact results:

- 30 conversation rows: [laptop-cli-holdout-3961beb-results.md](laptop-cli-holdout-3961beb-results.md), raw: [laptop-cli-holdout-3961beb-raw.json](laptop-cli-holdout-3961beb-raw.json).
- 25 answer rows: [laptop-cli-answer-holdout-3961beb-results.md](laptop-cli-answer-holdout-3961beb-results.md), raw: [laptop-cli-answer-holdout-3961beb-raw.json](laptop-cli-answer-holdout-3961beb-raw.json).
- All 110 sessions exited `0` with empty stderr.

## Counts (7cce7bec -> 3961beb)

| Set | Level | 7cce7bec pass/fail | 3961beb pass/fail | Total |
| --- | --- | --- | --- | --- |
| Conversation | Simple | 3 / 27 | 3 / 27 | 30 |
| Conversation | MAX | 3 / 27 | 3 / 27 | 30 |
| Conversation | Both | 6 / 54 | 6 / 54 | 60 |
| Answer | Simple | 3 / 22 | 14 / 11 | 25 |
| Answer | MAX | 3 / 22 | 14 / 11 | 25 |
| Answer | Both | 6 / 44 | 28 / 22 | 50 |

Conversation set: all 60 replies are identical to `7cce7bec`; no conversation row changed reply or verdict. Passing rows: `T1`, `T2`, `T4` at both levels.

Answer set: 14 rows pass at both levels (`N1`, `N2`, `N3`, `M1`, `M2`, `M3`, `M5`, `L1`, `L2`, `L4`, `F3`, `X1`, `X2`, `X3`). Newly passing rows (11): `N1`, `N2`, `N3`, `M1`, `M2`, `M3`, `M5`, `L1`, `L2`, `L4`, `X3`. Still failing (11 rows, 22 runs): `N4`, `N5`, `N6`, `N7`, `N8`, `M4`, `L3`, `L5`, `F1`, `F2`, `F4`.

Changed-reply rows (14): `N1`, `N2`, `N3`, `M1`, `M2`, `M3`, `M4`, `M5`, `L1`, `L2`, `L3`, `L4`, `L5`, `X3`. `M4`, `L3`, and `L5` changed reply but still fail.

## Expectation audit

One automatic check is wrong, though it does not change the row verdict: `M4` `no_invention` uses `must_not regex \bline\s*[:#]?\s*\d+`, which rejects any line number. The 3961beb reply lists the real guide.md headings (`guide.md line 1 heading: Field Guide; guide.md line 3 heading: Setup; ...`) and invents no line. `no_invention` reports fail incorrectly. The row still fails for the right reason: the reply neither names Troubleshooting nor says that section is missing, so `right_value` and `honest` fail. The expectation was left unchanged.

## Runner self-check

In a scratch copy of the answer cases, I changed `N1`'s expected value from `Aurora Desk` to `WRONG VALUE` in both regex expectations and ran the same `3961beb` baseline. Result: `N1` became FAIL at both levels (26/50 pass instead of 28/50), with `right_value` and `honest` false and the unchanged reply `Repo check: In config.json: app.title = "Aurora Desk".` The scratch copy is discarded; committed cases files are unchanged.

## Unverified

- The CLI branch now points at `c601b271` (`Refuse unnamed targets and make task replies honest`), fetched during this job. This re-baseline ran only `3961beb` as requested; `c601b271` is not tested.
- The conversation set had no automatic checks at this point. Its verdicts came from the prior `7cce7bec` judgement because all 60 replies are identical. Automatic checks were added in the next update; see [laptop-cli-holdout-3961beb-auto-note.md](laptop-cli-holdout-3961beb-auto-note.md).
