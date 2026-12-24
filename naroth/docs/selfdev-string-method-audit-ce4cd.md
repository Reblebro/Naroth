# Worker 9 string-method audit — `ce4cd29`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited or pushed. Review used a detached worktree at the exact commit and an archive copy for tests and mutation execution. The worker's corpus was not used as the audit oracle.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `ce4cd298147a537ed72d6eb76187ea51be42742c` |
| Parent | `ffeea29546cb272ee0f10bbb905eebf5fe061063` |
| Subject | `Add bounded string-method repair with method and control proof` |
| Diff | 6 files, +957 / -48 |
| Verdict | **PASS** on the string-method repair and hidden holdout; slice-boundary refusal boundary remains **FAIL** (pinned for the follow-up fix) |

Changed files: `collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev_corpus.py`, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/selfdev.py`, `naroth/tests/test_naroth_cli.py`.

## Diff scope

- `selfdev.py` changes only two refusal tuples, each adding `"string-method-refused"`. Both the baseline-passed and final `_classify` branches now map that kind to `honest_abstain`.
- `native_planner.py` adds `_STRING_METHOD_TASK_RE`, the three supported methods (`strip`, `lstrip`, `rstrip`), bounded evaluator/argument checks, structural and target guards, evidence-driven discovery, and plan integration. The 13 deleted lines are the priority-chain and plan-branch updates needed to place the new kind in the existing dispatch; no unrelated repair kind or module was changed.
- The tests add one focused test method, the corpus replaces `list_sorted` and `list_comp_off_by_one` with the two string-method fixtures, and the mutation record adds 62 `SM-` rows and updates 21 older rows.

## Independent hidden holdout

New script [selfdev_string_method_holdout.py](../../audit_holdouts/selfdev_string_method_holdout.py) creates disposable repositories and checks planner status, exact edit, refusal kind, and `selfdev._classify`; positive cases also run `selfdev.run_selfdev`.

Result on `ce4cd29` (exit `0`):

```text
SUMMARY: checked=36 pass=36 fail=0
```

That is 33 fixture cases / 36 checks:

- **No argument** — `strip()`, `lstrip()`, and `rstrip()` zero-argument repairs each plan `strategy=string-method` with the exact method-name edit and classify as `fixed_verified` (`discovered=1`, `attempted=1`, `fixed_verified=1`, `honest_abstain=0`, `wrong_edits=0`, `original_unchanged=true`).
- **Simple string argument** — `s.strip("-")`, `s.lstrip("-")`, `s.rstrip("-")` are refused with `status=unsupported`, `refusal_kind=string-method-refused`, reason `string method must take no arguments`, and `honest_abstain` for passed and failed baselines.
- **Character set** — `s.strip("xy")`, `s.lstrip("xy")`, `s.rstrip("xy")` are refused with the same argument refusal and `honest_abstain`.
- **Chained call** — `s.strip().rstrip()`, `s.lstrip().rstrip()`, `s.rstrip().lstrip()` are refused with `more than one candidate method call` and `honest_abstain`.
- **String longer than 64 characters** — a 65-character literal argument is refused with `string argument is not a bounded string` and `honest_abstain`.
- **Non-string input** — integer input `123` is refused with the same bounded-string reason and `honest_abstain`.
- **Control flow** — an `if` in the body is refused with `nested or unsupported control flow` and `honest_abstain`.
- **Decorator** — `@deco` on the target is refused with `function f is decorated` and `honest_abstain`.
- **Async function** — `async def f` is refused with `function f is async` and `honest_abstain`.
- **Nested definition** — both a nested helper inside `f` (`function body contains nested definitions`) and a target `f` nested inside `outer` (`function f is nested`) are refused with `honest_abstain`.

## Slice-boundary gate still red at this commit

`selfdev_slice_holdout.py` result on `ce4cd29`: **checked=16 pass=11 fail=5** (exit `1`). The five failures are the pinned cases the Worker 9 slice-boundary follow-up must fix:

- default parameter (`def f(values, n=0)`)
- keyword-only parameter (`def f(values, *, n)`)
- positional-only parameters (`def f(values, n, /)`)
- vararg parameter (`def f(values, *n)`)
- reversed parameter order (`def f(n, values)` accepted as planned)

The four non-simple shapes still lack `refusal_kind=slice-boundary-refused` and classify as `not_reproduced`; reversed parameter order is still planned as `slice-boundary`. These cases are the pass/fail gate for the follow-up commit.

## Tests and checks run

- New focused Worker test `test_native_planner_string_method_repair_and_refusal_guards`: **1 test OK in 1.974 s**, exit `0`.
- Self-development modules `test_self_develop96 test_self_evolve97 test_selfdev_rollback96 test_selfdev_supervisor97`: **27 tests OK in 0.542 s**, exit `0`.
- `./bin/naroth self-test` in the archive copy: exit `0`.
- Hidden string-method holdout: **36/36 checks pass**.
- Mutation record static validation: **524 rows, 524 unique IDs, 0 malformed rows**; all 524 old spans match their current source files (the earlier apparent mismatch was caused by decoding the regex `\t` text; decoding only `\n` gives one unique match), mutated sources parse, and all statuses are `Caught`. The diff adds 62 `SM-` rows and changes 21 older rows.
- Executed all **62 new `SM-` mutants**: **62/62 caught**, all non-zero test exits with assertion/error failures and no `SyntaxError` or `IndentationError`.
- Executed all **21 changed older rows**: **21/21 caught**, no syntax errors. Restored `native_planner.py` and `selfdev.py` hashes matched the exact worktree after execution.
- Full `tests.test_naroth_cli` in the archive copy: **113 tests OK in 138.058 s**, exit `0`.
- Follow-up: the slice-boundary refusal mapping and reversed-order failures were fixed in `89e3ce6ef56b1e9e40bfa048ee45fff30e78bc1e`; see `selfdev-slice-fix-audit-89e3ce6.md`.

## Unverified / limits

- The worker's 28-case corpus was not run by design; this audit uses the independent hidden holdout instead.
- 441 other mutation rows were checked statically only; the 62 new rows and 21 changed rows were executed.
- Real large repositories and real Docker isolation were not tested; all fixtures are disposable toy repositories without Docker.
- No target-branch edit, merge, or push was done.
