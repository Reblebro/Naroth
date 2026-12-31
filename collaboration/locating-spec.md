# Locating spec for the 16 defect rows

Line numbers are from each row's defect branch: set two at `6715cafc02fda1d3b61cd5bec9c4fd8c14fea6b7`, set one at `9cafb8fd5f4ec5b261e8160990a2a2f355089be9`. On head `1c2f1ad8`, three set-one lines have shifted: `config.load_task_plan` is line 195, `gap_discovery._compare_literals` is line 891, and `runner.evidence_label` is line 181.

## Set two

### 1. `s2_levels_resolve_budgets` — `naroth_cli/levels.py` — `resolve_budgets`
1. Row: `s2_levels_resolve_budgets`; module: `naroth_cli/levels.py`; function: `resolve_budgets`.
2. Defect line 63: `if type(test_timeout) is not int or not 1 <= test_timeout < spec.timeout_cap:`
3. Expression: `"1 <= test_timeout < spec.timeout_cap"`
4. Pointer: test line 25 checks `budgets["test_timeout"] == 60` after passing `test_timeout=60`; the traceback points to `levels.py` line 64 and the error says the range is 1 to 60.
5. Fix: before `"1 <= test_timeout < spec.timeout_cap"`; after `"1 <= test_timeout <= spec.timeout_cap"`.
- Exam result: PASS — own test passed after the one-line fix.

### 2. `s2_undo_command__history_too_old` — `naroth_cli/undo_command.py` — `_history_too_old`
1. Row: `s2_undo_command__history_too_old`; module: `naroth_cli/undo_command.py`; function: `_history_too_old`.
2. Defect line 13: `if isinstance(changed, (list, tuple)) and any(str(item) for item in changed):`
3. Expression: `"any(str(item) for item in changed)"`
4. Pointer: no product line in the traceback; test line 32 passes `changed: ["   "]` and expects `False`. The signature `_history_too_old(session) -> bool` has no docstring.
5. Fix: before `"any(str(item) for item in changed)"`; after `"any(str(item).strip() for item in changed)"`.
- Exam result: PASS — own test passed after the one-line fix.

### 3. `s2_repo_has_protected_path` — `naroth_cli/repo.py` — `has_protected_path` (helper `_protected_part`)
1. Row: `s2_repo_has_protected_path`; module: `naroth_cli/repo.py`; function: `has_protected_path` (defect is in helper `_protected_part`).
2. Defect line 74: `low = part`
3. Expression: `"part"`
4. Pointer: no product line in the traceback; test line 35 passes `".ENV"` and expects `True`. The docstring says "any path component is a protected secret or key name"; helper signature is `_protected_part(part: str) -> bool`.
5. Fix: before `"part"`; after `"part.lower()"`.
- Exam result: PASS — own test passed after the one-line fix.

### 4. `s2_presenter_SessionPresenter.__init__` — `naroth_cli/presenter.py` — `SessionPresenter.__init__`
1. Row: `s2_presenter_SessionPresenter.__init__`; module: `naroth_cli/presenter.py`; function: `SessionPresenter.__init__`.
2. Defect line 45: `self.frame_interval = max(0.001, int(frame_interval))`
3. Expression: `"int(frame_interval)"`
4. Pointer: no product line in the traceback; test line 39 checks `p.frame_interval == 0.5` after passing `frame_interval=0.5`. The signature declares `frame_interval: float = 0.08`; the class docstring says it drives progress output.
5. Fix: before `"int(frame_interval)"`; after `"float(frame_interval)"`.
- Exam result: PASS — own test passed after the one-line fix.

### 5. `s2_selfdev__goal_key` — `naroth_cli/selfdev.py` — `_goal_key`
1. Row: `s2_selfdev__goal_key`; module: `naroth_cli/selfdev.py`; function: `_goal_key`.
2. Defect line 930: `return " ".join(kept)`
3. Expression: `"\" \".join(kept)"`
4. Pointer: no product line in the traceback; test line 42 passes `"fix beta alpha"` and expects `"alpha beta"`. The docstring says "Normalize a goal so reworded prompts for the same change share a task."
5. Fix: before `"\" \".join(kept)"`; after `"\" \".join(sorted(kept))"`.
- Exam result: PASS — own test passed after the one-line fix.

### 6. `s2_symbol_graph__clean_pair` — `naroth_cli/symbol_graph.py` — `_clean_pair`
1. Row: `s2_symbol_graph__clean_pair`; module: `naroth_cli/symbol_graph.py`; function: `_clean_pair`.
2. Defect line 77: `if module_text is None or function_text is None:`
3. Expression: `"module_text is None or function_text is None"`
4. Pointer: no product line in the traceback; test line 45 passes `("   ", "fn")` and expects `None`. The signature is `_clean_pair(module, function) -> tuple[str, str] | None`; it has no docstring.
5. Fix: before `"module_text is None or function_text is None"`; after `"not module_text or not function_text"`.
- Exam result: PASS — own test passed after the one-line fix.

### 7. `s2_repo_format__arguments_body` — `naroth_cli/repo_format.py` — `_arguments_body`
1. Row: `s2_repo_format__arguments_body`; module: `naroth_cli/repo_format.py`; function: `_arguments_body`.
2. Defect line 386: `noun = "arguments"`
3. Expression: `"\"arguments\""`
4. Pointer: no product line in the traceback; test line 51 checks the body contains `"takes 1 argument:"` for one parameter. The signature is `_arguments_body(item: dict) -> str`; it has no docstring.
5. Fix: before `"\"arguments\""`; after `"\"argument\" if len(params) == 1 else \"arguments\""`.
- Exam result: PASS — own test passed after the one-line fix.

### 8. `s2_voice_approve_paths_line` — `naroth_cli/voice.py` — `approve_paths_line`
1. Row: `s2_voice_approve_paths_line`; module: `naroth_cli/voice.py`; function: `approve_paths_line`.
2. Defect line 1554: `if text:`
3. Expression: `"if text:"`
4. Pointer: no product line in the traceback; test line 55 passes `["a.py", "a.py"]` and expects `"Exact path that will change: a.py."`. The docstring says "Return the exact path line shown before the approval question."
5. Fix: before `"if text:"`; after `"if text and text not in cleaned:"`.
- Exam result: PASS — own test passed after the one-line fix.

## Set one

### 9. `s1_config_load_task_plan` — `naroth_cli/config.py` — `load_task_plan`
1. Row: `s1_config_load_task_plan`; module: `naroth_cli/config.py`; function: `load_task_plan`.
2. Defect line 193: `def load_task_plan(path: Path, *, edit_budget: int = 1) -> dict:`
3. Expression: `"edit_budget: int = 1"`
4. Pointer: test line 39 expects `len(plan["edits"]) == 2`; the traceback points to `config.py` line 215 and the error says "1 to 1 edits". The docstring says the schema default is the MAX budget.
5. Fix: before `"edit_budget: int = 1"`; after `"edit_budget: int = MAX_EDITS"`.
- Exam result: PASS — own test passed after the one-line fix.

### 10. `s1_gap_discovery__compare_literals` — `naroth_cli/gap_discovery.py` — `_compare_literals`
1. Row: `s1_gap_discovery__compare_literals`; module: `naroth_cli/gap_discovery.py`; function: `_compare_literals`.
2. Defect line 866: `return left <= right` (the `ast.Lt` branch; the `ast.LtE` branch at line 868 keeps `return left <= right`).
3. Expression: `"left <= right"`
4. Pointer: no product line in the traceback; test line 42 calls `_compare_literals(2, ast.Lt(), 2)` and expects `False`. The docstring says "Return the truth value of one literal comparison, or None."
5. Fix: before `"left <= right"`; after `"left < right"`.
- Exam result: PASS — own test passed after the one-line fix.

### 11. `s1_skills_is_test_file` — `naroth_cli/skills.py` — `is_test_file`
1. Row: `s1_skills_is_test_file`; module: `naroth_cli/skills.py`; function: `is_test_file`.
2. Defect line 98: `if any(part in _TEST_DIR_NAMES for part in parts[:1]):`
3. Expression: `"parts[:1]"`
4. Pointer: no product line in the traceback; test line 45 passes `"src/tests/foo.py"` and expects `True`. The docstring says "Return True when path names a test file by name or directory."
5. Fix: before `"parts[:1]"`; after `"parts[:-1]"`.
- Exam result: PASS — own test passed after the one-line fix.

### 12. `s1_runner_evidence_label` — `naroth_cli/runner.py` — `evidence_label`
1. Row: `s1_runner_evidence_label`; module: `naroth_cli/runner.py`; function: `evidence_label`.
2. Defect line 75: `label = record.get("evidence_label")`
3. Expression: `"record.get(\"evidence_label\")"`
4. Pointer: no product line in the traceback; test line 48 passes `{"evidence": PASS_VERIFIED}` and expects `PASS_VERIFIED`. The docstring says it returns the evidence label carried by a receipt, report, or record.
5. Fix: before `"record.get(\"evidence_label\")"`; after `"record.get(\"evidence\")"`.
- Exam result: PASS — own test passed after the one-line fix.

### 13. `s1_full_access_resolve_external_path` — `naroth_cli/full_access.py` — `resolve_external_path`
1. Row: `s1_full_access_resolve_external_path`; module: `naroth_cli/full_access.py`; function: `resolve_external_path`.
2. Defect line 68: `raise TypeError("invalid path")`
3. Expression: `"TypeError(\"invalid path\")"`
4. Pointer: test line 51 expects `ValueError` for `"\0"`; the traceback points to `full_access.py` line 68. The docstring says it "Raises ValueError for invalid paths".
5. Fix: before `"TypeError(\"invalid path\")"`; after `"ValueError(\"invalid path\")"`.
- Exam result: PASS — own test passed after the one-line fix.

### 14. `s1_theme_spinner_enabled` — `naroth_cli/theme.py` — `spinner_enabled`
1. Row: `s1_theme_spinner_enabled`; module: `naroth_cli/theme.py`; function: `spinner_enabled`.
2. Defect lines 526-527: the guard `if plain or not color:` / `return False` is deleted; the defect branch continues at line 526 with `environment = os.environ if env is None else env`.
3. Expression: `"if plain or not color: return False"`
4. Pointer: no product line in the traceback; test line 63 passes `color=False` and `env={}` and expects `False`. The docstring says "Enable the progress spinner only on a color TTY outside plain mode."
5. Fix: before the guard is absent; after restore `if plain or not color:` followed by `return False`.
- Exam result: PASS — own test passed after the one-line fix.

### 15. `s1_repo_scan__path_boundaries` — `naroth_cli/repo_scan.py` — `_path_boundaries`
1. Row: `s1_repo_scan__path_boundaries`; module: `naroth_cli/repo_scan.py`; function: `_path_boundaries`.
2. Defect line 413: `if start >= 0 and text[start - 1] in path_chars:`
3. Expression: `"start >= 0"`
4. Pointer: no product line in the traceback; test line 66 calls `_path_boundaries("a/b.py", 0, 6)` and expects `True`. The docstring says "Return True when [start, end) is a whole path token in text."
5. Fix: before `"start >= 0"`; after `"start > 0"`.
- Exam result: PASS — own test passed after the one-line fix.

### 16. `s1_session_resume_repo_number_token` — `naroth_cli/session_resume.py` — `repo_number_token`
1. Row: `s1_session_resume_repo_number_token`; module: `naroth_cli/session_resume.py`; function: `repo_number_token`.
2. Defect line 1300: `return ""`
3. Expression: `"return \"\""`
4. Pointer: no product line in the traceback; test line 69 passes `"path/to/repo"` and expects `None`. The docstring says "Return a signed integer token for /repo NUMBER, or None for a path."
5. Fix: before `"return \"\""`; after `"return None"`.
- Exam result: PASS — own test passed after the one-line fix.

## Five inputs a planner already has
1. The test source line at the failing assertion: the function call, literal arguments, and expected value.
2. The failure record: failing assertion text, exception message, traceback line, and any recorded failing example.
3. The target function signature and docstring from the module source.
4. The target function body and AST: the return statement, guards, comparisons, and neighbouring expressions.
5. Existing repository test calls and call sites for the same function with constant arguments and expected outputs.

## Exam summary
- Set two: 8 of 8 tests passed after applying the spec's one-line fixes to one scratch copy of `work/holdout-defects-2` at `6715cafc`.
- Set one: 8 of 8 tests passed after applying the spec's one-line fixes to one scratch copy of `work/holdout-defects` at `9cafb8fd`.
- Rows that stayed red: 0.
