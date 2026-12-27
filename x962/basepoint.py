"""Base-point selection, X9.62-1998 Annex A.3.1 with D.3.1 (reference).

A.3.1 (Finding a Point of Large Prime Order), quoted from the pinned draft:
    Input: a prime n, a positive integer h not divisible by n, and E with
    #E(Fq) = u.  1. Generate a random point R (not O) on E (Annex D.3.1).
    2. Set G = hR.  3. If G = O then go to step 1.  4. Set Q = nG.
    5. If Q != O then output "wrong order" and stop.  6. Output G.

D.3.1 (Finding a Point on an Elliptic Curve), prime case:
    1. Choose a random integer x with 0 <= x < p.  2. Set alpha = x^3+ax+b
    mod p.  3. If alpha = 0 then output (x, 0) and stop.  4. Look for a
    square root beta of alpha mod p (D.1.4).  5. If no square root exists
    go to step 1.  6. Output (x, beta).
    (Binary case: solve z^2 + z = x + a + b x^-2 for z, y = x z.)

This is the *procedure*; which PRNG fed step 1 of D.3.1 in 1997-98 is the
Phase 2 question (FreeLIP `zrandom` for the X9.62 examples, open for the
NIST P-224/256/384/521 and binary base points). `find_point` therefore
takes the random x values from a caller-supplied iterator so that any
period generator can be plugged in and the exact number of consumed
draws is observable. D.1.4 leaves the choice of square root to the
implementation; `root_choice` fixes it (principal root, or its negative).
"""

from __future__ import annotations

from typing import Callable, Iterator

from .ec import BinaryEC, Point, PrimeEC


def find_point(E: PrimeEC | BinaryEC, xs: Iterator[int], root_choice: str = "principal") -> tuple[Point, int]:
    """D.3.1: consume x candidates until one lifts to a point. Returns (R,
    number of x values consumed). `root_choice` in {"principal", "negative"}."""
    tried = 0
    for x in xs:
        tried += 1
        if isinstance(E, PrimeEC):
            x %= E.p
        else:
            x &= (1 << E.m) - 1
        R = E.lift_x(x)
        if R is None:
            continue
        if root_choice == "negative":
            R = E.neg(R)
        elif root_choice != "principal":
            raise ValueError(root_choice)
        return R, tried
    raise RuntimeError("x iterator exhausted without a point")


def base_point(E: PrimeEC | BinaryEC, n: int, h: int, xs: Iterator[int], root_choice: str = "principal",
               max_rounds: int = 1000) -> dict:
    """A.3.1: G = h R for a random point R; "wrong order" if n G != O."""
    consumed = 0
    for _ in range(max_rounds):
        R, k = find_point(E, xs, root_choice)
        consumed += k
        G = E.mul(h, R)
        if G is None:
            continue
        if E.mul(n, G) is not None:
            return {"status": "wrong order", "R": R, "G": G, "x_consumed": consumed}
        return {"status": "ok", "R": R, "G": G, "x_consumed": consumed}
    raise RuntimeError("no point of order n found")


def check_base_point(E: PrimeEC | BinaryEC, G: Point, n: int, h: int) -> dict:
    """The validation half: G on E, n G = O, and (h R = G for some R) is
    implied when gcd-free; report the facts a Phase 2 search needs."""
    return {"on_curve": E.on_curve(G), "nG_is_O": E.mul(n, G) is None,
            "G_not_O": G is not None}
