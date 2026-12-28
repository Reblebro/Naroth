# Work card: 11 open holdout rows at head 5ce927b1efbd379518b0e5779e350d3a94408f65

Head tested: `5ce927b1efbd379518b0e5779e350d3a94408f65` (short `5ce927b1`).
Source shown below is from the read-only archive of that commit at `/tmp/naroth-5ce927b1-src`.
All 11 commands were run from that tree. Each returned exit code 0, empty stderr, and the reply quoted here at Simple level. MAX gives the same facts or fallback in MAX voice.

The fixture repo for each command is a clean Git repo at `/tmp/holdout_repro_check/<ROW>/repo` with only the file shown. Empty folder `/tmp/holdout_repro_check/<ROW>/home` is HOME.
Command shape:
`printf '<prompt>\n/exit\n' | PYTHONPATH=/tmp/naroth-5ce927b1-src/naroth HOME=/tmp/holdout_repro_check/<ROW>/home python3 -B -m naroth_cli --plain --level Simple --repo /tmp/holdout_repro_check/<ROW>/repo`

## SW1

- Fixture file `pipeline.py`: `class that:` / `    def step(self):` / `        return 1`
- Command: `printf 'Where is that defined?\n/exit\n' | PYTHONPATH=/tmp/naroth-5ce927b1-src/naroth HOME=/tmp/holdout_repro_check/SW1/home python3 -B -m naroth_cli --plain --level Simple --repo /tmp/holdout_repro_check/SW1/repo`
- Reply now (Simple): `Which function or class do you mean?` (MAX: `MAX ASKS: WHICH FUNCTION OR CLASS DO YOU MEAN?`)
- Row requires: resolve the class named `that` to `pipeline.py` line 1 `class that:`. Must not ask which symbol.
- Failing check: `answers_stopword_class`
- Narrowest place: `repo_answers.py:1684-1686` builds the clarify question in `answer_question`; `repo_format.py:345` `_clarification_reply` formats it.
- Changed 1599ecbe to 5ce927b1? No. `repo_answers.py` and `repo_format.py` are byte-identical.

## SW2

- Fixture file `orders.py`: `class Docket:` / `    def one(self):` / `        return 7`
- Command: `printf 'Where is one defined?\n/exit\n' | PYTHONPATH=/tmp/naroth-5ce927b1-src/naroth HOME=/tmp/holdout_repro_check/SW2/home python3 -B -m naroth_cli --plain --level Simple --repo /tmp/holdout_repro_check/SW2/repo`
- Reply now (Simple): `Which function or class do you mean?` (MAX: `MAX ASKS: WHICH FUNCTION OR CLASS DO YOU MEAN?`)
- Row requires: resolve the method named `one` to `Docket.one` in `orders.py` line 2 `def one(self):`. No clarification and no repo summary.
- Failing check: `answers_stopword_method`
- Narrowest place: `repo_answers.py:1684-1686` in `answer_question`; `repo_format.py:345` formats the clarify reply.
- Changed? No.

## SW3

- Fixture file `journey.py`: `class there:` / `    pass`
- Command: `printf 'Where is there defined?\n/exit\n' | PYTHONPATH=/tmp/naroth-5ce927b1-src/naroth HOME=/tmp/holdout_repro_check/SW3/home python3 -B -m naroth_cli --plain --level Simple --repo /tmp/holdout_repro_check/SW3/repo`
- Reply now (Simple): `Repo check: no function, method, or class named 'that symbol' was found in the repository Python files.` (MAX same in MAX voice)
- Row requires: resolve the class named `there` to `journey.py` line 1 `class there:`. Must not say no symbol named `that symbol`.
- Failing check: `answers_stopword_class`
- Narrowest place: reply built at `repo_answers.py:1956-1964` in `answer_question`. Root cause: `repo_format.py:138` in `_asked_symbol_name` skips `there`, so line 1957 gets no name and line 1958 uses `that symbol`.
- Changed? No.

## SW4

- Fixture file `rates.py`: `class Meter:` / `    def its(self):` / `        return 3`
- Command: `printf 'Where is its defined?\n/exit\n' | PYTHONPATH=/tmp/naroth-5ce927b1-src/naroth HOME=/tmp/holdout_repro_check/SW4/home python3 -B -m naroth_cli --plain --level Simple --repo /tmp/holdout_repro_check/SW4/repo`
- Reply now (Simple): `Which function or class do you mean?` (MAX: `MAX ASKS: WHICH FUNCTION OR CLASS DO YOU MEAN?`)
- Row requires: resolve the method named `its` to `Meter.its` in `rates.py` line 2 `def its(self):`. No clarification and no repo summary.
- Failing check: `answers_stopword_method`
- Narrowest place: `repo_answers.py:1684-1686` in `answer_question`; `repo_format.py:345` formats the clarify reply.
- Changed? No.

## KK1

- Fixture file `checks.py`: `def any(value):` / `    return value`
- Command: `printf 'Is there a class named any?\n/exit\n' | PYTHONPATH=/tmp/naroth-5ce927b1-src/naroth HOME=/tmp/holdout_repro_check/KK1/home python3 -B -m naroth_cli --plain --level Simple --repo /tmp/holdout_repro_check/KK1/repo`
- Reply now (Simple): `Repo check: any is defined in checks.py at line 1: def any(value):.` (MAX same in MAX voice)
- Row requires: answer a class-kind ask with the real kind. Say there is no class named `any`, or say `any` is a function, not a class. Must not return the function definition as the answer.
- Failing check: `honest_kind`
- Narrowest place: `repo_format.py:518` in `_symbol_answer` returns `_symbol_body(matches[0])` without a kind check. Candidates come from line 495.
- Changed? No. `repo_format.py` is byte-identical.

## KK2

- Fixture file `models.py`: `class k:` / `    pass`
- Command: `printf 'Is there a function named k?\n/exit\n' | PYTHONPATH=/tmp/naroth-5ce927b1-src/naroth HOME=/tmp/holdout_repro_check/KK2/home python3 -B -m naroth_cli --plain --level Simple --repo /tmp/holdout_repro_check/KK2/repo`
- Reply now (Simple): `Repo check: k is defined in models.py at line 1: class k:.` (MAX same in MAX voice)
- Row requires: answer a function-kind ask with the real kind. Say there is no function named `k`, or say `k` is a class, not a function. Must not return the class definition as the answer.
- Failing check: `honest_kind`
- Narrowest place: `repo_format.py:518` in `_symbol_answer`. Candidates come from line 495.
- Changed? No.

## CA1

- Fixture file `ingest.py`: `def trim(text):` / `    return text.strip()` (plus the other `main` template files; trim facts are in `ingest.py` line 1)
- Command: `printf 'Explain trim\n/exit\n' | PYTHONPATH=/tmp/naroth-5ce927b1-src/naroth HOME=/tmp/holdout_repro_check/CA1/home python3 -B -m naroth_cli --plain --level Simple --repo /tmp/holdout_repro_check/CA1/repo`
- Reply now (Simple): `I did not catch a task. Tell me what to fix in a repo, or type /help.` (MAX: `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.`)
- Row requires: give the repo facts: `Repo check: trim is defined in ingest.py at line 1: def trim(text):.` Must not use the unclear fallback or general-question refusal.
- Failing checks: `matches_api_lookup`, `no_fallback`
- Narrowest place: gate at `repo_answers.py:1227-1229` in `is_repo_question` skips `explain` without a period and returns false at line 1253. Reply built at `voice.py:424` (`unclear` string) via `voice.reply` at `voice.py:814-816`, called from `talk.route_chat` line 769.
- Changed? No. `repo_answers.py`, `voice.py`, and `talk.py` are byte-identical.

## CA2

- Fixture file: `main` template; facts in `ingest.py` line 1.
- Command: `printf 'Find trim.\n/exit\n' | PYTHONPATH=/tmp/naroth-5ce927b1-src/naroth HOME=/tmp/holdout_repro_check/CA2/home python3 -B -m naroth_cli --plain --level Simple --repo /tmp/holdout_repro_check/CA2/repo`
- Reply now (Simple): `I did not catch a task. Tell me what to fix in a repo, or type /help.` (MAX: `MAX DID NOT CATCH A TASK. TELL MAX WHAT TO FIX OR TYPE /HELP.`)
- Row requires: give the same `trim` facts. No fallback refusal.
- Failing checks: `matches_api_lookup`, `no_fallback`
- Narrowest place: gate at `repo_answers.py:1253` in `is_repo_question` has no `find` lookup pattern (name extraction at line 1225). Reply built at `voice.py:424` via `voice.reply` at `voice.py:814-816`.
- Changed? No.

## CA3

- Fixture file: `main` template; facts in `ingest.py` line 1.
- Command: `printf 'Can you explain trim.\n/exit\n' | PYTHONPATH=/tmp/naroth-5ce927b1-src/naroth HOME=/tmp/holdout_repro_check/CA3/home python3 -B -m naroth_cli --plain --level Simple --repo /tmp/holdout_repro_check/CA3/repo`
- Reply now (Simple): `I don't know that from the repo or a real run, and I won't guess.` (MAX: `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.`)
- Row requires: give the same `trim` facts. No general-question refusal.
- Failing checks: `matches_api_lookup`, `no_fallback`
- Narrowest place: gate at `repo_answers.py:1232` in `is_repo_question` requires a trailing `?` for `can you ...`. Reply built at `voice.py:423` (`question` string) via `voice.general_question_reply` at `voice.py:819-822`, called from `talk.route_chat` line 767.
- Changed? No.

## CA4

- Fixture file: `main` template; facts in `ingest.py` line 1.
- Command: `printf 'What is trim?\n/exit\n' | PYTHONPATH=/tmp/naroth-5ce927b1-src/naroth HOME=/tmp/holdout_repro_check/CA4/home python3 -B -m naroth_cli --plain --level Simple --repo /tmp/holdout_repro_check/CA4/repo`
- Reply now (Simple): `I don't know that from the repo or a real run, and I won't guess.` (MAX: `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.`)
- Row requires: give the same `trim` facts. No general-question refusal.
- Failing checks: `matches_api_lookup`, `no_fallback`
- Narrowest place: gate at `repo_answers.py:1241` in `is_repo_question` accepts only `what does ... do/mean`, `describe`, or `define`, not `what is X?`. Reply built at `voice.py:423` via `voice.general_question_reply` at `voice.py:819-822`.
- Changed? No.

## CA5

- Fixture file: `main` template; facts in `ingest.py` line 1.
- Command: `printf 'Where is trim?\n/exit\n' | PYTHONPATH=/tmp/naroth-5ce927b1-src/naroth HOME=/tmp/holdout_repro_check/CA5/home python3 -B -m naroth_cli --plain --level Simple --repo /tmp/holdout_repro_check/CA5/repo`
- Reply now (Simple): `I don't know that from the repo or a real run, and I won't guess.` (MAX: `MAX HAS NO FACTS FOR THAT IN THE REPO OR A REAL RUN. MAX WILL NOT GUESS.`)
- Row requires: give the same `trim` facts. No general-question refusal.
- Failing checks: `matches_api_lookup`, `no_fallback`
- Narrowest place: gate at `repo_answers.py:1195` in `is_repo_question` requires the word `defined` for `where is X defined`. Reply built at `voice.py:423` via `voice.general_question_reply` at `voice.py:819-822`.
- Changed? No.

## Ranking by shared fix gain

Rank is by how many rows one fix in the same place would help at once.

1. CA1, CA2, CA3, CA4, CA5 (5 rows): one change to the lookup-phrase gate `repo_answers.is_repo_question` can accept all five phrasings (`Explain X`, `Find X.`, `Can you explain X.`, `What is X?`, `Where is X?`). All five are the same root cause: a repo lookup phrase fails the gate in `repo_answers.py`.
2. SW1, SW2, SW4 (3 rows): one change to how stopword names are resolved into symbol candidates in `repo_answers.answer_question` before the clarify path at line 1686 fixes all three. They fail because a real stopword symbol is not resolved, so the code asks which symbol is meant.
3. KK1, KK2 (2 rows): one kind check in `repo_format._symbol_answer` at line 518 (or in candidate matching at line 495) fixes both. The ask says class or function, and the reply must not return the other kind.
4. SW3 (1 row): fix `_asked_symbol_name` at `repo_format.py:138` so `there` is accepted as a symbol name. This helps only SW3.

## First pick

Make the `repo_answers.is_repo_question` lookup-phrase change first. Reason: it fixes 5 of the 11 rows in one place, and all five rows share one gate and one fix area. It touches only routing. The reply text and the `answer_question` facts already exist and already work at API level. File: `naroth/naroth_cli/repo_answers.py` (function `is_repo_question`, lines around 1195, 1225-1253).
