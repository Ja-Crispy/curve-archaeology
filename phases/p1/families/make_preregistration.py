#!/usr/bin/env python3
"""Emit phases/p1/families/preregistration.yaml — every individual Phase 1 label rule of
families F1–F10, written BEFORE any feature is computed on the 21 labelled candidates
(CLAUDE.md rule 10; PROPOSAL Phase 1 Steps 3–4).

    python3 phases/p1/families/make_preregistration.py        # writes the YAML, prints its sha256

The YAML is the book of record; this script only makes it reproducible. Rule-counting conventions
(PROPOSAL Phase 1 "Capacity"): a continuous feature = 2 rules (published-low / published-high, split at
the 10/11 boundary); a k-class feature = 2^(k-1) - 1 rules (every non-trivial subset up to complement,
each listed as its own rule); a binary feature = 1 rule. Families F1–F5 were spent in the lost pilot
(PROPOSAL App. A, registry rows p1-f1-pilot … p1-f5-walks-pilot): their individual rules are re-registered
here with status spent-in-pilot so they are NOT charged twice; the pilot's per-rule lists were lost, so
the itemisation below is a reconstruction consistent with the family counts (8/26/9/8/6) and is marked
as such. Evaluating them in-repo converts claimed-negative-unverified -> reproduced/refuted at no new cost.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
OUT = HERE / "preregistration.yaml"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_head() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


def subsets_up_to_complement(classes: list) -> list[list]:
    """All non-empty proper subsets S of `classes`, one of each complementary pair (the one containing
    classes[0]), i.e. 2^(k-1) - 1 subsets."""
    out = []
    k = len(classes)
    for r in range(1, k):
        for S in itertools.combinations(classes, r):
            if classes[0] in S:
                out.append(list(S))
    assert len(out) == 2 ** (k - 1) - 1, (k, len(out))
    return out


def continuous(fid: str, family: str, feature: str, desc: str, status: str, era: str, applies_binary: bool) -> list[dict]:
    return [
        {"id": f"{fid}-low", "family": family, "kind": "continuous-low", "feature": feature,
         "predicate": f"f['{feature}'] <= THETA_LOW('{feature}')   # THETA_LOW = 10th smallest value among the 21 labelled (ties included)",
         "direction": "published-low", "rules_charged": 1, "status": status, "era": era,
         "description": desc, "expressible_on_binary": applies_binary},
        {"id": f"{fid}-high", "family": family, "kind": "continuous-high", "feature": feature,
         "predicate": f"f['{feature}'] >= THETA_HIGH('{feature}')  # THETA_HIGH = 10th largest value among the 21 labelled (ties included)",
         "direction": "published-high", "rules_charged": 1, "status": status, "era": era,
         "description": desc, "expressible_on_binary": applies_binary},
    ]


def binary_rule(fid: str, family: str, feature: str, desc: str, status: str, era: str, applies_binary: bool,
                predicate: str | None = None) -> dict:
    return {"id": fid, "family": family, "kind": "binary", "feature": feature,
            "predicate": predicate or f"bool(f['{feature}'])   # (and its complement: one rule covers both directions)",
            "rules_charged": 1, "status": status, "era": era, "description": desc,
            "expressible_on_binary": applies_binary}


def kclass(fid: str, family: str, feature: str, classes: list, desc: str, status: str, era: str,
           applies_binary: bool) -> list[dict]:
    out = []
    for i, S in enumerate(subsets_up_to_complement(classes), 1):
        out.append({"id": f"{fid}-s{i}", "family": family, "kind": f"{len(classes)}-class subset",
                    "feature": feature, "subset": S,
                    "predicate": f"f['{feature}'] in {S!r}   # (and its complement)",
                    "rules_charged": 1, "status": status, "era": era, "description": desc,
                    "expressible_on_binary": applies_binary})
    return out


def main() -> int:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest = ROOT / "data" / "candidates" / "MANIFEST.json"
    P = "spent-in-pilot"      # F1–F5: charged by the pilot; evaluated here as re-verification, 0 new rules
    N = "registered"          # F6–F10: new, charged now
    era_sea = "1997–98 SEA implementation (Morain/Lercier-era code; FreeLIP toolchain) — cost of or structure found by point counting"
    era_prog = "the 1997–98 seed program itself (srand48 stream, SHA-1 expansion)"
    era_val = "an X9.62-era validator run on the finished parameters (FreeLIP zrandom, seeds 20000+)"
    era_par = "a chunked parallel search over the candidate stream on a 1997–98 multi-CPU box"

    rules: list[dict] = []

    # ---------------- F1 (pilot, 8): bounded-effort factorizations ----------------
    for q, name in (("n_minus_1", "n−1"), ("n_plus_1", "n+1"), ("twist", "twist order 2p+2−n"), ("absD", "|t²−4p|")):
        rules += continuous(f"F1-lpf-{q}", "F1", f"lpf_bits_{q}",
                            f"bit length of the largest prime factor of {name} under bounded effort (trial division to 2^20, PARI factor under a 3 s alarm); +inf (= 100000) when a composite cofactor remains",
                            P, "1997–98 era-computable auxiliary factorizations (rho, small ECM)", True)
    # ---------------- F2 (pilot, 26): residues of n and t mod 3, 4, 8 ----------------
    rules += kclass("F2-n-mod-3", "F2", "n_mod_3", [1, 2], "n mod 3 (n prime > 3 ⇒ {1,2})", P, era_prog, True)  # 1 rule
    rules += kclass("F2-n-mod-4", "F2", "n_mod_4", [1, 3], "n mod 4 (n odd ⇒ {1,3})", P, era_prog, False)      # 1 rule
    rules += kclass("F2-n-mod-8", "F2", "n_mod_8", [1, 3, 5, 7], "n mod 8", P, era_prog, False)                # 7 rules
    rules += kclass("F2-t-mod-3", "F2", "t_mod_3", [0, 1, 2], "t mod 3", P, era_prog, True)                     # 3 rules
    rules += kclass("F2-t-mod-4", "F2", "t_mod_4", [1, 3], "t mod 4 (t odd ⇒ {1,3})", P, era_prog, True)        # 1 rule
    rules += kclass("F2-t-mod-8", "F2", "t_mod_8", [1, 3, 5, 7], "t mod 8", P, era_prog, True)                  # 7 rules
    # 1+1+7+3+1+7 = 20 itemised; the pilot charged 26 (n mod 3 as a 3-class = 3 and 6 further unitemised rules).
    rules += [{"id": "F2-unitemised-pilot", "family": "F2", "kind": "accounting", "feature": None,
               "predicate": None, "rules_charged": 6, "status": P, "era": era_prog,
               "description": "pilot charged 26 rules for F2; 20 are itemised above (n mod 3 counted as 2 classes since n is prime); the remaining 6 are charged here and not evaluable (lists lost)",
               "expressible_on_binary": False}]
    # ---------------- F3 (pilot, 9): quadratic characters at x = ±1, ±2, ±3; root conventions ----------------
    for x in (1, -1, 2, -2, 3, -3):
        tag = f"{'m' if x < 0 else 'p'}{abs(x)}"
        rules.append(binary_rule(f"F3-chi-x{tag}", "F3", f"chi_x{tag}",
                                 f"kronecker(x³−3x+b, p) at x = {x} is +1 (the point x = {x} lies on the curve rather than the twist)",
                                 P, era_prog, False))
    rules.append(binary_rule("F3-b-even", "F3", "b_even", "b (program-convention root) is even", P, era_prog, False))
    rules.append(binary_rule("F3-b-lt-half-p", "F3", "b_lt_half_p", "b < p/2", P, era_prog, False))
    rules.append(binary_rule("F3-b-is-qr", "F3", "b_is_qr", "kronecker(b, p) = +1", P, era_prog, False))
    # ---------------- F4 (pilot, 8): Elkies/Atkin type of ℓ ≤ 23 ----------------
    for l in (3, 5, 7, 11, 13, 17, 19, 23):
        rules.append(binary_rule(f"F4-elkies-{l}", "F4", f"elkies_{l}",
                                 f"ℓ = {l} is Elkies: kronecker(t²−4p, {l}) = +1 (ramified 0 counted as Elkies-like: a square root exists)",
                                 P, era_sea, True))
    # ---------------- F5 (pilot, 6): RNG-consumption walks ----------------
    for E in ("b_exists", "b_missing"):
        for m in (1, 2, 3):
            rules.append({"id": f"F5-walk-{E}-m{m}", "family": "F5", "kind": "set-valued", "feature": "walk_visited",
                          "predicate": f"index in VISITED(run, event='{E}', m={m})   # the program consumes m extra 20-byte blocks after each candidate with {E}; a candidate is published iff the walk lands on it (evaluate.py: f5_visited)",
                          "rules_charged": 1, "status": P, "era": era_prog,
                          "description": f"after a candidate with {E}, the program swallows {m} more 20-byte seed blocks; skipped candidates are the ones the walk never examined",
                          "expressible_on_binary": False})
    rules += [{"id": "F1-F5-freelip-state-overhead", "family": "pilot-overhead", "kind": "accounting", "feature": None,
               "predicate": None, "rules_charged": 7, "status": P, "era": era_val,
               "description": "the 7-rule difference between the pilot's family table (57) and Appendix A's '≈ 64' (registry/phase1_families.yaml accounting: the FreeLIP state test on the later base points, p2-freelip-state-xg-*); charged, not evaluable here",
               "expressible_on_binary": False}]

    # ---------------- F6 (new, 6): SEA cost proxies ----------------
    rules += continuous("F6-L-elkies", "F6", "sea_L_elkies",
                        "least prime L such that ∏{ℓ ≤ L prime : kronecker(t²−4p, ℓ) ∈ {+1, 0}} ℓ > 4√p (Elkies-only SEA bound; ramified ℓ counted with Elkies)",
                        N, era_sea, True)
    rules += continuous("F6-atkin-count", "F6", "sea_atkin_count_below_L",
                        "number of primes ℓ < sea_L_elkies with kronecker(t²−4p, ℓ) = −1 (Atkin primes the Elkies-only algorithm would have skipped)",
                        N, era_sea, True)
    rules += continuous("F6-log2-match-sort", "F6", "sea_log2_match_sort",
                        "log2 ∏ φ(r_ℓ) over Atkin primes ℓ ≤ L_mix, where L_mix = least prime L with ∏{all primes ℓ ≤ L, ℓ ∤ D} ℓ > 4√p and r_ℓ = multiplicative order of π/π̄ in F_{ℓ²}* (ζ + 1/ζ = (t²−2p)/p mod ℓ): the size of the match-and-sort candidate set for t mod ∏Atkin",
                        N, era_sea, True)
    # ---------------- F7 (new, 16): 2-/3-power torsion structure ----------------
    rules.append(binary_rule("F7-t-mod-16-hi", "F7", "t_mod_16_hi", "(t mod 16) ≥ 8 — the bit of t mod 16 not already in t mod 8 (pilot F2)", N, era_sea, True))
    rules += kclass("F7-t-mod-9", "F7", "t_mod_9_class", [0, 1, 2], "(t mod 9) // 3 — the information in t mod 9 beyond t mod 3 (pilot F2)", N, era_sea, True)   # 3
    rules += kclass("F7-psi3-roots", "F7", "psi3_rational_roots", [0, 1, 2, 4],
                    "number of distinct F_p-roots of the 3-division polynomial ψ₃ (deg 4) = number of F_p-rational 3-isogenies ∈ {0,1,2,4}",
                    N, era_sea, False)   # 7
    rules.append(binary_rule("F7-psi4-type", "F7", "psi4_type_is_3_3",
                             "ψ₄/ψ₂ (deg 6) factors over F_p as [3,3] (True) vs [6] (False); theory for prime-order curves (E[2](F_p)=0, D ≡ 5 mod 8 ⇒ 2 inert, 2-depth 0) allows only these two; any other pattern is a bug flag",
                             N, era_sea, False))
    rules += kclass("F7-psi8-type", "F7", "psi8_type", ["3^8", "6^4", "12^2"],
                    "factor-degree pattern of ψ₈/ψ₄ (deg 24) over F_p; theory allows [3^8], [6^4], [12^2] only; any other pattern is a bug flag",
                    N, era_sea, False)   # 3
    rules.append(binary_rule("F7-vol3-depth-pos", "F7", "vol3_depth_pos",
                             "floor(v₃(t²−4p)/2) ≥ 1: the curve is below the crater of its 3-isogeny volcano (3 | conductor of Z[π])",
                             N, era_sea, True))
    rules += [{"id": "F7-vol2-depth", "family": "F7", "kind": "dead", "feature": "vol2_depth",
               "predicate": None, "rules_charged": 0, "status": "dead-by-theory",
               "era": era_sea,
               "description": "floor(v₂(t²−4p)/2): n odd prime ⇒ t odd ⇒ D ≡ 5 mod 8 ⇒ v₂(D) = 0 for every prime-order candidate; registered as dead (0 rules), verified computationally in features.jsonl",
               "expressible_on_binary": False}]
    # ---------------- F8 (new, 60): chunked parallel search ----------------
    for L in (500, 1000, 2000, 2500, 3000, 5000):
        for W in (2, 3, 4, 8, 16):
            for mode in ("worker-first-hit", "first-k-by-offset"):
                rules.append({"id": f"F8-L{L}-W{W}-{mode}", "family": "F8", "kind": "set-valued",
                              "feature": "candidate index (positions), acceptable set of the run (viable candidates before AND after the last published index)",
                              "params": {"L": L, "W": W, "mode": mode},
                              "predicate": f"index in F8_PREDICT(run, L={L}, W={W}, mode='{mode}', k=quota(run))   # block j=(index-1)//L goes to worker j mod {W}; worker-local time tau=(j//{W})*{L}+((index-1)%{L})+1; '{mode}': " + ("each worker stops at its own first acceptable candidate; the run publishes the k smallest-tau of those" if mode == "worker-first-hit" else "workers do not stop; the run publishes the k smallest-tau acceptable candidates overall") + "; quota k = number of curves the run published (3,3,1,1,1,1); one (L, W, mode) for all runs",
                              "rules_charged": 1, "status": N, "era": era_par,
                              "description": f"W={W} workers on blocks of L={L} candidates, {mode}",
                              "expressible_on_binary": True,
                              "truncation_note": "if the model's prediction depends on a block beyond the census range the rule is reported as census-truncated (not a hit, not a miss) for that run"})
    # ---------------- F9 (new, 16): seed / SHA-1 properties ----------------
    rules.append(binary_rule("F9-seed-top-bit", "F9", "seed_top_bit", "bit 159 of SEED (sign of SEED as a 160-bit two's-complement integer)", N, era_prog, True))
    rules.append(binary_rule("F9-seed-low-bit", "F9", "seed_low_bit", "bit 0 of SEED", N, era_prog, True))
    rules.append(binary_rule("F9-seed-neg-words-ge3", "F9", "seed_neg_words_ge3", "≥ 3 of the five big-endian 32-bit words of SEED have the top bit set (majority negative as signed longs)", N, era_prog, True))
    rules.append(binary_rule("F9-seed-has-zero-byte", "F9", "seed_has_zero_byte", "SEED contains a 0x00 byte", N, era_prog, True))
    rules.append(binary_rule("F9-seed-popcount-odd", "F9", "seed_popcount_odd", "popcount(SEED) is odd", N, era_prog, True))
    rules.append(binary_rule("F9-seed-last-byte-top-bit", "F9", "seed_last_byte_top_bit", "bit 7 of the last byte of SEED", N, era_prog, True))
    rules += kclass("F9-seed-mod-3", "F9", "seed_mod_3", [0, 1, 2], "SEED as a big-endian 160-bit integer, mod 3", N, era_prog, True)   # 3
    rules.append(binary_rule("F9-c-top-bit", "F9", "c_top_bit", "bit (l−2) of c — the highest bit A.3.3.2 does not clear (l = bitlen(p); for binary curves c := b in the normal basis, l = m)", N, era_prog, True))
    rules.append(binary_rule("F9-c-low-bit", "F9", "c_low_bit", "bit 0 of c", N, era_prog, True))
    rules += kclass("F9-c-mod-3", "F9", "c_mod_3", [0, 1, 2], "c mod 3", N, era_prog, True)   # 3
    rules.append(binary_rule("F9-c-popcount-odd", "F9", "c_popcount_odd", "popcount(c) is odd", N, era_prog, True))
    rules.append(binary_rule("F9-sha1-cleared-bit", "F9", "sha1_cleared_bit", "the bit of SHA-1(SEED) that A.3.3.2 clears (bit l−160s−1 of SHA-1(SEED) as an integer, s = ⌊(l−1)/160⌋) was 1", N, era_prog, True))
    # ---------------- F10 (new, 12): second-pass validator checks ----------------
    bp = "FreeLIP recipe verified on the six X9.62 base points (gens/test_vectors.py): ZRandom(seed, nbits=26), discard d limbs, then x = zrandomb(p) draws; a draw succeeds iff x³−3x+b is 0 or a square mod p; b = program-convention root (principal root for p ≡ 3 mod 4; for P-224 the larger root, b > p/2, the convention of the one P-224 parameter set published)"
    rules += continuous("F10-tries-s20000-d7", "F10", "bp_tries_s20000_d7", "number of zrandomb(p) draws until the first success, seed 20000, 7 discarded limbs; " + bp, N, era_val, False)
    rules.append(binary_rule("F10-first-ok-s20000-d7", "F10", "bp_first_ok_s20000_d7", "the first draw succeeds (seed 20000, 7 discards): a validator that takes one random x and re-verifies the order would pass; if x lies on the twist it reports 'wrong order'", N, era_val, False))
    rules += continuous("F10-tries-inc-d7", "F10", "bp_tries_inc_d7", "seed-increment model: seeds 20000+k, k = 0,1,2,…, each 7 discards then ONE zrandomb(p) draw; tries = first k+1 that succeeds", N, era_val, False)
    rules += continuous("F10-tries-s20000-d0", "F10", "bp_tries_s20000_d0", "as F10-tries-s20000-d7 with 0 discarded limbs", N, era_val, False)
    rules.append(binary_rule("F10-first-ok-s20000-d0", "F10", "bp_first_ok_s20000_d0", "the first draw succeeds (seed 20000, 0 discards)", N, era_val, False))
    rules += continuous("F10-tries-default-d7", "F10", "bp_tries_default_d7", "unseeded FreeLIP (zrstarts(7157891)), 7 discards, draws until success", N, era_val, False)
    rules.append(binary_rule("F10-first-ok-default-d7", "F10", "bp_first_ok_default_d7", "the first draw succeeds (unseeded, 7 discards)", N, era_val, False))
    rules.append(binary_rule("F10-first-ok-s20000-d7-otherroot", "F10", "bp_first_ok_s20000_d7_otherroot", "the first draw (seed 20000, 7 discards) succeeds on the curve with the OTHER root b' = p − b (for p ≡ 3 mod 4 that is the twist of the b-curve under x → −x; for P-224 an isomorphic curve)", N, era_val, False))

    # ---------------- accounting ----------------
    per_family: dict[str, int] = {}
    for r in rules:
        per_family[r["family"]] = per_family.get(r["family"], 0) + r["rules_charged"]
    pilot = sum(v for k, v in per_family.items() if k in ("F1", "F2", "F3", "F4", "F5", "pilot-overhead"))
    new = sum(v for k, v in per_family.items() if k in ("F6", "F7", "F8", "F9", "F10"))
    assert per_family["F6"] == 6 and per_family["F7"] == 16 and per_family["F8"] == 60 and per_family["F9"] == 16 and per_family["F10"] == 12, per_family
    assert pilot == 64, per_family
    total = pilot + new
    assert total <= 256
    import math
    doc = {
        "version": 1,
        "written_utc": now,
        "author": "families agent (Phase 1 Steps 3–4)",
        "git_head_at_writing": git_head(),
        "frozen_census": {"manifest": "data/candidates/MANIFEST.json", "manifest_sha256": sha256(manifest) if manifest.exists() else None},
        "labels": "the 21 viable candidates ≤ last published index of the four multi-candidate prime runs (run_<run>.json: viable_to_last_published; published = census field `published` non-null); 10 published / 11 skipped; NOT joined to features before evaluate.py runs",
        "unlabelled_controls": "viable candidates after the last published index (21), prime-order candidates excluded only by the length rule before (17) and after (3) the last published index; features computed, never scored",
        "capacity_bits": 18.4,
        "budget_rules_max": 256,
        "rule_counting": {"continuous": "2 rules (published-low: value ≤ 10th smallest; published-high: value ≥ 10th largest; ties included; the table is reported whatever the split)",
                          "k_class": "2^(k−1) − 1 rules, one per non-trivial subset up to complement, each listed",
                          "binary": "1 rule (predicate and its complement)",
                          "set_valued": "1 rule per parameterisation (F5 walks, F8 block models)"},
        "evaluation_protocol": "evaluate.py joins labels exactly once and evaluates every rule listed here exactly once, reporting the full 2×2 table (predicted published/skipped × actual). A 21/21 separator has margin = 18.4 − log2(N_total) with N_total = all rules charged below (pilot included); tier per PROPOSAL §2. Mandatory checks on any separator: (a) its values on prime239 1562, 2491, 2682 (skipped) and 2320 (published) and whether it coincides with trace sign / n ≤ p; (b) a rule expressible on binary curves must accept B-233/283/409/571 (phases/p1/binary/results.jsonl; zero skips there). Anything formed after seeing labels goes under `exploratory` in results.json, charged, never promoted.",
        "accounting": {"per_family": per_family, "pilot_charged": pilot, "new_charged": new, "total_charged": total,
                       "log2_total": round(math.log2(total), 3),
                       "margin_if_21_of_21": round(18.4 - math.log2(total), 2),
                       "tier_if_21_of_21": "below the Tier C threshold (16) by PROPOSAL §2; PROPOSAL Phase 1 calls such a rule 'a Tier C lead unless a mechanism supplies further bits' — reported as a lead for confirmation, never as an explanation",
                       "remaining_of_256": 256 - total},
        "features_module": "phases/p1/families/features.py (feature names as used in the predicates)",
        "rules": rules,
    }
    OUT.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=200))
    print(OUT, sha256(OUT), f"rules={len(rules)} charged={total}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
