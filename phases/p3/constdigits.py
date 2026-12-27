"""constdigits.py -- hex and decimal digits of pi, e and sqrt(2), COMPUTED here with integer arithmetic
(no constants from memory: CLAUDE.md rule 1). Cached as JSON in SCRATCH/p3_work/const_digits.json.

  pi    : Machin, pi = 16 atan(1/5) - 4 atan(1/239), fixed point with guard bits
  e     : sum 1/k!, fixed point
  sqrt2 : isqrt(2 * 4^N)

`digits(kind, base)` returns the digit string INCLUDING the integer part ("3243F6A8..." / "31415926...").
The leading digits are checked in test_p3.py against the values printed in the SEC 2 / X9.62 era
literature only as a sanity check (the strings used by the census are the computed ones).
"""
from __future__ import annotations

import json
import os
import sys

sys.set_int_max_str_digits(0)

HEX_DIGITS = 1 << 18          # 262144 hex digits = 2^20 bits
DEC_DIGITS = 100000
SCRATCH = os.environ.get("SCRATCH", "/tmp/claude-0/s/503358631545/scratchpad")
CACHE = os.path.join(SCRATCH, "p3_work", "const_digits.json")


def _atan_inv(x: int, bits: int) -> int:
    """atan(1/x) * 2^bits (truncated)."""
    one = 1 << bits
    term = one // x
    total = term
    x2 = x * x
    k = 1
    sign = -1
    while term:
        term //= x2
        total += sign * (term // (2 * k + 1))
        sign = -sign
        k += 1
    return total


def pi_fixed(bits: int) -> int:
    g = 64
    v = 16 * _atan_inv(5, bits + g) - 4 * _atan_inv(239, bits + g)
    return v >> g


def e_fixed(bits: int) -> int:
    g = 64
    one = 1 << (bits + g)
    total, term, k = one, one, 1
    while term:
        term //= k
        total += term
        k += 1
    return total >> g


def sqrt2_fixed(bits: int) -> int:
    from math import isqrt
    return isqrt(2 << (2 * bits))


def _fixed_to_digits(v: int, bits: int, base: int, ndigits: int) -> str:
    """Digits of v / 2^bits in `base` (integer part first), ndigits total."""
    ip = v >> bits
    frac = v & ((1 << bits) - 1)
    if base == 16:
        s = format(ip, "x") + format(frac, "x").rjust(bits // 4, "0")
    else:
        s = str(ip) + str((frac * 10 ** ndigits) >> bits).rjust(ndigits, "0")
    return s[:ndigits]


def compute() -> dict[str, str]:
    bits = 4 * HEX_DIGITS + 64
    out = {}
    for name, fn in (("pi", pi_fixed), ("e", e_fixed), ("sqrt2", sqrt2_fixed)):
        v = fn(bits)
        out[f"{name}_hex"] = _fixed_to_digits(v, bits, 16, HEX_DIGITS)
        out[f"{name}_dec"] = _fixed_to_digits(v, bits, 10, DEC_DIGITS)
    return out


def digits() -> dict[str, str]:
    if os.path.exists(CACHE):
        d = json.load(open(CACHE))
        if len(d.get("pi_hex", "")) == HEX_DIGITS and len(d.get("pi_dec", "")) == DEC_DIGITS:
            return d
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    d = compute()
    json.dump(d, open(CACHE, "w"))
    return d


if __name__ == "__main__":
    import time
    t = time.time()
    d = digits()
    for k, v in d.items():
        print(k, v[:40], len(v))
    print(f"{time.time() - t:.1f} s")
