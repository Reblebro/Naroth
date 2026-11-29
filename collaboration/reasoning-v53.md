# v0.53 Native reasoning candidate

This update includes an independently packaged experimental checkpoint, not a replacement for the current native models. The candidate is derived from the v0.49 composition specialist at step 11450. A fixed 300-step supervised training run used 4,800 new synthetic expression-transfer examples, replay from 2,400 original-template examples, and existing retrieval training records. No generated code was executed.

| Evaluation group | Original specialist | Candidate |
| --- | ---: | ---: |
| Expanded templates, new identifiers | 4/96 | 22/96 |
| Templates withheld from this training generator | 0/32 | 0/32 |
| Legacy composition | 28/64 | 28/64 |
| Plain completion | 22/38 | 27/38 |
| Legacy reference | 21/48 | 10/48 |
| Aggregate | 75/278 | 87/278 |

The AST exact-match comparison is narrow and does not measure broad intelligence. The candidate is not promoted: the legacy reference regression is significant and withheld-template generalization did not improve. Original weights remain available.

Candidate parameters: 266400. Candidate training step: 11750. Candidate SHA-256: 879a42dc142f97bca83be161f61555b7fdc0e48bcaf95133a426dc04581db5a6.

The separately supplied Seth-Native-v0.53-Reasoning-Candidate.zip contains the checkpoint, reproducible trial script, case-level evaluation, and a verified inference demo. This GitHub commit documents the experiment; it is not a release asset or a deployed model.
