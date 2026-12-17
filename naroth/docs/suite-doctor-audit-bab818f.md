# Suite Doctor round-7 test audit at `bab818f`

- Branch audited: `work/suite-doctor` (read-only detached checkout)
- Exact commit tested: `bab818f6125b8de0f96a601b6f96cde5ee06d6a7`
- Remote tip confirmed by `cloud_git fetch branch work/suite-doctor`: `FETCH_HEAD` and the detached checkout matched `bab818f6125b8de0f96a601b6f96cde5ee06d6a7`. A final re-fetch after testing still returned the same hash.
- Diff audited: `cbcf3872ebf8e367729a473f6c57bbeb698a0490..bab818f6125b8de0f96a601b6f96cde5ee06d6a7`. Four commits:
  - `5e3e13e3ede5232709cae551fb709421e7fa63a7` — `Test non-unique replacement rejection` (`test_seth_code91.py`, +6/-4)
  - `18e0de05761de0c64e1ebd960619b466dd027cb5` — `Isolate local guard tests with real fixtures` (`test_local_gaps_round5.py`, +31/-7)
  - `ae94e483302e4df1512f95fa3846a9d751e84826` — `Remove unreachable guard branches` (`calculation_review.py` -2, `native_repair95.py` +13/-21, `repair.py` -2)
  - `bab818f6125b8de0f96a601b6f96cde5ee06d6a7` — `Add real client and fixture tests for blocked paths` (`test_backlog_round7.py`, new 641 lines, 10 tests)
- Total diff: 6 files, +691/-32. No other production file changed. The `work/suite-doctor` branch was not modified. Probes used temporary toy repositories and temporary copies outside the checkout. The disposable checkouts and temporary files were removed after the audit.

## Test and coverage results

- Focused new tests (`test_backlog_round7`): **Ran 10 tests in 4.489s**, `OK`.
- Focused changed tests (`test_local_gaps_round5 test_seth_code91`): **Ran 34 tests in 0.549s**, `OK`.
- Full suite from `naroth` (`PYTHONPATH=. python3 -B run_full_suite.py`): **Ran 1368 tests in 587.609s**, `OK`. Summary: `total=1368 passed=1368 failed=0 errors=0 skipped=0 time=588.09s`. This is +10 tests over `cbcf387` (1358 tests). The 1368-passing claim is accurate.
- Full-suite coverage with temporary `coverage 7.18.0` outside the repository and a `/tmp` data file: coverage run passed **1368 tests in 1213.668s**, `OK`.
  - Unfiltered report including test files: `TOTAL 25723 statements, 616 missed, 97.605%`.
  - Non-test source files with `--omit='test_*.py' --precision=3`: `TOTAL 13451 statements, 510 missed, 96.208%`. Exact value is `12941/13451 = 96.2085%`. The coverage claim is accurate.
  - Comparison baseline `cbcf387` rerun in this audit: 1358 tests; unfiltered `25246 statements, 824 missed, 96.736%`; non-test `13461 statements, 720 missed, 94.651%` (matches the prior `cbcf387` audit). New coverage reduces missed non-test lines from 720 to 510.
- Focused `test_backlog_round7` coverage alone (10 tests): `Ran 10 tests in 9.335s`, `OK`; non-test relevant modules `TOTAL 1628 statements, 833 missed, 48.833%`.

## 5 weak-test fixes from `599f7e4` are now effective

Each exact broken variant from the `599f7e4` audit now fails its strengthened test. Mutants were loaded from a temporary copy before the checkout with `PYTHONPATH=<mutant-dir>:<checkout>/naroth`, run from `/tmp`, with `python3 -B -m unittest <test-id> -q`.

| Prior weak test | Exact mutation | Observed at `bab818f` |
|---|---|---|
| `test_seth_code91.CodeAgentTests.test_replace_requires_unique_existing_text` | `seth_code91.py:225`: `s.count(old)!=1` -> `s.count(old)==0` | `FAILED (failures=2)` — killed. The new `old="a"` subcase catches non-unique acceptance. |
| `test_local_gaps_round5.CollaborationMailboxLocalTests.test_main_rejects_bad_destination_and_preserves_receipt` | `collaboration_mailbox.py:185`: `if not dest.is_dir():` -> `if False:` | `FAILED (failures=1)` — killed. The valid inbox and `respond.assert_not_called()` isolate the destination guard. |
| `test_local_gaps_round5.ActivityMonitorEvidenceTests.test_snapshot_describe_and_collect_real_report_edges` | `activity_monitor.py:31`: `if len(raw) > MAX_BYTES:` -> `if False:` | `FAILED (failures=1)` — killed. The oversized fixture is now valid JSON. |
| `test_local_gaps_round5.LocalHelperGuardTests.test_native_growth_bounds_and_supervisor_budget_and_auth` | `selfdev_supervisor97.py:73`: `authorized()` forced to `return False` | `FAILED (failures=1)` — killed. Positive and pause cases now isolate `authorized()`. |
| `test_local_gaps_round5.LocalHelperGuardTests.test_self_evolve_type_suffix_mutations_recompile` | Duplicate the first `self_evolve97.mutations` revised source under both expected names (with `project_logs.py` copied alongside) | `FAILED (failures=1)` — killed. The exact variant patterns and inequality are now checked. |

## 4 weak tests from `cbcf387` are still present at `bab818f`

`test_local_gaps_round6.py` is unchanged by this diff. The four weak tests remain at their prior lines and their exact mutations still pass:

| Test (file:lines) | Mutation | Expected | Observed at `bab818f` |
|---|---|---|---|
| `test_local_gaps_round6.py:639-643` `test_fast_decode_sampled_generation` | `fast_decode.py:44`: `return decode(new)` -> `return ''`; also `return 'WRONG'` | Test fails when generated content is empty or wrong | Both: `Ran 1 test`, `OK` (rc=0). Still type-only (`assertIsInstance(text, str)`). |
| `test_local_gaps_round6.py:352-364` `test_channel_and_asset_schema_guards` | `release_updater.py:57`: digest guard -> `if False:`; `:39`: draft/prerelease check -> `False`; `:59`: `return dict(a, tag=tag)` -> `return None` | Test fails when digest, draft/prerelease, or valid-asset return breaks | All three: `Ran 1 test`, `OK` (rc=0). Still no fixture reaches digest, draft/prerelease, or a valid asset. |
| `test_local_gaps_round6.py:562-571` `test_composition_guards` | `composition63.py:22`: `len(prompt) > 1024` -> `False` | `x * 1025` subcase fails when the size limit is removed | `Ran 1 test`, `OK` (rc=0). The oversized string fails header validation first. |
| `test_local_gaps_round6.py:448-478` `test_poll_announcement_archive_and_error_branches` | `release_updater.py:180-181`: envelope guard -> `if False:` | `bad_envelope` subcase fails when the explicit envelope guard is removed | `Ran 1 test`, `OK` (rc=0). Empty base64 content still fails later JSON parsing. |

Worker 6 is fixing these four on top of this commit; this audit remains pinned to exact `bab818f6125b8de0f96a601b6f96cde5ee06d6a7`.

## `ae94e48` dead-guard removal

The diff removes five guard sites, although the commit message says "four dead guards":

- `calculation_review.py:80-81` at parent `18e0de0`: `if len(defined) > 16: raise Unsupported('Too many parameters and locals')`. Truly unreachable: `behavior.parse_function` caps parameters at 16, and `block()` checks `len(locals_seen | names) > MAX_LOCALS` before any later `expression()` call.
- `native_repair95.py:88` at parent: `raise ValueError("missing return")` in `Program.run.call`. Truly unreachable: `Program.__init__` requires `f.body[-1]` to be a `Return`, and `compile()` always appends `(None, ...)` as the last body entry.
- `native_repair95.py:107` at parent: `raise ValueError("unknown expression")` in `ev`. Truly unreachable: `compile()` emits only `const`/`var`/`if`/`call`/`cmp`/`bin`; `cmp` returns before the removed `bin` branch.
- `native_repair95.py:137` at parent: `raise ValueError("lowering")` in `lower_verify.sub`. Truly unreachable: `Program.compile` admits only `Constant`/`Name`/`BinOp`/`Compare`/`IfExp`/`Call`, all handled before the removed branch.
- `repair.py:92` at parent: `if before['status'] == 'unsupported': raise ValueError('Unsupported baseline')`. Truly unreachable in normal flow: `propose()` calls `behavior.parse_function` and `synthesis.check_inputs` first. Probes: attribute source -> `Unsupported: Unsupported expression node: Attribute`; arity mismatch -> `ValueError: Example function or arity mismatch`. The guarded line was never reached.

Kept guards are reachable:

- `calculation_review.parse`: `Unreachable statement` (probe `return a; return a`) and `Local limit` (16 parameters plus one local) both raise `Unsupported`.
- `native_repair95.Program`: `unsupported expression` (BoolOp), `expression depth` (13 nested additions), `site bound` (balanced tree over 24 sites), `integer operands` (`(a < b) + 1`), and `integer bound` (`a * b` with `1001 * 1000`) all raise.
- `repair.propose` independent-fit guard remains the defensive fault-injection guard described in the prior audit; normal local synthesis rejects non-fitting candidates before it. No production guard was removed that is reachable in normal flow.

## `bab818f` new test file judgment

Judgment: **10 real tests; 8 sound, 2 have weak spots**.

All 10 tests call real production functions and assert concrete behavior, not just types. Fixture checks:

- **Fake `gh`**: `GH_SCRIPT` is an executable `gh` on `PATH`; real `collaboration_mailbox.fetch()` runs it through `subprocess.run`, validates the base64 envelope and size limit, and real `collaboration_mailbox.main()` publishes the receipt and heartbeat.
- **Fake urllib**: only `urllib.request.build_opener` is patched; real `seth_code91.Ollama.__call__` builds the JSON request, sets timeout/options, parses streamed JSON lines, enforces error/size/timeout/incomplete guards, and inspects the `NoRedirect` handler.
- **Fake tkinter**: fake `tkinter`/`ttk` modules are injected into `sys.modules`; real `activity_monitor.window()` creates widgets, binds `<<ComboboxSelected>>`, refreshes from real SQLite history, handles unavailable history, and real `activity_monitor.main()` dispatches `window(db)`.
- **Fake docker**: `DOCKER_SCRIPT` is an executable `docker` on `PATH`; real `self_develop96.image_id()`, `sandbox()`, `evaluate()`, `self_evolve97.run_probe()`, `observe()`, and `all_results()` run it and validate the real command arguments, bind mounts, receipt, timeout, missing-Docker, and retry branches.
- **In-process fake Ollama**: fake `Ollama` classes patch only the model boundary; real `self_develop96.worker()`, `self_evolve97.worker()`, `seth_code91.main()`, and `seth_code91.run_agent()` execute the finish path and write real patches/reports. The tests do not claim model-driven edits or real Ollama inference.

Mutation check on `test_backlog_round7`: 43 mutations were run from temporary full-copy mutants (to preserve module-relative `ROOT` resources). **40 killed, 3 survived.**

- `t1` Ollama request: URL, redirect handler, and temperature mutations killed (3/3).
- `t2` Ollama error guards: error event, non-string content, incomplete stream, size limit, timeout mutations killed (5/5).
- `t3` mailbox fetch: envelope, response-size, base64 validation, `gh` argument mutations killed (4/4).
- `t4` mailbox main: heartbeat publish and stdout mutations killed (2/2).
- `t5` activity window: title, geometry, selection callback, unavailable label, `main()` window dispatch mutations killed (5/5).
- `t6` docker sandbox: image validation, network flag, read-only flag, receipt validation, timeout status, evaluate-suite set mutations killed (6/6).
- `t7` develop/evolve workers: patch write, report status, return code, evolve patch, evolve report mutations killed (5/5).
- `t8` evolve probe/observe: deadline, hidden partition, and infrastructure retry mutations killed (3/3); **weak spot survives** below.
- `t9` import/CLI/supervisor: import main, review main, transfer main, supervisor phase mutations killed (4/4); **two weak spots survive** below.
- `t10` Seth Code main: patch write, model field, return code mutations killed (3/3).

The claim "6 of 6 mutations killed" cannot be independently matched because the six exact mutations are not recorded in the branch. The broader 43-mutation run above found three survivors.

## Confirmed defects at `bab818f`

### 1. `verification` failure path of `verify_observations` is not tested

- File/lines: `naroth/test_backlog_round7.py:500-543` (`test_evolve_run_probe_observe_and_all_results_with_docker_fixture`); guarded code at `naroth/self_evolve97.py:52`.
- Repro/mutation: replace `r.update(status="failed" if failures else "passed",checked_cases=len(rows),failed_cases=len(failures),` with `r.update(status="passed",checked_cases=len(rows),failed_cases=0,`. Run `python3 -B -m unittest test_backlog_round7.DockerFixtureTests.test_evolve_run_probe_observe_and_all_results_with_docker_fixture -q`.
- Expected: the test fails when wrong observed values are accepted as passed.
- Observed: `Ran 1 test`, `OK` (rc=0). The test supplies only a matching `FAKE_OBSERVED` mapping and checks `failed_cases == 0`; no wrong observed value is tested.

### 2. `full_tests` rejection guards are not tested; CLI main tests patch the real integration work

- File/lines: `naroth/test_backlog_round7.py:545-606` (`test_import_full_tests_cli_mains_and_supervisor_run`); guarded code at `naroth/selfdev_import97.py:89` and `:93`.
- Repro/mutation A: replace `REQ(result["status"]=="passed","imported regression failed: "+result["output"][-4000:])` with `pass`. Run the test.
- Repro/mutation B: replace `REQ(set(counts)==set(required) and all(type(counts[k]) is int and counts[k]>=n for k,n in required.items()),"incomplete tests")` with `pass`. Run the test.
- Expected: the test fails when failed regression status or incomplete test counts are accepted.
- Observed: both mutants: `Ran 1 test`, `OK` (rc=0). The test exercises only the positive `full_tests` path with correct counts. The three CLI main tests patch `integrate`, `build`, and `transfer`, so they verify argument wiring only, not those functions' bodies.

### 3. The four `cbcf387` weak tests are still present

- Files/lines: `naroth/test_local_gaps_round6.py:352-364`, `:448-478`, `:562-571`, `:639-643`.
- Repro/mutations: the four exact broken variants listed in the `cbcf387` audit table above still pass (`Ran 1 test`, `OK`) at `bab818f`.
- Expected: each test should fail on its named guard or behavior mutation.
- Observed: all remain weak; this commit did not modify `test_local_gaps_round6.py`. They are confirmed defects at `bab818f` and are being fixed by Worker 6 on top of this commit.

## Zero-line public functions and blocked paths

At `cbcf387`, 21 public callables (including `seth_code91.Ollama.__call__`) had zero executed body lines in the full suite. At `bab818f`, 9 remain. 12 callables became covered: 11 normal public functions plus `seth_code91.Ollama.__call__`. The claim of 11 zero-line public functions is accurate for normal public functions; `Ollama.__call__` is an additional zero-line callable covered by the new tests.

The 11 normal public functions now covered:

`activity_monitor.window`, `collaboration_mailbox.fetch`, `self_develop96.evaluate`, `self_develop96.worker`, `self_evolve97.observe`, `self_evolve97.run_probe`, `self_evolve97.worker`, `selfdev_import97.full_tests`, `selfdev_import97.main`, `selfdev_review97.main`, `selfdev_transfer97.main`.

The 9 remaining zero-line public functions are exactly the blocked list:

- `cognition_proposals97.py:49` `assess` and `:62` `main` — require real native checkpoints and `native.load` inference plus real Docker observation.
- `praxis_repair100.py:31` `assess` and `:44` `main` — require real native checkpoints and `native.load` inference plus real Docker observation.
- `self_develop96.py:199` `cycle` — requires real Docker/Ollama or a full external cycle.
- `self_evolve97.py:302` `cycle` — requires real Docker/Ollama or a full external cycle.
- `selfdev_import97.py:95` `integrate` — requires real Docker/native checkpoint artifacts.
- `selfdev_review97.py:21` `build` — requires real Docker/native checkpoint artifacts.
- `selfdev_transfer97.py:25` `transfer` — requires real Docker/native checkpoint artifacts.

No report file claiming those paths are verified exists on the branch. The commit message for `bab818f` explicitly says "fake docker sandbox and probes" and "local fixtures"; test names say `_with_docker_fixture`, `_with_fake_ollama`, and `_with_fake_model`. The tests do not claim real Docker, real Ollama, or real native checkpoint verification.

## Audit artifact changes

- Added this audit note. No repository test or production file was changed.
