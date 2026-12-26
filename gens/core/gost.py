"""GOST R 34.10-94 parameter generation: the two LCGs and procedures A / A' / B / B'.

Sources (fetched; hashes in research/gens.md): RFC 4357 §11.3 (the
GostR3410-94-ParamSetParameters with their validation parameters x0, c:
"id-GostR3410-94-a" = procedure A (16-bit LCG) and "id-GostR3410-94-bBis" =
procedure B' (32-bit LCG)); Bouncy Castle GOST3410ParametersGenerator.java
(the reference implementation whose structure this port follows).

The generators (GOST R 34.10-94 §6, as implemented in BC):
    16-bit:  y_{i+1} = (19381    * y_i + c) mod 2^16     x0, c < 2^16
    32-bit:  y_{i+1} = (97781173 * y_i + c) mod 2^32     x0, c < 2^32

Procedure A (16-bit) for a t-bit prime: t_0 = t, t_{i+1} = floor(t_i / 2) while
t_i >= 17; p_s = 0x8003; then for m = s-1 .. 0: rm = floor(t_m / 16);
  (6) draw rm LCG words y_1..y_rm from y_0;  Y_m = sum y_j 2^{16 j} (j = 0..rm-1);
  (8) y_0 = y_rm;
  (9) N = ceil(2^{t_m - 1} / p_{m+1}) + floor(2^{t_m - 1} * Y_m / (p_{m+1} * 2^{16 rm})),  N += 1 if odd
 (11) for k = 0, 2, 4, ...: p_m = p_{m+1} (N + k) + 1;  if p_m > 2^{t_m} go to (6);
      accept if 2^{p_{m+1}(N+k)} = 1 (mod p_m) and 2^{N+k} != 1 (mod p_m).
Returns (p_0, p_1) = (p, q) and the final y_0. Procedure A' is the same with
32-bit words (p_s = 0x8000000B, rm = floor(t_m / 32), t_i >= 33).
Procedure B / B' (1024-bit p with 256-bit q): q = A(256), Q = A(512) (each
continuing the LCG from the previous y_0), then p = q Q (N + k) + 1 with
N from 64 (16-bit) / 32 (32-bit) words of Y: N = ceil(2^1023 / (qQ)) +
floor(2^1023 Y / (qQ 2^1024)), N += 1 if odd; accept when
2^{qQ(N+k)} = 1 and 2^{q(N+k)} != 1 (mod p).

Bouncy Castle uses floor for the FIRST term of step 9 (BigInteger.divide);
the task brief notes the standard wants a ceiling. gens/test_vectors.py runs
both against the RFC 4357 parameter sets and records which reproduces them
(`ceil_first_term`).
"""

from __future__ import annotations

A16, M16 = 19381, 1 << 16
A32, M32 = 97781173, 1 << 32


class GostLCG:
    """y <- (a*y + c) mod 2^w, w in {16, 32}."""

    __slots__ = ("a", "m", "c", "state", "w")

    def __init__(self, x0: int, c: int, width: int = 16):
        if width == 16:
            self.a, self.m = A16, M16
        elif width == 32:
            self.a, self.m = A32, M32
        else:
            raise ValueError("width must be 16 or 32")
        self.w = width
        self.c = c % self.m
        self.state = x0 % self.m

    def seed(self, x0: int) -> None:
        self.state = x0 % self.m

    def next_raw(self) -> int:
        self.state = (self.a * self.state + self.c) % self.m
        return self.state

    def words(self, n: int) -> list[int]:
        return [self.next_raw() for _ in range(n)]


def _ceil_div(a: int, b: int) -> int:
    return -(-a // b)


def procedure_A(x0: int, c: int, t: int, width: int = 16, ceil_first_term: bool = True):
    """Procedure A (width 16) / A' (width 32). Returns (p, q, y0_final).
    p is a t-bit prime, q = p_1 the prime dividing p - 1."""
    g = GostLCG(x0, c, width)
    w = width
    ts = [t]
    while ts[-1] >= (17 if w == 16 else 33):
        ts.append(ts[-1] // 2)
    s = len(ts) - 1
    p = [0] * (s + 1)
    p[s] = 0x8003 if w == 16 else 0x8000000B
    y0 = x0 % g.m
    m = s - 1
    while m >= 0:
        rm = ts[m] // w
        while True:                                   # step 6
            ys = [y0] + [0] * rm
            g.state = y0
            for j in range(rm):
                ys[j + 1] = g.next_raw()
            Y = sum(ys[j] << (w * j) for j in range(rm))
            y0 = ys[rm]                               # step 8
            top = 1 << (ts[m] - 1)
            first = _ceil_div(top, p[m + 1]) if ceil_first_term else top // p[m + 1]
            N = first + (top * Y) // (p[m + 1] << (w * rm))
            if N % 2 == 1:
                N += 1
            k = 0
            found = False
            while True:                               # step 11
                pm = p[m + 1] * (N + k) + 1
                if pm > (1 << ts[m]):
                    break                             # step 12 -> back to 6
                if pow(2, p[m + 1] * (N + k), pm) == 1 and pow(2, N + k, pm) != 1:
                    p[m] = pm
                    found = True
                    break
                k += 2
            if found:
                break
        m -= 1
    return p[0], p[1], y0


def procedure_B(x0: int, c: int, width: int = 16, ceil_first_term: bool = True):
    """Procedure B (width 16) / B' (width 32): 1024-bit p, 256-bit q. Returns (p, q)."""
    w = width
    q, _, y0 = procedure_A(x0, c, 256, w, ceil_first_term)
    Q, _, y0 = procedure_A(y0, c, 512, w, ceil_first_term)
    g = GostLCG(y0, c, w)
    nwords = 1024 // w
    tp = 1024
    while True:                                       # step 3
        ys = [y0] + [0] * nwords
        g.state = y0
        for j in range(nwords):
            ys[j + 1] = g.next_raw()
        Y = sum(ys[j] << (w * j) for j in range(nwords))
        y0 = ys[nwords]                               # step 5
        qQ = q * Q
        top = 1 << (tp - 1)
        first = _ceil_div(top, qQ) if ceil_first_term else top // qQ
        N = first + (top * Y) // (qQ << 1024)
        if N % 2 == 1:
            N += 1
        k = 0
        while True:                                   # step 8
            p = qQ * (N + k) + 1
            if p > (1 << tp):
                break                                 # step 9 -> back to 3
            if pow(2, qQ * (N + k), p) == 1 and pow(2, q * (N + k), p) != 1:
                return p, q
            k += 2
