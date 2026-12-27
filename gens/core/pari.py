"""PARI/GP random numbers in both eras.

PARI <= 2.3.x (stable 2.1 1999 .. 2.3.5 2010; LCG unchanged since the 1990s):
source pari-2.3.5 src/kernel/none/mp_indep.c (fetched):

    pari_rand31():  seed = (1000276549 * seed + 12347) & 0x7fffffff;  return seed      (default seed 1)
    random()      :  pari_rand31()                                  (bibli2.c: genrand with no argument)
    pari_rand()   :  one machine word from 16-bit chunks: GLUE of (pari_rand31() >> 12) & 0xffff,
                     two chunks on 32-bit, four on 64-bit, HIGH chunk drawn first
    randomi(N)    :  lx-2 words from pari_rand(), MOST significant word first; then the
                     top word is rescaled: n = MSW(N) (n-- if N has one word or if the
                     next differing word of x exceeds N's); MSW(x) = hi_word(MSW(x) * (n+1)).
    setrand(s)    :  seed = s;   getrand(): seed

PARI >= 2.5 (2011; cypari here is 2.15.4): Brent's xorgens xor4096i, source
pari-2.15.2 src/basemath/random.c (fetched):

    64 x 64-bit state words, weyl = 0x61c8864680b583eb, parameters a=33 b=26 c=27 d=29 s=53
    setrand(v) with one word: init_xor4096i(v); getrand() exposes the full state
    rand64():  v = block(); w += weyl; return v + (w ^ (w >> 27))
    random()   = random_bits(31) = rand64() >> 33
    randomi(N): one-word N -> random_Fl (rejection on the top bits); else draw the
               low words with rand64, the top word rand64() >> shift, retry if >= N.
Both eras are bit-exact against gens/vectors (2.3.5 test-suite line; cypari runtime).
"""

from __future__ import annotations

MASK64 = (1 << 64) - 1
MASK32 = (1 << 32) - 1


# ---------------------------------------------------------------- PARI 2.3
class PariLCG:
    """pari_rand31 and its word/bignum consumers (PARI <= 2.3)."""

    __slots__ = ("seed_", "wordbits")

    def __init__(self, seed: int = 1, wordbits: int = 64):
        if wordbits not in (32, 64):
            raise ValueError("wordbits must be 32 or 64")
        self.seed_ = seed & 0x7FFFFFFF
        self.wordbits = wordbits

    def seed(self, s: int) -> None:
        """setrand(s) -- the C code stores the long as-is; a 31-bit mask models 32-bit hosts."""
        self.seed_ = s & 0x7FFFFFFF

    setrand = seed

    def getrand(self) -> int:
        return self.seed_

    def next_raw(self) -> int:
        self.seed_ = (1000276549 * self.seed_ + 12347) & 0x7FFFFFFF
        return self.seed_

    rand31 = next_raw
    random = next_raw          # gp: random()

    def word(self) -> int:
        """pari_rand(): one machine word, high 16-bit chunk drawn first."""
        chunks = self.wordbits // 16
        w = 0
        for _ in range(chunks):
            w = (w << 16) | ((self.next_raw() >> 12) & 0xFFFF)
        return w

    def randomi(self, N: int) -> int:
        """random(N) for N > 0: PARI 2.3 randomi (the `#if 1` branch of mp_indep.c)."""
        if N <= 0:
            raise ValueError("N must be positive")
        wb = self.wordbits
        nwords = -(-N.bit_length() // wb)            # lx - 2
        Nw = [(N >> (wb * i)) & ((1 << wb) - 1) for i in range(nwords)]  # LSW first
        xw = [0] * nwords
        for i in range(nwords - 1, -1, -1):          # MSW first
            xw[i] = self.word()
        n = Nw[-1]
        if nwords == 1:
            n -= 1
        else:
            for i in range(nwords - 2, -1, -1):
                if xw[i] != Nw[i]:
                    if xw[i] > Nw[i]:
                        n -= 1
                    break
        if n:
            n = (xw[-1] * (n + 1)) >> wb             # hiremainder of mulll
        xw[-1] = n
        x = 0
        for i in range(nwords - 1, -1, -1):
            x = (x << wb) | xw[i]
        return x


# ---------------------------------------------------------------- PARI 2.5+
WEYL = 0x61C8864680B583EB


def _xs(v: int) -> int:
    """The 64-bit xorshift used by init_xor4096i: v ^= v<<10; v ^= v>>15; v ^= v<<4; v ^= v>>13."""
    v ^= (v << 10) & MASK64
    v ^= v >> 15
    v ^= (v << 4) & MASK64
    v ^= v >> 13
    return v


class PariXorgens:
    """xor4096i as adapted in PARI >= 2.5 (64-bit build; the 32-bit build splits the same u64s)."""

    __slots__ = ("state", "w", "i")

    def __init__(self, seed: int = 1):
        self.seed(seed)

    def seed(self, v: int) -> None:
        """setrand(v) for a one-word v > 0 (init_xor4096i)."""
        v &= MASK64
        if v == 0:
            raise ValueError("setrand needs v > 0")
        r = 64
        for _ in range(r):
            v = _xs(v)
        self.w = v
        self.state = [0] * r
        for k in range(r):
            v = _xs(v)
            self.w = (self.w + WEYL) & MASK64
            self.state[k] = (v + self.w) & MASK64
        self.i = r - 1
        for _ in range(4 * r):
            self._block()

    setrand = seed

    def set_state(self, state, w: int, i: int) -> None:
        self.state = [s & MASK64 for s in state]
        self.w = w & MASK64
        self.i = i & 63

    def _block(self) -> int:
        a, b, c, d, s, r = 33, 26, 27, 29, 53, 64
        self.i = (self.i + 1) & (r - 1)
        t = self.state[self.i]
        v = self.state[(self.i + (r - s)) & (r - 1)]
        t ^= (t << a) & MASK64
        t ^= t >> b
        v ^= (v << c) & MASK64
        v ^= v >> d
        w = t ^ v
        self.state[self.i] = w
        return w

    def next_raw(self) -> int:
        """rand64()."""
        v = self._block()
        self.w = (self.w + WEYL) & MASK64
        return (v + (self.w ^ (self.w >> 27))) & MASK64

    rand64 = next_raw

    def random_bits(self, k: int) -> int:
        return self.next_raw() >> (64 - k)

    def random(self) -> int:
        """gp random() with no argument: random_bits(31)."""
        return self.random_bits(31)

    def random_Fl(self, n: int) -> int:
        if n == 1:
            return 0
        shift = 64 - n.bit_length()               # bfffo(n)
        if (n << shift) & MASK64 == 1 << 63:      # power of two
            return self.next_raw() >> (shift + 1)
        while True:
            d = self.next_raw() >> shift
            if d < n:
                return d

    def randomi(self, N: int) -> int:
        """random(N), N > 0, 64-bit build (32-bit builds consume the same u64 packets)."""
        if N <= 0:
            raise ValueError("N must be positive")
        nwords = -(-N.bit_length() // 64)
        if nwords == 1:
            return self.random_Fl(N)
        msw = N >> (64 * (nwords - 1))
        shift = 64 - msw.bit_length()
        if N & (N - 1) == 0:                       # power of two: increment shift
            shift += 1
            if shift == 64:
                shift = 0
                nwords -= 1
        while True:
            x = 0
            for i in range(nwords - 1):
                x |= self.next_raw() << (64 * i)
            x |= (self.next_raw() >> shift) << (64 * (nwords - 1))
            if x < N:
                return x
