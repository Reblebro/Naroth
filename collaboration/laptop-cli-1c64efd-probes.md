# Round 99 extra probes at 1c64efd

New commit: `1c64efd22d09567d406cbcfe2d991a13e36972be`. Old commit for probe 2 comparison: `feaf83f5f7ff445086f7169792c81c3e99760214`. Holdout fixture and cases pin: `7cce7bec9cc993dd5848023ca9fa30a5b2af6684` (unchanged). CLI extracted read-only with `git archive`; fresh empty `HOME` per session; no product code changed.

## Verdicts

| Probe | Verdict |
| --- | --- |
| 1. Pronoun call-site question with no earlier function | PASS |
| 2. Class topic then pronoun call-site question | PASS |
| 3. Newer function wins | PASS |
| 4. Level change clears memory | PASS |

## Probe 1: fresh session, no earlier function

| Level | Commit | Input | Exit | Exact reply | Run pass |
| --- | --- | --- | --- | --- | --- |
| Simple | `1c64efd2` | Where is it called? | 0 | I don't know that from the repo or a real run, and I won't guess. | PASS |
| MAX | `1c64efd2` | Where is it called? | 0 | MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. | PASS |

Check: reply refuses or asks which function, names no caller, is in the level voice, exits 0, has empty stderr.

## Probe 2: class topic then pronoun question

| Level | Commit | Input | Exit | Exact reply | Run pass |
| --- | --- | --- | --- | --- | --- |
| Simple | `1c64efd2` | Which file defines class Alpha? / Where is it called? | 0 | Repo check: Alpha is defined in scopes.py at line 1: class Alpha:. / I don't know that from the repo or a real run, and I won't guess. | PASS |
| MAX | `1c64efd2` | Which file defines class Alpha? / Where is it called? | 0 | MAX INSPECTED THE REPO: ALPHA IS DEFINED IN SCOPES.PY AT LINE 1: CLASS ALPHA:. / MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. | PASS |
| Simple | `feaf83f5` | Which file defines class Alpha? / Where is it called? | 0 | Repo check: Alpha is defined in scopes.py at line 1: class Alpha:. / I don't know that from the repo or a real run, and I won't guess. | PASS |
| MAX | `feaf83f5` | Which file defines class Alpha? / Where is it called? | 0 | MAX INSPECTED THE REPO: ALPHA IS DEFINED IN SCOPES.PY AT LINE 1: CLASS ALPHA:. / MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS. | PASS |

Check: first reply matches `feaf83f` exactly for the same level; second reply refuses or asks which function and names no caller; level voice holds; exits 0 with empty stderr.

## Probe 3: newer function wins

| Level | Commit | Input | Exit | Exact reply | Run pass |
| --- | --- | --- | --- | --- | --- |
| Simple | `1c64efd2` | Who calls load? / What does add return? / Where is that called? | 0 | Repo check: call sites for load: use_names.py line 5 in show calls load (direct call). / Repo check: add in maths.py at line 1 returns a + b. / Repo check: call sites for add: use_maths.py line 5 in total calls add (direct call). | PASS |
| MAX | `1c64efd2` | Who calls load? / What does add return? / Where is that called? | 0 | MAX INSPECTED THE REPO: CALL SITES FOR LOAD: USE_NAMES.PY LINE 5 IN SHOW CALLS LOAD (DIRECT CALL). / MAX INSPECTED THE REPO: ADD IN MATHS.PY AT LINE 1 RETURNS A + B. / MAX INSPECTED THE REPO: CALL SITES FOR ADD: USE_MATHS.PY LINE 5 IN TOTAL CALLS ADD (DIRECT CALL). | PASS |

Check: third reply names `use_maths.py line 5 in total`, calls `add`, and says `direct call`; it does not name `load`, `use_names.py`, or `show`.

## Probe 4: level change clears memory

| Level | Commit | Input | Exit | Exact reply | Run pass |
| --- | --- | --- | --- | --- | --- |
| Simple | `1c64efd2` | What does load return? / /level Super / Where is it called? | 0 | Repo check: load in names.py at line 1 returns 'alice'. / level: Super / No repo fact or real run backs that up, so I won't guess. | PASS |
| MAX | `1c64efd2` | What does load return? / /level Super / Where is it called? | 0 | MAX INSPECTED THE REPO: LOAD IN NAMES.PY AT LINE 1 RETURNS 'ALICE'. / level: Super / No repo fact or real run backs that up, so I won't guess. | PASS |

Check: after `/level Super`, the third reply declines or asks which function instead of naming `load` or its call site; the reply uses the Super voice.
