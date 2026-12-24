"""java.util.Random, from OpenJDK src/java.base/share/classes/java/util/Random.java (fetched).

    seed scramble:  s = (seed ^ 0x5DEECE66D) & (2^48 - 1)
    next(bits):     s = (s * 0x5DEECE66D + 0xB) & (2^48 - 1);  return (int)(s >>> (48 - bits))
    nextInt():      next(32) as a signed int
    nextLong():     ((long) next(32) << 32) + next(32)          (the low word signed!)
    nextDouble():   (((long) next(26) << 27) + next(27)) * 2^-53
    nextBytes(b):   per 4 bytes: rnd = nextInt(); bytes are rnd & 0xff, (rnd >> 8) & 0xff, ...
                    i.e. each word is emitted LITTLE-endian ("Java byte-reverses words")
    nextInt(bound): r = next(31); if bound is a power of two: (bound * r) >> 31;
                    else rejection: u = r; while u - (r = u % bound) + (bound - 1) overflows int: u = next(31)
    java.math.BigInteger(numBits, rnd): numBytes = ceil(numBits/8) bytes from nextBytes,
                    byte[0] &= (1 << (8 - excessBits)) - 1, then big-endian magnitude
                    (consumers.java.biginteger_numbits)
Vectors: gens/vectors/java_runtime.json from the installed OpenJDK 21.
"""

from __future__ import annotations

from gens.seeding.java import initial_scramble

MULT = 0x5DEECE66D
ADDEND = 0xB
MASK48 = (1 << 48) - 1


def _int32(v: int) -> int:
    v &= 0xFFFFFFFF
    return v - (1 << 32) if v & 0x80000000 else v


def _int64(v: int) -> int:
    v &= (1 << 64) - 1
    return v - (1 << 64) if v >> 63 else v


class JavaRandom:
    __slots__ = ("state",)

    def __init__(self, seed: int = 0, *, raw_state: int | None = None):
        self.state = raw_state & MASK48 if raw_state is not None else initial_scramble(seed)

    def seed(self, seed: int) -> None:
        """setSeed(seed) -- the scramble is applied to the 64-bit long."""
        self.state = initial_scramble(seed)

    setSeed = seed

    def next_raw(self) -> int:
        self.state = (self.state * MULT + ADDEND) & MASK48
        return self.state

    def next(self, bits: int) -> int:
        return _int32(self.next_raw() >> (48 - bits))

    def next_unsigned(self, bits: int) -> int:
        return self.next_raw() >> (48 - bits)

    def nextInt(self, bound: int | None = None) -> int:
        if bound is None:
            return self.next(32)
        if bound <= 0:
            raise ValueError("bound must be positive")
        r = self.next(31)
        m = bound - 1
        if bound & m == 0:
            return (bound * r) >> 31
        u = r
        while True:
            r = u % bound
            if _int32(u - r + m) >= 0:        # u - r + m < 0 in Java int arithmetic means overflow
                return r
            u = self.next(31)

    def nextLong(self) -> int:
        return _int64((self.next(32) << 32) + self.next(32))

    def nextDouble(self) -> float:
        return ((self.next(26) << 27) + self.next(27)) * (1.0 / (1 << 53))

    def nextBoolean(self) -> bool:
        return self.next(1) != 0

    def nextBytes(self, n: int) -> bytes:
        from gens.consumers.java import next_bytes
        return next_bytes(self, n)

    def bigInteger(self, numBits: int) -> int:
        from gens.consumers.java import biginteger_numbits
        return biginteger_numbits(self, numBits)
