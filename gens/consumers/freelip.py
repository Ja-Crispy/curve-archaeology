"""FreeLIP zrandomb(bnd, &a): len(bnd)+1 limbs, most significant first, mod bnd.

lip.c:
    zcopy(bnd,&dummy); zsetlength(a, i = dummy[0]+1);
    for (; i>0; i--) (*a)[i] = zrandom(RADIX);       <- a[i] for i = len+1 .. 1: MSB limb first
    normalise; zdiv(*a, dummy, &dummy, a);           <- a = a mod bnd
Returns 0 for bnd <= 1 without drawing.
"""

from __future__ import annotations

from gens.core.freelip import ZRandom, limbs_of


def zrandomb(z: ZRandom, bnd: int) -> int:
    if bnd <= 1:
        return 0
    n = limbs_of(bnd, z.nbits) + 1
    x = 0
    for _ in range(n):
        x = (x << z.nbits) | z.limb()
    return x % bnd


def zrandomb_raw(z: ZRandom, bnd: int) -> tuple[int, int]:
    """(raw limb concatenation, raw mod bnd) -- for lattice work on x_raw."""
    if bnd <= 1:
        return 0, 0
    n = limbs_of(bnd, z.nbits) + 1
    x = z.integer(n)
    return x, x % bnd
