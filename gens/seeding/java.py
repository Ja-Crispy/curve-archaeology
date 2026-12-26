"""java.util.Random seed -> state: initialScramble(seed) = (seed ^ 0x5DEECE66DL) & ((1L << 48) - 1).

A seeding-form Java state therefore has no fixed low bits; rewind.py should
test `state ^ 0x5DEECE66D` as a 48-bit truncation of a timestamp-like long
(new Random() in JDK 1.0-1.4 used System.currentTimeMillis(); later JDKs mix
a seedUniquifier with System.nanoTime()).
"""

MULT = 0x5DEECE66D
MASK48 = (1 << 48) - 1


def initial_scramble(seed: int) -> int:
    return (int(seed) ^ MULT) & MASK48


def unscramble(state: int) -> int:
    """The low 48 bits of any seed that produces `state` (the top 16 seed bits are lost)."""
    return (state ^ MULT) & MASK48
