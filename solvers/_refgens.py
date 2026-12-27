"""Minimal reference generators used by the solvers (private copies).

The solvers must not depend on `gens/` (another builder owns it), so this
module carries the two generators the acceptance tests need, re-implemented
from the C sources rather than from any published Python:

  * the POSIX/SysV `rand48` family (48-bit LCG), from the POSIX text and
    checked against the system libc (`solvers/_cref/rand48_ref.c`, glibc);
  * FreeLIP `zrandom`, from `lip.c` (`zrstarts`, `zrandom`, `zrandomb`;
    downloaded copy pinned in research/solvers.md), checked against an
    independent C implementation over `unsigned __int128`
    (`solvers/_cref/zrandom_ref.c`).

Both are exercised by `solvers/tests.py` (operating rule 4: two independent
vectors each -- a published-output vector and a reference-runtime vector).

rand48 (POSIX.1-2017, drand48):
    X_{n+1} = (a X_n + c) mod 2^48,  a = 0x5DEECE66D, c = 0xB
    srand48(s): X = (s << 16) | 0x330E       (s taken as 32 bits)
    drand48(): X / 2^48 ; lrand48(): X >> 17 ; mrand48(): X >> 16 (signed 32)
    seed48(xsubi[3]): X = xsubi[0] | xsubi[1]<<16 | xsubi[2]<<32 (little end.)
    Unseeded SysV default: X = 0x1234ABCD330E.

FreeLIP zrandom (lip.c, FreeLIP 1.1):
    zrstarts(s): zseed = s ; zranp = 2^107 - 1 ; zprroot = 3^121 mod zranp
    zrandom(b):  bound = zranp - (zranp mod b);
                 do zseed = zseed * zprroot mod zranp while zseed >= bound;
                 return zseed mod b
    zrandomb(bnd, a): draws (limbs(bnd) + 1) limbs with zrandom(RADIX),
                 MOST significant limb first, then a = a mod bnd.
    With SINGLE_MUL (the 1990s 32-bit build) NBITS = 26, RADIX = 2^26.
"""

from __future__ import annotations

# --------------------------------------------------------------------------
# rand48
# --------------------------------------------------------------------------
R48_A = 0x5DEECE66D
R48_C = 0xB
R48_M = 1 << 48
R48_MASK = R48_M - 1
R48_SEED_LOW = 0x330E
R48_DEFAULT_STATE = 0x1234ABCD330E
R48_A_INV = pow(R48_A, -1, R48_M)


def srand48_state(seed: int) -> int:
    """State installed by srand48(seed); the argument is truncated to 32 bits."""
    return ((seed & 0xFFFFFFFF) << 16) | R48_SEED_LOW


def seed48_state(xsubi: tuple[int, int, int]) -> int:
    return (xsubi[0] & 0xFFFF) | ((xsubi[1] & 0xFFFF) << 16) | ((xsubi[2] & 0xFFFF) << 32)


def r48_next(x: int) -> int:
    return (R48_A * x + R48_C) & R48_MASK


def r48_prev(x: int) -> int:
    return (R48_A_INV * (x - R48_C)) & R48_MASK


def r48_jump(x: int, n: int) -> int:
    """State after n steps (n may be negative). Closed form of the affine map."""
    if n == 0:
        return x
    if n < 0:
        a = R48_A_INV
        c = (-R48_A_INV * R48_C) & R48_MASK
        n = -n
    else:
        a, c = R48_A, R48_C
    # (a, c)^n by square-and-multiply on affine maps x -> a x + c
    ra, rc = 1, 0
    while n:
        if n & 1:
            ra, rc = (ra * a) & R48_MASK, (rc * a + c) & R48_MASK
        a, c = (a * a) & R48_MASK, (c * a + c) & R48_MASK
        n >>= 1
    return (ra * x + rc) & R48_MASK


class Rand48:
    __slots__ = ("x",)

    def __init__(self, seed: int | None = None, state: int | None = None):
        if state is not None:
            self.x = state & R48_MASK
        elif seed is not None:
            self.x = srand48_state(seed)
        else:
            self.x = R48_DEFAULT_STATE

    def next_state(self) -> int:
        self.x = r48_next(self.x)
        return self.x

    def lrand48(self) -> int:
        return self.next_state() >> 17

    def mrand48(self) -> int:
        v = self.next_state() >> 16
        return v - (1 << 32) if v & (1 << 31) else v

    def drand48(self) -> float:
        return self.next_state() / float(R48_M)

    def top_byte(self) -> int:
        """`(int)(drand48() * 256)` == top byte of the new state."""
        return self.next_state() >> 40


def prime_seed_block(srand48_arg: int, index: int, draws: int = 20) -> bytes:
    """The `index`-th (1-based) 20-byte candidate of an srand48 stream."""
    x = r48_jump(srand48_state(srand48_arg), draws * (index - 1))
    out = bytearray()
    for _ in range(draws):
        x = r48_next(x)
        out.append(x >> 40)
    return bytes(out)


def lrand48_block(srand48_arg: int, index: int, words: int = 5) -> list[int]:
    x = r48_jump(srand48_state(srand48_arg), words * (index - 1))
    out = []
    for _ in range(words):
        x = r48_next(x)
        out.append(x >> 17)
    return out


# --------------------------------------------------------------------------
# FreeLIP zrandom
# --------------------------------------------------------------------------
ZR_P = (1 << 107) - 1
ZR_G = pow(3, 121, ZR_P)
ZR_G_INV = pow(ZR_G, -1, ZR_P)
ZR_NBITS = 26                      # SINGLE_MUL build (32-bit long, double mul)
ZR_RADIX = 1 << ZR_NBITS
ZR_DEFAULT_SEED = 7157891          # "guess how random 7157891 is" (lip.c)


class ZRandom:
    """Bit-exact `zrandom`, including the rejection loop on `bound`."""

    __slots__ = ("seed",)

    def __init__(self, seed: int = ZR_DEFAULT_SEED):
        self.seed = seed % ZR_P      # zrstarts: zintoz(s, &zseed)

    def zrandom(self, b: int = ZR_RADIX) -> int:
        if b <= 0:
            return 0
        bound = ZR_P - (ZR_P % b)
        while True:
            self.seed = (self.seed * ZR_G) % ZR_P
            if self.seed < bound:
                break
        return self.seed % b

    def limb(self) -> int:
        return self.zrandom(ZR_RADIX)

    def zrandomb(self, bnd: int) -> int:
        """`zrandomb(bnd)`: limbs(bnd)+1 limbs, most significant first, mod bnd."""
        if bnd <= 1:
            return 0
        n = -(-bnd.bit_length() // ZR_NBITS) + 1
        a = 0
        for _ in range(n):
            a = (a << ZR_NBITS) | self.limb()
        return a % bnd


def zr_limbs_from_state(state: int, n: int) -> list[int]:
    """Limbs produced by `n` zrandom(RADIX) calls starting from `state`
    (`state` is the seed *before* the first multiplication)."""
    z = ZRandom(state)
    return [z.limb() for _ in range(n)]


def zr_assemble(limbs: list[int], top_first: bool) -> int:
    x = 0
    seq = limbs if top_first else list(reversed(limbs))
    for l in seq:
        x = (x << ZR_NBITS) | l
    return x
