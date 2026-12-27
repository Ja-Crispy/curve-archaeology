"""test_p3.py -- Phase 3 regression tests (plain __main__, exits non-zero on failure).

  python phases/p3/test_p3.py            (inside the repo venv)

1. params_p3.json: every curve cross-checked (no DISAGREE), G on curve by the pure-Python reference, n*G = O.
2. ecfast (PARI) agrees with x962/ec.py: scalar multiples and sums on a prime, a PB binary (odd and even m) curve;
   lift_x agrees with the half-trace solver for odd m; is_valid_x agrees with lift_x.
3. ONB isomorphism: the computed minimal polynomial equals the X9.62-printed f; conversion is a ring homomorphism.
4. Constant digits: computed pi/e/sqrt2 start with the textbook leading digits (sanity only).
5. Scoring: lz/ascii/pi features fire on synthetic values; random values stay below the threshold.
6. Census positive controls: secp256k1 x(G/2) = 3b78ce56...9c63 (166 bits); sect163k1 x(G/2) = 23e21d60...6e97 (126 bits);
   secp112r2 has a 4-preimage with x = x(G of secp112r1).
7. Maple chain test recovers a planted chain and rejects 200 random values.
8. Pre-registration hash is the frozen one.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT); sys.path.insert(0, HERE)

fails = 0
checks = 0


def check(cond, msg):
    global fails, checks
    checks += 1
    if not cond:
        fails += 1
        print("FAIL:", msg)


def main():
    import census as C
    from constdigits import digits
    from scoring import score
    from x962.ec import BinaryEC, PrimeEC

    # 1. params
    d = json.load(open(os.path.join(HERE, "params_p3.json")))
    check(len(d["curves"]) >= 56, f"curve count {len(d['curves'])}")
    for name, c in d["curves"].items():
        xc = c["crosscheck"]
        check(not any(v.startswith("DISAGREE") for v in xc.values()), f"{name} crosscheck {xc}")
        check(c["order_check"] is True, f"{name} order check")
    curves = C.load_curves()
    for name in ("secp256k1", "sect163k1", "c2pnb176w1", "c2onb191v4", "secp521r1", "sect571r1"):
        cv = curves[name]
        check(cv.ref.on_curve(cv.G), f"{name} G on curve (reference)")

    # 2. ecfast vs reference
    rng = random.Random(7)
    for name in ("secp160k1", "sect163k1", "c2pnb176w1"):
        cv = curves[name]
        for _ in range(3):
            k = rng.randrange(1, 1 << 40)
            P = cv.fast.mul(k, cv.G)
            check(P == cv.ref.mul(k, cv.G), f"{name} ellmul {k}")
            Q = cv.fast.random_point(rng)
            check(cv.ref.on_curve(Q), f"{name} random point on curve")
            check(cv.fast.add(P, Q) == cv.ref.add(P, Q), f"{name} elladd")
        for _ in range(20):
            x = rng.getrandbits(cv.B)
            if cv.kind == "binary":
                x &= (1 << cv.m) - 1
            P = cv.fast.lift_x(x)
            check((P is not None) == cv.is_valid_x(x), f"{name} is_valid_x vs lift_x")
            if P is not None:
                check(cv.ref.on_curve(P), f"{name} lift_x on curve")
                if cv.kind == "binary" and cv.m % 2 == 1:
                    Q = cv.ref.lift_x(x)
                    check(P[1] in (Q[1], Q[1] ^ x), f"{name} lift_x vs half-trace")

    # 3. ONB
    import params as PM
    for m in (191, 239):
        f, conv, gnb = PM.onb_isomorphism(m)
        printed = next(int(c["f_hex_as_printed"], 16) for c in d["curves"].values() if c.get("m") == m and c.get("pb_nonstandard"))
        check(f == printed, f"ONB m={m} minimal polynomial == printed f")
        from x962.gf2m import pb_mul
        for _ in range(3):
            u, v = rng.getrandbits(m), rng.getrandbits(m)
            check(conv.pb_to_nb(pb_mul(conv.nb_to_pb(u), conv.nb_to_pb(v), f, m)) == gnb.mul(u, v), f"ONB m={m} homomorphism")

    # 4. digits
    dg = digits()
    check(dg["pi_hex"].startswith("3243f6a8885a308d"), "pi hex leading digits")
    check(dg["pi_dec"].startswith("31415926535897932384"), "pi dec leading digits")
    check(dg["e_hex"].startswith("2b7e151628aed2a6"), "e hex leading digits")
    check(dg["e_dec"].startswith("27182818284590452353"), "e dec leading digits")
    check(dg["sqrt2_hex"].startswith("16a09e667f3bcc908"), "sqrt2 hex leading digits")
    check(dg["sqrt2_dec"].startswith("14142135623730950488"), "sqrt2 dec leading digits")

    # 5. scoring
    s = score(0x3b78ce563f89a0ed9414f5aa28ad0d96d6795f9c63, 256)
    check(s["feature"] == "lz" and s["structure_bits"] == 90, f"lz scoring {s}")
    s = score(int.from_bytes(b"Certicom Corp. base point", "big") << 40 | rng.getrandbits(40), 256)
    check(s["feature"] == "ascii" and s["structure_bits"] > 24, f"ascii scoring {s}")
    s = score(int(dg["pi_hex"][1000:1040], 16) << 96 | rng.getrandbits(96), 256)
    check(s["feature"] == "pi_hex" and s["structure_bits"] > 24, f"pi scoring {s}")
    mx = max(score(rng.getrandbits(256), 256)["structure_bits"] for _ in range(200))
    check(mx < 24, f"random 256-bit values max structure_bits {mx}")

    # 6. census positive controls
    rows = C.census_point(curves["secp256k1"], curves["secp256k1"].G, [2])
    xr = [r for r in rows if r["coord"] == "x"][0]
    check(xr["value"] == "3b78ce563f89a0ed9414f5aa28ad0d96d6795f9c63" and xr["bitlen"] == 166, f"secp256k1 G/2 {xr['value']}")
    rows = C.census_point(curves["sect163k1"], curves["sect163k1"].G, [2])
    xr = [r for r in rows if r["coord"] == "x" and r["rep"] == "pb"][0]
    check(xr["value"] == "23e21d6019e1211f6bd47ec180256e97" and xr["bitlen"] == 126, f"sect163k1 G/2 {xr['value']}")
    pre = curves["secp112r2"].preimages(curves["secp112r2"].G, 4)
    check(len(pre) == 4 and any(R[0] == curves["secp112r1"].G[0] for R, T in pre), "secp112r2 4R = G with x(R) = x(G_secp112r1)")
    check(sorted(o for _, o in curves["secp112r2"].cofactor_group()) == [1, 2, 4, 4], "secp112r2 cofactor group Z/4")

    # 7. Maple chain
    import residue as R
    from gens.core.maple import A, M
    limbs = [123456789]
    for _ in range(3):
        limbs.append(A * limbs[-1] % M)
    V = int("".join(str(l).rjust(12, "0") for l in limbs))
    h = R.maple_chain_test(V)
    check(any(x["limbs"] == limbs for x in h), "Maple chain planted")
    check(sum(len(R.maple_chain_test(rng.getrandbits(160))) for _ in range(200)) == 0, "Maple chain null")

    # 8. prereg hash
    cur = hashlib.sha256(open(os.path.join(HERE, "preregistration.yaml"), "rb").read()).hexdigest()
    check(cur == C.PREREG_SHA256 == R.PREREG_SHA256, "pre-registration hash frozen")

    print(f"{checks} checks, {fails} failures")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
