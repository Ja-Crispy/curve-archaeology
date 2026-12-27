"""Backward recovery of GOST R 34.10-94 Procedure A / A' seeds from a prime.

Procedure A (16-bit LCG, a = 19381) / A' (32-bit LCG, a = 97781173) builds a
t-bit prime through the chain p_s (fixed: 0x8003 / 0x8000000B) -> p_{s-1} ->
... -> p_0 = p with p_{m+1} | p_m - 1 and bitlen(p_m) = t_m, t_{m+1} = floor(t_m/2).
Given p, (1) factor p - 1 and exhibit the chain (PARI factorint), (2) read
N_m = (p_m - 1)/p_{m+1} at the two lowest generated levels; because
N_m = ceil(2^{t_m-1}/p_{m+1}) + floor(2^{t_m-1} Y_m / (p_{m+1} 2^{w rm})) (+1 if odd) + k
with k small and even, the top words of the LCG block Y_m are pinned to an
interval; two consecutive pinned words (y_i, y_{i+1}) give c = y_{i+1} - a y_i
and x0 = a^{-i} (y_i - S_i c) mod 2^w, S_i = (a^i - 1)/(a - 1).  (3) Every
candidate is verified by a level-by-level forward run; the final claim is the
repository generator gens.core.gost.procedure_A.

Only phases/p5 imports this; it is deliberately self-contained apart from the
verified generator.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from gens.core.gost import A16, A32, procedure_A  # noqa: E402

FIXED = {16: 0x8003, 32: 0x8000000B}
MULT = {16: A16, 32: A32}


def levels(t: int, w: int) -> list[int]:
    ts = [t]
    while ts[-1] >= (17 if w == 16 else 33):
        ts.append(ts[-1] // 2)
    return ts


def ceil_div(a, b):
    return -(-a // b)


# --------------------------------------------------------------------------- factoring
def factor_with_pari(n: int, seconds: int | None = None):
    """Full factorization via PARI factorint; returns list of (prime, exp) or None on alarm."""
    from cypari import pari
    try:
        pari("default(parisizemax, 2000000000)")
    except Exception:
        pass
    try:
        pari.allocatemem(256 << 20, silent=True)
    except TypeError:
        pari.allocatemem(256 << 20)
    try:
        if seconds:
            f = pari(f"alarm({seconds}, factorint({n}))")
        else:
            f = pari.factorint(n)
    except BaseException as e:  # cypari AlarmInterrupt derives from KeyboardInterrupt
        if type(e).__name__ in ("AlarmInterrupt",) or "alarm" in str(e):
            return None
        raise
    rows = int(pari.matsize(f)[0])
    return [(int(f[i, 0]), int(f[i, 1])) for i in range(rows)]


def find_chain(p: int, w: int, t: int | None = None, seconds: int | None = 600):
    """Return (chain, factorizations, note). chain = [p_0, ..., p_s] if p has a
    GOST-94 chain with word size w, else None.  factorizations: dict p_m -> factor list.
    When p_m - 1 has several t_{m+1}-bit prime factors every branch is explored."""
    if t is None:
        t = p.bit_length()
    ts = levels(t, w)
    s = len(ts) - 1
    facs = {}
    notes = []

    def descend(chain):
        m = len(chain) - 1
        pm = chain[-1]
        if m == s - 1:
            if (pm - 1) % FIXED[w] == 0:
                return chain + [FIXED[w]]
            notes.append(f"level {m}: {FIXED[w]:#x} does not divide p_{m} - 1")
            return None
        f = factor_with_pari(pm - 1, seconds)
        facs[pm] = f
        if f is None:
            notes.append(f"level {m}: factorint timed out on p_{m} - 1 (undecided)")
            return None
        cands = [q for q, _ in f if q.bit_length() == ts[m + 1]]
        if not cands:
            notes.append(f"level {m}: no {ts[m + 1]}-bit prime factor of p_{m} - 1")
            return None
        for q in cands:
            got = descend(chain + [q])
            if got:
                return got
        return None

    chain = descend([p])
    if chain:
        return chain, facs, "chain complete"
    undecided = any("undecided" in n for n in notes)
    return None, facs, ("; ".join(notes) + (" (undecided)" if undecided and "undecided" not in notes[-1] else ""))


# --------------------------------------------------------------------------- forward (early abort)
def forward_levels(x0: int, c: int, w: int, t: int, expect: list[int] | None = None, max_k: int = 1 << 20):
    """Mirror of gens.core.gost.procedure_A (ceiling in step 9) that returns the
    full chain and the word indices used, aborting as soon as a level disagrees
    with `expect` (a chain [p_0..p_s]).  Returns (chain or None, info)."""
    a, M = MULT[w], 1 << w
    ts = levels(t, w)
    s = len(ts) - 1
    p = [0] * (s + 1)
    p[s] = FIXED[w]
    y0 = x0 % M
    info = {"draw_starts": {}, "k": {}, "N": {}, "Y": {}, "redraws": {}}
    idx = 0                                       # global word index of y0
    for m in range(s - 1, -1, -1):
        rm = ts[m] // w
        redraws = 0
        while True:
            ys = [y0]
            st = y0
            for _ in range(rm):
                st = (a * st + c) % M
                ys.append(st)
            Y = sum(ys[j] << (w * j) for j in range(rm))
            start = idx
            y0 = ys[rm]
            idx += rm
            top = 1 << (ts[m] - 1)
            N = ceil_div(top, p[m + 1]) + (top * Y) // (p[m + 1] << (w * rm))
            if N & 1:
                N += 1
            k = 0
            found = False
            while k <= max_k:
                pm = p[m + 1] * (N + k) + 1
                if pm > (1 << ts[m]):
                    break
                if pow(2, p[m + 1] * (N + k), pm) == 1 and pow(2, N + k, pm) != 1:
                    found = True
                    break
                k += 2
            if found:
                p[m] = pm
                info["draw_starts"][m] = start
                info["k"][m] = k
                info["N"][m] = N
                info["Y"][m] = Y
                info["redraws"][m] = redraws
                break
            redraws += 1
            if redraws > 64:
                return None, info
        if expect is not None and p[m] != expect[m]:
            return None, info
    info["final_y0"] = y0
    return p, info


# --------------------------------------------------------------------------- backward
def recover_seed(chain: list[int], w: int, t: int, max_j: int = 4096, max_redraws: int = 4):
    """Recover every (x0, c) whose Procedure A/A' run reproduces `chain`.
    Returns list of dicts {x0, c, F_low, redraws_low, j, info}."""
    a, M = MULT[w], 1 << w
    ainv = pow(a, -1, M)
    ts = levels(t, w)
    s = len(ts) - 1
    lo, mid = s - 1, s - 2                        # two lowest generated levels
    rm_lo, rm_mid = ts[lo] // w, ts[mid] // w
    assert rm_mid >= 2, "need two words at the second level"
    N_mid = (chain[mid] - 1) // chain[mid + 1]
    assert chain[mid] == chain[mid + 1] * N_mid + 1
    top = 1 << (ts[mid] - 1)
    first = ceil_div(top, chain[mid + 1])
    G = N_mid - first                              # = F + delta + k
    # Y interval for a given F:  F <= top*Y / (p 2^{w rm}) < F+1  <=>  F*D <= Y < (F+1)*D,  D = p 2^{w rm}/top
    num, den = chain[mid + 1] << (w * rm_mid), top
    width = ceil_div(num, den) + 1
    T = width.bit_length()                        # Y >> T takes <= 2 values
    jlow = T // w                                 # word partially pinned (its top w - T%w bits)
    assert jlow + 1 <= rm_mid - 1, "second level does not pin two words"
    nlow = T % w
    assert nlow <= 12, f"too many free low bits ({nlow})"
    S = lambda i: (pow(a, i, M * (a - 1)) - 1) // (a - 1) % M  # noqa: E731  (a^i-1)/(a-1) mod 2^w
    hits = []
    seen = set()
    for r in range(max_redraws + 1):              # redraws at the lowest level
        base = rm_lo * (r + 1)                    # global index of the first word of Y_mid
        gi = base + jlow
        for j in range(max_j + 1):
            F = G - j
            if F < 0:
                break
            L = ceil_div(F * num, den)
            U = ceil_div((F + 1) * num, den)      # exclusive
            for V in range(L >> T, ((U - 1) >> T) + 1):
                hi_words = V << T
                y_next = (hi_words >> (w * (jlow + 1))) & (M - 1)
                y_part = (hi_words >> (w * jlow)) & (M - 1)
                for low in range(1 << nlow):
                    yi = y_part | low
                    c = (y_next - a * yi) % M
                    x0 = (pow(ainv, gi, M) * (yi - S(gi) * c)) % M
                    if (x0, c) in seen:
                        continue
                    seen.add((x0, c))
                    got, info = forward_levels(x0, c, w, t, expect=chain)
                    if got is not None and got == chain:
                        hits.append({"x0": x0, "c": c, "F_mid": F, "j": j, "redraws_low": r, "info": info})
    return hits


def verify_with_repo_generator(x0: int, c: int, w: int, t: int, p: int) -> bool:
    return procedure_A(x0, c, t, w)[0] == p
