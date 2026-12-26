# research/secg.md — Phase 3: SECG / X9.62 base points (builder key `secg`)

Tags: `[FP]` fetched primary, `[FS]` fetched secondary, `[C]` computed here, `[MU]` memory, unverified.
Code and data: `phases/p3/` (README there lists the commands). Registry rows: `phases/p3/registry_rows.yaml`.

## 0. Pre-registration and provenance

* `phases/p3/preregistration.yaml` written 2026-12-26 on branch head 5cd8291 before any run; frozen SHA-256
  `aede3537c7cc6ae8007961ddcbf59d638445d7832a3bf77b92cc0603a9e580e7`. `census.py`, `residue.py` and `test_p3.py`
  refuse to run if the file changes. Deviations from it are listed in §6 (none change a hypothesis space; two add
  exploratory targets, tagged).
* Curve parameters `[FP]`: SEC 2 v1.0 PDF (sha256 `d1b16728…10c8d3`, parsed into `data/params/secg.json` by the lead) for
  all 33 SEC 2 curves; the 18 `sect` field polynomials were **not** in `secg.json` (the lead's note in
  `research/x962.md`: glyph-encoded) — parsed here from the glyph-decoded text of the same PDF
  (`pdftext.decode_sec2v1_glyphs`, per-curve lines `f(x) = x^239 + x^158 + 1` etc.). SEC 2 v2.0 (sha256 `87b8f370…00f9952`)
  agrees on all 20 curves it retains. X9.62-1998 draft (sha256 `6cb44495…e2609da7`): the 7 J.5 prime examples from
  `data/params/x962_examples.json`; the **20 J.4 binary examples parsed here** (`phases/p3/params.py::parse_x962_binary`,
  names from the draft's own ASN.1 module listing `{ ID c2pnb163v1 } -- J.4.1, example 1`).
* Cross-checks `[FS]`: OpenSSL 3.0 `ecparam -param_enc explicit` for every curve it knows (55 of 60; not the four
  `c2onb` curves, not `c2pnb176w1`) and the std-curves database (all 60; the ONB entries carry no `y`). Every value used
  agrees with every available second source (`params_p3.json["curves"][*]["crosscheck"]`); G is on the curve by the
  pure-Python `x962/ec.py` and `n·G = O` by PARI for every curve kept.
* Excluded `[C]`: **`c2onb239v5`** — the printed base point has order `6n = #E`, not `n` (PARI `ellcard` = 6n,
  `ellorder(G) = 6n`; the parse agrees with std-curves). The X9.62-1998 draft's example 5 of J.4.5 is internally
  inconsistent (or `h·G` was intended). Recorded as an observation; not in the census.
* ONB curves `[C]`: `c2onb191v4/v5`, `c2onb239v4` are published in a type-II optimal normal basis. `params.py` maps them
  to a polynomial basis by a computed isomorphism (β = the NB element `(1 0 … 0)`; its minimal polynomial found by
  Gauss–Jordan on 1, β, …, β^m using the GNB multiplication rule of `x962/gf2m.py`). **The computed minimal polynomial
  equals the "irreducible polynomial f" the draft prints for each ONB field** (`D1010001 00000001 … 00000001` for m = 191,
  `D101 0001D101 …` for m = 239) — so the draft's f for ONB curves is the minimal polynomial of the normal element, and
  the "PB" used here is exactly the PB the draft names. `y(G)` for these three curves is decompressed here from the
  draft's compression bit (NB low bit of y/x), because no second source prints it; G passes the curve equation under the
  GNB rule, independent of the isomorphism.
* Digits of π, e, √2 `[C]`: computed by integer arithmetic (`constdigits.py`: Machin / series / isqrt, 2^18 hex digits and
  10^5 decimal digits each, 83 s); leading digits agree with the textbook values (test_p3.py §4).
* Prior-art sweep (rule 12), 2026-12-26: web search for public work on `G/2` and SECG base-point structure found (a) a
  Sage gist computing `G·(2⁻¹ mod n)` for several SECG curves (no claim), (b) a "cryptodeep" post *structural anomalies of
  base points in secpxxxk1 elliptic curves* that quotes the 166-bit `x(G/2)` (HTTP 403 — not read), (c) a Medium post
  *What's so special about 79be667e…* (not read). The October-2026 write-up itself (prior_art `secg-generator-writeup-2026`)
  has no reachable URL. Nothing found explains the stored strings.

## 1. Stage C — the census (`census.py`, `census.json`, `census_controls.json`)

Pipeline `[C]`: for every curve and every k ∈ {1..64} ∪ {h}, **every** solution R of `[k]R = G`: `R = (k⁻¹ mod n)·G + T`
for T in the k-torsion of the cofactor subgroup H (|H| = h, enumerated by closure over `n·P` for random P; element orders by
PARI `ellorder` with the factored group order). Every R with k ≤ 64 is re-checked by the pure-Python addition chain
(`x962/ec.py`), 8 per curve for the five Weil-method curves (h ≈ 2¹⁶ → 65 k translates each). Each coordinate of each R
is scored by the 11 pre-registered features (leading/trailing zeros, Hamming weight, printable-ASCII run, digit run,
longest common substring with π/e/√2 in hex and decimal); `structure_bits = max feature`; reporting threshold 24.
Binary curves are scored in the published polynomial basis and, where a pinned conversion exists (m = 163…571 from
FIPS 186-2 App. 6.9; the ONB curves through the isomorphism above), in the normal basis too.

* 59 curves (57 distinct: prime192v1 = secp192r1, prime256v1 = secp256r1), **691 808 coordinate values** scored,
  `search_bits_census = log2(691808) + log2(11) = 22.86`. Wall time 912 s (one process).
* Controls (rule 8): null — 20 random points per curve, 2 920 values, maximum `structure_bits` 13.3, **0 hits at 24**;
  planted — 100 trials (random curve, random k with the torsion-order constraint, random mode short/ASCII/π-digits,
  random torsion translate, `G' = k·(R + T)`): **100/100 recovered at rank 1** (`census_controls.json`).
* Positive controls from the proposal/pilot: secp256k1 `x(G/2) = 3b78ce563f89a0ed9414f5aa28ad0d96d6795f9c63`
  (166 bits, 90 leading-zero bits) — confirmed; sect163k1 (K-163) `x(G/2) = 23e21d6019e1211f6bd47ec180256e97`
  (126 bits) — confirmed; secp112r2 `4R = G` with `x(R) = x(G_secp112r1)` (translate 1 of 4) — confirmed (reuse stage).

Structured coordinates (`structure_bits ≥ 24`, 9 of 691 808; margin = structure_bits − 22.86):

| curve | k | translate | rep | x(R) | bits | feature | structure_bits | margin |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| c2tnb359v1 | 76 (= h) | 13 | pb | `152d52a6b92ceb34c0969c282324645cb` | 129 / 359 | lz | 230.0 | 207 |
| sect113r1 | 2 (= h) | 0 | pb | `3` | 2 / 113 | lz | 111.0 | 88 |
| sect113r2 | 2 (= h) | 1 | pb | `2` | 2 / 113 | lz | 111.0 | 88 |
| secp256k1 | 2 | 0 | fp | `3b78ce563f89a0ed9414f5aa28ad0d96d6795f9c63` | 166 / 256 | lz | 90.0 | 67 |
| c2onb239v4 | 4 (= h) | 2 | **nb** | `3444284e408480824080086000000944500a28260402c5129210824040a` | 234 / 239 | hw (very sparse) | 59.1 | 36 |
| secp224k1 | 2 | 0 | fp | `3b78ce563f89a0ed9414f5aa28ad0d96d6795f9c63` (identical to secp256k1's) | 166 / 224 | lz | 58.0 | 35 |
| c2pnb163v1 | 2 (= h) | 0 | pb | `13152a6b92ceb34c0969c282324645cb` | 125 / 163 | lz | 38.0 | 15 |
| sect163k1 | 2 (= h) | 0 | pb | `23e21d6019e1211f6bd47ec180256e97` | 126 / 163 | lz | 37.0 | 14 |
| c2tnb239v3 | 10 (= h) | 1 | pb | `12398377777737777a665c55656d556f567b6565555511993737177373ae` | 237 / 239 | ascii | 26.2 | 3 |

(Each of these is a single-coordinate claim "R was a stored short/structured value"; the c2pnb163v1 / sect163k1 /
c2tnb239v3 rows are below Tier C on their own and become evidence only through the reuse graph of §2.)

Verdicts on the public claims (prior_art `secg-generator-writeup-2026`, "25 of 69 curves"): the write-up's list is not
reachable, so each curve's verdict is from this census alone. **Confirmed structured** (stored short value or reused
string, §2): secp112r2, secp128r2, secp160k1, secp160r2, secp192k1, secp224k1, secp256k1, sect113r1, sect113r2,
sect131r1, sect131r2, sect163k1, sect193r1, sect193r2, c2pnb163v1, c2pnb163v2, c2pnb163v3, c2tnb191v1, c2tnb191v2,
c2tnb191v3, c2onb191v5, c2tnb239v1, c2tnb239v2, c2tnb239v3, c2tnb359v1 — **25 curves** (c2onb239v4 is a 26th,
exploratory: sparse NB string). **No structure found** (k ≤ 64 and k = h, all translates, both representations):
secp112r1, secp128r1, secp160r1, secp192r1/prime192v1, secp224r1, secp256r1/prime256v1, secp384r1, secp521r1,
prime192v2, prime192v3, prime239v1/2/3, sect163r1, sect163r2, sect233k1, sect233r1, sect239k1, sect283k1, sect283r1,
sect409k1, sect409r1, sect571k1, sect571r1, c2pnb176w1, c2pnb208w1, c2pnb272w1, c2pnb304w1, c2pnb368w1, c2tnb431r1,
c2onb191v4 (c2onb239v5 not covered: published G has order 6n). The X9.62 prime examples and all NIST-era `r1`/K/B
curves of 224+ bits are clean, consistent with Phase 2 (their points came from `srand48` / FreeLIP streams).

## 2. The reuse graph (stage RG, `results_r/py_rg.json`) — the stored strings `[C]`

Value set V: seed, p/f, a, b, n, x(G), y(G), x/y of every preimage under k ∈ {2, h} (all translates for h ≤ 16), NB
strings where available: 873 values. Tests: equality, equality after dropping the last hex digit, longest common hex
substring ≥ 16 digits (8-gram index; runs of ≤ 4-digit period and p/a/n–p/a/n pairs excluded). Controls: 100 planted
pairs recovered, 0 edges in 1000 random values. The non-trivial edges (the `MinghuaQu` marker shared by the seeds is
stage RA):

| stored string (shared core) | digits | where it appears (k, translate) |
| --- | --- | --- |
| `…8ce563f89a0ed9414f5aa28ad0d96d6795f9c6_` | 38 + last digit | secp160k1 `48·…·2` (k=2), secp192k1 `554123b7·…·6` (k=2), secp224k1 `3b7·…·3` (k=2), secp256k1 `3b7·…·3` (k=2; **identical** to secp224k1's) |
| `3388477117474774774375771981418781cabe047772771_` (the "cabe" string) | 47 + last digit | c2tnb191v1 `…4` (k=2,t1), c2tnb191v2 `…d` (k=4,t1), c2tnb191v3 `…0` (k=6,t5), **c2onb191v5 `…0` (k=8,t5, in the PB of the printed f)**, c2tnb239v1 `575715756·…·2` (k=4,t0), c2tnb239v2 `575715756·…·4` (k=6,t5) |
| `23daf8a23206f9c4f299d7b21a9c369137f2c84ae1aa04` | 46 | sect193r1 (k=2,t1) **= sect193r2 (k=2,t1)**; = x(G of **c2tnb191v1**) `36b3daf8…aa0d` with `36b→2` and `d→4` (44 shared digits) |
| `7af69989546103d79329fcc3d74880f33bbe803cb` = x(G of c2pnb163v1) | 41 | c2pnb163v3 x(G/2) **identical**; c2pnb163v2 x(R) (k=2,t1) = `7f69989…803cb` (the `a` dropped: 40 digits) |
| `…52a6b92ceb34c0969c282324645cb` | 29 | c2pnb163v1 x(G/2) `131·…` (32 digits), c2tnb359v1 x(R) `152d·…` (k=76=h, t13; 33 digits) |
| `161ff7528b899b2d0c28607ca52c5b86` = x(G of secp128r1) | 32 | secp128r2 x(R) (k=4=h, t0) **identical** |
| `9487239995a5ee76b55f9c2f098` = x(G of secp112r1) | 27 | secp112r2 x(R) (k=4=h, t1) **identical** (pilot claim confirmed) |
| `10134db223421eb623422888a787968_` | 31 + last digit | sect131r1 `…2` (k=2,t1), sect131r2 `…4` (k=2,t1) |
| `4a96b5688ef573284664698` = first 23 digits of x(G of secp160r1) | 23 (prefix) | secp160r2 x(G/2) `4a96b5688ef573284664698e81e1510fae4e8422` |
| `3` / `2` | 1 | sect113r1 x(G/2) = 3, sect113r2 x(R) = 2 (k=2,t1) |
| `23e21d6019e1211f6bd47ec180256e97` | 32 | sect163k1 (K-163) x(G/2) — no reuse found |
| `12398377777737777a665c55656d556f567b6565555511993737177373ae` | 60 | c2tnb239v3 x(R) (k=10=h, t1) — no reuse found |

Observations that follow directly:

1. **Reuse is at the low end, not the high end.** Where strings are shared with different lengths, the LOW digits are
   preserved and the HIGH digits differ (secp160k1 `48`, secp192k1 `554123b7`, secp224/256k1 `3b7` before the same
   38-digit core; `131` vs `152d` before the 29-digit core; `36b`→`2` on the sect193 reuse of c2tnb191v1's x(G); the
   dropped `a` in c2pnb163v2). The last digit is the one that varies by small amounts (…2/…6/…3; …4/…d/…0/…0/…2/…4;
   …2/…4): the "last hex digit bumped until valid" signature of the public write-up. The 192k1 value is the full
   41-digit `3b78ce…9c6` string with `55412` **prepended** — the stored string was not truncated to the field but
   extended at the top. The only prefix-preserving reuse is secp160r2 (first 23 digits of secp160r1's x(G)).
2. **The ONB curve c2onb191v5 was generated in the polynomial basis GF(2)[x]/(f_printed)** and converted to ONB for
   publication: its k = 8 (= h) preimage has x = the "cabe" string exactly in that PB (190 bits), identical to
   c2tnb191v3's value. This also explains why X9.62 prints an "irreducible polynomial f" for the ONB examples.
3. **Lengths.** The stored strings are 32 hex digits (c2pnb163v1 `13152a…cb`, K-163, secp128r1's x(G), sect131's 31+1),
   38–42 digits (k1 core 38+1, c2pnb163v1's x(G) 41, secp160r1's 40), 46–48 digits (sect193, cabe 47+1) and 60 digits
   — not 40 (SHA-1) except where a base point was reused. A 128-bit (32-digit) stored value would be MD5-sized; the
   hash dictionary of stage RH tests that (§3).
4. **Digit texture.** The "cabe" string and the c2tnb239v3 string are not hex-random: 43 of 47 and 53 of 60 digits are
   decimal digits (expected 29.4 / 37.5), hex-digit entropy 2.89 / 3.07 bits vs a null median 3.76 / 3.81 (0 of 2000
   random strings as low); the c2tnb239 prefix `575715756` is 9 decimal digits. The other cores are hex-typical
   (k1 core p = 0.64, K-163 p = 0.49, sect131 p = 0.11). Exploratory (formed after seeing the values): the two
   decimal-heavy strings look like keyboard-typed digit runs (`7777737777`, `5555`, `477117474774774`), i.e. a
   human-entered "random" number rather than a PRNG or hash output. Not scored.
5. **sect113r1 / sect113r2 are canonical choices** (§2 rule 6): G = 2·P with P = the point with the **smallest
   x ≥ 1 on the curve** (x = 3 on sect113r1 where x = 1, 2 are off the curve; x = 2 on sect113r2 where x = 1 is off)
   and the root with ỹ = 0 (the compressed-form bit), forward-reproduced bit-exactly for both. "Rank 1 of the ordering
   x ascending from 1, ỹ = 0, × h" — search_bits = census breadth 22.86 + log2(2 root choices) = 23.9; match_bits = 112 /
   113 (x(G)); margin ≈ 88 on each, two siblings with no new parameter: **Tier A** for these two base points.
   (secp112r1/secp128r1's own G and the `r1` curves ≥ 160 bits show no such choice.)

## 3. Stage R — the residue (see `results.json`, filled by `residue.py score`)

Targets: the 9 structured coordinates (T_full and T_core = last digit dropped) plus the 20 shared cores of the reuse
graph (both nibble alignments where the digit count is odd): 66 target byte strings, 64 of ≥ 72 bits (the two 2-bit
values 3 and 2 are accounting-only). Stages and results are summarised in `phases/p3/README.md` §3 and in the
registry rows; the numbers below are copied from `results.json`.

Targets (`residue.py build`): the 9 structured coordinates as T_full and T_core (last hex digit dropped) plus the 20
shared cores of the reuse graph (both nibble alignments where the digit count is odd) — 66 byte strings, 64 of ≥ 72 bits
(the values 3 and 2 of sect113r1/r2 are accounting-only). Every stage below is a **negative with passing rule-8
controls** (`results.json`); the search_bits are per target.

| stage | what | search_bits | real hits | controls (planted / null) |
| --- | --- | --- | --- | --- |
| RS | C stage S (`phases/p2/b163/sweep_core`, retested 385/385): 36 seedable classes (rand48 windows incl. Java `next(32)`, `rand()` rows, Delphi, VAX, MINSTD, RANDU, PARI ≤ 2.3, Borosh, GMP-LC 2⁶⁴, MT19937 ×3, CPython MT, glibc/BSD `random()`, GMP-2 glue) × seeds 0..2¹⁶ × positions 0..2¹⁶, 64-bit windows at every byte offset, fields 1/2/4/8, both endiannesses and orders | 49.6 | 0 | 100/100, 0/1000 |
| RD | C stage D: 39 documented unseeded streams to 2²⁴ positions; Python: FreeLIP 7157891 limb concatenation (26/30/62) and PARI xorgens `setrand(1)` 64/31-bit words, 2¹⁶ outputs at every bit offset (Maple state 1 is inside RM) | 41.7 (C), 32.5 (Py) | 0 | 100/100, 0/1000 (each) |
| RF2 | C stage F2: any state at every **bit** offset, 23 LCG windows (48/32/31-bit states), hit = whole remaining target from one state with match_bits − state_bits ≥ 16 (covers Java `BigInteger(numBits, rnd)` through the byte-swapped `mrand48` window) | 64.1 (48-bit rows), 48.5 (32), 46.4 (31) | 0 | 120/120, 0/1000 |
| RM | Maple ≤ 9.5 `rand(range)` base-10¹² chain, **any state**: T + q·R decomposes into n = 2..8 consecutive states, R ∈ {none, 2^L (14 widths), 10^d (4)}, q < 2¹² (contains every seeded hypothesis of this consumer) | 24.1 | 0 | 100/100, 0/1000 |
| RH | structured hashes: 7498690 dictionary entries (integers 0..2²⁰ in 9 encodings; 47 strings and 60 curve names × 5 forms; every seed as bytes / hex / MinghuaQu residuals / seed‖counter; every curve's p, f, a, b, n, h, x(G), x(R₂), x(R_h) as bytes and hex) × {md5, sha1, ripemd160, sha224, sha256, sha384, sha512, sha1²} × both byte orders; hit = hex(T) a substring of the digest | 38.3 | 0 | 100/100, 0/1000 |
| RX | last-digit rule: is x(R) the least valid x ≥ S_d (low d digits zeroed), d = 1, 2, 3; y-sign rules | 3.2 | 0 of 8 at every d (random x: 124/1008 at d = 1); no sign rule | 100/100, 0/1008 |
| RG | reuse graph (§2) | 26.8 | 11 reuse families (Tier A each) | 100/100, 0/1000 |
| RA | `MinghuaQu` seeds (below) | 11.6 | 26/48 seeds carry the marker; no clock | 100/100, 0/1000 |

**Total search_bits per target ≈ 64.1** (dominated by the 48-bit any-state rows); a 116-bit core found anywhere here
would have had margin ≥ 52, the 152-bit k1 core ≥ 88, the 188-bit cabe string ≥ 124. Generator caveat (rule 4): the
Maple row rests on spec vectors only (no Maple runtime; `gens/README.md`), so RM is "negative (spec-only generator)";
every C-stage class has two independent vectors. Not covered: MIRACL, Crypto++, Security Builder (unported), time-seeded
Java, Maple ≥ 10, two-source mixes, PARI `randomi` top-word rescale, hash dictionaries other than the one listed.

## 4. Stage RA — the `MinghuaQu` seeds

The `MinghuaQu` seeds (stage RA): 26 of the 48 seeds carry the ASCII marker `4d696e676875615175` at nibble offsets
0–21 (every SEC 2 r1/r2 curve ≤ 193 bits, every seeded X9.62 J.4 curve; none of the NIST-era seeds). No 32-bit window
is a 1996–2001 Unix time beyond chance (121 observed, 140 expected). The residuals (36–88 bits each, accounting-only)
show the **same stored-string habit as the base points**: sect131r1 = `M·985bd3adbada21b43a97e2`, sect131r2 =
`985bd3adbad·M·a21b43a97e3` (one 22-digit string split around the marker, last digit 2→3); sect113r2's residual
`10c0fb15760860def1eef…d` is c2pnb163v1's (X9.62 1998) `d2c0fb15760860def1eef…4` (19 digits shared); sect163r1 /
sect193r2 share `b7b137c8a16fd0da2` with the marker moved; secp160r2's prefix `b99b99b099b323e02709a` is a
repeated-digit string.

Full table (`results_r/py_ra.json`): offsets {c2pnb163v1: 21, c2pnb163v2: 11, c2pnb163v3: 12, c2tnb191v1/v2/v3: 11,
c2onb191v4: 11, c2onb191v5: 13, c2tnb239v1: 6, c2tnb239v2: 11, c2tnb239v3: 6, c2onb239v4: 10, c2tnb359v1: 11,
secp112r1/r2: 10, secp128r1: 6, secp128r2: 2, secp160r1: 11, secp160r2: 21, sect113r1: 9, sect113r2: 21, sect131r1: 0,
sect131r2: 11, sect163r1: 12, sect193r1: 8, sect193r2: 5}. The seeds of secp192r1…secp521r1 (= P-192…P-521),
sect163r2…sect571r1 (= B-163…B-571) and the X9.62 prime examples have no marker (Phase 0/2: `srand48` streams).

## 5. What is and is not explained (Gate 3 reading)

* Explained (Tier A, canonical choice): sect113r1 and sect113r2 base points (G = h × smallest-x point).
* Structured and reused but unexplained (the actual Phase 3 target): the k1 core (38 + 1 digits), the "cabe" string
  (47 + 1), the sect131 core (31 + 1), K-163's 32-digit value, the c2pnb163v1/c2tnb359v1 29-digit core, the c2tnb239v3
  60-digit string, the c2tnb239 prefix `575715756`, and the prefixes `48` / `554123b7` / `3b7` / `131` / `152d` / `2`.
  No catalogued generator state, default stream, small seed, Maple chain, or dictionary hash reproduces any of them
  (controls passing) — see `results.json` for the search_bits spent.
* Explained by reuse of an earlier base point (no new entropy): secp112r2 (x(G_112r1)), secp128r2 (x(G_128r1)),
  c2pnb163v3 (x(G_163v1)), c2pnb163v2 (x(G_163v1) with a digit dropped), sect193r1 = sect193r2 (x(G_c2tnb191v1) with the
  prefix changed), c2onb191v5 = c2tnb191v3 (cabe string), secp224k1 = secp256k1, secp160r2 (prefix of x(G_160r1)).
* Clean (no structure at k ≤ 64, k = h): every `r1` curve of ≥ 160 bits, the X9.62 prime examples, all NIST K/B
  curves except K-163, the five Weil-method curves, c2tnb431r1, c2onb191v4.

## 6. Deviations from the pre-registration (recorded; none changes a registered hypothesis space)

1. The reuse graph (RG) is computed from values recomputed directly (preimages under k ∈ {2, h}), not from the census
   rows as first written, because `census.json` keeps only rows with structure_bits ≥ 8 — the k1 values of secp160k1/192k1
   (full width, no lz structure) would otherwise have been missed. k = 1 (G itself) is in V as `gx`/`gy` only.
2. The 20 shared cores of the reuse graph were added as stage-R targets (`tag: reuse-core`) after RG ran; they are the
   task's named targets ("the 38-hex-digit k1 core", "the …cabe… strings"), and the per-target search_bits include them
   (#targets = 66). The `MinghuaQu` marker substrings of the seeds were excluded from the cores (they are stage RA's).
3. The hw-structured NB value of c2onb239v4 is carried as a target tagged `exploratory`.
5. `census.json` stores the rows with structure_bits ≥ 16 (plus the top 5 per curve) instead of the pre-registered ≥ 8
   listing: the ≥ 8 file was 21 MB (the Weil-method curves contribute 130 k rows each); storage only, every row is
   regenerated by `census.py run`.
4. For even m (176, 208, 272, 304, 368) the half-trace solver of `x962/ec.py` does not apply; `ecfast.lift_x` uses PARI
   root finding (`polrootsmod`) for every m and is checked against the half-trace for odd m (test_p3.py).

## 7. Open items

* Everything the reuse graph names as a stored string remains unexplained as a *value*; the strongest lead is the
  decimal-heavy, repeated-digit texture of the cabe / c2tnb239v3 strings (human-typed input).
* The 1998 X9.62 examples and the 2000 SEC 2 curves share the stored-string habit (sect193 reuses c2tnb191v1's G), which
  dates the tool to Certicom's 1997–98 X9.62 work.
* c2onb239v5's published G of order 6n should be reported upstream by the user (rule 7).
