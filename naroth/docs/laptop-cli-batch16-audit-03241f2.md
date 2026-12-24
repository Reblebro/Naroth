# CLI batch 16 full audit — `03241f2`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. No target branch was edited, merged, or pushed. Target work was done in a fresh detached worktree at the exact commit.

## Verdict

| Branch | Exact commit | Parent | Diff scope | Verdict |
| --- | --- | --- | --- | --- |
| `work/laptop-coding-cli` | `03241f2b45d5078a89e3e7982a45141d24674b85` | `a4cef08862432cb4db12e860e203c7509903fa31` | 5 files, +576/-4 | PASS |
| `work/selfdev-champ` | No new commit | Tip `67d27f69f25320c0ceb0d8d09e34d957594960fa` | — | No new commit after `67d27f6` to audit |
| `work/suite-doctor` | No new commit | Tip `cb896a363ed9ffb149fe9ffcc83596aa7df70e9c` | — | No new commit after `cb896a36` to audit |

Worker 9 and Worker 6 were each fetched again during this job. The boolean-operator Worker 9 commit and Worker 6 round 22 were not pushed. No new Worker work was audited.

## CLI diff scope — `03241f2b45d5078a89e3e7982a45141d24674b85`

Subject: `Add batch 16 fresh real-function probe across six families`.

Per-file changes from parent `a4cef08…`:

- `collaboration/laptop-coding-cli-real-function-families.md`: +193/-0
- `naroth-cli/regression_gate.py`: +51/-0
- `naroth/code_gate69.py`: +28/-2
- `naroth/naroth_cli/native_planner.py`: +28/-2
- `naroth/tests/test_naroth_cli.py`: +276/-0
- Total: 5 files, +576/-4.

The hidden 46-case holdout was already recorded at `14a72d3` and was not rerun. No new information would come from a rerun.

## Six fixed real targets checked against the diff

All six targets are tracked real Naroth functions. Each probe patch applies cleanly to the exact commit (`git apply --check` exit 0). Each old patch line is unique in the target file at this commit. Each target function exists at the stated path. The batch 16 manifest test also checks that these six target paths are disjoint from earlier family probe loaders.

| ID | Family | Target | Original correct shape in real source | Expected repair edit |
| --- | --- | --- | --- | --- |
| G01 | mapping-get-guard | `naroth/language_runtime88.py:gate` | `correct_answers >= v` with `report.get("research_gate")` and generator over `minimum.items()` | Canonical return expression with `.get('research_gate')` and `correct_answers >= v` |
| S01 | starred-list-unpack | `naroth/naroth_cli/runner.py:root_command` | `return [sudo, "--", *argv]` after a docstring | `+    return [sudo, '--', *argv]` |
| A01 | argument-order | `naroth/pair_demo30.py:source` | `'ab'[:n]` and `body.splitlines()` | Canonical spaced return with `'ab'[:n]` and `body.splitlines()` |
| M01 | missing-import | `naroth/self_develop96.py:digest` | import line includes `hashlib`; function calls `hashlib.sha256` | `+import hashlib` |
| E01 | exception-type | `naroth/topics.py:name_id` | `if not row:raise ValueError(f'Unknown topic: {name}')` | Restore `ValueError` line |
| E02 | exception-type | `naroth/workflow.py:get` | `if not row:raise ValueError(f'Unknown workflow {wid}')` | Restore `ValueError` line |

The probe's exact literal `expected_edit` strings and `forbidden_edit` strings match the documentation. In the full gate, `real-function-families-batch16-probe-6` returned `fixed=6 abstain=0 fail=0`. Earlier probes stayed unchanged, including `real-function-families-batch15-probe-6: fixed=6 abstain=0 fail=0`.

## Production rule review

### Bounded mapping `.get`

`naroth/code_gate69.py` adds `.get` to the bounded expression validator and evaluator:

- The validator accepts `.get` with one or two positional arguments and no keywords. Keyword calls and other arities are refused.
- Evaluation requires a `dict` or `_BoundedCounter` receiver. Other receivers are refused.
- Keys must be `str`, `int`, `bool`, or `None`. Other keys are refused.
- A present key returns the bounded stored value. A missing key returns the bounded default when present, or `None` when omitted.
- The default passes through `bounded()`, so an oversized default is refused. Existing text, sequence, and integer bounds still apply.

### Bounded `ast.Starred` displays

`naroth/code_gate69.py` adds bounded starred elements in list, tuple, and set displays:

- Evaluation accepts starred values of type `list`, `tuple`, `set`, `frozenset`, `str`, or `_BoundedDeque`. Other values and mappings are refused.
- Expanded values are checked against `MAX_SEQ` before and after the loop, and the final display passes through `bounded()`. The tests accept 128 elements and refuse 129.
- Validation permits `Starred` only with `Load` context inside list, tuple, or set displays, and recursively validates its value. Starred call arguments and `Store` context are refused.

### Planner starred candidates and docstring simple returns

`naroth/naroth_cli/native_planner.py` adds `_starred_display_replacements(node)`:

- For list and tuple displays it adds `*` to `Name` and `Subscript` elements and removes `*` from `Starred` elements.
- Both `_expression_candidates` and `_minimal_body_expression_candidates` integrate this shared helper through `_replace_at` and existing candidate deduplication.
- `_simple_return` skips one leading string-literal docstring statement before checking for one `return`. Two body statements after the docstring still reject. The change does not add a new multi-statement shape.
- The changes are general expression and shape rules; no target file or function is special-cased.

## Checks run at the exact commit

- Focused batch 16 tests from `naroth/` with `PYTHONPATH=.:naroth_cli`:
  - `test_native_planner_batch16_mapping_get_and_docstring_simple_return`
  - `test_native_planner_batch16_starred_display_and_bounds`
  - `test_real_function_families_batch16_probe_manifest`
  - Result: 3/3 passed in 1.089 s (`exit 0`).
- Full gate from `naroth-cli/` with `PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 python3 -B regression_gate.py`: exit 0, `OVERALL: PASS`.
  - `commit: 03241f2b45d5078a89e3e7982a45141d24674b85`
  - `PASS full-cli-tests: 224 tests`
  - `PASS self-test: NAROTH SELF-TEST PASSED`
  - `PASS audit-55: pass=0 fixed=55 error=0`
  - `PASS real-probe-36: fixed=36 abstain=0 fail=0`
  - `PASS generalization-probe-30: fixed=13 abstain=17 fail=0`
  - `PASS body-grammar-probe-3: fixed=3 abstain=0 fail=0`
  - `PASS conditional-body-probe-3: fixed=3 abstain=0 fail=0`
  - `PASS elif-chain-probe-3: fixed=3 abstain=0 fail=0`
  - `PASS condition-boundary-probe-6: fixed=3 abstain=3 fail=0`
  - `PASS for-loop-probe-4: fixed=3 abstain=1 fail=0`
  - `PASS single-if-guard-probe-4: fixed=3 abstain=1 fail=0`
  - `PASS while-loop-probe-4: fixed=3 abstain=1 fail=0`
  - `PASS equality-neighbor-probe-5: fixed=5 abstain=0 fail=0`
  - `PASS real-function-probe-4: fixed=4 abstain=0 fail=0`
  - `PASS real-function-families-probe-11: fixed=7 abstain=4 fail=0`
  - `PASS real-function-families-batch12-probe-8: fixed=8 abstain=0 fail=0`
  - `PASS real-function-families-batch13-probe-6: fixed=1 abstain=5 fail=0`
  - `PASS real-function-families-batch14-probe-5: fixed=5 abstain=0 fail=0`
  - `PASS real-function-families-batch15-probe-6: fixed=6 abstain=0 fail=0`
  - `PASS real-function-families-batch16-probe-6: fixed=6 abstain=0 fail=0`
  - `PASS plain-ansi: plain_rc=0 plain_clean=True color_rc=0 color_ansi=True help_clean=True chat_clean=True`
  - `PASS real-repo-unchanged: HEAD 03241f2b45d5078a89e3e7982a45141d24674b85, status and diff unchanged`
  - `OVERALL: PASS`, `exit code: 0`.
- Checkout check after the gate: `git status --porcelain=v1 --untracked-files=all` was empty, and HEAD was exactly `03241f2b45d5078a89e3e7982a45141d24674b85`.

## Focused mutants

All 22 documented focused mutants were applied one at a time to a disposable copy of the exact commit, checked with the three focused batch 16 tests, then restored. Every restored file matched its before hash, and the copy's git status was clean after the runs.

Result: **22/22 killed** with `rc=1`.

| Mutant | Killed by |
| --- | --- |
| Missing `.get` returns `0` instead of `None` | Mapping focused test |
| `.get` ignores its default | Mapping focused test |
| `.get` returns an unbounded default | Mapping focused test |
| `.get` receiver check disabled | Mapping focused test |
| `.get` invalid-key check disabled | Mapping focused test |
| `.get` validator accepts wide arity | Mapping focused test |
| `.get` validator branch removed | Mapping focused test |
| Starred evaluator iterable-type check disabled | Starred focused test |
| Starred evaluator bound clears instead of raising | Starred focused test |
| Starred validator context check disabled | Starred focused test |
| Starred validator value check disabled | Starred focused test |
| Starred evaluator rejects string iterables | Starred focused test |
| Starred evaluator accepts dict iterables | Starred focused test |
| Starred helper add-star branch disabled | Starred focused test |
| Starred helper remove-star branch disabled | Starred focused test |
| Starred helper tuple support disabled | Starred focused test |
| Starred integration in minimal-body candidates disabled | Starred focused test |
| Starred integration in expression candidates disabled | Starred focused test |
| `_simple_return` docstring stripping disabled | Both focused planner tests |
| Batch 16 loader returns `{}` | Manifest test |
| Batch 16 loader drops the last case | Manifest test |
| Batch 16 loader removes `expected_edit` from every case | Manifest test |

Three production mutants were run against the full batch 16 probe through the commit's own `_check_probe` on disposable copies. All three were killed and restored:

- `.get` validator branch removed: `fixed=5 abstain=1 fail=0; G01=abstain`.
- Helper add-star branch disabled: `fixed=5 abstain=1 fail=0; S01=abstain`.
- `_simple_return` docstring stripping disabled: `fixed=5 abstain=1 fail=0; S01=abstain`.

## Unverified / limits

- The commit document records two consecutive full 224-test CLI runs. This audit ran the full CLI test suite once within the full gate, plus the three focused tests.
- Probe mutants were run with `_check_probe` on a disposable copy, not by rerunning the complete gate for each mutant. The full gate was run once on the exact commit.
- The 46-case hidden holdout was not rerun; its recorded results at `14a72d3` remain the current holdout results.
- Torch/numpy-dependent modules and earlier audited commits were not rerun.
- Worker 9 and Worker 6 had no new commits, so no new Worker audit was done.
