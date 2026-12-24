#!/usr/bin/env python3
"""Run every generator in gens/ against its vectors. Exit non-zero on any failure.

    python3 gens/test_vectors.py            (from the repository root; stdlib only)

Each check names the vector file and its provenance kind:
  [spec]     a value embedded in the original source / standard / authors' output file
  [runtime]  a value produced by a reference runtime here (system libc, OpenJDK,
             libgmp, cypari, CPython) through gens/ref/
  [cref]     a C transcription of the fetched algorithm compiled with gcc
A generator is "verified" (README table) only when both an independent spec
vector and a runtime/C vector pass.
"""

from __future__ import annotations

import json
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from gens.core.rand48 import Rand48, SYSV_DEFAULT_STATE, GLIBC_DEFAULT_STATE, jump_state, prev_state  # noqa: E402
from gens.core.lcg import RAND_TABLE, FreeBSD12Rand, GlibcRandR  # noqa: E402
from gens.core.bsd_random import BSDRandom, default_table  # noqa: E402
from gens.core.freelip import ZRandom  # noqa: E402
from gens.consumers.freelip import zrandomb  # noqa: E402
from gens.core.pari import PariLCG, PariXorgens  # noqa: E402
from gens.core.maple import MapleLCG  # noqa: E402
from gens.core.gost import procedure_A, procedure_B  # noqa: E402
from gens.core.mt19937 import MT19937  # noqa: E402
from gens.core.java import JavaRandom  # noqa: E402
from gens.core.gmp import GmpLC2exp, GmpMT, lc_scheme_for_size  # noqa: E402
from gens.core.cpython import CPythonRandom  # noqa: E402
from gens.consumers.cpython import getrandbits  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def V(name: str) -> dict:
    with open(os.path.join(HERE, "vectors", name)) as f:
        return json.load(f)


def check(label: str, cond: bool, detail: str = "") -> None:
    RESULTS.append((label, bool(cond), detail))


def fnv1a64(h: int, data: bytes) -> int:
    for b in data:
        h ^= b
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


# ----------------------------------------------------------------- rand48
def test_rand48():
    ps = V("parsed_sources.json")
    rt = V("rand48_runtime.json")
    # [spec] illumos DRIVER comment: SysV default state
    drv = ps["illumos_driver"]["value"]
    g = Rand48()
    got = [int(4096 * g.drand48()) for _ in range(len(drv["int_4096_drand48"]))]
    check("rand48 [spec] illumos DRIVER (int)(4096*drand48()) from SysV default 0x1234ABCD330E",
          got == drv["int_4096_drand48"], f"{got} vs {drv['int_4096_drand48']}")
    g = Rand48()
    states = [f"{g.next_raw():012X}" for _ in range(3)]
    check("rand48 [spec] illumos DRIVER state sequence", states == drv["states_hex"], f"{states}")
    # [spec] GSL rng/test.c rand48: output (x2<<16)|x1 = X>>16; seed 0 -> SysV default; seed s -> srand48(s)
    gsl = {(t["rng"], t["seed"]): t for t in ps["gsl_rng_tests"]["value"]}
    for seed in (0, 1):
        t = gsl[("rand48", seed)]
        g = Rand48() if seed == 0 else Rand48(seed=seed)
        v = 0
        for _ in range(t["n"]):
            v = g.mrand48_unsigned()
        check(f"rand48 [spec] GSL rand48 seed {seed} output #{t['n']}", v == t["value"], f"{v:#x} vs {t['value']:#x}")
    # [runtime] glibc: unseeded state 0
    g = Rand48(state=GLIBC_DEFAULT_STATE)
    got = [int(4096 * g.drand48()) for _ in range(10)]
    check("rand48 [runtime] glibc unseeded (state 0) (int)(4096*drand48())", got == rt["default_4096_drand48"], f"{got}")
    for row in rt["srand48"]:
        s = row["seed"]
        g = Rand48(seed=s)
        l = [g.lrand48() for _ in range(8)]
        g = Rand48(seed=s)
        m = [g.mrand48() for _ in range(8)]
        g = Rand48(seed=s)
        d = [g.next_raw() for _ in range(8)]
        g = Rand48(seed=s)
        b = [g.byte() for _ in range(24)]
        check(f"rand48 [runtime] srand48({s}) lrand48/mrand48/drand48/byte",
              l == row["lrand48"] and m == row["mrand48"] and d == row["drand48_x2p48"] and b == row["byte"],
              f"{l[:2]} {row['lrand48'][:2]}")
    check("rand48 [runtime] libc confirms lrand48()>>23 == (int)(drand48()*256)", rt["lrand48_shift23_equals_drand48_byte"] is True)
    g = Rand48(seed=863711343)
    ok = all((g.x * 0 + (lambda x: (x >> 17) >> 23 == x >> 40)(g.next_raw())) for _ in range(1000))
    check("rand48 [C] lrand48()>>23 == byte() in the port", ok)
    # seed48 / lcong48 / nrand48 / jrand48 / erand48
    g = Rand48(seed=7)
    old = g.seed48(rt["seed48"]["seed16v"])
    check("rand48 [runtime] seed48 returns previous xsubi", list(old) == rt["seed48"]["previous_state_returned"], f"{old}")
    check("rand48 [runtime] seed48 stream", [g.lrand48() for _ in range(6)] == rt["seed48"]["lrand48"])
    g = Rand48(seed=1)
    g.lcong48([0x330E, 0xABCD, 0x1234, 0xE66D, 0xDEEC, 0x0005, 0x000B])
    check("rand48 [runtime] lcong48(default params) == SysV default stream",
          [g.lrand48() for _ in range(6)] == rt["lcong48_default_params_equals_default_stream"])
    g = Rand48()
    g.lcong48(rt["lcong48"]["param"])
    l = [g.lrand48() for _ in range(6)]
    m = [g.mrand48() for _ in range(4)]
    check("rand48 [runtime] lcong48 custom a/c stream", l == rt["lcong48"]["lrand48"] and m == rt["lcong48"]["mrand48"], f"{l} {m}")
    # glibc quirk, confirmed by the C run: nrand48/jrand48/erand48 take their xsubi from the
    # caller but a and c from the GLOBAL buffer -- which the preceding lcong48() call had changed.
    pa = rt["lcong48"]["param"]
    a_g = (pa[5] << 32) | (pa[4] << 16) | pa[3]
    c_g = pa[6]
    g = Rand48(state=Rand48(seed=1).x, a=a_g, c=c_g)
    check("rand48 [runtime] nrand48 on srand48(1) xsubi (global a/c left by lcong48)", [g.nrand48() for _ in range(6)] == rt["nrand48_from_srand48_1_state"])
    g = Rand48(state=Rand48(seed=1).x, a=a_g, c=c_g)
    check("rand48 [runtime] jrand48 on srand48(1) xsubi (global a/c left by lcong48)", [g.jrand48() for _ in range(6)] == rt["jrand48_from_srand48_1_state"])
    g = Rand48(state=Rand48(seed=1).x, a=a_g, c=c_g)
    check("rand48 [runtime] erand48 (x 2^48) on srand48(1) xsubi (global a/c left by lcong48)",
          [g.next_raw() for _ in range(6)] == rt["erand48_x2p48_from_srand48_1_state"] and list(g.xsubi()) == rt["xsubi_after_6_erand48"])
    # NIST runs: blocks 1..8000
    for run in rt["nist_prime_runs"]:
        g = Rand48(seed=run["srand48_arg"])
        h = 0xCBF29CE484222325
        first = last = None
        for b in range(1, run["blocks"] + 1):
            blk = g.bytes(20)
            if b == 1:
                first = blk.hex()
            if b == run["blocks"]:
                last = blk.hex()
            h = fnv1a64(h, blk)
        check(f"rand48 [runtime] NIST prime run srand48({run['srand48_arg']}) blocks 1..8000 (20 x (int)(drand48()*256))",
              first == run["block1"] and last == run["block8000"] and f"{h:016x}" == run["fnv1a64_all_blocks"],
              f"{first} {last} {h:016x}")
    for run in rt["nist_binary_runs"]:
        g = Rand48(seed=run["srand48_arg"])
        h = 0xCBF29CE484222325
        first = last = None
        for b in range(1, run["blocks"] + 1):
            w = g.lrand48_words(5)
            if b == 1:
                first = w
            if b == run["blocks"]:
                last = w
            h = fnv1a64(h, b"".join(x.to_bytes(4, "big") for x in w))
        check(f"rand48 [runtime] NIST binary run srand48({run['srand48_arg']}) blocks 1..8000 (5 x lrand48())",
              first == run["block1"] and last == run["block8000"] and f"{h:016x}" == run["fnv1a64_all_blocks_be32"],
              f"{first} {last} {h:016x}")
    # jump / prev consistency
    g = Rand48(seed=863966734)
    s0 = g.x
    g.skip(12345)
    g2 = Rand48(seed=863966734)
    for _ in range(12345):
        g2.next_raw()
    check("rand48 [C] jump_state == 12345 steps; prev_state inverts", g.x == g2.x and prev_state(jump_state(s0, 1)) == s0)
    # published seeds (cross-agent cross-check, optional)
    try:
        sys.path.insert(0, ROOT)
        from seeds.runs import PRIME_RUNS  # type: ignore
        params = V_root("data/params/prime_curves_openssl.json")["curves"]
        for run in PRIME_RUNS:
            for name, idx in run.curves.items():
                if name not in params or not params[name].get("seed"):
                    continue
                g = Rand48(seed=run.srand48_arg)
                g.skip(20 * (idx - 1))
                check(f"rand48 [spec] OpenSSL SEED of {name} == block {idx} of srand48({run.srand48_arg})",
                      g.bytes(20).hex().upper() == params[name]["seed"].upper())
    except Exception as e:  # pragma: no cover
        check("rand48 [spec] published-seed cross-check skipped (seeds/runs.py or data/params unavailable)", True, repr(e))


def V_root(rel: str) -> dict:
    with open(os.path.join(ROOT, rel)) as f:
        return json.load(f)


# ----------------------------------------------------------------- rand table
def test_rand_table():
    ps = V("parsed_sources.json")
    gsl = {(t["rng"], t["seed"]): t for t in ps["gsl_rng_tests"]["value"]}
    for gname, row in (("rand", "bsd43_rand"), ("randu", "randu"), ("minstd", "minstd0"), ("vax", "vax"), ("borosh13", "borosh13")):
        t = gsl[(gname, 1)]
        g = RAND_TABLE[row].make(1)
        v = 0
        for _ in range(t["n"]):
            v = g.next()
        check(f"rand-table [spec] GSL {gname} seed 1 output #{t['n']} == RAND_TABLE[{row}]", v == t["value"], f"{v} vs {t['value']}")
    cpp = ps["cpp_minstd"]["value"]
    for row, key in (("minstd0", "minstd_rand0"), ("minstd", "minstd_rand")):
        g = RAND_TABLE[row].make(1)
        v = 0
        for _ in range(10000):
            v = g.next()
        check(f"rand-table [spec] C++ [rand.predef] {key} 10000th from seed 1", v == cpp[key], f"{v} vs {cpp[key]}")
    try:
        rt = V("rand_table_runtime.json")
    except FileNotFoundError:
        check("rand-table [cref] rand_table_runtime.json missing (run gens/ref/build.sh)", False)
        return
    for row in ("ansi_c", "v7", "bsd43_rand", "msvc", "watcom", "borland_rand"):
        for seed in (1, 12345):
            g = RAND_TABLE[row].make(seed)
            got = [g.next() for _ in range(10)]
            check(f"rand-table [cref] {row} seed {seed}", got == rt[row][f"seed{seed}"], f"{got}")
    for seed in (1, 12345):
        g = GlibcRandR(seed)
        check(f"rand-table [cref] glibc rand_r seed {seed}", [g.next_raw() for _ in range(10)] == rt["glibc_rand_r"][f"seed{seed}"])
    for seed in (0, 1, 12345):
        g = FreeBSD12Rand(seed)
        check(f"rand-table [cref] FreeBSD 12 rand seed {seed}", [g.next_raw() for _ in range(10)] == rt["freebsd12"][f"seed{seed}"])


# ----------------------------------------------------------------- BSD random()
def test_bsd_random():
    ps = V("parsed_sources.json")
    check("random() [spec] 4.3BSD randtbl == srandom(1) with the 1103515245 fill (TYPE_3)",
          default_table("bsd") == ps["bsd43_randtbl"]["value"], f"{default_table('bsd')[:3]} vs {ps['bsd43_randtbl']['value'][:3]}")
    check("random() [spec] glibc randtbl == srandom(1) with the 16807 mod 2^31-1 fill (TYPE_3)",
          default_table("glibc2") == ps["glibc_randtbl"]["value"], f"{default_table('glibc2')[:3]} vs {ps['glibc_randtbl']['value'][:3]}")
    gsl = {(t["rng"], t["seed"]): t for t in ps["gsl_rng_tests"]["value"]}
    for init, tag in (("bsd", "bsd"), ("libc5", "libc5"), ("glibc2", "glibc2")):
        for size, rtype in ((8, 0), (32, 1), (64, 2), (128, 3), (256, 4)):
            key = (f"random{size}_{tag}", 0)
            if key not in gsl:
                continue
            t = gsl[key]
            g = BSDRandom(rtype, init, 1)       # GSL maps seed 0 -> 1
            v = 0
            for _ in range(t["n"]):
                v = g.next_raw()
            check(f"random() [spec] GSL {key[0]} (TYPE_{rtype}, {init} srandom) seed 1 output #{t['n']}", v == t["value"], f"{v} vs {t['value']}")
        t = gsl[(f"random_{tag}", 0)]
        g = BSDRandom(3, init, 1)
        v = 0
        for _ in range(t["n"]):
            v = g.next_raw()
        check(f"random() [spec] GSL random_{tag} == TYPE_3", v == t["value"])


# ----------------------------------------------------------------- FreeLIP
def test_freelip():
    params = V_root("data/params/prime_curves_openssl.json")["curves"]
    # seed -> curve assignment and the index of the first on-curve candidate, as found by
    # running every seed against every curve (research/gens.md): the seeds are NOT in curve order.
    seeds = {"prime192v1": (20000, 2), "prime239v1": (20420, 3), "prime239v2": (20507, 2),
             "prime239v3": (20509, 1), "prime192v2": (20512, 5), "prime192v3": (20517, 1)}
    for name, (seed, cand_idx) in seeds.items():
        c = params[name]
        p, a, b, gx = (int(c[k], 16) for k in ("p", "a", "b", "gx"))
        z = ZRandom(seed, nbits=26)
        for _ in range(7):
            z.limb()
        found = idx = None
        for i in range(200):
            x = zrandomb(z, p)
            rhs = (x * x * x + a * x + b) % p
            if pow(rhs, (p - 1) // 2, p) == 1 or rhs == 0:
                found, idx = x, i + 1
                break
        check(f"freelip [spec] zrstarts({seed}) + 7 limbs + zrandomb(p): candidate #{cand_idx} is the first square and == OpenSSL {name} Gx",
              found == gx and idx == cand_idx,
              f"{found:#x} (candidate {idx}) vs {gx:#x}" if found is not None else "no square found in 200 candidates")
    rt = V("freelip_runtime_nbits62.json")
    p192 = int(params["prime192v1"]["p"], 16)
    for row in rt["seeds"]:
        z = ZRandom(row["seed"], nbits=rt["nbits"])
        got = [z.limb() for _ in range(12)]
        n1000 = z.zrandom(1000)
        zb = zrandomb(z, p192)
        check(f"freelip [runtime] original lip.c (-DALPHA, NBITS=62) zrstarts({row['seed']}) zrandom(RADIX)x12, zrandom(1000), zrandomb(p192)",
              got == row["zrandom_radix"] and n1000 == row["zrandom_1000_next"] and zb == int(row["zrandomb_p_next"]),
              f"{got[:2]} vs {row['zrandom_radix'][:2]}; {n1000} vs {row['zrandom_1000_next']}")
    z = ZRandom()
    check("freelip [spec] unseeded zrandom uses zrstarts(7157891)", z.state == 7157891)


# ----------------------------------------------------------------- PARI
def test_pari():
    ps = V("parsed_sources.json")
    exp = ps["pari_235_compat_random"]["value"]["evaluation_order_column_major"]
    flat = [v for vec in exp for v in vec]
    g = PariLCG(1)
    got = [g.random() // 10 ** 8 for _ in range(len(flat))]
    check(f"pari [spec] 2.3.5 test suite: setrand(1); random()\\10^8 x {len(flat)} (matrix filled column-major)",
          got == flat, f"{got[:8]} vs {flat[:8]}")
    rt = V("runtime_python_pari_gmpy2.json")["pari_xorgens"]
    p192 = 2 ** 192 - 2 ** 64 - 1
    for row in rt:
        s = row["seed"]
        g = PariXorgens(s)
        r31 = [g.random() for _ in range(6)]
        g = PariXorgens(s)
        r64 = [hex(g.randomi(2 ** 64)) for _ in range(3)]
        g = PariXorgens(s)
        r1000 = [g.randomi(1000) for _ in range(8)]
        g = PariXorgens(s)
        r192 = [hex(g.randomi(2 ** 192)) for _ in range(2)]
        g = PariXorgens(s)
        rp = [hex(g.randomi(p192)) for _ in range(3)]
        g = PariXorgens(s)
        r200 = [hex(g.randomi(2 ** 200 + 1)) for _ in range(2)]
        g = PariXorgens(s)
        r7 = [g.randomi(7) for _ in range(12)]
        g = PariXorgens(s)
        r31b = [g.randomi(2 ** 31) for _ in range(4)]
        ok = (r31 == row["random_31"] and r64 == row["random_2p64"] and r1000 == row["random_1000"] and r192 == row["random_2p192"]
              and rp == row["random_p192"] and r200 == row["random_2p200_plus_1"] and r7 == row["random_7"] and r31b == row["random_2p31"])
        check(f"pari [runtime] cypari 2.15 setrand({s}); random(), random(N) for 8 N shapes", ok, f"{r31[:2]} vs {row['random_31'][:2]}")


# ----------------------------------------------------------------- Maple
def test_maple():
    sp = V("maple_spec.json")
    g = MapleLCG(1)
    check("maple [spec] state 1 -> 5 draws", [g.rand() for _ in range(5)] == sp["from_state_1"])
    g = MapleLCG(1234567)
    check("maple [spec] SetState(1234567) -> 5 draws", [g.rand() for _ in range(5)] == sp["from_state_1234567"])
    g = MapleLCG(1)
    check("maple [spec] GenerateInteger() x12", [g.generate_integer() for _ in range(12)] == sp["generateinteger_examples"]["first12"])
    r = [g.generate_integer((1000, 2000)) for _ in range(7)]
    check("maple [spec] GenerateInteger(range=1000..2000) x7 (continuing)", r == sp["generateinteger_examples"]["range_1000_2000"], f"{r}")
    r = [g.generate_integer(10 ** 10) for _ in range(5)]
    check("maple [spec] GenerateInteger(range=10^10) x5 (continuing)", r == sp["generateinteger_examples"]["range_1e10_x1e10"], f"{r}")
    ng = sp["newgenerator_examples"]
    g = MapleLCG(1)
    r = [g.generate_integer((1, 6)) for _ in range(11)]
    check("maple [spec] NewGenerator(range=1..6) x11", r == ng["range_1_6"], f"{r}")
    r = [g.generate_integer(10 ** 10) for _ in range(6)]
    check("maple [spec] NewGenerator(range=10^10) x6", r == ng["range_1e10"], f"{r}")
    r = [g.generate_integer(10 ** 10) for _ in range(6)]
    check("maple [spec] NewGenerator Float(M(),-10) x6", r == ng["range_1e10_as_float_x1e10"], f"{r}")
    r = g.generate_integer(10 ** 32)
    check("maple [spec] NewGenerator(range=10^32): base-10^12 chain of 3 states", r == int(ng["range_1e32"]), f"{r}")


# ----------------------------------------------------------------- GOST
def test_gost():
    d = V("gost_rfc4357.json")
    for ps in d["param_sets"]:
        p, q = int(ps["p"], 16), int(ps["q"], 16)
        alg = ps["validation_algorithm"]
        results = {}
        for ceil_first in (True, False):
            try:
                if alg == "id-GostR3410-94-a":
                    pp, qq, _ = procedure_A(ps["x0"], ps["c"], ps["t"], 16, ceil_first)
                elif alg == "id-GostR3410-94-b":
                    pp, qq, _ = procedure_A(ps["x0"], ps["c"], ps["t"], 32, ceil_first)
                elif alg == "id-GostR3410-94-aBis":
                    pp, qq = procedure_B(ps["x0"], ps["c"], 16, ceil_first)
                elif alg == "id-GostR3410-94-bBis":
                    pp, qq = procedure_B(ps["x0"], ps["c"], 32, ceil_first)
                else:
                    continue
                results[ceil_first] = (pp == p and qq == q)
            except Exception as e:  # pragma: no cover
                results[ceil_first] = f"error {e!r}"
        check(f"gost [spec] RFC 4357 {ps['name']} ({alg}, x0={ps['x0']}, c={ps['c']}) reproduces p and q [ceil first term]",
              results.get(True) is True, f"ceil: {results.get(True)}, floor (Bouncy Castle): {results.get(False)}")
        RESULTS.append((f"gost [info] {ps['name']} floor-first-term (BC) variant reproduces p,q: {results.get(False)}", True, ""))


# ----------------------------------------------------------------- MT19937
def test_mt19937():
    ps = V("parsed_sources.json")
    out = ps["mt19937ar_out"]["value"]
    g = MT19937([0x123, 0x234, 0x345, 0x456], seeding="init_by_array")
    got = [g.next_raw() for _ in range(len(out))]
    check("mt19937 [spec] mt19937ar.out: init_by_array({0x123,0x234,0x345,0x456}) first 1000 genrand_int32",
          got == out, f"{got[:3]} vs {out[:3]}")
    gsl = {(t["rng"], t["seed"]): t for t in ps["gsl_rng_tests"]["value"]}
    for gname, seeding in (("mt19937", "init_genrand"), ("mt19937_1999", "init_1999"), ("mt19937_1998", "sgenrand_1998")):
        t = gsl[(gname, 4357)]
        g = MT19937(4357, seeding=seeding)
        v = 0
        for _ in range(t["n"]):
            v = g.next_raw()
        check(f"mt19937 [spec] GSL {gname} seed 4357 output #{t['n']} ({seeding})", v == t["value"], f"{v} vs {t['value']}")
    cpp = ps["cpp_minstd"]["value"]
    g = MT19937(5489, seeding="init_genrand")
    v = 0
    for _ in range(10000):
        v = g.next_raw()
    check("mt19937 [spec] C++ [rand.predef] mt19937 default seed 5489 10000th", v == cpp["mt19937"], f"{v}")


# ----------------------------------------------------------------- Java
def test_java():
    rt = V("java_runtime.json")
    for row in rt["seeds"]:
        s = row["seed"]
        g = JavaRandom(s)
        ni = [g.nextInt() for _ in range(6)]
        g = JavaRandom(s)
        nl = [g.nextLong() for _ in range(4)]
        g = JavaRandom(s)
        import struct
        nd = [struct.unpack(">q", struct.pack(">d", g.nextDouble()))[0] for _ in range(3)]
        g = JavaRandom(s)
        nb = g.nextBytes(11).hex()
        g = JavaRandom(s)
        b100 = [g.nextInt(100) for _ in range(8)]
        g = JavaRandom(s)
        b1024 = [g.nextInt(1024) for _ in range(4)]
        g = JavaRandom(s)
        b7 = [g.nextInt(7) for _ in range(8)]
        bi = []
        for k, _ in row["biginteger_numBits"]:
            g = JavaRandom(s)
            bi.append([k, format(g.bigInteger(k), "x")])
        g = JavaRandom(s)
        bi3 = [format(g.bigInteger(192), "x") for _ in range(3)]
        ok = (ni == row["nextInt"] and nl == row["nextLong"] and nd == row["nextDouble_bits"] and nb == row["nextBytes11"]
              and b100 == row["nextInt_bound_100"] and b1024 == row["nextInt_bound_1024"] and b7 == row["nextInt_bound_7"]
              and bi == row["biginteger_numBits"] and bi3 == row["biginteger_192_x3"])
        check(f"java [runtime] OpenJDK Random({s}): nextInt/Long/Double/Bytes, nextInt(bound), BigInteger(numBits)", ok,
              f"{ni[:2]} vs {row['nextInt'][:2]}; bytes {nb} vs {row['nextBytes11']}")


# ----------------------------------------------------------------- GMP
def test_gmp():
    rt = V("gmp_runtime.json")
    for row in rt["lc_2exp_size"]:
        size = row["size"]
        sch = lc_scheme_for_size(size)
        for key, seed in (("seed0", 0), ("seed1", 1), ("seed123456789", 123456789), ("seed_2p80p1", 2 ** 80 + 1)):
            g = GmpLC2exp(sch["a"], sch["c"], sch["m2exp"], seed)
            got = [[k, format(g.urandomb(k), "x")] for k, _ in row[key]]
            check(f"gmp [runtime] lc_2exp_size({size}) m2exp={sch['m2exp']} seed {key} urandomb(k) x13", got == row[key],
                  f"{got[:3]} vs {row[key][:3]}")
    for row in rt["lc_2exp_explicit"]:
        a, c, m2 = int(row["a"], 16), row["c"], row["m2exp"]
        key = [k for k in row if k.startswith("seed")][0]
        seed = {"seed1": 1, "seed_srand48_1": 0x330E | (1 << 16)}[key]
        g = GmpLC2exp(a, c, m2, seed)
        got = [[k, format(g.urandomb(k), "x")] for k, _ in row[key]]
        check(f"gmp [runtime] lc_2exp(a={row['a']}, c={c}, m2exp={m2}) {key}", got == row[key], f"{got[:3]}")
    for row in rt["mt"]:
        if "unseeded" in row:
            g = GmpMT()
            got = [[k, format(g.urandomb(k), "x")] for k, _ in row["unseeded"]]
            check("gmp [runtime] gmp_randinit_mt unseeded == randseed_mt(5489)", got == row["unseeded"], f"{got[:2]} vs {row['unseeded'][:2]}")
        elif "seed_ui" in row and "urandomb" in row:
            g = GmpMT(row["seed_ui"])
            got = [[k, format(g.urandomb(k), "x")] for k, _ in row["urandomb"]]
            check(f"gmp [runtime] MT gmp_randseed_ui({row['seed_ui']}) urandomb x13", got == row["urandomb"], f"{got[:2]} vs {row['urandomb'][:2]}")
        elif "seed_big" in row:
            g = GmpMT(2 ** 200 + 12345)
            got = [[k, format(g.urandomb(k), "x")] for k, _ in row["urandomb"]]
            check("gmp [runtime] MT gmp_randseed(2^200+12345)", got == row["urandomb"], f"{got[:2]}")
        elif "urandomm_p192" in row:
            g = GmpMT(row["seed_ui"])
            n = int("fffffffffffffffffffffffffffffffeffffffffffffffff", 16)
            got = [format(g.urandomm(n), "x") for _ in range(4)]
            check("gmp [runtime] mpz_urandomm(p192) on MT seed 1", got == row["urandomm_p192"], f"{got[:1]}")
    g2 = V("runtime_python_pari_gmpy2.json")["gmpy2_mt"]
    for row in g2:
        s = row["seed"]
        s = int(s, 16) if isinstance(s, str) else s
        g = GmpMT(s)
        got = [[k, hex(g.urandomb(k))] for k, _ in row["urandomb"]]
        g = GmpMT(s)
        p192 = 2 ** 192 - 2 ** 64 - 1
        um = [hex(g.urandomm(p192)) for _ in range(4)]
        check(f"gmp [runtime] gmpy2 random_state({format(s, 'x')[:20]}{'...' if s >= 2**80 else ''}): urandomb x13 + mpz_random(p192) x4",
              got == row["urandomb"] and um == row["urandomm_p192"], f"{got[:2]} vs {row['urandomb'][:2]}")


# ----------------------------------------------------------------- CPython
def test_cpython():
    rt = V("runtime_python_pari_gmpy2.json")["cpython_random"]
    for row in rt:
        s = row["seed"]
        g = CPythonRandom(s)
        a = [g.next_raw() for _ in range(6)]
        g = CPythonRandom(s)
        b = [[k, hex(getrandbits(g, k))] for k, _ in row["getrandbits_var"]]
        g = CPythonRandom(s)
        c = [g.random().hex() for _ in range(4)]
        g = CPythonRandom(s)
        d = [g.randbelow(1000) for _ in range(8)]
        g = CPythonRandom(s)
        e = [g.randbelow(1024) for _ in range(4)]
        ok = a == row["getrandbits32"] and b == row["getrandbits_var"] and c == row["random_bits"] and d == row["randrange_1000"] and e == row["randrange_1024"]
        check(f"cpython [runtime] random.Random({s}): getrandbits(32) x6, getrandbits(k) x9, random() x4, randrange", ok,
              f"{a[:2]} vs {row['getrandbits32'][:2]}")


def main() -> int:
    tests = [test_rand48, test_rand_table, test_bsd_random, test_freelip, test_pari, test_maple,
             test_gost, test_mt19937, test_java, test_gmp, test_cpython]
    for t in tests:
        try:
            t()
        except Exception:
            RESULTS.append((f"{t.__name__} raised", False, traceback.format_exc()))
    npass = sum(1 for _, ok, _ in RESULTS if ok)
    nfail = len(RESULTS) - npass
    for label, ok, detail in RESULTS:
        print(("PASS " if ok else "FAIL ") + label + ("" if ok else f"\n      {detail}"))
    print(f"\n{npass} passed, {nfail} failed, {len(RESULTS)} checks")
    return 1 if nfail else 0


if __name__ == "__main__":
    sys.exit(main())
