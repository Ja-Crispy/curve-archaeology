"""Maple base-10^12 chaining: how rand(range) builds integers wider than 10^12."""

from __future__ import annotations

BASE = 10 ** 12


def draws_for_range(R: int) -> int:
    """States consumed for a range of size R: ceil(len(str(R - 1)) / 12)
    (one 12-digit block per draw; the help page's 10^32 example uses 3)."""
    if R <= 1:
        return 1
    return -(-len(str(R - 1)) // 12)


def generate_integer(g, rng=None) -> int:
    """GenerateInteger(range=rng) on a MapleLCG-like `g` (has next_raw())."""
    if rng is None:
        return g.next_raw()
    if isinstance(rng, tuple):
        lo, hi = rng
        R = hi - lo + 1
        return chain(g, R) % R + lo
    R = int(rng)
    return chain(g, R) % R


def chain(g, R: int) -> int:
    """t = x1; then t = 10^12 * t + x_{k} for the remaining draws (before the final irem)."""
    n = draws_for_range(R)
    t = g.next_raw()
    for _ in range(n - 1):
        t = BASE * t + g.next_raw()
    return t
