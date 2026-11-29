# v0.54 Rehearsal candidate

A separate native checkpoint continued from v0.53, with 400 supervised updates (11,750 to 12,150). The training pool contains 5,600 expanded expression exercises, 3,200 legacy composition exercises and 4,800 fresh reference exercises, plus existing ordinary corpus replay. Each batch contains 8/4/8/4 records from those four sources, respectively.

Common 326-case AST exact-match evaluation:

| Group | Original | v0.53 | v0.54 |
|---|---:|---:|---:|
| Expanded, unfamiliar prefix | 1/112 | 1/112 | 2/112 |
| Templates withheld from this run | 0/48 | 0/48 | 0/48 |
| Legacy composition, unfamiliar prefix | 6/64 | 3/64 | 6/64 |
| Plain completion | 22/38 | 27/38 | 32/38 |
| Legacy reference, fresh identifiers | 26/64 | 21/64 | 58/64 |
| Aggregate | 55/326 | 52/326 | 98/326 |

The fresh test groups differ from v0.53's historical evaluation, so compare only columns here. Plain cases are reused. Unknown prefixes and withheld templates remain major limitations. This is not a general intelligence measure and weights are not automatically promoted.

Candidate parameters: 266400. SHA-256: 058fc88a58182f43c5bd6b2939ae100dea58fc066e46e8700a1048f8e438f203. The separate Seth-Native-v0.54-Rehearsal-Candidate.zip includes actual weights, evaluation case records, training script, log and verified inference demonstration. This source commit is not a GitHub Release or deployed model.
