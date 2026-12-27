"""GMP consumers: mpz_urandomb / mpz_urandomm on the LC and MT generators, and
the GMP 2.x mpz_random libc glue (gmp-6.3.0 rand/randlc2x.c randget_lc,
rand/randmt.c __gmp_randget_mt, mpz/urandomm.c; gmp-2.0.2 mpz/random.c +
urandom.h -- all fetched).

    LC (2^m2exp):  each step yields the TOP m2exp/2 bits of the new state ("discard the
                   lower half"), chunk_nbits = m2exp // 2; chunks fill the result from
                   the LEAST significant end; the final partial chunk keeps its LOW
                   (nbits - rbitpos) bits.   (nbits == 0 -> no draw)
    MT:            32-bit words, least significant first; the final partial word keeps
                   its LOW rbits bits ("no more than 31 bits are rejected").
    urandomm(n):   nbits = bitlen(n) - [n is a power of 2]; draw urandomb(nbits) up to 80
                   times until < n; after 80 failures return r - n.
    GMP 2.x mpz_random(size): `size` limbs filled least significant first from urandom():
                   32-bit limbs: random() ^ (random() << 1)
                   64-bit limbs: random() ^ (random() << 31) ^ (random() << 62)
                   SVR4/HP-UX: mrand48(); Alpha OSF/1: mrand48() | (mrand48() << 32)
"""

from __future__ import annotations


def urandomb_lc(lc, nbits: int, numb_bits: int = 64) -> int:
    """`lc` has next_raw() returning the full new state and attribute m2exp.

    A limb-exact model of randget_lc + lc (gmp-6.3.0 rand/randlc2x.c). For even
    m2exp this is simply: chunks of m2exp/2 bits, least significant first, last
    chunk keeps its low bits. For odd m2exp, lc() returns (m2exp+1)/2 valid bits
    but randget_lc steps by m2exp/2, so chunks overlap by one bit: the overlap is
    OR-ed in the unaligned case and overwritten at a limb boundary; the model
    below reproduces libgmp bit for bit (checked for a = 1103515245, m2exp = 31).
    """
    m2exp = lc.m2exp
    chunk = m2exp // 2                       # chunk_nbits
    valid = (m2exp + 1) // 2                 # bits lc() returns
    L = numb_bits
    mask_limb = (1 << L) - 1

    def limbs_to(n: int) -> int:
        return (n + L - 1) // L

    tn_state = limbs_to(m2exp)
    xn = chunk // L
    written = xn + 1 if chunk % L else tn_state - xn   # limbs lc() writes into its destination

    def lc_out() -> int:
        return lc.next_raw() >> (m2exp - valid)

    rp = [0] * (limbs_to(nbits) + 2 + written)
    pos = 0
    tn = limbs_to(chunk)
    while pos + chunk <= nbits:
        base, s = divmod(pos, L)
        v = lc_out()
        if s:
            save = rp[base]
            shifted = (v & ((1 << (L * tn)) - 1)) << s
            for j in range(tn):
                rp[base + j] = (shifted >> (L * j)) & mask_limb
            rp[base] |= save
            if chunk % L + s > L:
                rp[base + tn] = shifted >> (L * tn)
        else:
            for j in range(written):
                rp[base + j] = (v >> (L * j)) & mask_limb
        pos += chunk
    if pos != nbits:
        last = nbits - pos
        tn = limbs_to(last)
        base, s = divmod(pos, L)
        v = lc_out()
        if s:
            save = rp[base]
            shifted = (v & ((1 << (L * tn)) - 1)) << s
            for j in range(tn):
                rp[base + j] = (shifted >> (L * j)) & mask_limb
            rp[base] |= save
            if pos + tn * L - s < nbits:
                rp[base + tn] = shifted >> (L * tn)
        else:
            for j in range(tn):
                rp[base + j] = (v >> (L * j)) & mask_limb
        if nbits % L:
            rp[nbits // L] &= (1 << (nbits % L)) - 1
    x = 0
    for j in range(limbs_to(nbits)):
        x |= rp[j] << (L * j)
    return x


def urandomb_mt(mt, nbits: int) -> int:
    x = 0
    nwords, rbits = divmod(nbits, 32)
    for i in range(nwords):
        x |= mt.next_raw() << (32 * i)
    if rbits:
        x |= (mt.next_raw() & ((1 << rbits) - 1)) << (32 * nwords)
    return x


def urandomm(urandomb, n: int) -> int:
    """mpz_urandomm with `urandomb(nbits)` a bound function of the generator."""
    if n <= 0:
        raise ZeroDivisionError("n must be positive")
    pow2 = n & (n - 1) == 0
    nbits = n.bit_length() - (1 if pow2 else 0)
    if nbits == 0:
        return 0
    count = 80
    while True:
        r = urandomb(nbits)
        if r < n:
            return r
        count -= 1
        if count == 0:
            return r - n


def urandom_glue(random_fn, limb_bits: int = 32, variant: str = "random") -> int:
    """GMP 2.0.2 urandom(): one limb from the libc generator `random_fn()`."""
    if variant == "random":
        if limb_bits == 32:
            return (random_fn() ^ (random_fn() << 1)) & 0xFFFFFFFF
        return (random_fn() ^ (random_fn() << 31) ^ (random_fn() << 62)) & ((1 << 64) - 1)
    if variant == "mrand48":              # SVR4 / HP-UX: mrand48() as unsigned long
        return random_fn() & ((1 << limb_bits) - 1)
    if variant == "mrand48_alpha":        # DEC OSF/1: mrand48() | (mrand48() << 32)
        return (random_fn() | (random_fn() << 32)) & ((1 << 64) - 1)
    raise ValueError(variant)


def mpz_random_glue(random_fn, size: int, limb_bits: int = 32, variant: str = "random") -> int:
    """GMP 2.x mpz_random(x, size): |size| limbs, least significant first."""
    x = 0
    for i in range(abs(size)):
        x |= urandom_glue(random_fn, limb_bits, variant) << (limb_bits * i)
    return x
