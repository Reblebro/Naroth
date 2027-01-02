# Self-development defect set six

Six fair rows. No void rows.

- Row: `theme_terminal_reflow_default_on`
  - File: `naroth/naroth_cli/theme.py`
  - Test file: `naroth/tests/test_selfdev_defect_set_six.py`
  - One-line edit: `    return True` -> `    return False`
  - CLI start result: starts (`status: planner_failed`, task-level error, not an entry error)

- Row: `skills_normalize_path_length_limit`
  - File: `naroth/naroth_cli/skills.py`
  - Test file: `naroth/tests/test_selfdev_defect_set_six.py`
  - One-line edit: `    if not text or "\\x00" in text or len(text) > 300:` -> `    if not text or "\\x00" in text or len(text) >= 300:`
  - CLI start result: starts (`status: planner_failed`, task-level error, not an entry error)

- Row: `config_read_regular_exact_limit`
  - File: `naroth/naroth_cli/config.py`
  - Test file: `naroth/tests/test_selfdev_defect_set_six.py`
  - One-line edit: `    if len(raw) > limit:` -> `    if len(raw) >= limit:`
  - CLI start result: starts (`status: planner_failed`, task-level error, not an entry error)

- Row: `repo_clip_default_budget`
  - File: `naroth/naroth_cli/repo.py`
  - Test file: `naroth/tests/test_selfdev_defect_set_six.py`
  - One-line edit: `def clip(text: str, n: int = MAX_OUTPUT) -> str:` -> `def clip(text: str, n: int = 0) -> str:`
  - CLI start result: starts (`status: planner_failed`, task-level error, not an entry error)

- Row: `discovery_context_test_file_suffix`
  - File: `naroth/naroth_cli/discovery_context.py`
  - Test file: `naroth/tests/test_selfdev_defect_set_six.py`
  - One-line edit: `        or base.endswith("_test.py")` -> `        or base.endswith("_tests.py")`
  - CLI start result: starts (`status: planner_failed`, task-level error, not an entry error)

- Row: `selfdev_receipt_protected_tests_suffix`
  - File: `naroth/naroth_cli/selfdev_receipt.py`
  - Test file: `naroth/tests/test_selfdev_defect_set_six.py`
  - One-line edit: `    if name.startswith("test_") or name.endswith("_tests.py"):` -> `    if name.startswith("test_") or name.endswith("_test.py"):`
  - CLI start result: starts (`status: planner_failed`, task-level error, not an entry error)
PYEOF