#!/usr/bin/env python3
"""Controls for the GF(2^m) counting path and the acceptability pipeline
(CLAUDE.md rule 8, applied to a census: the "negative" here is "no acceptable
candidate precedes the published one", so the pipeline must be shown to
(a) recognise every known-acceptable curve and (b) never mislabel a random one).

    python phases/p1/binary/controls.py [--random 1000] [--python-subset 100] [--m 233]

(a) planted / known targets: PARI `ellcard` over the NIST field polynomial
    reproduces h*n for all ten NIST binary curves (B-163..B-571, K-163..K-571)
    pinned in data/params/nist_binary.json, and the four published B-curve
    candidates are classified acceptable and certified PARI-independently
    (enumerate.py does the latter; test_binary.py asserts both).
(b) random targets: for `--random` random b in GF(2^m) (a = 1) the count N must
    lie in the Hasse interval, be = 2 mod 4 (Tr(a) = 1 for odd m), satisfy
    N*P = O for a random point P computed by PARI's group law (a code path
    independent of the AGM counter), and -- on a `--python-subset` subset and on
    EVERY curve with N/2 prime -- satisfy N*P = O with the pure-Python
    x962.ec.BinaryEC arithmetic, which shares no code with PARI.  Any failure
    is a counting error and voids the census.  The observed rate of N/2 prime
    is reported next to the heuristic 2/ln(2^(m-1)) so a primality test that
    silently rejects everything would show.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from x962.ec import BinaryEC  # noqa: E402
from x962.params import nist_binary_curves  # noqa: E402

from gf2m_count import Gf2mCounter, certify_cofactor2_order, hasse_interval, is_probable_prime  # noqa: E402


def known_targets() -> dict:
    out = {}
    for name, cv in sorted(nist_binary_curves().items()):
        ctr = Gf2mCounter(cv.m, cv.poly_exponents)
        c = ctr.count(cv.a, cv.b_pb)
        out[name] = {"m": cv.m, "a": cv.a, "h": cv.h, "order_equals_h_times_n": c.order == cv.h * cv.n,
                     "seconds": round(c.seconds, 4)}
    return out


def random_targets(m: int, n_random: int, python_subset: int, seed: int = 0xB1A5) -> dict:
    cv = next(c for c in nist_binary_curves().values() if c.m == m)
    ctr = Gf2mCounter(m, cv.poly_exponents)
    rng = random.Random(seed)
    q = 1 << m
    lo, hi = hasse_interval(q)
    E_py = lambda b: BinaryEC(m, cv.poly, 1, b)
    stats = {"m": m, "a": 1, "n_random": n_random, "hasse_ok": 0, "mod4_ok": 0, "pari_NP_ok": 0,
             "python_NP_checked": 0, "python_NP_ok": 0, "half_prime": 0, "half_prime_certified": 0,
             "failures": [], "count_seconds": 0.0}
    t0 = time.time()
    for i in range(n_random):
        b = rng.getrandbits(m) or 1
        c = ctr.count(1, b)
        N = c.order
        stats["count_seconds"] += c.seconds
        ok_h = lo <= N <= hi
        ok_4 = N % 4 == 2
        ok_p = ctr.pari_random_point_check(1, b, N, rng)
        stats["hasse_ok"] += ok_h
        stats["mod4_ok"] += ok_4
        stats["pari_NP_ok"] += ok_p
        ok_py = None
        hp = is_probable_prime(N // 2, 25)
        if i < python_subset or hp:
            E = E_py(b)
            while True:
                P = E.lift_x(rng.getrandbits(m))
                if P is not None and P[0] != 0:
                    break
            ok_py = E.mul(N, P) is None
            stats["python_NP_checked"] += 1
            stats["python_NP_ok"] += ok_py
        if hp:
            stats["half_prime"] += 1
            cert = certify_cofactor2_order(m, cv.poly_exponents, 1, b, N, trials=2, rng=rng)
            stats["half_prime_certified"] += bool(cert["certified"])
            if not cert["certified"]:
                stats["failures"].append({"i": i, "b_hex": "%x" % b, "what": "certificate", "cert": cert})
        if not (ok_h and ok_4 and ok_p and ok_py in (None, True)):
            stats["failures"].append({"i": i, "b_hex": "%x" % b, "N": str(N),
                                      "hasse": ok_h, "mod4": ok_4, "pari_NP": ok_p, "python_NP": ok_py})
    stats["wall_seconds"] = round(time.time() - t0, 1)
    stats["count_seconds"] = round(stats["count_seconds"], 2)
    stats["half_prime_rate"] = stats["half_prime"] / n_random
    # N/2 is always odd here (N = 2 mod 4), so the naive prime-number-theorem rate is 2/ln(2^(m-1));
    # the Galbraith-McKee bias lowers it somewhat.  Heuristic only: a sanity check on the primality test.
    stats["half_prime_rate_heuristic_2_over_ln_2^(m-1)"] = round(2 / math.log(2 ** (m - 1)), 5)
    stats["passed"] = (not stats["failures"] and stats["hasse_ok"] == n_random and stats["mod4_ok"] == n_random
                       and stats["pari_NP_ok"] == n_random and stats["python_NP_ok"] == stats["python_NP_checked"])
    return stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--random", type=int, default=1000)
    ap.add_argument("--python-subset", type=int, default=100)
    ap.add_argument("--m", type=int, default=233)
    ap.add_argument("--extra-m", default="571", help="comma list of extra field sizes for a smaller random control")
    ap.add_argument("--extra-random", type=int, default=100)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "controls.json"))
    args = ap.parse_args(argv)

    report = {"command": "python phases/p1/binary/controls.py " + " ".join(argv if argv is not None else sys.argv[1:])}
    report["known_targets"] = known_targets()
    report["known_targets_all_ok"] = all(v["order_equals_h_times_n"] for v in report["known_targets"].values())
    print("known targets (order == h*n):", {k: v["order_equals_h_times_n"] for k, v in report["known_targets"].items()})
    report["random"] = [random_targets(args.m, args.random, args.python_subset)]
    for ms in filter(None, args.extra_m.split(",")):
        report["random"].append(random_targets(int(ms), args.extra_random, min(args.python_subset, 20), seed=0xB1A6))
    for r in report["random"]:
        print(f"random m={r['m']}: {r['n_random']} curves; hasse {r['hasse_ok']}, mod4 {r['mod4_ok']}, "
              f"PARI N*P=O {r['pari_NP_ok']}, python N*P=O {r['python_NP_ok']}/{r['python_NP_checked']}, "
              f"N/2 prime {r['half_prime']} (rate {r['half_prime_rate']:.4f} vs heuristic "
              f"{r['half_prime_rate_heuristic_2_over_ln_2^(m-1)']}), certified {r['half_prime_certified']}; "
              f"passed={r['passed']}; wall {r['wall_seconds']} s")
    report["passed"] = report["known_targets_all_ok"] and all(r["passed"] for r in report["random"])
    Path(args.out).write_text(json.dumps(report, indent=1))
    print("CONTROLS", "PASSED" if report["passed"] else "FAILED", "->", args.out)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
