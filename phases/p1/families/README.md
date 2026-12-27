# phases/p1/families — Phase 1 Steps 3–4: pre-registered rule families F1–F10 on the frozen census

**Question (PROPOSAL.md Phase 1).** Among the 21 acceptable candidates of the four multi-candidate prime runs the
1997–98 generator published 10 and passed over 11. Does any rule from the pre-registered families F1–F10
(`registry/phase1_families.yaml`) reproduce the 21 labels?

**Answer (2026-12-25, git base `783917f`).** **No.** All 161 evaluable rules of the 174 charged (64 pilot F1–F5
re-run in-repo + 110 new F6–F10) were evaluated exactly once on the frozen census; none separates the labels. Best
rule: 19/21 (`F6-log2-match-sort-high`), which also fails the binary-run constraint. The pilot's two Tier C leads
(L1 `t mod 8 ∈ {5,7}`, L2 Kronecker(D/11) = −1) are reproduced exactly (17/21 and 16/21) **and both would have
skipped published binary curves** (all four binary candidates have `t mod 8 = 3`; B-409/B-571 have (D/11) = +1).
The data are consistent with an independent keep-probability q ≈ 1/2 (q̂ = 10/21 = 0.476; LR of q̂ against q = 1/2
is 1.02; two-sided binomial p = 1.00). Had a 21/21 rule appeared its margin would have been 18.4 − log2(174) =
**10.96 bits** — below the Tier C threshold (16); such a rule is a lead for confirmation, never an explanation.
Controls (rule 8): planted labellings recovered 100/100, random labellings with a separator 0/1000.

## Protocol (CLAUDE.md rule 10) and files

| step | file | what |
| --- | --- | --- |
| 1 | `make_preregistration.py` → `preregistration.yaml` | every individual rule (id, family, predicate over named features, direction convention, rules charged) written **before** any feature was computed on the labelled candidates; sha256 `59f76975c2009ba01f54e02edfabac5c6ccee21005492c4e49ce388fa3f9b7e3` recorded in `research/families.md` §0 first |
| 2 | `features.py` → `features.jsonl`, `features_binary.jsonl`, `positions.json` | the feature set for all 62 candidates of interest (21 labelled, 21 viable after the last published index, 17 + 3 prime-order length-excluded) and the 4 published binary candidates; labels are **not** written |
| 3 | `evaluate.py` → `results.json` | the single label join; every rule's full 2×2 table, per-run breakdown, values on the four length-rule discriminators, predictions on the unlabelled controls, binary-run check, margin accounting, baseline, exploratory section |
| 4 | `controls.py` → `controls.json` | rule-8 controls: 100 planted labellings (a registered rule's own prediction) must be found as separators; 1000 random 10/11 labellings must produce no separator |
| — | `test_families.py` | 41 checks (hash, counts, number theory vs PARI, model unit tests, theory checks on the features, results consistency, an independent predictor reproducing every table) |
| — | `registry_rows.yaml` | rows for the lead to merge into `registry/hypotheses.yaml` (nothing in `registry/` is edited here) |

```
. .venv/bin/activate && . .venv/ca_env.sh
python3 phases/p1/families/make_preregistration.py       # (already done; do NOT re-run — it stamps the UTC time and git HEAD, so the sha256 above would change; the committed YAML is the record)
python3 phases/p1/families/features.py --workers 2       # 191 s wall / 304 CPU-s; PARI only in the workers
python3 phases/p1/families/evaluate.py                   # seconds
python3 phases/p1/families/controls.py                   # 22 s
python3 phases/p1/families/test_families.py              # exit 1 on failure
```

## Rule counting

PROPOSAL Phase 1 "Capacity": a continuous feature = 2 rules (published-low: value ≤ 10th smallest; published-high:
value ≥ 10th largest; ties included — the table is reported whatever the split), a k-class feature = 2^(k−1) − 1
rules (every subset up to complement, each listed as its own rule), a binary feature = 1 rule, a set-valued model
(F5 walk, F8 block model) = 1 rule per parameterisation. F1–F5's per-rule lists were lost with the pilot; they are
re-itemised here consistently with the family counts 8/26/9/8/6 (F2: 20 itemised + 6 unitemised; +7 FreeLIP-state
overhead to reach Appendix A's "≈ 64"), marked `spent-in-pilot`, and evaluated at **zero new cost**.

| family | rules | evaluated | best (either orientation) | best rule | note |
| --- | --- | --- | --- | --- | --- |
| F1 bounded factorizations | 8 (pilot) | 8 | 13/21 | lpf(n+1) low | 3 s alarm leaves n±1 incomplete for 20/62, twist 15/62, |D| 23/62 |
| F2 residues mod 3/4/8 | 26 (pilot) | 20 | 17/21 | t mod 8 ∈ {5,7} (= pilot L1) | published {5:5, 7:5}; skipped {1:6, 3:1, 5:1, 7:3} |
| F3 characters / root | 9 (pilot) | 9 | 15/21 | χ(x³−3x+b) at x = 1 | |
| F4 Elkies/Atkin ℓ ≤ 23 | 8 (pilot) | 8 | 16/21 | ℓ = 11 (= pilot L2) | published Elkies 4 / Atkin 6; skipped 10 / 1 |
| F5 RNG walks | 6 (pilot) | 6 | 15/21 | b-exists, m = 2 | every walk misses ≥ 1 published seed |
| F6 SEA cost proxies | 6 | 6 | **19/21** | log2 match-and-sort high (θ = 41.07) | fails binary check (B-233 35.0, B-283 38.7 vs B-409 60.2, B-571 115.0): scales with field size |
| F7 2-/3-torsion | 16 | 16 | 16/21 | (t mod 9)//3 ≠ 0 | 2-depth is identically 0 (D ≡ 5 mod 8) — dead, 0 rules; ψ₄ ∈ {[6],[3,3]}, ψ₈ ∈ {[12²],[6⁴],[3⁸]} exactly as theory predicts |
| F8 chunked parallel | 60 | 60 | 15/21 | L=500, W=16 | only 2/60 fully determined by the census (to 8000), but **all 60 falsified regardless**: each misses a published candidate (extending the census can only remove predictions) or mis-predicts in a complete run; 10 (all L = 500) also predict a different binary candidate |
| F9 seed / SHA-1 | 16 | 16 | 18/21 | ≥ 3 of 5 seed words negative | published 8/10, skipped 1/11; degenerate on binary seeds (lrand48 words have bit 31 = 0) |
| F10 validator checks | 12 | 12 | 13/21 | seed-increment tries low | noise; the real base points used distinct seeds (20000, 20420, …), so a fixed-seed validator is era-weak |

Full tables for every rule: `results.json` → `rules[*].table` (`TP/FP/FN/TN`, `correct`, `correct_complement`),
plus `per_run`, `discriminators`, `controls_predicted_published`, `binary_constraint`.

## Mandatory checks

- **Length-rule discriminators** (prime239 1562, 2491, 2682 skipped; 2320 published): reported for every rule; no
  rule coincides with trace sign / `n ≤ p` on the 21 (`coincides_with_trace_sign_on_21` is false everywhere).
- **Binary-run constraint** (B-233/283/409/571, zero skips): every rule marked `expressible_on_binary` is evaluated on
  `features_binary.jsonl` in the orientation stated and in its complement. Among rules at ≥ 17/21: L1 (`t mod 8 ∈
  {5,7}`) accepts 0/4 (all four have t mod 8 = 3); L2 accepts 2/4; the F6 proxies accept 2/4 (field-size scaling); F9
  neg-words is identically false on binary seeds. F8 block models: 50/60 would still have published the four binary
  candidates (enumeration to index 1000, `phases/p1/binary/results_extended.jsonl`), the 10 L = 500 models would not.
- **Baseline** (`results.json` → `baseline`): q̂ = 0.476; LR(q̂ : ½) = 1.024; skips before quota 5, 2 (three-curve runs)
  and 0, 1, 0, 3 (one-curve runs) against expectations 3 and 1; a deterministic 21/21 rule would have LR 2²¹ against
  q = ½ — none exists; binary runs: 4/4 first-acceptable published, probability 2⁻⁴ under q = ½.

## Exploratory (formed after seeing labels; charged; never promoted)

`X1-match-sort-per-bit-{low,high}`: log2(match-and-sort) / bitlen(field), the obvious size-normalised fix for the best
F6 rule — 15/21 at best and still 3/4 on the binary curves. Charged: N = 176, margin of a hypothetical separator 10.94.

## What this does not settle

F8 needs a census to ≈ W × L × (hits) candidates per run to be *fully* determined (up to ~10⁵ for L = 5000, W = 16;
~40 CPU-h at 521 bits); the falsification above does not need it. F10 assumes the validator's zrandom seed was
20000 (or 20000 + k); the six X9.62 base points used six different seeds, so a model in which the seed is a free
per-curve parameter is inadmissible (per-run capacity 12.1 bits) and untested. F1's bounded-effort factorizations
are incomplete for a third of the quantities at a 3 s alarm. Nothing here reaches the mechanism track (Step 5) or the
archive track (Step 6), which are where further bits must come from.
