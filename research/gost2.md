# research/gost2.md — Phase 5 GOST sibling targets (builder key `gost2`)

Date: 2026-12-25. Scope: `phases/p5/siblings/` and this file. Tags: `[FP]`
fetched primary, `[FS]` fetched secondary, `[C]` computed here, `[MU]`
memory, unverified.

## 0. Pre-registration (rule 2) — frozen before any search

`phases/p5/siblings/preregistration.yaml`, SHA-256
`12dec0f60567dce1b0784212934b8b122d0ad9630ff77f4f4575056f7d8cd66f`
(computed 2026-12-25 before the first run; `results.json` repeats it).

(sections 1–9 are written after the runs; see below)

## 1. Bottom line `[C]`

**All GOST sibling targets are negative at every pre-registered stage, with
passing rule-8 controls.** None of the fourteen RFC 4357 CryptoPro `(x0, c)`
words, their concatenations, the six `d` values, or the six 2001/2012 Weierstrass
`b` values is a run of consecutive outputs of any of the 31 catalogued stream
classes (rand48 family, every `rand()` table row, Delphi/Turbo Pascal `Random`,
VAX, MINSTD ×2, RANDU, PARI ≤ 2.3, Borosh, the GOST LCGs themselves with
small/any increments, MT19937 under its four seedings, BSD/glibc `random()`),
whether from an arbitrary state (stage F), from a small seed within the first
65 536 outputs (stage S), or from a documented unseeded stream within the first
2²⁴ outputs (stage D). The structured-choice questions (T3) are accounting-only
(§2 rule 7) and are answered as ranks under pre-declared orderings: `b = 166` is
**rank 1 of 1** (the only prime-order `b` in 1..166, DiSSECT reproduced by SEA),
`b = 32858` is **rank 80 of 80** (79 smaller prime-order `b` exist; DiSSECT's '80th admissible' reproduced, order = published `q`), `c = 0x123` is rank 1 under none of six
orderings, `x0 = 3` rank 2–3, `p = 2²⁵⁶ − 617` the 5th prime below 2²⁵⁶,
and the 512-A base-point `x = 3` is rank 2 of 2 (x = 1 is valid under both orderings). The TC26 twisted-Edwards
seeds (T2) were **not run**: they are not in the repository and their sources are
unreachable (§7).

## 2. Sources `[FP]`/`[FS]`

| what | source | sha256 | tag |
| --- | --- | --- | --- |
| `(x0, c, d)` of the 8 GOST R 34.10-94 sets | RFC 4357 §11.3, `SCRATCH/dl_gost_1/rfc4357.txt` (fetched 2026-12-24 by the gost agent) | 384473bc…6e21d2 | [FP], parsed by `parse_rfc4357_seeds.py`, cross-checked = `gens/vectors/gost_rfc4357.json` |
| 2001/2012 `b`, `p`, `a`, `q`, `x` | `phases/p5/gost_ec_params.json` (RFC 4357 §11.4, RFC 7836 App. A; = std-curves = gost-engine) | see that file | [FP] |
| Delphi/Turbo Pascal `Random` constants 134775813, 1, `Random(L)` = bits 63..32 of `seed·L` | Wikipedia LCG table, `SCRATCH/dl_gens_12/wiki_lcg.html` (row extracted by script) | dea0185a…7d058a | [FS]; no Borland RTL source reachable; C and Python transcriptions agree (single-path) |
| all other generator constants | `gens/` catalogue (verified rows; `research/gens.md`) | — | [FP]/[FS] as there |

Fetch attempts for the TC26 seeds (all 2026-12-25, via the proxy): mathnet.ru
`mvk261` full text and landing page — connection reset; ctcrypt.ru — 404;
ru.wikipedia GOST R 34.10-2012 — 429; api.semanticscholar.org — 429; GitHub
code search (`"1323565.1.024"`, `paramSetB seed Streebog`) — only RFC mirrors,
OID tables and libakrypt docs, no file carrying the 96-byte seeds (the libakrypt
and gost-engine/provider raw fetches returned error bodies). `pip`/PyPI has no
package carrying them (pygost: 404 on the JSON index).

## 3. Observations made *before* searching (recorded here for the registry, not tested as hypotheses)

- Every `d` has a 32-bit-word-aligned length: 672 (= 21 words exactly), 63 (2
  words), 223 (7), 414 (13), 255 (8), 288 (9 words exactly) bits. Two of six are
  exact multiples of 32 with the top bit set; the DER lengths (85, 8, 28, 52, 32,
  37 bytes) show CryptoPro emitted `d` as whole words. This is consistent with
  `d` being drawn by a word generator — which is exactly what stage F tests and
  rejects for the catalogued LCGs.
- The 16-bit Test set has `(x0, c) = (0x5EC9, 0x7341)`, `d = 2`: accounting only.

## 4. Pipeline `[C]` (`phases/p5/siblings/`, README.md)

`sweep_core.c` (31 stream classes, bit-exact against the `gens/` ports: `test_sweep.py`,
256 checks, 0 failures) runs three stages over one target table (22 real targets +
controls): **S** seeds 0..65535 × positions 0..65535 per class with a hash table
of every 64-bit window (all byte offsets, both endiannesses, both word orders);
**D** the 25 documented unseeded streams to 2²⁴; **F** window consistency from
any state (sorted-table solver for ≤ 24 hidden bits; the 40-hidden-bit `drand48`
byte window via `solvers/fingerprint.py`; the GOST LCGs with any increment via
`solvers/lcg_lattice.unknown_increment`). Threshold everywhere: 64 target bits
beyond what the hypothesis consumes; a hit is extended and scored by margin =
extended match_bits − search_bits.

| stage | hypotheses | search_bits | real hits | planted | null | wall |
| --- | --- | --- | --- | --- | --- | --- |
| S | 28 classes × 2¹⁶ seeds × 2¹⁶ positions × 5420 windows | 49.2 | 0 | 100/100 | 0/1000 | 1525 s (2 proc.) |
| D | 25 streams × 2²⁴ × 5420 | 41.0 | 0 | 100/100 | 0/1000 | 2 s |
| F (C, 20 classes) | 38 516 (generator, layout, offset) tests × state space | 63.2 (48-bit rows) / 47.2 (32-bit rows) | 0 | 2000/2000 | 0/1000 | 836 s |
| F byte lattice (`drand48`) | 1012 byte-aligned starts × 2 orders, lattice dim 10 | 58.0 | 0 | planted 100/100, null 0/1000 | | 283.6 s |
| F GOST any-c | 3856 word-sequence starts, c algebraic | 43.9 | 0 | planted 100/100, null 0/1000 | | — |
| G chain continuation | 7 × 2 states vs 14 words | 7.6 | 0 | n/a | 0/1000 | — |

Expected false-hit rates at the threshold: S ≈ 2^(49.2−64) ≈ 3·10⁻⁵, D ≈ 2^-23,
F ≈ 2^(63.2−64−…) — all consistent with the 0/1000 null controls.

Pairs alone (64 bits) cannot reach the stage-F threshold (32 fresh bits after the
first word): they are covered only by S, D and G, where the hypothesis itself is
≤ 49 bits. That limit was written into `preregistration.yaml` before the run.

## 5. Results per target `[C]` (`results.json`)

| target | bits | best tier reachable | S | D | F | verdict |
| --- | --- | --- | --- | --- | --- | --- |
| 7 `(x0, c)` pairs | 64 | B | 0 | 0 | n/a (below threshold) | negative (S, D, G) |
| `stream14`, `stream_x0`, `stream_c` | 448 / 224 / 224 | A | 0 | 0 | 0 | negative |
| `d` × 6 | 63–672 | B/A | 0 | 0 | 0 (d_cpC: 8 bytes, S/D only) | negative |
| `b` × 6 (2001 Test, CryptoPro-B, 512-A/B/C, 2012-256-A) | 254–512 | A | 0 | 0 | 0 | negative (rule-5 siblings, same run) |
| TC26 seeds × 2 | 768 | A | — | — | — | **not run** (no seed data) |

Nothing matched below Tier C either: no hit of any size was reported on a real
target, so there is no noise to log beyond the planted/null tables.

## 6. T3 — structured choices (accounting only, §2 rules 6–7) `[C]`

| choice | capacity (bits) | orderings | rank | residual |
| --- | --- | --- | --- | --- |
| `c = 0x123` (CryptoPro-C prime) | 9 | 6 pre-declared | O1 smallest c, p ≡ 3 (mod 4): rank 136 of 32696; O2 (mod 8, exploratory): rank 65 of 16390 (exploratory); O3 ascending-hex-digit constants: rank 3 of 6 (['0x1', '0x12', '0x123', '0x1234', '0x12345', '0x123456']); O4 integers: rank 291; O5 ASCII: no; O6 date: ambiguous | rank 1 under none → the ≈ 9-bit choice stands (log2 6 = 2.6 search bits) |
| `x0 = 3` | 2 | 3 | O1 (mod 4): rank 2 of 32766; O2 integers: rank 3; O3 smallest ≥ 2: rank 2 | 1–2 bits |
| `b = 166` (CryptoPro-A, p = 2²⁵⁶ − 617, a = p − 3) | 8 | 1 | **rank 1 of 1**: SEA (early abort) over b = 1..166: 155 aborted, 9 composite, 1 singular (b = 2), 1 prime (b = 166) | 0 bits — DiSSECT reproduced |
| `b = 32858` (CryptoPro-C, a = p − 3) | 15 | 2 | O1: **rank 80 of 80** (79 smaller prime-order b: 649, 759, 824, 827, 862, 871, 2532, …, 31592; 31 170 aborted, 1 607 composite, 1 singular); order at 32858 = published q; O2 hex/ASCII/date: none | ≈ 6.3 bits residual among the 80 admissible; DiSSECT's '80th' reproduced |
| `p = 2²⁵⁶ − 617` | 10 | 2 | O1 k-th prime below 2²⁵⁶: k = 5; O2 k-th prime ≡ 3 (mod 4) below 2²⁵⁶: k = 3 | 1.6–2.3 bits (−189, −357 skipped under O1; −189 and one more skipped under O2) |
| `x = 3` (512-A base point) | 2 | 2 | x = 1 already has a square right-hand side AND a point of order q: O1 rank 2 of 2, O2 rank 2 of 2 | 1 bit; x = 1 was valid (proposal confirmed) |

## 7. Not done / open

- **T2** not run (seeds unavailable; §2). Add `data/params/tc26_edwards_seeds.json`
  with URL + sha256 and the two 96-byte values; `sweep.py real_targets()` picks
  them up; rerun S/D/F; `search_bits` += log2(24/22).
- Delphi rows are `[FS]` single-path (documented constants only); the negative
  for them is "negative ([FS] generator)".
- Not covered (recorded, not negatives): Maple, FreeLIP limbs, GMP-LC chunks,
  PARI xorgens (post-2011), Wichmann–Hill, MIRACL, VB `Rnd`, MATLAB; seeds ≥ 2¹⁶
  (time-of-day seeds would need the rewind machinery on an actual hit); stream
  positions ≥ 2¹⁶ (S) / 2²⁴ (D).
- `search_bits` spent on the RFC 4357 targets so far: S 49.2, D 41.0, F 63.2
  (per generator-state size), byte lattice 58.0, GOST any-c 43.9, G 7.6 —
  to be entered in `registry/budget.yaml` by the lead (rows in `registry_rows.yaml`).

## 8. Verified and how `[C]`

- RFC 4357 §11.3 triples: parsed by script from the same fetched text the gens
  agent used (same hash); identical to the independent parse in `gens/vectors`.
- C stream classes: 31 × 8 seeds × 40 outputs equal the `gens/` Python ports
  (which carry the spec + runtime vectors), plus PARI's own `PariLCG` as a second
  reference for the PARI row.
- Procedure B′ reimplementation (chain continuation): regenerates `p` and `q` of
  all seven CryptoPro 34.10-94 sets bit-exactly from the RFC `(x0, c)`.
- Controls: every stage's planted ≥ 99 % and null 0/1000 through the identical code path (table above).
- `python phases/p5/siblings/test_sweep.py` → `256 checks, 0 failures`.
