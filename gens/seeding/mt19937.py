"""MT19937 seedings, from the sources named per function.

    sgenrand_1998(seed):   mt[0] = seed; mt[i] = 69069 * mt[i-1]            (mod 2^32)
                           -- Matsumoto-Nishimura 1998 mt19937int.c "sgenrand" (per GSL rng/mt.c mt_1998_set)
    init_1999(seed):       LCG x <- 69069 x + 1; mt[i] = (s & 0xffff0000) | ((LCG(s) & 0xffff0000) >> 16),
                           two LCG steps per word -- the October 1999 fix (GSL mt_1999_set)
    init_genrand_2002(seed): mt[0] = seed; mt[i] = 1812433253 * (mt[i-1] ^ (mt[i-1] >> 30)) + i
                           -- mt19937ar.c 2002 (GSL mt_set; CPython _randommodule.c init_genrand)
    init_by_array(key):    the 2002 array seeding with multipliers 1664525 / 1566083941 over
                           init_genrand(19650218) -- mt19937ar.c (CPython _randommodule.c init_by_array)
    cpython_key(n):        CPython's key for an int seed: 32-bit little-endian chunks of |n|
                           (_randommodule.c random_seed; 0 -> one zero word)
All return (mt[0..623], index) with index = N so the first draw twists.
"""

from __future__ import annotations

N = 624
MASK32 = 0xFFFFFFFF


def sgenrand_1998(seed: int):
    if seed == 0:
        seed = 4357                     # mt19937int.c default seed 4357 (GSL: "s == 0 -> 4357")
    mt = [seed & MASK32]
    for _ in range(1, N):
        mt.append((69069 * mt[-1]) & MASK32)
    return mt, N


def init_1999(seed: int):
    if seed == 0:
        seed = 4357
    s = seed & MASK32
    mt = []
    for _ in range(N):
        word = s & 0xFFFF0000
        s = (69069 * s + 1) & MASK32
        word |= (s & 0xFFFF0000) >> 16
        s = (69069 * s + 1) & MASK32
        mt.append(word)
    return mt, N


def init_genrand_2002(seed: int):
    mt = [seed & MASK32]
    for i in range(1, N):
        prev = mt[-1]
        mt.append((1812433253 * (prev ^ (prev >> 30)) + i) & MASK32)
    return mt, N


def init_by_array(key):
    key = [int(k) & MASK32 for k in key]
    mt, _ = init_genrand_2002(19650218)
    i, j = 1, 0
    klen = len(key)
    for _ in range(max(N, klen)):
        mt[i] = ((mt[i] ^ ((mt[i - 1] ^ (mt[i - 1] >> 30)) * 1664525)) + key[j] + j) & MASK32
        i += 1
        j += 1
        if i >= N:
            mt[0] = mt[N - 1]
            i = 1
        if j >= klen:
            j = 0
    for _ in range(N - 1):
        mt[i] = ((mt[i] ^ ((mt[i - 1] ^ (mt[i - 1] >> 30)) * 1566083941)) - i) & MASK32
        i += 1
        if i >= N:
            mt[0] = mt[N - 1]
            i = 1
    mt[0] = 0x80000000
    return mt, N


def cpython_key(n: int) -> list[int]:
    n = abs(int(n))
    if n == 0:
        return [0]
    key = []
    while n:
        key.append(n & MASK32)
        n >>= 32
    return key


def cpython_seed(n: int):
    """random.Random(n) for an int n (CPython 2.3+ / 3.x): init_by_array(cpython_key(n))."""
    return init_by_array(cpython_key(n))
