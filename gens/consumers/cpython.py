"""CPython consumers (Modules/_randommodule.c, fetched).

    getrandbits(k):  k <= 32: genrand_uint32() >> (32 - k)
                     else: words = ceil(k/32) 32-bit words, filled from LEAST significant
                     to most; the LAST word is shifted right by (32 - k % 32) when k % 32
                     != 0 ("CPython keeps the top bits of the last word"); 0 -> 0.
    random():        (a >> 5) * 2^26 + (b >> 6), / 2^53   (genrand_res53)
    randrange(n) / randbelow(n) (3.2+): getrandbits(n.bit_length()) with rejection r >= n.
    Python 2.x randrange/choice used int(random() * n).
"""

from __future__ import annotations


def getrandbits(mt, k: int) -> int:
    if k < 0:
        raise ValueError("k must be non-negative")
    if k == 0:
        return 0
    if k <= 32:
        return mt.next_raw() >> (32 - k)
    words = (k - 1) // 32 + 1
    x = 0
    for i in range(words):
        r = mt.next_raw()
        if k < 32:
            r >>= 32 - k
        x |= r << (32 * i)
        k -= 32
    return x


def random_res53(mt) -> float:
    a = mt.next_raw() >> 5
    b = mt.next_raw() >> 6
    return (a * 67108864.0 + b) * (1.0 / 9007199254740992.0)


def randbelow(mt, n: int) -> int:
    """Random._randbelow_with_getrandbits (CPython 3.2+)."""
    if n <= 0:
        raise ValueError("n must be positive")
    k = n.bit_length()
    r = getrandbits(mt, k)
    while r >= n:
        r = getrandbits(mt, k)
    return r


def randrange_py2(mt, n: int) -> int:
    """Python 2.x (and 3.0/3.1): int(random() * n)."""
    return int(random_res53(mt) * n)
