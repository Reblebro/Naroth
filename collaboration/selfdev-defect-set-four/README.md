# Self-development defect set four

Three new defect rows. Each row is one small real defect in one product file.

- Row `repo_relpath_absolute_path_guard`
  - Product file: `naroth/naroth_cli/repo.py`
  - Bug kind: inverted boolean condition in path validation
  - Fair: the test checks path handling behaviour with a relative path, not a source literal.

- Row `skills_normalize_path_traversal_guard`
  - Product file: `naroth/naroth_cli/skills.py`
  - Bug kind: wrong quantifier in traversal check
  - Fair: the test checks that a parent-traversal path is rejected, not a source literal.

- Row `core_validate_task_text_type_guard`
  - Product file: `naroth/naroth_cli/core.py`
  - Bug kind: inverted type guard
  - Fair: the test checks that valid task text is returned stripped, not a source literal.
