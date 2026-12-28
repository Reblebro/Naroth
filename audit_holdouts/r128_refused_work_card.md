# Work card: 15 refused rows of generalization-probe-30 on 5ce927b1

- Head: `5ce927b1efbd379518b0e5779e350d3a94408f65`.
- Source of truth: raw output in `audit_holdouts/r128_probe_5ce927b1_raw.json`.
- Scope: the 15 rows that returned `planner_failed` on `5ce927b1`. The other 15 rows are fixed.
- No code or fixture was edited for this card.

## 15-row table

| Row | Defect and required fix | Planner refusal text (distinct exact phrases) | Candidate path and stop | Capability that fixes it |
|-----|--------------------------|-----------------------------------------------|-------------------------|--------------------------|
| G13 `acorn.declaration` (`naroth/acorn.py`) | `minimum=len(names)-len(args.defaults)+1` is one too high. Remove `+1`. | `target function body is outside the bounded function grammar`; `synthesis65 list grammar needs one-parameter simple function`; `keyword operator fallback needs a simple two-argument function` | `_try_boundary_repair` -> `_try_multi_statement_repair` -> `code_gate69.validate_function` rejects the body. Stop: missing grammar in `native_planner.py`. | Bounded function grammar for the `declaration` body. |
| G15 `levels.resolve_budgets` (`naroth/naroth_cli/levels.py`) | `1 <= test_timeout < spec.timeout_cap` rejects the cap value. Restore `<=`. | `target function resolve_budgets is not a supported simple function` | Target match -> `_simple_params` in `_plan_impl` returns `None` because the signature has keyword-only `*`. Stop: missing signature grammar in `native_planner.py`. | Support keyword-only parameters in `_simple_params`. |
| G16 `acorn.canonical` (`naroth/acorn.py`) | Lost `separators=(",", ":")`, so JSON is not compact. Add the compact separator keyword. | `planner step budget exhausted`; `no safe candidate expression matched the available examples within the step budget`; `no supported synthesis65 list wording matched the target function`; `keyword operator fallback needs a simple two-argument function` | `_try_example_repair` -> `_expression_candidates` used all 3 primary steps. No candidate adds a call keyword. Stop: step budget in `native_planner.py`. | Call keyword-argument repair. |
| G17 `acorn.digest` (`naroth/acorn.py`) | Calls `hashlib.md5(...).hexdigest()`. Change it to `sha256`. | `planner step budget exhausted`; `no safe candidate expression matched the available examples within the step budget`; `no supported synthesis65 list wording matched the target function`; `keyword operator fallback needs a simple two-argument function` | `_try_example_repair` -> `_expression_candidates` used all 3 primary steps. `_METHOD_CANDIDATES` does not include `sha256`. Stop: step budget in `native_planner.py`. | Call callee/attribute-name repair for hash calls. |
| G18 `repo.has_protected_path` (`naroth/naroth_cli/repo.py`) | `part in _PROTECTED_NAMES` misses `.env.local`. Use `_protected_part(part)`. | `target function body is outside the bounded function grammar`; `synthesis65 list grammar needs one-parameter simple function`; `keyword operator fallback needs a simple two-argument function` | `_try_example_repair` -> `_try_multi_statement_repair` -> `code_gate69.validate_function` rejects the body (generator in `any()` plus helper call). Stop: missing grammar in `native_planner.py`. | Bounded grammar for generator/`any`/helper expressions in a multi-statement body. |
| G19 `voice.classify_small_talk` (`naroth/naroth_cli/voice.py`) | Missing `("farewell", _FAREWELL)` entry. Add the farewell category. | `no safe function-body candidate matched the gathered examples within the step budget`; `synthesis65 list grammar needs one-parameter simple function`; `keyword operator fallback needs a simple two-argument function` | `_try_example_repair` -> `_try_multi_statement_repair`. Validation passes, but all shape detectors in `native_planner.py` return `None`, so 0 candidates and 0 steps. Stop: missing shape/candidate grammar. | Bounded shape/candidate support for early-return plus `for` plus regex `fullmatch` bodies. |
| G21 `theme._visible_len` (`naroth/naroth_cli/theme.py`) | Calls `_display_width(str(text))` without stripping ANSI. Wrap with `strip_ansi(...)`. | `planner step budget exhausted`; `no safe candidate expression matched the available examples within the step budget`; `no supported synthesis65 list wording matched the target function`; `keyword operator fallback needs a simple two-argument function` | `_try_example_repair` -> `_expression_candidates` used all 3 primary steps. Helper `strip_ansi` validates, but no candidate wraps the argument with it. Stop: step budget in `native_planner.py`. | Helper-call expression repair (wrap an argument with a validated helper). |
| G22 `voice._normalize` (`naroth/naroth_cli/voice.py`) | Missing `value = _EMOTICON.sub("", value).strip()`. Remove trailing emoticons. | `target function body is outside the bounded function grammar`; `synthesis65 list grammar needs one-parameter simple function`; `keyword operator fallback needs a simple two-argument function` | `_try_example_repair` -> `_try_multi_statement_repair` -> `code_gate69.validate_function` rejects the body. Stop: missing grammar for multi-statement string operations. | Bounded grammar for multi-statement string operations, or a dedicated normalize shape. |
| G23 `voice.candidate_target_name` (`naroth/naroth_cli/voice.py`) | Returns `_split_task_prefixes(value)[0]`. Return `[1]` for the target name. | `target function body is outside the bounded function grammar`; `synthesis65 list grammar needs one-parameter simple function`; `keyword operator fallback needs a simple two-argument function` | `_try_example_repair` -> `_try_multi_statement_repair` -> `code_gate69.validate_function` rejects the body; helper `_split_task_prefixes` also fails the validator. Stop: missing grammar in `native_planner.py`. | Bounded grammar/helper validation for regex and task-prefix helpers. |
| G24 `theme._display_width` (`naroth/naroth_cli/theme.py`) | `return len(text)` counts wide characters as one cell. Use `sum(_char_width(char) for char in text)`. | `planner step budget exhausted`; `no safe candidate expression matched the available examples within the step budget`; `no supported synthesis65 list wording matched the target function`; `keyword operator fallback needs a simple two-argument function` | `_try_example_repair` -> `_expression_candidates` used all 3 primary steps. Helper `_char_width` validates, but no candidate builds the helper/generator sum. Stop: step budget in `native_planner.py`. | Helper/generator expression synthesis. |
| G25 `theme.step_marker` (`naroth/naroth_cli/theme.py`) | `"Simple": "-"` should be `"Simple": "·"`. | `no gathered examples are available to verify the function body`; `synthesis65 list grammar needs one-parameter simple function`; `keyword operator fallback needs a simple two-argument function` | `_try_example_repair` -> `_try_multi_statement_repair`. The test loops over a dict, so the example gatherer gets 0 examples. Stop before candidate: no matching example. | Example extraction from loop assertions (or dict-literal expected values). |
| G26 `theme.render_prompt` (`naroth/naroth_cli/theme.py`) | Prompt string omits `[{spec.name}]`. Include the level name. | `target function render_prompt is not a supported simple function` | Target match -> `_simple_params` in `_plan_impl` returns `None` because the signature has keyword-only `color` and `width`. Stop: missing signature grammar in `native_planner.py`. | Support keyword-only parameters in `_simple_params`. |
| G27 `runner._parse_unittest_output` (`naroth/naroth_cli/runner.py`) | `if counts["skipped"] and False:` disables the skipped check. Remove `and False`. | `no gathered examples are available to verify the function body`; `synthesis65 list grammar needs one-parameter simple function`; `keyword operator fallback needs a simple two-argument function` | `_try_example_repair` -> `_try_multi_statement_repair`. The test asserts on `call(...)["status"]`, so the example gatherer gets 0 examples. Stop before candidate: no matching example. | Example extraction from subscripted call results or richer assertion parsing. |
| G29 `selfdev_supervisor97.day` (`naroth/selfdev_supervisor97.py`) | `strftime("%Y/%m/%d")` uses slashes. Change the format string to `%Y-%m-%d`. | `planner step budget exhausted`; `no safe candidate expression matched the available examples within the step budget`; `no supported synthesis65 list wording matched the target function`; `keyword operator fallback needs a simple two-argument function` | `_try_example_repair` -> `_expression_candidates` used all 3 primary steps. No candidate edits a string literal inside the `strftime` call. Stop: step budget in `native_planner.py`. | String-literal repair inside call arguments. |
| G30 `selfdev_review97.oid` (`naroth/selfdev_review97.py`) | Regex `[A-Fa-f0-9]{40}` accepts uppercase. Change to `[a-f0-9]{40}`. | `planner step budget exhausted`; `no safe candidate expression matched the available examples within the step budget`; `no supported synthesis65 list wording matched the target function`; `keyword operator fallback needs a simple two-argument function` | `_try_example_repair` -> `_expression_candidates` used all 3 primary steps. The examples are only `True`/`False`; no candidate edits the regex string. Stop: step budget in `native_planner.py`. | String/regex literal repair inside call arguments. |

## Grouped causes, ranked by rows per fix

| Rank | Shared cause | Rows | Count | One capability that would fix the group |
|------|--------------|------|-------|-----------------------------------------|
| 1 | Call-expression repair candidate coverage | G16, G17, G21, G24, G29, G30 | 6 | Extend `_expression_candidates` in `native_planner.py` to propose call-expression edits: add/change keywords, change callee attributes, wrap arguments with validated helpers, build helper/generator sums, and edit string/regex arguments. |
| 2 | Multi-statement body grammar and shape support | G13, G18, G19, G22, G23 | 5 | Extend `code_gate69.validate_function` and the `native_planner.py` multi-statement shape detectors to accept these bodies and generate candidates. |
| 3 | Example gathering from tests | G25, G27 | 2 | Extend `_repo_examples` in `native_planner.py` to extract examples from loop assertions and subscripted call results. |
| 4 | Keyword-only signature gate | G15, G26 | 2 | Extend `_simple_params` and the call/example matching to accept keyword-only parameters. |

No refused row had ambiguous examples. Each has 0, 1, or 2 gathered examples; no conflict was reported.

## First pick

Pick **call-expression repair candidate coverage** (rank 1).

- It fixes the most rows: **6 of 15**.
- All 6 stop in the same place: `_try_example_repair` -> `_expression_candidates`, after 3 of 3 primary steps.
- It does not need a function-grammar rewrite or a signature change.
- Rows left refused after this pick: **G13, G15, G18, G19, G22, G23, G25, G26, G27** (9 rows).

Caveat: the 6 rows need different candidate kinds inside that one function. If only one candidate kind is added (for example, only string literals), fewer than 6 rows will be fixed.

## What I proved

- The 15 rows are exactly the `planner_failed` rows in `r128_probe_5ce927b1_raw.json` (G13, G15, G16, G17, G18, G19, G21, G22, G23, G24, G25, G26, G27, G29, G30).
- The refusal phrases above are copied from each row's `report.planner.summary`.
- The stop points above come from the planner summaries plus source inspection of `naroth/naroth_cli/native_planner.py`, `naroth/code_gate69.py`, and the target functions.
- G19 passes `code_gate69.validate_function` but all shape detectors return `None`. G13, G18, G22, and G23 fail `validate_function`. G21 and G24 validate their helpers but the expression candidate generator does not propose the helper-based edits.

## Unproven

- No planner code was changed for this card. The grouped row counts are estimates from the current stop points, not measured fixes.
- Extending one candidate family may not fix every row in its group. In particular, the first pick needs several call-expression candidate families.
- G19 may need both a new multi-statement shape and support for `fullmatch`; G23 may need helper validation support as well as a body shape.
- G25 and G27 may still need task-text or example-shape handling after example extraction is widened.
- G15 and G26 may still hit body-shape or example-shape limits after keyword-only signatures are accepted.
