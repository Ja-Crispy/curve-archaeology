"""Generic linear congruential generators and the explicit `rand()` table.

    X <- (a * X + c) mod m

Every `rand()` variant is an explicit (a, c, m, output) row of RAND_TABLE,
with the source file it was read from (research/gens.md has URL + SHA-256).
Nothing here is "the" rand(): a 1990s program got whichever row its libc
shipped, and the rows differ in the bits they return, the modulus the state
really lives in, and the unseeded default (always 1 for rand()).

Rows (all state updates are mod 2^32 unless noted; `>>16 & 0x7fff` means
bits 16..30 of the NEW state):

  ansi_c       1103515245, 12345,  bits 16..30   C89 §4.10.2.2 portable example
                                                (the `next` variable is unsigned
                                                long; bits 16..30 of the low 32
                                                state bits are the same whether
                                                long is 32 or 64 bits)
  v7           same recurrence, `>>16 & 077777`  Research UNIX V7 libc/gen/rand.c
  watcom       same, `>>16 & 0x7FFF`             Open Watcom clib/math/c/rand.c
  bsd43_rand   same recurrence, `& 0x7fffffff`   4.3BSD compat-4.1/rand.c (full
                                                31-bit state; GSL "rand")
  msvc         214013, 2531011,  bits 16..30     Wine dlls/msvcrt/misc.c (which
                                                cites the algorithm used by MSVC)
  borland_rand 22695477, 1,      bits 16..30     [FS] Wikipedia LCG table only
  borland_lrand  same,           bits 0..30      [FS] (Borland lrand())
  minstd0      16807 * X mod (2^31 - 1)          Park-Miller 1988; C++ minstd_rand0;
                                                GSL "minstd"; FreeBSD do_rand core
  minstd       48271 * X mod (2^31 - 1)          C++11 minstd_rand
  freebsd12    FreeBSD 12 lib/libc/stdlib/rand.c do_rand: x = (ctx % 0x7ffffffe)
               + 1; x = 16807 x mod (2^31-1); x -= 1 (range transform around
               minstd0 so that seed 0 works)
  randu        65539 * X mod 2^31                IBM RANDU (GSL randu; [FS])
  vax          69069 * X + 1 mod 2^32            VMS MTH$RANDOM (GSL vax; [FS])
  borosh13     1812433253 * X mod 2^32           Borosh-Niederreiter (GSL borosh13)
  pari23       1000276549 * X + 12347 mod 2^31   PARI <= 2.3.x pari_rand31 (see core/pari.py)
  gost16       19381 * X + c mod 2^16            GOST R 34.10-94 (see core/gost.py)
  gost32       97781173 * X + c mod 2^32         GOST R 34.10-94 (see core/gost.py)

Era note: the 4.3BSD/SunOS `rand()` of a 1997 Unix box was the V7 15-bit form
on System V and the 31-bit form on BSD; glibc's rand() is random() TYPE_3
(core/bsd_random.py), not an LCG.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


class LCG:
    """A plain LCG. `output` maps the new state to the returned value."""

    __slots__ = ("a", "c", "m", "state", "output", "name")

    def __init__(self, a: int, c: int, m: int, state: int = 1,
                 output: Callable[[int], int] | None = None, name: str = "lcg"):
        self.a, self.c, self.m = a, c, m
        self.state = state % m
        self.output = output or (lambda x: x)
        self.name = name

    def seed(self, x: int) -> None:
        self.state = x % self.m

    def next_raw(self) -> int:
        self.state = (self.a * self.state + self.c) % self.m
        return self.state

    def next(self) -> int:
        return self.output(self.next_raw())

    def jump(self, steps: int) -> int:
        """Advance `steps` states in O(log steps) by composing affine maps."""
        if steps < 0:
            raise ValueError("steps must be non-negative")
        a_acc, c_acc = 1, 0
        a, c, m = self.a, self.c, self.m
        while steps:
            if steps & 1:
                a_acc, c_acc = (a_acc * a) % m, (c_acc * a + c) % m
            a, c = (a * a) % m, (c * a + c) % m
            steps >>= 1
        self.state = (a_acc * self.state + c_acc) % m
        return self.state

    def prev(self) -> int:
        """Step backwards (requires gcd(a, m) = 1)."""
        a_inv = pow(self.a, -1, self.m)
        self.state = (a_inv * (self.state - self.c)) % self.m
        return self.state


@dataclass(frozen=True)
class RandRow:
    name: str
    a: int
    c: int
    m: int
    output: Callable[[int], int]
    state_bits: int
    default_state: int
    era: str
    source: str

    def make(self, seed: int | None = None) -> LCG:
        g = LCG(self.a, self.c, self.m, self.default_state, self.output, self.name)
        if seed is not None:
            g.seed(seed)
        return g


def _bits16_30(x: int) -> int:
    return (x >> 16) & 0x7FFF


def _low31(x: int) -> int:
    return x & 0x7FFFFFFF


M31 = (1 << 31) - 1

RAND_TABLE: dict[str, RandRow] = {
    "ansi_c": RandRow("ansi_c", 1103515245, 12345, 1 << 32, _bits16_30, 32, 1,
                      "C89 §4.10.2.2 example; SysV/V7 libc; Watcom; Digital Mars",
                      "port70.net c89-draft.html §4.10.2.2 (fetched)"),
    "v7": RandRow("v7", 1103515245, 12345, 1 << 32, _bits16_30, 32, 1,
                  "Research UNIX V7 (1979) libc/gen/rand.c; System V",
                  "unix-history-repo Research-V7 usr/src/libc/gen/rand.c (fetched)"),
    "watcom": RandRow("watcom", 1103515245, 12345, 1 << 32, _bits16_30, 32, 1,
                      "Open Watcom (and Watcom C 10/11, 1990s DOS/OS2/NT)",
                      "open-watcom-v2 bld/clib/math/c/rand.c (fetched)"),
    "bsd43_rand": RandRow("bsd43_rand", 1103515245, 12345, 1 << 32, _low31, 31, 1,
                          "4.2/4.3BSD rand() (compat-4.1), SunOS 4, early FreeBSD/NetBSD",
                          "unix-history-repo BSD-4_3 usr/src/lib/libc/compat-4.1/rand.c (fetched); GSL rng/rand.c"),
    "msvc": RandRow("msvc", 214013, 2531011, 1 << 32, _bits16_30, 32, 1,
                    "Microsoft C / Visual C++ CRT rand()",
                    "wine dlls/msvcrt/misc.c (fetched)"),
    "borland_rand": RandRow("borland_rand", 22695477, 1, 1 << 32, _bits16_30, 32, 1,
                            "Borland C/C++ rand() (Turbo C++/BC++ 3-5, 1990s DOS/Windows)",
                            "[FS] en.wikipedia.org Linear_congruential_generator table (fetched); no primary source reachable"),
    "borland_lrand": RandRow("borland_lrand", 22695477, 1, 1 << 32, _low31, 32, 1,
                             "Borland C/C++ lrand()",
                             "[FS] en.wikipedia.org Linear_congruential_generator table (fetched)"),
    "minstd0": RandRow("minstd0", 16807, 0, M31, lambda x: x, 31, 1,
                       "Park-Miller 1988 minimal standard; Apple CarbonLib; C++ minstd_rand0; MATLAB v4 'seed'",
                       "GSL rng/minstd.c + rng/test.c (fetched); eel.is [rand.predef] (fetched)"),
    "minstd": RandRow("minstd", 48271, 0, M31, lambda x: x, 31, 1,
                      "C++11 std::minstd_rand", "eel.is [rand.predef] (fetched)"),
    "randu": RandRow("randu", 65539, 0, 1 << 31, lambda x: x, 31, 1,
                     "IBM System/360 RANDU (1960s-70s)", "GSL rng/randu.c + test.c (fetched); [FS] Wikipedia"),
    "vax": RandRow("vax", 69069, 1, 1 << 32, lambda x: x, 32, 1,
                   "VAX/VMS MTH$RANDOM; old glibc random TYPE_0 variants", "GSL rng/vax.c + test.c (fetched); [FS] Wikipedia"),
    "borosh13": RandRow("borosh13", 1812433253, 0, 1 << 32, lambda x: x, 32, 1,
                        "Borosh-Niederreiter 1983 (also the MT 2002 init multiplier)", "GSL rng/borosh13.c + test.c (fetched)"),
}


class FreeBSD12Rand:
    """FreeBSD 12 rand(): do_rand() is minstd0 wrapped in a +1/-1 range transform.

        x = (ctx % 0x7ffffffe) + 1;  x = 16807 x mod (2^31-1);  x -= 1;  ctx = x
    Unseeded ctx = 1. rand_r() is the same step on a caller-supplied ctx.
    Source: freebsd-src release/12.0.0 lib/libc/stdlib/rand.c (fetched).
    """

    __slots__ = ("state",)

    def __init__(self, state: int = 1):
        self.state = state & 0xFFFFFFFF

    def seed(self, x: int) -> None:
        self.state = x & 0xFFFFFFFF

    def next_raw(self) -> int:
        x = (self.state % 0x7FFFFFFE) + 1
        x = (16807 * x) % 0x7FFFFFFF
        x -= 1
        self.state = x
        return x

    next = next_raw


class GlibcRandR:
    """glibc rand_r(): three 1103515245/12345 mod 2^32 steps per call, output
    bits assembled as ((n1>>16)%2048)<<20 ^ ((n2>>16)%1024)<<10 ^ (n3>>16)%1024.
    Source: glibc stdlib/rand_r.c (fetched)."""

    __slots__ = ("state",)

    def __init__(self, state: int = 1):
        self.state = state & 0xFFFFFFFF

    def seed(self, x: int) -> None:
        self.state = x & 0xFFFFFFFF

    def _step(self) -> int:
        self.state = (self.state * 1103515245 + 12345) & 0xFFFFFFFF
        return self.state

    def next_raw(self) -> int:
        n = self._step()
        r = (n // 65536) % 2048
        n = self._step()
        r = (r << 10) ^ ((n // 65536) % 1024)
        n = self._step()
        r = (r << 10) ^ ((n // 65536) % 1024)
        return r

    next = next_raw
