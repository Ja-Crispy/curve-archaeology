"""ecfast.py -- PARI-backed elliptic-curve arithmetic for Phase 3 (fast path), checked against the pure-Python
x962/ec.py reference in test_p3.py. Points are (x, y) integer tuples or None; binary-field elements are
polynomial-basis integers (bit i = coefficient of t^i)."""
from __future__ import annotations

import os
import re
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from cypari import pari  # noqa: E402

try:
    pari("default(parisizemax, 1000000000)")
except Exception:
    pass

_TERM = re.compile(r"t\^(\d+)|\bt\b|\b1\b")


class PrimePari:
    def __init__(self, p: int, a: int, b: int):
        self.p, self.a, self.b = p, a, b
        self.E = pari.ellinit([0, 0, 0, a, b], p)

    def _to(self, P):
        return pari("[0]") if P is None else pari([P[0], P[1]])

    def _from(self, Q):
        if len(Q) == 1:
            return None
        return (int(Q[0]), int(Q[1]))

    def mul(self, k: int, P):
        return self._from(pari.ellmul(self.E, self._to(P), k))

    def add(self, P, Q):
        return self._from(pari.elladd(self.E, self._to(P), self._to(Q)))

    def neg(self, P):
        return None if P is None else (P[0], (-P[1]) % self.p)

    def random_point(self, rng):
        from x962.prime import sqrt_mod_prime
        while True:
            x = rng.randrange(self.p)
            rhs = (pow(x, 3, self.p) + self.a * x + self.b) % self.p
            y = sqrt_mod_prime(rhs, self.p)
            if y is not None:
                return (x, y if rng.randrange(2) else (-y) % self.p)

    def is_valid_x(self, x: int) -> bool:
        rhs = (pow(x, 3, self.p) + self.a * x + self.b) % self.p
        return rhs == 0 or pow(rhs, (self.p - 1) // 2, self.p) == 1

    def lift_x(self, x: int):
        from x962.prime import sqrt_mod_prime
        rhs = (pow(x, 3, self.p) + self.a * x + self.b) % self.p
        y = sqrt_mod_prime(rhs, self.p)
        return None if y is None else (x, y)


class BinaryPari:
    """y^2 + xy = x^3 + a x^2 + b over GF(2^m) = GF(2)[t]/(f)."""

    def __init__(self, m: int, f: int, a: int, b: int):
        self.m, self.f, self.a, self.b = m, f, a, b
        poly = "+".join(f"x^{i}" for i in range(m, -1, -1) if (f >> i) & 1)
        self.g = pari(f"ffgen(Mod(1,2)*({poly}),'t)")
        self._pow = [self.g ** i for i in range(m)]
        self.E = pari.ellinit([1, self.fe(a), 0, 0, self.fe(b)], self.g)

    def fe(self, v: int):
        if v == 0:
            return self.g * 0
        acc = None
        for i in range(v.bit_length()):
            if (v >> i) & 1:
                acc = self._pow[i] if acc is None else acc + self._pow[i]
        return acc

    @staticmethod
    def fi(el) -> int:
        s = str(el)
        if s == "0":
            return 0
        r = 0
        for term in s.split(" + "):
            term = term.strip()
            if term == "1":
                r |= 1
            elif term == "t":
                r |= 2
            else:
                r |= 1 << int(term[2:])
        return r

    def _to(self, P):
        return pari("[0]") if P is None else pari([self.fe(P[0]), self.fe(P[1])])

    def _from(self, Q):
        if len(Q) == 1:
            return None
        return (self.fi(Q[0]), self.fi(Q[1]))

    def mul(self, k: int, P):
        return self._from(pari.ellmul(self.E, self._to(P), k))

    def add(self, P, Q):
        return self._from(pari.elladd(self.E, self._to(P), self._to(Q)))

    def neg(self, P):
        return None if P is None else (P[0], P[0] ^ P[1])

    def random_point(self, rng):
        while True:
            P = self.lift_x(rng.getrandbits(self.m))
            if P is not None:
                return P if rng.randrange(2) else (P[0], P[0] ^ P[1])

    def is_valid_x(self, x: int) -> bool:
        from x962.gf2m import pb_inv, pb_mul, pb_sqr, pb_trace
        if x == 0:
            return True
        f, m = self.f, self.m
        beta = x ^ self.a ^ pb_mul(self.b, pb_inv(pb_sqr(x, f, m), f, m), f, m)
        return pb_trace(beta, f, m) == 0

    def lift_x(self, x: int):
        """A point with abscissa x (either root), via PARI root finding (works for even m too; for odd m
        test_p3.py checks it against the half-trace of x962/ec.py)."""
        xe = self.fe(x)
        X = pari("x")
        pol = X ** 2 + xe * X + (xe ** 3 + self.fe(self.a) * xe ** 2 + self.fe(self.b))
        roots = pari.polrootsmod(pol)
        if len(roots) == 0:
            return None
        return (x, self.fi(roots[0]))
