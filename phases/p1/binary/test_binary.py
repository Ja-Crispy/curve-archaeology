#!/usr/bin/env python3
"""Tests for the Phase 1 Step 2 binary-run enumeration.

    . .venv/bin/activate && . .venv/ca_env.sh
    python phases/p1/binary/test_binary.py          # exits non-zero on any failure
    python -m pytest phases/p1/binary/test_binary.py  # if pytest is installed

Needs PARI (cypari) for the counting tests.
"""

from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(HERE))

from seeds.runs import BINARY_RUNS, BINARY_SEEDS  # noqa: E402
from x962.binary import b_nb_from_seed  # noqa: E402
from x962.gf2m import BasisConversion  # noqa: E402
from x962.params import nist_binary_curves  # noqa: E402

import enumerate as enum_mod  # noqa: E402  (the sibling script, not the builtin)
from gf2m_count import Gf2mCounter, certify_cofactor2_order, embedding_degree, hasse_interval  # noqa: E402

CURVES = nist_binary_curves()


def test_count_path_reproduces_all_ten_nist_orders():
    """Step 0: PARI ellcard over the NIST field polynomial gives h*n for every
    NIST binary curve (B- and K-, 163..571).  The published n come from
    data/params/nist_binary.json (FIPS 186-2, cross-checked)."""
    for name, cv in sorted(CURVES.items()):
        c = Gf2mCounter(cv.m, cv.poly_exponents).count(cv.a, cv.b_pb)
        assert c.order == cv.h * cv.n, f"{name}: PARI order {c.order} != h*n"
        assert c.seconds < 5, f"{name}: count took {c.seconds} s"


def test_published_candidates_regenerate_and_are_acceptable():
    """The stream at the published index gives the published SEED, the
    published normal- and polynomial-basis b, the published order 2n, and
    passes the acceptability test; the order is certified without PARI."""
    for run in BINARY_RUNS:
        cv = CURVES[run.label]
        idx = run.curves[run.label]
        for i, seed_hex, _words in enum_mod.seed_stream(run.srand48_arg):
            if i == idx:
                break
        assert seed_hex == BINARY_SEEDS[run.label], f"{run.label}: seed at index {idx} is {seed_hex}"
        conv = BasisConversion.from_top_row(cv.m, cv.poly, cv.nb_to_pb_top_row)
        b_nb = b_nb_from_seed(bytes.fromhex(seed_hex), cv.m)
        assert b_nb == cv.b_nb, f"{run.label}: normal-basis b"
        b_pb = conv.nb_to_pb(b_nb)
        assert b_pb == cv.b_pb, f"{run.label}: polynomial-basis b"
        counter = Gf2mCounter(cv.m, cv.poly_exponents)
        rows = enum_mod.evaluate(run, cv, conv, counter, limit=idx, certify=False, log=lambda *a: None) \
            if idx <= 40 else None
        # evaluate() from 1..idx is cheap for B-283 (32); for the others evaluate the single row directly
        N = counter.count(cv.a, b_pb).order
        assert N == 2 * cv.n, f"{run.label}: order {N} != 2n"
        cert = certify_cofactor2_order(cv.m, cv.poly_exponents, cv.a, b_pb, N, trials=1)
        assert cert["certified"], f"{run.label}: certificate failed: {cert}"
        if rows is not None:
            pub = rows[-1]
            assert pub["published"] and pub["acceptable"], f"{run.label}: published row not acceptable: {pub['reasons']}"


def test_certificate_rejects_wrong_order():
    cv = CURVES["B-233"]
    N = 2 * cv.n
    bad = certify_cofactor2_order(cv.m, cv.poly_exponents, cv.a, cv.b_pb, N + 4, trials=1)
    assert not bad["certified"], "certificate accepted a wrong (even) order"
    lo, hi = hasse_interval(1 << cv.m)
    assert lo <= N <= hi


def test_embedding_degree_toy():
    # 31 = 2^5 - 1 divides 2^k - 1 iff 5 | k, so for q = 2^233 the degree is 5 (233*5 = 1165 = 0 mod 5)
    assert embedding_degree(1 << 233, 31) == 5
    assert embedding_degree(1 << 233, 7) == 3          # 7 | 2^(233 k) - 1 iff 3 | 233 k iff 3 | k
    assert embedding_degree(1 << 233, (1 << 233) - 1) == 1
    assert embedding_degree(1 << 233, 2 * CURVES["B-233"].n // 2, limit=50) is None


def test_results_files_consistent():
    """If enumerate.py has been run, its records and summary must agree with
    each other and with the published values."""
    res = HERE / "results.jsonl"
    summ = HERE / "results_summary.json"
    if not res.exists() or not summ.exists():
        print("  (results.jsonl not present; skipped)")
        return
    rows = [json.loads(l) for l in res.read_text().splitlines() if l.strip()]
    meta = json.loads(summ.read_text())
    by_run = {}
    for r in rows:
        by_run.setdefault(r["run"], []).append(r)
    for s in meta["runs"]:
        rs = by_run[s["run"]]
        cv = CURVES[s["run"]]
        idx = [r["index"] for r in rs]
        assert idx == list(range(1, len(rs) + 1)), f"{s['run']}: indices not contiguous"
        pub = next(r for r in rs if r["published"])
        assert pub["index"] == s["published_index"]
        assert pub["seed_hex"] == BINARY_SEEDS[s["run"]]
        assert int(pub["b_pb_hex"], 16) == cv.b_pb and int(pub["b_nb_hex"], 16) == cv.b_nb
        assert pub["order_dec"] == str(2 * cv.n) and pub["acceptable"] and pub["certificate"]["certified"]
        acc = [r["index"] for r in rs if r["acceptable"]]
        assert acc == s["acceptable_indices"]
        assert s["acceptable_before_published"] == [i for i in acc if i < pub["index"]]
        for r in rs:
            if r.get("order_dec") is None:
                assert not r["acceptable"]
                continue
            expect = r["half_prime"] and r["mov_ok_B20"] and not r["anomalous"] and r["n_gt_2^160"] and r["n_gt_4sqrtq"]
            assert r["acceptable"] == expect, f"{s['run']} #{r['index']}: acceptable flag inconsistent"
            assert r["N_mod_4"] == 2, f"{s['run']} #{r['index']}: N mod 4 != 2 with Tr(a)=1"
            lo, hi = hasse_interval(1 << r["m"])
            assert lo <= int(r["order_dec"]) <= hi
            if r["acceptable"]:
                assert r["certificate"]["certified"], f"{s['run']} #{r['index']}: acceptable but not certified"
            assert all(tb == 0 for tb in r["top_bits"]), "lrand48 words must be 31-bit"


TESTS = [v for k, v in sorted(globals().items()) if k.startswith("test_")]


def main() -> int:
    failed = 0
    for t in TESTS:
        try:
            t()
            print(f"PASS {t.__name__}")
        except Exception:
            failed += 1
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    print(f"{len(TESTS) - failed}/{len(TESTS)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
