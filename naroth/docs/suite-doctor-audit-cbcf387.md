# Suite Doctor round-6 test audit at `cbcf387`

- Branch audited: `work/suite-doctor` (read-only detached checkout)
- Exact commit tested: `cbcf3872ebf8e367729a473f6c57bbeb698a0490`
- At audit start, `cloud_git fetch branch work/suite-doctor` returned `cbcf3872ebf8e367729a473f6c57bbeb698a0490`; `FETCH_HEAD` and the detached checkout matched the exact hash above. A final re-fetch after testing showed that `origin/work/suite-doctor` had advanced to `18e0de05761de0c64e1ebd960619b466dd027cb5` via `5e3e13e` and `18e0de0` (Worker 6's fixes on top of `cbcf387`, ancestor check passed). This audit, all test runs, and all coverage results remain pinned to `cbcf387`.
- Diff from `599f7e4b13c3cb0fa2d364a07b1c66bd5542c1cd`: two commits, `00ff16d146f9c8d8993f9e87108ac6d9980add69` and `cbcf3872ebf8e367729a473f6c57bbeb698a0490`.
  - `00ff16d` adds `naroth/test_local_gaps_round6.py` (680 lines, 37 tests).
  - `cbcf387` changes four test files (+81/-2): `test_approve_language88.py` (+1), `test_repair21.py` (+3), `test_self_handoff26.py` (+1), `test_selfdev_supervisor97.py` (+5).
- Total new tests: 37 + 1 + 3 + 1 + 5 = **47**. No production source changed. The 47-test claim is accurate.

## Test and coverage results

- Focused five changed/new test files (`test_local_gaps_round6`, `test_approve_language88`, `test_repair21`, `test_self_handoff26`, `test_selfdev_supervisor97`): **Ran 91 tests in 19.339s**, `OK`.
- Exact 47 new tests only: **Ran 47 tests in 24.992s**, `OK`.
- Full suite from `naroth` (`PYTHONPATH=. python3 -B run_full_suite.py`): **Ran 1358 tests in 538.188s**, `OK`. Summary: `total=1358 passed=1358 failed=0 errors=0 skipped=0 time=538.72s`. This is +47 tests over the prior `599f7e4` audit (1311 tests).
- Full-suite coverage with temporary `coverage 7.18.0` outside the repository and a `/tmp` data file: coverage run passed **1358 tests in 789.634s**, `OK`. Unfiltered report including test files: `TOTAL 25246 statements, 824 missed, 96.736%`. Non-test source files with `--omit='test_*.py' --precision=3`: `TOTAL 13461 statements, 720 missed, 94.651%`. Against the `599f7e4` audit baseline (95.911% including tests / 93.277% non-test), the new tests raise full-suite coverage by about 0.825 and 1.374 percentage points and reduce missed non-test lines from 905 to 720.
- Focused five-file coverage run (91 tests, not the full suite): including test files `TOTAL 25246 statements, 21321 missed, 15.547%`; omitting tests with `--omit='test_*.py' --precision=3`: `TOTAL 13461 statements, 10436 missed, 22.472%`.

## Sound and weak new tests

Judgment: **43 sound, 4 weak** (out of 47 new tests).

## Confirmed weak tests

Each mutation ran against a temporary copy loaded before the checkout with `PYTHONPATH=<mutant-dir>:<checkout>/naroth`, from `/tmp`, with `python3 -B -m unittest <test-id> -q`. The target checkout was not edited.

| Test (file:lines) | Mutation / repro | Expected | Observed |
|---|---|---|---|
| `naroth/test_local_gaps_round6.py:639-643` `test_fast_decode_sampled_generation` | In `naroth/fast_decode.py:44`, change `return decode(new)` to `return ''`; repeat with `return 'WRONG'`. Run `test_local_gaps_round6.SmallLocalGuardTests.test_fast_decode_sampled_generation`. | The test should fail when `generate` returns an empty or wrong string. | Both mutants: `Ran 1 test`, `OK` (rc=0). The test only asserts `assertIsInstance(text, str)`; it never checks the generated content. |
| `naroth/test_local_gaps_round6.py:352-364` `test_channel_and_asset_schema_guards` | In `naroth/release_updater.py:57-58`, disable the digest guard (`if type(a.get('digest')) ...` -> `if False:`). Also disable the draft/prerelease check at line 39 (`or ...` -> `False`), and change `return dict(a, tag=tag)` at line 59 to `return None`. Run `test_local_gaps_round6.ReleaseLocalGuardTests.test_channel_and_asset_schema_guards`. | The test should fail when digest validation, draft/prerelease validation, or returning a valid asset is broken. | All three mutants: `Ran 1 test`, `OK` (rc=0). The only asset fixtures are beta/no-assets paths (already rejected by version/empty matches) and invalid `id`/`size` values; none reaches digest, draft/prerelease, or a valid asset. Existing release tests cover some positive/draft/digest cases, but this new test does not isolate the guard behavior it names. |
| `naroth/test_local_gaps_round6.py:562-571` `test_composition_guards` | In `naroth/composition63.py:22`, replace `len(prompt) > 1024` with `False` (disable size limit only). Run `test_local_gaps_round6.SmallLocalGuardTests.test_composition_guards`. | The `x * 1025` subcase at line 565 should fail when the 1024-character limit is removed. | `Ran 1 test`, `OK` (rc=0). The oversized string fails `HEADER.fullmatch` for lack of a valid header, so the size-guard mutation is masked. Other subcases are strong: disabling type, trailing-text, or depth guards fails the test. |
| `naroth/test_local_gaps_round6.py:448-478` `test_poll_announcement_archive_and_error_branches` | In `naroth/release_updater.py:180-181`, disable the envelope guard (`if envelope.get('encoding') != 'base64' or envelope.get('type') != 'file':` -> `if False:`). Run `test_local_gaps_round6.ReleaseLocalGuardTests.test_poll_announcement_archive_and_error_branches`. | The `bad_envelope` subcase at lines 449-452 should fail when the explicit envelope guard is removed. | `Ran 1 test`, `OK` (rc=0). `bad_envelope` has `content: ''`; without the guard, base64 decode yields empty bytes and `json.loads('')` fails later with the same `state: 'check failed'` result. Other poll subcases are strong: disabling the post-stage zip check fails the test, and the `CalledProcessError` branch checks `exit_code == 2`. |

## Representative strong mutation checks

These tests failed when their covered guard or behavior was broken (rc=1), confirming they are not hollow:

- `test_grow_rejects_context_shrink`: context-shrink guard disabled -> `FAILED (failures=1)`.
- `test_dialogue85_local_bounds`: row, context, and prompt guard mutants each -> `FAILED`.
- `test_composition_guards`: trailing-text, depth, and type guard mutants -> `FAILED`.
- `test_candidate_fails_independent_fit_check`: independent-fit guard disabled -> `FAILED`.
- `test_archive_no_candidate`: local-limit break disabled -> `FAILED`.
- `test_self_evolve_mutations_skip_invalid_regex_source`: invalid-regex catch changed to re-raise -> `FAILED`.
- `test_run_records_sandbox_unavailable`, `test_run_returns_busy_when_supervisor_lock_held`, `test_session_outcome_ignores_invalid_summary`, `test_terminate_handles_process_lookup_race`: corresponding supervisor mutants -> `FAILED`.
- `test_poll_announcement_archive_and_error_branches`: post-stage zip check disabled -> `FAILED`.
- `test_stage_source_local_guards`: cache-metadata exception re-raised and staged-archive check disabled -> `FAILED`.
- `test_main_real_candidate_gate_failure_writes_no_package`: gate success forced -> `FAILED`.

## Guard/failure-path and blocked-function honesty

No success path is claimed without a real run. The blocked/error tests are named and asserted as blocked or error paths:

- `self_develop96.main` and `self_evolve97.main` missing-Docker tests use an empty `PATH` and assert blocked/error status, waypoint, and output only; test names include `records_missing_docker`. No success path is claimed.
- `selfdev_supervisor97.run` tests cover sandbox unavailable, lock held/busy, and a redacted invalid session summary; test names/assertions stay on those blocked or error outcomes.
- `approve_language88.main` gate-failure test runs the real gate on a real checkpoint and asserts `SystemExit` with the failure message, no output directory, and an `APPROVAL ` line. It does not claim package creation.
- Release tests mock subprocess/network boundaries (`gh`, HTTP transfer, Git staging) and assert local validation, error, size/digest callback, or archive checks. The missing-`gh` module-entrypoint test checks the error path. The workshop adapter success test uses a real bash script and reply file, so its success path is a real local run.

## Dead-guard findings

- `naroth/native_repair95.py`: `Program.run` has two dead fallthrough guards: `raise ValueError("missing return")` (line 88) cannot run because every compiled body ends with a `Return` key (`None`), and `raise ValueError("unknown expression")` (line 107) cannot run because `compile()` emits only `const`/`var`/`if`/`call`/`cmp`/`bin` nodes and all `bin` ops 0-4 return before line 107. Claim accurate.
- `naroth/calculation_review.py`: the `if len(defined) > 16` guard in `expression()` (lines 80-81, `Too many parameters and locals`) is dead. `behavior.parse_function` caps parameters at 16, and `block()` enforces `Local limit` before any further `expression()` call (`locals_seen | names > 16`). Probes: 17 parameters -> `Unsupported: Function signature outside supported subset`; 16 parameters plus one local -> `Unsupported: Local limit`. The `Unreachable statement` guard is reachable. Claim accurate.
- `naroth/native_growth73.py`: the `context cannot shrink` guard (lines 16-17) is **not dead**. `grow(native.Seth(context=513, ...), extra_layers=1, context_factor=1)` raises `ValueError: context cannot shrink` (same at `context=1024`); disabling the guard makes `test_grow_rejects_context_shrink` fail. A claim that this guard is dead is inaccurate. The two overlap assertions in `main` (lines 116-117) are dead by construction: `cases('train'/'dev'/'test', ...)` uses disjoint mod-3 starting residues, so train/dev/test prompts never overlap. Lines 122-123 also duplicate chat filtering that is overwritten at lines 126-127 (dead setup, not a guard).
- `naroth/repair.py`: the `before['status'] == 'unsupported'` guard (lines 91-92) is dead in normal flow because `parse_function` and `synthesis.check_inputs` reject unsupported source/arity first (probes: attribute source -> `Unsupported: Unsupported expression node: Attribute`; arity mismatch -> `ValueError: Example function or arity mismatch`). The independent fit guard (lines 115-116) is unreachable in normal flow because local candidates already pass `behavior.evaluate` and `synthesis.synthesize` itself checks fit before returning (`synthesis.py:195-196`, `RuntimeError('Synthesis and independent AST evaluator disagree')`). The new `test_candidate_fails_independent_fit_check` reaches lines 115-116 only by mocking `repair.synthesis.synthesize` to return a non-fitting `a*b` candidate; it is a fault-injection test for the defensive guard, not a real synthesis success path. The dead-in-normal-flow claim is accurate with that qualification.

## Confirmed defects and disposition

Confirmed test defects are the 4 weak tests above: one type-only assertion, one schema test that misses its named guards and positive asset path, and two tests with hollow negative subcases masked by later failures. No production source changed in this diff and no new production defect was found. The `work/suite-doctor` branch was not modified; the disposable checkout was removed after the audit.
