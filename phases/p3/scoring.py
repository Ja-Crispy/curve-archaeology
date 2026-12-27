"""scoring.py -- the pre-registered structure features of phases/p3/preregistration.yaml (stage C).

score(v, B) returns {feature: bits} and structure_bits = max over features, for a field element v given as an
integer of a field with B-bit elements. Every `bits` value is -log2 P(feature >= observed | v uniform on B bits),
with the breadth corrections written in the pre-registration.
"""
from __future__ import annotations

import math
from functools import lru_cache

from constdigits import DEC_DIGITS, HEX_DIGITS, digits

NGRAM = 6
FEATURES = ["lz", "tz", "hw", "ascii", "run", "pi_hex", "e_hex", "sqrt2_hex", "pi_dec", "e_dec", "sqrt2_dec"]
LOG2_10 = math.log2(10)


class DigitIndex:
    """n-gram index of a long digit string for longest-common-substring queries."""

    def __init__(self, s: str):
        self.s = s
        idx: dict[str, list[int]] = {}
        for i in range(len(s) - NGRAM + 1):
            idx.setdefault(s[i:i + NGRAM], []).append(i)
        self.idx = idx

    def lcs(self, q: str) -> tuple[int, int, int]:
        """(length, offset in q, offset in s) of the longest common substring with q (0 if < NGRAM)."""
        best = (0, -1, -1)
        s = self.s
        for i in range(len(q) - NGRAM + 1):
            for j in self.idx.get(q[i:i + NGRAM], ()):
                L = NGRAM
                while i + L < len(q) and j + L < len(s) and q[i + L] == s[j + L]:
                    L += 1
                if L > best[0]:
                    best = (L, i, j)
        return best


@lru_cache(maxsize=None)
def indexes() -> dict[str, DigitIndex]:
    d = digits()
    return {k: DigitIndex(v) for k, v in d.items()}


def _binom_two_sided_bits(B: int, w: int) -> float:
    """-log2 of the two-sided tail P(|W - B/2| >= |w - B/2|), W ~ Bin(B, 1/2)."""
    dev = abs(w - B / 2)
    lo = int(math.floor(B / 2 - dev + 1e-9))
    hi = int(math.ceil(B / 2 + dev - 1e-9))
    # P(W <= lo) + P(W >= hi), exact with log-binomials
    lp = [math.lgamma(B + 1) - math.lgamma(k + 1) - math.lgamma(B - k + 1) - B * math.log(2) for k in range(B + 1)]
    tail = sum(math.exp(x) for k, x in enumerate(lp) if k <= lo or k >= hi)
    tail = min(1.0, max(tail, 2.0 ** -1000))
    return -math.log2(tail)


def ascii_run(v: int, B: int) -> int:
    """Longest run of printable bytes in the big-endian byte string of v at both nibble alignments."""
    best = 0
    nbytes = (B + 7) // 8
    for shift in (0, 4):
        x = v << shift
        bs = x.to_bytes(nbytes + 1, "big")
        run = 0
        for b in bs:
            if 0x20 <= b <= 0x7E:
                run += 1
                best = max(best, run)
            else:
                run = 0
    return best


def digit_run(hx: str) -> int:
    best = run = 0
    prev = None
    for ch in hx:
        run = run + 1 if ch == prev else 1
        prev = ch
        best = max(best, run)
    return best


def score(v: int, B: int, want_detail: bool = False) -> dict:
    hx = format(v, "x") if v else "0"
    dc = str(v)
    feats: dict[str, float] = {}
    detail: dict[str, object] = {}
    feats["lz"] = float(B - v.bit_length())
    feats["tz"] = float((v & -v).bit_length() - 1) if v else float(B)
    feats["hw"] = _binom_two_sided_bits(B, bin(v).count("1"))
    L = ascii_run(v, B)
    feats["ascii"] = max(0.0, L * math.log2(256 / 95) - 1) if L >= 4 else 0.0
    detail["ascii_run"] = L
    r = digit_run(hx)
    feats["run"] = max(0.0, 4 * (r - 1) - math.log2(len(hx)))
    detail["digit_run"] = r
    ix = indexes()
    for name in ("pi", "e", "sqrt2"):
        Lh, qi, si = ix[f"{name}_hex"].lcs(hx)
        feats[f"{name}_hex"] = max(0.0, 4 * Lh - math.log2(HEX_DIGITS) - math.log2(len(hx)) - math.log2(3)) if Lh else 0.0
        Ld, qj, sj = ix[f"{name}_dec"].lcs(dc)
        feats[f"{name}_dec"] = max(0.0, LOG2_10 * Ld - math.log2(DEC_DIGITS) - math.log2(len(dc)) - math.log2(3)) if Ld else 0.0
        if want_detail:
            detail[f"{name}_hex_lcs"] = [Lh, qi, si]
            detail[f"{name}_dec_lcs"] = [Ld, qj, sj]
    best = max(feats, key=feats.get)
    out = {"structure_bits": round(feats[best], 2), "feature": best, "features": {k: round(x, 2) for k, x in feats.items()},
           "bitlen": v.bit_length(), "hw": bin(v).count("1")}
    if want_detail:
        out["detail"] = detail
    return out
