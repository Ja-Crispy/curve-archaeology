"""BSD `random()`: the additive-feedback generator in its three srandom() forms
and four table sizes (plus TYPE_0, which is a plain LCG).

Sources (fetched): 4.3BSD usr/src/lib/libc/gen/random.c (1983 Berkeley) and
glibc stdlib/random_r.c + random.c; GSL rng/random.c (the libc5 form).

Table types (bytes of state -> degree, separation):
    TYPE_0:   8 bytes  -> LCG  x = (1103515245 x + 12345) & 0x7fffffff
    TYPE_1:  32 bytes  -> deg 7,  sep 3
    TYPE_2:  64 bytes  -> deg 15, sep 1
    TYPE_3: 128 bytes  -> deg 31, sep 3   (the default; glibc rand() == random())
    TYPE_4: 256 bytes  -> deg 63, sep 1

srandom(seed) fills state[0] = seed and state[i] = f(state[i-1]) with
    bsd:     1103515245 * x + 12345         (mod 2^32)   4.3BSD, SunOS, BSD/OS, old FreeBSD/NetBSD
    libc5:   1103515145 * x + 12345         (mod 2^32)   Linux libc5 (typo'd multiplier) [FS GSL]
    glibc2:  16807 * x mod (2^31 - 1)       (Schrage)    glibc 2.x; seed 0 -> 1
then fptr = &state[sep], rptr = &state[0], and discards 10*deg outputs.
random(): *fptr += *rptr (mod 2^32); out = (*fptr >> 1) & 0x7fffffff; advance both.

Unseeded default: the compiled-in randtbl of each libc == srandom(1) on that
libc (the 4.3BSD and glibc tables are in gens/vectors/parsed_sources.json and
test_vectors.py regenerates both from srandom(1)).
"""

from __future__ import annotations

from gens.seeding.bsd_random import fill_table, INIT_FORMS

TYPES = {  # type -> (degree, separation, bytes)
    0: (0, 0, 8),
    1: (7, 3, 32),
    2: (15, 1, 64),
    3: (31, 3, 128),
    4: (63, 1, 256),
}
MASK32 = 0xFFFFFFFF


def type_for_bytes(n: int) -> int:
    """initstate() break points: BREAK_0..4 = 8, 32, 64, 128, 256."""
    if n < 8:
        raise ValueError("not enough state")
    if n < 32:
        return 0
    if n < 64:
        return 1
    if n < 128:
        return 2
    if n < 256:
        return 3
    return 4


class BSDRandom:
    """random()/srandom() with a chosen table type and srandom() form."""

    __slots__ = ("type", "deg", "sep", "init", "state", "f", "r")

    def __init__(self, rand_type: int = 3, init: str = "bsd", seed: int | None = 1):
        if init not in INIT_FORMS:
            raise ValueError(f"init must be one of {sorted(INIT_FORMS)}")
        self.type = rand_type
        self.deg, self.sep, _ = TYPES[rand_type]
        self.init = init
        self.state = [0] * max(self.deg, 1)
        self.f = self.r = 0
        if seed is not None:
            self.seed(seed)

    # -- seeding ------------------------------------------------------------
    def seed(self, x: int) -> None:
        """srandom(x). glibc substitutes 1 for seed 0 (all types); 4.3BSD does not."""
        x &= MASK32
        if self.init == "glibc2" and x == 0:
            x = 1
        if self.type == 0:
            self.state = [x]
            return
        self.state = fill_table(x, self.deg, self.init)
        self.f, self.r = self.sep, 0
        for _ in range(10 * self.deg):
            self.next_raw()

    srandom = seed

    def set_table(self, words, f: int | None = None, r: int = 0) -> None:
        """setstate(): install a table directly (words are 32-bit)."""
        self.state = [w & MASK32 for w in words]
        self.deg = len(self.state)
        self.r = r
        self.f = (r + self.sep) % self.deg if f is None else f

    # -- core -------------------------------------------------------------------
    def next_raw(self) -> int:
        """random(): a 31-bit value."""
        if self.type == 0:
            self.state[0] = (self.state[0] * 1103515245 + 12345) & 0x7FFFFFFF
            return self.state[0]
        st = self.state
        v = (st[self.f] + st[self.r]) & MASK32
        st[self.f] = v
        self.f += 1
        if self.f >= self.deg:
            self.f = 0
            self.r += 1
        else:
            self.r += 1
            if self.r >= self.deg:
                self.r = 0
        return v >> 1

    random = next_raw
    next = next_raw

    def words(self, n: int) -> list[int]:
        return [self.next_raw() for _ in range(n)]


def default_table(init: str = "bsd") -> list[int]:
    """The table a libc compiles in: srandom(1) on TYPE_3, as 32-bit words
    (state[0..30] after the 310 discards; pointer positions rptr=0, fptr=3)."""
    g = BSDRandom(3, init, 1)
    assert g.r == 0 and g.f == 3
    return list(g.state)
