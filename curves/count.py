"""Point counting over GF(p) for y^2 = x^3 + a x + b.

* `early_abort_order(p, a, b)` -- PARI `ellsea(E, 1)`: returns 0 as soon as a
  small prime divides #E (a candidate that cannot have prime order), else
  the *full* order. For the X9.62 census this is the hot call (milliseconds
  when it aborts; a full SEA when it does not). Never pass a negative `tors`.
* `full_order(p, a, b)` -- PARI `ellcard` (SEA with seadata).
* `certify_order(p, a, b, N, h=1)` -- PARI-independent certificate that
  #E = N: N in the Hasse interval, N = h n with n a strong probable prime,
  n > 4 sqrt(p) + 4 (so N is the unique multiple of n in the interval) and
  N P = O for `trials` random points P on E computed with x962.ec. This is
  exactly what X9.62 5.1.1.2 / A.3.1 lets a verifier check, and it does not
  depend on PARI being right.
Every function also reports wall time so the Phase 1 budget can be derived
from `test_curves.py`'s timing table.
"""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass

from .pari_env import configure


@dataclass
class CountResult:
    order: int           # 0 if aborted
    aborted: bool
    seconds: float
    method: str


def _E(p: int, a: int, b: int):
    pari = configure()["pari"]
    return pari.ellinit([a % p, b % p], p)


def early_abort_order(p: int, a: int, b: int) -> CountResult:
    pari = configure()["pari"]
    t0 = time.perf_counter()
    n = int(pari.ellsea(_E(p, a, b), 1))
    return CountResult(n, n == 0, time.perf_counter() - t0, "ellsea(E,1)")


def full_order(p: int, a: int, b: int) -> CountResult:
    pari = configure()["pari"]
    t0 = time.perf_counter()
    n = int(pari.ellcard(_E(p, a, b)))
    return CountResult(n, False, time.perf_counter() - t0, "ellcard")


def hasse_interval(p: int) -> tuple[int, int]:
    s = math.isqrt(4 * p)          # floor(2 sqrt p)
    return p + 1 - s - 1, p + 1 + s + 1


def certify_order(p: int, a: int, b: int, N: int, h: int = 1, trials: int = 2, rng=None) -> dict:
    """PARI-independent: is #E(F_p) = N = h n certainly?  See module doc."""
    from x962.ec import PrimeEC
    from x962.prime import miller_rabin
    rng = rng or random.Random(0x5EED)
    lo, hi = hasse_interval(p)
    out = {"N_in_hasse": lo <= N <= hi, "h": h}
    if N % h:
        out["certified"] = False
        out["reason"] = "h does not divide N"
        return out
    n = N // h
    out["n_probable_prime"] = miller_rabin(n, 50, rng)
    # uniqueness: multiples of n in [lo, hi] -- need n > hi - lo
    out["n_unique_multiple_in_hasse"] = n > (hi - lo)
    E = PrimeEC(p, a % p, b % p)
    ok = 0
    for _ in range(trials):
        while True:
            P = E.lift_x(rng.randrange(p))
            if P is not None:
                break
        if E.mul(N, P) is None and E.mul(n, E.mul(h, P)) is None:
            ok += 1
    out["random_points_killed_by_N"] = ok
    out["certified"] = bool(out["N_in_hasse"] and out["n_probable_prime"] and
                            out["n_unique_multiple_in_hasse"] and ok == trials)
    return out


def count_many(curves: list[tuple[int, int, int]], early: bool = True) -> list[CountResult]:
    """Sequential helper (use at most 2 worker processes on the shared box)."""
    f = early_abort_order if early else full_order
    return [f(p, a, b) for p, a, b in curves]
