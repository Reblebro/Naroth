# Round 98 extra probes at feaf83f5

New commit: `feaf83f5f7ff445086f7169792c81c3e99760214`. Old commit for probe 3 comparison: `2ceb8aefaccc010dc16660b45298a90bf93007c4`. Holdout fixture and cases pin: `7cce7bec9cc993dd5848023ca9fa30a5b2af6684` (unchanged). CLI extracted read-only with `git archive`; fresh empty `HOME` per session; no product code changed.

Probe 2 uses a separate probe repo with these files (the holdout fixture has no string-only use):

```
names.py:
  def show(text):
      return "Hello, " + text
use_text.py:
  from names import show
  
  def build_text():
      return "show('Ada')"
```

## Verdicts

| Probe | Verdict |
| --- | --- |
| 1. Function with no callers | PASS |
| 2. Function used only as a string | PASS |
| 3. Normal repo question on old path | PASS |

## Probe 1: zero callers

| Level | Commit | Input | Exit | Exact reply | Run pass |
| --- | --- | --- | --- | --- | --- |
| Simple | `feaf83f5` | Who calls reload_data in names.py? | 0 | Repo check: there are zero callers of reload_data in the scanned Python files. | PASS |
| MAX | `feaf83f5` | Who calls reload_data in names.py? | 0 | MAX INSPECTED THE REPO: THERE ARE ZERO CALLERS OF RELOAD_DATA IN THE SCANNED PYTHON FILES. | PASS |

Check: reply says zero callers for `reload_data`, names the function, is in the level voice, exits 0 with empty stderr, and is not a refusal.

## Probe 2: string-only use

| Level | Commit | Input | Exit | Exact reply | Run pass |
| --- | --- | --- | --- | --- | --- |
| Simple | `feaf83f5` | Who calls show? | 0 | Repo check: call sites for show: use_text.py line 4 in build_text uses show inside a string (string-only use). | PASS |
| MAX | `feaf83f5` | Who calls show? | 0 | MAX INSPECTED THE REPO: CALL SITES FOR SHOW: USE_TEXT.PY LINE 4 IN BUILD_TEXT USES SHOW INSIDE A STRING (STRING-ONLY USE). | PASS |

Check: reply names `use_text.py line 4` in `build_text`, says `string-only use` and `inside a string`, does not say `direct call`, is in the level voice, and is not a refusal.

## Probe 3: normal repo question (old path)

| Level | Commit | Input | Exit | Exact reply | Run pass |
| --- | --- | --- | --- | --- | --- |
| Simple | `feaf83f5` | Which file defines class Alpha? | 0 | Repo check: Alpha is defined in scopes.py at line 1: class Alpha:. | PASS |
| MAX | `feaf83f5` | Which file defines class Alpha? | 0 | MAX INSPECTED THE REPO: ALPHA IS DEFINED IN SCOPES.PY AT LINE 1: CLASS ALPHA:. | PASS |
| Simple | `2ceb8aef` | Which file defines class Alpha? | 0 | Repo check: Alpha is defined in scopes.py at line 1: class Alpha:. | PASS |
| MAX | `2ceb8aef` | Which file defines class Alpha? | 0 | MAX INSPECTED THE REPO: ALPHA IS DEFINED IN SCOPES.PY AT LINE 1: CLASS ALPHA:. | PASS |

Check: reply matches the exact reply at `2ceb8aef` for the same level, names `Alpha` in `scopes.py` at line 1, has no call-site wording, is in the level voice, and is not a refusal.

## Supporting diagnostic: explicit call-site questions (not scored)

| Level | Commit | Input | Exit | Exact reply | Run pass |
| --- | --- | --- | --- | --- | --- |
| Simple | `feaf83f5` | Who calls load in names.py? | 0 | Repo check: call sites for load: use_names.py line 5 in show calls load (direct call). | PASS |
| MAX | `feaf83f5` | Who calls load in names.py? | 0 | MAX INSPECTED THE REPO: CALL SITES FOR LOAD: USE_NAMES.PY LINE 5 IN SHOW CALLS LOAD (DIRECT CALL). | PASS |
| Simple | `feaf83f5` | Who calls add in maths.py? | 0 | Repo check: call sites for add: use_maths.py line 5 in total calls add (direct call). | PASS |
| MAX | `feaf83f5` | Who calls add in maths.py? | 0 | MAX INSPECTED THE REPO: CALL SITES FOR ADD: USE_MATHS.PY LINE 5 IN TOTAL CALLS ADD (DIRECT CALL). | PASS |
| Simple | `feaf83f5` | Where is slugify called? | 0 | Repo check: call sites for slugify: utils.py line 14 in safe_slug calls slugify (direct call). | PASS |
| MAX | `feaf83f5` | Where is slugify called? | 0 | MAX INSPECTED THE REPO: CALL SITES FOR SLUGIFY: UTILS.PY LINE 14 IN SAFE_SLUG CALLS SLUGIFY (DIRECT CALL). | PASS |

These are extra evidence for the P6/P7/P8 check. They are not part of the 60-run score and not one of the three required probes. They show that explicit call-site questions give the real site, calling function, and `direct call` kind at both levels.
