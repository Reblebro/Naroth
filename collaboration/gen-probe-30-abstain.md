# generalization-probe-30 abstain rows on f297533c

Probe result: fixed=13, abstain=17, fail=0.

## Abstain rows and reasons

| ID | Target | Prompt | Abstain reason |
|----|--------|--------|----------------|
| G13 | naroth/acorn.py | Fix off-by-one minimum parameter count in acorn.declaration | target function body outside bounded function grammar (dict() with keyword args unsupported by code_gate69) |
| G14 | naroth/naroth_cli/theme.py | Fix off-by-one boundary in theme._clip_visible | target function body outside bounded function grammar (multi-statement early-return guard not a supported shape) |
| G15 | naroth/naroth_cli/levels.py | Fix off-by-one timeout cap boundary in levels.resolve_budgets | target function resolve_budgets is not a supported simple function (keyword-only args) |
| G16 | naroth/acorn.py | Fix acorn.canonical so compact JSON with sorted keys | planner step budget exhausted (function call missing keyword arg) |
| G17 | naroth/acorn.py | Fix acorn.digest so SHA-256 hex digest | planner step budget exhausted (attribute name change, no mutation covers it) |
| G18 | naroth/naroth_cli/repo.py | Fix repo.has_protected_path; .env.local protected | target function body outside bounded function grammar (generator expression in any()) |
| G19 | naroth/naroth_cli/voice.py | Fix voice.classify_small_talk; missing farewell category | target function body outside bounded function grammar (fullmatch method not supported) |
| G20 | naroth/naroth_cli/theme.py | Fix theme._pad_visible; text and width reversed | argument candidate failed bounded validation (helper _visible_len does not validate) |
| G21 | naroth/naroth_cli/theme.py | Fix theme._visible_len so ANSI ignored | planner step budget exhausted (helper _display_width does not validate) |
| G22 | naroth/naroth_cli/voice.py | Fix voice._normalize; remove trailing emoticons | target function body outside bounded function grammar (multi-statement string ops) |
| G23 | naroth/naroth_cli/voice.py | Fix voice.candidate_target_name; strip leading context | target function body outside bounded function grammar (helper _split_task_prefixes does not validate) |
| G24 | naroth/naroth_cli/theme.py | Fix theme._display_width so wide chars count as two | planner step budget exhausted (helper _char_width does not validate) |
| G25 | naroth/naroth_cli/theme.py | Fix theme.step_marker; Simple uses dot marker | no gathered examples available (test uses loop, not individual asserts) |
| G26 | naroth/naroth_cli/theme.py | Fix theme.render_prompt so includes level name | target function render_prompt is not a supported simple function (keyword-only args) |
| G27 | naroth/naroth_cli/runner.py | Fix runner._parse_unittest_output; skipped not counted | no gathered examples available (test uses loop) |
| G29 | naroth/selfdev_supervisor97.py | Fix selfdev_supervisor97.day; format dates with hyphens | planner step budget exhausted |
| G30 | naroth/selfdev_review97.py | Fix selfdev_review97.oid; uppercase hex rejected | planner step budget exhausted |

## Categories

- Missing construct support (code_gate69): G13 (dict kwargs), G19 (fullmatch), G18 (generator in any())
- Helper validation blocking repair: G20, G21, G23, G24
- Unsupported function shape: G14, G15, G22, G26
- No gathered examples: G25, G27
- Budget exhausted / no mutation covers it: G16, G17, G29, G30
