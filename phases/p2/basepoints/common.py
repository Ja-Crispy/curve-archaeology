"""Shared pieces for Phase 2b base-point work (builder `ysign`).

* pinned curve parameters (two sources each, checked at load time — CLAUDE.md rule 1)
* modular square roots: the canonical root for p = 3 mod 4, a line-by-line port of FreeLIP `zsqrtmod`
  (lip.c sha256 46dc2047…206d, lines 11734–11829), X9.62 D.1.3 Lucas chain and D.1.4 Algorithm 3
* the FreeLIP stream model of the six X9.62 points (research/solvers.md §5) and the D.3.1 process simulator
* the k-independent bit-field analysis that makes the seeded sweep lossless (research/solvers.md §5)

Everything here is pure Python; `gens/core/freelip.py` is the verified generator.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
import sys  # noqa: E402

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from gens.core.freelip import MOD, MULT, DEFAULT_SEED, ZRandom, limbs_of  # noqa: E402
from gens.consumers.freelip import zrandomb  # noqa: E402

# ----------------------------------------------------------------------------- parameters

X962_SEEDS = {"prime192v1": 20000, "prime192v2": 20512, "prime192v3": 20517,
              "prime239v1": 20420, "prime239v2": 20507, "prime239v3": 20509}   # gens/test_vectors.py
NIST4 = {"P-224": "secp224r1", "P-256": "prime256v1", "P-384": "secp384r1", "P-521": "secp521r1"}
DISCARDS_KNOWN = 7


@dataclass(frozen=True)
class Curve:
    name: str
    p: int
    a: int
    b: int
    n: int
    gx: int
    gy: int
    sources: tuple

    @property
    def bits(self) -> int:
        return self.p.bit_length()

    def rhs(self, x: int) -> int:
        return (pow(x, 3, self.p) + self.a * x + self.b) % self.p

    def on_curve(self, x: int, y: int) -> bool:
        return (y * y - self.rhs(x)) % self.p == 0


def legendre(a: int, p: int) -> int:
    a %= p
    if a == 0:
        return 0
    return 1 if pow(a, (p - 1) // 2, p) == 1 else -1


def canonical_root(alpha: int, p: int) -> int | None:
    """alpha^((p+1)/4) for p = 3 mod 4 (= FreeLIP zsqrtmod = X9.62 D.1.4 Algorithm 1); None if not a root."""
    assert p % 4 == 3
    y = pow(alpha, (p + 1) // 4, p)
    return y if (y * y - alpha) % p == 0 else None


def decompress(compressed_hex: str, p: int, a: int, b: int) -> tuple[int, int]:
    """X9.62 4.2.1 / 4.3.4: 02|03 prefix + x -> (x, y) with y parity = prefix & 1."""
    h = compressed_hex[2:] if compressed_hex.startswith("0x") else compressed_hex
    pc = int(h[:2], 16)
    x = int(h[2:], 16)
    assert pc in (2, 3), pc
    alpha = (pow(x, 3, p) + a * x + b) % p
    y = canonical_root(alpha, p)
    assert y is not None
    if (y & 1) != (pc & 1):
        y = p - y
    return x, y


def load_curves() -> dict[str, Curve]:
    """The six X9.62 FreeLIP points and the four NIST targets, each from two independent sources."""
    o = json.load(open(ROOT / "data/params/prime_curves_openssl.json"))["curves"]
    x962 = json.load(open(ROOT / "data/params/x962_examples.json"))["x962-1998-draft"]
    nist = json.load(open(ROOT / "data/params/nist_prime.json"))["fips186-2"]
    out = {}
    for name in X962_SEEDS:
        c = o[name]
        p, a, b, n, gx, gy = (int(c[k], 16) for k in ("p", "a", "b", "n", "gx", "gy"))
        d = x962[name]
        for k, v in (("p", p), ("a", a), ("b", b), ("n", n)):
            assert int(d[k]["hex"], 16) == v, (name, k)
        dx, dy = decompress(d["g_compressed"]["hex"], p, a, b)
        assert (dx, dy) == (gx, gy), f"{name}: X9.62 compressed G != OpenSSL G"
        out[name] = Curve(name, p, a, b, n, gx, gy, ("openssl-3.0.13", "x962-1998-draft(compressed G)"))
    for nname, oname in NIST4.items():
        c = o[oname]
        d = nist[nname]
        p, a, b, n, gx, gy = (int(d[k]["hex"], 16) for k in ("p", "a", "b", "n", "gx", "gy"))
        for k, v in (("p", p), ("a", a), ("b", b), ("n", n), ("gx", gx), ("gy", gy)):
            assert int(c[k], 16) == v, (nname, k)
        out[nname] = Curve(nname, p, a, b, n, gx, gy, ("fips186-2", "openssl-3.0.13"))
    for c in out.values():
        assert c.on_curve(c.gx, c.gy) and c.a == c.p - 3
    return out


# ----------------------------------------------------------------------------- square roots

def jacobi(a: int, n: int) -> int:
    assert n > 0 and n % 2 == 1
    a %= n
    result = 1
    while a:
        while a % 2 == 0:
            a //= 2
            if n % 8 in (3, 5):
                result = -result
        a, n = n, a
        if a % 4 == 3 and n % 4 == 3:
            result = -result
        a %= n
    return result if n == 1 else 0


def zsqrtmod(a: int, p: int) -> int:
    """Port of FreeLIP zsqrtmod(a, p, &s): returns the root s, or 0 when none exists.

    p = 3 mod 4: s = a^((p+1)/4), checked by squaring.  Otherwise Tonelli-Shanks with the smallest prime
    non-residue n found by trial division (3, 5, 7, 11, ...; the Legendre symbol via reciprocity exactly as the
    C does: m = ±zjacobis(p mod n, n) with the sign flipped iff p = n = 3 mod 4).
    """
    a %= p
    if p % 4 == 3:
        s = pow(a, (p + 1) // 4, p)
        return s if (s * s - a) % p == 0 else 0
    q = p - 1
    r = 0
    while q % 2 == 0:
        q //= 2
        r += 1
    n = 3

    def sym(n_):
        m = jacobi(p % n_, n_)
        return -m if ((p & 3) & n_) == 3 else m

    m = sym(n)
    while m != -1:
        while True:
            n += 2
            if n % 3 == 0:
                n += 2
            i = 5
            ok = True
            while i * i <= n:
                if n % i == 0:
                    ok = False
                    break
                i += 2
                if n % i == 0:
                    ok = False
                    break
                i += 4
            if ok:
                break
        m = sym(n)
    z = pow(n, q, p)
    y = z
    t = (q - 1) // 2
    x = pow(a, t, p)
    b = (x * x % p) * a % p          # b = a x^2
    x = a * x % p
    while True:
        if b == 1:
            return x
        t2 = b * b % p
        mm = 1
        while t2 != 1:
            if mm == r:
                return 0
            t2 = t2 * t2 % p
            mm += 1
        if r - mm - 1 < 0:
            # Non-residue for p = 1 mod 4: b = a^q has order 2^r, the `m == r` guard above never fires, and
            # lip.c then runs `for (i = r-m-1; i; i--)` with i = -1 — it does not terminate. A FreeLIP caller
            # must test the Legendre symbol (zjacobi) before zsqrtmod; we return 0 ("no root") here.
            return 0
        t3 = y
        for _ in range(r - mm - 1):
            t3 = t3 * t3 % p
        y = t3 * t3 % p
        r = mm
        x = x * t3 % p
        b = b * y % p


def lucas_uv(P: int, Q: int, k: int, p: int) -> tuple[int, int]:
    """X9.62 D.1.3: U_k mod p, V_k mod p by the binary chain (verified against the recursion in tests)."""
    delta = (P * P - 4 * Q) % p
    inv2 = (p + 1) // 2
    U, V = 1, P % p
    for bit in bin(k)[3:]:
        U, V = U * V % p, (V * V + delta * U * U) * inv2 % p
        if bit == "1":
            U, V = (P * U + V) * inv2 % p, (P * V + delta * U) * inv2 % p
    return U, V


def lucas_recursive(P: int, Q: int, k: int, p: int) -> tuple[int, int]:
    U0, U1, V0, V1 = 0, 1, 2, P % p
    if k == 0:
        return 0, 2 % p
    for _ in range(k - 1):
        U0, U1 = U1, (P * U1 - Q * U0) % p
        V0, V1 = V1, (P * V1 - Q * V0) % p
    return U1 % p, V1 % p


def alg3_step(P: int, Q: int, p: int) -> tuple[str, int | None]:
    """One pass of D.1.4 Algorithm 3 steps 3-5 with k = (p+1)/2 = 2u+1 for p = 4u+1 (used as written for
    any odd p). Returns ('root', y) | ('none', None) | ('retry', None)."""
    k = (p + 1) // 2
    U, V = lucas_uv(P, Q, k, p)
    if (V * V - 4 * Q) % p == 0:
        return "root", V * ((p + 1) // 2) % p
    if U != 1 and U != p - 1:
        return "none", None
    return "retry", None


def alg3_fixed_P(Q: int, p: int, max_P: int = 1000) -> tuple[int | None, int | None]:
    """Rule D7: Algorithm 3 with P = 1, 2, 3, ... until step 4 outputs. Returns (y, P)."""
    for P in range(1, max_P):
        st, y = alg3_step(P, Q, p)
        if st == "root":
            return y, P
    return None, None


# ----------------------------------------------------------------------------- stream model

def stream_states(seed: int, n: int) -> list[int]:
    """The first n zseed states after zrstarts(seed) (state i = seed * MULT^(i+1) mod 2^107-1), ignoring the
    2^-81 rejection (asserted absent for every state we use)."""
    st = seed
    out = [0] * n
    for i in range(n):
        st = st * MULT % MOD
        out[i] = st
    return out


BOUND = {nb: MOD - (MOD % (1 << nb)) for nb in (26, 30, 62)}


def x962_point_trace(curve: Curve, seed: int, nbits: int = 26, discards: int = DISCARDS_KNOWN) -> dict:
    """Replay zrstarts(seed) + discards + zrandomb(p) candidates until the first residue; record the positions
    (research/solvers.md §5) and everything Task A needs. Uses the verified ZRandom (with rejection)."""
    z = ZRandom(seed, nbits=nbits)
    states = []
    L = limbs_of(curve.p, nbits) + 1
    for _ in range(discards):
        z.limb()
        states.append(z.state)
    c = 0
    while True:
        x_raw = 0
        for _ in range(L):
            x_raw = (x_raw << nbits) | z.limb()
            states.append(z.state)
        x = x_raw % curve.p
        alpha = curve.rhs(x)
        if alpha == 0 or legendre(alpha, curve.p) == 1:
            break
        c += 1
    assert x == curve.gx, f"{curve.name}: replay does not reach Gx"
    j_x = discards + (c + 1) * L
    assert len(states) == j_x
    # the next draws after x (states only; limbs = low bits)
    after = []
    for _ in range(4 * L + 8):
        z.limb()
        after.append(z.state)
    return {"seed": seed, "nbits": nbits, "L": L, "c": c, "x_raw": x_raw, "k": x_raw // curve.p, "x": x,
            "alpha": alpha, "j_x": j_x, "states": states, "after": after, "zr_after": z}


def run_process(curve: Curve, seed: int, nbits: int, discards: int, submodel: str = "det",
                max_candidates: int = 400, max_P: int = 200) -> dict:
    """H-B1 process: zrstarts(seed); `discards` single draws; zrandomb(p) candidates until a point is found.
    submodel 'det': accept the first residue (FreeLIP zsqrtmod / Algorithm 1); 'alg3': D.1.4 Algorithm 3 with
    P = zrandomb(p) per attempt (a non-residue is only detected when step 5 fires)."""
    z = ZRandom(seed, nbits=nbits)
    for _ in range(discards):
        z.limb()
    L = limbs_of(curve.p, nbits) + 1
    draws = discards
    for c in range(max_candidates):
        x = zrandomb(z, curve.p)
        draws += L
        alpha = curve.rhs(x)
        if alpha == 0:
            return {"x": x, "y": 0, "c": c, "draws": draws, "x_pos": draws - L, "P_attempts": 0}
        if submodel == "det":
            if legendre(alpha, curve.p) == 1:
                return {"x": x, "y": zsqrtmod(alpha, curve.p), "c": c, "draws": draws, "x_pos": draws - L,
                        "P_attempts": 0}
            continue
        assert submodel == "alg3"
        for att in range(max_P):
            P = zrandomb(z, curve.p)
            draws += L
            st, y = alg3_step(P, alpha, curve.p)
            if st == "root":
                return {"x": x, "y": y, "c": c, "draws": draws, "x_pos": draws - (att + 2) * L,
                        "P_attempts": att + 1}
            if st == "none":
                break
        else:
            raise RuntimeError("Algorithm 3 did not terminate")
    raise RuntimeError("no point")


# ----------------------------------------------------------------------------- known-field analysis

@dataclass(frozen=True)
class Field:
    limb: int          # limb index, 0 = least significant limb of x_raw
    u: int             # field = bits [u, u + width) of that limb
    width: int
    case: str          # 'carry' | 'borrow'


def k_max(p: int, nbits: int, L: int) -> int:
    """K: x_raw = Gx + k p with 0 <= k < K, x_raw < 2^(nbits L)."""
    return ((1 << (nbits * L)) - 1) // p + 1


def known_fields(p: int, nbits: int, L: int) -> list[Field]:
    """For every limb, the widest bit-field whose value over all k in [0, K) takes at most 2 values
    (G's field, or G's field ± 1 from one carry/borrow), by the bound (K-1) * min(p mod 2^w, 2^w - p mod 2^w)
    < 2^u. Target-independent; exact allowed sets are computed per target by `allowed_values`."""
    K = k_max(p, nbits, L)
    out = []
    for j in range(L):
        base = nbits * j
        best = None
        for width in range(nbits, 0, -1):
            for u in range(base, base + nbits - width + 1):
                w = u + width
                pw = p % (1 << w)
                c = min(pw, (1 << w) - pw)
                if (K - 1) * c < (1 << u):
                    best = Field(j, u - base, width, "carry" if pw <= (1 << w) - pw else "borrow")
                    break
            if best:
                break
        if best:
            out.append(best)
    return out


def allowed_values(g: int, p: int, nbits: int, L: int, f: Field) -> set[int]:
    """Exact set of values the field f takes over x_raw = g + k p, 0 <= k < K."""
    K = k_max(p, nbits, L)
    u = nbits * f.limb + f.u
    w = u + f.width
    gw = g % (1 << w)
    pw = p % (1 << w)
    if f.case == "carry":
        lo, hi = gw, gw + (K - 1) * pw
    else:
        lo, hi = gw - (K - 1) * ((1 << w) - pw), gw
    m = (1 << f.width) - 1
    return {(v & m) for v in range(lo >> u, (hi >> u) + 1)}


def window_value(limbs: list[int], nbits: int, top_first: bool) -> int:
    x = 0
    seq = limbs if top_first else reversed(limbs)
    for v in seq:
        x = (x << nbits) | v
    return x


def structured_dates() -> list[int]:
    import datetime as dt
    out = []
    d = dt.date(1997, 1, 1)
    while d <= dt.date(1999, 12, 31):
        y, m, dd = d.year, d.month, d.day
        out += [int(f"{y:04d}{m:02d}{dd:02d}"), int(f"{m:02d}{dd:02d}{y:04d}"), int(f"{dd:02d}{m:02d}{y:04d}")]
        d += dt.timedelta(days=1)
    return out


def srand48_timestamps() -> list[int]:
    """The ten srand48 arguments of the seed program, read from in-repo results (not retyped)."""
    from solvers.tests import EXPECTED
    ts = sorted({t for t, _ in EXPECTED.values()})
    binsum = json.load(open(ROOT / "phases/p1/binary/results_extended_summary.json"))
    ts += sorted({r["srand48_arg"] for r in binsum["runs"]})
    assert len(ts) == 10, ts
    return ts


def structured_seeds(main_limit: int = 1 << 20, window: int = 3600) -> list[int]:
    s = set()
    for d in structured_dates():
        if d >= main_limit:
            s.add(d)
    for t in srand48_timestamps():
        for base in (t, t // 2, 2 * t):
            for v in range(base - window, base + window + 1):
                if v >= main_limit and v > 0:
                    s.add(v)
    return sorted(s)
