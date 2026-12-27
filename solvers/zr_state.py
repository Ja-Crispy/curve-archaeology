"""FreeLIP `zrandom` state-complete recovery from an x-coordinate (CVP).

Model (lip.c, see _refgens.py): successive states s_{j+1} = s_j * 3^121 mod
(2^107 - 1); each `zrandom(2^26)` call returns the low 26 bits of the new
state as one limb. An x-coordinate candidate is `x_raw` = L limbs
concatenated (layout: limb order top-first or bottom-first, and
L in {ceil(bits/26), ceil(bits/26)+1}), reduced: x = x_raw mod p, so
x_raw = x + k*p for an unknown k < K = floor((2^(26L)-1)/p) + 1.

Known bits of the limbs
-----------------------
* If K is small (<= k_enum_max) every k is enumerated and all L limbs are
  known exactly.
* Otherwise write p in non-adjacent form, p = sum c_i 2^(e_i) (c_i = +-1;
  NIST / X9.62 primes have 2-5 terms). The term c_i k 2^(e_i) occupies bits
  [e_i, e_i + kappa) (kappa = bits of K) and can only carry/borrow into the
  bits above, so in each *region* [e_i + kappa + 1, e_{i+1}) the bits of x_raw
  equal the bits of (x >> E) + d with d in {-1, 0, +1}. The driver
  enumerates d per region, the low unknown bits (u <= u_max) of limbs whose
  known part is their high part, and optionally the low `k_low_bits` bits of
  k (which shifts the term footprints up and shrinks kappa).
* Each known-low-bits limb j contributes a constraint "s_j mod 2^b = l" to
  the hidden-number lattice (solvers/_lattice.py). When the known bits
  exceed ~107 + n(0.5 log2 n + 1) Babai's nearest plane returns the state;
  below that, every lattice point in the error ball is enumerated and each
  is checked exactly (regenerate all L limbs with the bit-exact generator,
  assemble, require x_raw mod p == x).

Registry accounting: a hit is reported only after the exact check, so the
hypothesis space is (107-bit state) x (layouts tried) x (k values in the
layout): search_bits = 107 + log2(sum over layouts of K); match_bits =
bit length of p (x is reproduced in full).

Layouts where the k-independent known bits are far below 107 (the 192- and
239-bit X9.62 curves in the L+1 layout, K ~ 2^42 .. 2^47) are flagged
`infeasible` by `plan()` unless `k_low_bits` enumeration is allowed; the
run on the six FreeLIP base points in solvers/tests.py uses the seeded
sweep (`seed_sweep`) for those and the state-complete CVP where it is
feasible. See research/solvers.md for the capacity table.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from itertools import product

from ._lattice import HNPInstance, feasibility, gram_schmidt, babai
from ._refgens import ZR_P, ZR_G, ZR_G_INV, ZR_NBITS, ZR_RADIX, ZRandom, zr_assemble

STATE_BITS = 107
LB = ZR_NBITS
MASK = ZR_RADIX - 1


def naf(p: int) -> list[tuple[int, int]]:
    """Non-adjacent form of p as [(c, e)] with c in {-1, +1}, e ascending."""
    out, e, k = [], 0, p
    while k:
        if k & 1:
            d = -1 if (k & 3) == 3 else 1
            out.append((d, e))
            k -= d
        k >>= 1
        e += 1
    return out


def layouts_for(p: int) -> list[tuple[bool, int]]:
    L0 = -(-p.bit_length() // LB)
    return [(tf, L) for L in (L0, L0 + 1) for tf in (True, False)]


def k_range(p: int, L: int) -> int:
    """Number of k values: x_raw < 2^(26L)."""
    return ((1 << (LB * L)) - 1) // p + 1


def gen_index(limb_pos: int, L: int, top_first: bool) -> int:
    """Generator step index (0 = first limb drawn) of the limb at bit
    position 26*limb_pos."""
    return (L - 1 - limb_pos) if top_first else limb_pos


# --------------------------------------------------------------------------
# region / known-bit analysis
# --------------------------------------------------------------------------
@dataclass
class LimbInfo:
    pos: int            # limb position (bit 26*pos)
    region: int         # index into regions (-1 = exact, below first term)
    b: int              # known low bits (after enumerating u low bits)
    u: int              # unknown low bits that must be enumerated (0 = none)
    hi_lo: int          # bit offset inside region value: (26*pos + u - E)


def regions_for(terms: list[tuple[int, int]], kappa: int, total_bits: int) -> list[tuple[int, int]]:
    """[(E, end)] bit ranges in which x_raw bits = bits of (x_eff >> E) + d."""
    regs = []
    if not terms:
        return [(0, total_bits)]
    if terms[0][1] > 0:
        regs.append((0, terms[0][1]))
    for i, (c, e) in enumerate(terms):
        E = e + kappa + 1
        end = terms[i + 1][1] if i + 1 < len(terms) else total_bits
        if E < end:
            regs.append((E, end))
    return regs


def limb_plan(regs: list[tuple[int, int]], L: int, u_max: int) -> list[LimbInfo]:
    """Which limbs contribute, and how, for a region table."""
    out = []
    for pos in range(L):
        lo, hi = LB * pos, LB * pos + LB
        best = None
        for ri, (E, end) in enumerate(regs):
            if end <= lo or E >= hi:
                continue
            u = max(0, E - lo)
            top = min(hi, end)
            b = top - lo              # known low bits after the u enumeration
            if u > u_max:
                continue
            cand = LimbInfo(pos, ri, b, u, 0)
            if best is None or (cand.b - cand.u) > (best.b - best.u):
                best = cand
        if best is not None and best.b - best.u >= 1:
            out.append(best)
    return out


def plan(p: int, x: int, L: int, top_first: bool, k_enum_max: int = 1 << 12,
         u_max: int = 10, k_low_bits: int = 0, u_budget_bits: int = 14) -> dict:
    """Describe how a (p, L, order) layout will be attacked, and its capacity."""
    K = k_range(p, L)
    if K <= k_enum_max:
        return {"mode": "k_enum", "K": K, "regions": [(0, LB * L)], "limbs": [
            LimbInfo(pos, 0, LB, 0, 0) for pos in range(L)], "k_low_bits": 0,
            "known_bits": LB * L, "u_bits": 0, "feasible": True, "L": L,
            "top_first": top_first, "n_limbs": L}
    t = k_low_bits
    terms = [(c, e + t) for c, e in naf(p)]
    kappa = (K >> t).bit_length() if t else K.bit_length()
    regs = regions_for(terms, kappa, LB * L)
    limbs = limb_plan(regs, L, u_max)
    # keep within the u budget: prefer u=0 limbs, then cheapest
    limbs.sort(key=lambda li: (li.u, -li.b))
    chosen, ubits = [], 0
    for li in limbs:
        if ubits + li.u <= u_budget_bits:
            chosen.append(li)
            ubits += li.u
    chosen.sort(key=lambda li: li.pos)
    known = sum(li.b - li.u for li in chosen) + sum(li.u for li in chosen)   # b counts enumerated bits too
    f = feasibility(STATE_BITS, [li.b for li in chosen]) if chosen else {"babai_margin_bits": -1e9}
    known_eff = sum(li.b for li in chosen)
    return {"mode": "partial", "K": K, "kappa": kappa, "regions": regs, "limbs": chosen,
            "k_low_bits": t, "known_bits": known_eff, "u_bits": ubits,
            "n_regions_used": len({li.region for li in chosen}),
            "feasible": known_eff >= STATE_BITS - 14,     # enumeration of <= ~2^14 close vectors
            "babai_margin_bits": f["babai_margin_bits"], "L": L,
            "top_first": top_first, "n_limbs": len(chosen)}


# --------------------------------------------------------------------------
# the solver
# --------------------------------------------------------------------------
@dataclass
class ZRHit:
    state_before: int       # zseed value before the first limb of x_raw was drawn
    L: int
    top_first: bool
    k: int
    x_raw: int
    seed: int | None = None          # small seed found by stepping back (seed_search)
    steps_from_seed: int | None = None


@dataclass
class ZRResult:
    p_bits: int
    hits: list[ZRHit] = field(default_factory=list)
    layouts: list[dict] = field(default_factory=list)
    k_total: int = 0
    lattice_calls: int = 0
    babai_calls: int = 0
    enum_calls: int = 0
    seconds: float = 0.0
    notes: list[str] = field(default_factory=list)

    @property
    def match_bits(self) -> int:
        return self.p_bits

    @property
    def search_bits(self) -> float:
        return STATE_BITS + math.log2(max(self.k_total, 1))


def regenerate(state_before: int, L: int, top_first: bool) -> int:
    z = ZRandom(state_before)
    return zr_assemble([z.limb() for _ in range(L)], top_first)


def verify_state(s_first: int, L: int, top_first: bool, p: int, x: int) -> ZRHit | None:
    """s_first = the state whose low 26 bits are the first limb drawn."""
    before = (s_first * ZR_G_INV) % ZR_P
    x_raw = regenerate(before, L, top_first)
    if x_raw % p == x:
        return ZRHit(before, L, top_first, x_raw // p, x_raw)
    return None


class _BasisCache:
    def __init__(self):
        self.cache = {}

    def get(self, key, make):
        if key not in self.cache:
            inst = make()
            red = inst.reduced()
            self.cache[key] = (inst, red, gram_schmidt(red))
        return self.cache[key]


def _solve_constraints(cons, cache: _BasisCache, use_enum: bool, max_enum: int,
                       stats: ZRResult):
    """cons: list of (gen_index j, l, b). Returns candidate s_0 (state at gen index 0)."""
    key = tuple((j, b) for j, _, b in cons)

    def make():
        return HNPInstance(ZR_P, STATE_BITS, [(pow(ZR_G, j, ZR_P), l, b) for j, l, b in cons])

    inst, red, gs = cache.get(key, make)
    stats.lattice_calls += 1
    # rebuild the target for these l values (same lattice)
    tmp = HNPInstance(ZR_P, STATE_BITS, [(pow(ZR_G, j, ZR_P), l, b) for j, l, b in cons])
    if use_enum:
        stats.enum_calls += 1
        tmp._red = red
        return tmp.enum_candidates(max_solutions=max_enum)
    stats.babai_calls += 1
    v, _ = babai(red, tmp.target, gs)
    x = tmp.x_from_vector(v)
    return [x] if x is not None else []


def recover(p: int, x: int, layouts=None, k_enum_max: int = 1 << 12, u_max: int = 10,
            k_low_bits: int = 0, u_budget_bits: int = 14, max_enum: int = 1 << 16,
            force_enum: bool = False, stop_at_first: bool = False,
            allow_infeasible: bool = False) -> ZRResult:
    """State-complete search over the given layouts (default: all four)."""
    t0 = time.time()
    res = ZRResult(p.bit_length())
    cache = _BasisCache()
    for top_first, L in (layouts or layouts_for(p)):
        pl = plan(p, x, L, top_first, k_enum_max, u_max, k_low_bits, u_budget_bits)
        res.layouts.append({k: v for k, v in pl.items() if k != "limbs"} | {"n_limbs": pl["n_limbs"]})
        if not pl["feasible"] and not allow_infeasible:
            res.notes.append(f"L={L} top_first={top_first}: infeasible "
                             f"(known {pl['known_bits']} bits of {STATE_BITS}); skipped")
            continue
        res.k_total += pl["K"]
        if pl["mode"] == "k_enum":
            for k in range(pl["K"]):
                x_raw = x + k * p
                limbs = [(x_raw >> (LB * pos)) & MASK for pos in range(L)]
                cons = [(gen_index(pos, L, top_first), limbs[pos], LB) for pos in range(L)]
                cons.sort()
                for s0 in _solve_constraints(cons, cache, force_enum, max_enum, res):
                    h = verify_state(s0, L, top_first, p, x)
                    if h and h not in res.hits:
                        res.hits.append(h)
                        if stop_at_first:
                            res.seconds = time.time() - t0
                            return res
            continue
        # partial mode
        t = pl["k_low_bits"]
        regs = pl["regions"]
        limbs = pl["limbs"]
        used_regions = sorted({li.region for li in limbs})
        use_enum = force_enum or pl["babai_margin_bits"] < 2
        for k_low in range(1 << t):
            x_eff = x + k_low * p
            for dvec in product((-1, 0, 1), repeat=len(used_regions)):
                dmap = dict(zip(used_regions, dvec))
                # region values
                rv = {}
                bad = False
                for ri in used_regions:
                    E, end = regs[ri]
                    val = (x_eff >> E) + dmap[ri]
                    if val < 0 or val >= (1 << (LB * L - E)):
                        bad = True
                        break
                    rv[ri] = val
                if bad:
                    continue
                # enumerate unknown low bits of high-known limbs
                u_limbs = [li for li in limbs if li.u]
                for uvals in product(*[range(1 << li.u) for li in u_limbs]):
                    umap = dict(zip((li.pos for li in u_limbs), uvals))
                    cons = []
                    for li in limbs:
                        E, end = regs[li.region]
                        lo = LB * li.pos
                        known = (rv[li.region] >> (lo + li.u - E)) & ((1 << (li.b - li.u)) - 1)
                        l = (known << li.u) | umap.get(li.pos, 0)
                        cons.append((gen_index(li.pos, L, top_first), l, li.b))
                    cons.sort()
                    for s0 in _solve_constraints(cons, cache, use_enum, max_enum, res):
                        h = verify_state(s0, L, top_first, p, x)
                        if h and h not in res.hits:
                            res.hits.append(h)
                            if stop_at_first:
                                res.seconds = time.time() - t0
                                return res
    res.seconds = time.time() - t0
    return res


def seed_search(hit: ZRHit, max_back: int = 64, seed_max: int = 1 << 24) -> ZRHit:
    """Step the hit's state back looking for a small integer seed (zrstarts)."""
    s = hit.state_before
    for n in range(max_back + 1):
        if s < seed_max:
            hit.seed, hit.steps_from_seed = s, n
            break
        s = (s * ZR_G_INV) % ZR_P
    return hit


def seed_sweep(p: int, x: int, seeds=range(0, 1 << 16), discards: int = 7,
               max_candidates: int = 64, layouts=None) -> list[ZRHit]:
    """The cheap seeded hypothesis class: zrstarts(seed), `discards` single
    limbs, then candidates of L limbs. search_bits = log2(#seeds x
    #candidate offsets x #layouts)."""
    hits = []
    lays = layouts or layouts_for(p)
    Lmax = max(L for _, L in lays)
    for seed in seeds:
        z = ZRandom(seed)
        limbs = [z.limb() for _ in range(discards + Lmax * max_candidates)]
        for tf, L in lays:
            for c in range(max_candidates):
                off = discards + c * L
                x_raw = zr_assemble(limbs[off:off + L], tf)
                if x_raw % p == x:
                    before = ZRandom(seed)
                    for _ in range(off):
                        before.limb()
                    h = ZRHit(before.seed, L, tf, x_raw // p, x_raw, seed, off)
                    hits.append(h)
    return hits


# --------------------------------------------------------------------------
# controls
# --------------------------------------------------------------------------
def planted(p: int, L: int, top_first: bool, rng) -> tuple[int, int]:
    """A random 107-bit state and the x it produces in this layout."""
    while True:
        s = rng.getrandbits(STATE_BITS)
        if 0 < s < ZR_P:
            break
    x_raw = regenerate(s, L, top_first)
    return s, x_raw % p


def control_planted(p: int, L: int, top_first: bool, trials: int, rng, **kw) -> dict:
    ok, secs = 0, 0.0
    for _ in range(trials):
        s, x = planted(p, L, top_first, rng)
        r = recover(p, x, layouts=[(top_first, L)], stop_at_first=False, **kw)
        secs += r.seconds
        if any(h.state_before == s for h in r.hits):
            ok += 1
    return {"L": L, "top_first": top_first, "trials": trials, "recovered": ok,
            "rate": ok / trials if trials else None, "seconds": secs}


def control_null(p: int, L: int, top_first: bool, trials: int, rng, **kw) -> dict:
    fp, secs = 0, 0.0
    for _ in range(trials):
        x = rng.randrange(p)
        r = recover(p, x, layouts=[(top_first, L)], **kw)
        secs += r.seconds
        fp += len(r.hits)
    return {"L": L, "top_first": top_first, "trials": trials, "false_hits": fp, "seconds": secs}
