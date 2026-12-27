# phases/p2/basepoints — Phase 2b: the y-sign rule and the seeded FreeLIP sweep (builder `ysign`)

Pre-registered in `preregistration.yaml` (sha256 `3b6000d1cb2c7d184529a903208d73dec843f3f0cd24c72d494835ff8911a105`,
written 2026-12-25 07:56 UTC on commit 929b0f0, before any evaluation; `evaluate.py` refuses to run if the hash
changes). Full numbers in `results.json`; notes in `research/ysign.md`; registry rows in `registry_rows.yaml`.

## Task A — the y-coordinate of the six explained X9.62 points

Target: 6 sign bits (published Gy == α^((p+1)/4) mod p ?) for prime192v1/v2/v3, prime239v1/v2/v3 — capacity
6 bits, **accounting-only** by PROPOSAL §2 rule 7. 61 pre-registered rules (9 deterministic/Lucas, 13 stream or
value bits × 4 mappings); `search_bits = log2 61 = 5.93`; survival threshold 6/6.

| result | value |
| --- | --- |
| rules at 6/6 | **2**: `f10-m1` (y canonical iff seed even — the pilot lead) and `f5-m1` (y canonical iff the low bit of the zseed state at draw 7, the last discard, is 0) |
| match histogram (61 rules) | 0:2 1:4 2:11 3:26 4:11 5:5 6:2 |
| margin of a survivor | 6 − 5.93 = **0.07 bits → noise** |
| null control (1000 random 6-bit sign vectors) | **604/1000 have at least one rule at 6/6** (best score 5 in the other 396): the rule family saturates the target |
| planted control | 61/61 rules recovered at 6/6 from their own prediction |
| deterministic rules | D1 canonical 3/6, D2 negative 3/6, D3 smaller 4/6, D4 larger 2/6, D5 even 3/6, D6 odd 3/6, D7 Lucas (first working P) 5/6, D8/D9 Lucas with stream P 3/6 |

Reading: a 6-bit target cannot discriminate 61 rules; the two survivors are exactly what chance predicts (60 %).
`f5` and `f10` coincide on all six seeds (the state parity after 7 multiplications by 3^121 mod 2^107−1 happens to
equal the seed parity for 20000, 20512, 20517, 20420, 20507, 20509), so the lead has a second, mechanistically
cleaner reading — "`if (zrandom(2)) y = p − y` drawn before x, with a 6-draw primality call" — but no artefact
exists to test it. Neither is a rule; both are logged.

NIST consistency (stream-free rules only): P-256/P-384/P-521 published y **is** α^((p+1)/4) (3/3, rule D1);
P-224 (p ≡ 1 mod 8) published y is **not** the FreeLIP `zsqrtmod` (Tonelli–Shanks, smallest prime non-residue)
root; the Lucas rule D7 (X9.62 D.1.4 Algorithm 3 with P = 1, 2, 3, … until it outputs) gives the published y for
P-224 (P = 5), P-256 (P = 1), P-521 (P = 1) and not P-384 (P = 8) — 3/4, a 1-bit-per-curve observation.

## Task B — seeded FreeLIP sweep for P-224 / P-256 / P-384 / P-521 Gx

Model (H-B1): `zrstarts(s)`; D ∈ {0, 7, 14, 50, 57, 100} single-limb discards (0/1/2 seven-round or 50-round
primality calls); `zrandomb(p)` candidates (L = limbs(p)+1 limbs, most-significant first, mod p), each rejected
candidate L limbs, until x³−3x+b is a residue; P-224 also under D.1.4 Algorithm 3 with P = `zrandomb(p)` draws
(variable consumption, simulated exactly). NBITS ∈ {26, 30, 62}. Seeds: all of [0, 2^20) plus 154,885 structured
extras (8-digit dates 1997–1999; the ten `srand48` timestamps of the seed program under t, ⌊t/2⌋, 2t, ±3600 s) =
1,203,461 seeds. H-B2 (exploratory superset): any window of L ∈ {limbs(p), limbs(p)+1} consecutive limbs, either
order, anywhere in the first 512 draws. H-B3: the unseeded stream (7157891) to 2^22 draws.

| hypothesis | hits on the 4 Gx | search_bits (actual / registered) | controls | status |
| --- | --- | --- | --- | --- |
| H-B1 structured sweep | **0** | 26.69 / 26.76 | known six 6/6 at D = 7; planted 120/120; null 0/1000 | negative |
| H-B2 position-free scan | 0 | 34.76 / 34.8 | planted 120/120 at the generating position; null 0/1000 (every position, every layout) | negative (exploratory) |
| H-B3 default stream, 2^22 draws | 0 | 27.58 | same scanner; 332 anchor survivors, none verifies | negative (exploratory) |

Method: lossless. For each (p, NBITS, L) the bit-fields of x_raw = Gx + k·p that cannot depend on k (up to one
carry/borrow) are precomputed; the stream is tested by set intersection on the widest field (26–62 bits) and
every survivor is verified by full reduction. (P-256, NBITS 62, L = 6) has no such field and every window is
reduced directly. 48,567 anchor survivors over 1.2 M seeds × 512 draws × 26 layouts, 0 false verifications.
NBITS-62 rejection events (2^-45 per draw): none occurred. CPU 1,912 s on two workers (≈16 min wall).

At NBITS 26 this sweep is a strict subset of the state-complete CVP negative (`solvers/zr_state.py`,
`solvers/test_report_full.json`); what it adds is NBITS 30/62, the explicit call-structure (discards) model, the
Lucas draw-consumption model for P-224, the structured seed lists and the default stream.

## Commands

```
. .venv/bin/activate && . .venv/ca_env.sh
python phases/p2/basepoints/evaluate.py ysign            # 2 s   -> results.json['task_a']
python phases/p2/basepoints/evaluate.py make-targets     # 1 s   -> controls_targets.json (120 planted + 1000 null)
python phases/p2/basepoints/evaluate.py sweep --worker 0 --workers 2 &   # 74 chunks of 2^14 seeds, resumable
python phases/p2/basepoints/evaluate.py sweep --worker 1 --workers 2     #   (sweep_chunks/*.json checkpoints)
python phases/p2/basepoints/evaluate.py default-stream   # 10 s
python phases/p2/basepoints/evaluate.py report           # classifies hits, scores controls -> results.json['task_b']
python phases/p2/basepoints/test_basepoints.py           # 13 checks
```

Files: `common.py` (parameters with two-source check, FreeLIP `zsqrtmod` port, D.1.3/D.1.4 Lucas, process
simulator, known-field analysis), `evaluate.py`, `test_basepoints.py`, `preregistration.yaml`, `results.json`,
`controls_targets.json`, `sweep_chunks/` (74 chunk files + default stream), `registry_rows.yaml`.
