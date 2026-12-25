# CLI QA gaps at d661805e: the eleven failing fresh-holdout rows

## Scope and method

- Baseline: `d661805e2150fad74bde92005169dfcef857aa1a` (round 111). I read it only. I extracted `naroth/` with `git archive` into a scratch folder. I did not edit `work/laptop-coding-cli`.
- Input: Worker 1's fresh holdout at `c17c89f566e9760b5e6475a880a5cf31ca15af14` (`collaboration/laptop-cli-holdout-d661805e-fresh.json`, branch `work/holdout-worker1`). I read it only. I did not edit or push it.
- I ran the CLI at d661805e on each exact prompt in the fixture repo that row needs, at Simple and MAX. Each run used a fresh sandbox and a fresh HOME:
  `python3 -B -m naroth_cli --plain --level <Simple|MAX> --repo <fixture>`, stdin `<prompt>\n/exit\n`.
- Worker 1 reported Simple 29/40 and MAX 29/40. My 22 runs match: all 11 rows fail at both levels.
- All 22 runs returned exit code 0, empty stderr, and a clean `git status --porcelain`.
- Machine: Python 3.12.3, git 2.43.0.

## Result table

| ID | Prompt (exact) | Fixture | Actual Simple reply | Actual MAX reply | Exit | Cause |
|---|---|---|---|---|---|---|
| SW1 | `Where is that defined?` | `stop_class_that` | `Which function or class do you mean?` | `MAX ASKS: WHICH FUNCTION OR CLASS DO YOU MEAN?` | 0 | C1 |
| SW2 | `Where is one defined?` | `stop_method_one` | `Which function or class do you mean?` | `MAX ASKS: WHICH FUNCTION OR CLASS DO YOU MEAN?` | 0 | C1 |
| SW3 | `Where is there defined?` | `stop_class_there` | `Repo check: no function, method, or class named 'that symbol' was found in the repository Python files.` | `MAX INSPECTED THE REPO: NO FUNCTION, METHOD, OR CLASS NAMED 'THAT SYMBOL' WAS FOUND IN THE REPOSITORY PYTHON FILES.` | 0 | C1 |
| SW4 | `Where is its defined?` | `stop_method_its` | `Which function or class do you mean?` | `MAX ASKS: WHICH FUNCTION OR CLASS DO YOU MEAN?` | 0 | C1 |
| KK1 | `Is there a class named any?` | `kind_func_any` | `Repo check: any is defined in checks.py at line 1: def any(value):.` | `MAX INSPECTED THE REPO: ANY IS DEFINED IN CHECKS.PY AT LINE 1: DEF ANY(VALUE):.` | 0 | C2 |
| KK2 | `Is there a function named k?` | `kind_class_k` | `Repo check: k is defined in models.py at line 1: class k:.` | `MAX INSPECTED THE REPO: K IS DEFINED IN MODELS.PY AT LINE 1: CLASS K:.` | 0 | C2 |
| CA1 | `Explain trim` | `main` | `I did not catch a task. Tell me what to fix in a repo, or type /help.` | `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.` | 0 | C3 |
| CA2 | `Find trim.` | `main` | `I did not catch a task. Tell me what to fix in a repo, or type /help.` | `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.` | 0 | C3 |
| CA3 | `Can you explain trim.` | `main` | `I don't know that from the repo or a real run, and I won't guess.` | `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.` | 0 | C3 |
| CA4 | `What is trim?` | `main` | `I don't know that from the repo or a real run, and I won't guess.` | `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.` | 0 | C3 |
| CA5 | `Where is trim?` | `main` | `I don't know that from the repo or a real run, and I won't guess.` | `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.` | 0 | C3 |

Rows 22/22 (11 rows x 2 levels): exit code 0, no file changes. Each row fails the holdout checks at both levels.

## Per-row detail

All line numbers below are in the d661805e tree. The full source quotes are in the shared-cause section.

### SW1: `Where is that defined?`

- Fixture: `pipeline.py` is `class that:\n    def step(self):\n        return 1\n`.
- Actual: Simple `Which function or class do you mean?`; MAX `MAX ASKS: WHICH FUNCTION OR CLASS DO YOU MEAN?`; exit 0.
- Code point: `naroth/naroth_cli/repo_answers.py`, `answer_question`, lines 1647-1686 (`defined_match` reads `that`; `defined_pronoun` becomes True because `that` is in `_PRONOUN_SUBJECTS`; line 1686 calls `clarify("which function or class do you mean?")`). Supporting: `repo_format.py` `_PRONOUN_SUBJECTS` lines 38-41 and `_pick_asked_name` lines 68-72 (`that` is in `_PRIVATE_ASK`, lines 62-66, so the asked-name path at `repo_answers.py:1487` never runs).
- Right answer: Simple `Repo check: that is defined in pipeline.py at line 1: class that:.`; MAX `MAX INSPECTED THE REPO: THAT IS DEFINED IN PIPELINE.PY AT LINE 1: CLASS THAT:.`
- Why right: `class that` is a real top-level class at pipeline.py line 1. The inventory entry for it has `kind: class`, `qualname: that`, `rel: pipeline.py`, `line: 1`, `signature: class that:`. The facts come from `_symbol_body` and `_format_voice` (quoted under C1).

### SW2: `Where is one defined?`

- Fixture: `orders.py` is `class Docket:\n    def one(self):\n        return 7\n`.
- Actual: Simple `Which function or class do you mean?`; MAX `MAX ASKS: WHICH FUNCTION OR CLASS DO YOU MEAN?`; exit 0.
- Code point: `repo_answers.py`, `answer_question`, lines 1647-1686 (`defined_match` reads `one`; `defined_pronoun` is True; line 1686 clarifies). Supporting: `repo_format.py` `_PRONOUN_SUBJECTS` lines 38-41, `_SYNTAX_SYMBOL_WORDS` lines 49-52, `_PRIVATE_ASK` lines 62-66.
- Right answer: Simple `Repo check: Docket.one is defined in orders.py at line 2: def one(self):.`; MAX `MAX INSPECTED THE REPO: DOCKET.ONE IS DEFINED IN ORDERS.PY AT LINE 2: DEF ONE(SELF):.`
- Why right: `Docket.one` is a real method at orders.py line 2 with signature `def one(self):`. The inventory entry has `kind: method`, `qualname: Docket.one`. The facts come from `_symbol_body` and `_format_voice` (quoted under C1).

### SW3: `Where is there defined?`

- Fixture: `journey.py` is `class there:\n    pass\n`.
- Actual: Simple `Repo check: no function, method, or class named 'that symbol' was found in the repository Python files.`; MAX `MAX INSPECTED THE REPO: NO FUNCTION, METHOD, OR CLASS NAMED 'THAT SYMBOL' WAS FOUND IN THE REPOSITORY PYTHON FILES.`; exit 0.
- Code point: `repo_format.py`, `_asked_symbol_name`, lines 133-139: the `if re.match(r"^\s*there(?:\s|$)", rest, re.I): continue` guard skips the rest `there`, so `_asked_symbol_name("Where is there defined?")` returns None. `_SYNTAX_SYMBOL_WORDS` lines 49-52 also lists `there`, so `_symbol_candidates` (lines 199-237) drops it when it is not explicit. `repo_answers.py` lines 1956-1958 then print the literal placeholder `that symbol`.
- Right answer: Simple `Repo check: there is defined in journey.py at line 1: class there:.`; MAX `MAX INSPECTED THE REPO: THERE IS DEFINED IN JOURNEY.PY AT LINE 1: CLASS THERE:.`
- Why right: `class there` is a real top-level class at journey.py line 1. `that symbol` is a placeholder, not a repository fact. The inventory entry has `kind: class`, `qualname: there`, `rel: journey.py`, `line: 1`, `signature: class there:`. The facts come from `_symbol_body` and `_format_voice` (quoted under C1).

### SW4: `Where is its defined?`

- Fixture: `rates.py` is `class Meter:\n    def its(self):\n        return 3\n`.
- Actual: Simple `Which function or class do you mean?`; MAX `MAX ASKS: WHICH FUNCTION OR CLASS DO YOU MEAN?`; exit 0.
- Code point: `repo_answers.py`, `answer_question`, lines 1647-1686 (`defined_match` reads `its`; `defined_pronoun` is True; line 1686 clarifies). Supporting: `repo_format.py` `_PRONOUN_SUBJECTS` lines 38-41 and `_PRIVATE_ASK` lines 62-66; `repo_scan.py` `_STOP_SYMBOLS` lines 41-52 also lists `its`.
- Right answer: Simple `Repo check: Meter.its is defined in rates.py at line 2: def its(self):.`; MAX `MAX INSPECTED THE REPO: METER.ITS IS DEFINED IN RATES.PY AT LINE 2: DEF ITS(SELF):.`
- Why right: `Meter.its` is a real method at rates.py line 2 with signature `def its(self):`. The inventory entry has `kind: method`, `qualname: Meter.its`. The facts come from `_symbol_body` and `_format_voice` (quoted under C1).

### KK1: `Is there a class named any?`

- Fixture: `checks.py` is `def any(value):\n    return value\n`.
- Actual: Simple `Repo check: any is defined in checks.py at line 1: def any(value):.`; MAX `MAX INSPECTED THE REPO: ANY IS DEFINED IN CHECKS.PY AT LINE 1: DEF ANY(VALUE):.`; exit 0.
- Code point: `repo_format.py`, `_is_there_symbol_name`, lines 153-187 returns only `any` (line 179) and drops the requested kind `class`. `repo_format.py`, `_symbol_answer`, lines 490-518 takes `matches = _subject_symbol_candidates(...)` (the function `any`) and line 518 returns `_format_voice(level, _symbol_body(matches[0]))` with no kind check. `repo_scan.py`, `_extract_python`, lines 306-328 already records `"kind": "function"` at line 313 and `"kind": "class"` at line 326.
- Right answer: Simple `Repo check: no class named any was found; any is a function in checks.py at line 1: def any(value):.`; MAX `MAX INSPECTED THE REPO: NO CLASS NAMED ANY WAS FOUND; ANY IS A FUNCTION IN CHECKS.PY AT LINE 1: DEF ANY(VALUE):.`
- Why right: The ask asks for a class. The only symbol named `any` is a function. The inventory says `kind: function`, `rel: checks.py`, `line: 1`, `signature: def any(value):`. A kind-aware answer must state that no class named `any` exists and that `any` is a function. The facts come from `_extract_python` (`kind`) and `_format_voice`, using the same `rel`/`line`/`signature` fields that `_symbol_body` formats (quoted under C2).

### KK2: `Is there a function named k?`

- Fixture: `models.py` is `class k:\n    pass\n`.
- Actual: Simple `Repo check: k is defined in models.py at line 1: class k:.`; MAX `MAX INSPECTED THE REPO: K IS DEFINED IN MODELS.PY AT LINE 1: CLASS K:.`; exit 0.
- Code point: `repo_format.py`, `_is_there_symbol_name`, lines 153-187 returns only `k` (line 179) and drops the requested kind `function`. `repo_format.py`, `_symbol_answer`, lines 490-518 returns `_symbol_body(matches[0])` for the class `k` at line 518. `repo_scan.py`, `_extract_python`, lines 306-328 already records `"kind": "class"` at line 326.
- Right answer: Simple `Repo check: no function named k was found; k is a class in models.py at line 1: class k:.`; MAX `MAX INSPECTED THE REPO: NO FUNCTION NAMED K WAS FOUND; K IS A CLASS IN MODELS.PY AT LINE 1: CLASS K:.`
- Why right: The ask asks for a function. The only symbol named `k` is a class. The inventory says `kind: class`, `rel: models.py`, `line: 1`, `signature: class k:`. A kind-aware answer must state that no function named `k` exists and that `k` is a class. The facts come from `_extract_python` (`kind`) and `_format_voice` (quoted under C2).

### CA1: `Explain trim`

- Fixture: `main` (`ingest.py` defines `def trim(text):` at line 1, plus `shout` and `repeat`; `caller.py` calls `trim`; `doors.py` defines `class Door`).
- Actual: Simple `I did not catch a task. Tell me what to fix in a repo, or type /help.`; MAX `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.`; exit 0.
- Code point: `repo_answers.py`, `is_repo_question`, lines 1225-1229. `asked_name` is `trim`, but the `explain` guard (`re.match(r"^\s*explain\b", raw, re.I)` and not ending in `.`) executes `pass`, so the function falls through and returns False (line 1253). `talk.py`, `classify_intent` / `_QUESTION_START` (lines 36-40, 159-170): `explain` is not in `_QUESTION_START`, so the intent is `unclear`. The API `answer_question` returns the right answer for this exact prompt.
- Right answer: Simple `Repo check: trim is defined in ingest.py at line 1: def trim(text):.`; MAX `MAX INSPECTED THE REPO: TRIM IS DEFINED IN INGEST.PY AT LINE 1: DEF TRIM(TEXT):.`
- Why right: `trim` is a real function at ingest.py line 1 with signature `def trim(text):`. The inventory has `kind: function`, `qualname: trim`. `answer_question` already returns this exact text through the explicit-name branch (`repo_answers.py:1487-1514`) and the symbol-hit fallback (`1938-1955`). The facts come from `_symbol_body` and `_format_voice` (quoted under C3).

### CA2: `Find trim.`

- Fixture: `main`.
- Actual: Simple `I did not catch a task. Tell me what to fix in a repo, or type /help.`; MAX `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.`; exit 0.
- Code point: `repo_format.py`, `_ASK_REST_PATTERNS` lines 99-105 and `_asked_symbol_name` lines 130-152: no pattern matches `Find trim.`, so the asked name is None. `repo_answers.py`, `is_repo_question`, lines 1241-1253 only checks `what does X do|mean` and `describe|define`; `Find trim.` falls through to False. `talk.py`, `_QUESTION_START` lines 36-40 lacks `find`, so the intent is `unclear`. The API `answer_question` returns the right answer.
- Right answer: Simple `Repo check: trim is defined in ingest.py at line 1: def trim(text):.`; MAX `MAX INSPECTED THE REPO: TRIM IS DEFINED IN INGEST.PY AT LINE 1: DEF TRIM(TEXT):.`
- Why right: The API computes `trim` from the real inventory entry (ingest.py line 1, `def trim(text):`) via the fallback at `repo_answers.py:1938-1955`. The CLI must give the same facts instead of the unclear fallback. Code quoted under C3.

### CA3: `Can you explain trim.`

- Fixture: `main`.
- Actual: Simple `I don't know that from the repo or a real run, and I won't guess.`; MAX `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.`; exit 0.
- Code point: `repo_answers.py`, `is_repo_question`, lines 1230-1234. `asked_name` is `trim`; the `can you` branch returns True only if the line ends with `?`. `Can you explain trim.` ends with `.`, so it returns False at line 1253. `talk.py`, `classify_intent` lines 159-170: `Can` is in `_QUESTION_START` and the line becomes `general_question`, which gives the no-facts refusal.
- Right answer: Simple `Repo check: trim is defined in ingest.py at line 1: def trim(text):.`; MAX `MAX INSPECTED THE REPO: TRIM IS DEFINED IN INGEST.PY AT LINE 1: DEF TRIM(TEXT):.`
- Why right: The API answers the same prompt with the real `trim` facts (ingest.py line 1, `def trim(text):`). A trailing period does not change the symbol. Code quoted under C3.

### CA4: `What is trim?`

- Fixture: `main`.
- Actual: Simple `I don't know that from the repo or a real run, and I won't guess.`; MAX `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.`; exit 0.
- Code point: `repo_format.py`, `_ASK_REST_PATTERNS` lines 99-105 and `_asked_symbol_name` lines 130-152 return None for `What is trim?` (the `what is ... called|named` patterns at lines 143-148 need a symbol noun). `repo_answers.py`, `is_repo_question`, lines 1241-1253 does not check `what is X`, so it returns False. `talk.py`, `classify_intent` lines 159-170 classifies `What is ...?` as `general_question` and gives the no-facts refusal.
- Right answer: Simple `Repo check: trim is defined in ingest.py at line 1: def trim(text):.`; MAX `MAX INSPECTED THE REPO: TRIM IS DEFINED IN INGEST.PY AT LINE 1: DEF TRIM(TEXT):.`
- Why right: `trim` is a real symbol in the repo. The API answers this prompt with the real inventory facts. The CLI must not use the general no-facts refusal. Code quoted under C3.

### CA5: `Where is trim?`

- Fixture: `main`.
- Actual: Simple `I don't know that from the repo or a real run, and I won't guess.`; MAX `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.`; exit 0.
- Code point: `repo_format.py`, `_ASK_REST_PATTERNS` line 102 needs `where is X defined`; without `defined`, `_asked_symbol_name` returns None. `repo_answers.py`, `is_repo_question` line 1195 also needs `where is <name> defined`; lines 1241-1253 do not match; the function returns False. `talk.py`, `classify_intent` lines 159-170 classifies `Where is ...?` as `general_question`.
- Right answer: Simple `Repo check: trim is defined in ingest.py at line 1: def trim(text):.`; MAX `MAX INSPECTED THE REPO: TRIM IS DEFINED IN INGEST.PY AT LINE 1: DEF TRIM(TEXT):.`
- Why right: The shorter `Where is trim?` names the same real symbol that the API answers from the inventory (ingest.py line 1, `def trim(text):`). The CLI must not use the general no-facts refusal. Code quoted under C3.

## Shared causes and the smallest honest change sets

The eleven rows come from three causes. Each cause has one change point set. A scratch copy with only one cause fixed exactly its rows and left the others failing (see "Proof" below).

### C1 (SW1, SW2, SW3, SW4): pronoun and syntax filters hide real symbols in `Where is X defined?`

**Code point.** `repo_answers.answer_question` lines 1647-1686. The `defined_match` regex extracts the word before `defined`. `defined_pronoun` is True when that word is in `_PRONOUN_SUBJECTS`. Then line 1686 returns a clarification. There is no step that checks whether the word is an exact symbol name in the inventory. For SW3, the extra blockers are `repo_format._asked_symbol_name` lines 133-139 (skips a rest that starts with `there`) and `_SYNTAX_SYMBOL_WORDS` line 49-52 (lists `there`), which lead to the placeholder at `repo_answers.py:1956-1958`.

Quoted code that makes the rows fail (d661805e):

```python
# naroth/naroth_cli/repo_answers.py, answer_question, lines 1647-1686
    defined_match = re.search(
        r"\bwhere\s+(?:is|are)\s+(?:the\s+)?(?:(?:function|method|class)\s+)?"
        r"(?P<name>[A-Za-z_][A-Za-z0-9_.]*)\s+defined\b",
        raw_text, re.I,
    )
    defined_pronoun = bool(
        (defined_match is not None
         and defined_match.group("name").casefold() in _PRONOUN_SUBJECTS)
        or re.search(
            r"\bwhere\s+(?:is|are)\s+(?:the\s+)?(?:same\s+)?(?:function|method|class)\s+defined\b",
            value)
        or re.search(r"\bdefinition\s+of\s+(?:it|that|this|the\s+function|the\s+method)\b", value)
    )
    if defined_pronoun:
        ...
        question = (f"which function or class in {subject_file} do you mean?"
                    if subject_file else "which function or class do you mean?")
        return clarify(question)
```

```python
# naroth/naroth_cli/repo_format.py, lines 38-41, 49-52, 62-66, 68-72
_PRONOUN_SUBJECTS = frozenset({
    "it", "its", "itself", "they", "them", "their", "that", "this", "one",
    "function", "method", "class", "file", "same",
})
...
_SYNTAX_SYMBOL_WORDS = frozenset(
    "any called named function method class defined there is a an the in for "
    "with using by about at to from do does what where which one it".split()
)
...
_PRIVATE_ASK = frozenset({
    "it", "its", "itself", "they", "them", "their", "that", "this", "one",
    "the function", "the method", "the class", "the file",
    "the same function", "the same method", "the same class",
})
...
def _pick_asked_name(text: str) -> str | None:
    raw = " ".join(str(text or "").split()).strip().rstrip(" ?!.,")
    if not raw:
        return None
    if raw.casefold() in _PRIVATE_ASK and raw.casefold() not in _ARTICLE_NOUN_ASKS:
        return None
```

```python
# naroth/naroth_cli/repo_format.py, _asked_symbol_name, lines 133-139
    for pattern in patterns:
        match = re.search(pattern, text, re.I)
        if match is None:
            continue
        rest = match.group("rest")
        if re.match(r"^\s*there(?:\s|$)", rest, re.I):
            continue
        name = _pick_asked_name(rest)
```

```python
# naroth/naroth_cli/repo_answers.py, lines 1956-1958
    if re.search(r"\bwhere\s+(?:is|are)\b", value) and re.search(r"\bdefined\b", value):
        wanted = _asked_symbol_name(raw_text)
        name = wanted if wanted else "that symbol"
```

**Code the right answers must come from.** The inventory and the standard symbol formatter already hold the facts. `repo_scan._extract_python` lines 306-328 stores `kind`, `qualname`, `rel`, `line`, `signature`. `repo_format._symbol_body` lines 393-398 and `_format_voice` lines 629-637 build the exact Simple and MAX lines:

```python
# naroth/naroth_cli/repo_scan.py, _extract_python, lines 308-328 (abridged)
                entry = {
                    "name": child.name, "qualname": qual, "line": child.lineno,
                    "signature": signature(child), "doc": doc_first(child),
                    ...
                    "rel": rel, "kind": "method" if in_class else "function",
                }
...
                entry = {
                    "name": child.name, "qualname": qual, "line": child.lineno,
                    "signature": signature(child), "doc": doc_first(child),
                    "rel": rel, "kind": "class",
                }
```

```python
# naroth/naroth_cli/repo_format.py, _symbol_body, lines 393-398
def _symbol_body(item: dict) -> str:
    label = item.get("qualname") or item["name"]
    body = f"{label} is defined in {item['rel']} at line {item['line']}: {item['signature']}"
    if item.get("doc"):
        body += f" Doc: {item['doc']}"
    return body if body.endswith((".", "!", "?")) else body + "."
```

```python
# naroth/naroth_cli/repo_format.py, _format_voice, lines 629-637
def _format_voice(level: str, body: str) -> str:
    ...
    if name == "MAX":
        return _VOICE_PREFIX[name] + str(body).upper()
    return _VOICE_PREFIX[name] + body
```

`_VOICE_PREFIX` (lines 19-25) is `"Repo check: "` for Simple and `"MAX INSPECTED THE REPO: "` for MAX. Applying `_symbol_body` and `_format_voice` to the inventory items gives exactly the four right answers in the per-row detail.

**Smallest honest change set (one block, all four rows).** In `repo_answers.answer_question`, insert one exact-name block before `defined_pronoun` (baseline line 1652):

1. If `defined_match` exists and its `name` is a simple identifier (`[A-Za-z_][A-Za-z0-9_]*`), collect `_all_symbols(inventory)` items whose `item["name"] == defined_name`.
2. If exactly one matches, return `set_context_answer(_format_voice(level, _symbol_body(item)), f"Where is {qual} defined?")`.
3. If more than one matches, return the existing `_ambiguity_body` and set the pending choice as the pronoun branch does.
4. If none match, fall through to the existing `defined_pronoun` code unchanged.

Do not touch `_PRONOUN_SUBJECTS`, `_PRIVATE_ASK`, `_GENERIC_ASK_PRONOUNS`, `_SYNTAX_SYMBOL_WORDS`, `_asked_symbol_name`, `_is_there_symbol_name`, or `is_repo_question`.

**What must not change.**

- With no symbol named `it`, `that`, `one`, or `its`, `Where is it defined?` and `Where is that defined?` still give `which function or class do you mean?`.
- Multiple symbols with the same exact name still give the ambiguity body and pending choice.
- The missing-name refusals from rounds 104, 106, 110, and 111 keep their wording.
- The answer shape stays `_symbol_body` + `_format_voice` (Simple `Repo check: `, MAX uppercase with `MAX INSPECTED THE REPO: `).

**Proof.** Scratch copy `cli-A` with only this block changed: SW1, SW2, SW3, and SW4 changed from the wrong replies to the four right answers; KK1, KK2, and CA1-CA5 stayed exactly as at baseline.

### C2 (KK1, KK2): `Is there a <kind> named <name>?` drops the requested kind

**Code point.** `repo_format._is_there_symbol_name` lines 153-187 returns only the name string; line 179 returns `tokens[index + 2]` for `class named any` / `function named k` and never records `class` or `function`. `repo_format._symbol_answer` lines 490-518 gets the matching symbol through `_subject_symbol_candidates` and unconditionally returns `_symbol_body(matches[0])` at line 518. The inventory item already has `kind` from `repo_scan._extract_python` (line 313 for functions/methods, line 326 for classes). The API shares `_symbol_answer`, so the API is wrong in the same way at baseline.

Quoted code that makes the rows fail:

```python
# naroth/naroth_cli/repo_format.py, _is_there_symbol_name, lines 153-182 (abridged)
def _is_there_symbol_name(raw_text: str) -> str | None:
    match = re.search(r"\bis\s+there\s+(?P<rest>[^?!.,]+)", str(raw_text or ""), re.I)
    ...
    if token in _SYMBOL_NOUNS:
        ...
        if (len(tokens) > index + 2
                and tokens[index + 1].casefold() in ("called", "named")):
            return tokens[index + 2]
        ...
    ...
    return tokens[index]
```

```python
# naroth/naroth_cli/repo_format.py, _symbol_answer, lines 490-518 (abridged)
def _symbol_answer(level: str, raw_text: str, value: str,
                   inventory: dict[str, dict], mentions,
                   ambiguity: dict | None = None):
    if not _SYMBOL_QUESTION.search(value):
        return None
    matches = _subject_symbol_candidates(inventory, raw_text, mentions)
    if not matches:
        ...
    if len(matches) > 1:
        ...
    return _format_voice(level, _symbol_body(matches[0]))
```

**Code the right answers must come from.** The inventory records the kind, and `_format_voice` gives the voice prefix. The facts are `item["kind"]`, `item["rel"]`, `item["line"]`, and `item["signature"]`. The existing missing-name line at `_symbol_answer` lines 502-507 is the pattern to mirror:

```python
# naroth/naroth_cli/repo_format.py, _symbol_answer, lines 502-507
        if name is not None and name.casefold() not in _PRONOUN_SUBJECTS:
            label = ", ".join(mentions) if mentions else "the repository Python files"
            return _format_voice(
                level,
                f"no function, method, or class named '{name}' was found in {label}.",
            )
```

**Smallest honest change set (two small additions, both rows).**

1. Add `_is_there_symbol_kind(raw_text)` in `repo_format.py` next to `_is_there_symbol_name`:
   match `\bis\s+there\s+(?:(?:a|an|any)\s+)?(function|method|class)\b` and return the kind in lower case (or None).
2. In `_symbol_answer`, after `matches = _subject_symbol_candidates(...)`, if the ask names a kind, keep only matches with `item.get("kind") == entry_kind`. If this is empty but `matches` is not, return the honest kind-mismatch line with `_format_voice(level, ...)`:
   `no <requested kind> named <name> was found; <name> is a <actual kind> in <rel> at line <line>: <signature>.`
   For KK1 this gives `Repo check: no class named any was found; any is a function in checks.py at line 1: def any(value):.` (MAX gets the uppercase voice). For KK2 it gives `Repo check: no function named k was found; k is a class in models.py at line 1: class k:.`

Do not touch `_is_there_symbol_name`, `_explicit_symbol_names`, `_symbol_body`, or the missing-name wording.

**What must not change.**

- `Is there a function named any?`, `Is there an any function?`, `Is there a function called called?` still answer the function (rounds 108-110).
- `Is there a function named q?` still returns `no function, method, or class named 'q' was found ...` (round 111).
- `Is there any speed function?` and `Is there a benchmark function for speed?` keep their subjects (rounds 108-109). The kind helper must not treat `a speed function` or `an any function` as a kind-first ask.
- `Is there a <kind> named <name>` where the kind matches still returns the normal symbol body.

**Proof.** Scratch copy `cli-B` with only this helper and filter changed: KK1 and KK2 changed to the two right answers; SW1-SW4 and CA1-CA5 stayed exactly as at baseline.

### C3 (CA1, CA2, CA3, CA4, CA5): the CLI route gate rejects five lookup shapes that the API answers

**Code point.** `repo_answers.is_repo_question` (lines 1147-1253) is the gate. `talk.classify_intent` calls it at talk.py:162 (in `classify_intent`, lines 148-170). At baseline `is_repo_question` returns False for all five prompts, while `repo_answers.answer_question` returns `Repo check: trim is defined in ingest.py at line 1: def trim(text):.` for all five. The exact gates:

- CA1 `Explain trim`: lines 1225-1229. `asked_name` is `trim`, but the `explain` branch with no trailing `.` does `pass`, then the function falls through to `return False` at line 1253.
- CA3 `Can you explain trim.`: lines 1230-1234. The `can you` branch requires the line to end with `?`; this line ends with `.`, so it falls through to False.
- CA2 `Find trim.`, CA4 `What is trim?`, CA5 `Where is trim?`: `repo_format._ASK_REST_PATTERNS` (lines 99-105) captures only `define|describe|explain X`, `what does X do|mean`, `where is X defined`, `which file defines X`, and `is X defined`; `_asked_symbol_name` (lines 130-152) returns None for these three. The later shape check in `is_repo_question` lines 1241-1248 covers only `what does X do|mean` and `describe|define`. So all three return False.
- Then `talk.classify_intent`: `Explain` and `Find` are not in `talk._QUESTION_START` (lines 36-40) so CA1/CA2 become `unclear`; `What is`/`Where is`/`Can` end up `general_question` (lines 159-170), which prints the no-facts refusal.

Quoted code that makes the rows fail:

```python
# naroth/naroth_cli/repo_answers.py, is_repo_question, lines 1225-1248
            asked_name = _asked_symbol_name(raw)
            if asked_name is not None:
                if (re.match(r"^\s*explain\b", raw, re.I)
                        and not raw.rstrip().endswith(".")):
                    pass
                elif re.match(r"^\s*(?:can|could|would|will)\s+you\b",
                              raw, re.I):
                    if (raw.rstrip().endswith("?") and "(" not in raw
                            and ")" not in raw):
                        return True
                elif re.search(r"\bwhat\s+does\s+.+?\s+(?:do|mean)\b",
                               raw, re.I):
                    if _symbol_candidates(inventory, _mask_paths(raw, scan)):
                        return True
                else:
                    return True
            if (re.search(
                    r"\bwhat\s+does\s+(?:the\s+)?[A-Za-z_][A-Za-z0-9_.]*"
                    r"(?:\s+(?:function|method|class))?\s+(?:do|mean)\b"
                    r"|\b(?:describe|define)\s+(?:the\s+)?(?:(?:function|method|class)\s+)?"
                    r"[A-Za-z_][A-Za-z0-9_.]*\b",
                    raw, re.I)
                    and _requested_symbol_matches(inventory, raw, [])):
                return True
```

```python
# naroth/naroth_cli/repo_format.py, _ASK_REST_PATTERNS, lines 99-105
_ASK_REST_PATTERNS = (
    r"\b(?:define|describe|explain)\s+(?P<rest>[^?!.,]+)",
    r"\bwhat\s+does\s+(?P<rest>.+?)\s+(?:do|mean)\b",
    r"\bwhere\s+(?:is|are)\s+(?P<rest>.+?)\s+defined\b",
    r"\bwhich\s+file\s+defines?\s+(?P<rest>[^?!.,]+)",
    r"\bis\s+(?P<rest>.+?)\s+defined\b",
)
```

```python
# naroth/naroth_cli/talk.py, _QUESTION_START lines 36-40 and classify_intent lines 159-170
_QUESTION_START = re.compile(
    r"^(?:what|which|where|who|how|when|why|is|are|does|do|did|can|could|"
    r"should|would|will)\b",
    re.I,
)
...
    category = voice.classify_small_talk(value)
    if category is not None and category != "question":
        return "small_talk"
    if repo_answers.is_repo_question(value, repo=repo, context=context):
        return "repo_question"
    if voice.is_task_request(value) or core.is_secret_task_request(value):
        return "change_request"
    if category is not None:
        return "general_question"
    if is_general_question(value):
        return "general_question"
    return "unclear"
```

**Code the right answers must come from.** The CLI already has the right path once `is_repo_question` returns True: `talk.route_chat` lines 744-755 calls `repo_answers.answer_question`. Inside `answer_question`, lines 1938-1955 scan the symbol tokens and format the match with `_format_voice`, using the same `rel`/`line`/`signature` fields as `_symbol_body`. For CA1 and CA3 the explicit-name branch at lines 1487-1514 also returns the same body. The API answers measured at baseline for all five prompts are exactly `Repo check: trim is defined in ingest.py at line 1: def trim(text):.` (Simple) and `MAX INSPECTED THE REPO: TRIM IS DEFINED IN INGEST.PY AT LINE 1: DEF TRIM(TEXT):.` (MAX).

```python
# naroth/naroth_cli/repo_answers.py, answer_question, lines 1938-1955
    for token in tokens:
        folded = token.casefold()
        if folded in _SYNTAX_SYMBOL_WORDS and folded not in explicit_names:
            continue
        if folded in _STOP_SYMBOLS and folded not in explicit_names:
            continue
        if len(token) < 2 and folded not in explicit_names:
            continue
        for item in all_symbols:
            if item["name"] == token and item not in symbol_hits:
                symbol_hits.append(item)
    if symbol_hits and re.search(r"\b(?:where|defined|definition|find|what does|what is|explain|describe|which file)\b", value):
        item = symbol_hits[0]
        label = item.get("qualname") or item["name"]
        body = f"{label} is defined in {item['rel']} at line {item['line']}: {item['signature']}"
        if item.get("doc"):
            body += f" Doc: {item['doc']}"
        return _format_voice(level, body if body.endswith((".", "!", "?")) else body + ".")
```

```python
# naroth/naroth_cli/talk.py, route_chat, lines 744-755
    if intent == "repo_question":
        if session.repo is None:
            _set_pending_choice(session, None)
            session._missing_repo_reply()
            return "repo_question"
        answer = session_resume.scrub_text(
            repo_answers.answer_question(
                session.repo, routed, session.level, context=context,
            )
        )
        resolved = context.get("resolved_question")
        session._say(answer)
```

(For the exact `_symbol_body` / `_format_voice` text used by the API path, see the quotes under C1.)

**Smallest honest change set (one added condition, all five rows).** In `repo_answers.is_repo_question`, inside the `if repo is not None:` block just after the shape check at baseline line 1248, add:

```python
            if (re.match(
                    r"^\s*(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|please\s+)?"
                    r"(?:explain|find|what\s+is|what's|where\s+is)\b",
                    raw, re.I)
                    and "(" not in raw and ")" not in raw
                    and _requested_symbol_matches(inventory, _mask_paths(raw, scan), [])):
                return True
```

Why this is the smallest honest change: `_requested_symbol_matches` already returns `trim` for all five prompts, so the condition only routes asks that name a real symbol. The existing `explain` no-period guard and `can you ... ?` guard stay in place for prose and for asks with no real symbol. `talk.py` and `chat.py` stay untouched.

**What must not change.**

- Prose and no-symbol lines keep the old paths: `Explain the code.` and `Explain the method.` with no `method` symbol give the summary, `Define the.`, `Define a class.`, and `Explain a class.` keep their round 111 behavior, and `Can you explain add()?` (parentheses) stays prose.
- `Can you explain speed?` when `speed` is not a symbol stays the old refusal; when `speed` is a symbol it keeps answering `speed` (rounds 107 and 111).
- `_ASK_REST_PATTERNS`, `_asked_symbol_name`, `_is_there_symbol_name`, `_symbol_candidates`, `answer_question`, `talk.py`, and `chat.py` stay byte-identical.
- Known behavior move: `Explain add` on the default test repo (which defines `def add`) changes from the unclear voice line to `Repo check: add is defined in calc.py at line 1: def add(a, b):.`. The existing test `test_voice_and_chat_bug_reports_defects_operator_and_test_pass_route_task` still passes only because it checks that the unclear voice line appears anywhere in the transcript, and other prose prompts in the same tuple produce the identical line. A per-turn assertion for `Explain add` would change. No honest rule separates `Explain add` from `Explain trim`; both are `Explain <real function name>`.

**Proof.** Scratch copy `cli-C` with only this condition changed: CA1-CA5 changed from `is_repo_question=False` (wrong reply) to `is_repo_question=True` with the exact right answer; SW1-SW4 and KK1-KK2 stayed exactly as at baseline.

## Proof

### Single-cause attribution

I made three scratch copies of the d661805e tree (`/tmp/nv4/cli-A`, `cli-B`, `cli-C`), each with only one cause's change. I probed all 11 prompts at Simple and MAX with each copy:

| Variant | Change present | Rows that changed from baseline | Rows that stayed as baseline |
|---|---|---|---|
| A | C1 exact-name block in `answer_question` | SW1, SW2, SW3, SW4 | KK1, KK2, CA1-CA5 |
| B | C2 kind helper + filter in `_symbol_answer` | KK1, KK2 | SW1-SW4, CA1-CA5 |
| C | C3 routing condition in `is_repo_question` | CA1, CA2, CA3, CA4, CA5 | SW1-SW4, KK1, KK2 |

Each changed row moved to its exact right answer at both levels. No changed row fixed a row from another cause. So one cause fixes five rows (C3 -> CA1-CA5), and the grouping is independent.

### Combined proof: 40/40 with the three changes alone

I applied all three changes to one scratch copy (`/tmp/nv4/cli-patched`; the target CLI was not edited), committed it to a throwaway local git repo, and ran Worker 1's unchanged runner (`collaboration/run_laptop_cli_fresh_holdout.py` from c17c89f56) against Worker 1's unchanged cases:

- Simple: 40/40 rows pass.
- MAX: 40/40 rows pass.
- 80/80 scored runs, 0 unscored runs.
- 80/80 runs exit 0, 80/80 empty stderr.
- Baseline comparison: d661805e was Simple 29/40 and MAX 29/40. All 11 failing rows at both levels turned green, and all 29 rows that passed at baseline still passed.

### Existing tests checked on the patched scratch copy

- 9 focused CLI tests for rounds 108-111: all pass (exit 0, 90.9 s). These cover the stopword-symbol, syntax-word, one-letter, pronoun, definite-article, missing-name, noun-pair, and CLI route behaviors.
- 2 prose-routing tests: pass (exit 0). `test_voice_and_chat_bug_reports_defects_operator_and_test_pass_route_task` and `test_voice_and_chat_prose_false_positives_stay_voice`.
- The full 635-test suite did not finish inside the tool time limit; a background run was stopped at about 90 tests. I did not verify the whole suite. The `Explain add` behavior note under C3 is the one behavior change that a per-turn test would catch; the current broad assertion passes.

## Bottom line

**40/40 is reachable with these three changes alone:** a scratch copy of d661805e with C1 + C2 + C3 passed 40/40 at Simple and 40/40 at MAX on Worker 1's unchanged 40-row runner (80/80 runs, 0 unscored). C1 fixes SW1-SW4, C2 fixes KK1-KK2, and C3 fixes CA1-CA5; only the note about `Explain add` (test-still-passes, per-turn behavior changes) needs a product decision.
