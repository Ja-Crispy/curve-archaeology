"""FreeLIP / LIP `zrandom`, re-implemented from lip.c (Lenstra 1989-1997).

Source (fetched, two mirrors compared -- the random functions are identical
in LIP 1.0 (1989, Bellcore) and FreeLIP 1.1 (1997, Citibank); hashes in
research/gens.md): lip.c `zrstarts`, `zrstart`, `zrseed`, `zrandom`,
`zrandomb`; lip.h `NBITS`.

    zrstarts(s):   zseed = s;  zranp = 2^107 - 1 (built limb-wise from NBITS);  zprroot = 3^121 mod zranp
    zrstart(S):    (seeds the modulus if needed) zseed = S mod zranp
    zrandom(b):    bound = zranp - (zranp mod b);
                   do { zseed = zseed * zprroot mod zranp } while (zseed >= bound);
                   return zseed mod b                     (b <= 0 -> 0)
    zrandomb(B):   draw len(B)+1 limbs of zrandom(RADIX), MOST significant limb
                   first, normalise, return the number mod B
    unseeded:      the first zrandom() call does zrstarts(7157891)

The limb width RADIX = 2^NBITS is a compile-time choice: 30 by default,
26 with -DSINGLE_MUL (the fast double-precision multiply, what a 1997 x86/SPARC
build would use), 62 on -DALPHA (64-bit). The published X9.62/P-192 base
points need NBITS = 26 (gens/test_vectors.py). The rejection in zrandom is
real but only bites when zseed >= 2^107 - (2^107 mod b): for b = RADIX that is
one state in 2^81, so this implementation keeps it anyway.
"""

from __future__ import annotations

MOD = (1 << 107) - 1
MULT = pow(3, 121, MOD)
DEFAULT_SEED = 7157891          # lip.c: "guess how random 7157891 is"
DISCARDED_DRAWS = 7             # observed before the first base-point candidate (seeds/basepoints)


def limbs_of(n: int, nbits: int) -> int:
    """LIP limb count of a positive verylong (a[0]): ceil(bits / NBITS), at least 1."""
    return max(1, -(-n.bit_length() // nbits))


class ZRandom:
    """A FreeLIP zrandom stream with a given NBITS."""

    __slots__ = ("state", "nbits", "radix")

    def __init__(self, seed: int | None = None, nbits: int = 26, *, mod_seed: bool = False):
        self.nbits = nbits
        self.radix = 1 << nbits
        if seed is None:
            self.state = DEFAULT_SEED
        elif mod_seed:
            self.zrstart(seed)
        else:
            self.zrstarts(seed)

    # -- seeding -----------------------------------------------------------
    def zrstarts(self, s: int) -> None:
        """zrstarts(long s): zseed = s, no reduction (a C long)."""
        self.state = int(s)

    seed = zrstarts

    def zrstart(self, s: int) -> None:
        """zrstart(verylong s): zseed = s mod (2^107-1)."""
        self.state = int(s) % MOD

    def zrseed(self) -> int:
        return self.state

    # -- core ------------------------------------------------------------
    def next_raw(self) -> int:
        self.state = (self.state * MULT) % MOD
        return self.state

    def zrandom(self, b: int) -> int:
        if b <= 0:
            return 0
        bound = MOD - (MOD % b)
        while True:
            self.next_raw()
            if self.state < bound:
                break
        return self.state % b

    def limb(self) -> int:
        """zrandom(RADIX): the low NBITS bits of the new state (modulo the 2^-81 rejection)."""
        return self.zrandom(self.radix)

    def limbs(self, n: int) -> list[int]:
        return [self.limb() for _ in range(n)]

    # -- consumer: zrandomb ------------------------------------------------
    def zrandomb(self, bnd: int) -> int:
        """zrandomb(bnd): a uniform-ish integer in [0, bnd) -- see consumers.freelip."""
        from gens.consumers.freelip import zrandomb
        return zrandomb(self, bnd)

    def integer(self, n_limbs: int) -> int:
        """n_limbs limbs concatenated, most significant limb drawn first (the zrandomb order)."""
        x = 0
        for _ in range(n_limbs):
            x = (x << self.nbits) | self.limb()
        return x


def limb_count_for(p: int, nbits: int = 26) -> int:
    """Limbs zrandomb draws for modulus p: len(p) + 1."""
    return limbs_of(p, nbits) + 1
