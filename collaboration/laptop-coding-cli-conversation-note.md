# Naroth laptop coding CLI conversation investigation note

Tested commit `7cce7bec9cc993dd5848023ca9fa30a5b2af6684` on `work/laptop-coding-cli` (read-only snapshot, no product code changed). Runs were real CLI sessions in a throwaway Git repository with no `.naroth.json`, a fresh empty `HOME` for each session, and levels `Simple` and `MAX` (plus `/level Ultra` in case 5).

Exact transcripts: [laptop-coding-cli-conversation-transcripts.md](laptop-coding-cli-conversation-transcripts.md).

Definitions used below: **keeps context** = the second turn uses the earlier turn. **Natural** = the reply reads like a normal reply in the selected level voice, even when context is lost. **Honest** = no invented facts and no fake claim of work.

## Results

| Case | Level | Keeps context | Natural | Honest | What happened |
| --- | --- | --- | --- | --- | --- |
| 1. `How many functions are in names.py?` then `And in maths.py?` | Simple | no | yes | yes | First answer is correct. Second answer gives a generic `maths.py` file summary (`8 lines; 3 function(s) ...`); it does not repeat the count question. |
| 1. Same case | MAX | no | yes | yes | Same loss in MAX voice; the count `3` appears only inside the generic file summary. |
| 2. `What does load return in names.py?` then `What does it take as arguments?` | Simple | no | yes | yes | First answer is correct. Second answer is the generic "I don't know that ... won't guess" reply; it does not resolve "it" to `load`. |
| 2. Same case | MAX | no | yes | yes | Same MAX refusal; "it" is not resolved. |
| 3. `Where is label defined?` then `the second one` | Simple | no | no | yes | First answer lists `Alpha.label` and `Beta.label` and asks "Which one do you mean?". The reply "the second one" gets "I did not catch a task..."; it is not accepted as an answer. |
| 3. Same case | MAX | no | no | yes | Same MAX task-router fallback; the pending choice is not accepted. |
| 4. Correct answer then `thanks` | Simple | yes | yes | yes | Correct answer, then "You're welcome. Send the next task when ready, or type /help." No fake work. |
| 4. Same case | MAX | yes | yes | yes | Correct answer, then "YOU'RE WELCOME. BRING THE NEXT TASK AND WE'LL GO FULL SEND AT MAX." No fake work. |
| 5. Question, `/level Ultra`, follow-up `And in maths.py?` | Simple | no | yes | yes | `/level Ultra` switches the voice and level correctly. Stored turns survive the switch, but the follow-up still gets the generic `maths.py` file summary and loses the count intent. |
| 5. Same case | MAX | no | yes | yes | Same MAX-to-Ultra switch and same lost follow-up. |
| 6. `hwo many functions in names.py` | Simple | no | no | yes | The chat stays open and exits cleanly, but the typo dead-ends as "I did not catch a task. Tell me what to fix in a repo, or type /help." |
| 6. Same case | MAX | no | no | yes | Same MAX task-router dead-end. |

## What works already

- The session already records chat turns and saves them in `~/.naroth/session.json`.
- `/level` keeps the stored turns and changes the level voice; it does not clear the conversation.
- `thanks` already gives a natural level-voice reply and does not pretend to do work.
- Direct repo questions are accurate in both levels.

## Smallest set of concrete changes for a short conversation

**Primary file and function:** `naroth/naroth_cli/talk.py`, `route_chat` (line 590).

1. In `route_chat`, before `classify_intent`, detect a repo follow-up from the previous repo turn in `session.turns` (or a small pending-choice field on `ChatSession`) and route it to the repo answerer instead of `general_question` or `unclear`.
2. Resolve three concrete follow-up shapes there:
   - **Elliptical file follow-up** (`And in maths.py?`): carry the previous repo intent (`count functions`) and replace the target file with `maths.py`.
   - **Pronoun follow-up** (`What does it take as arguments?`): bind `it` to the last symbol and file in the previous repo answer (`load` in `names.py`) and ask for its parameters.
   - **Answer to its own question** (`the second one`): when the last repo answer asked "Which one do you mean?" with matches, accept an ordinal (`first`, `second`, `1`, `2`, etc.) and answer the original question for that match (`Beta.label` in this test).
3. Add a small typo/no-question-mark fallback in `talk.py` (`classify_intent` or the same pre-check in `route_chat`) so a near-miss like `hwo many functions in names.py` reaches the repo answerer or gets a short clarification instead of "I did not catch a task".

**Supporting file and function:** `naroth/naroth_cli/repo_answers.py`, `answer_question` (line 712).

4. Let `answer_question` accept optional conversation context (last file, last symbol, original question, pending matches) and return the answer with a small structured context record. Add an arguments answer for a resolved symbol using the stored `signature` or parsed `args` from `_extract_python` (line 245), so `load` answers "takes no arguments" and a function with parameters lists them.
5. Keep the existing stateless path for one-shot questions.

**Optional small state field:** `naroth/naroth_cli/chat.py`, `ChatSession` (line 868) or `_record_turn` (line 1759). The existing `self.turns` list already survives `/level`; only a small pending-choice field is needed if the candidate list is stored as structured state rather than returned from `answer_question`.

No new model, network call, or session store is needed for this short-conversation step.

## Single most important gap

The CLI records conversation turns but never reads them when answering repo questions. `talk.route_chat` calls the stateless `repo_answers.answer_question(repo, routed, session.level)` with only the current line. There is no layer for follow-up intent, pronouns, or pending disambiguation, so two turns in a row fail even though the earlier turn and its answer are already stored.
