# v0.63 Learning efficiency experiment

Two separate 120-update experiments from v0.60 (390,144 parameters): uniform sampling versus loss-prioritized sampling, each with identical 4-record legacy replay budget per batch. 1,000 distinct new training records, 2,166 replay records, one seed. Normalized new test prompts are disjoint from this run's training and replay. Alternate phrase variants occur in training on other trees.

| Common test groups (AST exact match) | v0.60 | Uniform | Priority |
|---|---:|---:|---:|
| New three-operation trees | 0/32 | 8/32 | 5/32 |
| New trees with alternate wording | 0/32 | 0/32 | 0/32 |
| Four-operation trees | 0/32 | 0/32 | 0/32 |
| Prior composition | 49/64 | 41/64 | 45/64 |
| Legacy rehearsal | 32/32 | 31/32 | 32/32 |
| Total | 81/192 | 80/192 | 82/192 |

Full finite-domain behavioral matches for the 96 fresh prompts: 0, 10, 7 respectively. Uniform visited 763 distinct training examples in 6.57 training seconds; priority visited 977 in 7.07 seconds. Neither shows clear overall superiority; both regress on prior composition. No automatic promotion.

Separate deterministic composition63.py parser handles the explicitly parenthesized arithmetic grammar (15 known phrases, 5 operations). It matched all 160 arithmetic cases, 20,000 finite-domain input checks, with 8.56 ms aggregate generation time on test container (excludes input checks and startup). This is a bounded symbolic tool, not neural learning or general natural-language understanding. 32 focused regression tests passed across existing and new modules. No generated source execution. Both neural checkpoints and existing models are preserved in the separate archive with reproducible trial, full evaluations, and launch63.sh.

Uniform checkpoint SHA-256: 07dda0eac45efb944a82f1cc1a5c80ab142be581b47fc3c043d06d6046ccc162
Priority checkpoint SHA-256: a4d45acf463f78fb663b2ef5bfd2c39864d36ecae45766d82f71c85b6de4f197
Archive Seth-Native-v0.63-Learning-Efficiency.zip SHA-256: 6778bf8213d1e2b61b5c1fc66779a913bfbc7a04a1c5b3e1b83399c07358d136

The source compiler is published; binary weights remain in the separately delivered archive. Website unchanged. Codex parity and broad intelligence unmeasured.
