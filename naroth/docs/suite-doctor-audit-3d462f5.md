# Suite Doctor coverage audit at `3d462f5`

- Branch audited: `work/suite-doctor` (read-only checkout)
- Commit tested: `3d462f5818e00c56c54d58591e4e2d8b8310b6f3`
- Confirmed ancestors: `39eb7ba`, `c50864b`, `378d722`, `c7f61a8`, `c36646e`, `3e43a98`, `3d462f5`
- Scope: 35 earlier target tests (`test_reachable_blocks_round3.py` 34 tests plus the new shape guard in `test_self_feedback27.py`) and 41 new round4 tests.

## Focused test results

Run from the `naroth` working directory (the existing tests use cwd-relative `trained76/` and `seed/` paths):

```bash
cd naroth
PYTHONPATH=. python3 -B -m unittest test_local_helpers_round4 -q
# Ran 3 tests in 0.012s — OK
PYTHONPATH=. python3 -B -m unittest test_local_scripts_round4 -q
# Ran 5 tests in 7.553s — OK
PYTHONPATH=. python3 -B -m unittest test_self_feedback27 -q
# Ran 13 tests in 0.351s — OK
PYTHONPATH=. python3 -B -m unittest test_local_gaps_round4 -q
# Ran 33 tests in 2.490s — OK
PYTHONPATH=. python3 -B -m unittest test_reachable_blocks_round3 -q
# Ran 34 tests in 3.107s — OK
```

`test_reachable_blocks_round3.py` fails from the repository root in `setUpClass` because line 51 resolves `Path('trained76/digit-brain.pt')` against cwd; it passes from `naroth`. No skipped tests, `skipTest`, or `expectedFailure` markers exist in the five files.

## Confirmed weak or hollow tests

### 1. Chat/code row skipping only asserts an empty list

- File/line: `naroth/test_local_gaps_round4.py:405-417` (`NativeConversationBranchTests.test_long_chat_and_code_rows_are_skipped`)
- Why: `conv.chat_rows(4) == []` and `conv.code_rows(4) == []` are the only assertions. A function that always returns `[]`, or a filter that drops every row, passes. The real functions return 1005 chat rows and 16924 code rows at `ctx=96`; no positive, boundary, or corpus-read row is checked.
- Repro: import `test_local_gaps_round4 as tm` and `native_conversation68 as conv`; set `conv.chat_rows = lambda ctx: []` and `conv.code_rows = lambda ctx: []`; run only `NativeConversationBranchTests('test_long_chat_and_code_rows_are_skipped')`. Result: 1 test, OK.

### 2. Temperature branch only checks the return type

- File/line: `naroth/test_local_gaps_round4.py:457-460` (`NativeCliBranchTests.test_generate_temperature_branch`)
- Why: the test asserts only `isinstance(text, str)`. A broken temperature branch that returns `''`, ignores `temp`, or returns any wrong string passes.
- Repro: set `native.Seth.generate_baseline = lambda self, prompt, n=100, temp=0.: ''`; run only `NativeCliBranchTests('test_generate_temperature_branch')`. Result: 1 test, OK.

### 3. `complete` CLI assertion is tautological

- File/line: `naroth/test_local_gaps_round4.py:506-511` (`NativeCliBranchTests.test_complete_remember_recall_cli`)
- Why: line 511 checks `self.assertIsInstance(out.getvalue(), str)`. `out` is an `io.StringIO`, so `getvalue()` is always `str`; no output, wrong completion, or empty output passes. The later `remember`/`recall` assertions are real.
- Repro: set `native.Seth.generate = lambda self, prompt, n=100, temp=0.: ''`; run only `NativeCliBranchTests('test_complete_remember_recall_cli')`. Result: 1 test, OK.

### 4. Resolve/suggest accept no candidate as success

- File/line: `naroth/test_local_gaps_round4.py:392-401` (`DevelopmentCliTests.test_cli_work_resolve_and_suggest_with_real_model`)
- Why: both lines 399 and 401 accept `candidate_archived` **or** `no_candidate`. A broken implementation that stopped producing candidates would still pass. In the normal run both commands returned `candidate_archived`, but the test asserts neither that status nor any candidate content.
- Repro: replace `development.resolve` and `development.suggest` with `lambda *a, **k: {'status':'no_candidate'}`; run only `DevelopmentCliTests('test_cli_work_resolve_and_suggest_with_real_model')`. Result: 1 test, OK.

### 5. `resolve-topic` only asserts the presence of a status key

- File/line: `naroth/test_local_gaps_round4.py:543-556` (`AdaptiveCliBranchTests.test_main_resolve_commands`)
- Why: line 555 only asserts `'status' in result` (plus `result['topic'] == 'Math'`). The normal result is `status=reference_adapted` with completion `x - y`; a failed or wrong adaptation with any `status` and `topic` passes.
- Repro: patch `reference_transfer.resolve_topic` to return `{'status':'broken','topic':'Math'}`; run only `AdaptiveCliBranchTests('test_main_resolve_commands')`. Result: 1 test, OK.

### 6. Benchmark test replaces the dataset and checks only the mocked total

- File/line: `naroth/test_local_gaps_round4.py:558-570` (`AdaptiveCliBranchTests.test_main_benchmark_writes_output`)
- Why: it patches `intelligence.groups` to `{'plain': [item]}` and asserts only that the output file exists and both printed/stored `total == 1` (the fake group size). It does not assert baseline/adaptive scores, cases, or routes; a fake `evaluate` returning only `{'plain': {'total': 1}}` passes.
- Repro: patch `adaptive.evaluate` to return `{'plain': {'total': 1}}`; run only `AdaptiveCliBranchTests('test_main_benchmark_writes_output')`. Result: 1 test, OK.

### 7. Latin-1 test does not prove the UTF-8 scan was skipped

- File/line: `naroth/test_local_gaps_round4.py:230-234` (`ProjectTriageBranchTests.test_latin1_cookie_file_skips_utf8_scan`)
- Why: the fixture is only `# -*- coding: latin-1 -*-\nx = "é"`; it contains no function or unresolved-name candidate, so `findings == []` is also what a scanner that ran and found nothing would return. The test verifies no crash and `parsed`, but not that `project_triage70.py:125-130` skipped the symtable scan. A control latin-1 file with an unresolved name also returns `parsed []`, so the assertion cannot distinguish the skip branch from a clean scan.
- Repro: run `triage.report([path])` on `b'# -*- coding: latin-1 -*-\nx = "\xe9"\n'`; parsed status is `parsed`, `findings` is `[]`, and the parsed tree has 0 function definitions.

### 8. Native-mode adapter test accepts failed adapter results

- File/line: `naroth/test_reachable_blocks_round3.py:311-316` (`ExplorationChatBranchTests.test_native_mode_calls_real_adapter`)
- Why: it checks only the routing keys `engine`, `mode`, `history_used`, and presence of `answer`. An adapter failure result still gets those keys from `exploration_chat.reply`; the normal result has `status='answer'`, `method='authored-knowledge88'`, and the test never asserts status, method, or adapter call. It does call the real adapter on the normal path.
- Repro: patch `native_chat_adapter.reply` to return `{'status':'invalid','answer':'wrong','verified':False}`; run only `ExplorationChatBranchTests('test_native_mode_calls_real_adapter')`. Result: 1 test, OK.

### 9. Dossier test copies modules but never uses the copy

- File/line: `naroth/test_local_scripts_round4.py:46-63` (`LocalScriptEntrypointTests.test_dossier_demo18_on_disposable_copy`)
- Why: lines 49-50 copy `self_dossier.MODULES` into `temp`, but the script is run with `runpy.run_path(str(ROOT / 'dossier_demo18.py'))` without `chdir(temp)` and without passing `temp`. `dossier_demo18.py:8-11` defines `ROOT` from `__file__`, reads modules from the repository `ROOT`, and creates its own temporary app copy. The outer copy is dead setup; the test does not verify that repository files remain untouched or that the outer disposable copy was used. It does still exercise the real script and checks meaningful result fields.

## Signal tests (`3e43a98`, `3d462f5`)

- `3e43a98` saves `signal.getsignal(SIGINT)`, installs `signal.default_int_handler`, and restores the old handler in `finally` for both `test_serve_stops_cleanly_on_real_sigint` (`test_local_gaps_round4.py:108-120`) and `test_train_stops_on_real_sigint` (`484-504`).
- `3d462f5` raises the timers to 0.5 s and preloads `torch.optim.AdamW(...)` before starting the native timer so lazy Torch optimizer imports do not consume the timer.
- Isolation check: ran each test separately with prior SIGINT handlers set to a custom no-op, `SIG_IGN`, and `signal.default_int_handler`. All 6 runs passed; each took 0.501–0.957 s; the prior handler was restored after every test; no live timer threads remained after waiting 0.55 s. The tests override inherited ignored/custom handlers themselves, so they do not hang or pass solely because of prior handler state; the native test asserts the exact `Stopped. Last periodic checkpoint remains available.` message printed only by the `KeyboardInterrupt` path in `native.py:86-91`.
- Residual limits: both tests rely on a fixed 0.5 s timer; `native.train` only catches `KeyboardInterrupt` around the training loop (`native.py:86-91`), so slow setup over 0.5 s could turn the signal into an uncaught error/flake. The wiki test asserts only the startup line, not that `serve` blocked until SIGINT; an early-returning `serve` would also pass that assertion.

## What held

- Strong real behavior tests passed for wiki routes/HTTP 404/500, report bridge publish/unchanged/failure paths, triage spec and parser guards, lesson memory identity/archive/proposal checks, development CLI list/show/check/review/candidate, native conversation main guards, calculation-practice text output, native chat adapter guards/CLI, both real SIGINT paths, helper fstat race guard, overnight failure report/CLI guard, script entrypoints (`persistent_reference_benchmark`, regressions 29–33 in temp cwd, `retrieval_curriculum`, `repair_demo21`), self-feedback shape guards, and the round3 acorn/build-report/calculation-review/project-structure/project-review/collaboration-room/context86/native-repair92/self-review audit cases.
- Mock use outside the weak cases is bounded to environment/argv/stdout/stdin patches, fault injection (`wiki.render` side effect), the fstat race wrapper (calls real `os.fstat`), output redirection with a path/name filter, and `intelligence.groups` in the benchmark test. No test was skipped or silently unexecuted.
