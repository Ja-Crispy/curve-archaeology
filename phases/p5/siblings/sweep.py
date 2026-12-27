"""sweep.py -- GOST sibling targets (phases/p5/siblings/preregistration.yaml): build the
target files, run the pre-registered stages, score hits and write results.json.

  python sweep.py build                 # targets_SD.txt / targets_F.txt (real + planted + null) and manifest.json
  python sweep.py run-S <lo> <hi> <out> # C stage S for classes lo..hi (2 processes recommended)
  python sweep.py run-D <out>           # C stage D
  python sweep.py run-F <out>           # C stage F (brute-force window consistency)
  python sweep.py run-py <out>          # Python stages: drand48-byte lattice fingerprint (+ its controls), GOST any-c, chain continuation, T3 accounting
  python sweep.py score                 # merge results/*.jsonl + results/*.json -> results.json
Inside the repo venv (`. .venv/bin/activate && . .venv/ca_env.sh`); the C binary is built by
`gcc -O2 -o <bin> sweep_core.c` and passed via SWEEP_BIN (default: SCRATCH/sweep_core).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, ROOT)
RES = os.path.join(HERE, "results")
BIN = os.environ.get("SWEEP_BIN", "/tmp/claude-0/s/503358631545/scratchpad/sweep_core")
SEED_HI, POSITIONS_S, POSITIONS_D = 1 << 16, 1 << 16, 1 << 24

from gens.core.rand48 import Rand48  # noqa: E402
from gens.core.lcg import RAND_TABLE, LCG  # noqa: E402
from gens.core.gost import GostLCG, procedure_A, GostLCG as _G  # noqa: E402
from gens.core.mt19937 import MT19937  # noqa: E402
from gens.core.cpython import CPythonRandom  # noqa: E402
from gens.core.bsd_random import BSDRandom  # noqa: E402
from gens.core.java import JavaRandom  # noqa: E402

# ----------------------------------------------------------------------------- targets
ORDER = ["CryptoPro-A", "CryptoPro-B", "CryptoPro-C", "CryptoPro-D", "CryptoPro-XchA", "CryptoPro-XchB", "CryptoPro-XchC"]
SHORT = {"CryptoPro-A": "cpA", "CryptoPro-B": "cpB", "CryptoPro-C": "cpC", "CryptoPro-D": "cpD",
         "CryptoPro-XchA": "xchA", "CryptoPro-XchB": "xchB", "CryptoPro-XchC": "xchC"}


def be(v: int, nbytes: int) -> bytes:
    return v.to_bytes(nbytes, "big")


def wordpad(v: int) -> bytes:
    return be(v, 4 * ((v.bit_length() + 31) // 32))


def real_targets() -> dict[str, bytes]:
    tr = json.load(open(os.path.join(HERE, "rfc4357_triples.json")))["param_sets"]
    sets = {s["name"].replace("id-GostR3410-94-", "").replace("-ParamSet", ""): s for s in tr}
    t: dict[str, bytes] = {}
    for k in ORDER:
        t[f"pair_{SHORT[k]}"] = be(sets[k]["x0"], 4) + be(sets[k]["c"], 4)
    t["stream14"] = b"".join(t[f"pair_{SHORT[k]}"] for k in ORDER)
    t["stream_x0"] = b"".join(be(sets[k]["x0"], 4) for k in ORDER)
    t["stream_c"] = b"".join(be(sets[k]["c"], 4) for k in ORDER)
    for k in ORDER:
        if sets[k]["d"] is not None:
            t[f"d_{SHORT[k]}"] = wordpad(int(sets[k]["d"]))
    ec = {s["name"]: s for s in json.load(open(os.path.join(HERE, "..", "gost_ec_params.json")))["param_sets"]}
    for tid, name in [("b_test2001", "id-GostR3410-2001-TestParamSet"), ("b_cpB", "id-GostR3410-2001-CryptoPro-B-ParamSet"),
                      ("b_512A", "id-tc26-gost-3410-12-512-paramSetA"), ("b_512B", "id-tc26-gost-3410-12-512-paramSetB"),
                      ("b_2012_256A", "id-tc26-gost-3410-2012-256-paramSetA"), ("b_512C", "id-tc26-gost-3410-2012-512-paramSetC")]:
        t[tid] = wordpad(int(ec[name]["b"], 16))
    return t


# ----------------------------------------------------------------------------- Python ports as stream factories (for planted controls)
def py_stream(name: str, seed: int):
    """next() -> field value, identical to the C class `name` seeded with `seed` (checked by test_sweep.py)."""
    if name in ("lrand48", "mrand48", "drand48_byte"):
        g = Rand48(seed=seed); return {"lrand48": g.lrand48, "mrand48": g.mrand48_unsigned, "drand48_byte": g.byte}[name]
    if name == "java_next32":
        j = JavaRandom(seed); return lambda: j.next_unsigned(32)
    rows = {"ansi15": ("ansi_c", lambda x: (x >> 16) & 0x7FFF), "bsd43_31": ("bsd43_rand", lambda x: x & 0x7FFFFFFF),
            "msvc15": ("msvc", lambda x: (x >> 16) & 0x7FFF), "borland15": ("borland_rand", lambda x: (x >> 16) & 0x7FFF),
            "borland31": ("borland_lrand", lambda x: x & 0x7FFFFFFF), "vax32": ("vax", lambda x: x),
            "minstd0_31": ("minstd0", lambda x: x), "minstd_31": ("minstd", lambda x: x), "randu31": ("randu", lambda x: x),
            "borosh32": ("borosh13", lambda x: x)}
    if name in rows:
        row, f = rows[name]
        s = seed
        if name in ("randu31", "borosh32"): s = (2 * seed + 1) % RAND_TABLE[row].m
        if name in ("minstd0_31", "minstd_31") and s % RAND_TABLE[row].m == 0: s = 1
        g = RAND_TABLE[row].make(s); return lambda: f(g.next_raw())
    if name.startswith("delphi"):
        sh = {"delphi32": 0, "delphi16": 16, "delphi8": 24}[name]; st = [seed & 0xFFFFFFFF]
        def nxt():
            st[0] = (st[0] * 134775813 + 1) & 0xFFFFFFFF; return st[0] >> sh
        return nxt
    if name == "pari23_31":
        g = LCG(1000276549, 12347, 1 << 31, seed); return g.next_raw
    if name.startswith("gost"):
        w = 16 if name.startswith("gost16") else 32; c = {"c0x123": 0x123, "c1": 1, "c0": 0}[name.split("_")[1]]
        g = GostLCG(seed, c, w); return g.next_raw
    if name.startswith("mt19937"):
        g = MT19937(seed & 0xFFFFFFFF, seeding={"2002": "init_genrand", "1998": "sgenrand_1998", "1999": "init_1999"}[name[-4:]]); return g.next_raw
    if name == "cpython_mt":
        g = CPythonRandom(seed & 0xFFFFFFFF); return lambda: g.getrandbits(32)
    if name == "glibc_random3":
        g = BSDRandom(3, "glibc2", seed & 0xFFFFFFFF); return g.next_raw
    if name == "bsd_random3":
        g = BSDRandom(3, "bsd", seed & 0xFFFFFFFF); return g.next_raw
    raise KeyError(name)


CLASSES = {}   # name -> (index, f, w, has_default)
for line in subprocess.run([BIN, "list"], capture_output=True, text=True, check=True).stdout.strip().splitlines():
    i, nm, f, w, d = line.split(); CLASSES[nm] = (int(i), int(f[2:]), int(w[2:]), d.endswith("1"))
S_CLASSES = [n for n in CLASSES if "glibc0" not in n]
F_CLASSES = [n for n in CLASSES if n not in ("drand48_byte", "java_next32", "lrand48_glibc0", "mrand48_glibc0", "drand48_byte_glibc0",
                                             "mt19937_2002", "mt19937_1998", "mt19937_1999", "cpython_mt", "glibc_random3", "bsd_random3")]
DEFAULTS = {"lrand48": 0x1234ABCD330E, "mrand48": 0x1234ABCD330E, "drand48_byte": 0x1234ABCD330E, "lrand48_glibc0": 0, "mrand48_glibc0": 0,
            "drand48_byte_glibc0": 0, "ansi15": 1, "bsd43_31": 1, "msvc15": 1, "borland15": 1, "borland31": 1, "delphi32": 0, "delphi16": 0,
            "delphi8": 0, "vax32": 1, "minstd0_31": 1, "minstd_31": 1, "randu31": 1, "pari23_31": 1, "borosh32": 1,
            "mt19937_2002": 5489, "mt19937_1998": 4357, "mt19937_1999": 4357, "glibc_random3": 1, "bsd_random3": 1}


def pack(fields, f, e, rev) -> bytes:
    fs = list(reversed(fields)) if rev else list(fields)
    return b"".join(v.to_bytes(f, "little" if e else "big") for v in fs)


def build():
    rng = random.Random(20261225)
    real = real_targets()
    os.makedirs(RES, exist_ok=True)
    manifest = {"real": {k: v.hex() for k, v in real.items()}, "planted_SD": [], "planted_F": [], "preregistration_sha256":
                hashlib.sha256(open(os.path.join(HERE, "preregistration.yaml"), "rb").read()).hexdigest()}
    sd = {k: v for k, v in real.items() if len(v) >= 8}
    for i in range(100):                     # stage S/D planted: random class, small seed, position, layout
        name = rng.choice(S_CLASSES); idx, f, w, _ = CLASSES[name]
        seed, pos = rng.randrange(SEED_HI), rng.randrange(POSITIONS_S)
        e, rev = (rng.randrange(2) if f > 1 else 0), rng.randrange(2)
        nxt = py_stream(name, seed)
        for _ in range(pos): nxt()
        k = 8 // f; fields = [nxt() for _ in range(k)]
        sd[f"plantedSD_{i}"] = pack(fields, f, e, rev)
        manifest["planted_SD"].append({"id": f"plantedSD_{i}", "gen": name, "seed": seed, "position": pos, "f": f, "e": e, "rev": rev})
    for i in range(1000):
        sd[f"nullSD_{i}"] = rng.randbytes(8)
    with open(os.path.join(HERE, "targets_SD.txt"), "w") as fp:
        for k, v in sd.items(): fp.write(f"{k} {v.hex()}\n")
    ft = {k: v for k, v in real.items() if len(v) >= 12}
    for name in F_CLASSES:                   # stage F planted: random state, 14 fields (or 56 bytes), random layout + byte offset
        idx, f, w, _ = CLASSES[name]
        for i in range(100):
            seed = rng.randrange(1 << 48)    # any seed value: the state after seeding is what F must recover
            nxt = py_stream(name, seed)
            for _ in range(rng.randrange(50)): nxt()
            nf = 56 // f; fields = [nxt() for _ in range(nf)]
            e, rev, off = (rng.randrange(2) if f > 1 else 0), rng.randrange(2), rng.randrange(4)
            ft[f"plantedF_{name}_{i}"] = rng.randbytes(off) + pack(fields, f, e, rev) + rng.randbytes(3 - off)
            manifest["planted_F"].append({"id": f"plantedF_{name}_{i}", "gen": name, "f": f, "e": e, "rev": rev, "off": off, "nf": nf})
    for i in range(1000):
        ft[f"nullF_{i}"] = rng.randbytes(56)
    with open(os.path.join(HERE, "targets_F.txt"), "w") as fp:
        for k, v in ft.items(): fp.write(f"{k} {v.hex()}\n")
    # stage D planted: windows of the documented default streams at random positions < 2^16 (Python ports; the
    # C loop walks the same streams to 2^24), random layout; null: 1000 random 8-byte windows
    dt = {k: v for k, v in real.items() if len(v) >= 8}
    manifest["planted_D"] = []
    for i in range(100):
        name = rng.choice(list(DEFAULTS)); idx, f, w, _ = CLASSES[name]
        pos = rng.randrange(1 << 16); e, rev = (rng.randrange(2) if f > 1 else 0), rng.randrange(2)
        nxt = py_default_stream(name)
        for _ in range(pos): nxt()
        k = 8 // f; fields = [nxt() for _ in range(k)]
        dt[f"plantedD_{i}"] = pack(fields, f, e, rev)
        manifest["planted_D"].append({"id": f"plantedD_{i}", "gen": name, "seed": DEFAULTS[name], "position": pos, "f": f, "e": e, "rev": rev})
    for i in range(1000):
        dt[f"nullD_{i}"] = rng.randbytes(8)
    with open(os.path.join(HERE, "targets_D.txt"), "w") as fp:
        for k, v in dt.items(): fp.write(f"{k} {v.hex()}\n")
    json.dump(manifest, open(os.path.join(RES, "manifest.json"), "w"), indent=1)
    print(f"targets: real {len(real)}, SD file {len(sd)}, F file {len(ft)}, D file {len(dt)}")


def py_default_stream(name: str):
    """The documented unseeded stream of class `name` (Python ports)."""
    if name in ("lrand48", "mrand48", "drand48_byte", "lrand48_glibc0", "mrand48_glibc0", "drand48_byte_glibc0"):
        g = Rand48(state=DEFAULTS[name]); base = name.replace("_glibc0", "")
        return {"lrand48": g.lrand48, "mrand48": g.mrand48_unsigned, "drand48_byte": g.byte}[base]
    if name in ("randu31", "borosh32"):
        g = RAND_TABLE["randu" if name == "randu31" else "borosh13"].make(1); return g.next_raw
    return py_stream(name, DEFAULTS[name])


# ----------------------------------------------------------------------------- C stages
def run_c(args, out):
    t0 = time.time()
    with open(out, "w") as fp:
        subprocess.run([BIN] + args, stdout=fp, check=True)
    print(f"{args[:2]} -> {out} in {time.time() - t0:.0f} s")


# ----------------------------------------------------------------------------- Python stages
def py_stage(out):
    from solvers import fingerprint as FP
    from solvers import lcg_lattice as LL
    rng = random.Random(777)
    real = real_targets()
    res = {"fingerprint_byte": {}, "gost_anyc": {}, "chain_continuation": {}, "t3": {}}
    # (1) drand48 byte window (40 hidden bits): byte-aligned (stage F semantics: every byte start, in-order and
    #     reversed byte order; byteswap is the identity on bytes), lattice on 10 consecutive bytes via
    #     solvers.lcg_lattice.recover, then forward verification of the rest; hit = >= 9 matching bytes (64 bits beyond the first)
    A48, C48, M48 = 0x5DEECE66D, 0xB, 1 << 48

    def byte_scan(tb: bytes):
        found, n_tests = [], 0
        for rev in (0, 1):
            seq_all = list(tb)[::-1] if rev else list(tb)
            for st in range(0, len(seq_all) - 9):
                n_tests += 1
                r = LL.recover(A48, C48, M48, seq_all[st:st + 10], 40, 8, enum_bits=0)
                for x in r.states:
                    n = 10; y = x
                    for _ in range(9): y = (A48 * y + C48) % M48
                    while st + n < len(seq_all):
                        y = (A48 * y + C48) % M48
                        if (y >> 40) != seq_all[st + n]: break
                        n += 1
                    found.append({"rev": rev, "start": st, "matched_bytes": n, "state0": hex(x), "match_bits": 8 * (n - 1)})
        return found, n_tests

    hits, tests = [], 0
    t0 = time.time()
    for tid, tb in real.items():
        if len(tb) < 10: continue
        f, n = byte_scan(tb); tests += n
        hits += [dict(target=tid, gen="drand48_byte", **h) for h in f if h["matched_bytes"] >= 9]
    planted_ok = 0
    for i in range(100):
        st = rng.randrange(1 << 48); g = Rand48(state=st); fields = [g.byte() for _ in range(56)]
        rev = rng.randrange(2); off = rng.randrange(4)
        tb = rng.randbytes(off) + bytes(fields[::-1] if rev else fields) + rng.randbytes(3 - off)
        f, _ = byte_scan(tb)
        if any(h["matched_bytes"] >= 56 and h["rev"] == rev for h in f): planted_ok += 1
    null_hits = 0
    for i in range(1000):
        f, _ = byte_scan(rng.randbytes(56))
        null_hits += sum(1 for h in f if h["matched_bytes"] >= 9)
    res["fingerprint_byte"] = {"hits": hits, "tests": tests, "search_bits": 48 + math.log2(max(tests, 1)),
                               "controls": {"planted_trials": 100, "planted_recovered": planted_ok, "null_trials": 1000, "null_hits": null_hits},
                               "wall_s": round(time.time() - t0, 1), "note": "byte-aligned starts, in-order/reversed; lattice dim 10"}
    json.dump(res, open(out, "w"), indent=1)
    # (2) GOST LCG with any increment: full words, both endians, in-order / reversed; c from the first two words, check the rest
    def words(tb, f, e, rev):
        ws = [int.from_bytes(tb[i:i + f], "little" if e else "big") for i in range(0, len(tb) - len(tb) % f, f)]
        return ws[::-1] if rev else ws
    ghits, gtests = [], 0
    for tid, tb in real.items():
        for a, m, f in ((97781173, 1 << 32, 4), (19381, 1 << 16, 2)):
            for off in range(f):
                for e in (0, 1):
                    for rev in (0, 1):
                        ws = words(tb[off:], f, e, rev)
                        for start in range(0, len(ws) - 3):
                            seq = ws[start:]
                            if len(seq) < 4: break
                            gtests += 1
                            r = LL.unknown_increment(a, m, seq[:4])
                            if r.get("ok"):
                                # extend
                                c = r["c"]; n = 4
                                while n < len(seq) and (a * seq[n - 1] + c) % m == seq[n]: n += 1
                                mb = (n - 2) * (32 if f == 4 else 16)
                                if mb >= 64 or (f == 2 and mb >= 32):
                                    ghits.append({"target": tid, "a": a, "c": c, "off": off, "e": e, "rev": rev, "start": start, "words": n, "match_bits": mb})
    pl = 0
    for i in range(100):
        a, m, f = (97781173, 1 << 32, 4) if i % 2 == 0 else (19381, 1 << 16, 2)
        x0, c = rng.randrange(m), rng.randrange(m); g = GostLCG(x0, c, 32 if f == 4 else 16); seq = g.words(6)
        r = LL.unknown_increment(a, m, seq[:4])
        if r.get("ok") and r["c"] == c: pl += 1
    nh = 0
    for i in range(1000):
        seq = [rng.randrange(1 << 32) for _ in range(4)]
        if LL.unknown_increment(97781173, 1 << 32, seq).get("ok"): nh += 1
    res["gost_anyc"] = {"hits": ghits, "tests": gtests, "search_bits_32": 32 + math.log2(max(gtests, 1)),
                        "controls": {"planted_trials": 100, "planted_recovered": pl, "null_trials": 1000, "null_hits": nh},
                        "note": "a hit needs >= 4 full words; match_bits = (n-2)*w; a 16-bit hit needs mb >= 32 to be logged (noise floor)"}
    json.dump(res, open(out, "w"), indent=1)
    # (3) chain continuation: final LCG state after Procedure B' of each CryptoPro set, and first LCG output of each (x0, c)
    tr = json.load(open(os.path.join(HERE, "rfc4357_triples.json")))["param_sets"]
    vec = {s["name"]: s for s in json.load(open(os.path.join(ROOT, "gens", "vectors", "gost_rfc4357.json")))["param_sets"]}
    finals, firsts, published = {}, {}, {}
    for s in tr:
        nm = s["name"].replace("id-GostR3410-94-", "").replace("-ParamSet", "")
        published[f"x0_{nm}"] = s["x0"]; published[f"c_{nm}"] = s["c"]
        if s["lcg_width"] != 32: continue
        p, q, y0 = procedure_B_y0(s["x0"], s["c"])
        assert hex(p) == vec[s["name"]]["p"] and hex(q) == vec[s["name"]]["q"], nm   # bit-exact regeneration of the RFC set
        finals[nm] = y0; firsts[nm] = GostLCG(s["x0"], s["c"], 32).next_raw()
    matches = [(k, v, pk) for cand in (finals, firsts) for k, v in cand.items() for pk, pv in published.items() if v == pv and not pk.endswith(k) or (v == pv and pk.endswith(k) and pk.startswith("c_"))]
    nulls = sum(1 for _ in range(1000) if rng.randrange(1 << 32) in set(published.values()))
    res["chain_continuation"] = {"final_y0": {k: hex(v) for k, v in finals.items()}, "first_output": {k: hex(v) for k, v in firsts.items()},
                                 "published": {k: hex(v) for k, v in published.items()}, "matches": matches,
                                 "search_bits": math.log2(7 * 2 * 14), "controls": {"null_trials": 1000, "null_hits": nulls}}
    json.dump(res, open(out, "w"), indent=1)
    # (4) T3 accounting
    res["t3"] = t3_accounting()
    json.dump(res, open(out, "w"), indent=1)
    print("py stage done")


def procedure_B_y0(x0, c, width=32):
    """Procedure B' with the final LCG state returned (private copy of gens.core.gost.procedure_B)."""
    q, _, y0 = procedure_A(x0, c, 256, width, True)
    Q, _, y0 = procedure_A(y0, c, 512, width, True)
    g = GostLCG(y0, c, width); nwords = 1024 // width
    while True:
        ys = [y0] + [0] * nwords; g.state = y0
        for j in range(nwords): ys[j + 1] = g.next_raw()
        Y = sum(ys[j] << (width * j) for j in range(nwords)); y0 = ys[nwords]
        qQ = q * Q; top = 1 << 1023
        N = -(-top // qQ) + (top * Y) // (qQ << 1024)
        if N % 2 == 1: N += 1
        k = 0
        while True:
            p = qQ * (N + k) + 1
            if p > (1 << 1024): break
            if pow(2, qQ * (N + k), p) == 1 and pow(2, q * (N + k), p) != 1: return p, q, y0
            k += 2


def t3_accounting():
    from cypari import pari
    try:
        pari.allocatemem(1 << 30)
    except Exception:
        pass
    out = {}
    # c = 0x123
    prev_c = json.load(open(os.path.join(HERE, "..", "results", "sweep_c.json")))
    rows = prev_c["rows"]; r4 = [r for r in rows if r[1] == 3]; r8 = [r for r in rows if r[2] == 3]
    rank4 = next(i + 1 for i, r in enumerate(r4) if r[0] == 0x123); rank8 = next(i + 1 for i, r in enumerate(r8) if r[0] == 0x123)
    hexrun = [int("1" * 0 + "".join(str(d) for d in range(1, k + 1)), 16) for k in range(1, 7)]
    out["choice_c_0x123"] = {"bits": 9, "O1_mod4": f"rank {rank4} of {len(r4)}", "O2_mod8": f"rank {rank8} of {len(r8)} (exploratory)",
                             "O3_hexrun": f"rank {hexrun.index(0x123) + 1} of {len(hexrun)} ({[hex(h) for h in hexrun]})",
                             "O4_integers": "rank 291", "O5_ascii": "no (0x01 0x23 not printable)", "O6_date": "291 = 29/1 (d/m) or 2/91 (invalid): ambiguous, no gain",
                             "orderings": 6, "search_bits": math.log2(6), "verdict": "accounting-only; rank 1 under none of the 6 orderings"}
    prev_x = json.load(open(os.path.join(HERE, "..", "results", "sweep_x0.json")))["rows"]
    rx4 = [r for r in prev_x if r[1] == 3]; rankx = next(i + 1 for i, r in enumerate(rx4) if r[0] == 3)
    out["choice_x0_3"] = {"bits": 2, "O1_mod4": f"rank {rankx} of {len(rx4)}", "O2_integers": "rank 3", "O3_smallest_ge_2": "rank 2", "orderings": 3,
                          "search_bits": math.log2(3), "verdict": "accounting-only; residual 1-2 bits"}
    # b = 166 (CryptoPro-A) from the SEA run
    sea = []
    for part in ("part1", "part2"):
        sea += json.load(open(os.path.join(RES, f"sea_b166_{part}.json")))["rows"]
    primes = [r["b"] for r in sea if r["status"] == "prime_order"]
    out["choice_b_166"] = {"bits": 8, "O1_smallest_prime_order": f"rank {primes.index(166) + 1 if 166 in primes else None} of {len(primes)} prime-order b in [1,166]",
                           "b_prime_order": primes, "rows": len(sea), "statuses": {s: sum(1 for r in sea if r["status"] == s) for s in set(r["status"] for r in sea)},
                           "orderings": 1, "search_bits": 0.0, "verdict": "DiSSECT claim re-verified by SEA with early abort" if primes == [166] else "DiSSECT claim NOT reproduced"}
    # b = 32858 (CryptoPro-C): partial / full SEA sweep if present
    rows_c, done, counts = [], 0, {}
    for part in ("part1", "part2"):
        pth = os.path.join(RES, f"sea_b32858_{part}.json")
        if os.path.exists(pth):
            j = json.load(open(pth)); rows_c += j["prime_or_composite_rows"]; done += j["done_through"] - j["range"][0] + 1
            for k, v in j["counts"].items(): counts[k] = counts.get(k, 0) + v
    primes_c = sorted(r["b"] for r in rows_c if r["status"] == "prime_order")
    out["choice_b_32858"] = {"bits": 15, "O1_smallest_prime_order": (f"rank {primes_c.index(32858) + 1} of {len(primes_c)}" if 32858 in primes_c else f"not reached (b swept: {done} of 32858)"),
                             "b_swept": done, "counts": counts, "prime_order_b_below": [b for b in primes_c if b < 32858][:100],
                             "O2_readings": "0x805A: not ASCII, not a date", "orderings": 2, "search_bits": 1.0}
    # p = 2^256 - 617
    p = 2 ** 256 - 617; k = 0; x = 2 ** 256; ranks = {}
    k4 = 0
    while True:
        x = int(pari.precprime(x - 1)); k += 1
        if x % 4 == 3: k4 += 1
        if x == p: ranks = {"O1_kth_prime_below_2^256": k, "O2_kth_prime_3mod4": k4}; break
        if k > 100: break
    out["choice_p_617"] = {"bits": 10, **ranks, "orderings": 2, "search_bits": 1.0}
    # x = 3 for 512-paramSetA
    ec = {s["name"]: s for s in json.load(open(os.path.join(HERE, "..", "gost_ec_params.json")))["param_sets"]}
    s = ec["id-tc26-gost-3410-12-512-paramSetA"]; P, A, B, Q = (int(s[k], 16) for k in ("p", "a", "b", "q"))
    E = pari.ellinit([A, B], P); sq, ordq = [], []
    for xx in range(1, 4):
        rhs = (xx ** 3 + A * xx + B) % P
        if pari.kronecker(rhs, P) == 1:
            sq.append(xx); y = int(pari.sqrt(pari.Mod(rhs, P)).lift())
            if str(pari.ellmul(E, [xx, y], Q)) == "[0]": ordq.append(xx)
    out["choice_x_3_512A"] = {"bits": 2, "x_with_square_rhs": sq, "x_with_order_q": ordq,
                              "O1": f"rank {sq.index(3) + 1} of {len(sq)}" if 3 in sq else "n/a", "O2": f"rank {ordq.index(3) + 1} of {len(ordq)}" if 3 in ordq else "n/a",
                              "orderings": 2, "search_bits": 1.0, "published_x": int(s["x"], 16)}
    return out


# ----------------------------------------------------------------------------- scoring
def score():
    man = json.load(open(os.path.join(RES, "manifest.json")))
    real = set(man["real"])
    nwin = {}
    out = {"preregistration_sha256": man["preregistration_sha256"], "date": "2026-12-25", "stages": {}}
    for stage in ("S", "D", "F"):
        hits, summary = [], []
        for fn in sorted(os.listdir(RES)):
            if fn.startswith(f"stage{stage}") and fn.endswith(".jsonl"):
                for line in open(os.path.join(RES, fn)):
                    j = json.loads(line)
                    (summary if "summary" in j else hits).append(j)
        real_hits = [h for h in hits if h["target"] in real]
        pl = {"S": man["planted_SD"], "D": man.get("planted_D", []), "F": man["planted_F"]}[stage]
        found = 0
        if stage == "S":      # the 16-bit GOST class was re-run alone (results/stageS_gost16_check.jsonl) because its 262 144
            chk = os.path.join(RES, "stageS_gost16_check.jsonl")   # redundant planted lines (every seed walks the whole 2^16 cycle) were de-duplicated in stageS_part2.jsonl
            if os.path.exists(chk):
                hits += [json.loads(l) for l in open(chk) if '"summary"' not in l]
        for p in pl:
            ok = [h for h in hits if h["target"] == p["id"] and h["gen"] == p["gen"] and (stage == "F" or (h["seed"] == p["seed"] and h["position"] == p["position"]))]
            if stage == "F": ok = [h for h in ok if h["matched_fields"] >= p["nf"] and h["e"] == p["e"] and h["rev"] == p["rev"]]
            found += bool(ok)
        null_hits = sum(1 for h in hits if h["target"].startswith("null" + stage) or (stage == "S" and h["target"].startswith("nullSD")))
        other = [h for h in hits if h["target"].startswith("planted") and not any(h["target"] == p["id"] and h["gen"] == p["gen"] for p in pl)]
        st = {"real_hits": real_hits, "summary": summary, "controls": {"planted_trials": len(pl), "planted_recovered": found, "null_trials": 1000, "null_hits": null_hits},
              "planted_hits_by_other_class": len(other)}
        if stage == "S":
            classes = sum(s["classes"] for s in summary); st["search_bits"] = math.log2(classes) + 16 + 16 + math.log2(summary[0]["windows"] if summary else 1)
            st["note"] = "windows counts every (target, f, e, rev, offset) window in the S/D file incl. controls; the real-target window count is smaller (see search_bits_real)"
        if stage == "D":
            st["search_bits"] = math.log2(summary[0]["streams"]) + math.log2(POSITIONS_D) + math.log2(summary[0]["windows"])
        if stage == "F":
            st["search_bits_48bit_rows_incl_controls"] = 48 + math.log2(summary[0]["tests"])
            # hypotheses about the REAL targets only: re-count the (generator, layout, offset) tests on the real-target file
            rf = os.path.join(HERE, "targets_F_real.txt")
            with open(rf, "w") as fp:
                fp.write("".join(l for l in open(os.path.join(HERE, "targets_F.txt")) if not (l.startswith("planted") or l.startswith("null"))))
            tr = [json.loads(l) for l in subprocess.run([BIN, rf, "F"], capture_output=True, text=True, check=True).stdout.splitlines()]
            tests_real = next(j["tests"] for j in tr if "summary" in j)
            st["tests_real"] = tests_real; st["search_bits_48bit_rows"] = 48 + math.log2(tests_real); st["search_bits_32bit_rows"] = 32 + math.log2(tests_real)
            st["real_hits_recount"] = [j for j in tr if "summary" not in j]
        out["stages"][stage] = st
    # real-target window count for the S/D search_bits (windows of real targets only)
    rt = {k: bytes.fromhex(v) for k, v in man["real"].items() if len(v) >= 16}
    nreal = sum((len(b) - 7) * (1 * 2 + 2 * 2 + 2 * 2) for b in rt.values())   # f=1: 1 e × 2 rev; f=2,4: 2 e × 2 rev
    for stage in ("S", "D"):
        st = out["stages"][stage]; s0 = st["summary"][0] if st["summary"] else None
        if s0:
            base = math.log2(sum(s["classes"] for s in st["summary"])) + 32 if stage == "S" else math.log2(s0["streams"]) + math.log2(POSITIONS_D)
            st["search_bits_real"] = base + math.log2(nreal); st["real_windows"] = nreal
    py = json.load(open(os.path.join(RES, "py_stage.json")))
    out["python_stages"] = py
    # verdict per target
    verdict = {}
    for tid in man["real"]:
        hs = [h for s in ("S", "D", "F") for h in out["stages"][s]["real_hits"] if h["target"] == tid]
        hs += [h for h in py["fingerprint_byte"]["hits"] if h["target"] == tid] + [h for h in py["gost_anyc"]["hits"] if h["target"] == tid]
        verdict[tid] = {"bits": 4 * len(man["real"][tid]), "hits_at_threshold": len(hs), "status": "negative" if not hs else "HIT: see hits"}
    out["verdict"] = verdict
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1)
    print(json.dumps({k: (v["controls"], len(v["real_hits"])) for k, v in out["stages"].items()}, indent=1))
    print(json.dumps(verdict, indent=1))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "build": build()
    elif cmd == "run-S": run_c(["targets_SD.txt", "S", "0", str(SEED_HI), str(POSITIONS_S), sys.argv[2], sys.argv[3]], sys.argv[4])
    elif cmd == "run-D": run_c(["targets_D.txt", "D", str(POSITIONS_D)], sys.argv[2])
    elif cmd == "run-F": run_c(["targets_F.txt", "F"], sys.argv[2])
    elif cmd == "run-py": py_stage(sys.argv[2])
    elif cmd == "score": score()
