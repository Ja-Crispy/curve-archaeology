"""FIPS 186 / 186-1 Appendix 2 prime generation (the DSA example seeds).

Used only as a cross-check that the parsed SEED/counter of the two DSA
examples are genuine (CLAUDE.md rule 1: a value is pinned only after a
second, independent confirmation). FIPS 186-1 (1998) uses SHA-1; FIPS 186
(1994) uses the original SHA of FIPS 180 ("SHA-0"), which differs from SHA-1
only by the missing 1-bit rotation in the message schedule. SHA-0 is
implemented here from that description and checked against the one SHA-0
test vector everybody agrees on, SHA-0("abc") (see test_x962.py; this is
the one constant in this package not fetched from a pinned document and it
is labelled [MU] in research/x962.md until a primary copy of FIPS 180 is
pinned).

Appendix 2 (quoted from the pinned FIPS 186-1 text, identical in FIPS 186):
    L - 1 = n*160 + b
    2. U = SHA[SEED] XOR SHA[(SEED+1) mod 2^g]
    3. q = U OR 2^159 OR 1;  4-5. q must be prime
    6. counter = 0, offset = 2
    7. V_k = SHA[(SEED + offset + k) mod 2^g], k = 0..n
    8. W = V_0 + V_1 2^160 + ... + V_{n-1} 2^{(n-1)160} + (V_n mod 2^b) 2^{n 160};  X = W + 2^{L-1}
    9. c = X mod 2q;  p = X - (c - 1)
    10-12. if p >= 2^{L-1} and p prime: done
    13-14. counter += 1, offset += n + 1; give up at counter = 4096
"""

from __future__ import annotations

import hashlib
import struct


def sha0(data: bytes) -> bytes:
    """FIPS 180 (1993) SHA: SHA-1 without the ROTL1 in the message schedule."""
    h = [0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0]
    ml = len(data) * 8
    data += b"\x80"
    data += b"\x00" * ((56 - len(data) % 64) % 64)
    data += struct.pack(">Q", ml)
    rotl = lambda x, n: ((x << n) | (x >> (32 - n))) & 0xFFFFFFFF
    for off in range(0, len(data), 64):
        w = list(struct.unpack(">16I", data[off:off + 64]))
        for t in range(16, 80):
            w.append(w[t - 3] ^ w[t - 8] ^ w[t - 14] ^ w[t - 16])   # SHA-1 would rotl(.,1) here
        a, b, c, d, e = h
        for t in range(80):
            if t < 20:
                f, k = (b & c) | (~b & d), 0x5A827999
            elif t < 40:
                f, k = b ^ c ^ d, 0x6ED9EBA1
            elif t < 60:
                f, k = (b & c) | (b & d) | (c & d), 0x8F1BBCDC
            else:
                f, k = b ^ c ^ d, 0xCA62C1D6
            tmp = (rotl(a, 5) + (f & 0xFFFFFFFF) + e + k + w[t]) & 0xFFFFFFFF
            a, b, c, d, e = tmp, a, rotl(b, 30), c, d
        h = [(x + y) & 0xFFFFFFFF for x, y in zip(h, (a, b, c, d, e))]
    return struct.pack(">5I", *h)


def sha1(data: bytes) -> bytes:
    return hashlib.sha1(data).digest()


def _H(hashf, x: int, g: int) -> int:
    return int.from_bytes(hashf((x % (1 << g)).to_bytes(g // 8, "big")), "big")


def _is_prime(n: int) -> bool:
    from .prime import miller_rabin
    import random
    return miller_rabin(n, 40, random.Random(1))


def generate_pq(seed: bytes, L: int, hashf=sha1, max_counter: int = 4096) -> dict | None:
    """Run Appendix 2 from SEED; returns {q, p, counter} or None if the seed
    is rejected (q composite or counter exhausted)."""
    g = len(seed) * 8
    s = int.from_bytes(seed, "big")
    n, b = divmod(L - 1, 160)
    U = _H(hashf, s, g) ^ _H(hashf, s + 1, g)
    q = U | (1 << 159) | 1
    if not _is_prime(q):
        return None
    counter, offset = 0, 2
    while counter < max_counter:
        V = [_H(hashf, s + offset + k, g) for k in range(n + 1)]
        W = 0
        for k in range(n):
            W += V[k] << (160 * k)
        W += (V[n] % (1 << b)) << (160 * n)
        X = W + (1 << (L - 1))
        c = X % (2 * q)
        p = X - (c - 1)
        if p >= (1 << (L - 1)) and _is_prime(p):
            return {"q": q, "p": p, "counter": counter}
        counter += 1
        offset += n + 1
    return None


def verify_example(seed: bytes, L: int, counter: int, p: int, q: int, hashf=sha1) -> dict:
    """Recompute p, q for SEED at the published counter and compare."""
    g = len(seed) * 8
    s = int.from_bytes(seed, "big")
    n, b = divmod(L - 1, 160)
    U = _H(hashf, s, g) ^ _H(hashf, s + 1, g)
    q2 = U | (1 << 159) | 1
    offset = 2 + counter * (n + 1)
    V = [_H(hashf, s + offset + k, g) for k in range(n + 1)]
    W = sum(V[k] << (160 * k) for k in range(n)) + ((V[n] % (1 << b)) << (160 * n))
    X = W + (1 << (L - 1))
    c = X % (2 * q2)
    p2 = X - (c - 1)
    return {"q_matches": q2 == q, "p_matches": p2 == p, "q": q2, "p": p2}
