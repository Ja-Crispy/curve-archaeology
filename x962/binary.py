"""Verifiably-random curve generation over GF(2^m) (X9.62 A.3.3.1 / FIPS
186-2 Appendix 6.6), with the normal-basis reading of the NIST B-curves.

    v = floor((m-1)/160),  w = m - 160 v          (no "-1" in the binary case)
    h0 = the w rightmost bits of SHA-1(SEED)
    hi = SHA-1((SEED + i) mod 2^160),  i = 1..v
    b  = the field element whose bit string is h0 || h1 || ... || hv

The NIST B-curves were generated with b read in the **type-T Gaussian
normal basis** of the field (FIPS 186-2 App. 6: "Pseudo-random curve
(Normal Basis representation): the 160-bit input seed SEED ... the
coefficient b (i.e., the output of the SHA-1 based algorithm)"), and the
polynomial-basis b is that element converted with the App. 6.9 matrix.
`b_nb_from_seed` reproduces the published normal-basis b bit-for-bit for all
five B-curves including B-163 (test_x962.py), so the B-163 seed is a genuine
seed for B-163 and not an erratum (PROPOSAL.md App. B).

The prime-case hash-length variants are also offered here so the
"1997 vs 1998 draft" question can be asked of the binary curves too.
"""

from __future__ import annotations

import hashlib

from .gf2m import BasisConversion

SEED_BITS = 160
SEED_BYTES = 20
VARIANTS = ("x962-1998", "minus-one", "leftmost", "full-hash")


def _sha1_int(data: bytes) -> int:
    return int.from_bytes(hashlib.sha1(data).digest(), "big")


def b_nb_from_seed(seed: bytes, m: int, variant: str = "x962-1998") -> int:
    """SEED -> the m-bit string b (as an integer; the standards' hex)."""
    if len(seed) != SEED_BYTES:
        raise ValueError("seed must be 20 bytes")
    v = (m - 1) // SEED_BITS
    w = m - SEED_BITS * v
    z = int.from_bytes(seed, "big")
    H0 = _sha1_int(seed)
    if variant == "x962-1998":
        h0 = H0 & ((1 << w) - 1)
    elif variant == "minus-one":              # prime-case formula applied to GF(2^m)
        h0 = H0 & ((1 << (w - 1)) - 1)
    elif variant == "leftmost":
        h0 = H0 >> (SEED_BITS - w)
    elif variant == "full-hash":
        blocks = [H0] + [_sha1_int(((z + i) % (1 << SEED_BITS)).to_bytes(SEED_BYTES, "big"))
                         for i in range(1, v + 2)]
        full = 0
        for blk in blocks:
            full = (full << SEED_BITS) | blk
        return full >> (len(blocks) * SEED_BITS - m)
    else:
        raise ValueError(variant)
    b = h0
    for i in range(1, v + 1):
        si = ((z + i) % (1 << SEED_BITS)).to_bytes(SEED_BYTES, "big")
        b = (b << SEED_BITS) | _sha1_int(si)
    return b


def b_pb_from_seed(seed: bytes, m: int, conv: BasisConversion, variant: str = "x962-1998") -> int:
    """b in polynomial basis: hash in the normal basis, then convert."""
    return conv.nb_to_pb(b_nb_from_seed(seed, m, variant))


def verify_seed_nb(seed: bytes, m: int, b_nb: int, variant: str = "x962-1998") -> bool:
    """FIPS 186-2 App. 6.7 / X9.62 A.3.4.1: recompute and compare (c = b)."""
    return b_nb_from_seed(seed, m, variant) == b_nb
