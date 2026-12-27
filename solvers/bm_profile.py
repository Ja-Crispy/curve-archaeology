"""bm_profile.py -- Berlekamp-Massey linear-complexity profile and a
mod-2^32 additive-lag test, for LFSR/GFSR-type generators and concatenated
sibling targets (PROPOSAL.md §4).

Working core
------------
`berlekamp_massey(bits)` -- the shortest LFSR (length and connection
polynomial over GF(2)) generating a bit sequence; `profile(bits)` -- the
linear-complexity profile L(n) for every prefix. A random sequence has
L(n) ~ n/2 (+-small); an LFSR/GFSR output of length n > 2L shows a plateau
at L. `lag_test(words, lag, modulus)` -- does w[i] == w[i-lag] + w[i-lag2]
(mod 2^32) for some second lag (additive lagged-Fibonacci / R250-style
generators); `profile_over_words(words, width)` runs BM on each bit
position across a word stream (a GFSR has the same recurrence in every bit
column).

Verified in solvers/tests.py: BM recovers the length and polynomial of
synthetic LFSRs (x^5+x^2+1, x^7+x+1) from 2L bits, and the profile of a
random 512-bit string stays within n/2 +- 8; the lag test identifies a
synthetic R250-style stream (lags 250/103) and rejects a random one.

TODO
----
- [ ] run on every Phase 1/2 target and on concatenated siblings (the ten
      prime seeds in run order), recording L(n) and the plateau test in the
      registry with search_bits = log2(#lag pairs x #widths tested)
- [ ] GF(2^k) / word-level BM (for LFSRs over bytes); Massey over Z/2^32
- [ ] lag-pair sweep up to 2^12 x 2^12 with early exit
"""

from __future__ import annotations


def berlekamp_massey(bits: list[int]) -> tuple[int, list[int]]:
    """Return (L, C) with C the connection polynomial coefficients
    [c_0=1, c_1, ..., c_L] such that s_n = sum_{i=1..L} c_i s_{n-i} over GF(2)."""
    n = len(bits)
    C = [1] + [0] * n
    B = [1] + [0] * n
    L, m, b = 0, -1, 1
    for i in range(n):
        d = bits[i]
        for j in range(1, L + 1):
            d ^= C[j] & bits[i - j]
        if d == 0:
            continue
        T = C[:]
        shift = i - m
        for j in range(n + 1 - shift):
            C[j + shift] ^= B[j]
        if 2 * L <= i:
            L = i + 1 - L
            m = i
            B = T
    return L, C[:L + 1]


def profile(bits: list[int]) -> list[int]:
    """Linear complexity L(n) of every prefix (O(n^2) -- fine for n <= 4096)."""
    return [berlekamp_massey(bits[:k])[0] for k in range(1, len(bits) + 1)]


def lfsr(poly_taps: list[int], state: list[int], n: int) -> list[int]:
    """Generate n bits from a Fibonacci LFSR with feedback taps (exponents)."""
    L = max(poly_taps)
    s = list(state)
    out = []
    for _ in range(n):
        out.append(s[0])
        nb = 0
        for t in poly_taps:
            nb ^= s[L - t]
        s = s[1:] + [nb]
    return out


def plateau(bits: list[int]) -> dict:
    """Is the profile flat over the second half (an LFSR) or ~n/2 (random)?"""
    P = profile(bits)
    n = len(bits)
    half = P[n // 2:]
    flat = max(half) == min(half)
    dev = max(abs(P[k] - (k + 1) / 2) for k in range(n))
    return {"L_final": P[-1], "flat_second_half": flat, "max_dev_from_half": dev}


def lag_test(words: list[int], lag1: int, lag2: int, bits: int = 32, op: str = "add") -> dict:
    """Check w[i] == w[i-lag1] (op) w[i-lag2] mod 2^bits for all i >= max(lag)."""
    m = (1 << bits) - 1
    start = max(lag1, lag2)
    if len(words) <= start + 1:
        return {"ok": None, "checked": 0}
    ok = 0
    for i in range(start, len(words)):
        if op == "add":
            v = (words[i - lag1] + words[i - lag2]) & m
        elif op == "xor":
            v = words[i - lag1] ^ words[i - lag2]
        else:
            raise ValueError(op)
        ok += (v == words[i])
    checked = len(words) - start
    return {"ok": ok == checked, "checked": checked, "matches": ok,
            "match_bits": ok * bits}


def profile_over_words(words: list[int], width: int = 32) -> list[int]:
    """BM length per bit column of a word stream."""
    return [berlekamp_massey([(w >> b) & 1 for w in words])[0] for b in range(width)]
