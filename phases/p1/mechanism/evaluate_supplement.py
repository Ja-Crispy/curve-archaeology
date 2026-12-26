#!/usr/bin/env python3
"""Evaluate preregistration_supplement.yaml (M3e LiDIA-ECO abort model, exploratory; M2c 25/25 null
control completion) exactly once. Writes results_supplement.json. ≈ 1 min, no PARI.

    . .venv/bin/activate && . .venv/ca_env.sh
    python3 phases/p1/mechanism/evaluate_supplement.py
"""

from __future__ import annotations

import json
import math
import random
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent.parent))

import yaml  # noqa: E402

from evaluate import (RUN_ORDER, atkin_candidate_count, contingency, kronecker_small, label_vector,  # noqa: E402
                      load_binary_runs, load_prime_runs, rand48_binary_vector, rand48_prime_vector,
                      sha256_file, small_primes, true_label_bits)

PREREG = HERE / "preregistration.yaml"
SUPP = HERE / "preregistration_supplement.yaml"
OUT = HERE / "results_supplement.json"


def lidia_eco_succeeds(t: int, q: int, L_avail: int, k2: int, cap: int) -> dict:
    """LiDIA eco_prime::compute_group_order stopping rule (trace_list::append / number_of_combinations).

    State: (M3, Atkin list). After each prime: M = M3; num = 1; for each Atkin modulus in order:
    M *= ell; num *= candidates(ell); stop when M >= 4 sqrt(q). Success iff M >= 4 sqrt(q) and num < cap."""
    four_sqrt_q = 4 * math.isqrt(q) + 4
    D = t * t - 4 * q
    M3 = 1 << k2
    atkin = []           # (ell, candidate count)
    for ell in small_primes(L_avail):
        if ell == 2:
            continue
        if kronecker_small(D, ell) >= 0:
            M3 *= ell
        else:
            atkin.append((ell, atkin_candidate_count(t, q, ell)))
        M, num = M3, 1
        for (a_ell, cnt) in atkin:
            if M >= four_sqrt_q:
                break
            M *= a_ell
            num *= cnt
        if M >= four_sqrt_q and num < cap:
            return {"ok": True, "last_ell": ell, "log2_num": round(math.log2(num), 2) if num > 1 else 0.0}
    return {"ok": False, "last_ell": None, "log2_num": None}


def main() -> int:
    t0 = time.time()
    supp = yaml.safe_load(SUPP.read_text())
    res = {"preregistration_supplement_sha256": sha256_file(SUPP), "preregistration_sha256": sha256_file(PREREG),
           "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "mechanisms": {}}
    prereg = yaml.safe_load(PREREG.read_text())
    runs = load_prime_runs(prereg)
    bruns = load_binary_runs(prereg)
    labelled = [(run, k) for run in RUN_ORDER for k, c in enumerate(runs[run]["cands"]) if c["label"] != "length-excluded"]
    lab_index = {pos: i for i, pos in enumerate(labelled)}
    truth = true_label_bits(runs, labelled)
    rng = random.Random(20261225)
    null_patterns = [sum(1 << i for i in rng.sample(range(21), 10)) for _ in range(1000)]

    # ---------------------------------------------------------------- M3e
    m3e = {"hypotheses": [], "per_candidate": {}}
    params = supp["mechanisms"][0]["parameters"]
    vecs = []
    for L_avail in params["L_avail"]:
        for k2 in params["k_two_power"]:
            for cap in params["cap"]:
                pv = 0
                detail = {}
                for i, (run, k) in enumerate(labelled):
                    c = runs[run]["cands"][k]
                    r = lidia_eco_succeeds(c["t"], runs[run]["p"], L_avail, k2, cap)
                    detail[f"{run}:{c['index']}"] = r
                    if r["ok"]:
                        pv |= 1 << i
                bv = 0
                bdetail = {}
                for j, brun in enumerate(["B-233", "B-283", "B-409", "B-571"]):
                    r = lidia_eco_succeeds(bruns[brun]["t"], 1 << bruns[brun]["m"], L_avail, k2, cap)
                    bdetail[brun] = r
                    if r["ok"]:
                        bv |= 1 << j
                ct = contingency(pv, truth)
                m3e["hypotheses"].append({"L_avail": L_avail, "k_two_power": k2, "cap": cap, "prime_vector": f"{pv:021b}",
                                          "contingency": ct, "binary_vector": f"{bv:04b}"})
                vecs.append(pv)
                if L_avail == 293 and k2 == 1:
                    m3e["per_candidate"] = {"prime": detail, "binary": bdetail}
    m3e["hits_21"] = sum(1 for v in vecs if v == truth)
    m3e["best_agreement"] = max(h["contingency"]["agree"] for h in m3e["hypotheses"])
    m3e["all_kept_count"] = sum(1 for v in vecs if v == (1 << 21) - 1)
    vc = Counter(vecs)
    m3e["controls"] = {"null_trials": 1000, "null_hits_21": sum(vc.get(p, 0) for p in null_patterns)}
    m3e["verdict"] = ("no parameter choice reproduces the labels" if m3e["hits_21"] == 0 else "HIT — see table") + \
        f"; {m3e['all_kept_count']}/{len(vecs)} parameter choices keep all 21 (the rule never fails a candidate)"
    res["mechanisms"]["M3e-lidia-eco-abort"] = m3e
    print(f"M3e: {len(vecs)} hypotheses, hits {m3e['hits_21']}, best {m3e['best_agreement']}/21, all-kept {m3e['all_kept_count']}")

    # ---------------------------------------------------------------- M2c null completion at 25/25
    draw_viable, _ = label_vector(runs, "viable")
    draw_all, _ = label_vector(runs, "allprime")
    scopes = {"viable": draw_viable, "allprime": draw_all}
    hyps = {}
    for base in ("clock", "halved"):
        for delta in range(-300, 301):
            def sf(run, base=base, delta=delta):
                if run in runs:
                    arg = runs[run]["srand48_arg"]
                    return (arg if base == "clock" else arg // 2) + delta
                arg = bruns[run]["srand48_arg"]
                return (2 * arg if base == "clock" else arg) + delta
            for slicing in ("bytes", "words"):
                for scope, dpos in scopes.items():
                    hyps[(base, delta, slicing, scope)] = (sf, rand48_prime_vector(runs, sf, slicing, lab_index, dpos))
    vc = Counter(v for _, v in hyps.values())
    n21 = sum(vc.get(p, 0) for p in null_patterns)
    n25 = 0
    for pat in null_patterns:
        if vc.get(pat, 0) == 0:
            continue
        for (base, delta, slicing, scope), (sf, v) in hyps.items():
            if v == pat and rand48_binary_vector(bruns, sf, slicing) == 0b1111:
                n25 += 1
    res["mechanisms"]["M2c-null-control-completion"] = {"null_trials": 1000, "null_hits_21": n21, "null_hits_25": n25,
                                                        "expected_null_hits_25": round(1000 * len(hyps) / 2 ** 25, 2),
                                                        "hypotheses": len(hyps)}
    print(f"M2c null: 21/21 hits {n21}, 25/25 hits {n25} over 1000 patterns × {len(hyps)} hypotheses")

    res["wall_s"] = round(time.time() - t0, 1)
    OUT.write_text(json.dumps(res, indent=1) + "\n")
    print(f"wrote {OUT} in {res['wall_s']} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
