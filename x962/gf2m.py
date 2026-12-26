"""GF(2^m) arithmetic in polynomial basis and in a type-T Gaussian normal
basis, plus the basis-conversion matrices of FIPS 186-2 Appendix 6.8/6.9.

Conventions (FIPS 186-2 App. 6 / 6.2, quoted in research/x962.md):

* Polynomial basis: an element is the integer whose bit i is the
  coefficient of t^i; the hex strings in the standards are these integers.
* Normal basis: an element is the bit string (a0 a1 ... a_{m-1}) with
  a0 *leftmost*, a_i the coefficient of theta^(2^i). As an integer of m bits,
  a_i is bit (m-1-i). Squaring is a right circular shift of the string
  (App. 6.2). The hex strings in the standards are these m-bit integers.
* Multiplication in the GNB (App. 6.2, T even): with p = Tm+1 and u of
  order T mod p, F(2^i u^j mod p) = i; the product's coordinate c_k is
  F(u, v) = sum_{k=1}^{p-2} u_{F(k+1)} v_{F(p-k)} evaluated on the inputs
  circularly left-shifted k times.
* NB -> PB (App. 6.9): p = n G where the rows of G are the PB bit strings of
  beta, beta^2, beta^4, ..., beta^(2^(m-1)); the top row (beta) is printed.
* PB -> NB (App. 6.8): n = p G' with rows beta'^(m-1), ..., beta'^2, beta', 1
  in NB (ordinary powers: beta' is the NB representation of t); the
  second-to-last row (beta') is printed; G' = G^-1.

The conversion is verified in test_x962.py three independent ways: the
published NB and PB values of every B- and K-curve base point and b map
onto each other; the printed top row generates a basis in which the
App. 6.2 GNB multiplication rule is a ring homomorphism onto PB
multiplication; and G' from App. 6.8 is the inverse of G from App. 6.9.
"""

from __future__ import annotations

from dataclasses import dataclass


# ---------------------------------------------------------------- polynomial basis

def pb_mul(a: int, b: int, f: int, m: int) -> int:
    """Carry-less product reduced mod the field polynomial f (degree m)."""
    r = 0
    while b:
        if b & 1:
            r ^= a
        b >>= 1
        a <<= 1
        if (a >> m) & 1:
            a ^= f
    return r


def pb_sqr(a: int, f: int, m: int) -> int:
    return pb_mul(a, a, f, m)


def pb_pow(a: int, e: int, f: int, m: int) -> int:
    r = 1
    while e:
        if e & 1:
            r = pb_mul(r, a, f, m)
        a = pb_mul(a, a, f, m)
        e >>= 1
    return r


def pb_inv(a: int, f: int, m: int) -> int:
    """Inverse by extended Euclid on polynomials over GF(2)."""
    if a == 0:
        raise ZeroDivisionError
    u, v = a, f
    g1, g2 = 1, 0
    while u != 1:
        j = u.bit_length() - v.bit_length()
        if j < 0:
            u, v = v, u
            g1, g2 = g2, g1
            j = -j
        u ^= v << j
        g1 ^= g2 << j
    return g1 % (1 << m) if g1.bit_length() <= m else _pb_reduce(g1, f, m)


def _pb_reduce(a: int, f: int, m: int) -> int:
    while a.bit_length() > m:
        a ^= f << (a.bit_length() - 1 - m)
    return a


def pb_trace(a: int, f: int, m: int) -> int:
    t = a
    for _ in range(m - 1):
        t = pb_sqr(t, f, m) ^ a
    assert t in (0, 1)
    return t


def is_irreducible(f: int, m: int) -> bool:
    """Ben-Or test: f irreducible iff gcd(f, t^(2^i) - t) = 1 for i <= m/2."""
    x = 2
    for _ in range(m // 2):
        x = pb_sqr(x, f, m)
        if _pb_gcd(x ^ 2, f) != 1:
            return False
    return True


def _pb_gcd(a: int, b: int) -> int:
    while b:
        while a.bit_length() >= b.bit_length() and a:
            a ^= b << (a.bit_length() - b.bit_length())
        a, b = b, a
    return a


# ---------------------------------------------------------------- Gaussian normal basis

def gnb_f_table(m: int, T: int) -> list[int]:
    """F(1..p-1) of FIPS 186-2 App. 6.2 step 3 (p = Tm+1)."""
    p = T * m + 1
    # u: an integer of order T modulo p (step 2) -- the smallest such
    u = None
    for cand in range(2, p):
        x, k = 1, 0
        while True:
            x = x * cand % p
            k += 1
            if x == 1:
                break
        if k == T:
            u = cand
            break
    if u is None:
        raise ValueError(f"no element of order {T} mod {p}: no type-{T} GNB for m={m}")
    F = [0] * p
    w = 1
    for _ in range(T):
        n = w
        for i in range(m):
            F[n] = i
            n = 2 * n % p
        w = u * w % p
    return F


@dataclass
class GNB:
    m: int
    T: int
    F: list[int]

    @classmethod
    def make(cls, m: int, T: int) -> "GNB":
        if T % 2:
            raise NotImplementedError("FIPS 186-2 App. 6.2 states the rule for even T only")
        return cls(m, T, gnb_f_table(m, T))

    # bit strings: a_i is bit (m-1-i) of the integer
    def bit(self, a: int, i: int) -> int:
        return (a >> (self.m - 1 - i)) & 1

    def lshift(self, a: int) -> int:
        """Circular left shift of the m-bit string (a1 a2 ... a_{m-1} a0)."""
        m = self.m
        return ((a << 1) & ((1 << m) - 1)) | (a >> (m - 1))

    def rshift(self, a: int) -> int:
        m = self.m
        return (a >> 1) | ((a & 1) << (m - 1))

    def sqr(self, a: int) -> int:
        """App. 6.2: a^2 = (a_{m-1} a0 a1 ... a_{m-2})."""
        return self.rshift(a)

    def _F(self, u: int, v: int) -> int:
        p = self.T * self.m + 1
        s = 0
        for k in range(1, p - 1):
            s ^= self.bit(u, self.F[k + 1]) & self.bit(v, self.F[p - k])
        return s

    def mul(self, a: int, b: int) -> int:
        u, v = a, b
        c = 0
        for _ in range(self.m):
            c = (c << 1) | self._F(u, v)
            u, v = self.lshift(u), self.lshift(v)
        return c

    @property
    def one(self) -> int:
        return (1 << self.m) - 1          # "the element 1 is represented by the all-1 bit string"


# ---------------------------------------------------------------- basis conversion

@dataclass
class BasisConversion:
    m: int
    f: int                     # field polynomial (integer)
    rows_nb_to_pb: list[int]   # G of App. 6.9: row i = PB string of beta^(2^i)
    rows_pb_to_nb: list[int]   # G' of App. 6.8: row i = NB string of beta'^(m-1-i), i.e. of t^(m-1-i)

    @classmethod
    def from_top_row(cls, m: int, f: int, top_row: int) -> "BasisConversion":
        """Build G from the App. 6.9 printed top row (beta in PB), then G' = G^-1."""
        rows = [top_row]
        for _ in range(m - 1):
            rows.append(pb_sqr(rows[-1], f, m))
        inv = _gf2_matrix_inverse(rows, m)
        return cls(m, f, rows, inv)

    def nb_to_pb(self, n: int) -> int:
        """p = n G: XOR of the rows selected by the NB coordinates (a0 leftmost)."""
        p = 0
        for i in range(self.m):
            if (n >> (self.m - 1 - i)) & 1:
                p ^= self.rows_nb_to_pb[i]
        return p

    def pb_to_nb(self, p: int) -> int:
        """n = p G' with G' = G^-1; the row index is the PB bit position read
        in the same (leftmost-first) order as App. 6.8 writes the rows."""
        n = 0
        for i in range(self.m):
            if (p >> (self.m - 1 - i)) & 1:
                n ^= self.rows_pb_to_nb[i]
        return n

    def second_to_last_row(self) -> int:
        return self.rows_pb_to_nb[self.m - 2]


def _gf2_matrix_inverse(rows: list[int], m: int) -> list[int]:
    """Invert an m x m GF(2) matrix given as row bit strings (leftmost bit =
    column 0, i.e. bit (m-1)). Gauss-Jordan on [A | I]."""
    A = [(r << m) | (1 << (m - 1 - i)) for i, r in enumerate(rows)]   # [A | e_i]
    col_bit = lambda r, c: (r >> (2 * m - 1 - c)) & 1
    for c in range(m):
        piv = next((i for i in range(c, m) if col_bit(A[i], c)), None)
        if piv is None:
            raise ValueError("matrix is singular: the printed row does not generate a basis")
        A[c], A[piv] = A[piv], A[c]
        for i in range(m):
            if i != c and col_bit(A[i], c):
                A[i] ^= A[c]
    return [r & ((1 << m) - 1) for r in A]
