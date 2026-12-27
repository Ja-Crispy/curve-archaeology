# research/mechanism.md — Phase 1 Step 5: the mechanism track

Agent key `mechanism`. Written 2026-12-25 on top of Gate 0 commit `995c453`. Code and data:
`phases/p1/mechanism/`. Tags: `[FP]` fetched primary, `[FS]` fetched secondary, `[C]` computed here, `[MU]`
memory, unverified.

## Task and the Gate-0 constraint

PROPOSAL Phase 1 Step 5: find a mechanism in the 1997–98 generator that explains why 11 of the 21 acceptable
prime-run candidates were passed over, with the hard constraint from Step 2 (`research/binary.md`): the same
seed program, eleven days later, skipped **none** of the binary candidates — all four published binary curves are
the first acceptable candidate of their run. So a mechanism must (i) reproduce the 10/11 split, (ii) accept 4/4
on the binary runs, and (iii) ideally reproduce a second artefact bit-exactly. Nothing below is an explanation;
everything is pre-registered, evaluated once, and scored.

## Pre-registration (rule 2) `[C]`

`phases/p1/mechanism/preregistration.yaml`, sha256
`17095d32f18249cc1843c0a20790b1b89e4c5eb124c40081ef87d0f77c0a85ec`, written 2026-12-25 05:46 UTC before any
evaluation; 15 mechanisms (M1a–d, M2a–d, M3a–d, M4, M5, M6) with predicate, parameters, hypothesis count,
search_bits, the three checks and an era note. A supplement (`preregistration_supplement.yaml`, sha256
`06fa136d32780ace8cb1689e40450cc241ea1197a5190d5993818e956a68555d`, 06:00 UTC) registers one model formed after
reading the LiDIA source (M3e, tagged `exploratory`) and the completion of one null control; it was written
before `evaluate_supplement.py` ran. `evaluate.py` refuses to run if the pre-registration hash differs from the one in
`results.json`; `test_mechanism.py` checks both hashes. One slip: M4's hypothesis count was written as 1,600; the
registered enumeration (K 1..16 × 12 L × 2 × 2 × 2) actually has 832 models (contiguous 16·12·2·2 = 768 plus
interleaved 16·2·2 = 64). The file was left untouched and the larger number is charged.

## Prior-art sweep (rule 12) — 2026-12-25 `[FS]`

Two web searches (NIST skipped candidate 876 / filter mechanism; X9.62 example-curve skips, FreeLIP base-point
seeds, LiDIA replay). Everything returned is Anthropic's post, Valsorda's bounty page, or secondary coverage of
them (pbxscience, blockchain.news, neoteo, blogspan): the skip of candidate 876 is still described as unexplained,
"some undocumented criteria … one of which is still not fully understood". Nothing new on a mechanism, nothing on
FreeLIP draw accounting, nothing on period point-counting replays beyond Appendix D's agent study. Sources:
[anthropic.com/research/ecdsa-curve-origins](https://anthropic.com/research/ecdsa-curve-origins),
[words.filippo.io/seeds-bounty](https://words.filippo.io/seeds-bounty/),
[pbxscience.com](https://pbxscience.com/claude-traces-the-nist-elliptic-curve-seeds-to-a-1990s-random-number-generator/).

## Primary text used `[FP]`

ANSI X9.62 draft 1998-09-20 (sha256 `6cb44495bf816008…`, `SCRATCH/dl_x962_1/x9-62-09-20-98.pdf`, text extracted
with `data/params/pdftext.py` under `python3 -I`):
* A.2.1 Miller–Rabin: "2.1. Choose random a in the interval [2, n−1] … For this Standard, a value of T ≥ 50 shall be used."
* A.2.2 near primality: trial division ℓ ≤ lmax, "If n < rmin, then output 'not nearly prime'", then A.2.1.
* A.3.1: "1. Generate a random point R (not O) on E. (See Annex D.3.1.) 2. Set G = hR. 3. If G = O then go to Step 1.
  4. Set Q = nG. 5. If Q ≠ O, then output 'wrong order' and stop."
* A.3.2 Note 5: "Cryptographically suitable elliptic curves over fields as large as F2^196 can be randomly generated
  in about 5 hours on a workstation (see [24] and [25])" — [24] Lercier, EUROCRYPT '97; [25] Lercier–Morain,
  EUROCRYPT '95.
* D.1.4: Algorithm 1 (p ≡ 3 mod 4) deterministic; Algorithm 2 (p ≡ 5 mod 8) deterministic; Algorithm 3 (p ≡ 1 mod 4)
  "2. Generate random P with 0 ≤ P < p … 4. If V² ≡ 4Q output y = V/2 … 5. If U ≢ ±1 output 'no square roots
  exist' … 6. Go to Step 2."
* D.1.6 Alg. 2 (polynomial basis, m odd): half-trace, then "Compute γ = z² + z. If γ = β output z, otherwise 'no
  solutions exist'"; D.3.1 Case II: "7. If the output of Step 6 is 'no solutions exist', then go to Step 1."

FreeLIP 1.1 `lip.c` (sha256 `46dc20471651d4fe78db17857224e34b2eb6bcfa8be87ce97e59e418907d206d`, the copy fetched by
the `gens` builder): `zcomposite(m, t, firstbase)` draws its base as `(3 + zrandom(sm)) & RADIXM` with
`sm = m[1] − 3` (the low limb of m) or `RADIXM − 3`; with `firstbase ≠ 0` the first round uses `firstbase` without a
draw. `zprobprime(a, T)`: trial division to `a[0]·5·NBITS`, `zcomposite(a, 1, 2)`, then `zmcomposite(a, T)` which
draws T bases. `zsqrtmod` is deterministic (Tonelli–Shanks with the smallest non-residue). `zrandoml`, `ph2set`
(2 draws) are not relevant.

## Results `[C]` (full tables in `phases/p1/mechanism/results.json`, `results_supplement.json`, `README.md`)

**M1 — prime-field-only steps.** All dead by analysis, confirmed by computation:
* M1a: D.1.4 Alg. 1 is deterministic for the five p ≡ 3 mod 4 runs, i.e. for 18 of the 21 labels; the randomised
  Lucas branch exists only for P-224 (p ≡ 1 mod 8; 3 skipped, 1 published) and is Las Vegas — only a one-attempt
  implementation could fail a residue, at ~1/2, and only there. It cannot produce the split in prime239/prime192/P-256.
* M1b: all 21 orders pass A.2.2 with h = 1 (recomputed).
* M1c: a Python port of `zcomposite/zmcomposite/zprobprime` run on the 21 n with 1000 random bases each: 0 false
  composites; composites (products, Carmichael 561) detected. FreeLIP's test is a correct strong-pseudoprime test and
  cannot reject a prime whatever the base. **Draw accounting:** `zprobprime(n, 7)`, `zprime(n, 7, 0)` and
  `zprime(n, 8, 2)` each consume exactly 7 single `zrandom` draws on a prime; `zprobprime(n, 50)` consumes 50. The
  "7 discarded draws before the first `zrandomb(p)`" of the six base-point seeds (`gens/test_vectors.py`) is therefore
  consistent with one 7-round primality call in the base-point program — and *inconsistent* with a T = 50 call there.
  This is a consistency, not a prediction: the draws do not change the stream in any observable way.
* M1d: published t > 0: 9, t < 0: 1 (prime239v2); skipped 8 / 3. The length rule is not "t > 0".

**M2 — A.3.1 random point on a separate RNG, with FreeLIP draw accounting and the binary analogue.** Model: for each
candidate that reaches the point step the program consumes D_pre draws (M1c), draws ONE x, and treats "no square
root" as "wrong order". The binary analogue draws x ∈ F_2^m and needs Tr(x + a + b·x⁻²) = 0 (half the x; D.1.6).
* M2a (6 structured seeds × D_pre {0, 7, 50} × scope {viable, all prime-order}): 0/36 hits, best 14/21; null 0/1000.
* M2b (`zrstarts(s)`, s = 0..65535 — the small-integer reading of 20000..20517): 393,216 hypotheses, **one** exact
  21/21 fit (s = 11031, D_pre = 7, viable scope) against a chance expectation of 0.19; its binary prediction is 2/4,
  so 0 hits at the pre-declared 25/25. The null control behaved exactly as the pre-registration predicted (200
  chance 21/21 hits per 1000 random patterns, expected 187.5; 15 at 25/25, expected 11.7): the sweep is wider than
  the capacity and is recorded as an enumeration, **not tested** under rule 8. Planted replays 100/100.
* M2c (second `srand48(t + δ)` stream, |δ| ≤ 300, clock or halved, bytes or words, two scopes): 0/4808, best 18/21;
  null 0/1000 at 25/25 (2 chance hits at 21/21, expected 2.3); planted 100/100. The "65536-period reseeding"
  reading — `srand48(t)` re-issued before every check, which makes x the stream head for every candidate — is M2d's
  `stream_head` source: 8/21.
* M2d (x = SEED, c, b, SHA-1(SEED), stream head): best 11/21; binary x = seed 3/4, b_pb 2/4, b_nb 2/4.
* (iii) is structurally unavailable for M2: the x drawn during a generation run was never published, and the six
  base points were produced in a separate pass with explicit seeds (ordered by curve name). Under M2 the only
  cross-check is M1c's "7 draws", which is consistent with D_pre = 7 and silent on everything else.
* (ii) under shared code: a one-x check would fail each binary run with probability ~1/2 as well; the 4/4 outcome is
  2⁻⁴ against it. Under different binary code (the seed slicing already differs: 31-bit words vs bytes; halved clock)
  it says nothing. Both readings are reported per hypothesis.

**M3 — point-counting failure modes** (features from t and q only; Elkies iff Kronecker(t² − 4q, ℓ) ≥ 0; exact
Atkin candidate counts from the Frobenius order in PGL₂(F_ℓ); verified on toy cases in `test_mechanism.py`):
* M3a Elkies-only bound L_E and M3b Atkin count / match-and-sort size at the Schoof bound (= family F6, 6 rules): no
  threshold separates; best 17/21, 16/21, 18/21. Striking but sub-threshold: on every feature the **published**
  curves are the *harder* ones to count (match-and-sort 27.5–81.3 bits vs 16.8–47.4 for the skipped). An
  abort-on-hard mechanism predicts the opposite. It is the same signal as pilot lead L2 (ℓ = 11 Atkin among the
  published), not an independent one.
* M3c eigenvalue sign error at one ℓ (= family F4): best 16/21 at ℓ = 11 with published Elkies 4 / Atkin 6 and
  skipped 10 / 1 — the pilot's L2 numbers reproduced exactly, so `p1-f4-pilot` and `p1-lead-l2-kronecker-11` are
  **reproduced in-repo** (registry row `p1-mech-m3c-f4-reproduction`, `supersedes: p1-f4-pilot`).
* M3e (exploratory; the LiDIA ECO stopping rule transcribed from the fetched source — see M3d): 0/20 parameter
  choices; with the fetched modular-polynomial table (ℓ ≤ 293) and `MAX_NOF_TRACES = 9·10⁶` the rule counts every
  candidate ≤ 384 bits and **rejects the published P-521 candidate** (and B-571): whatever counted P-521 in 1997 had a
  larger table or a looser cap, so this exact rule is excluded as the filter. Smaller tables reject many published
  curves.
* M3d: the binary counts being a different program (X9.62 cites Lercier for F_2^n) remains the natural explanation
  of (ii) for any prime-only mechanism; it is documentary, not a label fit.

**M4 — parallel-job process models.** 832 models (K ≤ 16 workers; interleaved or contiguous blocks of L; a worker
stops at its first hit or continues; the main program publishes the first Q reports by index or by equal-speed
scan time). **0 consistent with all six runs; 0 of the 60 F8 rules.** The prime239 run alone excludes every model:
its first acceptable candidate (36) is the first report under any assignment and selection, yet it was skipped;
any process in which the first hit found is kept cannot produce prime239. P-256 (876 skipped, 1842 kept) is
reproduced by 118 models, e.g. K = 2, L = 1000 by scan time (1842 is 842 candidates into its block, 876 is 876),
but none of those survives prime192 and P-224 (22 and 28 models each) — and no F8 combination survives even the
one-curve runs' companions. Planted 100/100; null 11/1000 random assignments admit a model, so the test discriminates.

**M5/M6.** Editorial choice is untestable here. Numbering: prime239v1–3 follow stream order (and decreasing b);
prime192v1–3 (139, 6013, 5228) are numbered by increasing SEED value and by nothing else tried; no key orders both
runs, and with 7 keys × 2 directions per 3-item run a fit is expected by chance.

### What survives

Nothing reaches 21/21 with a passing control. The data are still consistent with the independent-coin baseline
(PROPOSAL Step 4), with one deterministic-looking residue that is *not* new: published curves tend to be the ones
with more small Atkin primes (L2; here 16–18/21 on three F6 features). The cleanest new fact is negative and
structural: **no process in which the first acceptable candidate found is kept can be the mechanism** (prime239
candidate 36), and **no single-random-point check on any of ≈4·10⁵ seedings of the two period generators** fits
the labels together with the binary 4/4.

## Period software (M3d) — what is obtainable `[FS]`/`[C]`

| software | status | detail |
| --- | --- | --- |
| LiDIA + ECO (Müller/Maurer) | **obtainable** | GitHub `mkoeppe/LiDIA` master tarball (= `passagemath/upstream-LiDIA`), sha256 `3c3322a3c037f87f0ee118c01c2642ee766873d9c887a3d6524147fd40871876`, 21,984,503 bytes, fetched 2026-12-25 into `SCRATCH/dl_mechanism_1/` (untrusted; read only with scripts). `src/ec_order/eco_gfp/eco_gfp/{eco_prime,trace_list,trace_mod,meq_prime,EC_domain_parameters_P1363}.cc`, authors "Volker Mueller (VM), Markus Maurer (MM)" in the headers; copyright 1994–2001; ChangeLog starts 2001-05-02 (the tree is the 2001–2006 LiDIA, not a 1997 snapshot; `mkoeppe/LiDIA-history`, the SVN conversion, 404s on every branch tried). 61 modular-polynomial files to ℓ = 293 (`share/LiDIA/MOD_EQ`), `MAX_MEQ_PRIME = 1019 // VM, has to be changed`, `trace_list::MAX_NOF_TRACES = 9000000`, hard error "Not enough primes available" when the table is exhausted, and a P1363 curve generator with "early abort for E and twist(E)". Not built (time box; 2001 C++). The stopping rule was transcribed as M3e. Müller's 1995 thesis as the origin of ECO is `[MU]`. |
| ECPP (Morain) | not obtainable | home page reachable (sha256 of the page `ce248b41…05d2`); it lists results with ECPP-V11 and no download of V3.4.1 |
| Lercier's F_2^n SEA | not obtainable | `perso.univ-rennes1.fr` resets the connection |
| PARI 1.39 (1997) | not obtainable (and irrelevant) | `pari.math.u-bordeaux.fr/pub/pari/OLD/` resets; 1.x had no SEA |
| NTL 1.x, SIMATH, KASH 1990s | not obtainable | NTL page lists 11.x only; SIMATH 404; KASH page has no 1990s source |
| Magma, ZEN/BigNum, Lercier–Morain's own code | not attempted | commercial / never public |

## Second artefact (iii) — status

The only artefact a Step-5 mechanism could reproduce bit-exactly is a FreeLIP draw sequence tied to the six
base-point seeds. What this track establishes: the six-seed pass consumed exactly one 7-round FreeLIP primality
call (or any other 7-draw call) before its first `zrandomb(p)`; the generation runs, if they used FreeLIP at all,
left no artefact (their x values are not published, and the four later base points are not `zrandomb` outputs under
the state-complete test, `p2-freelip-state-xg-*`). So (iii) is unavailable to every mechanism here, which is why all
of them are capped at accounting-only regardless of label fit.

## Decisions

* Threshold 21/21 for (i) and 25/25 for (i)+(ii) fixed in the pre-registration; partial fits are tables only.
* NBITS = 26 only (forced by the base points); NBITS 30/62 not run (`implausible`, not spent).
* No PARI, no new point counts: every feature comes from the frozen t, n, b, p (and the binary N, b, m).
* The LiDIA model was registered in a supplement rather than by editing the original file (rule 2: rows are
  never changed after the fact).

## Not done / caveats

* LiDIA ECO not built and not run on the 21 candidates ("rebuild period point-counting code and run it" is only
  half done: obtained and read, not executed). Building it is a day of C++/autotools work; worth doing only if the
  archive track makes LiDIA the likely tool.
* M3 features use the *known* trace; a real SEA run's Elkies/Atkin split is the same, but its candidate sets could
  be larger when the splitting degree is not computed (`DONT_COMPUTE_SP_DEGREE`); the 2-part modulus is a fixed 2^k
  rather than LiDIA's data-dependent 2-adic climb.
* M2 models draw one x per candidate in a fixed scope; models in which draws also happen on aborted (composite)
  candidates were not run (the census has no orders for them).
* The "with/without 65536-period reseeding" instruction was read as the stream-head model (M2d) and the
  second-stream model (M2c); if it meant a periodic `srand48` re-seed every 2^16 draws inside one stream, that is
  not run.
* Rule 8 planted controls are deterministic replays (the pipelines are exact functions of their parameters), which
  is why they are 100/100; the informative controls are the nulls.
* `registry_rows.yaml` is not applied to `registry/` (lead's job); family accounting (F4 reproduced, F6 and F8
  spent) is flagged there.

## Commands

```
. .venv/bin/activate && . .venv/ca_env.sh
python3 phases/p1/mechanism/evaluate.py             # 181.4 s → results.json
python3 phases/p1/mechanism/evaluate_supplement.py  # 71.5 s  → results_supplement.json
python3 phases/p1/mechanism/controls.py             # 1 s     → controls.json (M2c 100/100, M2d 100/100)
python3 phases/p1/mechanism/test_mechanism.py       # 15 ok, 0 failures
```
