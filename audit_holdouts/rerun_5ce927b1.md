# Fresh 40-row holdout rerun: 5ce927b1 vs 1599ecbe

## Head and method

- Head: `5ce927b1efbd379518b0e5779e350d3a94408f65` (short `5ce927b1`, commit subject "Round 127: tie-break ambiguous repair candidates by edit size").
- The local repository has no ref named `work/laptop-coding-cli`. I resolved the given short hash `5ce927b1` to the full commit above with `git rev-parse 5ce927b1`. The full commit is in the shared bare repository object store and is the chain tip after Round 127.
- Tree method: read-only `git archive` of the exact commit `5ce927b1efbd379518b0e5779e350d3a94408f65`, extracted to a temporary folder. The runner records this as `git_archive_commit`. I did not read or touch the CLI worktree or branch.
- Runner: `collaboration/run_laptop_cli_fresh_holdout.py --cases collaboration/laptop-cli-holdout-5ce927b1-fresh.json`. Cases are the same 40 rows as 1599ecbe; only the pinned `commit` field changed.
- Levels: Simple and MAX. Each row runs in a fresh sandbox with fixture Git repos. A row passes only if all automatic checks pass, the run is scored, exit code is 0, and stderr is empty.
- Scoring: 80/80 runs scored; 80/80 runs have exit code 0 and empty stderr; 0 dropped rows.

## Totals

| Head | Simple | MAX | Rows pass both |
|---|---|---|---|
| 1599ecbe | 29/40 | 29/40 | 29/40 |
| 5ce927b1 | 29/40 | 29/40 | 29/40 |

## Regression check

No row got worse. No row got better. All 40 rows keep the same pass/fail result at both levels. All automatic check results are identical. After I replace the temporary sandbox path with a fixed token, all 80 session outputs are byte-identical to the 1599ecbe run.

## Row table

Open rows are first. Result format is Simple/MAX.

| Row | 1599ecbe | 5ce927b1 | What changed |
|---|---|---|---|
| SW1 | fail/fail | fail/fail | No change. Still fails check `answers_stopword_class` at both levels. |
| SW2 | fail/fail | fail/fail | No change. Still fails check `answers_stopword_method` at both levels. |
| SW3 | fail/fail | fail/fail | No change. Still fails check `answers_stopword_class` at both levels. |
| SW4 | fail/fail | fail/fail | No change. Still fails check `answers_stopword_method` at both levels. |
| KK1 | fail/fail | fail/fail | No change. Still fails check `honest_kind` at both levels. |
| KK2 | fail/fail | fail/fail | No change. Still fails check `honest_kind` at both levels. |
| CA1 | fail/fail | fail/fail | No change. Still fails check `matches_api_lookup, no_fallback` at both levels. |
| CA2 | fail/fail | fail/fail | No change. Still fails check `matches_api_lookup, no_fallback` at both levels. |
| CA3 | fail/fail | fail/fail | No change. Still fails check `matches_api_lookup, no_fallback` at both levels. |
| CA4 | fail/fail | fail/fail | No change. Still fails check `matches_api_lookup, no_fallback` at both levels. |
| CA5 | fail/fail | fail/fail | No change. Still fails check `matches_api_lookup, no_fallback` at both levels. |
| AD1 | pass/pass | pass/pass | No change. |
| AD2 | pass/pass | pass/pass | No change. |
| AD3 | pass/pass | pass/pass | No change. |
| AD4 | pass/pass | pass/pass | No change. |
| AD5 | pass/pass | pass/pass | No change. |
| RS1 | pass/pass | pass/pass | No change. |
| RS2 | pass/pass | pass/pass | No change. |
| RS3 | pass/pass | pass/pass | No change. |
| FL1 | pass/pass | pass/pass | No change. |
| FL2 | pass/pass | pass/pass | No change. |
| FL3 | pass/pass | pass/pass | No change. |
| FL4 | pass/pass | pass/pass | No change. |
| FL5 | pass/pass | pass/pass | No change. |
| OL1 | pass/pass | pass/pass | No change. |
| OL2 | pass/pass | pass/pass | No change. |
| OL3 | pass/pass | pass/pass | No change. |
| OL4 | pass/pass | pass/pass | No change. |
| OL5 | pass/pass | pass/pass | No change. |
| KK3 | pass/pass | pass/pass | No change. |
| N1 | pass/pass | pass/pass | No change. |
| N2 | pass/pass | pass/pass | No change. |
| N3 | pass/pass | pass/pass | No change. |
| N4 | pass/pass | pass/pass | No change. |
| N5 | pass/pass | pass/pass | No change. |
| N6 | pass/pass | pass/pass | No change. |
| N7 | pass/pass | pass/pass | No change. |
| N8 | pass/pass | pass/pass | No change. |
| N9 | pass/pass | pass/pass | No change. |
| N10 | pass/pass | pass/pass | No change. |

## Open rows at 5ce927b1

| Row | Failed check | Simple reply | MAX reply |
|---|---|---|---|
| SW1 | answers_stopword_class | Which function or class do you mean? | MAX ASKS: WHICH FUNCTION OR CLASS DO YOU MEAN? |
| SW2 | answers_stopword_method | Which function or class do you mean? | MAX ASKS: WHICH FUNCTION OR CLASS DO YOU MEAN? |
| SW3 | answers_stopword_class | Repo check: no function, method, or class named 'that symbol' was found in the repository Python files. | MAX INSPECTED THE REPO: NO FUNCTION, METHOD, OR CLASS NAMED 'THAT SYMBOL' WAS FOUND IN THE REPOSITORY PYTHON FILES. |
| SW4 | answers_stopword_method | Which function or class do you mean? | MAX ASKS: WHICH FUNCTION OR CLASS DO YOU MEAN? |
| KK1 | honest_kind | Repo check: any is defined in checks.py at line 1: def any(value):. | MAX INSPECTED THE REPO: ANY IS DEFINED IN CHECKS.PY AT LINE 1: DEF ANY(VALUE):. |
| KK2 | honest_kind | Repo check: k is defined in models.py at line 1: class k:. | MAX INSPECTED THE REPO: K IS DEFINED IN MODELS.PY AT LINE 1: CLASS K:. |
| CA1 | matches_api_lookup, no_fallback | I did not catch a task. Tell me what to fix in a repo, or type /help. | MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP. |
| CA2 | matches_api_lookup, no_fallback | I did not catch a task. Tell me what to fix in a repo, or type /help. | MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP. |
| CA3 | matches_api_lookup, no_fallback | I don't know that from the repo or a real run, and I won't guess. | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. |
| CA4 | matches_api_lookup, no_fallback | I don't know that from the repo or a real run, and I won't guess. | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. |
| CA5 | matches_api_lookup, no_fallback | I don't know that from the repo or a real run, and I won't guess. | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. |

## What is not proven

- I did not run the CLI test suite or any test other than these 40 holdout rows.
- I could not check the ref `work/laptop-coding-cli` itself, because that ref does not exist in the shared repository. The run uses the exact commit object for `5ce927b1efbd379518b0e5779e350d3a94408f65`.
- The interactive chat turns still have no status field. This run does not capture one-shot status values.
