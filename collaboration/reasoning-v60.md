# v0.60 Compositional arithmetic candidate (Seth.Main)

Actual local native-model experiment: expanded v0.59 expression specialist from two to three transformer blocks, context 192 to 320 bytes, 266,400 to 390,144 parameters. The extra residual block was initialized as an identity and the old position embeddings copied; measured maximum initial logit drift on a fixed random input was 0.0. 350 supervised updates, 2,090 distinct normalized training records and 76 replay records. Older models are preserved.

| Same evaluation prompts | v0.59 AST match | v0.60 AST match |
|---|---:|---:|
| Held-out operand trees | 0/32 | 32/32 |
| Withheld operator pairs | 0/32 | 17/32 |
| Withheld wording | 0/32 | 3/32 |
| Three-operation trees | 0/32 | 0/32 |
| Legacy rehearsal | 32/32 | 32/32 |
| Aggregate | 32/160 | 84/160 |

A separate restricted integer AST interpreter (no generated Python execution) checked 125 input tuples per fresh prompt. Entire-input-domain matches: 1/128 -> 52/128. Matching individual inputs: 561/16000 -> 7101/16000. This finite domain does not prove correctness. Training and fresh prompt sets are disjoint after normalization; prior exposure is not excluded. Legacy rehearsal is not held out. 23 focused tests passed. Default candidate demonstration produces p * q + r for (p + q) * r, which is incorrect; no promotion. Codex not tested.

Checkpoint SHA-256: 099d4c4cd6902f33ebe0cfc3cd095af0640ddbe00eb5812e2edcc56240db1e8a
Separate archive: Seth-Native-v0.60-Composition-Candidate.zip
Archive SHA-256: 0f608bb26c16557a71ec75eae4852e344b4302b0776316914ed7e1c69c5f63b6

The downloadable archive contains weights, reproducible trial, case-level evaluation, interpreter results and launcher. This commit is a development record, not a binary release or deployed model. Existing v0.52 mailbox cannot invoke the new checkpoint. Website and update channel unchanged.
