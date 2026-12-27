#!/usr/bin/env python3
"""Tests and benchmark for curves/: published orders of the ten prime
curves (PARI SEA and the PARI-independent certificate), the early-abort
call on a planted small-factor curve, features on P-256, and the timing
table at 192/224/239/256/384/521 bits written to curves/timing.json.

    <venv>/bin/python -m curves.test_curves     # needs cypari + seadata (SCRATCH/READY)
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

from x962.params import all_ten_prime_seed_curves

from .count import certify_order, early_abort_order, full_order
from .features import features
from .pari_env import configure, info

RESULTS: dict = {}
ORDER = ["prime192v1", "prime192v2", "prime192v3", "prime239v1", "prime239v2", "prime239v3",
         "prime256v1", "P-224", "P-384", "P-521"]


def test_pari_configured():
    i = info()
    assert i["version"] >= (2, 15), i
    assert i["seadata"], "seadata package not found in PARI datadir (set CA_PARI_DATADIR)"
    RESULTS["pari"] = i


def test_published_orders_sea():
    curves = all_ten_prime_seed_curves()
    out = {}
    for name in ORDER:
        c = curves[name]
        r = early_abort_order(c.p, c.a, c.b)
        assert r.order == c.n, f"{name}: ellsea(E,1) = {r.order} != published n"
        out[name] = {"bits": c.bits, "ellsea_early_abort_full_seconds": round(r.seconds, 3)}
    RESULTS["published_orders"] = out


def test_published_orders_certificate():
    curves = all_ten_prime_seed_curves()
    for name in ORDER:
        c = curves[name]
        cert = certify_order(c.p, c.a, c.b, c.n, c.h)
        assert cert["certified"], (name, cert)


def test_early_abort_on_small_factor_curve():
    """A curve with a point of order 2 (x^3 - 3x + b has a root) must abort."""
    c = all_ten_prime_seed_curves()["prime192v1"]
    p = c.p
    x0 = 5
    b = (-(x0 ** 3) + 3 * x0) % p          # then (x0, 0) is a 2-torsion point
    r = early_abort_order(p, p - 3, b)
    assert r.aborted and r.order == 0, r
    full = full_order(p, p - 3, b)
    assert full.order % 2 == 0
    RESULTS["early_abort_planted"] = {"abort_seconds": round(r.seconds, 4), "full_seconds": round(full.seconds, 3)}


def test_features_p256():
    c = all_ten_prime_seed_curves()["P-256"]
    f = features(c.p, c.a, c.b, c.n)
    assert f["n_is_prime"] and f["length_rule_ok"] and f["embedding_degree"] is None
    assert f["prime_structure"]["p-1"]["factors"][0][0] == "2"
    assert set(f["elkies_atkin"]) == {"2", "3", "5", "7", "11", "13", "17", "19", "23"}
    assert all(v in (-1, 0, 1) for v in f["elkies_atkin"].values())
    RESULTS["features_P-256"] = {k: f[k] for k in ("trace", "embedding_degree", "elkies_atkin", "safe_prime")}
    RESULTS["features_P-256"]["p-1_largest_prime_bits"] = f["prime_structure"]["p-1"]["largest_prime_bits"]


def test_timing_table():
    """Full-count and early-abort cost at each size on random a=-3 curves
    (seeded, so the table is reproducible)."""
    curves = all_ten_prime_seed_curves()
    sizes = {"192": curves["prime192v1"].p, "224": curves["P-224"].p, "239": curves["prime239v1"].p,
             "256": curves["P-256"].p, "384": curves["P-384"].p, "521": curves["P-521"].p}
    rng = random.Random(20261224)
    table = {}
    for bits, p in sizes.items():
        # early abort: average over 8 random b (most abort within milliseconds)
        ea = []
        for _ in range(8):
            b = rng.randrange(1, p)
            ea.append(early_abort_order(p, p - 3, b).seconds)
        # full count: one random b
        b = rng.randrange(1, p)
        fc = full_order(p, p - 3, b)
        table[bits] = {"early_abort_avg_s": round(sum(ea) / len(ea), 4), "early_abort_max_s": round(max(ea), 4),
                       "full_count_s": round(fc.seconds, 3)}
        print(f"  {bits:>3} bits: early-abort avg {table[bits]['early_abort_avg_s']:.4f}s, full {fc.seconds:.2f}s")
    RESULTS["timing"] = table
    Path(__file__).with_name("timing.json").write_text(json.dumps(
        {"pari": info(), "timing": table, "published_order_counts": RESULTS.get("published_orders"),
         "note": "seconds of wall time, one process, shared 4-core box; random a=-3 curves with fixed seed 20261224"},
        indent=1) + "\n")


def main() -> int:
    configure()
    g = globals()
    tests = [g[k] for k in list(g) if k.startswith("test_")]
    failed = 0
    for t in tests:
        t0 = time.time()
        try:
            t()
            print(f"PASS {t.__name__} ({time.time() - t0:.1f}s)")
        except Exception as e:  # noqa: BLE001
            failed += 1
            print(f"FAIL {t.__name__}: {type(e).__name__}: {e}")
    Path(__file__).with_name("results.json").write_text(json.dumps(RESULTS, indent=1, default=str) + "\n")
    print(f"{len(tests) - failed}/{len(tests)} passed; results in curves/results.json")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
