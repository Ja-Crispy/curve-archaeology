#!/usr/bin/env python3
"""Tests for the mechanism track. `python3 phases/p1/mechanism/test_mechanism.py` exits 1 on failure.

Checks: the pre-registration hashes recorded in results.json / results_supplement.json match the files on
disk; the frozen labels load and equal the pre-registered lists; the FreeLIP MR port detects composites,
never rejects the ten published n, and consumes the draw counts read from lip.c; the LiDIA stopping rule
and the process-model predictor behave on hand-checkable cases; the binary point-existence test agrees
with the published base points (a point exists at x(G)).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent.parent))

import yaml  # noqa: E402

from evaluate import (FreeLIPMR, NBITS, binary_point_exists, load_binary_runs,  # noqa: E402
                      load_prime_runs, predict_published, prime_point_exists, sha256_file)
from evaluate_supplement import lidia_eco_succeeds  # noqa: E402
from gens.core.freelip import ZRandom  # noqa: E402

FAILS = []


def check(name: str, ok: bool, info: str = "") -> None:
    print(("ok   " if ok else "FAIL ") + name + (f"  [{info}]" if info and not ok else ""))
    if not ok:
        FAILS.append(name)


def main() -> int:
    prereg = yaml.safe_load((HERE / "preregistration.yaml").read_text())
    res = json.loads((HERE / "results.json").read_text())
    check("results.json records the on-disk preregistration.yaml hash",
          res["preregistration_sha256"] == sha256_file(HERE / "preregistration.yaml"))
    if (HERE / "results_supplement.json").exists():
        rs = json.loads((HERE / "results_supplement.json").read_text())
        check("results_supplement.json records the on-disk supplement hash",
              rs["preregistration_supplement_sha256"] == sha256_file(HERE / "preregistration_supplement.yaml"))
    runs = load_prime_runs(prereg)        # asserts the labels equal the pre-registered lists
    bruns = load_binary_runs(prereg)
    check("21 labelled prime candidates, 10 published", sum(1 for r in runs.values() for c in r["cands"] if c["label"] != "length-excluded") == 21
          and sum(1 for r in runs.values() for c in r["cands"] if c["label"] == "published") == 10)

    mr = FreeLIPMR(ZRandom(1, nbits=NBITS))
    pub_n = [c["n"] for r in runs.values() for c in r["cands"] if c["label"] == "published"]
    check("FreeLIP MR port: published n all probable prime with 7 draws each",
          all(mr.zprobprime(n, 7) == (True, 7) for n in pub_n))
    check("FreeLIP MR port: zprime(n, 8, firstbase=2) draws 7", all(mr.zprime(n, 8, 2)[1] == 7 for n in pub_n[:3]))
    comps = [pub_n[0] * pub_n[1], (1 << 255) - 19 + 2, 3215031751 * (1 << 100) + 1]
    check("FreeLIP MR port: composites detected", all(not mr.zprobprime(c, 7)[0] for c in comps))
    check("FreeLIP MR port: 561 (Carmichael) composite", not mr.zprobprime(561, 7)[0] and mr.zprobprime(1000000007, 7)[0])

    # D.3.1 point existence: x(G) of the published curves must lift
    from x962.params import all_ten_prime_seed_curves, nist_binary_curves
    pcs = all_ten_prime_seed_curves()
    check("prime point test: x(G) lifts on all ten published curves",
          all(prime_point_exists(cv.gx, cv.b, cv.p) for cv in pcs.values()))
    bcs = nist_binary_curves()
    check("binary point test: x(G) lifts on the five B-curves",
          all(binary_point_exists(cv.gx_pb, cv.b_pb, cv.a, cv.poly, cv.m) for cv in bcs.values() if cv.name.startswith("B-")))
    # a random x lifts about half the time
    import random
    rng = random.Random(7)
    cv = bcs["B-233"]
    hits = sum(binary_point_exists(rng.getrandbits(233), cv.b_pb, cv.a, cv.poly, cv.m) for _ in range(400))
    check("binary point test: ~1/2 of random x lift (B-233)", 150 <= hits <= 250, str(hits))

    # process models on hand-checkable inputs
    check("M4: K=1 by-index publishes the first Q acceptable", predict_published([36, 1562, 2185, 2320], 2, 1, 1, "interleaved", "continue", "by-index") == [36, 1562])
    check("M4: K=2, L=1000 contiguous, by-scan-time: 1842 (scan 842) beats 876 (scan 876)",
          predict_published([876, 1842], 1, 2, 1000, "contiguous", "stop", "by-scan-time") == [1842])
    check("M4: worker 'stop' reports one hit per worker", predict_published([10, 20, 30], 3, 1, 1, "interleaved", "stop", "by-index") == [10])

    # LiDIA rule: a toy field where the Elkies part alone reaches the bound
    from evaluate import small_primes
    check("small_primes", small_primes(30) == [2, 3, 5, 7, 11, 13, 17, 19, 23, 29])
    r = lidia_eco_succeeds(1, 1 << 61, 293, 1, 9000000)
    check("LiDIA rule: a 61-bit toy passes with primes <= 293", r["ok"])

    print(f"\n{len(FAILS)} failure(s)")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
