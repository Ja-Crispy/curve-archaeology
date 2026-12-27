# research/solvers.md — notes from the solvers build (Phase 0)

Builder key: `solvers`. Directories owned: `solvers/`, this file. Date: 2026-12-24.
Tags: `[FP]` fetched primary, `[FS]` fetched secondary, `[C]` computed here, `[MU]` memory, unverified.

## 1. Sources fetched (untrusted downloads, read by script, never executed)

| what | URL | sha256 | use |
| --- | --- | --- | --- |
| FreeLIP `lip.c` (mirror of FreeLIP 1.1) | https://raw.githubusercontent.com/lrobot/freelip/master/lip.c | `46dc20471651d4fe78db17857224e34b2eb6bcfa8be87ce97e59e418907d206d` | `zrstarts`, `zrstart`, `zrandom`, `zrandomb`, `zrandoml` (lines 3790–3860, 9274–9335) [FS: a GitHub mirror, not cr.yp.to's tarball, which 404s] |
| FreeLIP `lip.h` | https://raw.githubusercontent.com/lrobot/freelip/master/lip.h | `9918f9ac05af2ed7d7a4128330d2eba1fd88deeef6d0ce86f60664471990bd8b` | `NBITS = 26` under `SINGLE_MUL`, 30 otherwise (lines 593–605) |
| second `lip.c` copy (FreeLIP 1.0) | https://raw.githubusercontent.com/oreparaz/crypto-archeology/master/freelip_1.0/lip.c | `5c507451e8c13323f106a66b5f76cdf17dfbe9eb7f289eb1ac0c706855625bff` | cross-check of the generator text |
| POSIX.1-2017 `drand48` | https://pubs.opengroup.org/onlinepubs/9699919799/functions/drand48.html | `5182fd854b96e01e6486ad9bf59d37ec2695c74ee32d74b465e88553343c5a9c` | a, c, m, `srand48` form, high-order-bits output [FP] |
| illumos `drand48.c` (SysV lineage) | https://raw.githubusercontent.com/illumos/illumos-gate/master/usr/src/lib/libc/port/gen/drand48.c | `64228d229dbc99a8b0776cdc7cb1c3018bb7067006593b4f3ea0259ec8af0634` | default state `x = {0x330E, 0xABCD, 0x1234}` [FP] |
| OpenSSL 3.0.13 explicit params | local `openssl ecparam -name <c> -param_enc explicit -text -noout` | pinned in `solvers/params_openssl.json` | p, b, G, n, SEED for the ten curves [reference runtime] |

cr.yp.to's FreeLIP page exists but hosts no tarball any more (404 on the
`.tar.gz`); the two GitHub copies agree on the random-number functions.

## 2. What `zrandom` really does (from `lip.c`) [FP]

```
zrstarts(s):  zseed = s; zranp = 2^107 - 1 (built limb-wise); zprroot = 3^121 mod zranp
zrstart(s):   if (!zseed) zrstarts(7157891); zseed = s mod zranp
zrandom(b):   if (!zseed) zrstarts(7157891);              /* "guess how random 7157891 is" */
              bound = zranp - (zranp mod b);
              do zseed = zseed * zprroot mod zranp; while (zseed >= bound);
              return zseed mod b
zrandomb(bnd, a): for i = limbs(bnd)+1 down to 1: a[i] = zrandom(RADIX);   /* MS limb first */
              a = a mod bnd
```

* With `SINGLE_MUL` (32-bit `long`, double-precision multiply — the 1990s
  build) `RADIX = 2^26`; the limb is the low 26 bits of the new state.
* The rejection loop rejects states ≥ 2^107 − 2^26 (probability 2^-81 per
  draw); `_refgens.ZRandom` implements it; the lattice ignores it.
* `zrandomb` draws one limb *more* than the modulus needs, top first, then
  reduces — this is exactly the "top-first, L = ⌈bits/26⌉ + 1" layout.
* Default seed 7157891 if the program never seeds — worth a default-stream
  scan (not run here; `default_stream.py` TODO).

## 3. Reference vectors (operating rule 4) [C]

* `solvers/_cref/rand48_ref.c` (system glibc) vs `_refgens.Rand48`: 150
  outputs (lrand48, mrand48, drand48·256) for seeds 1, 863711343, 891607927,
  0xFFFFFFFF, 12345; `seed48` vector; unseeded stream — **all equal**.
* `solvers/_cref/zrandom_ref.c` (my own `unsigned __int128` implementation of
  the recurrence, not derived from lip.c's limb code) vs `_refgens.ZRandom`:
  200 limbs for seeds 20000, 7157891, 1, 123456789 — **all equal**.
* Published-output vectors: the ten prime SEEDs regenerate from
  `srand48(t)` at the published block indices (OpenSSL SEED strings);
  the six FreeLIP base points regenerate from `zrstarts(seed)` (§5).
* **glibc's unseeded `lrand48` starts from state 0**, not from the POSIX /
  SysV `0x1234ABCD330E` (first outputs 0, 2116118, 89401895). POSIX only
  says "constant default initializer values shall be supplied". A 1997
  SunOS/Solaris box gives the `0x1234ABCD330E` stream; a Linux box the zero
  stream. Both are in `default_stream.py`.

## 4. lcg_lattice + rewind: the ten prime seeds from 20 bytes alone [C]

Lattice: `(X_j)` = `X_0·(1, a, a², …) + (c_j)` over `Z/2^48`; the hidden
part is the 40 low bits of each state (the output is the top byte). All ten
seeds: the width-8 sweep over 41 shifts returns **only** `(shift 40,
width 8)`; the recovered state equals the stream truth; **minimal outputs
= 6 (lattice dimension 6)** for seven seeds and **7** for the three
prime239 seeds (Babai alone; 5 never suffices: 40 known bits vs 40 hidden),
dimension 20 when all bytes are used; PARI `qflll` and fpylll give
identical states.

Rewind: first seeding-form hit at 2 761 … 60 941 steps back, then one every
65 536 steps; 21–22 hits examined per seed up to 1.4 M steps (block index
≤ 70 000). Decoded as identity timestamps in 1990–2000:

| curve | block | srand48 arg | UTC |
| --- | --- | --- | --- |
| prime239v1/v2/v3 | 2185 / 2320 / 3048 | 863711343 | 1997-05-15 15:49:03 |
| prime192v1/v3/v2 | 139 / 5228 / 6013 | 863966734 | 1997-05-18 14:45:34 |
| P-521 | 1136 | 871002724 | 1997-08-08 01:12:04 |
| P-256 | 1842 | 871696354 | 1997-08-16 01:52:34 |
| P-384 | 2688 | 872952608 | 1997-08-30 14:50:08 |
| P-224 | 7026 | 891607927 | 1998-04-03 12:52:07 |
| P-521 (chance) | 17520 | 764414959 | 1994-03-23 09:29:19 |
| P-384 (chance) | 51840 | 800391105 | 1995-05-13 18:51:45 |

The chance hits appear with the same code path: a block-aligned
seeding-form state lands in an 11-year window about once per 2^32/3.5·10^8
≈ 12 hits, and we examine 21 — so ~2 chance hits across ten targets is
expected. `rewind.search_bits_for(21, 3.5e8)` ≈ 38 bits against a 32-bit
seed value: **a timestamp decode alone has negative margin**. What carries
the result is (a) the lattice step (160 match bits vs 53 search bits) and
(b) the cross-target coincidence: three prime239 and three prime192 curves
decode to the *same* timestamp each, which no chance hit can do.

Unknown increment: full words determine c in one step and the third word
checks it. Truncated top windows: the first-difference lattice recovers
D_0, but the (X_0, c) pair is **not unique for a power-of-two modulus**
(2 524 consistent pairs for 12 top-32 words of drand48, all reproducing the
windows): the low `shift` bits of every state can be re-chosen together
with c. Any claim on an unknown-increment LCG must count that family.

## 5. zr_state: FreeLIP base points and the NIST negatives [C]

Seed sweep (`seed_sweep`, seeds 0…2^16, 7 discards, up to 8 candidates per
seed, four layouts) finds the six published points, all in the `zrandomb`
layout (top-first, L+1):

| curve | seed | limbs before x | = 7 + c·L | k = x_raw div p |
| --- | --- | --- | --- | --- |
| prime192v1 | 20000 | 16 | 7 + 1·9 | 4285937897093 |
| prime192v2 | 20512 | 43 | 7 + 4·9 | 1470729309308 |
| prime192v3 | 20517 | 7 | 7 + 0·9 | 4170022001717 |
| prime239v1 | 20420 | 29 | 7 + 2·11 | 81317827175862 |
| prime239v2 | 20507 | 18 | 7 + 1·11 | 45442961931517 |
| prime239v3 | 20509 | 7 | 7 + 0·11 | 48837798415315 |

So each rejected candidate consumed exactly L limbs (no extra draws between
attempts), and the 7 discards precede the first candidate.

State-complete CVP (no seed assumption). Capacity per layout, from
`zr_state.plan` (K = number of k values, "known" = bits of the limbs that
do not depend on k, after enumerating ≤ 2^14 low bits of high-known limbs):

| curve | L | mode | K | known bits | n limbs | Babai margin | per trial |
| --- | --- | --- | --- | --- | --- | --- | --- |
| P-521 | 21 / 22 | partial | 2^26 / 2^51 | 495 / 469 | 20 / 19 | +330 / +303 | 0.04 s |
| P-384 | 15 | k-enum | 2^6 | 390 | 15 | — | 0.09 s |
| P-384 | 16 | partial | 2^32 | 246 | 10 | +112 | 0.35 s |
| P-256 | 10 | k-enum | 2^4.1 | 260 | 10 | — | 0.01 s |
| P-256 | 11 | partial | 2^30 | 132 | 6 | +11 | 0.15 s |
| P-224 | 9 | k-enum | 2^10 | 234 | 9 | — | 0.45 s |
| P-224 | 10 | partial | 2^36 | 138 | 6 | +17 | 0.04 s |
| P-192 | 8 | partial | 2^16 | 152 | 7 | +28 | 0.05 s |
| P-192 | 9 | partial (enumeration) | 2^42 | 100 | 5 | −18 → ~2^7 close vectors enumerated | 3.5 s |
| prime239 | 10 | partial | 2^21 | 134 | 7 | +10 (2^10 u-bits) | ~25 s |
| prime239 | 11 | **infeasible** | 2^47 | 57 | 3 | −55 | — |

* The three P-192 points are recovered **state-completely** in the L = 9
  layout (all four layouts searched; 8.7 s each), and stepping the state
  back finds the small seed (20000 / 20512 / 20517 at 16 / 43 / 7 steps).
  `search_bits = 107 + log2(ΣK) = 150`, `match_bits = 192`, margin 42 →
  Tier B on its own; with the seed structure (a 15-bit seed and 7 discards)
  the hypothesis shrinks to ≈ 21 bits and the margin is 171 (Tier A).
* prime239 in the published L = 11 layout: only 57 k-independent known bits
  (p = 2^239 − 2^143 − 2^95 + 2^47 − 1 has terms closer together than the
  47-bit k, so no region of x_raw is free of k's footprint). The CVP needs
  ≥ 2^21 enumeration of k's low bits × 2^9 × 3^4; **not feasible** with this
  method; flagged by `plan()` and skipped. These three are established by
  the seeded sweep only (`search_bits ≈ 21`, `match_bits = 239`).
* NIST P-224 / P-256 / P-384 / P-521 Gx: **no zrandom state in any of the
  four layouts** (all feasible for these primes). Search covered 107 +
  log2(ΣK) = 144 / 138 / 140 / 159 bits of hypothesis space; this re-
  establishes the Phase 2 negative with the controls below.
* Controls (quick run, `test_report_quick.json`): planted 10/10 for every
  one of the 18 feasible NIST + P-192 layouts (3/3 for P-192 L=9), null
  0 false hits / 20 each. Full-size numbers (100 planted, 100–1000 null)
  are in `solvers/test_report_full.json` — see §8.

Limits worth stating in the gate report: the solver does not model the
`zrandom` rejection loop in the lattice (probability 2^-81 per limb), and
the partial mode assumes `x_raw < 2^(26L)` and p in NAF with few terms
(true for NIST/X9.62 primes; a random prime would need k-enumeration).

## 6. fingerprint: the four binary seeds [C]

160 bits = five 32-bit fields, each with the top bit clear (a 5-bit fixed
signature), consistent with consecutive `lrand48()` outputs: the 17 hidden
bits recovered by brute force (2^17) equal the lattice's answer; the next
four words check (129 match bits vs 56 search bits over 288 (offset,
slicing, consumer, generator) tests — the only hit in each scan). Rewinding
with stride 5 finds a block-aligned seeding-form state whose seed value,
read as a **halved clock** (×2), lands in 1998-04 for all four seeds
(details per seed in the test report; the exact timestamps are the lead's
seeds table — I only confirm the solver reaches a 1998-04 reading under
that transform, which is one of 50 transforms tried).

## 7. Skeleton status

* `seed_sweep.py`: window-table + stream sweep core; finds prime256v1 at
  (t, position 36 820 = 20·1841) from a 5-seed window. TODO list in file.
* `default_stream.py`: SysV and glibc rand48 default streams, position scan;
  planted-window test passes. TODO: the other documented defaults need their
  gens/ ports first.
* `shuffle.py`: three Fisher–Yates forward/inverse pairs round-trip on 150
  random permutations (n ∈ {8, 16, 64, 256}); low-bit periodicity test.
  TODO: draw adapters, skip-duplicate/argsort/naive variants, state scanners,
  the MD2/RC2/TKlog regressions.
* `bm_profile.py`: Berlekamp–Massey recovers synthetic LFSRs (L = 5, 7, 9),
  random profile ≈ n/2, additive lag test accepts (250, 103) and rejects
  (250, 101). TODO: run on targets, word-level BM.

## 8. Test commands and results

```
<venv>/bin/python -m solvers.tests           # 139 checks, quick sizes, 457 s
<venv>/bin/python -m solvers.tests --full    # rule-8 sizes (see below)
```

Quick run: all checks pass after three fixes found by the suite (an
off-by-(n−2) window position in the two scan skeletons; the unknown-
increment non-uniqueness, now reported as a solution family; glibc's zero
default state). Full-run numbers: appended in §9 when the run completes.

## 9. Full run (rule-8 sizes) — 2026-12-24T19:50:59Z

`<venv>/bin/python -m solvers.tests --full` → **139 passed, 0 failed, 2914 s**
(`solvers/test_report_full.json`).

* `lcg_lattice` (drand48 top byte, 20 outputs): planted **100/100**, null
  **0/1000** false hits.
* `zr_state` controls, planted recovery and null false hits per layout
  (`tf` = top-first):

| curve | L | tf | planted | null false hits | s/trial |
| --- | --- | --- | --- | --- | --- |
| P-224 | 9 | T / F | 100/100 · 100/100 | 0/100 · 0/100 | 0.44 |
| P-224 | 10 | T / F | 100/100 · 100/100 | 0/1000 · 0/1000 | 0.04 |
| P-256 | 10 | T / F | 100/100 · 100/100 | 0/1000 · 0/1000 | 0.01 |
| P-256 | 11 | T / F | 100/100 · 100/100 | 0/1000 · 0/1000 | 0.17 |
| P-384 | 15 | T / F | 100/100 · 100/100 | 0/1000 · 0/1000 | 0.09 |
| P-384 | 16 | T / F | 100/100 · 100/100 | 0/100 · 0/100 | 0.34 |
| P-521 | 21 | T / F | 100/100 · 100/100 | 0/1000 · 0/1000 | 0.04 |
| P-521 | 22 | T / F | 100/100 · 100/100 | 0/1000 · 0/1000 | 0.04 |
| P-192 | 8 | T / F | 100/100 · 100/100 | 0/1000 · 0/1000 | 0.05 |
| P-192 | 9 | T / F | 100/100 · 100/100 | 0/100 · 0/100 | 3.6 |

Rule 8 is met in full (≥ 100 planted at 100 %, ≥ 1000 null, 0 false hits)
for 12 of the 20 layouts; the eight slow layouts (P-224 L=9, P-384 L=16,
P-192 L=9) have 100 null trials each — a longer run is needed before their
negatives are quoted at rule-8 strength (≈ 1 h for P-192 L=9 alone). The
prime239 layouts have no control row: L=11 is infeasible for the CVP and
L=10 (25 s/trial) was not run at control size.

* Binary seeds (fingerprint + rewind, stride 5): halved-clock readings
  B-233 block 155 → 1998-04-17 15:24:18, B-283 block 32 → 15:27:44,
  B-409 block 60 → 15:30:18, B-571 block 73 → 15:32:08 (×2 transform;
  6 seeding-form hits examined per seed, 50 transforms, so each reading
  alone is ≈ 2.6 + 5.6 + 28.4 = 37 search bits against 32 — the four
  readings' mutual consistency within eight minutes is the evidence).
