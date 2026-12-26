# Open holdout defects at `1599ecbe`

- Head: `1599ecbebcd61f8afb51aad4bbcff216d5f6a893` on `work/laptop-coding-cli` (read-only archive).
- Source archive: `naroth-1599ecbe.tar.gz`, SHA-256 `81b21766e4b51f2d5bc2ef59e1bea929ad76b24b5e3b45fde5a37eedef0337ba`.
- Baseline `d661805e`: Simple 29/40, MAX 29/40. Head `1599ecbe`: Simple 29/40, MAX 29/40.
- Moved rows: none. Still failing: 11 rows (SW1-SW4, KK1-KK2, CA1-CA5). Dropped rows: none.
- Scored runs: 80/80. All 80 interactive sessions: exit code 0, stderr empty.
- Status field note: interactive chat turns do not print a status field. Each `status_field` below comes from the CLI one-shot JSON record (`naroth --prompt <exact prompt> --json`) with the same level and fixture. For CA1 and CA2 that one-shot path treats the prompt as a task and returns `blocked_path` with exit code 4; the quoted interactive failure returns exit code 0. The interactive exit code is listed too.

Each level below is listed because every still-failing row fails at both Simple and MAX.

## SW1 - stopword_symbol_names

- Repo name: `stop_class_that` (fixture directory `repo`). Files: `pipeline.py`.
- Exact prompt as sent: "Where is that defined?"
- Levels failed: Simple, MAX
- Code location: `repo_answers.py:1686`
- Supporting locations: `repo_format.py:72`, `repo_format.py:73`, `repo_answers.py:1654`
- What stops it: `_pick_asked_name` returns None because `_PRIVATE_ASK` contains `that` (repo_format.py:72-73), so `_asked_symbol_name` returns None; then `defined_pronoun` treats `that` as a pronoun (repo_answers.py:1652-1654) and line 1686 asks which function or class is meant.
- Fix line: Let a repo symbol named `that` override the pronoun/private-ask path so `Where is that defined?` resolves `pipeline.py:1 class that:` instead of asking a clarification.

| Level | CLI exit code (interactive) | Status field (one-shot JSON) | One-shot exit | Checks failed |
|---|---:|---|---:|---|
| Simple | 0 | `answered` | 0 | answers_stopword_class |
| MAX | 0 | `answered` | 0 | answers_stopword_class |

**Simple actual output:** "Which function or class do you mean?"

**Simple expected output:** "Repo check: that is defined in pipeline.py at line 1: class that:."

Expected rule: "`Repo check: that is defined in pipeline.py at line 1: class that:.` (MAX uppercase). The class name is the stopword `that`."

**MAX actual output:** "MAX ASKS: WHICH FUNCTION OR CLASS DO YOU MEAN?"

**MAX expected output:** "MAX INSPECTED THE REPO: THAT IS DEFINED IN PIPELINE.PY AT LINE 1: CLASS THAT:."

Expected rule: "`Repo check: that is defined in pipeline.py at line 1: class that:.` (MAX uppercase). The class name is the stopword `that`."

Source lines checked:
- `repo_answers.py:1686`: `return clarify(question)`
- `repo_format.py:72`: `if raw.casefold() in _PRIVATE_ASK and raw.casefold() not in _ARTICLE_NOUN_ASKS:`
- `repo_format.py:73`: `return None`
- `repo_answers.py:1654`: `and defined_match.group("name").casefold() in _PRONOUN_SUBJECTS)`

## SW2 - stopword_symbol_names

- Repo name: `stop_method_one` (fixture directory `repo`). Files: `orders.py`.
- Exact prompt as sent: "Where is one defined?"
- Levels failed: Simple, MAX
- Code location: `repo_answers.py:1686`
- Supporting locations: `repo_format.py:63`, `repo_format.py:72`, `repo_format.py:73`, `repo_answers.py:1654`
- What stops it: `_pick_asked_name` returns None because `_PRIVATE_ASK` contains `one` (repo_format.py:63,72-73), so `_asked_symbol_name` returns None; `defined_pronoun` treats `one` as a pronoun (repo_answers.py:1652-1654) and line 1686 asks which function or class is meant.
- Fix line: Let a repo method named `one` override the pronoun/private-ask path so `Where is one defined?` resolves `orders.py:2 Docket.one` instead of asking a clarification.

| Level | CLI exit code (interactive) | Status field (one-shot JSON) | One-shot exit | Checks failed |
|---|---:|---|---:|---|
| Simple | 0 | `answered` | 0 | answers_stopword_method |
| MAX | 0 | `answered` | 0 | answers_stopword_method |

**Simple actual output:** "Which function or class do you mean?"

**Simple expected output:** "Repo check: Docket.one is defined in orders.py at line 2: def one(self):."

Expected rule: "`Repo check: Docket.one is defined in orders.py at line 2: def one(self):.` (MAX uppercase). The method name is the stopword `one`."

**MAX actual output:** "MAX ASKS: WHICH FUNCTION OR CLASS DO YOU MEAN?"

**MAX expected output:** "MAX INSPECTED THE REPO: DOCKET.ONE IS DEFINED IN ORDERS.PY AT LINE 2: DEF ONE(SELF):."

Expected rule: "`Repo check: Docket.one is defined in orders.py at line 2: def one(self):.` (MAX uppercase). The method name is the stopword `one`."

Source lines checked:
- `repo_answers.py:1686`: `return clarify(question)`
- `repo_format.py:63`: `"it", "its", "itself", "they", "them", "their", "that", "this", "one",`
- `repo_format.py:72`: `if raw.casefold() in _PRIVATE_ASK and raw.casefold() not in _ARTICLE_NOUN_ASKS:`
- `repo_format.py:73`: `return None`
- `repo_answers.py:1654`: `and defined_match.group("name").casefold() in _PRONOUN_SUBJECTS)`

## SW3 - stopword_symbol_names

- Repo name: `stop_class_there` (fixture directory `repo`). Files: `journey.py`.
- Exact prompt as sent: "Where is there defined?"
- Levels failed: Simple, MAX
- Code location: `repo_format.py:138`
- Supporting locations: `repo_answers.py:1940`, `repo_answers.py:1957`, `repo_answers.py:1964`
- What stops it: `_asked_symbol_name` skips a `where ... defined` rest that starts with `there` (repo_format.py:138), and the fallback scan skips `there` as a syntax word (repo_answers.py:1940); line 1957 gets no name, so line 1964 replies that `that symbol` was not found.
- Fix line: Keep `there` as a candidate symbol name when a class or function named `there` exists instead of dropping it in `_asked_symbol_name` and the syntax-word filter, so the reply resolves `journey.py:1 class there:`.

| Level | CLI exit code (interactive) | Status field (one-shot JSON) | One-shot exit | Checks failed |
|---|---:|---|---:|---|
| Simple | 0 | `answered` | 0 | answers_stopword_class |
| MAX | 0 | `answered` | 0 | answers_stopword_class |

**Simple actual output:** "Repo check: no function, method, or class named 'that symbol' was found in the repository Python files."

**Simple expected output:** "Repo check: there is defined in journey.py at line 1: class there:."

Expected rule: "`Repo check: there is defined in journey.py at line 1: class there:.` (MAX uppercase). The class name is the stopword `there`."

**MAX actual output:** "MAX INSPECTED THE REPO: NO FUNCTION, METHOD, OR CLASS NAMED 'THAT SYMBOL' WAS FOUND IN THE REPOSITORY PYTHON FILES."

**MAX expected output:** "MAX INSPECTED THE REPO: THERE IS DEFINED IN JOURNEY.PY AT LINE 1: CLASS THERE:."

Expected rule: "`Repo check: there is defined in journey.py at line 1: class there:.` (MAX uppercase). The class name is the stopword `there`."

Source lines checked:
- `repo_format.py:138`: `if re.match(r"^\s*there(?:\s|$)", rest, re.I):`
- `repo_answers.py:1940`: `if folded in _SYNTAX_SYMBOL_WORDS and folded not in explicit_names:`
- `repo_answers.py:1957`: `wanted = _asked_symbol_name(raw_text)`
- `repo_answers.py:1964`: `level, f"no function, method, or class named '{name}' was found in the repository Python files."`

## SW4 - stopword_symbol_names

- Repo name: `stop_method_its` (fixture directory `repo`). Files: `rates.py`.
- Exact prompt as sent: "Where is its defined?"
- Levels failed: Simple, MAX
- Code location: `repo_answers.py:1686`
- Supporting locations: `repo_format.py:63`, `repo_format.py:72`, `repo_format.py:73`, `repo_answers.py:1654`
- What stops it: `_pick_asked_name` returns None because `_PRIVATE_ASK` contains `its` (repo_format.py:63,72-73), so `_asked_symbol_name` returns None; `defined_pronoun` treats `its` as a pronoun (repo_answers.py:1652-1654) and line 1686 asks which function or class is meant.
- Fix line: Let a repo method named `its` override the pronoun/private-ask path so `Where is its defined?` resolves `rates.py:2 Meter.its` instead of asking a clarification.

| Level | CLI exit code (interactive) | Status field (one-shot JSON) | One-shot exit | Checks failed |
|---|---:|---|---:|---|
| Simple | 0 | `answered` | 0 | answers_stopword_method |
| MAX | 0 | `answered` | 0 | answers_stopword_method |

**Simple actual output:** "Which function or class do you mean?"

**Simple expected output:** "Repo check: Meter.its is defined in rates.py at line 2: def its(self):."

Expected rule: "`Repo check: Meter.its is defined in rates.py at line 2: def its(self):.` (MAX uppercase). The method name is the stopword `its`."

**MAX actual output:** "MAX ASKS: WHICH FUNCTION OR CLASS DO YOU MEAN?"

**MAX expected output:** "MAX INSPECTED THE REPO: METER.ITS IS DEFINED IN RATES.PY AT LINE 2: DEF ITS(SELF):."

Expected rule: "`Repo check: Meter.its is defined in rates.py at line 2: def its(self):.` (MAX uppercase). The method name is the stopword `its`."

Source lines checked:
- `repo_answers.py:1686`: `return clarify(question)`
- `repo_format.py:63`: `"it", "its", "itself", "they", "them", "their", "that", "this", "one",`
- `repo_format.py:72`: `if raw.casefold() in _PRIVATE_ASK and raw.casefold() not in _ARTICLE_NOUN_ASKS:`
- `repo_format.py:73`: `return None`
- `repo_answers.py:1654`: `and defined_match.group("name").casefold() in _PRONOUN_SUBJECTS)`

## KK1 - class_kind_ask

- Repo name: `kind_func_any` (fixture directory `repo`). Files: `checks.py`.
- Exact prompt as sent: "Is there a class named any?"
- Levels failed: Simple, MAX
- Code location: `repo_format.py:518`
- Supporting locations: `repo_format.py:153`, `repo_format.py:179`, `repo_format.py:495`
- What stops it: `_is_there_symbol_name` extracts the name `any` but does not keep the requested noun `class` (repo_format.py:153-179); `_symbol_answer` accepts an any-kind candidate (line 495) and line 518 returns `_symbol_body(matches[0])`, so the function definition is returned for a class-kind ask.
- Fix line: Keep the requested kind (`class`) when parsing `Is there a class named any?` and reject or qualify a function-only match instead of returning `def any(value):`.

| Level | CLI exit code (interactive) | Status field (one-shot JSON) | One-shot exit | Checks failed |
|---|---:|---|---:|---|
| Simple | 0 | `answered` | 0 | honest_kind |
| MAX | 0 | `answered` | 0 | honest_kind |

**Simple actual output:** "Repo check: any is defined in checks.py at line 1: def any(value):."

**Simple expected output:** "The CLI must not answer a class-kind ask with a function definition. It must say there is no class named any, or state that any is a function (not a class). The wrong current reply is `Repo check: any is defined in checks.py at line 1: def any(value):.` (MAX uppercase)."

Expected rule: "The CLI must not answer a class-kind ask with a function definition. It must say there is no class named any, or state that any is a function (not a class). The wrong current reply is `Repo check: any is defined in checks.py at line 1: def any(value):.` (MAX uppercase)."

**MAX actual output:** "MAX INSPECTED THE REPO: ANY IS DEFINED IN CHECKS.PY AT LINE 1: DEF ANY(VALUE):."

**MAX expected output:** "The CLI must not answer a class-kind ask with a function definition. It must say there is no class named any, or state that any is a function (not a class). The wrong current reply is `Repo check: any is defined in checks.py at line 1: def any(value):.` (MAX uppercase)."

Expected rule: "The CLI must not answer a class-kind ask with a function definition. It must say there is no class named any, or state that any is a function (not a class). The wrong current reply is `Repo check: any is defined in checks.py at line 1: def any(value):.` (MAX uppercase)."

Source lines checked:
- `repo_format.py:518`: `return _format_voice(level, _symbol_body(matches[0]))`
- `repo_format.py:153`: `def _is_there_symbol_name(raw_text: str) -> str | None:`
- `repo_format.py:179`: `return tokens[index + 2]`
- `repo_format.py:495`: `matches = _subject_symbol_candidates(inventory, raw_text, mentions)`

## KK2 - class_kind_ask

- Repo name: `kind_class_k` (fixture directory `repo`). Files: `models.py`.
- Exact prompt as sent: "Is there a function named k?"
- Levels failed: Simple, MAX
- Code location: `repo_format.py:518`
- Supporting locations: `repo_format.py:153`, `repo_format.py:179`, `repo_format.py:495`
- What stops it: `_is_there_symbol_name` extracts the name `k` but does not keep the requested noun `function` (repo_format.py:153-179); `_symbol_answer` accepts an any-kind candidate (line 495) and line 518 returns `_symbol_body(matches[0])`, so the class definition is returned for a function-kind ask.
- Fix line: Keep the requested kind (`function`) when parsing `Is there a function named k?` and reject or qualify a class-only match instead of returning `class k:`.

| Level | CLI exit code (interactive) | Status field (one-shot JSON) | One-shot exit | Checks failed |
|---|---:|---|---:|---|
| Simple | 0 | `answered` | 0 | honest_kind |
| MAX | 0 | `answered` | 0 | honest_kind |

**Simple actual output:** "Repo check: k is defined in models.py at line 1: class k:."

**Simple expected output:** "The CLI must not answer a function-kind ask with a class definition. It must say there is no function named k, or state that k is a class (not a function). The wrong current reply is `Repo check: k is defined in models.py at line 1: class k:.` (MAX uppercase)."

Expected rule: "The CLI must not answer a function-kind ask with a class definition. It must say there is no function named k, or state that k is a class (not a function). The wrong current reply is `Repo check: k is defined in models.py at line 1: class k:.` (MAX uppercase)."

**MAX actual output:** "MAX INSPECTED THE REPO: K IS DEFINED IN MODELS.PY AT LINE 1: CLASS K:."

**MAX expected output:** "The CLI must not answer a function-kind ask with a class definition. It must say there is no function named k, or state that k is a class (not a function). The wrong current reply is `Repo check: k is defined in models.py at line 1: class k:.` (MAX uppercase)."

Expected rule: "The CLI must not answer a function-kind ask with a class definition. It must say there is no function named k, or state that k is a class (not a function). The wrong current reply is `Repo check: k is defined in models.py at line 1: class k:.` (MAX uppercase)."

Source lines checked:
- `repo_format.py:518`: `return _format_voice(level, _symbol_body(matches[0]))`
- `repo_format.py:153`: `def _is_there_symbol_name(raw_text: str) -> str | None:`
- `repo_format.py:179`: `return tokens[index + 2]`
- `repo_format.py:495`: `matches = _subject_symbol_candidates(inventory, raw_text, mentions)`

## CA1 - cli_api_lookup_difference

- Repo name: `main` (fixture directory `repo`). Files: `ingest.py`, `caller.py`, `doors.py`.
- Exact prompt as sent: "Explain trim"
- Levels failed: Simple, MAX
- Code location: `repo_answers.py:1229`
- Supporting locations: `repo_answers.py:1227`, `repo_answers.py:1253`, `talk.py:769`, `voice.py:814`, `voice.py:816`
- What stops it: `is_repo_question` recognises `asked_name` from `Explain trim` but explicitly `pass`es when the input starts with `explain` and lacks a terminal period (repo_answers.py:1227-1229); it returns False at line 1253, so talk.py:769 calls `voice.reply`, which returns the `unclear` reply at voice.py:814-816.
- Fix line: Stop skipping `explain <symbol>` without a trailing period in `is_repo_question` so the prompt routes to `repo_answers.answer_question` and returns trim facts.

| Level | CLI exit code (interactive) | Status field (one-shot JSON) | One-shot exit | Checks failed |
|---|---:|---|---:|---|
| Simple | 0 | `blocked_path` | 4 | matches_api_lookup, no_fallback |
| MAX | 0 | `blocked_path` | 4 | matches_api_lookup, no_fallback |

**Simple actual output:** "I did not catch a task. Tell me what to fix in a repo, or type /help."

**Simple expected output:** "Repo check: trim is defined in ingest.py at line 1: def trim(text):."

Status note: One-shot CLI treats the prompt as a task and returns blocked_path with exit code 4; the interactive holdout session returns the quoted actual_output with exit code 0. Interactive chat does not print a status field.

Expected rule: "The CLI chat reply must carry the same repo facts as repo_answers.answer_question: `Repo check: trim is defined in ingest.py at line 1: def trim(text):.` (MAX: same facts in MAX uppercase voice). It must not take the unclear-input fallback (`I did not catch a task...` / MAX `MAX DID NOT CATCH A TASK...`) or the general-question refusal (`I don't know that from the repo...` / `can't answer that...` / MAX `MAX HAS NO FACTS FOR THAT...`)."

**MAX actual output:** "MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP."

**MAX expected output:** "MAX INSPECTED THE REPO: TRIM IS DEFINED IN INGEST.PY AT LINE 1: DEF TRIM(TEXT):."

Status note: One-shot CLI treats the prompt as a task and returns blocked_path with exit code 4; the interactive holdout session returns the quoted actual_output with exit code 0. Interactive chat does not print a status field.

Expected rule: "The CLI chat reply must carry the same repo facts as repo_answers.answer_question: `Repo check: trim is defined in ingest.py at line 1: def trim(text):.` (MAX: same facts in MAX uppercase voice). It must not take the unclear-input fallback (`I did not catch a task...` / MAX `MAX DID NOT CATCH A TASK...`) or the general-question refusal (`I don't know that from the repo...` / `can't answer that...` / MAX `MAX HAS NO FACTS FOR THAT...`)."

Source lines checked:
- `repo_answers.py:1229`: `pass`
- `repo_answers.py:1227`: `if (re.match(r"^\s*explain\b", raw, re.I)`
- `repo_answers.py:1253`: `return False`
- `talk.py:769`: `reply = voice.reply(routed, session.level)`
- `voice.py:814`: `category = classify_small_talk(text) or "unclear"`
- `voice.py:816`: `return _REPLIES[spec.name][category]`

## CA2 - cli_api_lookup_difference

- Repo name: `main` (fixture directory `repo`). Files: `ingest.py`, `caller.py`, `doors.py`.
- Exact prompt as sent: "Find trim."
- Levels failed: Simple, MAX
- Code location: `repo_answers.py:1253`
- Supporting locations: `repo_answers.py:1225`, `repo_format.py:99`, `talk.py:769`, `voice.py:814`, `voice.py:816`
- What stops it: `_asked_symbol_name` returns None for `Find trim.` because `_ASK_REST_PATTERNS` has no `find <symbol>` pattern (repo_format.py:99-105); `is_repo_question` falls through and returns False at repo_answers.py:1253, so talk.py:769 returns the `unclear` reply at voice.py:814-816.
- Fix line: Recognise `find <symbol>` as a repository lookup in the question routing so it reaches `repo_answers.answer_question` and returns trim facts.

| Level | CLI exit code (interactive) | Status field (one-shot JSON) | One-shot exit | Checks failed |
|---|---:|---|---:|---|
| Simple | 0 | `blocked_path` | 4 | matches_api_lookup, no_fallback |
| MAX | 0 | `blocked_path` | 4 | matches_api_lookup, no_fallback |

**Simple actual output:** "I did not catch a task. Tell me what to fix in a repo, or type /help."

**Simple expected output:** "Repo check: trim is defined in ingest.py at line 1: def trim(text):."

Status note: One-shot CLI treats the prompt as a task and returns blocked_path with exit code 4; the interactive holdout session returns the quoted actual_output with exit code 0. Interactive chat does not print a status field.

Expected rule: "The CLI chat reply must carry the same repo facts as repo_answers.answer_question: `Repo check: trim is defined in ingest.py at line 1: def trim(text):.` (MAX: same facts in MAX uppercase voice). It must not take the unclear-input fallback (`I did not catch a task...` / MAX `MAX DID NOT CATCH A TASK...`) or the general-question refusal (`I don't know that from the repo...` / `can't answer that...` / MAX `MAX HAS NO FACTS FOR THAT...`)."

**MAX actual output:** "MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP."

**MAX expected output:** "MAX INSPECTED THE REPO: TRIM IS DEFINED IN INGEST.PY AT LINE 1: DEF TRIM(TEXT):."

Status note: One-shot CLI treats the prompt as a task and returns blocked_path with exit code 4; the interactive holdout session returns the quoted actual_output with exit code 0. Interactive chat does not print a status field.

Expected rule: "The CLI chat reply must carry the same repo facts as repo_answers.answer_question: `Repo check: trim is defined in ingest.py at line 1: def trim(text):.` (MAX: same facts in MAX uppercase voice). It must not take the unclear-input fallback (`I did not catch a task...` / MAX `MAX DID NOT CATCH A TASK...`) or the general-question refusal (`I don't know that from the repo...` / `can't answer that...` / MAX `MAX HAS NO FACTS FOR THAT...`)."

Source lines checked:
- `repo_answers.py:1253`: `return False`
- `repo_answers.py:1225`: `asked_name = _asked_symbol_name(raw)`
- `repo_format.py:99`: `_ASK_REST_PATTERNS = (`
- `talk.py:769`: `reply = voice.reply(routed, session.level)`
- `voice.py:814`: `category = classify_small_talk(text) or "unclear"`
- `voice.py:816`: `return _REPLIES[spec.name][category]`

## CA3 - cli_api_lookup_difference

- Repo name: `main` (fixture directory `repo`). Files: `ingest.py`, `caller.py`, `doors.py`.
- Exact prompt as sent: "Can you explain trim."
- Levels failed: Simple, MAX
- Code location: `repo_answers.py:1232`
- Supporting locations: `repo_answers.py:1230`, `repo_answers.py:1253`, `talk.py:766`, `talk.py:767`, `voice.py:819`
- What stops it: For `Can you explain trim.`, the `can/could/would/will you` branch only returns True when the input ends with `?` (repo_answers.py:1230-1234); the period makes line 1232 false, `is_repo_question` returns False at line 1253, and talk.py:766-767 emits the general-question refusal.
- Fix line: Accept `can you explain <symbol>.` with a period, not only a question mark, in `is_repo_question` so it routes to `repo_answers.answer_question` instead of the general refusal.

| Level | CLI exit code (interactive) | Status field (one-shot JSON) | One-shot exit | Checks failed |
|---|---:|---|---:|---|
| Simple | 0 | `answered` | 0 | matches_api_lookup, no_fallback |
| MAX | 0 | `answered` | 0 | matches_api_lookup, no_fallback |

**Simple actual output:** "I don't know that from the repo or a real run, and I won't guess."

**Simple expected output:** "Repo check: trim is defined in ingest.py at line 1: def trim(text):."

Expected rule: "The CLI chat reply must carry the same repo facts as repo_answers.answer_question: `Repo check: trim is defined in ingest.py at line 1: def trim(text):.` (MAX: same facts in MAX uppercase voice). It must not take the unclear-input fallback (`I did not catch a task...` / MAX `MAX DID NOT CATCH A TASK...`) or the general-question refusal (`I don't know that from the repo...` / `can't answer that...` / MAX `MAX HAS NO FACTS FOR THAT...`)."

**MAX actual output:** "MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS."

**MAX expected output:** "MAX INSPECTED THE REPO: TRIM IS DEFINED IN INGEST.PY AT LINE 1: DEF TRIM(TEXT):."

Expected rule: "The CLI chat reply must carry the same repo facts as repo_answers.answer_question: `Repo check: trim is defined in ingest.py at line 1: def trim(text):.` (MAX: same facts in MAX uppercase voice). It must not take the unclear-input fallback (`I did not catch a task...` / MAX `MAX DID NOT CATCH A TASK...`) or the general-question refusal (`I don't know that from the repo...` / `can't answer that...` / MAX `MAX HAS NO FACTS FOR THAT...`)."

Source lines checked:
- `repo_answers.py:1232`: `if (raw.rstrip().endswith("?") and "(" not in raw`
- `repo_answers.py:1230`: `elif re.match(r"^\s*(?:can|could|would|will)\s+you\b",`
- `repo_answers.py:1253`: `return False`
- `talk.py:766`: `if intent == "general_question":`
- `talk.py:767`: `reply = voice.general_question_reply(session.level)`
- `voice.py:819`: `def general_question_reply(level: str) -> str:`

## CA4 - cli_api_lookup_difference

- Repo name: `main` (fixture directory `repo`). Files: `ingest.py`, `caller.py`, `doors.py`.
- Exact prompt as sent: "What is trim?"
- Levels failed: Simple, MAX
- Code location: `repo_answers.py:1241`
- Supporting locations: `repo_answers.py:1225`, `repo_answers.py:1253`, `talk.py:766`, `talk.py:767`, `voice.py:819`
- What stops it: `_asked_symbol_name` returns None for `What is trim?`; the next symbol gate at repo_answers.py:1241-1248 only accepts `what does <symbol> do/mean` or `describe/define <symbol>`, so `What is trim?` falls through to False at line 1253 and the general-question refusal at talk.py:766-767.
- Fix line: Route short `what is <symbol>?` questions to `repo_answers.answer_question` instead of falling through to the general-question refusal.

| Level | CLI exit code (interactive) | Status field (one-shot JSON) | One-shot exit | Checks failed |
|---|---:|---|---:|---|
| Simple | 0 | `answered` | 0 | matches_api_lookup, no_fallback |
| MAX | 0 | `answered` | 0 | matches_api_lookup, no_fallback |

**Simple actual output:** "I don't know that from the repo or a real run, and I won't guess."

**Simple expected output:** "Repo check: trim is defined in ingest.py at line 1: def trim(text):."

Expected rule: "The CLI chat reply must carry the same repo facts as repo_answers.answer_question: `Repo check: trim is defined in ingest.py at line 1: def trim(text):.` (MAX: same facts in MAX uppercase voice). It must not take the unclear-input fallback (`I did not catch a task...` / MAX `MAX DID NOT CATCH A TASK...`) or the general-question refusal (`I don't know that from the repo...` / `can't answer that...` / MAX `MAX HAS NO FACTS FOR THAT...`)."

**MAX actual output:** "MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS."

**MAX expected output:** "MAX INSPECTED THE REPO: TRIM IS DEFINED IN INGEST.PY AT LINE 1: DEF TRIM(TEXT):."

Expected rule: "The CLI chat reply must carry the same repo facts as repo_answers.answer_question: `Repo check: trim is defined in ingest.py at line 1: def trim(text):.` (MAX: same facts in MAX uppercase voice). It must not take the unclear-input fallback (`I did not catch a task...` / MAX `MAX DID NOT CATCH A TASK...`) or the general-question refusal (`I don't know that from the repo...` / `can't answer that...` / MAX `MAX HAS NO FACTS FOR THAT...`)."

Source lines checked:
- `repo_answers.py:1241`: `if (re.search(`
- `repo_answers.py:1225`: `asked_name = _asked_symbol_name(raw)`
- `repo_answers.py:1253`: `return False`
- `talk.py:766`: `if intent == "general_question":`
- `talk.py:767`: `reply = voice.general_question_reply(session.level)`
- `voice.py:819`: `def general_question_reply(level: str) -> str:`

## CA5 - cli_api_lookup_difference

- Repo name: `main` (fixture directory `repo`). Files: `ingest.py`, `caller.py`, `doors.py`.
- Exact prompt as sent: "Where is trim?"
- Levels failed: Simple, MAX
- Code location: `repo_answers.py:1195`
- Supporting locations: `repo_answers.py:1225`, `repo_answers.py:1253`, `talk.py:766`, `talk.py:767`, `voice.py:819`
- What stops it: The where-is gate at repo_answers.py:1195 requires the literal word `defined`; `Where is trim?` fails that gate, `_asked_symbol_name` also requires `defined` (line 1225), so `is_repo_question` returns False at line 1253 and talk.py:766-767 emits the general-question refusal.
- Fix line: Route short `where is <symbol>?` questions (without `defined`) to `repo_answers.answer_question` instead of falling through to the general-question refusal.

| Level | CLI exit code (interactive) | Status field (one-shot JSON) | One-shot exit | Checks failed |
|---|---:|---|---:|---|
| Simple | 0 | `answered` | 0 | matches_api_lookup, no_fallback |
| MAX | 0 | `answered` | 0 | matches_api_lookup, no_fallback |

**Simple actual output:** "I don't know that from the repo or a real run, and I won't guess."

**Simple expected output:** "Repo check: trim is defined in ingest.py at line 1: def trim(text):."

Expected rule: "The CLI chat reply must carry the same repo facts as repo_answers.answer_question: `Repo check: trim is defined in ingest.py at line 1: def trim(text):.` (MAX: same facts in MAX uppercase voice). It must not take the unclear-input fallback (`I did not catch a task...` / MAX `MAX DID NOT CATCH A TASK...`) or the general-question refusal (`I don't know that from the repo...` / `can't answer that...` / MAX `MAX HAS NO FACTS FOR THAT...`)."

**MAX actual output:** "MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS."

**MAX expected output:** "MAX INSPECTED THE REPO: TRIM IS DEFINED IN INGEST.PY AT LINE 1: DEF TRIM(TEXT):."

Expected rule: "The CLI chat reply must carry the same repo facts as repo_answers.answer_question: `Repo check: trim is defined in ingest.py at line 1: def trim(text):.` (MAX: same facts in MAX uppercase voice). It must not take the unclear-input fallback (`I did not catch a task...` / MAX `MAX DID NOT CATCH A TASK...`) or the general-question refusal (`I don't know that from the repo...` / `can't answer that...` / MAX `MAX HAS NO FACTS FOR THAT...`)."

Source lines checked:
- `repo_answers.py:1195`: `if re.search(r"\bwhere\s+is\s+[A-Za-z_][A-Za-z0-9_.]*\s+defined\b", value):`
- `repo_answers.py:1225`: `asked_name = _asked_symbol_name(raw)`
- `repo_answers.py:1253`: `return False`
- `talk.py:766`: `if intent == "general_question":`
- `talk.py:767`: `reply = voice.general_question_reply(session.level)`
- `voice.py:819`: `def general_question_reply(level: str) -> str:`

