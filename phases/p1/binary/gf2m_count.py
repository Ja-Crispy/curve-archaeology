"""Point counting over GF(2^m) for y^2 + xy = x^3 + a x^2 + b, with a
PARI-independent certificate for the orders that matter.

Counting path (Step 0 of the Phase 1 Step 2 task): PARI 2.15.4 `ellcard` on
a curve over `ffgen(Mod(1,2)*f)`, the field being defined by the NIST
polynomial `f` itself (not PARI's own default irreducible), so that the
polynomial-basis b of the standards is used verbatim: bit i of b is the
coefficient of g^i.  PARI's embedded documentation of `ellcard` says that in
characteristic 2 it uses "Mestre's" algorithm (the AGM method), in
O~(p^2 n^2) -- which is why the count takes milliseconds where SEA over a
prime field of the same size takes seconds.  That claim is [FS]; what this
module relies on is the empirical check in `test_binary.py`: the count
reproduces h*n for all ten NIST binary curves (B- and K-, 163..571) pinned
in data/params/nist_binary.json.

Certificate (`certify_cofactor2_order`): for an order N = 2 n returned by
PARI, with n a strong probable prime and n > 4*sqrt(q) + 4, the Hasse
interval [q+1-2sqrt(q), q+1+2sqrt(q)] has width < n and so contains at most
one multiple of n.  If a random point P on the curve (computed with the
pure-Python x962.ec.BinaryEC arithmetic, which knows nothing of PARI) has
N P = O and 2 P != O, then ord(P) in {n, 2n} divides #E, so n | #E, so
#E = N.  This is the GF(2^m) version of curves/count.py's certify_order and
of what X9.62 5.1.1.2 lets a verifier check.
"""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, asdict

from curves.pari_env import configure
from x962.ec import BinaryEC
from x962.gf2m import pb_mul


@dataclass
class Count2m:
    order: int
    seconds: float
    method: str = "pari-2.15.4 ellcard over ffgen(Mod(1,2)*f) [Mestre/AGM, p=2]"


class Gf2mCounter:
    """One PARI field per (m, f); reused across the candidates of a run."""

    def __init__(self, m: int, poly_exponents: list[int]):
        self.m = m
        self.poly_exponents = list(poly_exponents)
        self.f = sum(1 << e for e in poly_exponents)
        self.q = 1 << m
        self.pari = configure()["pari"]
        polystr = "+".join(f"x^{e}" for e in poly_exponents)
        self.var = f"g{m}"
        self.pari(f"{self.var} = ffgen(Mod(1,2)*({polystr}), '{self.var})")

    def elem(self, v: int):
        """Polynomial-basis integer -> PARI field element (bit i -> g^i)."""
        if v == 0:
            return self.pari(f"0*{self.var}")
        return self.pari("+".join(f"{self.var}^{i}" for i in range(self.m) if (v >> i) & 1))

    def ellinit(self, a: int, b: int):
        return self.pari.ellinit([1, self.elem(a), 0, 0, self.elem(b)])

    def count(self, a: int, b: int) -> Count2m:
        if b == 0:
            raise ValueError("b = 0: singular curve")
        t0 = time.perf_counter()
        N = int(self.pari.ellcard(self.ellinit(a, b)))
        return Count2m(N, time.perf_counter() - t0)

    def pari_random_point_check(self, a: int, b: int, N: int, rng: random.Random) -> bool:
        """Independent-code-path check inside PARI: N * P == O for a random
        point P (group law, not the AGM counter).  Cheap enough for 1000s."""
        E = self.ellinit(a, b)
        for _ in range(64):
            x = rng.getrandbits(self.m)
            try:
                ys = self.pari.ellordinate(E, self.elem(x))
            except Exception:
                continue
            if len(ys) == 0:
                continue
            P = [self.elem(x), ys[0]]
            return bool(self.pari.ellmul(E, P, N) == self.pari("[0]"))
        raise RuntimeError("no point found in 64 random x")


def hasse_interval(q: int) -> tuple[int, int]:
    s = math.isqrt(4 * q)
    return q + 1 - s - 1, q + 1 + s + 1


def is_probable_prime(n: int, rounds: int = 50, rng: random.Random | None = None) -> bool:
    """Miller-Rabin with random bases (X9.62 A.2.2 flavour), via gmpy2 when
    present (same algorithm, faster), else pure Python."""
    if n < 2:
        return False
    for p in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if n % p == 0:
            return n == p
    try:
        import gmpy2
        return bool(gmpy2.is_prime(n, rounds))
    except ImportError:
        pass
    rng = rng or random.Random(0x2B1)
    d, s = n - 1, 0
    while d % 2 == 0:
        d //= 2
        s += 1
    for _ in range(rounds):
        a = rng.randrange(2, n - 1)
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


def embedding_degree(q: int, n: int, limit: int = 1023) -> int | None:
    """Smallest k <= limit with q^k = 1 mod n (the MOV degree), else None."""
    x = q % n
    acc = 1
    for k in range(1, limit + 1):
        acc = acc * x % n
        if acc == 1:
            return k
    return None


def certify_cofactor2_order(m: int, poly_exponents: list[int], a: int, b: int, N: int,
                            trials: int = 2, rng: random.Random | None = None) -> dict:
    """PARI-independent certificate that #E(GF(2^m)) = N = 2 n, n prime.  See module doc."""
    rng = rng or random.Random(0x5EED)
    q = 1 << m
    f = sum(1 << e for e in poly_exponents)
    lo, hi = hasse_interval(q)
    out = {"N_in_hasse": lo <= N <= hi, "N_even": N % 2 == 0}
    if N % 2:
        out.update(certified=False, reason="N odd")
        return out
    n = N // 2
    out["n_probable_prime"] = is_probable_prime(n, 50)
    out["n_unique_multiple_in_hasse"] = n > (hi - lo)
    E = BinaryEC(m, f, a, b)
    t0 = time.perf_counter()
    ok = 0
    for _ in range(trials):
        while True:
            P = E.lift_x(rng.getrandbits(m))
            if P is not None and P[0] != 0:
                break
        assert E.on_curve(P)
        if E.mul(N, P) is None and E.add(P, P) is not None:
            ok += 1
    out["random_points_NP_is_O_and_2P_not_O"] = f"{ok}/{trials}"
    out["seconds"] = round(time.perf_counter() - t0, 3)
    out["certified"] = bool(out["N_in_hasse"] and out["n_probable_prime"]
                            and out["n_unique_multiple_in_hasse"] and ok == trials)
    return out


def twist_order(q: int, N: int) -> int:
    """#E'(GF(q)) for the quadratic twist (a -> a + c with Tr(c) = 1): 2q + 2 - N."""
    return 2 * q + 2 - N
