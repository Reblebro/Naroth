# Laptop CLI batch 17 audit — `46f30a9`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branches were not edited or pushed. The CLI was audited in a fresh detached worktree at the exact commit; focused tests, mutations, and probe mutants ran in a disposable extracted copy at the same commit.

## Exact commit and fetch status

| Branch | Exact commit | Parent | Subject | Verdict |
| --- | --- | --- | --- | --- |
| `work/laptop-coding-cli` | `46f30a9d47a22db900ba90124d03f2f49b8d5f8f` | `03241f2b45d5078a89e3e7982a45141d24674b85` | `Batch 17: add bounded json.dumps and boolean keyword repair` | **PASS** |
| `work/selfdev-champ` | `981ada50ee45c1084e03f861485e9ed8a8222d83` | `67d27f69f25320c0ceb0d8d09e34d957594960fa` | No new commit after `981ada5` | Nothing newer to audit |
| `work/suite-doctor` | `545d950568f732a81c51fce0c22889b506a53f61` | `c53446cca4cbede1767ab11036e50c5a3ff0754c` | Round 23 audit separate | No new commit after `545d950` |

At the end of this job, `work/laptop-coding-cli` is still at `46f30a9`; no batch 18 commit is pushed. `work/selfdev-champ` is still at `981ada5`; no newer Worker 9 commit is pushed.

## Diff scope

| File | Insertions | Deletions |
| --- | ---: | ---: |
| `collaboration/laptop-coding-cli-real-function-families.md` | 191 | 0 |
| `naroth-cli/regression_gate.py` | 46 | 0 |
| `naroth/code_gate69.py` | 45 | 0 |
| `naroth/naroth_cli/native_planner.py` | 23 | 0 |
| `naroth/tests/test_naroth_cli.py` | 198 | 0 |
| **Total** | **503** | **0** |

## Six batch 17 probe targets

Decoded the compressed `REAL_FUNCTION_FAMILIES_BATCH17_PROBE_DATA_B64` payload from `naroth-cli/regression_gate.py`.

| ID | Tracked target | Real function | Family | Patch apply | Old line count in source |
| --- | --- | --- | --- | --- | ---: |
| J01 | `naroth/lesson_memory.py` | `canonical` | `bounded-json-dumps` | Pass | 1 |
| Y01 | `naroth/collaboration_dashboard.py` | `bundle` | `exception-type` | Pass | 1 |
| T01 | `naroth/reading_trace.py` | `answer` | `exception-type` | Pass | 1 |
| D01 | `naroth/activity_monitor.py` | `collect` | `default-value` | Pass | 1 |
| D02 | `naroth/waypoints.py` | `search` | `default-value` | Pass | 1 |
| M01 | `naroth/self_dossier.py` | `structure` | `missing-import` | Pass | 1 |

Checks on the probe data:

- Six unique IDs and six unique target files; every target is a tracked file at `46f30a9`.
- Each listed function is a real top-level function in the target file at `46f30a9`.
- Each patch touches only its target file and passes `git apply --check` on the clean commit.
- Each removed old line occurs exactly once in its target source.
- The focused manifest test also passed and confirms the six targets are disjoint from earlier family-probe loaders, checks the six families, expected/forbidden edits, prompts, tests, and fixture config.
- Probe result on the disposable copy: `fixed=6 abstain=0 fail=0`.

## Bounded `json.dumps` rules and boolean keyword replacements

The production code matches the report:

- **`_json_dumps_call`** recognizes only direct `json.dumps(...)` with exactly one positional argument. It does not accept `json.loads` or arbitrary attribute methods.
- **Shadowing:** evaluation refuses `json` bound in the environment; validation refuses `json` in scope.
- **Options in `_json_dumps_options`:**
  - `sort_keys` and `ensure_ascii` accept only boolean literal constants.
  - `separators` accepts only a two-element tuple or list of bounded string literals.
  - `indent` accepts only `None` or an integer literal in `0..8` (a boolean is refused).
  - Duplicate keywords, unknown keywords, wrong arity, and other value types raise `ValueError`.
- **Evaluation:** evaluates the argument, applies `bounded(value)`, serializes with `json.dumps`, converts `TypeError`, `ValueError`, `OverflowError`, and `RecursionError` to `ValueError`, and returns `bounded(result)`.
- **Validation:** applies the same option and shadowing checks and recursively validates the argument expression.
- **`_boolean_keyword_replacements`:** for an `ast.Call`, yields one replacement for each keyword whose value is a boolean literal, flipping `True` and `False`. Non-boolean keyword values, positional arguments, and `**` keywords are not changed.
- Both `_expression_candidates` and `_minimal_body_expression_candidates` apply these replacements through `_replace_at` and keep fresh-candidate deduplication.

## Focused tests and mutations

Focused tests on the disposable copy:

```text
Ran 3 tests in 0.571s
OK
```

Focused mutants applied one at a time to the disposable copy with hash restoration after each run: **20 / 20 killed** with `rc=1` unittest failures or errors, no syntax errors, and **20 / 20 restored** to their original SHA-256 values. The resulting disposable copy had clean git status.

Mutant coverage included evaluator and validator JSON branches, JSON shadowing, output bound, `sort_keys` type check, separator element type, indent bound, duplicate and unknown keywords, serialization exception conversion, receiver attribute allowlist, boolean keyword helper (ignore `False`, keep value, disabled), both candidate generators, and the three batch 17 loader mutations (empty, dropped last case, removed `expected_edit`).

Probe mutants on the disposable copy:

- Baseline: `fixed=6 abstain=0 fail=0`.
- Evaluator JSON branch disabled: `fixed=5 abstain=1 fail=0; J01=abstain` — killed.
- Validator JSON branch disabled: `fixed=5 abstain=1 fail=0; J01=abstain` — killed.
- Boolean keyword helper disabled: `fixed=5 abstain=1 fail=0; J01=abstain` — killed.

Result: **3 / 3 probe mutants killed**. Total sampled mutants: **23 / 23 killed**.

## Full gate

Command from the exact target checkout's `naroth-cli/`:

```bash
GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory GIT_CONFIG_VALUE_0='*' \
PYTHONDONTWRITEBYTECODE=1 python3 -B regression_gate.py
```

Full output:

```text
NAROTH CLI REGRESSION GATE
commit: 46f30a9d47a22db900ba90124d03f2f49b8d5f8f
PASS full-cli-tests: 227 tests
PASS self-test: NAROTH SELF-TEST PASSED
PASS audit-55: pass=0 fixed=55 error=0
PASS real-probe-36: fixed=36 abstain=0 fail=0
PASS generalization-probe-30: fixed=13 abstain=17 fail=0
PASS body-grammar-probe-3: fixed=3 abstain=0 fail=0
PASS conditional-body-probe-3: fixed=3 abstain=0 fail=0
PASS elif-chain-probe-3: fixed=3 abstain=0 fail=0
PASS condition-boundary-probe-6: fixed=3 abstain=3 fail=0
PASS for-loop-probe-4: fixed=3 abstain=1 fail=0
PASS single-if-guard-probe-4: fixed=3 abstain=1 fail=0
PASS while-loop-probe-4: fixed=3 abstain=1 fail=0
PASS equality-neighbor-probe-5: fixed=5 abstain=0 fail=0
PASS real-function-probe-4: fixed=4 abstain=0 fail=0
PASS real-function-families-probe-11: fixed=7 abstain=4 fail=0
PASS real-function-families-batch12-probe-8: fixed=8 abstain=0 fail=0
PASS real-function-families-batch13-probe-6: fixed=1 abstain=5 fail=0
PASS real-function-families-batch14-probe-5: fixed=5 abstain=0 fail=0
PASS real-function-families-batch15-probe-6: fixed=6 abstain=0 fail=0
PASS real-function-families-batch16-probe-6: fixed=6 abstain=0 fail=0
PASS real-function-families-batch17-probe-6: fixed=6 abstain=0 fail=0
PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True
PASS real-repo-unchanged: HEAD 46f30a9d47a22db900ba90124d03f2f49b8d5f8f, status and diff unchanged
OVERALL: PASS
exit code: 0
```

Gate process exit code: `0`. The target checkout was clean after the gate and after the holdout run.

## Unverified / limits

- The full CLI suite was run once as part of the gate, as requested; the report's second consecutive 227-test run was not repeated.
- Mutants outside the 23 batch 17 mutants were not rerun; the 23 sampled batch 17 mutants all killed.
- Torch/numpy behavior was not tested because those dependencies are not installed in this environment.
- The report's timing figures (201.738 s and 200.530 s) and the full gate's internal timing were not measured in this audit.
- No merge, deployment, or target-branch edit was done.
