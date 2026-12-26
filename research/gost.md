# research/gost.md — Phase 5 GOST sub-phase notes (builder key `gost`)

Date: 2026-12-24. Scope: `phases/p5/` and this file. Tags: `[FP]` fetched
primary, `[FS]` fetched secondary, `[C]` computed here, `[MU]` memory,
unverified. Generator used: `gens/core/gost.py` at commit ebe2102 (verified
against all eight RFC 4357 GOST R 34.10-94 sets, ceiling in step 9).

## 0. Bottom line

**The pilot claim is reproduced `[C]`.** The 256-bit field prime of
`id-GostR3410-2001-CryptoPro-C-ParamSet` (identical parameters under
`id-GostR3410-2001-CryptoPro-XchB-ParamSet`), parsed from RFC 4357 §11.4 and
cross-checked against std-curves and gost-engine,

    p = 0x9b9f605f5a858107ab1ec85e6b41c8aacf846e86789051d37998f7b9022d759b

is bit-for-bit the output of GOST R 34.10-94 **Procedure A′** (32-bit LCG
`y ← 97781173·y + c mod 2³²`, chain 32 → 64 → 128 → 256 bits from the fixed
prime `0x8000000B`) with `t = 256, x0 = 3, c = 0x123`:

- forward: `procedure_A(3, 0x123, 256, 32)[0] == p` (5 ms);
- backward: `p − 1` factors (PARI) into `2·17·37·113·244997·(93-bit)·p₁`, with
  `p₁ = 0xd7d63bab0617fec577e2932e3df9eff5` (128 bits), `p₁ − 1 = 2²·5²·0x40a6ef5c987231b·p₂`,
  `p₂ = 0x88be0938c054c9df` (64 bits), `p₂ − 1 = 2·5·13²·43·103·613·0x8000000b`; the quotients
  `(p_m − 1)/p_{m+1}` pin the LCG words `y₄ = 0x0c2ffd47, y₅ = 0xafac7756`, hence
  `c = y₅ − 97781173·y₄ mod 2³² = 0x123` and, stepping the LCG back four times,
  `y₄ → 0xbdd7a214 → 0x31bc33cd → 0x117c1242 → 0x3 = x0`. The recovery is **unique**
  over all candidate offsets (`j ≤ 4096`, ≤ 4 redraws) and the forward run from the
  recovered pair regenerates `p`.
- Both directions are in the standalone script `phases/p5/gost_prime.py`
  (81 lines, prints every intermediate value, exits 0).

Positive control for the method: the identical blind pipeline returns the
**published** `(x0, c)` for all eight GOST R 34.10-94 parameter sets of RFC 4357
§11.3 (`phases/p5/results/controls_A.json`). Planted/null controls: §5.

## 1. Sources fetched (all 2026-12-24, curl via proxy, into `SCRATCH/dl_gost_<n>/`)

| n | file | URL | sha256 | tag / use |
| --- | --- | --- | --- | --- |
| 1 | rfc4357.txt | https://www.rfc-editor.org/rfc/rfc4357.txt | 384473bcec574b8934e45346006d91efaff7f92bdfd868ec3913cc713f6e21d2 | [FP] §11.4 2001 EC sets (p, a, b, q, x, y); §11.3 94 sets already parsed by `gens/` (same hash) |
| 2 | rfc7836.txt | https://www.rfc-editor.org/rfc/rfc7836.txt | f92f3197751c5defd87e54b383d399d27f316761c379403af24efc8471577731 | [FP] App. A: tc26 2012 sets 512-A/B, 256-A, 512-C |
| 3 | gost/curves.json (J08nY/std-curves) | https://raw.githubusercontent.com/J08nY/std-curves/master/gost/curves.json | 3f5d3ccda6c88c9ba8e692cd3dbf4f130acec6a751e0d48b7a50ef30da3d8c3c | [FS] second source for every p |
| 4 | rfc7091.txt | https://www.rfc-editor.org/rfc/rfc7091.txt | 559d87823305916db8996dad7bd954c6c8db58cd34df11748f4f0947b01c5758 | [FP] 2012 text; only the 256-bit test example (= 2001 test curve) — no 512-bit test curve |
| 5 | rfc5832.txt | https://www.rfc-editor.org/rfc/rfc5832.txt | af8a37e9c70e0375cc32588cf398aebcf7b4be2079451fece484bc6d15ae0069 | [FP] 2001 text; checked, not used |
| 6 | gost_params.c (gost-engine) | https://raw.githubusercontent.com/gost-engine/engine/master/gost_params.c | e7d84687a5d063ae4a66f8eb0f96f31360aed3765ecf4a8e36061fe1180acc25 | [FS] second source for every p; **only reachable record of the 2012 512-bit test curve** (`id-tc26-gost-3410-2012-512-paramSetTest`, OID …2.1.2.0) |

Parsed by `phases/p5/parse_sources.py` (run with `python3 -I`) into
`phases/p5/gost_ec_params.json`. Every one of the 11 parameter-set primes
matches both secondary sources `[C]`. Identities confirmed by parse: XchA ≡
CryptoPro-A, XchB ≡ CryptoPro-C, tc26-2012-256-A ≡ CryptoPro-A (p = 2²⁵⁶ − 617),
tc26-2012-512-C ≡ 512-A (p = 2⁵¹² − 569). CryptoPro-C has `a = p − 3`,
`b = 0x805a = 32858`, and p ≡ 3 (mod 4), ≡ 3 (mod 8).

Not obtained: the GOST R 34.10-94 / -2001 / -2012 standard texts themselves
(tc26.ru / protect.gost.ru not fetchable here — see brief). The procedure text
is therefore taken from `gens/core/gost.py`'s sources (RFC 4357 + Bouncy
Castle `[FS]`) and from the generator's verification on the eight RFC 4357
sets; the 2012 512-bit test prime rests on two secondary sources only (`[FS]`,
std-curves mislabels its source as RFC 5832).

Prior-art sweep (rule 12, `[C]` 2026-12-24): two web searches ("GOST R
34.10-2001 CryptoPro-C … Procedure A … x0 c" and the first 32 hex digits of
p) returned nothing that connects the CryptoPro-C prime to the 34.10-94
generator; no public record of this derivation found. DiSSECT (2022) remains
the only prior art on these curves and does not cover p − 1 structure
(registry/prior_art.yaml `dissect-2022`).

## 2. Method (all `[C]`, `phases/p5/chain_recover.py`)

Procedure A′ for t bits: t₀ = t, t_{i+1} = ⌊t_i/2⌋ while t_i ≥ 33; p_s =
0x8000000B; at level m (rm = ⌊t_m/32⌋ words): Y_m = Σ_{j<rm} y_j 2^{32j} where
y₀ is the current state and y_{j+1} = a·y_j + c; the next state is y_rm;
N = ⌈2^{t_m−1}/p_{m+1}⌉ + ⌊2^{t_m−1}·Y_m/(p_{m+1}·2^{32·rm})⌋, N += 1 if odd;
p_m = p_{m+1}(N + k) + 1 for the first even k ≥ 0 passing the Pocklington
test; if p_m > 2^{t_m} the block is redrawn. For t = 256: levels 64 (words
y₀ = x0, y₁), 128 (y₂..y₅), 256 (y₆..y₁₃).

Backward: find the chain by factoring (`p_{m+1}` is the unique t_{m+1}-bit
prime factor of `p_m − 1`; the last link is divisibility by the fixed prime).
At level 128, `N₁ + k₁ = (p₁ − 1)/p₂` is exact, so
`F = ⌊Y/(2p₂)⌋ = (N₁+k₁) − ⌈2¹²⁷/p₂⌉ − j` for a small j ≥ 0 (k plus the parity
fix), and `Y ∈ [F·2p₂, (F+1)·2p₂)` pins the top two words `(y₄, y₅)` to at most
three candidates per j. Then `c = y₅ − a·y₄`, `x0 = a⁻⁴(y₄ − S₄·c) mod 2³²`
(`S_i = (aⁱ − 1)/(a − 1)`), and a level-by-level forward run with early abort
verifies the candidate against the whole chain. No enumeration over x0 or c
occurs: the pair is recovered algebraically. The same code handles the 16-bit
Procedure A (fixed prime 0x8003, a = 19381), t = 511/512, and redraws.

Cost: factoring `p − 1` dominates (PARI `factorint`: 20 s for CryptoPro-C
because `(p−1)/p₁` is a 93-bit × small split; up to ~2 min for the 256-bit
RFC 4357 q's; **512-bit targets are ECM-limited** — `p − 1 = p₁·N` with N a
random 256-bit integer, and when N has two ≥ 100-bit factors the 500-bit
cofactor is out of MPQS reach. The 34.10-94 Test set (512-bit, 16-bit LCG) hit
exactly this: its `N₀` is a 108 × 134-bit product; blind factoring timed out
at 120 s and the control used the chain from the published seed instead —
the recovery algebra, not the factoring, is what that row validates).

## 3. Evidence accounting (CLAUDE.md rule 3, algebraic method)

`match_bits = 256` (the whole prime, positions fixed before comparison).

`search_bits`: the chain test was applied to 7 distinct GOST field primes ×
2 LCG word sizes = 14 (generator, target) pairs → log₂ 14 = 3.8, **4 bits**
(the pilot row's estimate of 4 is now measured). The recovery itself
enumerates nothing.

| accounting of the recovered seed | recovered_seed_bits | margin = 256 − seed − 4 | nominal tier |
| --- | --- | --- | --- |
| full (x0, c) ∈ [0, 2³²)² | 64 | **188** | A |
| small seeds, x0 ≤ 2¹⁶ and c ≤ 2¹⁶ (what a user "trying small values" would enumerate) | 32 | **220** | A |
| actual widths (x0 = 3 → 2 bits, c = 0x123 → 9 bits) | 11 | 241 | A |

Caps: rule 5 — this explains one target (no 2001/2012 sibling prime has a
chain, §4) → **≤ Tier B**. Tier B additionally needs "one independent
corroboration: the same procedure, with no new free parameters, explains a
sibling target at margin ≥ 16, or a pre-registered prediction". The 8/8
recovery of the published RFC 4357 34.10-94 seeds is the same procedure with
no new free parameters on same-vendor, same-RFC targets, but those seeds are
published, so the registry (row `p5-gost-cryptopro-c-prime-procedure-a`)
treats it as a generator test vector rather than a sibling explanation and
records **Tier C**. I keep that reading in `registry_rows.yaml` and flag the
decision for the lead: by any statistical standard the result is certain
(a random 256-bit prime has a Procedure-A′ chain with probability ≈ 2⁻⁴⁵, and
the recovered seed being an 11-bit pair has probability 2⁻⁵³ under a random
seed); the tier question is purely the house rule on corroboration.

## 4. Cross-target consistency (rule 5), `phases/p5/results/survey.json`

7 distinct primes, each tested for a chain with w = 32 and w = 16
(factor cap 300 s at ≤ 256 bits, 180 s at 512):

| prime | bits | form | p − 1 factor bit-lengths | 32-bit chain | 16-bit chain |
| --- | --- | --- | --- | --- | --- |
| 2001 Test (gost256) | 256 | 2²⁵⁵ + 1073 | 2,2,3,13,113,120 | no (no 128-bit factor) | no |
| CryptoPro-A = XchA = 2012-256-A | 256 | 2²⁵⁶ − 617 | 2,3,6,14,37,64,134 | no | no |
| CryptoPro-B | 256 | 2²⁵⁵ + 3225 | 2,4,16,30,56,66,84 | no | no |
| **CryptoPro-C = XchB** | 256 | random-looking | 2,5,6,7,18,93,**128** | **yes → (3, 0x123)** | no (0x8003 ∤ p₃ − 1) |
| 2012-512-A = 512-C | 512 | 2⁵¹² − 569 | undecided (timed out) | undecided | undecided |
| 2012-512-B | 512 | 2⁵¹¹ + 111 | 2,3,5,14,490 | no | no |
| 2012-512 Test (gost512) | 511 | random-looking | 2,2,9,11,18,30,62,72,84,101,126 (complete) | no (no 255-bit factor) | no |

So: the only other random-looking GOST field prime (the 511-bit 2012 test
curve) has a **fully factored** p − 1 with no half-size prime factor — it is
not a Procedure A/A′ output at t = 511, and it cannot be one at t = 512
(outputs satisfy 2^{t−1} < p). The structured primes are by construction not
LCG outputs; the one undecided factorization (2⁵¹² − 569) is one of them.
The chain explanation is therefore genuinely one-target among the EC primes.

## 5. Controls (rule 8), `phases/p5/results/controls_{A,B,C}.json`

- **A — published seeds (positive control):** 8/8. CryptoPro-A/B/C/D/XchA/XchB/XchC
  (Procedure B′: q = A′(x0, c, 256)) all blind (factor → chain → recover), 11–136 s
  each; Test set (Procedure A, 16-bit, t = 512) recovered from the forward chain
  (blind factoring timed out, §2). Recovered pairs equal the RFC 4357 values
  exactly, e.g. CryptoPro-A → (0x520874f5, 0xee39adb3), Test → (0x5ec9, 0x7341).
- **B — planted targets:** 100/100 random (x0, c) ∈ [0, 2³²)² recovered by the
  fully blind pipeline (factor p−1 → chain → algebraic recovery → forward check),
  3153.3 s total. One planted case had two 64-bit prime factors in p₁ − 1; the
  chain finder now branches over all same-size candidates (bug found and fixed by this control).
- **C — random targets:** 1000 random 256-bit primes (`nextprime` of random 256-bit
  odd-top integers): **0 hits**; 219 had p − 1 unfactored within the 8 s cap
  (reported 'undecided' — the pipeline cannot report a hit without a complete chain
  and a forward reproduction, so undecided never becomes a false positive); 2569.6 s total.
  Expected false-positive rate of the full chain test is ≈ 2⁻⁴⁵ per prime.

## 6. Selection sub-problems (§2 rule 6), `phases/p5/results/sweep_{x0,c}.json`

Sweep 1, c = 0x123, x0 = 0..65536 (every output is a 256-bit prime by
construction): 32 766 of 65 537 give p ≡ 3 (mod 4); the first are x0 = 2, 3, 6, 8,
10, … (x0 = 0, 1 give p ≡ 1 mod 4). **x0 = 3 is rank 2 of 32 766** under
"smallest x0 with p ≡ 3 (mod 4)" — confirming the proposal's caveat that x0 = 2
already qualifies. Under "smallest x0 with p ≡ 3 (mod 8)" (x0 = 2 gives
p ≡ 7 mod 8) x0 = 3 is **rank 1 of 16 430** — but this ordering was formed after
looking at the target (`exploratory`, rule 10) and 3 mod 8 is not a GOST
requirement; it is logged, not claimed. Orderings considered: 2 (mod 4, mod 8)
→ search_bits 1.

Sweep 2, x0 = 3, c = 0..65536: 32 696 give p ≡ 3 (mod 4); c = 0x123 is rank
136 under mod 4 and rank 65 under mod 8. **c = 0x123 is not first under any
ordering tried**; it remains a free ≈ 9-bit choice (a "typical test constant",
cf. the 0x123/0x234/0x345/0x456 MT19937 key `[MU]`).

Not run (compute policy: no SEA sweeps): whether x0 = 2's prime admits a
prime-order curve with a = p − 3 and b ≤ 32858 — the ordering that would make
x0 = 3 "first usable" — is the named confirmation test for the x0 choice.

## 7. Era plausibility (rule 9)

CryptoPro, 2001–2006 (RFC 4357 is January 2006; the 2001 curve sets predate
it). The generator is the agency's own 1994 standard, which CryptoPro also
used — with published seeds — for its 34.10-94 sets in the same RFC. Plausible
by construction; the oddity is only that the 2001 prime's seed went unpublished.

## 8. What was verified and how `[C]`

- All 11 EC parameter-set primes: RFC text parsed by script, = std-curves, = gost-engine.
- Forward reproduction with the repo generator (ceiling variant; BC's floor variant also reproduces this particular p).
- Backward recovery: unique (x0, c) = (3, 0x123); forward regeneration bit-exact.
- 8/8 RFC 4357 34.10-94 seeds recovered by the same code.
- `python -m pytest phases/p5/test_p5.py -q` (repo venv) → 16 passed in 236 s; `python3 -m pytest … -m "not slow"` (system python, stdlib only) → 14 passed.

## 9. Not done / open

- The standard texts themselves were not fetched (blocked hosts); the procedure
  is validated by its eight published vectors, not by the Russian text.
- 2⁵¹² − 569: p − 1 not factored within 180 s (structured prime; irrelevant to the claim).
- The "why x0 = 3 / why c = 0x123" questions are open (§6); x0 = 3 is at best
  rank 2 under a pre-stated ordering.
- The RFC 4357 (x0, c, d) triples of the 34.10-94 sets (fourteen 32-bit values)
  were not swept as targets — out of this task's scope; they are now trivially
  reachable with `phases/p5/chain_recover.py` as the oracle.
