"""GMP random states in three eras (sources fetched: gmp-2.0.2, gmp-3.1.1, gmp-4.1.4, gmp-6.3.0).

Era 1 -- GMP 1.x/2.x (1991-1999): no random state; mpz_random() fills limbs
    from the libc generator through urandom() (consumers.gmp.mpz_random_glue):
    random() on BSD/Linux, mrand48() on SVR4/HP-UX. Use with core.bsd_random /
    core.rand48 as the word source.
Era 2 -- GMP 3.0 (2000) .. 4.1.4 (2004): gmp_randinit_default = lc_2exp_size(32):
    X <- a X + c mod 2^m2exp, output = top m2exp/2 bits per step, with the
    size table of randlc2s.c (identical hex/decimal values in 3.1.1 and 6.3.0;
    size 32 -> m2exp 64, a = 0xBAECD515DAF0B49D, c = 1). Seed via gmp_randseed(_ui):
    state = seed mod 2^m2exp (seed 0 allowed: the first output is c's top half).
Era 3 -- GMP 4.2 (2006) onward: gmp_randinit_default = Mersenne Twister with
    GMP's own randseed_mt (seeding.gmp), default (unseeded) table = seed 5489.

Vectors: gens/vectors/gmp_runtime.json (libgmp 6.3.0, via gens/ref/gmp_ref.c)
and gmpy2 in runtime_python_pari_gmpy2.json.
"""

from __future__ import annotations

import json
import os

from gens.consumers.gmp import urandomb_lc, urandomb_mt, urandomm
from gens.core.mt19937 import MT19937
from gens.seeding.gmp import randseed_mt, randseed_lc

_VEC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vectors", "parsed_sources.json")


def lc_scheme_table() -> list[dict]:
    """The randlc2s.c table (m2exp, a, c), parsed from the fetched source by gens/ref/parse_sources.py."""
    with open(_VEC) as f:
        d = json.load(f)
    return [{"m2exp": r["m2exp"], "a": int(r["a_hex"], 16), "c": r["c"]} for r in d["gmp_lc_scheme_630"]["value"]]


def lc_scheme_for_size(size: int) -> dict:
    """gmp_randinit_lc_2exp_size: the first scheme with m2exp/2 >= size."""
    for r in lc_scheme_table():
        if r["m2exp"] // 2 >= size:
            return r
    raise ValueError(f"no LC scheme for size {size}")


class GmpLC2exp:
    """gmp_randinit_lc_2exp(a, c, m2exp)."""

    __slots__ = ("a", "c", "m2exp", "state")

    def __init__(self, a: int, c: int, m2exp: int, seed: int = 0):
        self.a, self.c, self.m2exp = a, c, m2exp
        self.state = randseed_lc(seed, m2exp)

    @classmethod
    def for_size(cls, size: int, seed: int = 0) -> "GmpLC2exp":
        r = lc_scheme_for_size(size)
        return cls(r["a"], r["c"], r["m2exp"], seed)

    def seed(self, s: int) -> None:
        self.state = randseed_lc(s, self.m2exp)

    def next_raw(self) -> int:
        self.state = (self.a * self.state + self.c) % (1 << self.m2exp)
        return self.state

    def chunk(self) -> int:
        """One output chunk: the top m2exp/2 bits of the new state."""
        return self.next_raw() >> (self.m2exp - self.m2exp // 2)

    def urandomb(self, nbits: int) -> int:
        return urandomb_lc(self, nbits)

    def urandomm(self, n: int) -> int:
        return urandomm(self.urandomb, n)


class GmpMT(MT19937):
    """gmp_randinit_mt / gmp_randinit_default (GMP >= 4.2) with GMP's seeding."""

    __slots__ = ()

    DEFAULT_SEED = 5489

    def __init__(self, seed: int | None = None):
        super().__init__(None)
        self.seed(self.DEFAULT_SEED if seed is None else seed)

    def seed(self, s: int) -> None:
        self.mt, self.index = randseed_mt(s)

    def urandomb(self, nbits: int) -> int:
        return urandomb_mt(self, nbits)

    def urandomm(self, n: int) -> int:
        return urandomm(self.urandomb, n)
