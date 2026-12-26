"""Generic word/byte assembly used by the fingerprint scan.

    concat(words, width, order)   'msb_first' (first word is most significant: FreeLIP
                                  zrandomb, PARI 2.3 randomi) or 'lsb_first' (first word
                                  least significant: CPython getrandbits, GMP urandomb,
                                  PARI 2.15 randomi, GMP 2.x mpz_random)
    bytes_be / bytes_le           words -> byte string, each word big- or little-endian
    split(x, width, order)        the inverse of concat for a known width
"""

from __future__ import annotations


def concat(words, width: int, order: str = "msb_first") -> int:
    x = 0
    if order == "msb_first":
        for w in words:
            x = (x << width) | (w & ((1 << width) - 1))
    elif order == "lsb_first":
        for i, w in enumerate(words):
            x |= (w & ((1 << width) - 1)) << (width * i)
    else:
        raise ValueError("order must be 'msb_first' or 'lsb_first'")
    return x


def split(x: int, width: int, order: str = "msb_first", count: int | None = None) -> list[int]:
    mask = (1 << width) - 1
    n = count if count is not None else max(1, -(-x.bit_length() // width))
    ws = [(x >> (width * i)) & mask for i in range(n)]      # lsb first
    return ws[::-1] if order == "msb_first" else ws


def bytes_be(words, width: int) -> bytes:
    nb = (width + 7) // 8
    return b"".join((w & ((1 << width) - 1)).to_bytes(nb, "big") for w in words)


def bytes_le(words, width: int) -> bytes:
    nb = (width + 7) // 8
    return b"".join((w & ((1 << width) - 1)).to_bytes(nb, "little") for w in words)
