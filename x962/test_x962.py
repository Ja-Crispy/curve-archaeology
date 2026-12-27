#!/usr/bin/env python3
"""Regression tests for the X9.62 / FIPS 186-2 generation procedures.

    python3 -m x962.test_x962          # from the repository root (exit 1 on failure)
    python3 -m pytest x962/test_x962.py

Every expected value comes from data/params/*.json (parsed from pinned
primary documents and cross-checked); nothing is typed in here except the
SHA-0("abc") vector, which is labelled [MU] in research/x962.md.
Writes x962/results.json with the per-curve findings (root choice, variant
table, timings) for the Phase 0 gate report.
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

from . import binary, prime
from .basepoint import base_point, check_base_point
from .dsa_fips186 import generate_pq, sha0, sha1, verify_example
from .ec import BinaryEC, PrimeEC
from .gf2m import GNB, BasisConversion, is_irreducible, pb_mul
from .params import (all_ten_prime_seed_curves, crosscheck_ok, dsa_examples, dual_ec_points,
                     nist_binary_curves, x962_prime_curves)

RESULTS: dict = {}
PRIME_ORDER = ["prime192v1", "prime192v2", "prime192v3", "prime239v1", "prime239v2", "prime239v3",
               "prime256v1", "P-224", "P-384", "P-521"]


def test_crosscheck_passed():
    assert crosscheck_ok(), "data/params/crosscheck.json records a disagreement; rerun crosscheck.py"


def test_prime_seeds_regenerate_b():
    curves = all_ten_prime_seed_curves()
    out = {}
    for name in PRIME_ORDER:
        c = curves[name]
        r = prime.hash_seed(c.seed, c.bits)
        assert r == c.c, f"{name}: hash output differs from the published c/r"
        cands = prime.b_candidates(c.seed, c.p)
        assert cands is not None and c.b in cands, f"{name}: published b is not a root of r b^2 = -27"
        assert prime.verify_seed(c.seed, c.p, c.b)
        pr = prime.published_root(c.seed, c.p, c.b)
        out[name] = {"bits": c.bits, "p_mod_4": c.p % 4, **pr}
    # which root was published
    for name, r in out.items():
        if r["p_mod_4"] == 3:
            assert r["which"] == "principal", f"{name}: expected the principal root"
            assert r["b_is_qr"], f"{name}: principal root is a QR by construction"
        else:
            assert name == "P-224"
            assert r["nonresidue"] == 11
            assert r["which"] == "negative-of-tonelli-shanks(z=11)", r
    RESULTS["prime_root_choice"] = out


def test_prime_hash_length_variants():
    """Which reading of the hash-length rule reproduces the published b?"""
    curves = all_ten_prime_seed_curves()
    table = {}
    for name in PRIME_ORDER:
        c = curves[name]
        row = {}
        for v in prime.VARIANTS:
            row[v] = prime.verify_seed(c.seed, c.p, c.b, v)
        row["distinguishable"] = prime.variant_distinguishable(c.seed, c.bits)
        table[name] = row
        assert row["x962-1998"]
    RESULTS["prime_variants"] = table
    # the 1998 reading reproduces all ten; every alternative fails on at
    # least one curve that can tell them apart
    for v in prime.VARIANTS:
        if v == "x962-1998":
            continue
        assert any(not t[v] for t in table.values()), f"variant {v} is never refuted"


def test_prime_acceptance_criteria():
    curves = all_ten_prime_seed_curves()
    rng = random.Random(2026)
    out = {}
    for name in PRIME_ORDER:
        c = curves[name]
        acc = prime.accept_order(c.p, c.n * c.h, rng=rng)
        assert acc["accepted"] and acc["h"] == c.h and acc["n"] == c.n, (name, acc)
        out[name] = acc
    RESULTS["prime_acceptance"] = {k: {kk: (str(vv) if isinstance(vv, int) and vv > 1 << 32 else vv)
                                       for kk, vv in v.items()} for k, v in out.items()}


def test_prime_base_points():
    curves = all_ten_prime_seed_curves()
    for name in PRIME_ORDER:
        c = curves[name]
        E = PrimeEC(c.p, c.a, c.b)
        chk = check_base_point(E, (c.gx, c.gy), c.n, c.h)
        assert all(chk.values()), (name, chk)


def test_dual_ec_points():
    nist = all_ten_prime_seed_curves()
    for name, d in dual_ec_points().items():
        c = nist[name]
        E = PrimeEC(c.p, c.a, c.b)
        assert (d["px"], d["py"]) == (c.gx, c.gy)
        assert E.on_curve((d["qx"], d["qy"]))
        assert E.mul(c.n, (d["qx"], d["qy"])) is None, f"{name}: Q does not have order n"


def _conversions():
    out = {}
    for m, c in {bc.m: bc for bc in nist_binary_curves().values()}.items():
        out[m] = (c, BasisConversion.from_top_row(m, c.poly, c.nb_to_pb_top_row))
    return out


def test_field_polynomials_irreducible():
    for name, c in nist_binary_curves().items():
        assert is_irreducible(c.poly, c.m), name


def test_basis_conversion_matches_published_rows():
    for m, (c, conv) in _conversions().items():
        assert conv.second_to_last_row() == c.pb_to_nb_second_to_last_row, f"m={m}: App. 6.8 row != inverse of App. 6.9 matrix"
        assert conv.pb_to_nb(2) == c.pb_to_nb_second_to_last_row   # beta' is the NB string of t


def test_basis_conversion_on_published_points():
    convs = _conversions()
    for name, c in nist_binary_curves().items():
        conv = convs[c.m][1]
        assert conv.nb_to_pb(c.gx_nb) == c.gx_pb, f"{name}: Gx NB->PB"
        assert conv.nb_to_pb(c.gy_nb) == c.gy_pb, f"{name}: Gy NB->PB"
        assert conv.pb_to_nb(c.gx_pb) == c.gx_nb, f"{name}: Gx PB->NB"
        if c.b_nb is not None:
            assert conv.nb_to_pb(c.b_nb) == c.b_pb, f"{name}: b NB->PB"
            assert conv.pb_to_nb(c.b_pb) == c.b_nb, f"{name}: b PB->NB"
        else:   # Koblitz: b = 1 is the all-ones string in NB
            assert conv.pb_to_nb(1) == (1 << c.m) - 1, name


def test_gnb_multiplication_rule_is_homomorphism():
    """The printed top row generates a type-T Gaussian normal basis: the
    App. 6.2 multiplication rule, applied to NB coordinates, agrees with
    polynomial-basis multiplication under the App. 6.9 conversion."""
    rng = random.Random(163)
    t0 = time.time()
    for m, (c, conv) in _conversions().items():
        g = GNB.make(m, c.T)
        assert conv.nb_to_pb(g.one) == 1, f"m={m}: all-ones string is not 1"
        assert g.F[1] == 0
        for _ in range(2):
            a, b = rng.getrandbits(m), rng.getrandbits(m)
            prod_nb = g.mul(a, b)
            prod_pb = pb_mul(conv.nb_to_pb(a), conv.nb_to_pb(b), c.poly, m)
            assert conv.nb_to_pb(prod_nb) == prod_pb, f"m={m}, T={c.T}: GNB rule disagrees with PB product"
            assert conv.nb_to_pb(g.sqr(a)) == pb_mul(conv.nb_to_pb(a), conv.nb_to_pb(a), c.poly, m)
    RESULTS["gnb_homomorphism_seconds"] = round(time.time() - t0, 2)


def test_binary_seeds_regenerate_b():
    convs = _conversions()
    out = {}
    for name, c in nist_binary_curves().items():
        if not name.startswith("B"):
            continue
        conv = convs[c.m][1]
        b_nb = binary.b_nb_from_seed(c.seed, c.m)
        assert b_nb == c.b_nb, f"{name}: seed does not regenerate the published normal-basis b"
        assert binary.b_pb_from_seed(c.seed, c.m, conv) == c.b_pb, f"{name}: converted b != published polynomial b"
        row = {v: binary.b_nb_from_seed(c.seed, c.m, v) == c.b_nb for v in binary.VARIANTS}
        row["pb_direct"] = binary.b_nb_from_seed(c.seed, c.m) == c.b_pb   # reading the hash as PB fails
        out[name] = row
    assert set(out) == {"B-163", "B-233", "B-283", "B-409", "B-571"}
    assert all(not r["pb_direct"] for r in out.values())
    RESULTS["binary_variants"] = out


def test_binary_base_points():
    t0 = time.time()
    for name, c in nist_binary_curves().items():
        E = BinaryEC(c.m, c.poly, c.a, c.b_pb)
        G = (c.gx_pb, c.gy_pb)
        assert E.on_curve(G), name
        assert E.mul(c.n, G) is None, f"{name}: n G != O"
    RESULTS["binary_base_point_seconds"] = round(time.time() - t0, 2)


def test_basepoint_procedure_reference():
    """A.3.1/D.3.1 with a known PRNG produces a point of order n; and the
    published P-192 G is reproduced when D.3.1 is fed x(G) itself."""
    c = all_ten_prime_seed_curves()["P-192"]
    E = PrimeEC(c.p, c.a, c.b)
    rng = random.Random(1997)
    res = base_point(E, c.n, c.h, (rng.getrandbits(192) for _ in iter(int, 1)))
    assert res["status"] == "ok" and E.mul(c.n, res["G"]) is None
    res = base_point(E, c.n, c.h, iter([c.gx]))
    assert res["G"] in ((c.gx, c.gy), (c.gx, c.p - c.gy)) and res["x_consumed"] == 1
    # binary case too
    cb = nist_binary_curves()["B-163"]
    Eb = BinaryEC(cb.m, cb.poly, cb.a, cb.b_pb)
    res = base_point(Eb, cb.n, cb.h, (rng.getrandbits(163) for _ in iter(int, 1)))
    assert res["status"] == "ok" and Eb.mul(cb.n, res["G"]) is None


def test_sha0_vector():
    # [MU] SHA-0("abc") -- the one test vector not from a pinned document
    assert sha0(b"abc").hex() == "0164b8a914cd2a5e74c4f7ff082c4d97f1edf880"
    assert sha1(b"abc").hex() == "a9993e364706816aba3e25717850c26c9cd0d89d"   # also printed in FIPS 186-1 App. 5


def test_dsa_examples_regenerate():
    ex = dsa_examples()
    e98 = ex["fips186-1"]
    seed = bytes.fromhex(e98["seed"]["hex"][2:])
    v = verify_example(seed, 512, e98["counter"], int(e98["p"]["hex"], 16), int(e98["q"]["hex"], 16), sha1)
    assert v["q_matches"] and v["p_matches"], v
    gen = generate_pq(seed, 512, sha1)
    assert gen is not None and gen["counter"] == e98["counter"] == 105
    # FIPS 186 (1994): SHA-0, counter 38; the text is OCR so compare per digit
    e94 = ex["fips186-1994"]
    seed94 = bytes.fromhex(e94["seed"]["hex"][2:])
    assert int.from_bytes(seed, "big") - int.from_bytes(seed94, "big") == 0x16
    gen94 = generate_pq(seed94, 512, sha0)
    assert gen94 is not None and gen94["counter"] == e94["counter"] == 38, gen94
    assert gen94["q"] == int(e94["q"]["hex"], 16)
    # The 1994 scan's OCR reads the 16 words of p in two-column order: the
    # multiset of 8-digit words must agree with the regenerated p exactly.
    p_ocr = e94["p"]["hex"][2:]
    p_true = f"{gen94['p']:0128x}"
    w_ocr = [p_ocr[i:i + 8] for i in range(0, 128, 8)]
    w_true = [p_true[i:i + 8] for i in range(0, 128, 8)]
    assert sorted(w_ocr) == sorted(w_true), "OCR words of p differ from the SHA-0 regeneration"
    order = [w_true.index(w) for w in w_ocr]
    RESULTS["dsa"] = {"fips186-1": {"counter": 105, "regenerated": True},
                      "fips186-1994": {"counter": 38, "q_regenerated_sha0": True, "p_regenerated_sha0": True,
                                       "p_hex_regenerated": "0x" + p_true,
                                       "p_ocr_word_order": order, "p_ocr_in_order": order == sorted(order)}}


def test_x962_examples_have_prime_order_and_match_curve_names():
    for name, c in x962_prime_curves().items():
        E = PrimeEC(c.p, c.a, c.b)
        assert E.on_curve((c.gx, c.gy)) and E.mul(c.n, (c.gx, c.gy)) is None, name
        assert prime.miller_rabin(c.n, 20, random.Random(5))


def main() -> int:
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
    print(f"{len(tests) - failed}/{len(tests)} passed; results in x962/results.json")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
