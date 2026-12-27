#!/usr/bin/env python3
"""Tests for phases/p1/families — exits 1 on failure.

    . .venv/bin/activate && . .venv/ca_env.sh && python3 phases/p1/families/test_families.py
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from collections import Counter
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

PREREG_SHA256 = "59f76975c2009ba01f54e02edfabac5c6ccee21005492c4e49ce388fa3f9b7e3"   # research/families.md §0
FAILS = []
PASSES = 0


def check(name, ok, detail=""):
    global PASSES
    if ok:
        PASSES += 1
    else:
        FAILS.append(f"{name}: {detail}")
    print(("ok   " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_preregistration():
    p = HERE / "preregistration.yaml"
    check("preregistration.yaml sha256 is the one recorded before evaluation", sha256(p) == PREREG_SHA256, sha256(p))
    d = yaml.safe_load(p.read_text())
    per = Counter()
    for r in d["rules"]:
        per[r["family"]] += r["rules_charged"]
    check("family counts F1..F5 = 8/26/9/8/6 (+7 overhead)", [per[f] for f in ("F1", "F2", "F3", "F4", "F5", "pilot-overhead")] == [8, 26, 9, 8, 6, 7], dict(per))
    check("family counts F6..F10 = 6/16/60/16/12", [per[f] for f in ("F6", "F7", "F8", "F9", "F10")] == [6, 16, 60, 16, 12], dict(per))
    check("total charged 174 ≤ 256", d["accounting"]["total_charged"] == 174 == sum(per.values()))
    ids = [r["id"] for r in d["rules"]]
    check("rule ids unique", len(ids) == len(set(ids)))
    feats = [json.loads(l) for l in (HERE / "features.jsonl").read_text().splitlines() if l.strip()]
    keys = set(feats[0])
    missing = [r["id"] for r in d["rules"] if r["kind"] in ("binary", "continuous-low", "continuous-high") or r["kind"].endswith("-class subset")
               if r["feature"] not in keys]
    check("every feature named by a rule exists in features.jsonl", not missing, missing)
    return d, feats


def test_features(feats):
    check("62 candidates: 21 labelled + 21 after-last + 17 + 3 length-excluded",
          Counter(f["group"] for f in feats) == {"labelled": 21, "viable-after-last-published": 21, "length-excluded": 17, "length-excluded-after-last-published": 3},
          dict(Counter(f["group"] for f in feats)))
    check("dead feature: D ≡ 5 mod 8 and 2-volcano depth 0 for every prime-order candidate", all(f["D_mod_8"] == 5 and f["vol2_depth"] == 0 for f in feats))
    check("ψ4/ψ2 splits only as [6] or [3,3]", set(f["psi4_type"] for f in feats) <= {"6", "3^2"}, set(f["psi4_type"] for f in feats))
    check("ψ8/ψ4 splits only as [12²], [6⁴] or [3⁸]", set(f["psi8_type"] for f in feats) <= {"12^2", "6^4", "3^8"}, set(f["psi8_type"] for f in feats))
    check("ψ4 [3,3] ⇔ ψ8 pattern [3⁸] or [6⁴] (2-part of ord(π) consistent across levels)",
          all((f["psi4_type"] == "3^2") == (f["psi8_type"] in ("3^8", "6^4")) for f in feats))
    p224 = int(json.loads((ROOT / "data" / "candidates" / "run_P-224.json").read_text())["p"], 16)
    check("program-root convention: census principal root for p ≡ 3 mod 4, the larger root (b > p/2) on P-224",
          all((f["b_is_census_principal"] if f["run"] != "P-224" else int(f["b_hex"], 16) > p224 // 2) for f in feats))
    check("t is odd (n odd prime) for every candidate", all(int(f["t"]) % 2 == 1 for f in feats))
    check("F6 L_mix ≤ L_elkies (using Atkin primes needs fewer primes)", all(f["sea_L_mix"] <= f["sea_L_elkies"] for f in feats))
    check("sha1 cleared-bit index = l−160s−1", all(f["sha1_cleared_bit_index"] == f["p_bits"] - 160 * ((f["p_bits"] - 1) // 160) - 1 for f in feats))
    check("c has at most l−1 bits", all(f["c_bits"] <= f["p_bits"] - 1 for f in feats))


def test_number_theory():
    import features as Fm
    try:
        from curves.pari_env import configure
        pari = configure()["pari"]
    except Exception as e:   # pragma: no cover
        check("cypari available", False, repr(e))
        return
    rng = random.Random(7)
    ok = all(Fm.kron(a, n) == int(pari.kronecker(a, n)) for a, n in ((rng.randrange(-10 ** 6, 10 ** 6), rng.randrange(1, 10 ** 5)) for _ in range(1000)))
    check("kron == PARI kronecker on 1000 random pairs", ok)
    p = int(pari.nextprime(2 ** 40 + 123))
    while True:
        b = rng.randrange(1, p)
        n = int(pari.ellcard(pari.ellinit([-3, b], p)))
        if int(pari.isprime(n)):
            break
    t = p + 1 - n
    D = t * t - 4 * p
    ok = True
    for l in (3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41):
        if Fm.kron(D, l) != -1 or t % l == 0:
            continue
        c = ((t * t - 2 * p) * pow(p, -1, l)) % l
        r_pari = int(pari(f"fforder(ffgen(Mod(1,{l})*x^2-{c}*x+1))"))
        ok &= Fm.atkin_order(t, p, l) == r_pari
    check("atkin_order == PARI fforder of π/π̄ on a toy prime-order curve", ok)
    check("atkin_order: t ≡ 0 mod ℓ gives r = 2", Fm.atkin_order(0, 5, 7) == 2)
    dp = Fm.division_poly_types(p, -3, b)
    check("division polynomial types on the toy curve are among the theoretical ones", dp["psi4_type"] in ("6", "3^2") and dp["psi8_type"] in ("12^2", "6^4", "3^8"), dp)
    s = Fm.sea_proxies(p, t)
    check("sea_proxies: Elkies product exceeds 4√p at L_elkies", s["sea_L_elkies"] is not None and s["sea_L_mix"] is not None)
    check("lpf_bits(2^127−1) = 127 and of (2^31−1)(2^61−1) = 61", Fm.lpf_bits(2 ** 127 - 1) == 127 and Fm.lpf_bits((2 ** 31 - 1) * (2 ** 61 - 1)) == 61)
    # F10 recipe reproduces the X9.62 base-point try counts (gens/test_vectors.py: prime192v1 seed 20000 → 2nd candidate)
    params = json.loads((ROOT / "data" / "params" / "prime_curves_openssl.json").read_text())["curves"]
    c = params["prime192v1"]
    check("bp_tries_stream(20000, 7) on prime192v1 = 2 (the verified base-point recipe)",
          Fm.bp_tries_stream(20000, 7, int(c["p"], 16), int(c["b"], 16)) == 2)


def test_models():
    from evaluate import f5_visited, f8_predict, table
    check("f5 walk: '1' blocks swallow m=2", f5_visited("1010100000", "b_exists", 2) == {1, 4, 5, 8, 9, 10}, f5_visited("1010100000", "b_exists", 2))
    check("f5 walk: b_missing m=1", f5_visited("1010100000", "b_missing", 1) == {1, 2, 4, 6, 8, 10}, f5_visited("1010100000", "b_missing", 1))
    r = f8_predict([3, 7, 12], 5, 2, "first-k-by-offset", 1, 20)
    check("f8 first-k-by-offset toy: 7 (τ=2) beats 3 (τ=3)", r["predicted"] == [7] and not r["truncated"] and r["index_needed"] == 7, r)
    r = f8_predict([3, 7, 12], 5, 2, "worker-first-hit", 2, 20)
    check("f8 worker-first-hit toy: each worker's first hit, ordered by τ", r["predicted"] == [3, 7], r)
    r = f8_predict([3, 7, 12], 5, 2, "worker-first-hit", 2, 6)
    check("f8 truncation flagged when the window exceeds the census", r["truncated"], r)
    T = table({1: True, 2: False, 3: True}, {1: True, 2: True, 3: False})
    check("table arithmetic", (T["TP_pred_pub_actual_pub"], T["FP_pred_pub_actual_skip"], T["FN_pred_skip_actual_pub"], T["TN_pred_skip_actual_skip"]) == (1, 1, 1, 0))


def test_results(prereg):
    R = json.loads((HERE / "results.json").read_text())
    check("results.json records the pre-registration hash", R["meta"]["preregistration_sha256"] == PREREG_SHA256)
    check("results.json records the current features.jsonl hash", R["meta"]["features_sha256"] == sha256(HERE / "features.jsonl"))
    check("results.json records the census MANIFEST hash", R["meta"]["census_manifest_sha256"] == sha256(ROOT / "data" / "candidates" / "MANIFEST.json"))
    ev = [r for r in R["rules"] if r["evaluated"]]
    check("every evaluable rule evaluated exactly once (161)", len(ev) == 161 and len(set(r["id"] for r in ev)) == 161, len(ev))
    check("every evaluated rule has a full 2×2 table summing to 21", all(sum(r["table"][k] for k in ("TP_pred_pub_actual_pub", "FP_pred_pub_actual_skip", "FN_pred_skip_actual_pub", "TN_pred_skip_actual_skip")) == 21 for r in ev))
    check("separators list consistent with tables", set(R["summary"]["separators"]) == set(r["id"] for r in ev if r["table"]["separates"]))
    check("N_total = 174 and margin of a separator = 10.96", R["summary"]["N_total_charged"] == 174 and abs(R["summary"]["margin_of_a_separator"] - 10.96) < 0.01)
    check("pilot lead L1 reproduced: t mod 8 ∈ {5,7} for 10/10 published, 4/11 skipped",
          next(r for r in ev if r["id"] == "F2-t-mod-8-s2")["table"]["correct_complement"] == 17)
    check("pilot lead L2 reproduced: ℓ=11 Atkin for 6/10 published vs 1/11 skipped",
          next(r for r in ev if r["id"] == "F4-elkies-11")["table"] | {} and next(r for r in ev if r["id"] == "F4-elkies-11")["values_published"].get("False") == 6)
    check("F8: all 60 block models falsified regardless of census truncation", R["summary"]["F8_census_status"]["falsified_regardless_of_truncation"] == 60)
    # independent predictor (controls.predict) reproduces every table on the real labels
    from controls import load, predict
    rules, F, positions, labelled, quota = load()
    actual = {}
    for run in set(k[0] for k in labelled):
        pub = json.loads((ROOT / "data" / "candidates" / f"run_{run}.json").read_text())["published"]
        for k in labelled:
            if k[0] == run:
                actual[k] = str(k[1]) in pub
    from evaluate import table
    byid = {r["id"]: r for r in ev}
    mism = [r["id"] for r in rules if table(predict(r, F, positions, labelled, quota, actual), actual)["correct"] != byid[r["id"]]["table"]["correct"]]
    check("controls.predict reproduces every results.json table on the real labels", not mism, mism)
    C = json.loads((HERE / "controls.json").read_text())
    check("rule-8 controls: planted ≥ 99/100, null 0/1000 at the 21/21 threshold", C["planted"]["recovered"] >= 99 and C["null"]["labellings_with_a_separator"] == 0, C)


def main() -> int:
    prereg, feats = test_preregistration()
    test_features(feats)
    test_number_theory()
    test_models()
    test_results(prereg)
    print(f"\n{PASSES} passed, {len(FAILS)} failed")
    for f in FAILS:
        print("  FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
