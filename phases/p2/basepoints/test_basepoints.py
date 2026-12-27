#!/usr/bin/env python3
"""Tests for phases/p2/basepoints (builder `ysign`). Run:  python phases/p2/basepoints/test_basepoints.py
Exits non-zero on any failure."""

from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common as C  # noqa: E402
import evaluate as E  # noqa: E402

FAIL = 0


def check(name, cond, detail=""):
    global FAIL
    print(("ok   " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))
    if not cond:
        FAIL += 1


def main():
    rng = random.Random(1)
    # 1. pre-registration hash pinned in evaluate.py and results.json
    h = hashlib.sha256((HERE / "preregistration.yaml").read_bytes()).hexdigest()
    check("preregistration.yaml hash == evaluate.PREREG_SHA256", h == E.PREREG_SHA256, h)
    if (HERE / "results.json").exists():
        r = json.load(open(HERE / "results.json"))
        check("results.json carries the same hash", r.get("preregistration_sha256") == E.PREREG_SHA256)
    # 2. parameters load with both sources agreeing (asserts inside)
    curves = C.load_curves()
    check("10 curves loaded, two sources each", len(curves) == 10 and all(len(c.sources) == 2 for c in curves.values()))
    # 3. Lucas chain == recursion (D.1.3)
    ok = True
    for p in (1009, 10007, 65537):
        for _ in range(100):
            P, Q, k = rng.randrange(1, p), rng.randrange(1, p), rng.randrange(1, 80)
            ok &= C.lucas_uv(P, Q, k, p) == C.lucas_recursive(P, Q, k, p)
    check("D.1.3 Lucas chain agrees with the recursion (300 cases)", ok)
    # 4. square roots: zsqrtmod port squares back on every curve; canonical root for p = 3 mod 4
    ok = True
    for c in curves.values():
        for _ in range(20):
            x = rng.randrange(0, c.p)
            al = c.rhs(x)
            s = C.zsqrtmod(al, c.p)
            if C.legendre(al, c.p) == 1:
                ok &= (s * s - al) % c.p == 0
                if c.p % 4 == 3:
                    ok &= s == pow(al, (c.p + 1) // 4, c.p)
            else:
                ok &= s == 0
    check("zsqrtmod port: root squares back / 0 for non-residues (200 cases)", ok)
    # Algorithm 3 with fixed P returns a root
    ok = True
    for c in curves.values():
        for _ in range(5):
            x = rng.randrange(0, c.p)
            al = c.rhs(x)
            if C.legendre(al, c.p) == 1:
                y, P = C.alg3_fixed_P(al, c.p)
                ok &= y is not None and (y * y - al) % c.p == 0
    check("D.1.4 Algorithm 3 (fixed P) returns a square root", ok)
    # 5. known-field analysis is exact: sample k, every known field takes one of the allowed values
    ok = True
    for nn in C.NIST4:
        c = curves[nn]
        for nb in (26, 30, 62):
            for L in (C.limbs_of(c.p, nb), C.limbs_of(c.p, nb) + 1):
                K = C.k_max(c.p, nb, L)
                fields = C.known_fields(c.p, nb, L)
                for f in fields:
                    allowed = C.allowed_values(c.gx, c.p, nb, L, f)
                    ok &= len(allowed) <= 2
                    for k in [0, K - 1] + [rng.randrange(0, K) for _ in range(30)]:
                        x_raw = c.gx + k * c.p
                        if x_raw >= (1 << (nb * L)):
                            continue
                        v = (x_raw >> (nb * f.limb + f.u)) & ((1 << f.width) - 1)
                        ok &= v in allowed
    check("known bit-fields of x_raw = Gx + k p are exact over sampled k (incl. k = 0, K-1)", ok)
    # 6. the six X9.62 points replay at 7 + c L (gens/test_vectors.py positions)
    ok = True
    for name, seed in C.X962_SEEDS.items():
        tr = C.x962_point_trace(curves[name], seed)
        ok &= tr["x"] == curves[name].gx and tr["j_x"] == 7 + (tr["c"] + 1) * tr["L"]
    check("six X9.62 points replay: x at draws 8+cL..7+(c+1)L after 7 discards", ok)
    # 7. scanner recovers planted targets at every NBITS / layout (small planted set, both sub-models)
    planted = []
    for i in range(24):
        nn = list(C.NIST4)[i % 4]
        c = curves[nn]
        seed = rng.randrange(1, 1 << 20)
        nb = rng.choice(E.NBITS_SET)
        D = rng.choice(E.DISCARD_SET)
        sub = rng.choice(("det", "alg3")) if nn == "P-224" else "det"
        r = C.run_process(c, seed, nb, D, sub)
        planted.append({"id": f"t{i}", "curve": nn, "x": hex(r["x"]), "seed": seed, "nbits": nb, "discards": D,
                        "submodel": sub, "x_pos": r["x_pos"]})
    sc = E.Scanner(curves, planted, x962_nbits26=False)
    found = 0
    for t in planted:
        st = E.exact_limb_states(t["seed"], E.N_DRAWS)
        hits, _ = sc.scan(t["seed"], st)
        hs = [h for h in hits if h["target"] == t["id"] and h["nbits"] == t["nbits"] and h["pos"] == t["x_pos"]
              and h["top_first"]]
        cl = E.classify_hit(hs[0], curves, {t["id"]: t}) if hs else None
        good = bool(cl) and cl["structured"] and any(
            rd["discards"] == t["discards"] and rd["submodel"] == t["submodel"] for rd in cl["readings"])
        found += good
        if not good:
            print("   planted miss:", t, "hits:", [h for h in hits if h["target"] == t["id"]], "class:", cl)
    check("scanner + H-B1 classifier recover 24 planted targets (all NBITS, both P-224 sub-models)", found == 24, str(found))
    # direct-layout (P-256, NBITS 62, L = 6) specifically, both orders
    c = curves["P-256"]
    seed = 777
    st = E.exact_limb_states(seed, 64)
    limbs = [s & ((1 << 62) - 1) for s in st]
    x_t = C.window_value(limbs[10:16], 62, True) % c.p
    x_b = C.window_value(limbs[20:26], 62, False) % c.p
    sc2 = E.Scanner(curves, [{"id": "dt", "curve": "P-256", "x": hex(x_t)}, {"id": "db", "curve": "P-256", "x": hex(x_b)}],
                    x962_nbits26=False)
    hits, _ = sc2.scan(seed, st)
    check("direct layout P-256/62/6 finds a planted top-first and a bottom-first window",
          any(h["target"] == "dt" and h["pos"] == 10 and h["top_first"] for h in hits)
          and any(h["target"] == "db" and h["pos"] == 20 and not h["top_first"] for h in hits))
    # 8. no false hits on random targets over a few hundred seeds (quick null)
    nulls = [{"id": f"n{i}", "curve": list(C.NIST4)[i % 4], "x": hex(rng.randrange(0, curves[list(C.NIST4)[i % 4]].p))}
             for i in range(200)]
    sc3 = E.Scanner(curves, nulls, x962_nbits26=False)
    nh = 0
    for seed in range(300, 500):
        hits, _ = sc3.scan(seed, E.exact_limb_states(seed, E.N_DRAWS))
        nh += len(hits)
    check("quick null: 200 random targets x 200 seeds -> 0 hits", nh == 0, str(nh))
    # 9. Task A rule predictions: 61 rules, every deterministic rule squares back
    preds, info = E.rule_predictions(curves["prime192v1"], 20000)
    al = curves["prime192v1"].rhs(curves["prime192v1"].gx)
    p = curves["prime192v1"].p
    check("61 rules per point", len(preds) == 61, str(len(preds)))
    check("every prediction is a square root of alpha (or None)",
          all(y is None or (y * y - al) % p == 0 for y in preds.values()))
    print(f"\n{'FAILED' if FAIL else 'PASSED'}: {FAIL} failures")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
