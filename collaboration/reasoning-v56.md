# v0.56 Specification specialist (Seth.Main)

Isolated original-model training: 600 supervised updates (12,850 to 13,450), 461 distinct new English-specification exercises, 15 expression types. The v0.54 plain model and v0.55 normalized reference model remain unchanged. No source execution or automatic promotion.

| Common specification tasks | v0.1 raw | v0.55 raw | v0.56 raw |
|---|---:|---:|---:|
| Familiar wording, disjoint variable names | 0/116 | 0/116 | 111/116 |
| Withheld wording | 0/110 | 0/110 | 5/110 |
| Five withheld operation combinations | 0/40 | 0/40 | 0/40 |

The raw specialist loses plain completion ability (0/38), so the packaged workshop keeps prior explicit routing. On the prior 338-case routed reference/plain suite, original v0.1 scored 0/338 and v0.55 scored 276/338. Combining these disjoint task groups, counting the reused plain cases once, gives v0.1 0/604, v0.55 workshop 276/604 and v0.56 workshop 392/604. Many familiar normalized reference structures overlap prior training; earlier exposure to withheld operations is not excluded. This is a retrospective narrow AST-match suite, not a broad intelligence measure. Codex was not run on these tests. Relative improvement from zero is undefined. The original v0.1 demonstration was separately verified to produce a + b.

v0.1: 257,184 parameters, 96-byte context, 1,500 checkpoint updates. v0.56 specialist: 266,400 parameters, 192-byte context, checkpoint step 13,450. The new checkpoint SHA-256 is 2784b3c55924fd6dc9f6774f7d822b6250dc65aeb7906adc4cd0e49c66b467b1.

Archive: Seth-Native-v0.56-Specification-Specialist.zip, SHA-256 fd0a0e86f313eccf73bdf1a7bb8f26920f7dd72e0b103d106f8fc6ecbe55220f. Eight existing coding tests passed, default inference demonstration passed, all four checkpoint hashes and ZIP integrity verified. The separate download includes original and candidate checkpoints, source, launch script, trial logs and per-case evaluation. This commit is a development record, not a published GitHub release or installation. Website unchanged.
