"""Minimal affine elliptic-curve arithmetic over GF(p) and GF(2^m).

Reference-grade, not fast: used to check published base points (on-curve,
n G = O), to decompress points, and by basepoint.py. Point at infinity is
None.
"""

from __future__ import annotations

from dataclasses import dataclass

from .gf2m import pb_inv, pb_mul, pb_sqr, pb_trace

Point = tuple[int, int] | None


# ---------------------------------------------------------------- GF(p): y^2 = x^3 + a x + b

@dataclass(frozen=True)
class PrimeEC:
    p: int
    a: int
    b: int

    def on_curve(self, P: Point) -> bool:
        if P is None:
            return True
        x, y = P
        return (y * y - (x * x * x + self.a * x + self.b)) % self.p == 0

    def neg(self, P: Point) -> Point:
        return None if P is None else (P[0], (-P[1]) % self.p)

    def add(self, P: Point, Q: Point) -> Point:
        p = self.p
        if P is None:
            return Q
        if Q is None:
            return P
        x1, y1 = P
        x2, y2 = Q
        if x1 == x2:
            if (y1 + y2) % p == 0:
                return None
            lam = (3 * x1 * x1 + self.a) * pow(2 * y1, -1, p) % p
        else:
            lam = (y2 - y1) * pow(x2 - x1, -1, p) % p
        x3 = (lam * lam - x1 - x2) % p
        return (x3, (lam * (x1 - x3) - y1) % p)

    def mul(self, k: int, P: Point) -> Point:
        R = None
        if k < 0:
            k, P = -k, self.neg(P)
        while k:
            if k & 1:
                R = self.add(R, P)
            P = self.add(P, P)
            k >>= 1
        return R

    def lift_x(self, x: int, ybit: int | None = None) -> Point:
        """A point with abscissa x (X9.62 D.3.1 / 4.2.1), or None if x^3+ax+b
        is a non-residue. With ybit, the root of that parity (compression)."""
        from .prime import sqrt_mod_prime
        rhs = (pow(x, 3, self.p) + self.a * x + self.b) % self.p
        y = sqrt_mod_prime(rhs, self.p)
        if y is None:
            return None
        if ybit is not None and (y & 1) != ybit:
            y = self.p - y
        return (x, y)


# ---------------------------------------------------------------- GF(2^m): y^2 + xy = x^3 + a x^2 + b

@dataclass(frozen=True)
class BinaryEC:
    m: int
    f: int
    a: int
    b: int

    def _mul(self, x, y):
        return pb_mul(x, y, self.f, self.m)

    def on_curve(self, P: Point) -> bool:
        if P is None:
            return True
        x, y = P
        x2 = self._mul(x, x)
        return (self._mul(y, y) ^ self._mul(x, y)) == (self._mul(x2, x) ^ self._mul(self.a, x2) ^ self.b)

    def neg(self, P: Point) -> Point:
        return None if P is None else (P[0], P[0] ^ P[1])

    def add(self, P: Point, Q: Point) -> Point:
        if P is None:
            return Q
        if Q is None:
            return P
        x1, y1 = P
        x2, y2 = Q
        if x1 == x2:
            if y1 ^ y2 == x1 or x1 == 0:     # Q = -P
                return None
            lam = x1 ^ self._mul(y1, pb_inv(x1, self.f, self.m))
            x3 = self._mul(lam, lam) ^ lam ^ self.a
            y3 = self._mul(x1, x1) ^ self._mul(lam ^ 1, x3)
            return (x3, y3)
        lam = self._mul(y1 ^ y2, pb_inv(x1 ^ x2, self.f, self.m))
        x3 = self._mul(lam, lam) ^ lam ^ x1 ^ x2 ^ self.a
        y3 = self._mul(lam, x1 ^ x3) ^ x3 ^ y1
        return (x3, y3)

    def mul(self, k: int, P: Point) -> Point:
        R = None
        while k:
            if k & 1:
                R = self.add(R, P)
            P = self.add(P, P)
            k >>= 1
        return R

    def lift_x(self, x: int, ybit: int | None = None) -> Point:
        """Solve y^2 + xy = x^3 + a x^2 + b for y (X9.62 D.1.6 / 4.2.2):
        with z = y/x, z^2 + z = x + a + b/x^2 has a solution iff Tr(.) = 0."""
        f, m = self.f, self.m
        if x == 0:
            # y^2 = b  ->  y = b^(2^(m-1))
            y = self.b
            for _ in range(m - 1):
                y = pb_sqr(y, f, m)
            return (0, y)
        x2 = pb_sqr(x, f, m)
        beta = x ^ self.a ^ pb_mul(self.b, pb_inv(x2, f, m), f, m)
        if pb_trace(beta, f, m) != 0:
            return None
        z = _half_trace_solve(beta, f, m)
        if ybit is not None and (z & 1) != ybit:
            z ^= 1
        return (x, pb_mul(x, z, f, m))


def _half_trace_solve(beta: int, f: int, m: int) -> int:
    """z with z^2 + z = beta, m odd: z = sum_{i=0}^{(m-1)/2} beta^(2^(2i))."""
    assert m % 2 == 1
    z = 0
    t = beta
    for i in range((m - 1) // 2 + 1):
        z ^= t
        t = pb_sqr(pb_sqr(t, f, m), f, m)
    assert pb_sqr(z, f, m) ^ z == beta
    return z
