# Self-development defect set five

Four fair rows. No void rows.

- Row: `voice_path_text_truncation_limit`
  - File: `naroth/naroth_cli/voice.py`
  - Test file: `naroth/tests/test_selfdev_defect_set_five.py`
  - One-line edit: `return " ".join(text.split())[:120]` -> `return " ".join(text.split())[:240]`
  - CLI start result: starts (`status: planner_failed`, task-level error, not an entry error)

- Row: `literal_provenance_format_path_tab_split`
  - File: `naroth/naroth_cli/literal_provenance.py`
  - Test file: `naroth/tests/test_selfdev_defect_set_five.py`
  - One-line edit: `value = value.strip().split(" ", 1)[0]` -> `value = value.strip().split("\t", 1)[0]`
  - CLI start result: starts (`status: planner_failed`, task-level error, not an entry error)

- Row: `repo_scan_clean_path_token_quote_strip`
  - File: `naroth/naroth_cli/repo_scan.py`
  - Test file: `naroth/tests/test_selfdev_defect_set_five.py`
  - One-line edit: `token = token.strip("\"'`<>()")` -> `token = token.strip("\"'`<>()[]{}")`
  - CLI start result: starts (`status: planner_failed`, task-level error, not an entry error)

- Row: `literal_provenance_format_path_minimum_length`
  - File: `naroth/naroth_cli/literal_provenance.py`
  - Test file: `naroth/tests/test_selfdev_defect_set_five.py`
  - One-line edit: `if value.startswith('"') and value.endswith('"') and len(value) >= 5:` -> `if value.startswith('"') and value.endswith('"') and len(value) >= 2:`
  - CLI start result: starts (`status: planner_failed`, task-level error, not an entry error)
