"""GMP seedings (gmp-6.3.0 rand/randmts.c, rand/randlc2x.c, fetched).

    randseed_lc(seed, m2exp):  state = seed mod 2^m2exp
    randseed_mt(seed):   seed1 = (seed mod (2^19937 - 20027)) + 2
                         r = seed1 ^ 0x40118124 mod (2^19937 - 20023)   (mangle_seed: left-to-right
                             square-and-multiply; the reduction only guarantees r < 2^19937)
                         mt[0] = bit 19936 of r ? 0x80000000 : 0; clear that bit
                         mt[1..623] = r as 32-bit little-endian words (zero-padded)
                         warm-up: WARM_UP = 2000 -> twist 3 times, index = 2000 % 624 = 128
The 2002 reference seedings (init_genrand/init_by_array) are NOT used by GMP;
its default (unseeded gmp_randinit_mt / gmp_randinit_default) is the table
default_state[] in randmt.c == randseed_mt(DEFAULT_SEED 5489) (checked in test_vectors).
"""

from __future__ import annotations

MOD_SEED = (1 << 19937) - 20027
MOD_POW = (1 << 19937) - 20023
EXP = 0x40118124
WARM_UP = 2000
N = 624


def mangle_seed(seed1: int) -> int:
    """seed1^EXP by the exact square-and-multiply loop of randmts.c, with its
    partial reduction (result < 2^19937 but possibly >= MOD_POW)."""
    r = seed1
    b = seed1
    e = EXP
    bit = 0x20000000

    def reduce(r):
        while True:
            t = r >> 19937
            if t == 0:
                return r
            r = (r & ((1 << 19937) - 1)) + t * 20023

    while True:
        r = r * r
        r = reduce(r)
        if e & bit:
            e ^= bit
            r = r * b
            r = reduce(r)
        bit >>= 1
        if bit == 0:
            break
    return r


def randseed_mt(seed: int):
    """Returns (mt[0..623], index) ready for gens.core.mt19937.MT19937.set_state."""
    seed1 = (int(seed) % MOD_SEED) + 2
    r = mangle_seed(seed1)
    mt = [0] * N
    mt[0] = 0x80000000 if (r >> 19936) & 1 else 0
    r &= ~(1 << 19936)
    for i in range(1, N):
        mt[i] = (r >> (32 * (i - 1))) & 0xFFFFFFFF
    from gens.core.mt19937 import twist
    for _ in range(WARM_UP // N):
        twist(mt)
    return mt, WARM_UP % N


def randseed_lc(seed: int, m2exp: int) -> int:
    return int(seed) % (1 << m2exp)
