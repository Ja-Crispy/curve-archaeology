"""Deterministic features of a prime-field curve with known order.

All of these are candidate *discriminators* for Phase 1 (the unexplained
candidate filter); none is a hypothesis by itself. A feature is only ever
compared under the pre-registration rule (CLAUDE.md rule 10).

    f = features(p, a, b, n)   # n = #E(F_p), from curves.count

Contents: trace t = p+1-n and its sign, bit lengths of p, n, t, |t|;
whether bitlen(n) <= bitlen(p) (the undocumented length rule); MOV
embedding degree (smallest k <= 1023 with p^k = 1 mod n, else None);
twist order 2p+2-n; Frobenius discriminant D = t^2-4p with its Kronecker
symbol at every prime l <= 23 (Elkies +1 / Atkin -1 / ramified 0); residues
of n, t, p mod 3, 4, 5, 7, 8, 16; the quadratic character of the curve
discriminant 4a^3+27b^2 and of b; the j-invariant's character; and the
prime-structure group: bounded-effort factorizations of p-1, p+1, n-1, n+1,
the twist order and |D|, with the largest prime factor's bit length and
smoothness bound, plus safe-prime tests ((n-1)/2, (p-1)/2, (p+1)/2 prime).

Bounded effort = PARI trial division to 2^20, then PARI `factor` under
`alarm(seconds)` on each remaining cofactor; anything that times out is
reported as a composite cofactor of known bit length (never guessed).
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

from .pari_env import configure

SMALL_PRIMES = (2, 3, 5, 7, 11, 13, 17, 19, 23)


def kronecker(a: int, n: int) -> int:
    pari = configure()["pari"]
    return int(pari.kronecker(a, n))


def bounded_factor(N: int, trial_limit: int = 1 << 20, alarm_seconds: float = 3.0) -> dict:
    """{"factors": [[p, e], ...] (probable primes), "composite_cofactors": [c, ...],
    "largest_prime_bits", "smooth_bound_bits" (largest prime factor if complete)}."""
    pari = configure()["pari"]
    if N < 0:
        N = -N
    if N in (0, 1):
        return {"factors": [], "composite_cofactors": [], "complete": True, "largest_prime_bits": 0}
    f = pari.factor(N, trial_limit)
    primes, comps = [], []
    for i in range(int(pari.matsize(f)[0])):
        q, e = int(f[i, 0]), int(f[i, 1])
        if int(pari.ispseudoprime(q)):
            primes.append([q, e])
        else:
            comps.append(q)
    remaining = []
    for c in comps:
        try:
            g = pari(f"alarm({max(1, int(round(alarm_seconds)))}, factor({c}))")
            for i in range(int(pari.matsize(g)[0])):
                q, e = int(g[i, 0]), int(g[i, 1])
                if int(pari.ispseudoprime(q)):
                    primes.append([q, e])
                else:
                    remaining.append(q)
        except BaseException as e:   # cypari's AlarmInterrupt derives from KeyboardInterrupt
            if type(e).__name__ != "AlarmInterrupt":
                raise
            remaining.append(c)
    primes.sort()
    largest = max((q for q, _ in primes), default=1)
    return {"factors": [[str(q), e] for q, e in primes], "composite_cofactors": [str(c) for c in remaining],
            "complete": not remaining, "largest_prime_bits": largest.bit_length(),
            "composite_cofactor_bits": [c.bit_length() for c in remaining]}


def embedding_degree(p: int, n: int, limit: int = 1023) -> int | None:
    t = 1
    for k in range(1, limit + 1):
        t = t * p % n
        if t == 1:
            return k
    return None


def is_probable_prime(n: int) -> bool:
    pari = configure()["pari"]
    return n > 1 and bool(int(pari.ispseudoprime(n)))


@dataclass
class Features:
    p_bits: int
    n_bits: int
    length_rule_ok: bool            # bitlen(n) <= bitlen(p)
    trace: str
    trace_sign: int
    trace_bits: int
    n_is_prime: bool
    embedding_degree: int | None
    twist_order: str
    twist_is_prime: bool
    D: str                          # t^2 - 4p
    elkies_atkin: dict = field(default_factory=dict)   # l -> +1/-1/0
    residues: dict = field(default_factory=dict)
    characters: dict = field(default_factory=dict)
    prime_structure: dict = field(default_factory=dict)
    safe_prime: dict = field(default_factory=dict)


def features(p: int, a: int, b: int, n: int, factor_effort: float = 3.0) -> dict:
    t = p + 1 - n
    D = t * t - 4 * p
    twist = 2 * p + 2 - n
    pari = configure()["pari"]
    j = int(pari.Mod(1728 * 4 * a ** 3, p) / pari.Mod(4 * a ** 3 + 27 * b * b, p)) if (4 * a ** 3 + 27 * b * b) % p else None
    f = Features(
        p_bits=p.bit_length(), n_bits=n.bit_length(), length_rule_ok=n.bit_length() <= p.bit_length(),
        trace=str(t), trace_sign=(t > 0) - (t < 0), trace_bits=abs(t).bit_length(),
        n_is_prime=is_probable_prime(n), embedding_degree=embedding_degree(p, n) if is_probable_prime(n) else None,
        twist_order=str(twist), twist_is_prime=is_probable_prime(twist), D=str(D),
        elkies_atkin={str(l): kronecker(D, l) for l in SMALL_PRIMES},
        residues={"n": {str(m): n % m for m in (3, 4, 5, 7, 8, 16)},
                  "t": {str(m): t % m for m in (3, 4, 5, 7, 8, 16)},
                  "p": {str(m): p % m for m in (3, 4, 5, 7, 8, 16)}},
        characters={"disc_4a3_27b2": kronecker((4 * a ** 3 + 27 * b * b) % p, p),
                    "b": kronecker(b % p, p), "j": kronecker(j, p) if j is not None else None,
                    "minus_3": kronecker(-3, p)},
        prime_structure={k: bounded_factor(v, alarm_seconds=factor_effort) for k, v in
                         (("p-1", p - 1), ("p+1", p + 1), ("n-1", n - 1), ("n+1", n + 1), ("twist", twist), ("|D|", abs(D)))},
        safe_prime={"(n-1)/2": is_probable_prime((n - 1) // 2) if n % 2 else False,
                    "(p-1)/2": is_probable_prime((p - 1) // 2), "(p+1)/2": is_probable_prime((p + 1) // 2)},
    )
    return asdict(f)
