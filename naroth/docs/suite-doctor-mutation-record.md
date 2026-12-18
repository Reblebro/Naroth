# Suite Doctor mutation record and missing-line classification

This record covers Worker 7 audit findings for commits `48e0a30` and `ae30605`,
and includes the mutation work from `0b5816a` (round 9) and `a17b8de` (round 10).
Reproduction method for every row: copy `naroth/` to a temporary directory, replace
the exact `old` string with the exact `new` string exactly once, run the listed single
unittest method with `PYTHONDONTWRITEBYTECODE=1`, and restore the file. Each round-8
row below was run against this branch after strengthening the test; all round-8 rows
returned non-zero (mutant killed).

## Round 8 targeted probes and new reachability test mutation (33 rows: 31 audited survivors + 1 audited killed probe + 1 new test mutation)

| # | File:line | Exact mutation (old -> new) | Killing test (`test_backlog_round8.py`) | Result |
|---|---|---|---|---|
| 0 | `selfdev_historical97.py:5` | `if script.name not in ("selfdev_import97.py","test_selfdev_import97.py"):raise ValueError("unsupported script")` -> `if False:raise ValueError("unsupported script")` | `SelfdevScriptTests.test_historical_wrapper_runs_allowed_script_only` | KILLED (rc=1) |
| 1 | `selfdev_historical97.py:6` | `sys.path.insert(0,str(script.parent));sys.path.insert(0,str(base))` -> `sys.path.insert(0,str(base))` | `SelfdevScriptTests.test_historical_wrapper_runs_allowed_script_only` | KILLED (rc=1) |
| 2 | `selfdev_historical97.py:6` | `sys.path.insert(0,str(script.parent));sys.path.insert(0,str(base))` -> `sys.path.insert(0,str(script.parent))` | `SelfdevScriptTests.test_historical_wrapper_runs_allowed_script_only` | KILLED (rc=1) |
| 3 | `selfdev_historical97.py:7` | `sys.argv[0]=str(script)` -> `pass` | `SelfdevScriptTests.test_historical_wrapper_runs_allowed_script_only` | KILLED (rc=1) |
| 4 | `selfdev_behavior97.py:10` | `if not 1<=len(rows)<=64:raise ValueError("request count")` -> `if False:raise ValueError("request count")` | `SelfdevScriptTests.test_behavior_worker_reports_valid_and_rejects_invalid_observation` | KILLED (rc=1) |
| 5 | `selfdev_behavior97.py:14` | `type(value) is str and len(value)<=128` -> `type(value) is str` | `SelfdevScriptTests.test_behavior_worker_reports_valid_and_rejects_invalid_observation` | KILLED (rc=1) |
| 6 | `selfdev_behavior97.py:16` | `tests=2,passed=True` -> `tests=3,passed=True` | `SelfdevScriptTests.test_behavior_worker_reports_valid_and_rejects_invalid_observation` | KILLED (rc=1) |
| 7 | `selfdev_behavior97.py:7` | `\nos.dup2(1,2)\n` -> `\npass\n` | `SelfdevScriptTests.test_behavior_worker_reports_valid_and_rejects_invalid_observation` | KILLED (rc=1) |
| 8 | `selfdev_behavior97.py:8` | `sys.path.insert(0,"/work")` -> `pass` | `SelfdevScriptTests.test_behavior_worker_reports_valid_and_rejects_invalid_observation` | KILLED (rc=1) |
| 9 | `selfdev_harness97.py:31` | `raise SystemExit(not r.wasSuccessful())` -> `raise SystemExit(0)` | `SelfdevScriptTests.test_harness_runs_cases_and_prints_receipt` | KILLED (rc=1) |
| 10 | `selfdev_harness97.py:30` | `passed=r.wasSuccessful()` -> `passed=True` | `SelfdevScriptTests.test_harness_runs_cases_and_prints_receipt` | KILLED (rc=1) |
| 11 | `selfdev_harness97.py:28` | `cls=Regression if CONFIG["regression"] else Cases` -> `cls=Cases` | `SelfdevScriptTests.test_harness_runs_cases_and_prints_receipt` | KILLED (rc=1) |
| 12 | `selfdev_harness97.py:10` | `    def test_first(self):self.check(CONFIG["rows"][::2])\n    def test_second(self):self.check(CONFIG["rows"][1::2])` -> `    def test_first(self):self.check(CONFIG["rows"][1::2])\n    def test_second(self):self.check(CONFIG["rows"][::2])` | `SelfdevScriptTests.test_harness_runs_cases_and_prints_receipt` | KILLED (rc=1) |
| 13 | `selfdev_harness97.py:15` | `                self.assertEqual(getattr(importlib.import_module(module),fn)(*args),expected)` -> `                getattr(importlib.import_module(module),fn)(*args)` | `SelfdevScriptTests.test_harness_runs_cases_and_prints_receipt` | KILLED (rc=1) |
| 14 | `first_session.py:102` | `return 0 if report['status']=='pass' else 1` -> `return 1` | `SessionEdgeTests.test_first_session_script_entrypoint_exits_with_report` | KILLED (rc=1) |
| 15 | `first_session.py:89` | `ok = checks['models_passed']==checks['models_total'] and checks['repairs_passed']==checks['repairs_total'] and checks['comprehension_passed']` -> `ok = checks['comprehension_passed']` | `SessionEdgeTests.test_first_session_collect_captures_comprehension_error` | KILLED (rc=1) |
| 16 | `first_session.py:90` | `status='pass' if ok else 'needs_review'` -> `status='needs_review'` | `SessionEdgeTests.test_first_session_collect_captures_comprehension_error` | KILLED (rc=1) |
| 17 | `collaboration_dashboard.py:37` | `sum(r['status']!='unchanged' for r in data['diagnostics']['frame_changes'])` -> `len(data['diagnostics']['frame_changes'])` | `CollaborationTests.test_dashboard_renders_frame_changes_and_programming_facts` | KILLED (rc=1) |
| 18 | `collaboration_dashboard.py:38` | `sum(r['status']!='unchanged' for r in data['diagnostics']['run_changes'])` -> `0` | `CollaborationTests.test_dashboard_renders_frame_changes_and_programming_facts` | KILLED (rc=1) |
| 19 | `run_full_suite.py:41` | `passed = total - failed - errors - skipped` -> `passed = total - failed - errors` | `SuiteRunnerTests.test_main_success_inserts_root_and_prints_summary` | KILLED (rc=1) |
| 20 | `run_full_suite.py:40` | `skipped = len(result.skipped)` -> `skipped = 0` | `SuiteRunnerTests.test_main_success_inserts_root_and_prints_summary` | KILLED (rc=1) |
| 21 | `local_verification66.py:23` | `ok = response.status == 200 and len(body) <= LIMIT and marker in body` -> `ok = response.status == 200 and len(body) <= LIMIT` | `LocalVerificationEntryTests.test_script_entrypoint_writes_verification_report` | KILLED (rc=1) |
| 22 | `local_verification66.py:23` | `ok = response.status == 200 and len(body) <= LIMIT and marker in body` -> `ok = len(body) <= LIMIT and marker in body` | `LocalVerificationEntryTests.test_script_entrypoint_writes_verification_report` | KILLED (rc=1) |
| 23 | `flow_demo40.py:41` | `before_supported=sum(r['before']['supported'] for r in rows)` -> `before_supported=0` | `LocalScriptEdgeTests.test_flow_demo40_reports_unsupported_previous_analysis` | KILLED (rc=1) |
| 24 | `verification_demo20.py:25` | `'modules':len(sd.MODULES)` -> `'modules':1` | `LocalScriptEdgeTests.test_verification_demo20_entrypoint_redirects_report` | KILLED (rc=1) |
| 25 | `verification_demo20.py:25` | `'file_review_case_opportunities':coarse` -> `'file_review_case_opportunities':1` | `LocalScriptEdgeTests.test_verification_demo20_entrypoint_redirects_report` | KILLED (rc=1) |
| 26 | `verification_demo20.py:25` | `'integrity_ok':topics.verify(db)['ok']` -> `'integrity_ok':True` | `LocalScriptEdgeTests.test_verification_demo20_entrypoint_redirects_report` | KILLED (rc=1) |
| 27 | `speed_benchmark11.py:36` | `integrity=topics.verify(db)` -> `integrity={'ok':True}` | `LocalScriptEdgeTests.test_benchmark_and_speed_storage_entrypoints` | KILLED (rc=1) |
| 28 | `refinement_benchmark.py:27` | `'integrity':topics.verify(db)['ok']` -> `'integrity':True` | `LocalScriptEdgeTests.test_refinement_benchmark_entrypoint` | KILLED (rc=1) |
| 29 | `runtime_profile.py:66` | `return {'topic':topic,'knowledge':kid,'checkpoint':cp}` -> `return {'topic':topic,'knowledge':kid,'checkpoint':0}` | `SelfdevScriptTests.test_runtime_profile_main_tunes_and_records_real_profile` | KILLED (rc=1) |
| 30 | `topic_benchmark.py:19` | `correct=sum(r['match'] for r in rows)` -> `correct=len(rows)` | `SelfdevScriptTests.test_topic_benchmark_entrypoint_uses_small_real_fixture` | KILLED (rc=1) |
| 31 | `candidate_demo25.py:36` | `integrity=topics.verify(b)['ok']` -> `integrity=True` | `SelfdevScriptTests.test_candidate_demo25_entrypoint_compares_old_and_new_memory` | KILLED (rc=1) |
| 32 | `self_evolve97.py:280` | `if patch:yield "external-model",patch` -> `if patch:pass` | `SessionEdgeTests.test_candidates_external_model_branch_uses_fake_subprocess_worker` | KILLED (rc=1) |

Rows 1-31 are the 31 audited survivor mutations across the strengthened round-8 tests;
row 0 is the one audited probe already killed by the allowlist test; row 32 checks the new
`self_evolve97.candidates()` external-model test added for the reachable missing lines.
`test_behavior_worker_reports_valid_and_rejects_invalid_observation` and
`test_harness_runs_cases_and_prints_receipt` now copy the script and `cases.json` to a
per-test temporary directory and never write `ROOT/cases.json`.

## Round 7 mutations reviewed by Worker 7 at `ae30605`

| File:line | Exact mutation | Killing test (`test_backlog_round7.py`) | Result |
|---|---|---|---|
| `self_evolve97.py:51` | remove `type(v) is not type(row[-1]) or` (leave `if v!=row[-1]`) | `test_verify_observations_rejects_type_only_mismatch` (line 567) | KILLED (Worker 7 audit rerun; prior Worker 6 run also killed) |
| `self_evolve97.py:51` | `index=i` -> `index=0` in failure rows | `test_evolve_run_probe_observe_and_all_results_with_docker_fixture` (line 500) | KILLED (Worker 7 audit rerun; prior Worker 6 run also killed) |
| `selfdev_import97.py:93` | `set(counts)==set(required)` -> `set(required)<=set(counts)` | `test_full_tests_rejects_extra_key_non_integer_and_development_shortfall` (line 586) | KILLED (Worker 7 audit rerun; prior Worker 6 run also killed) |
| `selfdev_import97.py:93` | remove `type(counts[k]) is int and` | same (line 586) | KILLED (Worker 7 audit rerun; prior Worker 6 run also killed) |
| `selfdev_import97.py:92` | `development=30` -> `development=29` | same (line 586) | KILLED (Worker 7 audit rerun; prior Worker 6 run also killed) |

## Round 9 work in `0b5816a743e10bff9fd5696a2e821600d382604a`

| # | File | Exact mutation (old -> new) | Killing test | Result |
|---|---|---|---|---|
| 1 | `focus.py` | `nonlocal stopped;stopped=True` -> `nonlocal stopped;stopped=False` | `test_focus_resume_from_tiny_training_and_signal_stop` | KILLED (rc=1) |
| 2 | `parallel_train75.py` | `m=grow(old);check_identity(old,m)` -> `m=old;check_identity(old,m)` | `test_parallel_train75_no_warm_grows_tiny_checkpoint` | KILLED (rc=1) |
| 3 | `intelligence.py` | `nonlocal stopped;stopped=True` -> `nonlocal stopped;stopped=False` | `test_intelligence_resume_signal_and_benchmark_with_tiny_checkpoint` | KILLED (rc=1) |
| 4 | `dialogue85.py` | `raise ValueError("checkpoint replay mismatch")` -> `pass` | `test_dialogue85_replay_mismatch_after_real_candidate_save` | KILLED (rc=1) |
| 5 | `language_runtime88.py` | `text=generate(m,tok,[message],limit=80)[0]` -> `text=""` | `test_language_runtime_loads_trained_checkpoint_and_replies_neurally` | KILLED (rc=1) |
| 6 | `native_conversation68.py` | `if not torch.isfinite(loss):` -> `if False and not torch.isfinite(loss):` | `test_conversation_nonfinite_loss_guard_with_tiny_checkpoint` | KILLED (rc=1) |
| 7 | `native_conversation68.py` | `if score(restored,SMOKE)!=candidate['smoke']:` -> `if False:` | `test_conversation_gate_saves_reloads_tiny_checkpoint_and_checks_replay` | KILLED (rc=1) |
| 8 | `multiplicity_eval99.py` | `else:m.require(d["arms"][d["winner"]]["candidate_sha256"]==d["winner_sha256"],"selected artifact hash")` -> `else:m.require(d["arms"][d["winner"]]["candidate_sha256"]!=d["winner_sha256"],"selected artifact hash")` | `test_multiplicity_eval_selected_nonparent_winner_with_tiny_checkpoint` | KILLED (rc=1) |
| 9 | `multiplicity_select99.py` | `except (OSError,ValueError,KeyError,TypeError,RuntimeError,AssertionError) as ex:` -> `except (OSError,KeyError,TypeError,RuntimeError,AssertionError) as ex:` | `test_multiplicity_select_records_missing_worker_exception` | KILLED (rc=1) |
| 10 | `praxis_select100.py` | `except (OSError,ValueError,KeyError,TypeError,RuntimeError,AssertionError) as e:` -> `except (OSError,KeyError,TypeError,RuntimeError,AssertionError) as e:` | `test_praxis_select_records_missing_worker_exception` | KILLED (rc=1) |
| 11 | `multiplicity_worker99.py` | `if a.arm=="compose":` -> `if False:` | `test_multiplicity_worker_compose_and_selected_checkpoint_with_tiny_parent` | KILLED (rc=1) |
| 12 | `praxis_worker100.py` | `step=ck["step"]+step,architecture=arch,` -> `step=ck["step"],architecture=arch,` | `test_praxis_worker_selected_checkpoint_and_resume_with_tiny_parent` | KILLED (rc=1) |
| 13 | `transfer79.py` | `if k>best_key:` -> `if False:` | `test_transfer79_selected_checkpoint_save_reload_with_tiny_warm_model` | KILLED (rc=1) |

## Round 10 work in `a17b8de0e05dd746146ffae956514b7fe4940c85`

| # | File | Exact mutation (old -> new) | Killing test | Result |
|---|---|---|---|---|
| 1 | `balanced.py` | `nonlocal stopped;stopped=True` -> `nonlocal stopped;stopped=False` | `test_balanced_stop_handler_stops_real_training_loop` | KILLED (rc=1) |
| 2 | `balanced.py` | `    train(a)` -> `    pass` | `test_balanced_main_success_runs_real_training` | KILLED (rc=1) |
| 3 | `activity_monitor.py` | `label.config(text='No observations recorded yet. Start the local collector.')` -> `label.config(text='MUTATED')` | `test_activity_window_empty_history_message` | KILLED (rc=1) |
| 4 | `activity_monitor.py` | `if __name__ == '__main__':\n    main()` -> `if __name__ == '__main__':\n    pass` | `test_activity_main_guard_collects_real_history` | KILLED (rc=1) |
| 5 | `develop.py` | `nonlocal stopped; stopped=True` -> `nonlocal stopped; stopped=False` | `test_develop_stop_handler_stops_real_training_loop` | KILLED (rc=1) |
| 6 | `continue78.py` | `best_key=k;best_step=step;best={k:v.detach().clone() for k,v in m.state_dict().items()};save_candidate()` -> `best_key=k;best_step=step;best={k:v.detach().clone() for k,v in m.state_dict().items()};pass` | `test_continue78_selected_checkpoint_save_with_real_evaluation` | KILLED (rc=1) |
| 7 | `context80.py` | `best_key=k;best_step=step;best={k:v.detach().clone() for k,v in m.state_dict().items()};save()` -> `best_key=k;best_step=step;best={k:v.detach().clone() for k,v in m.state_dict().items()};pass` | `test_context80_selected_checkpoint_save_with_real_evaluation` | KILLED (rc=1) |
| 8 | `approve_language88.py` | `    a.out.mkdir(parents=True)` -> `    pass` | `test_approve_language88_packages_real_candidate_and_report` | KILLED (rc=1) |
| 9 | `approve_language88.py` | `    (a.out/"candidate.pt").write_bytes(raw)` -> `    (a.out/"candidate.pt").write_bytes(b"")` | `test_approve_language88_packages_real_candidate_and_report` | KILLED (rc=1) |
| 10 | `approve_language88.py` | `    (a.out/"report.json").write_text(json.dumps(report,indent=2)+"\\n")` -> `    (a.out/"report.json").write_text("{}")` | `test_approve_language88_packages_real_candidate_and_report` | KILLED (rc=1) |
| 11 | `approve_language88.py` | `    (a.out/"SHA256.txt").write_text(report["checkpoint_sha256"]+"\\n")` -> `    (a.out/"SHA256.txt").write_text("wrong\\n")` | `test_approve_language88_packages_real_candidate_and_report` | KILLED (rc=1) |

## Reachable vs remaining missing lines

At `a17b8de`, full-suite coverage was `13140/13446 = 97.7242%`, with 306 missing
statements. The audit explicitly identified `self_evolve97.py:273-281` (9 statements)
as reachable. This change adds `SessionEdgeTests.test_candidates_external_model_branch_uses_fake_subprocess_worker`,
which calls the real `self_evolve97.candidates()` function and replaces only the worker
`subprocess.run` call while keeping real subprocess calls for Git. It covers return code 0
with a patch, missing patch, non-zero return code, empty patch and `OSError`. The new
full-suite run has **1450 tests, all pass, 0 skipped**; line coverage is
**13149/13446 = 97.79116465863454% (97.7912%)**, with **297 missing** statements.
All nine lines `self_evolve97.py:273-281` are now executed and covered.

I checked each of the remaining 297 missing statements block by block against the source
and the existing fixture support. None is proven blocked. They fall into these groups:

| Module | Missing statements | Missing lines (from coverage JSON) | Classification and fixture needed to reach them |
|---|---:|---|---|
| `self_evolve97.py` | 56 | `303-305, 309-315, 317-320, 322-336, 339-352, 354-366` | Reachable with fixture/stub: `cycle()` orchestration. Needs a local Git repo with policy files, a fake Docker runner or stubbed `observe`/`run_probe`, a stubbed/fake worker, and a temporary state database. Not covered in this change. |
| `selfdev_review97.py` | 58 | `22-56, 59-68, 71-79, 85-88` | Reachable with fixture/stub: `build()` cumulative review chain. Needs a local Git repo, evidence/run fixture, and a fake Docker `observe` or stub. Not covered in this change. |
| `self_develop96.py` | 51 | `200-202, 206-214, 218-228, 230-231, 233-237, 240-245, 246-254, 257-262` | Reachable with fixture/stub: `cycle()` orchestration. Needs a local Git repo, fake Docker `sandbox` runner, and fake/stubbed worker output. Not covered in this change. |
| `praxis_repair100.py` | 35 | `32-43, 45-65, 69-70` | Reachable with fixture/stub: `assess()`/`main()`. Needs a fixture repository/source, fake Docker `observe`, and stubbed model loading/generation. Not covered in this change. |
| `selfdev_transfer97.py` | 34 | `26-29, 31-57, 59-61` | Reachable with fixture/stub: `transfer()`. Needs a historical evidence packet, local Git bundles, and fake Docker regression through `selfdev_import97.integrate`/`full_tests`. Not covered in this change. |
| `cognition_proposals97.py` | 28 | `50-61, 63-78` | Reachable with fixture/stub: `assess()`/`main()`. Needs stubbed model generation plus a fixture repo and fake Docker `observe`. Not covered in this change. |
| `selfdev_import97.py` | 21 | `96-116` | Reachable with fixture/stub: `integrate()`. Can reuse the existing `test_selfdev_import97.local_fixture`, real local Git, and fake Docker `full_tests`. Not covered in this change. |
| `selfdev_full_regression97.py` | 14 | `1-5, 9-17` | Reachable with fixture/stub: standalone runner script. Can run with a temporary `profile.txt`, local copies/path of the test modules, and stubbed `os.dup2`/test runner. Not covered in this change. |

**Verified blocked list: 0 statements.** Real Docker, Podman, containerd and Ollama are
not installed in this VM (and `/var/run/docker.sock` is absent), so no test was run against
a real container daemon or real Ollama inference. That limits end-to-end validation of
those external systems, but it does not make these Python statements unreachable: the
same repository already exercises their Git/sandbox style with fake `docker` executables
and local fixtures. The honest split is therefore **9 reachable statements fixed and
covered in this change, 297 reachable-but-uncovered statements requiring additional
fixtures/stubs, and 0 statements proven blocked**. The 297 are not claimed as a blocked
list.
