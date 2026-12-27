"""draw(n) adapters: how a raw word becomes an index in [0, n) for a shuffle.

A permutation or S-box is produced by draws IN A RANGE, not by raw words, so
every generator is paired with one of these (PROPOSAL.md §4, shuffle.py):

    mod(w, n, width)         w % n                          (rand() % n; PARI 2.3 base1.c `% 7`)
    highmul(w, n, width)     (w * n) >> width               (Java nextInt power-of-two path; GSL
                                                            gsl_rng_uniform_int-style scaling)
    float_scale(w, n, width) int(n * (w / 2^width))         ((int)(drand48() * n); Python 2 int(random()*n);
                                                            exact in integers: (w * n) >> width when
                                                            width <= 53, else via the double rounding)
    rejection(next, n, width, rule)                         redraw while the word is out of range:
        'java'    : u = next(31); r = u % n; redraw while u - r + (n-1) overflows int32
        'pari'    : shift to bitlen(n) bits, redraw while >= n      (random_Fl; CPython _randbelow;
                    GMP urandomm up to 80 tries)
        'modbias' : redraw while w >= 2^width - 2^width % n (OpenSSL/libc arc4random_uniform style)

Each returns (value, words_consumed) so the fingerprint can re-derive the raw stream.
"""

from __future__ import annotations

from typing import Callable


def mod(w: int, n: int, width: int | None = None) -> int:
    return w % n


def highmul(w: int, n: int, width: int) -> int:
    return (w * n) >> width


def float_scale(w: int, n: int, width: int) -> int:
    """int(n * (w / 2^width)) with IEEE-754 double semantics for width > 53."""
    if width <= 53:
        return (w * n) >> width if n < (1 << (53 - width)) else int(n * (w / float(1 << width)))
    x = w / float(1 << width)          # rounds to nearest double, like the C conversion
    return int(x * n)


def drand48_scale(state48: int, n: int) -> int:
    """(int)(drand48() * n) for a 48-bit state: exact (48 + bits(n) <= 53 for n <= 32)."""
    return int((state48 / 281474976710656.0) * n)


def rejection(next_word: Callable[[], int], n: int, width: int, rule: str = "pari") -> tuple[int, int]:
    """Draw with rejection. `next_word()` yields `width`-bit words. Returns (value, draws)."""
    draws = 0
    if rule == "java":
        if width != 31:
            raise ValueError("Java nextInt(bound) uses next(31)")
        m = n - 1
        if n & m == 0:
            w = next_word(); draws += 1
            return (n * w) >> 31, draws
        u = next_word(); draws += 1
        while True:
            r = u % n
            t = (u - r + m) & 0xFFFFFFFF
            if not (t & 0x80000000):
                return r, draws
            u = next_word(); draws += 1
    if rule == "pari":
        k = n.bit_length()
        while True:
            w = next_word(); draws += 1
            d = w >> (width - k)
            if d < n:
                return d, draws
    if rule == "modbias":
        lim = (1 << width) - ((1 << width) % n)
        while True:
            w = next_word(); draws += 1
            if w < lim:
                return w % n, draws
    raise ValueError(rule)


ADAPTERS = {"mod": mod, "highmul": highmul, "float_scale": float_scale}


class Drawer:
    """Bind a generator's next_raw()/width to one adapter: d = Drawer(g.next_raw, 31, 'mod'); d(n)."""

    def __init__(self, next_word: Callable[[], int], width: int, adapter: str = "mod"):
        self.next_word, self.width, self.adapter = next_word, width, adapter

    def __call__(self, n: int) -> int:
        if self.adapter in ("java", "pari", "modbias"):
            return rejection(self.next_word, n, self.width, self.adapter)[0]
        return ADAPTERS[self.adapter](self.next_word(), n, self.width)
