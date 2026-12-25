"""Bit-exactness of the C stream classes in sweep_core.c against the verified gens/ Python
ports (rule 4: the Python ports carry the two vectors each; the C must reproduce them), plus
the [FS] Delphi rows against an independent Python transcription of the documented recurrence.
Run:  python phases/p5/siblings/test_sweep.py [path/to/sweep_core]   (exit non-zero on failure)
"""
import os, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
from gens.core.rand48 import Rand48 as _R48  # noqa: E402
from gens.core.lcg import RAND_TABLE, LCG  # noqa: E402
from gens.core.gost import GostLCG  # noqa: E402
from gens.core.mt19937 import MT19937  # noqa: E402
from gens.core.cpython import CPythonRandom  # noqa: E402
from gens.core.bsd_random import BSDRandom  # noqa: E402
from gens.core.java import JavaRandom  # noqa: E402

BIN = sys.argv[1] if len(sys.argv) > 1 else "/tmp/claude-0/s/503358631545/scratchpad/sweep_core"
SEEDS = [0, 1, 2, 7, 4357, 12345, 65535, 0xDEADBEEF]
N = 40


def c_stream(cls, seed, n=N):
    out = subprocess.run([BIN, "selftest", str(cls), str(seed), str(n)], capture_output=True, text=True, check=True).stdout.split()
    return out[0], [int(x) for x in out[1:]]


def r48(seed, kind):
    g = _R48(seed=seed)
    return [{"l": g.lrand48, "m": g.mrand48_unsigned, "b": g.byte}[kind]() for _ in range(N)]


def delphi_py(seed, shift, width):
    out, s = [], seed & 0xFFFFFFFF
    for _ in range(N):
        s = (s * 134775813 + 1) & 0xFFFFFFFF
        out.append((s >> shift) & ((1 << width) - 1))      # Random(2^k) = bits 63..32 of s * 2^k
    return out


def row(name, seed, out_fn):
    g = RAND_TABLE[name].make(seed)
    return [out_fn(g.next_raw()) for _ in range(N)]


def lcg(a, c, m, seed, shift=0, width=32):
    g = LCG(a, c, m, seed)
    return [(g.next_raw() >> shift) & ((1 << width) - 1) for _ in range(N)]


def mt(seed, seeding):
    g = MT19937(seed, seeding=seeding)
    return [g.next_raw() for _ in range(N)]


def expected(cls, name, seed):
    if name in ("lrand48", "lrand48_glibc0"): return r48(seed, "l")
    if name in ("mrand48", "mrand48_glibc0"): return r48(seed, "m")
    if name in ("drand48_byte", "drand48_byte_glibc0"): return r48(seed, "b")
    if name == "java_next32":
        j = JavaRandom(seed); return [j.next_unsigned(32) for _ in range(N)]
    if name == "ansi15": return row("ansi_c", seed, lambda x: (x >> 16) & 0x7FFF)
    if name == "bsd43_31": return row("bsd43_rand", seed, lambda x: x & 0x7FFFFFFF)
    if name == "msvc15": return row("msvc", seed, lambda x: (x >> 16) & 0x7FFF)
    if name == "borland15": return row("borland_rand", seed, lambda x: (x >> 16) & 0x7FFF)
    if name == "borland31": return row("borland_lrand", seed, lambda x: x & 0x7FFFFFFF)
    if name == "delphi32": return delphi_py(seed, 0, 32)
    if name == "delphi16": return delphi_py(seed, 16, 16)
    if name == "delphi8": return delphi_py(seed, 24, 8)
    if name == "vax32": return row("vax", seed, lambda x: x)
    if name == "minstd0_31": return row("minstd0", seed if seed % ((1 << 31) - 1) else 1, lambda x: x)
    if name == "minstd_31": return row("minstd", seed if seed % ((1 << 31) - 1) else 1, lambda x: x)
    if name == "randu31": return row("randu", (2 * seed + 1) % (1 << 31), lambda x: x)
    if name == "pari23_31": return lcg(1000276549, 12347, 1 << 31, seed, 0, 31)
    if name == "borosh32": return row("borosh13", (2 * seed + 1) % (1 << 32), lambda x: x)
    if name == "gost16_c0x123": g = GostLCG(seed, 0x123, 16); return g.words(N)
    if name == "gost32_c0x123": g = GostLCG(seed, 0x123, 32); return g.words(N)
    if name == "gost32_c1": g = GostLCG(seed, 1, 32); return g.words(N)
    if name == "gost32_c0": g = GostLCG(seed, 0, 32); return g.words(N)
    if name == "mt19937_2002": return mt(seed & 0xFFFFFFFF, "init_genrand")
    if name == "mt19937_1998": return mt(seed & 0xFFFFFFFF, "sgenrand_1998")
    if name == "mt19937_1999": return mt(seed & 0xFFFFFFFF, "init_1999")
    if name == "cpython_mt":
        g = CPythonRandom(seed & 0xFFFFFFFF); return [g.getrandbits(32) for _ in range(N)]
    if name == "glibc_random3": g = BSDRandom(3, "glibc2", seed & 0xFFFFFFFF); return g.words(N)
    if name == "bsd_random3": g = BSDRandom(3, "bsd", seed & 0xFFFFFFFF); return g.words(N)
    raise KeyError(name)


def main():
    classes = subprocess.run([BIN, "list"], capture_output=True, text=True, check=True).stdout.strip().splitlines()
    fails, checks = [], 0
    for line in classes:
        cls, name = int(line.split()[0]), line.split()[1]
        for seed in SEEDS:
            nm, got = c_stream(cls, seed)
            assert nm == name
            exp = expected(cls, name, seed)
            checks += 1
            if got != exp:
                fails.append((name, seed, got[:4], exp[:4]))
    # the PARI 2.3 LCG row of gens (core/pari.py) as a second reference for pari23_31
    from gens.core.pari import PariLCG
    for seed in SEEDS:
        g = PariLCG(seed); checks += 1
        if c_stream(19, seed)[1] != [g.next_raw() for _ in range(N)]:
            fails.append(("pari23_31/PariLCG", seed))
    print(f"{checks} checks, {len(fails)} failures")
    for f in fails:
        print("FAIL", f)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
