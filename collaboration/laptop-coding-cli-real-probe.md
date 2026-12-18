# Native planner real-code 36-prompt defect probe

This tracked list records the fresh 36-prompt defect probe against pure functions in a disposable copy of the real Naroth repository. The real checkout was not edited during probing.

## Fixture and method

The disposable repository at `/tmp/naroth-real-probe` was a fresh Git copy of the tracked Naroth files at base commit `6db4b6feb8c2eb1690d3178567a21c8878c36333` (455 tracked files). A base fixture commit added:

```json
{"test": ["env", "PYTHONPATH=naroth", "python3", "-B", "-m", "unittest", "-q", "probe_real_test.py"]}
```

and a smoke `probe_real_test.py`. For each case, the harness reset to that fixture commit, injected one defect into the named tracked function in the disposable copy, wrote a literal-assertion `probe_real_test.py`, committed the defect and test only in the disposable repository, and ran:

```text
./bin/naroth run --repo /tmp/naroth-real-probe --task "<prompt>" --level Smart --allow-tests --plain --json
```

The harness checked `voice.is_task_request(prompt)` for each prompt. All 36 prompts have the voice/chat decision **runner**. The real workspace checkout and its index were not changed by probing.

The before probe ran at unmodified commit `6db4b6feb8c2eb1690d3178567a21c8878c36333` (old planner). The after probe ran with the new planner paths from this change. Final result meanings:

- `fixed`: exit code 0, status `passed`, the planner applied, only the named target file changed, baseline tests failed before the edit, and after tests passed.
- `honest abstain`: status `planner_failed`, no changed files, and no edit applied.
- `fail`: any other outcome.

## Tracked 36-prompt list

| # | ID | Defect kind | Prompt | Voice/chat decision | Before runner plan | Before result | After runner plan | After result |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | D1 | wrong default value | `Fix the default value of n in repo.clip to MAX_OUTPUT.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `default-value` (1 step): `n = MAX_OUTPUT` | fixed |
| 2 | D2 | wrong default value | `Fix the default value of max_steps in synthesis65.synthesize to 4.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `default-value` (1 step): `max_steps = 4` | fixed |
| 3 | D3 | wrong default value | `Fix the default value of name in synthesis65.describe to 'f'.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `default-value` (1 step): `name = 'f'` | fixed |
| 4 | D4 | wrong default value | `Fix the default value of loop in synthesis65.source to False.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `default-value` (1 step): `loop = False` | fixed |
| 5 | D5 | wrong default value | `Fix the default value of mode in acorn.parse to 'exec'.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `default-value` (1 step): `mode = 'exec'` | fixed |
| 6 | D6 | wrong default value | `Fix the default value of color in theme.render_panel to False.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `default-value` (1 step): `color = False` | fixed |
| 7 | E7 | wrong exception type | `Fix acorn.identifier; invalid names should raise ValueError.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `exception-type` (1 step): `TypeError` -> `ValueError` | fixed |
| 8 | E8 | wrong exception type | `Fix acorn.parse; invalid source should raise ValueError.` | runner | no plan (`planner_failed`: no gathered examples for symbolic/operator fallback) | honest abstain | `exception-type` (1 step): `TypeError` -> `ValueError` | fixed |
| 9 | E9 | wrong exception type | `Fix synthesis65.checked_output; unsupported values should raise ValueError.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `exception-type` (1 step): `TypeError` -> `ValueError` | fixed |
| 10 | E10 | wrong exception type | `Fix synthesis65.checked_input; invalid input should raise ValueError.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `exception-type` (1 step): `TypeError` -> `ValueError` | fixed |
| 11 | E11 | wrong exception type | `Fix config._parse_json; invalid JSON should raise CliError.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `exception-type` (1 step): `TypeError` -> `CliError` | fixed |
| 12 | E12 | wrong exception type | `Fix repo.relpath; invalid paths should raise ValueError.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `exception-type` (1 step): `TypeError` -> `ValueError` | fixed |
| 13 | O13 | off-by-one bounds | `Fix the off-by-one boundary in repo.clip's length check.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `boundary-repair` (5 steps): `text if len(text) <= n else text[:n // 2] + '\n[output truncated]\n' + te...` | fixed |
| 14 | O14 | off-by-one bounds | `Fix the off-by-one truncation split in repo.clip.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `boundary-repair` (4 steps): `text if len(text) <= n else text[:n // 2 + 0] + '\n[output truncated]\n' ...` | fixed |
| 15 | O15 | off-by-one bounds | `Fix the missing path boundary slash in repo.path_matches.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `boundary-repair` (1 step): `not prefix or path == prefix or path.startswith(prefix + '/')` | fixed |
| 16 | O16 | off-by-one bounds | `Fix the off-by-one comparison in project_logs.excerpt.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `boundary-repair` (1 step): `{'line': number, 'text': text[:SAMPLE_CHARS], 'truncated': len(text) > SA...` | fixed |
| 17 | O17 | off-by-one bounds | `Fix the off-by-one length boundary in synthesis65.checked_input.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `boundary-repair` (3 steps): `len(xs) > 16` | fixed |
| 18 | O18 | off-by-one bounds | `Fix the off-by-one bit-length boundary in synthesis65.checked_output.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `boundary-repair` (2 steps): `y.bit_length() <= 256` | fixed |
| 19 | C19 | wrong comparison operator | `Fix the wrong comparison operator in repo.clip's length check.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `example-repair` (2 steps): `text if len(text) <= n else text[:n // 2] + '\n[output truncated]\n' + te...` | fixed |
| 20 | C20 | wrong comparison operator | `Fix the wrong comparison operator in repo.path_matches's exact match.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `example-repair` (2 steps): `not prefix or path == prefix or path.startswith(prefix + '/')` | fixed |
| 21 | C21 | wrong comparison operator | `Fix the wrong comparison operator in project_logs.excerpt's truncation flag.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `example-repair` (5 steps): `{'line': number, 'text': text[:SAMPLE_CHARS], 'truncated': len(text) > SA...` | fixed |
| 22 | C22 | wrong comparison operator | `Fix the wrong comparison operator in repo.clip's truncation branch.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `example-repair` (2 steps): `text if len(text) <= n else text[:n // 2] + '\n[output truncated]\n' + te...` | fixed |
| 23 | C23 | wrong comparison operator | `Fix the wrong comparison operator in synthesis65.checked_input's type check.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `example-repair` (1 step): `type(xs) not in (list, tuple)` | fixed |
| 24 | C24 | wrong comparison operator | `Fix the wrong comparison operator in repo.relpath's length limit.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `example-repair` (1 step): `len(value) > 400` | fixed |
| 25 | A25 | reversed arguments | `Fix repo.path_matches; its path and prefix arguments are reversed.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `argument-handling` (1 step): `not prefix or path == prefix or path.startswith(prefix + '/')` | fixed |
| 26 | A26 | reversed arguments | `Fix repo.clip; its text and n arguments are reversed.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `argument-handling` (1 step): `text if len(text) <= n else text[:n // 2] + '\n[output truncated]\n' + te...` | fixed |
| 27 | A27 | reversed arguments | `Fix selfdev_policy97.log; its level and tag arguments are reversed.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `argument-handling` (1 step): `('project_logs', 'classify', [level, body, tag], expected)` | fixed |
| 28 | A28 | reversed arguments | `Fix selfdev_policy97.build; its body and kind arguments are reversed.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `argument-handling` (1 step): `('build_report', 'classify', [body, kind], expected)` | fixed |
| 29 | A29 | reversed arguments | `Fix config._wrong_type_config_message; its path and detail arguments are reversed.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `argument-handling` (1 step): 2 literal `assertIn` substrings verified; `(found {detail}): {path}.` | fixed |
| 30 | A30 | reversed arguments | `Fix acorn.title; its module and function arguments are reversed.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `argument-handling` (1 step): `f'{module}.{function}@{source_sha}'` | fixed |
| 31 | M31 | missing case for one input | `Fix repo.path_matches; it is missing the empty prefix case.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `missing-branch` (1 step): `if prefix == '': return True` | fixed |
| 32 | M32 | missing case for one input | `Fix repo.path_matches; it is missing the case when the path equals the prefix.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `missing-branch` (1 step): `if path == prefix: return True` | fixed |
| 33 | M33 | missing case for one input | `Fix repo.clip; it is missing the empty text case.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `missing-branch` (1 step): `if text == '': return ''` | fixed |
| 34 | M34 | missing case for one input | `Fix synthesis65.checked_input; it is missing the tuple input case.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `example-repair` (5 steps): `type(xs) not in (list, tuple)` | fixed |
| 35 | M35 | missing case for one input | `Fix repo.relpath; it is missing the dot segment rejection case.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `example-repair` (1 step): `part in ('', '..', '.')` with wrapped `assertEqual` and `assertRaises` | fixed |
| 36 | M36 | missing case for one input | `Fix theme._char_width; it is missing the combining character case.` | runner | no plan (`planner_failed`: explicit target not matched in 80-file scan) | honest abstain | `missing-branch` (1 step): `unicodedata.combining(char)` -> `0` with module-attribute examples | fixed |

## Result counts

| Run | Fixed | Honest abstain | Fail | Total |
| --- | ---: | ---: | ---: | ---: |
| Before (`6db4b6f`, old planner) | 0 | 36 | 0 | 36 |
| After previous audit fixes (`a6083cff`) | 27 | 9 | 0 | 36 |
| After multi-statement and f-string repairs (`ce15883`) | 33 | 3 | 0 | 36 |
| After this change | 36 | 0 | 0 | 36 |

The same 36 prompts and disposable case commits were rerun after the Worker 7 audit fixes (`a6083cff`: 27 fixed, 9 honest abstain, 0 fail), after the multi-statement and f-string repairs (`ce15883`: 33 fixed, 3 honest abstain, 0 fail), and after the real-example gathering changes recorded here: 36 fixed, 0 honest abstain, 0 fail.

## Repair kinds covered

- **Wrong default value (`default-value`):** repairs the named parameter default in the named function only, supporting literal and bounded module-constant defaults, while validating omitted-argument repository test calls and abstaining on conflicting or missing default evidence.
- **Wrong exception type (`exception-type`):** replaces the exception type in the named function's simple `raise` statements only, using task text and `assertRaises` evidence, while validating names and abstaining on conflicts, multiple types, or missing evidence.
- **Off-by-one bounds and wrong comparison operator (`boundary-repair` and `example-repair`):** tries bounded boundary candidates including path slash addition, integer constant offsets, and comparison-neighbor operators; verifies with `code_gate69` against gathered literal examples, with support for strings, dictionaries, module constants, f-strings, wrapped `str(...)` examples, pure function bodies, and pure same-module helpers. Repository evidence includes direct calls and module-attribute calls resolved through same-file imports (including dotted aliases), plus wrapped `str(...)` calls and `with assertRaises(...)` expected exceptions. Multi-statement bodies use the same bounded candidates, preserve signatures, and only replace one expression inside the named function or extend a literal membership tuple with a value seen only in a failing example.
- **Reversed arguments (`argument-handling`):** extends the existing path to named/reversed argument wording, multi-parameter defaults, and bounded f-string expressions while editing only the expression of the named function and abstaining without gathered evidence. Literal `assertIn` checks on a direct target call or a local variable bound directly to one target call are gathered as bounded substring constraints. They are verified on the pure candidate expression, never treated as exact return examples, and used only for explicit argument-handling swaps. The planner abstains when a substring is non-literal or indirect, when any substring fails, or when the current expression already satisfies all gathered substrings.
- **Missing case for one input (`missing-branch`):** extends the existing guard path to empty-string inputs, parameter-equality conditions, and default-argument headers while keeping the named function's header unchanged and requiring example-backed branch values. For a multi-statement single-parameter function whose module imports `unicodedata` and whose task names `combining`, it can insert `if unicodedata.combining(<param>): return <example value>` and verify all gathered examples. Only `unicodedata.combining`, `category`, and `east_asian_width` are allowed by the bounded evaluator, with one-character string arguments. Branch-intent tasks skip integer-constant candidate changes so a failing boundary example cannot be overfitted by changing an unrelated return constant.
- **Module-qualified targets and repository scan:** resolves qualified names such as `repo.clip` to disambiguate duplicate function names, uses the real repo's 294 tracked Python files (scan cap raised from 80 to 400), and preserves unique-snapshot/stale-text validation through the existing core edit checks.

## Regression tests and mutation checks

New tests in `naroth/tests/test_naroth_cli.py` check real values and edits for `default-value`, `exception-type`, `boundary-repair` (comparison plus strings/dicts/constants), named/reversed `argument-handling`, empty/equality `missing-branch`, module-qualified targets above the old 80-file scan limit, and unique-snapshot/stale-text rejection for every new path. The real-example gathering tests also cover `from pkg import theme`, `import pkg.theme as tm`, and `import pkg.theme` module-attribute calls, unrelated imports that must not gather, wrapped `assertRaises` paths, wrong-exception evidence, literal `assertIn` direct and local-variable substrings, current-satisfies abstain, impossible substring rejection, indirect assertion rejection, and the no-overfit missing-branch negative case. They do not use `SkipTest`; conflict and missing-evidence cases check the real `planner_failed` result and unchanged files.

Mutation checks for the real-example gathering changes ran one at a time with the file restored after each check. All 24 mutations were killed: module target check false and true, import-from alias mapping, import-asname mapping, no-asname binding, dotted module chain, module-attribute call acceptance, expected-raise gathering, wrapped-raise unwrapping, tuple-extension candidates, path component extraction, expected-raise name check, expected-raise verification loop, raise exception name capture, combining task guard, `unicodedata` import guard, branch-intent constant suppression, `unicodedata` evaluation and validation allowlists, `assertIn` gathering, direct `assertIn` observation, substring verification, substring-only argument-handling cases, and current-satisfies substring guard. Mutation checks for the multi-statement and f-string changes ran one at a time with the file restored after each check. All 16 mutations were killed: multi-statement boundary/example branches disabled, comparison neighbors disabled, type-guard expansion disabled, wrapped-example gathering disabled, stringified verification disabled, test-local bindings disabled, shift support disabled, range support disabled, f-string evaluation disabled, helper calls disabled, pure path construction disabled, frozenset constant parsing disabled, current-satisfies abstain disabled, wrapped conflict reporting disabled, and missing-evidence reason disabled. Earlier mutation checks also ran one at a time with the file restored after each check:

| Mutation | Path | Focused test |
| --- | --- | --- |
| wrong default value returned (`ast.Constant(value=0)`) | `default-value` | `test_native_planner_repairs_default_value_and_abstains_on_conflict` |
| raise bytes keep current type instead of desired type | `exception-type` | `test_native_planner_repairs_exception_type_and_abstains_on_conflict` |
| path slash candidate uses empty suffix | `boundary-repair` | `test_native_planner_repairs_boundary_strings_dicts_constants_and_abstains` |
| named swap mapping becomes identity | `argument-handling` | `test_native_planner_named_swaps_and_empty_or_equal_missing_branches` |
| empty-input branch disabled | `missing-branch` | `test_native_planner_named_swaps_and_empty_or_equal_missing_branches` |
| parameter-equality branch disabled | `missing-branch` | `test_native_planner_named_swaps_and_empty_or_equal_missing_branches` |
| qualified target returns first duplicate entry | module-qualified target | `test_native_planner_module_qualified_targets_and_full_repo_scan` |
| scan cap restored to 80 | repository scan | `test_native_planner_module_qualified_targets_and_full_repo_scan` |
| constants omitted from verification | module constants | `test_native_planner_repairs_boundary_strings_dicts_constants_and_abstains` |
| dictionary evaluation disabled | `code_gate69` dict support | `test_native_planner_repairs_boundary_strings_dicts_constants_and_abstains` |
| string `+` evaluation disabled | `code_gate69` string support | `test_native_planner_repairs_boundary_strings_dicts_constants_and_abstains` |
| `startswith` evaluation disabled | `code_gate69` string method support | `test_native_planner_repairs_boundary_strings_dicts_constants_and_abstains` |

## Open issues and honest abstains

No prompt in the 36-prompt probe remains an honest abstain. The three former abstains are fixed with real evidence:

- A29: `config._wrong_type_config_message` is called through the `config` module attribute in the test. The test's two literal `assertIn` checks are gathered as substring constraints and verified on the bounded pure f-string candidate. The `assertIn` check is used as a bounded necessary constraint, not as an exact return example: only literal substrings on a direct call or a local variable bound directly to the target call are accepted, the candidate must satisfy every substring, and the planner refuses if the current expression already satisfies all of them or if an assertion is non-literal or indirect. The real test still runs before apply.
- M35: `repo.relpath`'s wrapped success example (`str(relpath("a/b")) == "a/b"`) is combined with the test's `with assertRaises(ValueError): relpath("a/./b")` evidence. The failing path supplies the missing `.` component, and the candidate extends only the literal membership tuple to `('', '..', '.')` after passing both the wrapped return and expected-raise checks.
- M36: the test calls `theme._char_width` through a same-file `from naroth_cli import theme` import. Module-attribute gathering captures the real `\u0301` -> `0` example, and the bounded `missing-branch` path inserts `if unicodedata.combining(char): return 0` while preserving the annotated signature and verifying the example.

No fail results occurred in any run. No merge to main, deploy, secrets, or owner data changes were made.
