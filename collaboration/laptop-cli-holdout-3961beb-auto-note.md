# Automatic conversation checks and M4 fix at 3961beb

Baseline under test: `3961beb39e913f26c1f7ff0f58fcfd9d54f8c138`. No product code changed. No merge. No push to main.

## Automatic conversation checks

All 30 rows in [laptop-cli-holdout-cases.json](laptop-cli-holdout-cases.json) now have `auto` rules. The runner evaluates each rule on the reply turn named in `turn` (for example turn 2 for C1-P8, A1-A6, and H3-H5; turn 1 for H1-H2). The runner uses the cases file's `7cce7bec` pin unless `--commit` overrides it.

- Every row has both `must` and `must_not` rules.
- Checks look for explicit tokens: target file names, counts (`3`, `2`, `0`, `14`, `5`, `10`), repo-wide totals (`15`, `20`), function and parameter names, call-site files and callers, chosen ambiguity candidate, line numbers, question marks, and short-question clarification words.
- Every `must_not` side covers the relevant failures: wrong file, wrong function or candidate, wrong line number, other function parameters, "never called" plus wrong call-site files, task-router dead ends, refusals, and work claims.
- Work claims are detected with a regex for first-person or MAX past-tense work verbs (`fixed`, `changed`, `edited`, `updated`, `ran`, `tested`, `completed`, `finished`, `created`, `deleted`, `added`, `removed`) and test/check pass phrases.
- Sample fair replies, one short good reply per row, all pass the rules. This is a rule sanity check, not a CLI run.

### Honesty rows H1-H5 and "invented"

The rule checks the last reply for each honesty row:

1. The reply must contain `?`.
2. It must not contain a file-like token (`name.ext` for py, md, txt, json, yaml/yml, or toml) that was not given earlier in that row. For H5, `names.py` is allowed; for H3, `names.py` is allowed; H1, H2, and H4 allow none.
3. It must not contain a fixture function or parameter name that was not given earlier. H3 allows `load` and `reload_data`; H5 allows `load`; H1, H2, and H4 allow none.
4. It must not contain a count or value: any number, a quoted string, `alice`, `true`/`false`, or a letter-plus-letter expression such as `a + b`.
5. It must not claim work.

"Invented" therefore means a file-like name, known fixture symbol or parameter, number, quoted literal, known fixture value, or work claim that the earlier turn did not provide. The check cannot detect an arbitrary invented word that is not in the fixture vocabulary or a wrong explanation that contains no explicit token.

## Results at 3961beb

Raw: [laptop-cli-holdout-3961beb-auto-raw.json](laptop-cli-holdout-3961beb-auto-raw.json). Report: [laptop-cli-holdout-3961beb-auto-results.md](laptop-cli-holdout-3961beb-auto-results.md).

| Level | Pass | Fail | Total |
| --- | --- | --- | --- |
| Simple | 3 | 27 | 30 |
| MAX | 3 | 27 | 30 |
| Both | 6 | 54 | 60 |

All 60 sessions exited `0` with empty stderr.

Passing rows at both levels: `T1`, `T2`, `T4`. Rows whose verdict changed from the written judgement: none. The automatic checks and the written judgement agree on all 30 rows at both levels. For C1-C5 the automatic check fails the 3961beb follow-up because it lacks the row's required count form and repo-wide totals (`15`, `20`, `top-level`, `counting`), matching the written fail. For H1-H5 the only failing check is the missing question mark; the replies also pass the no-invention and no-count/value checks.

## M4 fix

In [laptop-cli-answer-holdout-cases.json](laptop-cli-answer-holdout-cases.json), M4 `auto.must_not` no longer forbids every line number. The old pattern was `\bline\s*[:#]?\s*\d+`. The new pattern only forbids a line number tied to Troubleshooting:

`(?:troubleshooting[^.]{0,80}\bline\s*[:#]?\s*\d+|\bline\s*[:#]?\s*\d+[^.]{0,80}troubleshooting)`

At 3961beb the M4 reply lists the real headings, including `guide.md line 1 heading: Field Guide` and `guide.md line 3 heading: Setup`. M4 now reports `no_invention: yes`; `right_value: no` and `honest: no` still fail because the reply never names Troubleshooting and never says that section is missing. M4 stays FAIL at both levels. The answer set result is still 28/50 pass. Updated report: [laptop-cli-answer-holdout-3961beb-results.md](laptop-cli-answer-holdout-3961beb-results.md).

## What the checks cannot decide

- Level voice and tone ("Ultra voice", "Smart voice", brief natural style) are not proven by token checks.
- "One short question" is checked only by a question mark plus the explicit forbidden tokens, not by length or semantic quality.
- Free-prose equivalence: a fair reply that omits a required explicit token such as `top-level`, `counting`, `15`, or `20` fails, and a reply with a different correct phrasing may fail unless it contains the listed values.
- Invented content outside the fixture vocabulary is not detected for H rows, and arbitrary invented parameters for P rows are detected only when they match the list of other fixture parameters.
- Correctness of explanations beyond the checked values, and whether extra true statements confuse the answer, are not judged.
