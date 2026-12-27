"""MT19937 (Matsumoto-Nishimura) state update and tempering.

Constants from the fetched sources (GSL rng/mt.c; CPython _randommodule.c;
GMP rand/randmt.c): N = 624, M = 397, MATRIX_A 0x9908b0df, UPPER 0x80000000,
LOWER 0x7fffffff, tempering (>>11, <<7 & 0x9d2c5680, <<15 & 0xefc60000, >>18).
The three historical seedings live in gens.seeding.mt19937; the 2002 version is
verified against the authors' mt19937ar.out, the 1998/1999 versions against
the GSL test values (1000th output, seed 4357).
"""

from __future__ import annotations

from gens.seeding import mt19937 as seeding

N, M = 624, 397
MATRIX_A = 0x9908B0DF
UPPER, LOWER = 0x80000000, 0x7FFFFFFF
MASK32 = 0xFFFFFFFF


def temper(y: int) -> int:
    y ^= y >> 11
    y ^= (y << 7) & 0x9D2C5680
    y ^= (y << 15) & 0xEFC60000
    y ^= y >> 18
    return y & MASK32


def twist(mt: list[int]) -> None:
    for kk in range(N):
        y = (mt[kk] & UPPER) | (mt[(kk + 1) % N] & LOWER)
        v = mt[(kk + M) % N] ^ (y >> 1)
        if y & 1:
            v ^= MATRIX_A
        mt[kk] = v & MASK32


class MT19937:
    """seeding: 'sgenrand_1998' | 'init_1999' | 'init_genrand' (2002) | 'init_by_array' | 'cpython'."""

    __slots__ = ("mt", "index", "seeding")

    def __init__(self, seed=None, seeding: str = "init_genrand"):
        self.seeding = seeding
        self.mt, self.index = [0] * N, N
        if seed is not None:
            self.seed(seed)

    def seed(self, seed) -> None:
        f = {"sgenrand_1998": seeding.sgenrand_1998, "init_1999": seeding.init_1999,
             "init_genrand": seeding.init_genrand_2002, "init_by_array": seeding.init_by_array,
             "cpython": seeding.cpython_seed}[self.seeding]
        self.mt, self.index = f(seed)

    def set_state(self, mt, index: int) -> None:
        self.mt, self.index = [w & MASK32 for w in mt], index

    def next_raw(self) -> int:
        """genrand_int32()."""
        if self.index >= N:
            twist(self.mt)
            self.index = 0
        y = self.mt[self.index]
        self.index += 1
        return temper(y)

    genrand_int32 = next_raw
    next = next_raw

    def genrand_real2(self) -> float:
        """[0,1) with 32-bit resolution (mt19937ar.c)."""
        return self.next_raw() * (1.0 / 4294967296.0)

    def genrand_res53(self) -> float:
        """53-bit [0,1): (a >> 5) * 2^26 + (b >> 6), / 2^53 (mt19937ar.c; CPython random())."""
        a = self.next_raw() >> 5
        b = self.next_raw() >> 6
        return (a * 67108864.0 + b) * (1.0 / 9007199254740992.0)

    def words(self, n: int) -> list[int]:
        return [self.next_raw() for _ in range(n)]
