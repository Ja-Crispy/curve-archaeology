"""shuffle.py -- invert Fisher-Yates variants to the draw sequence, then
fingerprint *that* (PROPOSAL.md §4 / Phase 6).

Working core
------------
Three forward shuffles of range(n), each driven by a draw(k) callable that
returns an integer in [0, k) (the generator adapter: `% n`, high-multiply,
float scaling, rejection -- the adapter is part of the hypothesis):

    'knuth_down'   for i in n-1 .. 1:   j = draw(i+1); swap(P[i], P[j])   (Durstenfeld / Knuth P)
    'knuth_up'     for i in 0 .. n-2:   j = i + draw(n-i); swap(P[i], P[j])
    'inside_out'   for i in 0 .. n-1:   j = draw(i+1); P[i] = P[j]; P[j] = i

and the exact inverses `invert_<variant>(P)` -> draw sequence, verified by
round-trip (forward(invert(P)) == P) in solvers/tests.py on random
permutations; each inverse is applied to P and to P^-1 because an S-box
table may be published as either. `low_bit_periodicity(draws, bits)` is the
low-bit test: an LCG mod 2^k driven `% n` leaks period-2^b patterns in the
low b bits of the draws.

TODO
----
- [ ] forward tests for skip-duplicates, argsort (sort-by-random-key) and
      naive (swap with draw(n) every step) shuffles
- [ ] draw adapters: `% n`, `(k * word) >> bits`, `int(k * u)` for u in
      [0,1), rejection sampling with retry; each generator in gens/ gets the
      full adapter set
- [ ] bucketed-prefix exhaustive state scanner for 32-bit generators and the
      interval-CVP recovery for 48-bit ones (an in-range draw is an interval
      constraint on the state: reuse _lattice.HNPInstance with per-draw
      bounds)
- [ ] regression targets: MD2 S-table (RFC 1319), RC2 PITABLE (RFC 2268,
      828 pi digits, 21 discards), Kuznyechik/Streebog pi via TKlog over
      0x11D, synthetic S-box set from a known rand() seed
"""

from __future__ import annotations

from collections import Counter


def forward(variant: str, n: int, draws: list[int]) -> list[int]:
    P = list(range(n))
    it = iter(draws)
    if variant == "knuth_down":
        for i in range(n - 1, 0, -1):
            j = next(it)
            assert 0 <= j <= i
            P[i], P[j] = P[j], P[i]
    elif variant == "knuth_up":
        for i in range(n - 1):
            j = i + next(it)
            assert i <= j < n
            P[i], P[j] = P[j], P[i]
    elif variant == "inside_out":
        P = [0] * n
        for i in range(n):
            j = next(it)
            assert 0 <= j <= i
            P[i] = P[j]
            P[j] = i
    else:
        raise ValueError(variant)
    return P


def invert_knuth_down(P: list[int]) -> list[int]:
    return invert_by_simulation("knuth_down", P)


def invert_knuth_up(P: list[int]) -> list[int]:
    return invert_by_simulation("knuth_up", P)


def invert_inside_out(P: list[int]) -> list[int]:
    return invert_by_simulation("inside_out", P)


def invert_by_simulation(variant: str, P: list[int]) -> list[int]:
    """Exact inverse for all three variants. For the two swap variants the
    forward process is replayed on the identity: before step i the value
    P[i] (final after the step) must sit at the slot j the swap takes it
    from, so j = current position of P[i]. The inside-out variant is undone
    from the last step backwards."""
    n = len(P)
    draws = []
    if variant == "knuth_down":
        A = list(range(n))
        pos = {v: i for i, v in enumerate(A)}
        for i in range(n - 1, 0, -1):
            j = pos[P[i]]            # P[i] is final after this step: it must come from slot j
            if j > i:
                raise ValueError("not a knuth_down permutation")
            draws.append(j)
            A[i], A[j] = A[j], A[i]
            pos[A[i]], pos[A[j]] = i, j
        return draws
    if variant == "knuth_up":
        A = list(range(n))
        pos = {v: i for i, v in enumerate(A)}
        for i in range(n - 1):
            j = pos[P[i]]
            if j < i:
                raise ValueError("not a knuth_up permutation")
            draws.append(j - i)
            A[i], A[j] = A[j], A[i]
            pos[A[i]], pos[A[j]] = i, j
        return draws
    if variant == "inside_out":
        # Undo from the end: step i set A[i] = A[j]; A[j] = i. So after step i,
        # value i sits at slot j: j = position of value i in the array after all
        # later steps are undone.
        A = list(P)
        pos = {v: i for i, v in enumerate(A)}
        for i in range(n - 1, -1, -1):
            j = pos[i]
            if j > i:
                raise ValueError("not an inside_out permutation")
            draws.append(j)
            # undo: before the step, A[j] held the value now at A[i] (if j != i)
            A[j] = A[i]
            pos[A[j]] = j
            A[i] = None
        return list(reversed(draws))
    raise ValueError(variant)


def inverse_perm(P: list[int]) -> list[int]:
    Q = [0] * len(P)
    for i, v in enumerate(P):
        Q[v] = i
    return Q


def all_draw_sequences(P: list[int]) -> dict:
    """The six (variant, P or P^-1) draw sequences for a permutation."""
    out = {}
    for which, perm in (("P", P), ("Pinv", inverse_perm(P))):
        for v in ("knuth_down", "knuth_up", "inside_out"):
            try:
                out[(v, which)] = invert_by_simulation(v, perm)
            except ValueError:
                out[(v, which)] = None
    return out


def low_bit_periodicity(draws: list[int], bits: int = 1) -> dict:
    """Does the low-`bits` pattern of consecutive draws repeat with period 2^bits?
    (A power-of-two LCG consumed `% n` with n even leaks exactly this.)"""
    mask = (1 << bits) - 1
    low = [d & mask for d in draws]
    period = 1 << bits
    if len(low) < 2 * period:
        return {"period": period, "consistent": None, "note": "too few draws"}
    ok = all(low[i] == low[i % period] for i in range(len(low)))
    hist = Counter(low)
    return {"period": period, "consistent": ok, "histogram": dict(hist), "n": len(low)}
