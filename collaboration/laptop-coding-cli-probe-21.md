# Native planner 21-prompt defect probe

This tracked list records the 21 defect-style prompts from the voice/chat routing probe. Each prompt was run through the real CLI native planner on the same disposable toy repository.

## Fixture and method

The fixture repository has:

```python
# calc.py
def add(a, b):
    return a - b
```

```python
# test_calc.py
import unittest
from calc import add

class CalcTests(unittest.TestCase):
    def test_add(self):
        self.assertEqual(add(2, 3), 5)
        self.assertEqual(add(4, 1), 5)
```

`.naroth.json` uses `["python3", "-B", "-m", "unittest", "-q"]`.

Each prompt was checked with `voice.is_task_request()` and run through:

```text
./bin/naroth run --repo <toy-repo> --task "<prompt>" --level Smart --allow-tests --plain --json
```

The before probe ran at commit `ced373e8bf18a898aef8c2ed18fbb26a69c85019`. The after probe ran on the planner fix in this branch.

Final result meanings:

- `fixed`: exit code 0, status `passed`, the toy tests passed, and only `calc.py` changed.
- `honest abstain`: status `planner_failed`, no changed files, and no edit applied.
- `fail`: any other outcome.

## Tracked 21-prompt list

All 21 prompts have the same voice/chat decision: **runner**. `voice.is_task_request(prompt)` is `True`; the chat handles each line by starting the real CLI task flow.

| # | Prompt | Voice/chat decision | Before runner plan | Before result | After runner plan | After result |
| ---: | --- | --- | --- | --- | --- | --- |
| 1 | `can u fix add` | runner | `example-repair` (1 step): `a - b` -> `a + b` | fixed | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 2 | `could u fix add?` | runner | `example-repair` (1 step): `a - b` -> `a + b` | fixed | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 3 | `i want add to work` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 4 | `i need add fixed` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 5 | `there's a bug in add` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 6 | `there is a bug in add` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 7 | `add is buggy` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 8 | `add is wrong` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 9 | `add gives the wrong answer` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 10 | `add is not adding` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 11 | `add doesn't add` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 12 | `add does not add` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 13 | `get add to return a + b` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `explicit-return` (1 step): `a - b` -> `a + b` | fixed |
| 14 | `make add use + instead of -` | runner | `example-repair` (1 step): `a - b` -> `a + b` | fixed | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 15 | `add should use + not -` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 16 | `use + in add` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 17 | `switch add to use +` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 18 | `replace - with + in add` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 19 | `swap - for + in add` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 20 | `make the add test pass` | runner | `example-repair` (1 step): `a - b` -> `a + b` | fixed | `example-repair` (1 step): `a - b` -> `a + b` | fixed |
| 21 | `get the add test passing` | runner | no plan (`planner_failed`: no explicit function match) | honest abstain | `example-repair` (1 step): `a - b` -> `a + b` | fixed |

## Result counts

| Run | Fixed | Honest abstain | Fail | Total |
| --- | ---: | ---: | ---: | ---: |
| Before (`ced373e`) | 4 | 17 | 0 | 21 |
| After | 21 | 0 | 0 | 21 |

## Repair kinds covered

- **Return value:** explicit bounded return expressions use `explicit-return` and must match all gathered examples; literal returns still use `example-repair` as before.
- **Operator:** explicit symbol wording (`use +`, `replace - with +`, `swap - for +`, `switch ... to use +`) is parsed by the deterministic fallback (`keyword-operator`) and verified against all gathered examples.
- **Argument handling:** ordinal argument requests and argument swaps use `argument-handling` with bounded validation and example verification.
- **Missing branch:** explicit conditional requests such as "when streak is zero" or "handle None" use `missing-branch` with example-backed guard values; the existing zero-divisor `add-guard` path is preserved.
- **Test-facing behaviour:** test-pass prompts use repository assertions through `example-repair` to change only the named function.

Every new plan is a single edit built from the named function's exact text. It goes through the existing core unique-snapshot validation, stale-text check before writing, atomic write, and run-directory before/changes/after patches plus `report.json` artifacts. Missing or conflicting evidence returns `planner_failed` with no changed files.
