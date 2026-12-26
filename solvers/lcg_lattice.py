"""Truncated-LCG state recovery.

Generator:  X_{i+1} = (a * X_i + c) mod m ;  output_i = (X_i >> shift) mod 2^width
(the output is a window of `width` bits starting at bit `shift` of the state
*after* the update, which is how drand48/lrand48 behave).

Three paths (PROPOSAL.md §4 "solvers/"):

  * lattice  -- LLL + Babai on the lattice spanned by (1, a, a^2, ...) and
                m * e_k (solvers/_lattice.py). For a power-of-two modulus the
                bits below the window never influence the window, so the
                problem is first reduced to the LCG modulo 2^(shift+width)
                whose *high* `width` bits are known; the `shift` low bits are
                the hidden part. For an odd modulus the low-window
                (shift == 0, multiply by 2^-width) and top-window
                (shift + width == bits) cases are handled; a middle window with
                an odd modulus falls back to enumeration or reports
                `unsupported`.
  * enumerate -- the trivial path: brute-force the hidden bits when there are
                few (<= enum_bits, default 20).
  * sweep    -- unknown (shift, width): run the recovery over every window and
                report the consistent ones.

Also: `unknown_increment` -- the two-word test (full words determine c and the
third word checks it) and its truncated analogue on first differences
(D_i = X_{i+1} - X_i follows the multiplicative LCG D_{i+1} = a D_i).

Registry-facing output: every result carries `search_bits` = log2 of the
hypothesis space the pipeline would have accepted a hit from (the whole
state space counts in full: log2(m) + log2(#windows tried)), and
`match_bits` = n_outputs * width.

Acceptance test (solvers/tests.py): the ten NIST/X9.62 prime seeds, 20 bytes
each, recover their 48-bit drand48 state from the bytes alone with the
window sweep finding (shift=40, width=8), and `rewind.py` then reads the
srand48 argument.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from ._lattice import HNPInstance, feasibility

DEFAULT_ENUM_BITS = 20


@dataclass
class Result:
    a: int
    c: int
    m: int
    shift: int
    width: int
    n_outputs: int
    states: list[int]            # consistent states X_0 (first output's state), mod m_eff
    m_eff: int                   # modulus actually solved (2^(shift+width) for power-of-2 m)
    method: str                  # 'lattice' | 'enumerate' | 'unsupported'
    free_high_bits: int = 0      # bits of the state above the window that outputs never see
    lattice_dim: int = 0
    known_bits: int = 0
    note: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def match_bits(self) -> int:
        return self.n_outputs * self.width

    def search_bits(self, windows_tried: int = 1) -> float:
        return math.log2(self.m) + math.log2(windows_tried)


def affine_offsets(a: int, c: int, m: int, n: int) -> list[int]:
    """c_j with X_j = a^j X_0 + c_j (mod m), j = 0..n-1."""
    out, cj = [], 0
    for _ in range(n):
        out.append(cj)
        cj = (a * cj + c) % m
    return out


def run_forward(a: int, c: int, m: int, x0: int, n: int) -> list[int]:
    out, x = [], x0 % m
    for _ in range(n):
        out.append(x)
        x = (a * x + c) % m
    return out


def outputs_of(states: list[int], shift: int, width: int) -> list[int]:
    mask = (1 << width) - 1
    return [(x >> shift) & mask for x in states]


def _is_pow2(m: int) -> bool:
    return m & (m - 1) == 0


def recover(a: int, c: int, m: int, outputs: list[int], shift: int, width: int,
            enum_bits: int = DEFAULT_ENUM_BITS, backend: str | None = None,
            enumerate_close: bool = False) -> Result:
    """Recover X_0 (the state whose window is outputs[0]) from consecutive outputs."""
    n = len(outputs)
    bits = m.bit_length() - (1 if _is_pow2(m) else 0)
    mask = (1 << width) - 1
    if any(o < 0 or o > mask for o in outputs):
        return Result(a, c, m, shift, width, n, [], m, "unsupported",
                      note="an output exceeds the window width")

    if _is_pow2(m):
        if shift + width > bits:
            return Result(a, c, m, shift, width, n, [], m, "unsupported",
                          note="window exceeds state")
        m_eff = 1 << (shift + width)
        a_eff, c_eff = a % m_eff, c % m_eff
        free_high = bits - shift - width
        hidden = shift
        y = outputs
        s_eff = shift

        def verify(x0):
            return outputs_of(run_forward(a_eff, c_eff, m_eff, x0, n), s_eff, width) == y

        if hidden <= enum_bits:
            states = [x0 for z in range(1 << hidden)
                      if verify(x0 := (y[0] << s_eff) | z)]
            return Result(a, c, m, shift, width, n, states, m_eff, "enumerate",
                          free_high_bits=free_high, known_bits=n * width)
        cj = affine_offsets(a_eff, c_eff, m_eff, n)
        cons = [(pow(a_eff, j, m_eff), (y[j] << s_eff) - cj[j], 0) for j in range(n)]
        inst = HNPInstance(m_eff, s_eff, cons)
        cands = inst.enum_candidates(backend) if enumerate_close else inst.babai_candidates(backend)
        states = sorted({x for x in cands if verify(x)})
        return Result(a, c, m, shift, width, n, states, m_eff, "lattice",
                      free_high_bits=free_high, lattice_dim=n, known_bits=n * width,
                      extra=feasibility(hidden, [width] * n))

    # odd / general modulus -------------------------------------------------
    hidden = bits - width

    def verify_full(x0):
        return outputs_of(run_forward(a, c, m, x0, n), shift, width) == outputs

    if hidden <= enum_bits:
        states = []
        for hi in range(1 << (bits - shift - width)):
            for lo in range(1 << shift):
                x0 = (hi << (shift + width)) | (outputs[0] << shift) | lo
                if x0 < m and verify_full(x0):
                    states.append(x0)
        return Result(a, c, m, shift, width, n, states, m, "enumerate", known_bits=n * width)

    cj = affine_offsets(a, c, m, n)
    if shift == 0:
        cons = [(pow(a, j, m), outputs[j] - cj[j], width) for j in range(n)]
        inst = HNPInstance(m, bits, cons)
    elif shift + width >= bits:
        cons = [(pow(a, j, m), (outputs[j] << shift) - cj[j], 0) for j in range(n)]
        inst = HNPInstance(m, shift, cons)
    else:
        return Result(a, c, m, shift, width, n, [], m, "unsupported",
                      note="middle window with odd modulus: TODO (two-chunk lattice); "
                           "enumeration only when hidden bits <= enum_bits")
    cands = inst.enum_candidates(backend) if enumerate_close else inst.babai_candidates(backend)
    states = sorted({x for x in cands if verify_full(x)})
    return Result(a, c, m, shift, width, n, states, m, "lattice", lattice_dim=n,
                  known_bits=n * width, extra=feasibility(hidden, [width] * n))


def sweep(a: int, c: int, m: int, outputs: list[int], widths=None,
          max_shift: int | None = None, enum_bits: int = 12,
          backend: str | None = None) -> dict:
    """Unknown-window mode: try every (shift, width) and report consistent ones.
    `enum_bits` is kept small here so each window costs one LLL."""
    bits = m.bit_length() - (1 if _is_pow2(m) else 0)
    minw = max(o.bit_length() for o in outputs) or 1
    widths = list(widths) if widths is not None else list(range(minw, bits + 1))
    hits, tried = [], 0
    for w in widths:
        top = bits - w if max_shift is None else min(max_shift, bits - w)
        for s in range(0, top + 1):
            tried += 1
            r = recover(a, c, m, outputs, s, w, enum_bits=enum_bits, backend=backend)
            if r.states:
                hits.append(r)
    return {"windows_tried": tried, "hits": hits,
            "search_bits": math.log2(m) + math.log2(max(tried, 1)),
            "match_bits": [h.match_bits for h in hits]}


def minimal_outputs(a: int, c: int, m: int, outputs: list[int], shift: int,
                    width: int, backend: str | None = None, enum_bits: int = 0) -> dict:
    """Smallest prefix of `outputs` from which the lattice alone recovers a
    state consistent with ALL outputs (reports dim used)."""
    full = recover(a, c, m, outputs, shift, width, enum_bits=enum_bits, backend=backend)
    want = set(full.states)
    for k in range(2, len(outputs) + 1):
        r = recover(a, c, m, outputs[:k], shift, width, enum_bits=enum_bits, backend=backend)
        if r.states and want and (set(r.states) & want):
            return {"min_outputs": k, "lattice_dim": k, "states": r.states,
                    "full_states": full.states}
    return {"min_outputs": None, "lattice_dim": None, "states": [], "full_states": full.states}


# --------------------------------------------------------------------------
# unknown increment
# --------------------------------------------------------------------------
def unknown_increment(a: int, m: int, outputs: list[int], shift: int = 0,
                      width: int | None = None, backend: str | None = None) -> dict:
    """Two-word test for an LCG with known multiplier and unknown increment.

    Full words (shift == 0, width == bits): c = w1 - a*w0 mod m, and every
    later word must satisfy w_{i+1} == a*w_i + c. Returns c and the number of
    words checked.

    Truncated top windows (shift + width == bits, power-of-two or odd m):
    first differences D_i = X_{i+1} - X_i obey D_{i+1} = a*D_i (mod m) with
    no increment; their window is known up to +-1 unit, so the lattice on
    the D-sequence (error 2^(shift+1)) recovers D_0, after which X_0 is pinned
    by intersecting the window intervals of X_j = X_0 + sum(D_i) and c follows.
    """
    bits = m.bit_length() - (1 if _is_pow2(m) else 0)
    width = bits - shift if width is None else width
    n = len(outputs)
    if n < 3:
        return {"ok": False, "note": "need >= 3 words"}
    if shift == 0 and width == bits:
        c = (outputs[1] - a * outputs[0]) % m
        ok = all((a * outputs[i] + c) % m == outputs[i + 1] for i in range(n - 1))
        return {"ok": ok, "c": c, "checked_words": n - 1, "match_bits": (n - 2) * bits,
                "search_bits": bits}
    if shift + width != bits:
        return {"ok": False, "note": "only full words or top windows are supported"}
    # differences of the windowed values, each off by at most one unit
    d_win = [(outputs[i + 1] - outputs[i]) for i in range(n - 1)]
    # D_j = (d_win[j] << shift) + e_j, e_j in (-2^shift, 2^shift)  -> centre 0, bound 2^(shift+1)
    cons = [(pow(a, j, m), (d_win[j] << shift) - (1 << shift), 0) for j in range(n - 1)]
    inst = HNPInstance(m, shift + 1, cons)
    for D0 in inst.babai_candidates(backend):
        D = run_forward(a, 0, m, D0, n - 1)
        # X_j = X_0 + S_j ; window(X_j) == outputs[j]
        S, acc = [0], 0
        for d in D:                      # S_j = D_0 + ... + D_{j-1}, j = 0..n-1
            acc = (acc + d) % m
            S.append(acc)
        # X_0 = (outputs[0] << shift) + z, z in [0, 2^shift): intersect constraints
        lo, hi = 0, (1 << shift) - 1
        base = outputs[0] << shift
        ok = True
        for j in range(1, n):
            # need ((base + z + S_j) mod m) >> shift == outputs[j]
            tgt_lo = (outputs[j] << shift)
            # z in [tgt_lo - base - S_j, tgt_lo + 2^shift - 1 - base - S_j] (mod m)
            zlo = (tgt_lo - base - S[j]) % m
            zhi = (zlo + (1 << shift) - 1) % m
            if zlo <= zhi:
                lo, hi = max(lo, zlo), min(hi, zhi)
            else:   # wraps around m: take the part inside [0, 2^shift)
                lo, hi = max(lo, 0), min(hi, zhi)
            if lo > hi:
                ok = False
                break
        if not ok:
            continue
        sols = []
        for z in range(lo, min(hi, lo + 65536) + 1):
            X0 = base + z
            X1 = (X0 + D[0]) % m
            c = (X1 - a * X0) % m
            if outputs_of(run_forward(a, c, m, X0, n), shift, width) == outputs:
                sols.append((X0, c))
        if sols:
            # NOTE: for a power-of-two modulus the solution is NOT unique: a pair
            # (X0', c') that changes only the low `shift` bits of every state
            # (same carries into the window) reproduces the same windows. All
            # consistent pairs are returned; each is one hypothesis.
            return {"ok": True, "solutions": sols, "c": sols[0][1], "X0": sols[0][0],
                    "checked_words": n, "match_bits": n * width,
                    "search_bits": 2 * bits, "n_solutions": len(sols)}
    return {"ok": False, "note": "no consistent (X0, c) found"}
