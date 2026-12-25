"""sweep.py -- Phase 2a, the B-163 seed (phases/p2/b163/preregistration.yaml): build the target
files with their controls, run the pre-registered stages, score hits, write results.json.

  python sweep.py build                       # targets_*.txt (real + planted + null) and results/manifest.json
  python sweep.py run-S1a <lo> <hi>           # C stage S1a (small seeds) for class indices lo..hi, one JSONL per class (resumable)
  python sweep.py run-S1b <lo> <hi>           # C stage S1b (clock-window seeds) for the large-state classes lo..hi (resumable per interval)
  python sweep.py run-D                       # C stage D (documented unseeded streams)
  python sweep.py run-R                       # C stage R (the ten 1997-98 srand48 streams, S3)
  python sweep.py run-F2                      # C stage F2 (any state at every bit offset, S2) incl. the real-only recount
  python sweep.py run-X                       # C stage X (two-source mixes, S4)
  python sweep.py run-py <substage|all>       # Python stages: fl_small, d_py, f2_lattice, doubles, s5, obs (checkpointed in results/py_*.json)
  python sweep.py score                       # -> results.json
Inside the repo venv (`. .venv/bin/activate && . .venv/ca_env.sh`); the C binary is built by
`gcc -O2 -o <bin> sweep_core.c` and passed via SWEEP_BIN (default: SCRATCH/b163/sweep_core).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, ROOT)
RES = os.path.join(HERE, "results")
BIN = os.environ.get("SWEEP_BIN", "/tmp/claude-0/s/503358631545/scratchpad/b163/sweep_core")
PREREG_SHA256 = "b99d0936158a6d318912a96b359c0381faa63964fe632ae6985417a932916f70"   # frozen (research/b163.md §0)
SEED_HI, POS_S1A, POS_S1B, POS_D, POS_R, X_P = 1 << 16, 1 << 16, 1 << 10, 1 << 24, 1 << 20, 16
NBITS = 160

from gens.core.rand48 import Rand48, A_DEFAULT as R48_A, C_DEFAULT as R48_C, M as R48_M  # noqa: E402
from gens.core.lcg import RAND_TABLE, LCG  # noqa: E402
from gens.core.mt19937 import MT19937  # noqa: E402
from gens.core.cpython import CPythonRandom  # noqa: E402
from gens.core.bsd_random import BSDRandom  # noqa: E402
from gens.core.java import JavaRandom  # noqa: E402
from gens.core.pari import PariLCG  # noqa: E402
from gens.core.gmp import GmpLC2exp, GmpMT  # noqa: E402
from gens.core.freelip import ZRandom, MOD as FL_MOD, MULT as FL_MULT, DEFAULT_SEED as FL_DEFAULT, limbs_of  # noqa: E402
from gens.core.maple import MapleLCG  # noqa: E402
from seeds.runs import PRIME_RUNS, BINARY_RUNS  # noqa: E402

# ----------------------------------------------------------------------------- targets
CURVES = [("b163_seed", 163, "sect163r2"), ("b233_seed", 233, "sect233r1"), ("b283_seed", 283, "sect283r1"),
          ("b409_seed", 409, "sect409r1"), ("b571_seed", 571, "sect571r1")]


def real_targets() -> dict[str, bytes]:
    """The five B-curve seeds from data/params (rule 1): FIPS 186-2 copy, cross-checked by script
    against the NIST 1999 and FIPS 186-4 copies and SEC 2 v1/v2; refuses to continue on any mismatch."""
    nb = json.load(open(os.path.join(ROOT, "data", "params", "nist_binary.json")))
    sg = json.load(open(os.path.join(ROOT, "data", "params", "secg.json")))
    out = {}
    for tid, m, sect in CURVES:
        vals = {doc: nb[doc][str(m)]["curves"][f"B-{m}"]["seed"]["hex"] for doc in ("fips186-2", "nistrecur-1999", "fips186-4")}
        for doc in ("sec2-v1", "sec2-v2"):
            vals[doc] = sg[doc][sect]["seed"]["hex"]
        hexes = {int(v, 16) for v in vals.values()}
        if len(hexes) != 1:
            raise SystemExit(f"cross-check FAILED for {tid}: {vals}")
        v = hexes.pop()
        if v.bit_length() > NBITS:
            raise SystemExit(f"{tid} is not 160 bits")
        out[tid] = v.to_bytes(20, "big")
    return out


def known_runs():
    """The ten 1997-98 srand48 streams (seeds/runs.py; regression-tested in tests/)."""
    runs = []
    for r in PRIME_RUNS + BINARY_RUNS:
        runs.append({"label": r.label, "srand48_arg": r.srand48_arg, "unix_time": r.unix_time, "halved": r.halved_clock, "curves": dict(r.curves)})
    return runs


def other_seeds() -> dict[str, int]:
    """The 14 other NIST/X9.62 seeds (10 prime, 4 binary) as integers, from data/params."""
    out = {}
    def hx(v):
        return int(v["hex"] if isinstance(v, dict) else v, 16)
    np_ = json.load(open(os.path.join(ROOT, "data", "params", "nist_prime.json")))["fips186-2"]
    for c in ("P-192", "P-224", "P-256", "P-384", "P-521"):
        out[c] = hx(np_[c]["seed"])
    x9 = json.load(open(os.path.join(ROOT, "data", "params", "x962_examples.json")))["x962-1998-draft"]
    for c in ("prime192v2", "prime192v3", "prime239v1", "prime239v2", "prime239v3"):
        out[c] = hx(x9[c]["seed"])
    for tid, tb in real_targets().items():
        if tid != "b163_seed":
            out[tid] = int.from_bytes(tb, "big")
    assert len(out) == 14
    return out


# ----------------------------------------------------------------------------- C class table + Python ports
def c_classes(binpath=None) -> dict:
    """name -> (index, field bytes, width, has_default, f2, sext) from `sweep_core list`."""
    cl = {}
    for line in subprocess.run([binpath or BIN, "list"], capture_output=True, text=True, check=True).stdout.strip().splitlines():
        i, nm, f, w, d, f2, sx = line.split()
        cl[nm] = (int(i), int(f[2:]), int(w[2:]), d.endswith("1"), f2.endswith("1"), sx.endswith("1"))
    return cl


def sext64(v: int) -> int:
    return v if v < (1 << 31) else v + ((1 << 64) - (1 << 32))


R48_WINDOWS = {"lrand48": (17, 31), "mrand48": (16, 32), "mrand48_long64": (16, 32), "drand48_byte": (40, 8), "drand48_16": (32, 16),
               "lrand48_15top": (33, 15), "lrand48_lo16": (17, 16), "lrand48_lo15": (17, 15), "lrand48_lo8": (17, 8),
               "mrand48_lo16": (16, 16), "mrand48_lo8": (16, 8), "xsubi48": (0, 48)}
LCG_ROWS = {"ansi15": ("ansi_c", 16, 15), "bsd43_31": ("bsd43_rand", 0, 31), "msvc15": ("msvc", 16, 15), "borland15": ("borland_rand", 16, 15),
            "borland31": ("borland_lrand", 0, 31), "vax32": ("vax", 0, 32), "minstd0_31": ("minstd0", 0, 31), "minstd_31": ("minstd", 0, 31),
            "randu31": ("randu", 0, 31), "borosh32": ("borosh13", 0, 32)}


def _r48_window(g: Rand48, name: str):
    s, w = R48_WINDOWS[name.replace("_glibc0", "")]
    mask = (1 << w) - 1
    if name.startswith("mrand48_long64"):
        return lambda: sext64((g.next_raw() >> s) & mask)
    return lambda: (g.next_raw() >> s) & mask


def py_stream(name: str, seed: int):
    """next() -> field value, identical to the C class `name` seeded with `seed` (test_sweep.py)."""
    base = name.replace("_glibc0", "")
    if base in R48_WINDOWS:
        return _r48_window(Rand48(seed=seed), name)
    if name == "java_next32":
        j = JavaRandom(seed); return lambda: j.next_unsigned(32)
    if name in LCG_ROWS:
        row, sh, w = LCG_ROWS[name]; s = seed
        if name in ("randu31", "borosh32"): s = (2 * seed + 1) % RAND_TABLE[row].m
        if name in ("minstd0_31", "minstd_31") and s % RAND_TABLE[row].m == 0: s = 1
        g = RAND_TABLE[row].make(s); return lambda: (g.next_raw() >> sh) & ((1 << w) - 1)
    if name.startswith("delphi"):
        sh = {"delphi32": 0, "delphi16": 16, "delphi8": 24}[name]; st = [seed & 0xFFFFFFFF]
        def nxt():
            st[0] = (st[0] * 134775813 + 1) & 0xFFFFFFFF; return st[0] >> sh
        return nxt
    if name == "pari23_31":
        g = PariLCG(seed); return g.next_raw
    if name == "pari23_chunk16":
        g = PariLCG(seed); return lambda: (g.next_raw() >> 12) & 0xFFFF
    if name == "gmp_lc64":
        g = GmpLC2exp.for_size(32, seed); assert g.m2exp == 64; return g.chunk
    if name.startswith("mt19937"):
        g = MT19937(seed & 0xFFFFFFFF, seeding={"2002": "init_genrand", "1998": "sgenrand_1998", "1999": "init_1999"}[name[-4:]]); return g.next_raw
    if name == "cpython_mt":
        g = CPythonRandom(seed & 0xFFFFFFFF); return lambda: g.getrandbits(32)
    if name in ("glibc_random3", "bsd_random3"):
        g = BSDRandom(3, "glibc2" if name.startswith("glibc") else "bsd", seed & 0xFFFFFFFF); return g.next_raw
    if name in ("gmp2_glue_glibc3", "gmp2_glue_bsd3"):
        g = BSDRandom(3, "glibc2" if "glibc" in name else "bsd", seed & 0xFFFFFFFF)
        def glue():
            r1 = g.next_raw(); r2 = g.next_raw(); return (r1 ^ (r2 << 1)) & 0xFFFFFFFF
        return glue
    raise KeyError(name)


DEFAULTS = {"lrand48": 0x1234ABCD330E, "mrand48": 0x1234ABCD330E, "mrand48_long64": 0x1234ABCD330E, "drand48_byte": 0x1234ABCD330E,
            "drand48_16": 0x1234ABCD330E, "lrand48_15top": 0x1234ABCD330E, "lrand48_lo16": 0x1234ABCD330E, "lrand48_lo15": 0x1234ABCD330E,
            "lrand48_lo8": 0x1234ABCD330E, "mrand48_lo16": 0x1234ABCD330E, "mrand48_lo8": 0x1234ABCD330E,
            "lrand48_glibc0": 0, "mrand48_glibc0": 0, "mrand48_long64_glibc0": 0, "drand48_byte_glibc0": 0, "drand48_16_glibc0": 0,
            "ansi15": 1, "bsd43_31": 1, "msvc15": 1, "borland15": 1, "borland31": 1, "delphi32": 0, "delphi16": 0, "delphi8": 0,
            "vax32": 1, "minstd0_31": 1, "minstd_31": 1, "randu31": 1, "pari23_31": 1, "pari23_chunk16": 1, "borosh32": 1, "gmp_lc64": 0,
            "mt19937_2002": 5489, "mt19937_1998": 4357, "mt19937_1999": 4357, "glibc_random3": 1, "bsd_random3": 1,
            "gmp2_glue_glibc3": 1, "gmp2_glue_bsd3": 1}


def py_default_stream(name: str):
    base = name.replace("_glibc0", "")
    if base in R48_WINDOWS:
        return _r48_window(Rand48(state=DEFAULTS[name]), name)
    if name in ("randu31", "borosh32"):
        row, sh, w = LCG_ROWS[name]; g = RAND_TABLE[row].make(1); return lambda: g.next_raw()
    if name == "gmp_lc64":
        g = GmpLC2exp.for_size(32, 0); return g.chunk
    return py_stream(name, DEFAULTS[name])


# F2 rows mirrored from the C table (type, a, c, m, shift, width, field bits, sext); C is the reference, this is for planting
F2_ROWS = {"lrand48": (1, 17, 31, 32, 0), "mrand48": (1, 16, 32, 32, 0), "mrand48_long64": (1, 16, 32, 64, 1), "lrand48_lo16": (1, 17, 16, 16, 0),
           "lrand48_lo15": (1, 17, 15, 16, 0), "lrand48_lo8": (1, 17, 8, 8, 0), "mrand48_lo16": (1, 16, 16, 16, 0), "mrand48_lo8": (1, 16, 8, 8, 0),
           "xsubi48": (1, 0, 48, 48, 0),
           "ansi15": (0, 16, 15, 16, 0), "bsd43_31": (0, 0, 31, 32, 0), "msvc15": (0, 16, 15, 16, 0), "borland15": (0, 16, 15, 16, 0),
           "borland31": (0, 0, 31, 32, 0), "delphi32": (0, 0, 32, 32, 0), "delphi16": (0, 16, 16, 16, 0), "delphi8": (0, 24, 8, 8, 0),
           "vax32": (0, 0, 32, 32, 0), "minstd0_31": (0, 0, 31, 32, 0), "minstd_31": (0, 0, 31, 32, 0), "randu31": (0, 0, 31, 32, 0),
           "pari23_31": (0, 0, 31, 32, 0), "pari23_chunk16": (0, 12, 16, 16, 0), "borosh32": (0, 0, 32, 32, 0)}
LCG_PARAMS = {"ansi15": (1103515245, 12345, 1 << 32), "bsd43_31": (1103515245, 12345, 1 << 32), "msvc15": (214013, 2531011, 1 << 32),
              "borland15": (22695477, 1, 1 << 32), "borland31": (22695477, 1, 1 << 32), "delphi32": (134775813, 1, 1 << 32),
              "delphi16": (134775813, 1, 1 << 32), "delphi8": (134775813, 1, 1 << 32), "vax32": (69069, 1, 1 << 32),
              "minstd0_31": (16807, 0, (1 << 31) - 1), "minstd_31": (48271, 0, (1 << 31) - 1), "randu31": (65539, 0, 1 << 31),
              "pari23_31": (1000276549, 12347, 1 << 31), "pari23_chunk16": (1000276549, 12347, 1 << 31), "borosh32": (1812433253, 0, 1 << 32)}


def py_stream_state(name: str, state: int):
    """F2 planting: the window outputs of class `name` from an ARBITRARY state (not a seeding form)."""
    typ, s, w, fb, sx = F2_ROWS[name]
    mask = (1 << w) - 1
    if typ == 1:
        g = Rand48(state=state)
        if sx: return lambda: sext64((g.next_raw() >> s) & mask)
        return lambda: (g.next_raw() >> s) & mask
    a, c, m = LCG_PARAMS[name]; g = LCG(a, c, m, state % m)
    return lambda: (g.next_raw() >> s) & mask


def nf_min_for(fb: int, threshold: int = 64) -> int:
    return 1 + (threshold + fb - 1) // fb


def place_fields(bits: int, fields: list[int], o: int, fb: int) -> int:
    mask = (1 << fb) - 1
    for k, v in enumerate(fields):
        sh = NBITS - (o + (k + 1) * fb)
        bits = (bits & ~(mask << sh)) | ((v & mask) << sh)
    return bits


def bswap(v: int, nbytes: int) -> int:
    return int.from_bytes((v & ((1 << (8 * nbytes)) - 1)).to_bytes(nbytes, "little"), "big")


def plant_F2(name: str, rng: random.Random):
    typ, s, w, fb, sx = F2_ROWS[name]
    state = rng.randrange(R48_M) if typ == 1 else rng.randrange(LCG_PARAMS[name][2])
    nfm = nf_min_for(fb); o = rng.randrange(0, NBITS - fb * nfm + 1); nf = (NBITS - o) // fb
    e = rng.randrange(2) if fb >= 16 else 0; rev = rng.randrange(2)
    nxt = py_stream_state(name, state); fields = [nxt() for _ in range(nf)]
    if e: fields = [bswap(v, fb // 8) for v in fields]
    if rev: fields = fields[::-1]
    bits = place_fields(rng.getrandbits(NBITS), fields, o, fb)
    return bits.to_bytes(20, "big"), {"gen": name, "bitoff": o, "e": e, "rev": rev, "nf": nf, "state": state}


def plant_X(rng: random.Random, centre: int, hw: int):
    cls = rng.randrange(2); op = rng.randrange(3 if cls == 0 else 2)
    s1, s2 = rng.randrange(centre - hw, centre + hw + 1), rng.randrange(centre - hw, centre + hw + 1)
    p1, p2 = rng.randrange(X_P), rng.randrange(X_P)
    def outs(seed, p, n):
        g = Rand48(seed=seed); f = g.lrand48 if cls == 0 else g.byte
        for _ in range(p): f()
        return [f() for _ in range(n)]
    n = 5 if cls == 0 else 20
    u, v = outs(s1, p1, n), outs(s2, p2, n)
    if cls == 0:
        r = [(x ^ y) if op == 0 else ((x + y) & 0x7FFFFFFF) if op == 1 else ((x + y) & 0xFFFFFFFF) for x, y in zip(u, v)]
        tb = b"".join(x.to_bytes(4, "big") for x in r)
    else:
        r = [(x ^ y) if op == 0 else ((x + y) & 0xFF) for x, y in zip(u, v)]
        tb = bytes(r)
    return tb, {"class": "lrand48_words" if cls == 0 else "drand48_bytes", "op": op, "s1": s1, "s2": s2, "p1": p1, "p2": p2, "centre": centre}


def pack(fields, f, e, rev) -> bytes:
    fs = list(reversed(fields)) if rev else list(fields)
    return b"".join((v & ((1 << (8 * f)) - 1)).to_bytes(f, "little" if e else "big") for v in fs)


# ----------------------------------------------------------------------------- seed sets
def clock_intervals():
    """Union of floor(t/k), k = 1..16, over the padded 1997-98 window: list of (lo, hi_inclusive, ks)."""
    t0 = int(datetime(1997, 1, 1, tzinfo=timezone.utc).timestamp()) - 14 * 3600
    t1 = int(datetime(1999, 1, 1, tzinfo=timezone.utc).timestamp()) + 14 * 3600
    iv = sorted((t0 // k, (t1 - 1) // k, k) for k in range(1, 17))
    merged = []
    for a, b, k in iv:
        if merged and a <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], b); merged[-1][2].append(k)
        else:
            merged.append([a, b, [k]])
    return [(a, b, ks) for a, b, ks in merged], (t0, t1)


def x_centres():
    """S4 seed windows: each session under both clock readings."""
    out = []
    for r in known_runs():
        t = r["unix_time"]
        if r["halved"]:
            out.append((t // 2, 43200, f"{r['label']}-halved")); out.append((t, 86400, f"{r['label']}-raw"))
        else:
            out.append((t, 86400, f"{r['label']}-raw")); out.append((t // 2, 43200, f"{r['label']}-halved"))
    return out


# ----------------------------------------------------------------------------- build
def write_targets(path, d):
    with open(path, "w") as fp:
        for k, v in d.items(): fp.write(f"{k} {v.hex()}\n")


def build():
    rng = random.Random(20261225163)
    real = real_targets()
    os.makedirs(RES, exist_ok=True)
    cl = c_classes()
    s_classes = [n for n in cl if "glibc0" not in n and n != "xsubi48"]
    large = ["mt19937_2002", "mt19937_1998", "mt19937_1999", "cpython_mt", "glibc_random3", "bsd_random3", "gmp2_glue_glibc3", "gmp2_glue_bsd3"]
    ivs, (t0, t1) = clock_intervals()
    man = {"preregistration_sha256": hashlib.sha256(open(os.path.join(HERE, "preregistration.yaml"), "rb").read()).hexdigest(),
           "real": {k: v.hex() for k, v in real.items()}, "runs": known_runs(), "clock_window": [t0, t1], "clock_intervals": ivs,
           "x_centres": x_centres(), "classes": {k: list(v) for k, v in cl.items()}, "s1a_classes": s_classes, "s1b_classes": large}
    if man["preregistration_sha256"] != PREREG_SHA256:
        raise SystemExit("preregistration.yaml hash differs from the frozen one")

    def win_planted(stage, picker, n=100):
        d, meta = {}, []
        for i in range(n):
            name, seed, pos, nxt = picker()
            f = cl[name][1]; e = rng.randrange(2) if f > 1 else 0; rev = rng.randrange(2) if f < 8 else 0
            for _ in range(pos): nxt()
            k = 8 // f; fields = [nxt() for _ in range(k)]
            d[f"planted{stage}_{i}"] = pack(fields, f, e, rev)
            meta.append({"id": f"planted{stage}_{i}", "gen": name, "seed": seed, "position": pos, "f": f, "e": e, "rev": rev})
        for i in range(1000): d[f"null{stage}_{i}"] = rng.randbytes(8)
        return d, meta

    # S1a
    def pick_s1a():
        name = rng.choice(s_classes); seed, pos = rng.randrange(SEED_HI), rng.randrange(POS_S1A); return name, seed, pos, py_stream(name, seed)
    d, man["planted_S1a"] = win_planted("S1a", pick_s1a); write_targets(os.path.join(HERE, "targets_S1a.txt"), {**real, **d})
    # S1b
    def pick_s1b():
        name = rng.choice(large); lo, hi, ks = rng.choice(ivs); seed = rng.randrange(lo, hi + 1); pos = rng.randrange(POS_S1B)
        return name, seed, pos, py_stream(name, seed)
    d, man["planted_S1b"] = win_planted("S1b", pick_s1b); write_targets(os.path.join(HERE, "targets_S1b.txt"), {**real, **d})
    # D
    def pick_d():
        name = rng.choice(list(DEFAULTS)); pos = rng.randrange(1 << 16); return name, DEFAULTS[name], pos, py_default_stream(name)
    d, man["planted_D"] = win_planted("D", pick_d); write_targets(os.path.join(HERE, "targets_D.txt"), {**real, **d})
    # R
    runs = known_runs()
    def pick_r():
        r = rng.choice(runs); name = rng.choice(["lrand48", "mrand48", "drand48_byte"]); pos = rng.randrange(POS_R)
        return name, r["srand48_arg"], pos, py_stream(name, r["srand48_arg"])
    d, man["planted_R"] = win_planted("R", pick_r); write_targets(os.path.join(HERE, "targets_R.txt"), {**real, **d})
    # F2 (20-byte targets; the same null set is used by the Python lattice stage)
    ft, man["planted_F2"] = dict(real), []
    for name in F2_ROWS:
        for i in range(100):
            tb, meta = plant_F2(name, rng); tid = f"plantedF2_{name}_{i}"; ft[tid] = tb; meta["id"] = tid; man["planted_F2"].append(meta)
    nulls = {f"null20_{i}": rng.randbytes(20) for i in range(1000)}
    ft.update(nulls); write_targets(os.path.join(HERE, "targets_F2.txt"), ft)
    write_targets(os.path.join(HERE, "targets_F2_real.txt"), real)
    write_targets(os.path.join(HERE, "targets_null20.txt"), nulls)
    # X
    xt, man["planted_X"] = dict(real), []
    for i in range(100):
        c, hw, lab = rng.choice(man["x_centres"]); tb, meta = plant_X(rng, c, hw); tid = f"plantedX_{i}"; xt[tid] = tb
        meta.update({"id": tid, "hw": hw, "label": lab}); man["planted_X"].append(meta)
    write_targets(os.path.join(HERE, "targets_X_real.txt"), real)
    write_targets(os.path.join(HERE, "targets_X_planted.txt"), {k: v for k, v in xt.items() if k.startswith("planted")})
    write_targets(os.path.join(HERE, "targets_X_null.txt"), nulls)
    json.dump(man, open(os.path.join(RES, "manifest.json"), "w"), indent=1)
    print(f"targets built: real {len(real)}, F2 file {len(ft)}, intervals {len(ivs)} ({sum(b - a + 1 for a, b, _ in ivs)} clock seeds)")


# ----------------------------------------------------------------------------- C stages
def run_c_lines(args, binpath=None):
    out = subprocess.run([binpath or BIN] + args, capture_output=True, text=True, check=True).stdout
    return [json.loads(l) for l in out.splitlines() if l.startswith("{")]


def complete(path) -> bool:
    if not os.path.exists(path): return False
    lines = open(path).read().strip().splitlines()
    return bool(lines) and '"summary"' in lines[-1]


def run_c(args, out, label=""):
    if complete(out):
        print(f"skip {out} (complete)"); return
    t0 = time.time(); tmp = out + ".part"
    with open(tmp, "w") as fp:
        subprocess.run([BIN] + args, stdout=fp, check=True)
    os.replace(tmp, out)
    print(f"{label or args[:2]} -> {out} in {time.time() - t0:.0f} s", flush=True)


def run_S1a(lo, hi):
    cl = c_classes()
    for name, (idx, *_r) in cl.items():
        if idx < lo or idx > hi or "glibc0" in name or name == "xsubi48": continue
        run_c(["targets_S1a.txt", "S", "S1a", "0", str(SEED_HI), str(POS_S1A), str(idx), str(idx)], os.path.join(RES, f"S1a_{name}.jsonl"), f"S1a {name}")


def run_S1b(lo, hi):
    man = json.load(open(os.path.join(RES, "manifest.json"))); cl = c_classes()
    for name in man["s1b_classes"]:
        idx = cl[name][0]
        if idx < lo or idx > hi: continue
        for a, b, ks in man["clock_intervals"]:
            run_c(["targets_S1b.txt", "S", "S1b", str(a), str(b + 1), str(POS_S1B), str(idx), str(idx)],
                  os.path.join(RES, f"S1b_{name}_{a}.jsonl"), f"S1b {name} [{a},{b}] k={ks}")


def run_D():
    run_c(["targets_D.txt", "D", str(POS_D)], os.path.join(RES, "D.jsonl"), "D")


def run_R():
    args = [str(r["srand48_arg"]) for r in known_runs()]
    run_c(["targets_R.txt", "R", str(POS_R)] + args, os.path.join(RES, "R.jsonl"), "R")


def run_F2():
    run_c(["targets_F2.txt", "F2"], os.path.join(RES, "F2.jsonl"), "F2")
    run_c(["targets_F2_real.txt", "F2"], os.path.join(RES, "F2_real.jsonl"), "F2 real-only recount")


def run_X():
    man = json.load(open(os.path.join(RES, "manifest.json")))
    cargs = []
    for c, hw, lab in man["x_centres"]: cargs += [str(c), str(hw)]
    run_c(["targets_X_real.txt", "X", str(X_P)] + cargs, os.path.join(RES, "X_real.jsonl"), "X real")
    # planted: each against its own centre; null: 1000 targets against two centres (one raw, one halved)
    for i, p in enumerate(man["planted_X"]):
        out = os.path.join(RES, f"X_planted_{i}.jsonl")
        if complete(out): continue
        tf = os.path.join(RES, f"_xp_{i}.txt")
        with open(tf, "w") as fp:
            fp.write(open(os.path.join(HERE, "targets_X_planted.txt")).read().splitlines()[i] + "\n")
        run_c([tf, "X", str(X_P), str(p["centre"]), str(p["hw"])], out, f"X planted {i}")
        os.remove(tf)
    c0 = man["x_centres"][0]; c1 = man["x_centres"][1]
    run_c(["targets_X_null.txt", "X", str(X_P), str(c0[0]), str(c0[1]), str(c1[0]), str(c1[1])], os.path.join(RES, "X_null.jsonl"), "X null")


# ----------------------------------------------------------------------------- Python stages
def all_targets_F2():
    return {l.split()[0]: bytes.fromhex(l.split()[1]) for l in open(os.path.join(HERE, "targets_F2.txt"))}


def save_py(name, obj):
    json.dump(obj, open(os.path.join(RES, f"py_{name}.json"), "w"), indent=1)


def fl_concat_stream(nbits: int, seed: int | None):
    """FreeLIP: zrandomb-style concatenation of n = limbs_of(2^160-1)+1 limbs MSB-first, mod 2^160, at every stream position."""
    z = ZRandom(seed, nbits=nbits) if seed is not None else ZRandom(nbits=nbits)
    n = limbs_of((1 << NBITS) - 1, nbits) + 1
    mask = (1 << (nbits * n)) - 1; acc = 0
    for _ in range(n - 1): acc = ((acc << nbits) | z.limb()) & mask
    def nxt():
        nonlocal acc
        acc = ((acc << nbits) | z.limb()) & mask
        return acc & ((1 << NBITS) - 1)
    return nxt


def maple_stream(state: int = 1):
    """Maple <= 9.5 rand(2^160)(): 5 draws per call chained base 10^12, irem(., 2^160); at every start position."""
    g = MapleLCG(state); k = MapleLCG.draws_for_range(1 << NBITS); assert k == 5, k
    buf = [g.next_raw() for _ in range(k - 1)]
    def nxt():
        buf.append(g.next_raw()); del buf[0]
        t = 0
        for s in buf: t = t * (10 ** 12) + s
        return t % (1 << NBITS)
    return nxt


def py_fl_small(rng):
    """S1a for FreeLIP: seeds 0..2^12 x positions 0..2^12, three radices, 160-bit equality (stated reduction)."""
    real = real_targets(); vals = {int.from_bytes(v, "big"): k for k, v in real.items()}
    planted = []
    for i in range(100):
        nb = rng.choice((26, 30, 62)); seed = rng.randrange(1 << 12); pos = rng.randrange(1 << 12)
        nxt = fl_concat_stream(nb, seed)
        for _ in range(pos): nxt()
        v = nxt(); vals[v] = f"plantedFL_{i}"; planted.append({"id": f"plantedFL_{i}", "nbits": nb, "seed": seed, "position": pos})
    for i in range(1000): vals[rng.getrandbits(NBITS)] = f"nullFL_{i}"
    hits = []; t0 = time.time()
    for nb in (26, 30, 62):
        for seed in range(1 << 12):
            nxt = fl_concat_stream(nb, seed)
            for pos in range(1 << 12):
                v = nxt()
                if v in vals: hits.append({"nbits": nb, "seed": seed, "position": pos, "target": vals[v]})
    found = sum(1 for p in planted if any(h["target"] == p["id"] and h["nbits"] == p["nbits"] and h["seed"] == p["seed"] and h["position"] == p["position"] for h in hits))
    return {"hits": [h for h in hits if not h["target"].startswith(("planted", "null"))], "n_hypotheses": 3 * (1 << 24) * 5,
            "search_bits": math.log2(3 * (1 << 24) * 5), "controls": {"planted_trials": 100, "planted_recovered": found, "null_trials": 1000,
            "null_hits": sum(1 for h in hits if h["target"].startswith("null"))}, "wall_s": round(time.time() - t0, 1)}


def py_d(rng):
    """Stage D, Python streams: FreeLIP 7157891 (26/30/62) and Maple 1 (160-bit equality, 2^20 positions); GMP-MT 5489 and PARI xorgens 1 (64-bit windows, 2^22 words)."""
    real = real_targets(); out = {"streams": {}, "hits": []}
    vals = {int.from_bytes(v, "big"): k for k, v in real.items()}
    streams160 = {"freelip26_7157891": lambda: fl_concat_stream(26, None), "freelip30_7157891": lambda: fl_concat_stream(30, None),
                  "freelip62_7157891": lambda: fl_concat_stream(62, None), "maple_1": lambda: maple_stream(1)}
    planted = []
    for i in range(50):
        nm = rng.choice(list(streams160)); pos = rng.randrange(1 << 16); nxt = streams160[nm]()
        for _ in range(pos): nxt()
        vals[nxt()] = f"plantedDpy_{i}"; planted.append({"id": f"plantedDpy_{i}", "stream": nm, "position": pos})
    for i in range(1000): vals[rng.getrandbits(NBITS)] = f"nullDpy_{i}"
    hits = []; t0 = time.time()
    for nm, mk in streams160.items():
        nxt = mk()
        for pos in range(1 << 20):
            v = nxt()
            if v in vals: hits.append({"stream": nm, "position": pos, "target": vals[v]})
    # 64-bit window streams
    wins = {}
    for tid, tb in real.items():
        for f in (4, 8):
            for e in (0, 1):
                for rev in ((0, 1) if f == 4 else (0,)):
                    for off in range(len(tb) - 7):
                        w = tb[off:off + 8]; fs = [w[i:i + f] for i in range(0, 8, f)]
                        if rev: fs = fs[::-1]
                        key = 0
                        for x in fs: key = (key << (8 * f)) | int.from_bytes(x, "little" if e else "big")
                        wins.setdefault((f, key), []).append((tid, e, rev, off))
    def mt_words():
        g = GmpMT(); return g.next_raw
    from gens.core.pari import PariXorgens
    def xg_words():
        g = PariXorgens(1); return g.rand64
    streams64 = {"gmp_mt_5489": (4, mt_words), "pari_xorgens_1": (8, xg_words)}
    for i in range(50):
        nm = rng.choice(list(streams64)); f, mk = streams64[nm]; pos = rng.randrange(1 << 16); nxt = mk()
        for _ in range(pos): nxt()
        k = 8 // f; fields = [nxt() for _ in range(k)]; e = rng.randrange(2); rev = rng.randrange(2) if f == 4 else 0
        tb = pack(fields, f, e, rev); key = 0
        fs = [tb[i:i + f] for i in range(0, 8, f)]
        if rev: fs = fs[::-1]
        for x in fs: key = (key << (8 * f)) | int.from_bytes(x, "little" if e else "big")
        wins.setdefault((f, key), []).append((f"plantedDpy64_{i}", e, rev, 0)); planted.append({"id": f"plantedDpy64_{i}", "stream": nm, "position": pos})
    for i in range(1000):
        f = 4 if i % 2 == 0 else 8; key = rng.getrandbits(64); wins.setdefault((f, key), []).append((f"nullDpy64_{i}", 0, 0, 0))
    for nm, (f, mk) in streams64.items():
        nxt = mk(); k = 8 // f; sh = 8 * f; key = 0
        for _ in range(k - 1): key = (key << sh) | nxt()
        mask = (1 << 64) - 1
        for pos in range(1 << 22):
            key = ((key << sh) | nxt()) & mask
            for (tid, e, rev, off) in wins.get((f, key), ()):
                hits.append({"stream": nm, "position": pos, "target": tid, "e": e, "rev": rev, "off": off})
    found = sum(1 for p in planted if any(h["target"] == p["id"] and h["stream"] == p["stream"] and h["position"] == p["position"] for h in hits))
    out.update({"hits": [h for h in hits if not h["target"].startswith(("planted", "null"))],
                "n_hypotheses": 4 * (1 << 20) * 5 + 2 * (1 << 22) * 5 * 13 * 4,
                "controls": {"planted_trials": len(planted), "planted_recovered": found, "null_trials": 1000,
                             "null_hits": sum(1 for h in hits if h["target"].startswith("null"))}, "wall_s": round(time.time() - t0, 1)})
    out["search_bits"] = math.log2(out["n_hypotheses"])
    return out


LATTICE_WINDOWS = {   # name: (a, c, m, shift, width, field bits, byteswap?, threshold)
    "drand48_byte": (R48_A, R48_C, R48_M, 40, 8, 8, False, 64),
    "drand48_16": (R48_A, R48_C, R48_M, 32, 16, 16, True, 64),
    "lrand48_15top": (R48_A, R48_C, R48_M, 33, 15, 16, True, 64),
    "gmp_lc64": (0xBAECD515DAF0B49D, 1, 1 << 64, 32, 32, 32, True, 64),
    "freelip26": (FL_MULT, 0, FL_MOD, 0, 26, 26, False, 64),
    "freelip30": (FL_MULT, 0, FL_MOD, 0, 30, 30, False, 64),
    "freelip62": (FL_MULT, 0, FL_MOD, 0, 62, 62, False, 62),
}


def fields_at(bits: int, o: int, fb: int, nf: int, e: int, rev: int, w: int):
    out = []
    for k in range(nf):
        idx = nf - 1 - k if rev else k
        v = (bits >> (NBITS - o - (idx + 1) * fb)) & ((1 << fb) - 1)
        if e: v = bswap(v, fb // 8)
        if w < fb and (v >> w): return None
        out.append(v)
    return out


def lattice_scan(tb: bytes, name: str, LL):
    a, c, m, s, w, fb, bs, thr = LATTICE_WINDOWS[name]
    bits = int.from_bytes(tb, "big"); nfm = nf_min_for(fb, thr); hits = []; tests = 0
    pow2 = m & (m - 1) == 0; m_eff = (1 << (s + w)) if pow2 else m
    for e in ((0, 1) if bs else (0,)):
        for rev in (0, 1):
            for o in range(0, NBITS - fb * nfm + 1):
                nf = (NBITS - o) // fb; tests += 1
                fs = fields_at(bits, o, fb, nf, e, rev, w)
                if fs is None: continue
                r = LL.recover(a, c, m, fs[:min(nf, 10)], s, w, enum_bits=0)
                best, bst = 0, None
                for x0 in r.states:
                    x = x0 % m_eff; n = 1
                    while n < nf:
                        x = (a * x + c) % m_eff
                        if ((x >> s) & ((1 << w) - 1)) != fs[n]: break
                        n += 1
                    if n > best: best, bst = n, x0
                if best >= nfm:
                    hits.append({"gen": name, "bitoff": o, "e": e, "rev": rev, "matched_fields": best, "nf": nf, "state0": hex(bst), "match_bits": (best - 1) * w + best * (fb - w)})
    return hits, tests


FL_INV = pow(FL_MULT, -1, FL_MOD)


def fl_reconstruct(state0: int, w: int, o: int, nf: int, rev: int) -> int:
    """The 160-bit string a FreeLIP limb stream writes when the first FULL limb (generation order) is the low w
    bits of `state0`, the full limbs sit at bit offsets o, o+w, ..., and the partial limbs before/after them are
    the neighbouring states' limbs cut by the window (in-order: low o bits of the previous limb at the start,
    top bits of the next limb at the end; reversed order: mirrored)."""
    prev = (state0 * FL_INV) % FL_MOD
    gen = [prev & ((1 << w) - 1)]
    x = state0
    for _ in range(nf + 1):
        gen.append(x & ((1 << w) - 1)); x = (x * FL_MULT) % FL_MOD
    # gen[0] = g_{-1}, gen[1..nf] = g_0..g_{nf-1}, gen[nf+1] = g_nf
    if rev:
        order = [gen[nf + 1]] + [gen[nf - k] for k in range(nf)] + [gen[0]]     # string order: pre, idx 0..nf-1, post
    else:
        order = [gen[0]] + [gen[1 + k] for k in range(nf)] + [gen[nf + 1]]
    total = (nf + 2) * w
    big = 0
    for v in order: big = (big << w) | v
    # the string starts at bit (w - o) of `big` and is NBITS long
    start = w - o
    return (big >> (total - start - NBITS)) & ((1 << NBITS) - 1)


def fl_recover(fs: list[int], w: int, o: int, start_low: int, start_coef_pow: int, LL):
    """FreeLIP state from the full limbs (low w bits of X0*a^j) plus the low o bits of the limb that occupies the
    first o bits of the window (X0*a^start_coef_pow): Babai first, close-vector enumeration if Babai fails."""
    from solvers._lattice import HNPInstance
    cons = [(pow(FL_MULT, j, FL_MOD), fs[j], w) for j in range(len(fs))]
    if o >= 4:
        cons.append((pow(FL_MULT, start_coef_pow, FL_MOD), start_low, o))
    inst = HNPInstance(FL_MOD, FL_MOD.bit_length(), cons)
    cands = list(inst.babai_candidates())
    return inst, cands


def lattice_scan_fl(tb: bytes, name: str, LL):
    """FreeLIP any-state: for every alignment o in [0, w) and both limb orders, recover the state from the full
    limbs (+ the leading partial limb) by lattice and require the WHOLE 160-bit window, partial limbs included,
    to be the stream's (match_bits 160). Deviation from the pre-registered '(nf-1)*w >= 64' threshold, which the
    null control showed to be unsound for a 107-bit state (4 limbs = 104 bits < 107: every random target 'hit');
    alignments >= w are the same hypothesis at a state one limb later and are not repeated."""
    a, c, m, s, w, fb, bs, thr = LATTICE_WINDOWS[name]
    bits = int.from_bytes(tb, "big"); hits = []; tests = 0
    for rev in (0, 1):
        for o in range(0, w):
            nf = (NBITS - o) // fb; tests += 1
            fs = fields_at(bits, o, fb, nf, 0, rev, w)
            start_low = (bits >> (NBITS - o)) if o else 0          # the first o bits of the window = low o bits of that limb
            inst, cands = fl_recover(fs, w, o, start_low, nf if rev else -1, LL)
            found = [x for x in cands if fl_reconstruct(x, w, o, nf, rev) == bits]
            if not found:
                found = [x for x in inst.enum_candidates(max_solutions=1 << 12) if fl_reconstruct(x, w, o, nf, rev) == bits]
            for x0 in found:
                hits.append({"gen": name, "bitoff": o, "e": 0, "rev": rev, "matched_fields": nf, "nf": nf, "state0": hex(x0), "match_bits": NBITS, "full_window": True})
    return hits, tests


def plant_lattice_fl(name, rng):
    a, c, m, s, w, fb, bs, thr = LATTICE_WINDOWS[name]
    o = rng.randrange(0, w); nf = (NBITS - o) // fb; rev = rng.randrange(2)
    x0 = rng.randrange(1, m)
    bits = fl_reconstruct(x0, w, o, nf, rev)
    return bits.to_bytes(20, "big"), {"gen": name, "bitoff": o, "e": 0, "rev": rev, "nf": nf}


def plant_lattice(name, rng):
    a, c, m, s, w, fb, bs, thr = LATTICE_WINDOWS[name]
    nfm = nf_min_for(fb, thr); o = rng.randrange(0, NBITS - fb * nfm + 1); nf = (NBITS - o) // fb
    e = rng.randrange(2) if bs else 0; rev = rng.randrange(2); x = rng.randrange(m); fields = []
    for _ in range(nf):
        x = (a * x + c) % m; fields.append((x >> s) & ((1 << w) - 1))
    if e: fields = [bswap(v, fb // 8) for v in fields]
    if rev: fields = fields[::-1]
    bits = place_fields(rng.getrandbits(NBITS), fields, o, fb)
    return bits.to_bytes(20, "big"), {"gen": name, "bitoff": o, "e": e, "rev": rev, "nf": nf}


def py_f2_lattice(rng, only=None):
    from solvers import lcg_lattice as LL
    real = real_targets(); nulls = {l.split()[0]: bytes.fromhex(l.split()[1]) for l in open(os.path.join(HERE, "targets_null20.txt"))}
    out = {}
    for name in LATTICE_WINDOWS:
        if only and name != only: continue
        t0 = time.time(); hits = []; tests_real = 0
        scan, plant = (lattice_scan_fl, plant_lattice_fl) if name.startswith("freelip") else (lattice_scan, plant_lattice)
        for tid, tb in real.items():
            h, n = scan(tb, name, LL); tests_real += n; hits += [dict(target=tid, **x) for x in h]
        planted_ok = 0
        for i in range(100):
            tb, meta = plant(name, rng); h, _ = scan(tb, name, LL)
            if any(x["bitoff"] == meta["bitoff"] and x["e"] == meta["e"] and x["rev"] == meta["rev"] and x["matched_fields"] >= meta["nf"] for x in h): planted_ok += 1
        null_hits = 0
        for tid, tb in nulls.items():
            h, _ = scan(tb, name, LL); null_hits += len(h)
        sb = LATTICE_WINDOWS[name][2].bit_length() - (1 if LATTICE_WINDOWS[name][2] & (LATTICE_WINDOWS[name][2] - 1) == 0 else 0)
        out[name] = {"hits": hits, "tests_real": tests_real, "state_bits": sb, "search_bits": sb + math.log2(tests_real),
                     "threshold_bits": 160 if name.startswith("freelip") else LATTICE_WINDOWS[name][7],
                     "deviation_from_preregistration": ("hit = the whole 160-bit window (partial limbs included) reproduced from one state; the registered "
                                                        "'(nf-1)*w >= 64' threshold is unsound for a 107-bit state (first run: 51904 null hits at 26 bits)")
                     if name.startswith("freelip") else None,
                     "controls": {"planted_trials": 100, "planted_recovered": planted_ok, "null_trials": 1000, "null_hits": null_hits},
                     "wall_s": round(time.time() - t0, 1)}
        save_py(f"f2_lattice_{name}", out[name]); print(name, out[name]["controls"], len(hits), f"{out[name]['wall_s']} s", flush=True)
    return out


def double_scan(tb: bytes):
    """erand48/drand48 stored as IEEE doubles: two consecutive 8-byte doubles at byte offset 0..4, both endiannesses, both orders."""
    hits = []; tests = 0
    for off in range(0, len(tb) - 15):
        for e in (0, 1):
            for rev in (0, 1):
                tests += 1
                d0b, d1b = tb[off:off + 8], tb[off + 8:off + 16]
                if rev: d0b, d1b = d1b, d0b
                fmt = "<d" if e else ">d"
                try:
                    d0 = struct.unpack(fmt, d0b)[0]
                except struct.error:
                    continue
                if not (0.0 <= d0 < 1.0): continue
                x0f = d0 * float(R48_M)
                if x0f != int(x0f): continue
                x0 = int(x0f); x1 = (R48_A * x0 + R48_C) % R48_M
                if struct.pack(fmt, x1 / float(R48_M)) == d1b:
                    hits.append({"gen": "erand48_double", "off": off, "e": e, "rev": rev, "state0": hex(x0), "match_bits": 80})
    return hits, tests


def py_doubles(rng):
    real = real_targets(); nulls = {l.split()[0]: bytes.fromhex(l.split()[1]) for l in open(os.path.join(HERE, "targets_null20.txt"))}
    hits, tests = [], 0
    for tid, tb in real.items():
        h, n = double_scan(tb); tests += n; hits += [dict(target=tid, **x) for x in h]
    ok = 0
    for i in range(100):
        x0 = rng.randrange(R48_M); x1 = (R48_A * x0 + R48_C) % R48_M; off = rng.randrange(5); e = rng.randrange(2); rev = rng.randrange(2)
        fmt = "<d" if e else ">d"; pair = [struct.pack(fmt, x0 / float(R48_M)), struct.pack(fmt, x1 / float(R48_M))]
        if rev: pair = pair[::-1]
        tb = rng.randbytes(off) + pair[0] + pair[1] + rng.randbytes(4 - off)
        h, _ = double_scan(tb)
        if any(x["off"] == off and x["e"] == e and x["rev"] == rev for x in h): ok += 1
    nh = sum(len(double_scan(tb)[0]) for tb in nulls.values())
    return {"hits": hits, "tests_real": tests, "search_bits": 48 + math.log2(tests), "controls": {"planted_trials": 100, "planted_recovered": ok, "null_trials": 1000, "null_hits": nh}}


DICT = ["B-163", "B163", "b163", "NIST B-163", "sect163r2", "ansit163r2", "ansix9t2", "163", "2^163", "GF(2^163)", "t^163+t^7+t^6+t^3+1",
        "x^163+x^7+x^6+x^3+1", "x^163 + x^7 + x^6 + x^3 + 1", "163 7 6 3 0", "163,7,6,3,0", "K-163", "k163", "B-233", "B-283", "B-409", "B-571",
        "NIST", "NSA", "FIPS 186-2", "FIPS186-2", "X9.62", "ANSI X9.62", "X9.63", "IEEE P1363", "P1363", "SEED", "seed", "Seed", "random", "curve",
        "binary curve", "Koblitz", "pseudorandom curve", "pseudo-random curve", "elliptic curve", "elliptic", "EC", "ECDSA", "ECC", "DSS",
        "Jerry Solinas", "Solinas", "jasolin", "solinas", "Certicom", "certicom", "Minghua Qu", "MinghuaQu", "Scott Vanstone", "Vanstone",
        "Dan Johnson", "Johnson", "Alfred Menezes", "Menezes", "Gaithersburg", "Fort Meade", "NIST curves", "nist curves", "Recommended Elliptic Curves",
        "RECOMMENDED ELLIPTIC CURVES FOR FEDERAL GOVERNMENT USE", "1998", "1999", "04/17/98", "4/17/98", "April 17, 1998", "17 April 1998", "1998-04-17",
        "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "", "test", "Test", "TEST", "password", "secret", "abc", "a", "hello", "seed163",
        "B-163 seed", "b163seed", "seed for B-163", "degree 163", "m=163", "m = 163", "163-bit", "160", "SHA-1", "SHA1", "sha1"]


def s5_candidates(rng):
    """Returns {value: label} for every structured-seed hypothesis of S5 and the hypothesis count."""
    import hashlib as H
    cand = {}
    def add(v, lab):
        cand.setdefault(v, lab)
    for i in range(1 << 20):
        add(int.from_bytes(H.sha1(i.to_bytes(4, "big")).digest(), "big"), f"sha1(be32 {i})")
        add(int.from_bytes(H.sha1(i.to_bytes(4, "little")).digest(), "big"), f"sha1(le32 {i})")
        add(int.from_bytes(H.sha1(str(i).encode()).digest(), "big"), f"sha1(ascii {i})")
    seeds = other_seeds()
    for nm, s in seeds.items():
        for i in range(-16, 17):
            add(int.from_bytes(H.sha1(((s + i) % (1 << 160)).to_bytes(20, "big")).digest(), "big"), f"sha1({nm}{i:+d})")
        x = s
        for d in range(1, 5):
            x = int.from_bytes(H.sha1(x.to_bytes(20, "big")).digest(), "big"); add(x, f"sha1^{d}({nm})")
        for i in range(-(1 << 16), (1 << 16) + 1):
            add((s + i) % (1 << 160), f"{nm}{i:+d}")
    b163 = int.from_bytes(real_targets()["b163_seed"], "big"); x = b163
    for d in range(1, 5):
        x = int.from_bytes(H.sha1(x.to_bytes(20, "big")).digest(), "big"); add(x, f"sha1^{d}(b163)")
    for s in DICT:
        for v in (s, s + "\n", s.lower(), s.upper()):
            add(int.from_bytes(H.sha1(v.encode()).digest(), "big"), f"sha1({v!r})")
    for r in known_runs():
        for v in (r["srand48_arg"], r["unix_time"], r["unix_time"] // 2, 2 * r["unix_time"]):
            add(int.from_bytes(H.sha1(v.to_bytes(4, "big")).digest(), "big"), f"sha1(be32 {v})")
            add(int.from_bytes(H.sha1(v.to_bytes(4, "little")).digest(), "big"), f"sha1(le32 {v})")
            add(int.from_bytes(H.sha1(str(v).encode()).digest(), "big"), f"sha1(ascii {v})")
    return cand


def py_s5(rng):
    cand = s5_candidates(rng); real = real_targets(); hits = []
    for tid, tb in real.items():
        v = int.from_bytes(tb, "big")
        if v in cand: hits.append({"target": tid, "hypothesis": cand[v], "match_bits": 160})
    keys = list(cand); ok = sum(1 for _ in range(100) if rng.choice(keys) in cand)
    nh = sum(1 for _ in range(1000) if rng.getrandbits(NBITS) in cand)
    return {"hits": hits, "n_hypotheses": len(cand), "search_bits": math.log2(len(cand) * 5), "dictionary_size": len(DICT),
            "controls": {"planted_trials": 100, "planted_recovered": ok, "null_trials": 1000, "null_hits": nh}}


def py_obs():
    real = real_targets()
    return {tid: [int.from_bytes(tb[4 * i:4 * i + 4], "big") >> 31 for i in range(5)] for tid, tb in real.items()}


def run_py(sub):
    rng = random.Random(777163)
    todo = ["obs", "s5", "doubles", "fl_small", "d_py", "f2_lattice"] if sub == "all" else [sub]
    for name in todo:
        path = os.path.join(RES, f"py_{name}.json")
        if os.path.exists(path) and name != "f2_lattice":
            print(f"skip {name} (exists)"); continue
        t0 = time.time()
        if name == "obs": res = py_obs()
        elif name == "s5": res = py_s5(rng)
        elif name == "doubles": res = py_doubles(rng)
        elif name == "fl_small": res = py_fl_small(rng)
        elif name == "d_py": res = py_d(rng)
        elif name == "f2_lattice":
            res = {}
            for w in LATTICE_WINDOWS:
                p = os.path.join(RES, f"py_f2_lattice_{w}.json")
                res[w] = json.load(open(p)) if os.path.exists(p) else py_f2_lattice(rng, only=w)[w]
        elif name.startswith("f2_lattice_"):
            res = py_f2_lattice(rng, only=name[len("f2_lattice_"):]); continue
        else:
            raise SystemExit(name)
        if isinstance(res, dict) and "wall_s" not in res: res["wall_s"] = round(time.time() - t0, 1)
        save_py(name, res); print(name, "done", f"{time.time() - t0:.0f} s", flush=True)


# ----------------------------------------------------------------------------- scoring
def load_jsonl(prefix):
    hits, summ = [], []
    for fn in sorted(os.listdir(RES)):
        if fn.startswith(prefix) and fn.endswith(".jsonl"):
            for line in open(os.path.join(RES, fn)):
                if not line.startswith("{"): continue
                j = json.loads(line); (summ if "summary" in j else hits).append(j)
    return hits, summ


def score():
    man = json.load(open(os.path.join(RES, "manifest.json")))
    cur = hashlib.sha256(open(os.path.join(HERE, "preregistration.yaml"), "rb").read()).hexdigest()
    if cur != PREREG_SHA256 or man["preregistration_sha256"] != PREREG_SHA256:
        raise SystemExit("preregistration hash mismatch; refusing to score")
    real = set(man["real"]); out = {"preregistration_sha256": PREREG_SHA256, "date": "2026-12-25", "stages": {}, "siblings_expected": {}}
    real_windows = 5 * 13 * (2 + 4 + 4 + 2)
    # window stages
    for stage, prefix, pl_key, nullp in (("S1a", "S1a_", "planted_S1a", "nullS1a"), ("S1b", "S1b_", "planted_S1b", "nullS1b"), ("D", "D.", "planted_D", "nullD"), ("R", "R.", "planted_R", "nullR")):
        hits, summ = load_jsonl(prefix)
        pl = man[pl_key]
        found = sum(1 for p in pl if any(h["target"] == p["id"] and h["gen"] == p["gen"] and h["seed"] == p["seed"] and h["position"] == p["position"] for h in hits))
        null_hits = sum(1 for h in hits if h["target"].startswith(nullp))
        rh = [h for h in hits if h["target"] in real]
        st = {"real_hits": rh, "summaries": summ, "controls": {"planted_trials": len(pl), "planted_recovered": found, "null_trials": 1000, "null_hits": null_hits},
              "chunks_complete": len(summ)}
        if stage == "S1a":
            classes = len(summ); st["classes"] = classes; st["search_bits"] = math.log2(max(classes, 1)) + 16 + 16 + math.log2(real_windows)
            st["expected_chunks"] = len(man["s1a_classes"])
        elif stage == "S1b":
            seeds = sum(s["seeds"] for s in summ); nclass = len({s["seed_lo"] for s in summ}) and len(man["s1b_classes"])
            st["seeds_swept"] = seeds; st["search_bits"] = math.log2(max(nclass, 1)) + math.log2(max(seeds / max(nclass, 1), 1)) + 10 + math.log2(real_windows)
            st["expected_chunks"] = len(man["s1b_classes"]) * len(man["clock_intervals"])
        elif stage == "D":
            st["search_bits"] = math.log2(summ[0]["streams"] + 6) + 24 + math.log2(real_windows) if summ else None
        elif stage == "R":
            st["search_bits"] = math.log2(30) + 20 + math.log2(real_windows)
            exp = []
            for r in man["runs"]:
                for cname, idx in r["curves"].items():
                    if cname.startswith("B-"):
                        tid = f"b{cname[2:]}_seed"; pos = 5 * (idx - 1)
                        ok = any(h["target"] == tid and h["gen"] == "lrand48" and h["seed"] == r["srand48_arg"] and h["position"] == pos and h["matched_fields"] == 5 and h["e"] == 0 and h["rev"] == 0 for h in rh)
                        exp.append({"target": tid, "srand48_arg": r["srand48_arg"], "position": pos, "found": ok})
            out["siblings_expected"]["R"] = exp
            st["real_hits_unexpected"] = [h for h in rh if not any(h["target"] == x["target"] and h["seed"] == x["srand48_arg"] and h["gen"] == "lrand48" for x in exp)]
        out["stages"][stage] = st
    # F2 (C)
    hits, summ = load_jsonl("F2.")
    rh_, summ_real = load_jsonl("F2_real")
    pl = man["planted_F2"]
    per_class = {}
    for name in F2_ROWS:
        ps = [p for p in pl if p["gen"] == name]
        found = sum(1 for p in ps if any(h["target"] == p["id"] and h["gen"] == name and h["bitoff"] == p["bitoff"] and h["e"] == p["e"] and h["rev"] == p["rev"] and h["matched_fields"] >= p["nf"] for h in hits))
        nh = sum(1 for h in hits if h["target"].startswith("null20") and h["gen"] == name)
        s = next((x for x in summ_real if x.get("summary") == "F2class" and x["gen"] == name), None)
        per_class[name] = {"controls": {"planted_trials": len(ps), "planted_recovered": found, "null_trials": 1000, "null_hits": nh},
                           "tests_real": s["tests"] if s else None, "state_bits": s["state_bits"] if s else None,
                           "search_bits": (s["state_bits"] + math.log2(s["tests"])) if s else None}
    rh = [h for h in rh_ if h.get("stage") == "F2"]
    exp = [{"target": t, "found": any(h["target"] == t and h["gen"] == "lrand48" and h["bitoff"] == 0 and h["e"] == 0 and h["rev"] == 0 and h["matched_fields"] == 5 for h in rh)} for t in ("b233_seed", "b283_seed", "b409_seed", "b571_seed")]
    out["siblings_expected"]["F2"] = exp
    unexpected = [h for h in rh if not (h["target"] != "b163_seed" and h["gen"] == "lrand48" and h["bitoff"] == 0 and h["e"] == 0 and h["rev"] == 0)]
    # echoes of the sibling lrand48 words (the same stream seen through later word offsets or the other rand48 windows,
    # e.g. lrand48 at bit offset 32/64, mrand48 at bit offset 1, lrand48_lo16 ...) are expected too: listed separately, not scored
    r48_rows = {n for n, r in F2_ROWS.items() if r[0] == 1}
    echo = [h for h in unexpected if h["target"] != "b163_seed" and h["gen"] in r48_rows]
    unexpected = [h for h in unexpected if h not in echo]
    tests_real_48 = sum(c["tests_real"] or 0 for n, c in per_class.items() if c["state_bits"] == 48)
    out["stages"]["F2_C"] = {"per_class": per_class, "real_hits_all": rh, "sibling_echo_hits": echo, "real_hits_unexpected": unexpected,
                             "search_bits_48bit_rows": 48 + math.log2(tests_real_48) if tests_real_48 else None,
                             "search_bits_32bit_rows": 32 + math.log2(sum(c["tests_real"] or 0 for n, c in per_class.items() if c["state_bits"] == 32) or 1),
                             "search_bits_31bit_rows": 31 + math.log2(sum(c["tests_real"] or 0 for n, c in per_class.items() if c["state_bits"] == 31) or 1),
                             "summaries": summ}
    # X
    hits, summ = load_jsonl("X_real"); ph, _ = load_jsonl("X_planted_"); nh, _ = load_jsonl("X_null")
    pl = man["planted_X"]
    found = sum(1 for p in pl if any(h["target"] == p["id"] and h["class"] == p["class"] and h["op"] == p["op"] and {h["s1"], h["s2"]} == {p["s1"], p["s2"]} for h in ph))
    pairs = summ[0]["pairs_total"] if summ else 0
    out["stages"]["X"] = {"real_hits": [h for h in hits if h["target"] in real], "controls": {"planted_trials": len(pl), "planted_recovered": found, "null_trials": 1000, "null_hits": len([h for h in nh if h["target"].startswith("null")])},
                          "pairs_total": pairs, "search_bits": math.log2(pairs * 2.5 * 5) if pairs else None, "summaries": summ,
                          "note": "pairs_total = sum over centres and both classes of (entries)^2; x 2.5 ops on average x 5 targets"}
    # python stages
    py = {}
    for fn in sorted(os.listdir(RES)):
        if fn.startswith("py_") and fn.endswith(".json"):
            py[fn[3:-5]] = json.load(open(os.path.join(RES, fn)))
    out["python_stages"] = py
    # per-stage search_bits table and total
    sb = {"S1a": out["stages"]["S1a"].get("search_bits"), "S1b": out["stages"]["S1b"].get("search_bits"), "D": out["stages"]["D"].get("search_bits"),
          "R": out["stages"]["R"].get("search_bits"), "F2_C_48": out["stages"]["F2_C"]["search_bits_48bit_rows"], "F2_C_32": out["stages"]["F2_C"]["search_bits_32bit_rows"],
          "F2_C_31": out["stages"]["F2_C"]["search_bits_31bit_rows"], "X": out["stages"]["X"]["search_bits"]}
    for k, v in py.items():
        if k.startswith("f2_lattice_") and "search_bits" in v: sb[k] = v["search_bits"]
        elif k in ("s5", "doubles", "fl_small", "d_py") and "search_bits" in v: sb[k] = v["search_bits"]
    vals = [v for v in sb.values() if v is not None]
    out["search_bits_by_stage"] = sb
    out["search_bits_total_per_target"] = math.log2(sum(2 ** v for v in vals)) if vals else None
    # controls summary and verdict
    ctrl = {k: v["controls"] for k, v in out["stages"].items() if "controls" in v}
    for n, c in out["stages"]["F2_C"]["per_class"].items(): ctrl[f"F2_C_{n}"] = c["controls"]
    for k, v in py.items():
        if "controls" in v: ctrl[f"py_{k}"] = v["controls"]
    out["controls"] = ctrl
    bad = {k: c for k, c in ctrl.items() if c["planted_trials"] and (c["planted_recovered"] < 0.99 * c["planted_trials"] or c["null_hits"] > 0)}
    out["controls_failing"] = bad
    b163_hits = []
    for st, v in out["stages"].items():
        for h in (v.get("real_hits_unexpected") if "real_hits_unexpected" in v else v.get("real_hits", [])):
            if h["target"] == "b163_seed": b163_hits.append(dict(stage=st, **h))
    for k, v in py.items():
        for h in v.get("hits", []) if isinstance(v, dict) else []:
            if isinstance(h, dict) and h.get("target") == "b163_seed": b163_hits.append(dict(stage=k, **h))
    out["b163_hits_at_threshold"] = b163_hits
    out["verdict"] = {"b163_seed": "negative" if not b163_hits and not bad else ("HIT: see b163_hits_at_threshold" if b163_hits else "not-tested (controls failing)"),
                      "siblings_positive_controls": out["siblings_expected"]}
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1)
    print(json.dumps({"search_bits": sb, "total": out["search_bits_total_per_target"], "controls_failing": bad, "b163_hits": b163_hits, "siblings": out["siblings_expected"]}, indent=1))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "build": build()
    elif cmd == "run-S1a": run_S1a(int(sys.argv[2]), int(sys.argv[3]))
    elif cmd == "run-S1b": run_S1b(int(sys.argv[2]), int(sys.argv[3]))
    elif cmd == "run-D": run_D()
    elif cmd == "run-R": run_R()
    elif cmd == "run-F2": run_F2()
    elif cmd == "run-X": run_X()
    elif cmd == "run-py": run_py(sys.argv[2])
    elif cmd == "score": score()
    else: raise SystemExit(__doc__)
