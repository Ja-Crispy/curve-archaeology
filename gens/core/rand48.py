"""The rand48 family, re-implemented from the C sources (not from any Python).

Sources (fetched, hashes in research/gens.md): illumos usr/src/lib/libc/port/
gen/drand48.c (the AT&T 1988 code: X0/X1/X2, A0/A1/A2, C, next(), the
lrand48/mrand48/drand48 slices, srand48/seed48/lcong48) and glibc stdlib/
drand48-iter.c, srand48_r.c, seed48_r.c, lcong48_r.c, erand48_r.c,
nrand48_r.c, jrand48_r.c.

    X <- (a * X + c) mod 2^48          a = 0x5DEECE66D, c = 0xB   (lcong48 can change both)

    drand48()/erand48()  -> X / 2^48         (glibc builds the IEEE double from the 48 bits
                                              directly; identical to X/2^48 since 48 < 53)
    lrand48()/nrand48()  -> X >> 17          (illumos: (x[2] << 15) + (x[1] >> 1))
    mrand48()/jrand48()  -> X >> 16 as int32 (illumos: (x[2] << 16) + x[1], signed)
    byte()               -> X >> 40          == (int)(drand48() * 256) == lrand48() >> 23

Seeding:
    srand48(s):  X = ((s & 0xffffffff) << 16) | 0x330E;  a, c reset to defaults
    seed48(v):   X = v[2]<<32 | v[1]<<16 | v[0];         a, c reset; returns the OLD X
    lcong48(p):  X = p[0..2], a = p[3..5], c = p[6]

Unseeded defaults differ by vendor -- a separate "default stream" hypothesis
class each (PROPOSAL.md §4):
    SysV / illumos / Solaris / HP-UX / Irix:  X = 0x1234ABCD330E (X2=0x1234, X1=0xABCD, X0=0x330E)
    glibc (static zero-initialised __libc_drand48_data): X = 0, a = 0x5DEECE66D, c = 0xB
"""

from __future__ import annotations

A_DEFAULT = 0x5DEECE66D
C_DEFAULT = 0xB
M = 1 << 48
SEED_LOW = 0x330E

SYSV_DEFAULT_STATE = 0x1234ABCD330E   # illumos drand48.c: X0 0x330E, X1 0xABCD, X2 0x1234
GLIBC_DEFAULT_STATE = 0               # glibc: zero-initialised struct drand48_data
UNSEEDED_STATE = SYSV_DEFAULT_STATE   # the name the rest of the repo uses


def srand48_state(seed: int) -> int:
    """The 48-bit state srand48(seed) installs (seed truncated to 32 bits)."""
    return ((seed & 0xFFFFFFFF) << 16) | SEED_LOW


def seed48_state(seed16v) -> int:
    v0, v1, v2 = (int(x) & 0xFFFF for x in seed16v)
    return (v2 << 32) | (v1 << 16) | v0


def state_to_xsubi(state: int) -> tuple[int, int, int]:
    return (state & 0xFFFF, (state >> 16) & 0xFFFF, (state >> 32) & 0xFFFF)


def to_int32(v: int) -> int:
    v &= 0xFFFFFFFF
    return v - (1 << 32) if v >= (1 << 31) else v


class Rand48:
    """One rand48 stream (state X, multiplier a, increment c).

    `Rand48(seed=s)` is srand48(s); `Rand48(state=X)` installs a raw state
    (what erand48/nrand48/jrand48 do with their xsubi argument);
    `Rand48()` is the SysV unseeded stream; `Rand48(state=GLIBC_DEFAULT_STATE)`
    the glibc one.
    """

    __slots__ = ("x", "a", "c")

    def __init__(self, state: int | None = None, *, seed: int | None = None,
                 a: int = A_DEFAULT, c: int = C_DEFAULT):
        if seed is not None and state is not None:
            raise ValueError("give either state or seed, not both")
        self.a, self.c = a % M, c % M
        if seed is not None:
            self.x = srand48_state(seed)
        elif state is not None:
            self.x = state % M
        else:
            self.x = SYSV_DEFAULT_STATE

    # -- seeding entry points ------------------------------------------
    def seed(self, seed: int) -> None:
        """srand48(seed)."""
        self.x = srand48_state(seed)
        self.a, self.c = A_DEFAULT, C_DEFAULT

    srand48 = seed

    def seed48(self, seed16v) -> tuple[int, int, int]:
        """seed48(): install X from three 16-bit words, reset a/c, return the old X."""
        old = state_to_xsubi(self.x)
        self.x = seed48_state(seed16v)
        self.a, self.c = A_DEFAULT, C_DEFAULT
        return old

    def lcong48(self, param) -> None:
        p = [int(v) & 0xFFFF for v in param]
        if len(p) != 7:
            raise ValueError("lcong48 takes 7 unsigned shorts")
        self.x = (p[2] << 32) | (p[1] << 16) | p[0]
        self.a = (p[5] << 32) | (p[4] << 16) | p[3]
        self.c = p[6]

    # -- core -----------------------------------------------------------
    def next_raw(self) -> int:
        self.x = (self.a * self.x + self.c) % M
        return self.x

    next_state = next_raw

    # -- native outputs ---------------------------------------------------
    def drand48(self) -> float:
        return self.next_raw() / float(M)

    erand48 = drand48

    def lrand48(self) -> int:
        return self.next_raw() >> 17

    nrand48 = lrand48

    def mrand48(self) -> int:
        return to_int32(self.next_raw() >> 16)

    jrand48 = mrand48

    def mrand48_unsigned(self) -> int:
        """(x[2] << 16) + x[1] without the sign: the GSL rand48 output."""
        return self.next_raw() >> 16

    def byte(self) -> int:
        """(int)(drand48() * 256) -- the top byte of the new state (NIST prime runs)."""
        return self.next_raw() >> 40

    # -- bulk helpers ----------------------------------------------------
    def bytes(self, n: int) -> bytes:
        return bytes(self.byte() for _ in range(n))

    def lrand48_words(self, n: int) -> list[int]:
        return [self.lrand48() for _ in range(n)]

    def skip(self, n: int) -> None:
        self.x = jump_state(self.x, n, self.a, self.c)

    def xsubi(self) -> tuple[int, int, int]:
        return state_to_xsubi(self.x)


def jump_state(state: int, steps: int, a: int = A_DEFAULT, c: int = C_DEFAULT) -> int:
    """Advance `state` by `steps` in O(log steps) (affine-map composition)."""
    if steps < 0:
        raise ValueError("steps must be non-negative")
    a_acc, c_acc = 1, 0
    while steps:
        if steps & 1:
            a_acc, c_acc = (a_acc * a) % M, (c_acc * a + c) % M
        a, c = (a * a) % M, (c * a + c) % M
        steps >>= 1
    return (a_acc * state + c_acc) % M


def prev_state(state: int, a: int = A_DEFAULT, c: int = C_DEFAULT) -> int:
    """One step backwards (a is odd, so invertible mod 2^48)."""
    return (pow(a, -1, M) * (state - c)) % M
