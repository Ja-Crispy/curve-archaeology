"""Verifiably-random curve generation over a prime field (X9.62 / FIPS 186-2).

Procedure (ANSI X9.62-1998 draft Annex A.3.3.2 == FIPS 186-2 Appendix 6.4;
both texts are pinned in data/params/SOURCES.json and quoted in
research/x962.md):

    t = bitlen(p),  s = floor((t-1)/160),  h = t - 160 s
    W0 = the h rightmost bits of SHA-1(SEED) with the leftmost bit set to 0
         (FIPS 186-2 says the same thing as "w = l - 160v - 1 rightmost bits")
    Wi = SHA-1((SEED + i) mod 2^g),  i = 1..s        (g = bitlen(SEED) = 160)
    r  = integer of W0 || W1 || ... || Ws
    choose a, b with r b^2 == a^3 (mod p); reject if 4a^3 + 27b^2 == 0

Every published curve takes a = -3, so b^2 == -27 / r (mod p). The standard
does not say which square root is "b"; `b_from_seed` returns both and
`published_root` records which one each standard printed (see test_x962.py:
the principal root (-27/r)^((p+1)/4) for every p == 3 (mod 4) curve, and
for P-224 the *negative* of the Tonelli-Shanks root with non-residue 11).

Hash-length variants (Phase 0 task "1997-draft vs 1998-draft"):

    "x962-1998"   W0 = h rightmost bits, top bit cleared   (the text above)
    "no-clear"    W0 = h rightmost bits, top bit kept
    "leftmost"    W0 = h leftmost bits of SHA-1(SEED)
    "no-clear-leftmost"
    "full-hash"   r = SHA-1(SEED) || SHA-1(SEED+1) || ... truncated to t bits
                  from the left (no short first block)

They are distinguishable per curve only when the discarded/kept bit is 1;
`variant_distinguishable` says whether a curve's published b can tell.

Acceptance criteria of A.3.2 (near-primality with lmax-smooth cofactor and
n >= rmin, MOV condition B >= 20, anomalous condition) are implemented in
`accept_order` given the group order; counting the order is curves/count.py.
"""

from __future__ import annotations

import hashlib

SEED_BITS = 160
SEED_BYTES = SEED_BITS // 8
VARIANTS = ("x962-1998", "no-clear", "leftmost", "no-clear-leftmost", "full-hash")


def _sha1_int(data: bytes) -> int:
    return int.from_bytes(hashlib.sha1(data).digest(), "big")


def hash_seed(seed: bytes, p_bitlen: int, variant: str = "x962-1998") -> int:
    """SEED -> the integer `r` (FIPS 186-2 calls it `c`) for a `p_bitlen`-bit prime."""
    if len(seed) != SEED_BYTES:
        raise ValueError(f"seed must be {SEED_BYTES} bytes, got {len(seed)}")
    if variant not in VARIANTS:
        raise ValueError(variant)
    t = p_bitlen
    s = (t - 1) // SEED_BITS
    h = t - SEED_BITS * s
    z = int.from_bytes(seed, "big")
    H0 = _sha1_int(seed)
    if variant == "full-hash":
        blocks = [H0] + [_sha1_int(((z + i) % (1 << SEED_BITS)).to_bytes(SEED_BYTES, "big"))
                         for i in range(1, s + 2)]
        full = 0
        for blk in blocks:
            full = (full << SEED_BITS) | blk
        return full >> (len(blocks) * SEED_BITS - t)
    if variant in ("leftmost", "no-clear-leftmost"):
        w0 = H0 >> (SEED_BITS - h)
    else:
        w0 = H0 & ((1 << h) - 1)
    if variant in ("x962-1998", "leftmost"):
        w0 &= (1 << (h - 1)) - 1          # "set the leftmost bit of c0 to 0"
    r = w0
    for i in range(1, s + 1):
        si = ((z + i) % (1 << SEED_BITS)).to_bytes(SEED_BYTES, "big")
        r = (r << SEED_BITS) | _sha1_int(si)
    return r


def sqrt_mod_prime(a: int, p: int, nonresidue: int | None = None) -> int | None:
    """A square root of `a` mod the odd prime `p`, or None if there is none.

    For p == 3 (mod 4) the principal root a^((p+1)/4); otherwise
    Tonelli-Shanks with the smallest quadratic non-residue (or the given one).
    Which of the two roots comes back is deterministic, so callers can record
    "the Tonelli-Shanks root with non-residue z" as a reproducible choice.
    """
    a %= p
    if a == 0:
        return 0
    if pow(a, (p - 1) // 2, p) != 1:
        return None
    if p % 4 == 3:
        return pow(a, (p + 1) // 4, p)
    q, s = p - 1, 0
    while q % 2 == 0:
        q //= 2
        s += 1
    z = nonresidue
    if z is None:
        z = 2
        while pow(z, (p - 1) // 2, p) != p - 1:
            z += 1
    elif pow(z, (p - 1) // 2, p) != p - 1:
        raise ValueError(f"{z} is a quadratic residue mod p")
    m, c = s, pow(z, q, p)
    t, r = pow(a, q, p), pow(a, (q + 1) // 2, p)
    while t != 1:
        i, t2 = 0, t
        while t2 != 1:
            t2 = t2 * t2 % p
            i += 1
            if i == m:
                return None
        bb = pow(c, 1 << (m - i - 1), p)
        m, c = i, bb * bb % p
        t, r = t * c % p, r * bb % p
    return r


def smallest_nonresidue(p: int) -> int:
    z = 2
    while pow(z, (p - 1) // 2, p) != p - 1:
        z += 1
    return z


def b_candidates(seed: bytes, p: int, variant: str = "x962-1998") -> tuple[int, int] | None:
    """Both values of b with r b^2 == -27 (mod p), (principal/TS root, its
    negative), or None when the seed yields no curve with a = -3:
    r == 0 (mod p), 4r+27 == 0 (mod p) (singular), or -27/r a non-residue."""
    r = hash_seed(seed, p.bit_length(), variant)
    if r % p == 0 or (4 * r + 27) % p == 0:
        return None
    u = (-27 * pow(r, -1, p)) % p
    b = sqrt_mod_prime(u, p)
    if b is None:
        return None
    assert (r * b * b + 27) % p == 0
    return b, p - b


def b_from_seed(seed: bytes, p: int, variant: str = "x962-1998") -> int | None:
    """The principal root (p == 3 mod 4) or Tonelli-Shanks root (smallest
    non-residue) -- a deterministic representative; see `published_root`."""
    c = b_candidates(seed, p, variant)
    return None if c is None else c[0]


def verify_seed(seed: bytes, p: int, b: int, variant: str = "x962-1998") -> bool:
    """X9.62 A.3.4.2 / FIPS 186-2 App. 6.5: r b^2 == -27 (mod p). Root-agnostic."""
    r = hash_seed(seed, p.bit_length(), variant)
    return (r * b * b + 27) % p == 0


def published_root(seed: bytes, p: int, b_published: int) -> dict:
    """Which root did the standard print?  Returns a record with
    `which` in {"principal", "negative-of-principal"} for p == 3 mod 4, or
    {"tonelli-shanks(z)", "negative-of-tonelli-shanks(z)"} with the smallest
    non-residue z for p == 1 mod 4, plus whether the published b is itself a
    quadratic residue mod p (the proposal's "QR root" observation)."""
    c = b_candidates(seed, p)
    if c is None or b_published not in c:
        return {"which": None, "valid": False}
    z = None if p % 4 == 3 else smallest_nonresidue(p)
    base = "principal" if p % 4 == 3 else f"tonelli-shanks(z={z})"
    which = base if b_published == c[0] else "negative-of-" + base
    return {"which": which, "valid": True, "p_mod_4": p % 4, "nonresidue": z,
            "b_is_qr": pow(b_published, (p - 1) // 2, p) == 1,
            "neg_b_is_qr": pow(p - b_published, (p - 1) // 2, p) == 1}


def variant_distinguishable(seed: bytes, p_bitlen: int) -> dict[str, bool]:
    """For each non-standard variant: does it give a different r than the
    1998 text for this seed? (If not, the curve cannot tell them apart.)"""
    ref = hash_seed(seed, p_bitlen)
    return {v: hash_seed(seed, p_bitlen, v) != ref for v in VARIANTS if v != "x962-1998"}


# ---------------------------------------------------------------------------
# Acceptance criteria (X9.62 A.3.2 with A.1.1, A.1.2, A.2.1, A.2.2)
# ---------------------------------------------------------------------------

def miller_rabin(n: int, T: int = 50, rng=None) -> bool:
    """A.2.1 with T rounds; bases random in [2, n-1] (the draft says random)."""
    import random
    if n < 4:
        return n in (2, 3)
    if n % 2 == 0:
        return False
    rng = rng or random.Random()
    v, w = 0, n - 1
    while w % 2 == 0:
        w //= 2
        v += 1
    for _ in range(T):
        a = rng.randrange(2, n)
        b = pow(a, w, n)
        if b in (1, n - 1):
            continue
        for _ in range(v - 1):
            b = b * b % n
            if b == n - 1:
                break
            if b == 1:
                return False
        else:
            return False
    return True


def near_prime(u: int, lmax: int = 255, rmin: int | None = None, T: int = 50, rng=None):
    """A.2.2: u = h n with h lmax-smooth and n >= rmin probable prime.
    Returns (h, n) or None."""
    n, h = u, 1
    for ell in range(2, lmax + 1):
        if any(ell % d == 0 for d in range(2, int(ell ** 0.5) + 1)):
            continue
        while n % ell == 0:
            n //= ell
            h *= ell
            if rmin is not None and n < rmin:
                return None
    if rmin is not None and n < rmin:
        return None
    return (h, n) if miller_rabin(n, T, rng) else None


def mov_condition(q: int, n: int, B: int = 20) -> bool:
    """A.1.1: q^i != 1 (mod n) for 1 <= i <= B."""
    t = 1
    for _ in range(B):
        t = t * q % n
        if t == 1:
            return False
    return True


def anomalous_condition(q: int, u: int) -> bool:
    """A.1.2: #E(Fq) != q."""
    return u != q


def accept_order(q: int, u: int, lmax: int = 255, rmin: int | None = None,
                 B: int = 20, T: int = 50, rng=None) -> dict:
    """Apply A.3.2 steps 3-4 to a curve of order u over F_q. The draft's
    rmin defaults to max(2^160, 4 sqrt(q)) (A.3.2 Note 1)."""
    if rmin is None:
        rmin = max(1 << 160, 4 * int(q ** 0.5) + 1)
    np_ = near_prime(u, lmax, rmin, T, rng)
    if np_ is None:
        return {"accepted": False, "reason": "not nearly prime"}
    h, n = np_
    if not mov_condition(q, n, B):
        return {"accepted": False, "reason": "MOV condition fails", "h": h, "n": n}
    if not anomalous_condition(q, u):
        return {"accepted": False, "reason": "anomalous", "h": h, "n": n}
    return {"accepted": True, "h": h, "n": n, "prime_order": h == 1,
            "n_bits_le_q_bits": n.bit_length() <= q.bit_length()}
