"""Java consumers: Random.nextBytes (little-endian words) and BigInteger(numBits, rnd)."""

from __future__ import annotations


def next_bytes(rng, n: int) -> bytes:
    """Random.nextBytes: for each group of up to 4 bytes, rnd = nextInt() and
    bytes come out as rnd, rnd >> 8, rnd >> 16, rnd >> 24 (low byte first)."""
    out = bytearray()
    while len(out) < n:
        rnd = rng.next_unsigned(32)
        for _ in range(min(4, n - len(out))):
            out.append(rnd & 0xFF)
            rnd >>= 8
    return bytes(out)


def biginteger_numbits(rng, num_bits: int) -> int:
    """new BigInteger(numBits, rnd): ceil(numBits/8) bytes from nextBytes, excess
    top bits of byte[0] masked, interpreted BIG-endian as a magnitude."""
    if num_bits < 0:
        raise ValueError("numBits must be non-negative")
    num_bytes = (num_bits + 7) // 8
    if num_bytes == 0:
        return 0
    b = bytearray(next_bytes(rng, num_bytes))
    excess = 8 * num_bytes - num_bits
    b[0] &= (1 << (8 - excess)) - 1
    return int.from_bytes(bytes(b), "big")


def words_from_bytes_le(data: bytes) -> list[int]:
    """Invert nextBytes: the nextInt() words a byte string came from (little-endian groups of 4)."""
    return [int.from_bytes(data[i:i + 4], "little") for i in range(0, len(data), 4)]
