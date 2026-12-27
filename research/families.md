# research/families.md — Phase 1 Steps 3–4: pre-registered rule families F1–F10 on the frozen census

Tags: `[FP]` fetched primary, `[FS]` fetched secondary, `[C]` computed here, `[MU]` memory unverified.
Working directory: `phases/p1/families/`. Nothing here edits `registry/`; rows for the lead are in
`phases/p1/families/registry_rows.yaml`.

## 0. Pre-registration record (written BEFORE any feature was computed on the labelled candidates)

- `phases/p1/families/preregistration.yaml` written 2026-12-25T05:44:46Z at git HEAD `995c453` by
  `phases/p1/families/make_preregistration.py`.
- **sha256 = `59f76975c2009ba01f54e02edfabac5c6ccee21005492c4e49ce388fa3f9b7e3`** (2196 lines, 164 rule entries,
  174 rules charged: 64 pilot F1–F5 incl. the 7-rule FreeLIP-state overhead, marked `spent-in-pilot`, +
  110 new: F6 6, F7 16, F8 60, F9 16, F10 12). Total 174 ≤ 256; 82 of the 256 remain (the proposal's
  89-rule reserve for the mechanism/archive tracks is 7 short — see §4).
- Frozen census: `data/candidates/MANIFEST.json` (sha256 recorded inside the YAML). Labels (10 published /
  11 skipped among the 21 viable candidates ≤ last published index) were NOT joined to any feature before
  `evaluate.py` ran; the label indices themselves are public (PROPOSAL Phase 1 table) and were known to me
  while writing the rules — the protection the protocol gives is that every rule and its direction/split
  convention is fixed in the YAML, hashed, before any feature value was seen.
- Margin of a 21/21 separator at N = 174: 18.4 − log2(174) = 18.4 − 7.44 = **10.96 bits** — below the Tier C
  threshold (16) of PROPOSAL §2 ("below 16 is logged noise"); PROPOSAL Phase 1 nonetheless calls such a rule
  "a Tier C lead unless a mechanism supplies further bits". Any separator here is therefore reported as a
  *lead for confirmation* (Step 2 binary labels / Step 5 mechanism), never as an explanation.

*Correction added after evaluation (the paragraph above is kept as written):* the git HEAD recorded inside the
YAML (`git_head_at_writing`) is `783917f` — the lead had committed registry work on top of `995c453` before the
YAML was written; `995c453` above is the hash I had read from `git log` earlier in the session. Nothing else changes.

(Sections 1–9 were written after evaluation.)

## 1. What was built `[C]`

| file | purpose |
| --- | --- |
| `make_preregistration.py` → `preregistration.yaml` | every individual rule of F1–F10 with predicate, direction convention and charge |
| `features.py` → `features.jsonl` (62 prime candidates), `features_binary.jsonl` (4 published binary), `positions.json` | the feature set; labels not written |
| `evaluate.py` → `results.json` | the single label join; every rule's 2×2 table, per-run breakdown, discriminator values, control predictions, binary check, baseline, exploratory section |
| `controls.py` → `controls.json` | rule-8 planted / null controls for the family evaluation |
| `test_families.py` | 41 checks; `python3 phases/p1/families/test_families.py` → `41 passed, 0 failed` |
| `README.md`, `registry_rows.yaml` | summary; rows for the lead |

Runtime: features 191 s wall / 304 CPU-s with 2 workers (max 12 s per candidate, dominated by the 3 s factor
alarms); evaluate seconds; controls 22 s. Everything is deterministic given `features.jsonl` and the YAML
(`test_families.py` re-derives every table with an independent predictor, `controls.predict`).

## 2. Features and how they were verified `[C]`

- **Inputs** `[FS→FP-cross-checked]`: `data/candidates/*.jsonl` (seed, c, both roots, n, trace) and `run_*.json`
  lists; `phases/p1/binary/results.jsonl` for the binary candidates. The program-convention root is the census
  principal root for p ≡ 3 mod 4 (the root every published p ≡ 3 mod 4 curve uses, `run_*.json` →
  `b_matches_principal_root`) and the larger root (b > p/2) on P-224 — the convention of the one P-224 parameter
  set published; this is a fact about the generator's square root, not a label.
- **Kronecker symbol**: pure-Python `kron`, checked against PARI `kronecker` on 1000 random pairs (test).
- **F6** (new): Elkies/Atkin from the trace (kronecker(t²−4p, ℓ); ramified ℓ counted with Elkies); r_ℓ = order of
  ζ = π/π̄ in F_{ℓ²}* from ζ + 1/ζ = (t²−2p)/p mod ℓ, checked against PARI `fforder` on a toy prime-order curve;
  t ≡ 0 mod ℓ handled as ζ = −1 (r = 2 — the first run crashed on prime239, ℓ = 11, t ≡ 0; fixed before any
  labelled feature was written). Match-and-sort size = ∏ φ(r_ℓ) over Atkin ℓ ≤ L_mix.
- **F7** (new): PARI `elldivpol` / `factormod`; degrees asserted (ψ₃ 4, ψ₄/ψ₂ 6, ψ₈/ψ₄ 24). Theory for prime-order
  curves (E[2](F_p) = 0 ⇒ t odd ⇒ D ≡ 5 mod 8 ⇒ 2 inert, 2-depth 0; Frobenius acts on E[2^k] ≅ O_K/2^k by
  multiplication, orbits = cosets of ⟨π⟩ in (O_K/2^k)*/±1) predicts ψ₄ ∈ {[6],[3,3]} and ψ₈ ∈ {[12²],[6⁴],[3⁸]} only,
  with [3,3] ⇔ {[3⁸],[6⁴]}. **Observed on all 62 candidates: exactly that** (ψ₄: [6] 49, [3,3] 13; ψ₈: [12²] 49,
  [6⁴] 6, [3⁸] 7; D mod 8 = 5 and 2-depth 0 everywhere). The 2-volcano depth was registered dead (0 rules) on
  this argument and the data confirm it. ψ₃ roots ∈ {0: 43, 1: 17, 4: 2}.
- **F9** (new): byte/word/bit patterns of SEED, bits of c, the SHA-1 bit that A.3.3.2 clears (index l−160s−1,
  checked in the test). For binary candidates c := b in the normal basis (`b_nb_hex`); whether the binary
  procedure clears that bit the same way was not re-read from the draft `[MU]` — the rule is reported but weak there.
- **F10** (new): the FreeLIP recipe exactly as verified on the six X9.62 base points in `gens/test_vectors.py`
  (`ZRandom(seed, 26)`, 7 discarded limbs, `zrandomb(p)` draws, success iff x³−3x+b is 0 or a square); the test
  reproduces "prime192v1, seed 20000 → 2nd draw". Variants: 0 discards, unseeded (7157891), seed-increment
  (20000+k, one draw each), other root.
- **F1–F5** (pilot families, re-run at zero cost): `curves.features.bounded_factor` (trial division 2^20 + PARI
  `factor` under a 3 s alarm; incomplete = +∞), residues, characters, Elkies/Atkin ℓ ≤ 23, and the six
  RNG-consumption walks simulated over the full b-exists sequence of each run (`positions.json`).

## 3. Results (every rule's table is in `results.json`; summary here) `[C]`

**No rule separates the 21 labels.** Best per family (either orientation), with the direction stated:

| family | best | rule | published vs skipped |
| --- | --- | --- | --- |
| F1 | 13/21 | lpf(n+1) low; lpf(|D|) high | factorization incomplete at 3 s for n−1 20/62, n+1 20/62, twist 15/62, |D| 23/62 |
| F2 | 17/21 | t mod 8 ∈ {5,7} = **pilot L1 reproduced exactly** | {5:5, 7:5} vs {1:6, 3:1, 5:1, 7:3} |
| F3 | 15/21 | χ(x³−3x+b) at x = 1 (and x = −2) | 3/10 vs 8/11 on curve |
| F4 | 16/21 | ℓ = 11 Atkin = **pilot L2 reproduced exactly** | Atkin 6/10 vs 1/11 |
| F5 | 15/21 | b-exists, m = 2 | every walk misses ≥ 1 published seed |
| F6 | **19/21** | log2 match-and-sort high, θ = 41.07 | [28.5, 41.1, 42.8, 43.4, 45.4, 48.6, 51.8, 53.5, 72.9, 86.3] vs [17.8, 29.2, 31.5, 32.7, 36.0, 36.9, 37.0, 38.2, 39.0, 41.0, 48.4]; Atkin-count high 18/21 (θ = 22); L_elkies high 17/21 |
| F7 | 16/21 | (t mod 9)//3 ≠ 0 | {1:3, 2:7} vs {0:6, 1:2, 2:3}; ψ₄ [3,3] 1/10 vs 3/11; 3-depth ≥ 1: 1/10 vs 0/11 |
| F8 | 15/21 | L = 500, W = 16 | see §5: all 60 falsified regardless of census truncation |
| F9 | 18/21 | ≥ 3 of 5 seed words negative | 8/10 vs 1/11 |
| F10 | 13/21 | seed-increment tries low | first-draw success (20000, d7): 4/10 vs 5/11 — noise |

Pilot rows `p1-f1-pilot … p1-f5-walks-pilot` → **reproduced** (negative, both leads at the pilot's partial counts).

## 4. Accounting

Charged: pilot 64 (F1 8, F2 26 = 20 itemised + 6 unitemised, F3 9, F4 8, F5 6, FreeLIP-state overhead 7) + new 110
(F6 6, F7 16, F8 60, F9 16, F10 12) = **174**; + 2 exploratory (§7) = 176. log2(174) = 7.44; a 21/21 separator
would carry margin **10.96 bits** (10.94 with the exploratory pair) — below Tier C. Remaining of the 256-rule
confirmatory budget: 80 after the exploratory pair (the proposal's 89-rule reserve for Steps 5–6 is thus 9 short;
the lead should decide whether the F2 "unitemised 6" and the 7-rule overhead are to be charged at all).

## 5. Mandatory checks

- **Length-rule discriminators**: every rule's values on prime239 1562/2491/2682 (skipped) and 2320 (published) are
  in `results.json`; no rule coincides with trace sign / n ≤ p on the 21.
- **Binary-run constraint** (B-233/283/409/571; `features_binary.jsonl`; ℓ = 2 excluded from the SEA proxies in
  characteristic 2, ψ-types and F10 not expressible): **L1 would have skipped all four** (every published binary
  curve has t mod 8 = 3); **L2 would have skipped B-409 and B-571** ((D/11) = +1 there, −1 for B-233/B-283); the F6
  proxies accept B-409/B-571 and reject B-233/B-283 (the raw features scale with the field size); F9 neg-words is
  identically false on binary seeds (lrand48 words have bit 31 = 0), so that check is uninformative. F8: 50/60
  models would still have published the four binary candidates (enumeration to index 1000), the 10 L = 500 models
  would have published a later candidate.
- **F8 and the census range**: only 2/60 models are fully determined by the census (L = 1000, W = 2, by offset: 13/21;
  L = 500, W = 3, by offset: 9/21). For the rest the prediction window exceeds index 8000 (up to ≈ 10⁵ for L = 5000,
  W = 16; ≈ 40 CPU-h at 521 bits). The falsification does not need it: extending the census only adds candidates
  with smaller local time, which can only *remove* predictions, so a published candidate the model does not predict
  stays unpredicted; every model has at least one such miss or a wrong prediction in a run whose window is complete.
  (`results.json` → `rules[F8-*].falsified_by`.)

## 6. Baseline (`results.json` → `baseline`)

Independent keep-probability q per acceptable candidate with quota stopping (likelihood q¹⁰(1−q)¹¹ whatever the
stopping): q̂ = 0.476; LR(q̂ : ½) = 1.024; two-sided binomial p = 1.00; skips before quota 5, 2 (three-curve runs) and
0, 1, 0, 3 (one-curve runs) against expectations 3 and 1 — as PROPOSAL "What the data already says". A deterministic
21/21 rule would have LR 2²¹ against q = ½ (and 1/(q̂¹⁰(1−q̂)¹¹) ≈ 2.07 × 10⁶ against q̂); no such rule exists, and a
deterministic rule with any error has likelihood 0, so no imperfect rule competes with the baseline at all. The
binary runs' 4/4 first-acceptable-published outcome has probability 2⁻⁴ under q = ½ (phases/p1/binary).
**The data are consistent with q ≈ 1/2.**

## 7. Exploratory (formed after seeing labels; charged; never promoted)

`X1-match-sort-per-bit-{low,high}`: the F6 match-and-sort size divided by the field bit length. 15/21 at best;
accepts 3/4 binary curves. Noise. Nothing else was tried after the labels were joined.

## 8. Protocol notes and deviations (stated plainly)

1. During a smoke test of `features.py` on a toy curve, run after the YAML was hashed but before the labelled
   features were computed, I passed the prime192v1 SEED and c (a published candidate) through `seed_features`
   and saw its F9 values. No rule or convention was changed afterwards (the hash proves it); the exposure is
   recorded here for completeness.
2. `results.json` was regenerated three times after the first evaluation: once because the F8 per-run prediction
   field collided with the per-run accuracy field in the output (reporting only), once to add the
   "falsified regardless of truncation" flags and the exploratory pair. The rule tables are a deterministic function of
   `features.jsonl` and the YAML and did not change (the independent predictor in `test_families.py` reproduces all 161).
3. `features.py` crashed on its first run (ζ order for t ≡ 0 mod ℓ, §2) before any labelled record was written;
   the fix (r = 2) was made and the run restarted. The feature semantics in the YAML were not changed.
4. The F2 itemisation (20 of 26) and the 7-rule overhead are reconstructions of lost pilot lists; they are charged
   as the pilot charged them and are not claimed as the pilot's actual rules.

## 9. Not done / open

- F8 cannot be *fully* enumerated with the present census (above); the negative stands on the monotonicity argument.
- F1 at a larger factoring effort (the 3 s alarm leaves a third of the quantities incomplete).
- F10 with the validator's seed as a free per-curve parameter is inadmissible under the per-run capacity and was
  not tested; the six real base-point seeds (20000, 20420, 20507, 20509, 20512, 20517) say the seed was not fixed.
- Mechanism (Step 5) and archive (Step 6) tracks: not part of this task; they are where any further bits must come
  from — Phase 1 cannot reach Tier C from these labels under any family tested here.
