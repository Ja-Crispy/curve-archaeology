# phases/ — one directory per phase

Layout from `PROPOSAL.md` §4 (`phases/p0 .. p7/`) and §5–§6. Phase 0 blocks everything; Phases 1, 2, 5 and 6 then run in parallel; Phase 3 reuses the Phase 2 survey; Phase 4-DualEC reuses Phase 2/3 tooling; Phase 7 starts once any gate passes. Each phase ends at a gate: write `reports/phaseN.md` and **stop** for user sign-off (CLAUDE.md rule 6). At 100 % of a phase's time box, write the gate report with what exists (rule 14). A prior-art sweep opens each phase and precedes each gate report (rule 12).

| Phase | Directory | Question / target | Gate report | Depends on | Budget (§6) |
| --- | --- | --- | --- | --- | --- |
| 0 — environment and ground truth | `phases/p0/` | reproduce the published seeds/base points bit-exactly; pin every primary source; verify every generator with two vectors; benchmark SEA | `reports/phase0.md` (Gate 0) | — | 3–5 days (engineering, not CPU) |
| 1 — the unexplained candidate filter | `phases/p1/` | why ~half of the 21 acceptable NIST/X9.62 candidates were passed over; labels carry 18.4 bits, budget N ≤ 256 rules (`registry/phase1_families.yaml`) | `reports/phase1.md` (Gate 1) | 0 | census 46 CPU-min (measured); analysis + archive |
| 2 — B-163 seed, unexplained NIST base points, the halved binary clock | `phases/p2/` | 2a B-163 seed origin; 2b base points of P-224/256/384/521 and the binary curves; 2c `srand48(t/2)` alternatives | `reports/phase2.md` (Gate 2) | 0 | hours to 1 CPU-day |
| 3 — SECG / secp256k1 base points | `phases/p3/` | the stored strings behind the `G/2` structure and the last-digit rule (the `G/2` observation itself is public and confirmed) | `reports/phase3.md` (Gate 3) | 0, 2 (survey) | minutes; residue analysis dominates |
| 4-DualEC — Dual_EC_DRBG point Q | `phases/p4/` | exoneration / recoverable trapdoor / inconclusive; **strict disclosure gate** (rule 13): no `d`, `e` or seed is ever committed | `reports/phase4-dualec.md` (Gate 4-DualEC) | 0, 2/3 (tooling) | hours to ≈1 CPU-day |
| 5 — FRP256v1, SM2, GOST curves | `phases/p5/` | first: reproduce the pilot's CryptoPro-C Procedure A′ prime result; then structured-seed tests, selection sub-problems, RFC 4357 triples | `reports/phase5.md` (Gate 5) | 0, 1, 3 | time-boxed 2 weeks |
| 6 — Kuznyechik/Streebog S-box residue, shuffle archaeology | `phases/p6/` | 6a π accounting (quantified residue; never Tier A); 6b S-box sets (354–1684 bits) via shuffle inversion; 6c TC26 siblings | `reports/phase6.md` (Gate 6) | 0 | time-boxed 2 weeks |
| 7 — write-up and disclosure preparation | `phases/p7/` | reproduction scripts (< 100 lines) per positive; hypothesis tables + `search_bits` per negative; novelty audit against `registry/prior_art.yaml`; archive/FOIA preparation — the user makes all contact | — | any gate passed | — |

Shared infrastructure sits outside `phases/`: `gens/` (bit-exact PRNGs), `solvers/`, `x962/`, `curves/`, `data/params/`, `data/candidates/`, `registry/`, `reports/`, `research/`.
