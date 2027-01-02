# Self-development defect set four

Three fair rows. Two earlier rows are void and are recorded below.

Fair rows:
- Row `skills_normalize_path_traversal_guard`
  - Product file: `naroth/naroth_cli/skills.py`
  - Bug kind: wrong quantifier in traversal check
  - Fair: the test checks that a parent-traversal path is rejected, not a source literal.

- Row `repo_format_is_there_symbol_name_case_flag`
  - Product file: `naroth/naroth_cli/repo_format.py`
  - Bug kind: wrong regex flag
  - Fair: the test checks mixed-case symbol-question handling, not a source literal.

- Row `full_access_has_symlink_component_result`
  - Product file: `naroth/naroth_cli/full_access.py`
  - Bug kind: inverted boolean return
  - Fair: the test checks symlink detection behaviour, not a source literal.

Void rows:
- Row `core_validate_task_text_type_guard` — void.
  - Error hit: `naroth: error: --task must be nonempty text`
  - Why: the defect is on the task validation entry point, so every task is refused and no run can start.

- Row `repo_relpath_absolute_path_guard` — void.
  - Error hit: `status error`, `error: invalid or protected path '.naroth.json': relative path required`
  - Why: `repo.relpath` sits on the startup path that reads `.naroth.json`, so no run can start.
