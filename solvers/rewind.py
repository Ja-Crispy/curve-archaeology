"""Step an LCG backwards to seeding-form states and decode them as clocks.

For the rand48 family, `srand48(s)` installs `(s << 16) | 0x330E`, so a
seeding-form state is one whose low 16 bits are 0x330E. Because the low 16
bits of a power-of-two LCG form their own full-period LCG mod 2^16
(Hull-Dobell: a == 1 mod 4, c odd), seeding-form states recur EXACTLY every
65,536 steps along the stream. Rewinding therefore finds the first hit
within 65,536 steps and every later hit by stepping 65,536 at a time; each
hit is a separate hypothesis and is counted (`hits_examined`).

Block alignment: a 20-byte candidate at (1-based) index i starts at stream
step 20*(i-1)+1 after srand48, so a hit at `steps` back corresponds to
block index (steps-1)/20 + 1 only when (steps-1) % 20 == 0. Hits that are
not block-aligned are reported with `block_index=None` (they would need a
consumer with a different stride or offset).

Decoding a candidate seed value v (the 32 bits above 0x330E) as a Unix
timestamp under the transform table TRANSFORMS; every decode that lands in
the date window is reported, with the transform name, so the number of
transforms and hits is visible for the evidence rule (every hit x transform
x window-width is a hypothesis).

Acceptance (solvers/tests.py): the ten prime-seed states recovered by
lcg_lattice.py decode to srand48 arguments 863711343, 863966734, 871002724,
871696354, 872952608, 891607927 at the published block indices, and the
known chance hits (P-384 -> srand48(800391105) at block 51840, P-521 ->
srand48(764414959) at block 17520) are surfaced as well.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone

from ._refgens import (R48_A, R48_C, R48_M, R48_SEED_LOW, R48_DEFAULT_STATE,
                       r48_jump, r48_prev)

JAVA_MULT = 0x5DEECE66D       # java.util.Random scrambles the seed with this constant
SEED_PERIOD = 1 << 16         # seeding-form recurrence for rand48 (low 16 bits)


@dataclass
class Hit:
    steps_back: int            # steps from the recovered state back to the seeding-form state
    state: int                 # the seeding-form state
    seed_value: int            # state >> 16
    block_index: int | None    # 1-based 20-byte block index, if aligned
    decodes: list[dict] = field(default_factory=list)
    is_default_state: bool = False


def _dt(ts: float) -> str:
    try:
        return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    except (OverflowError, OSError, ValueError):
        return "?"


# name -> function(v) -> list of candidate Unix timestamps (seconds)
def _transforms():
    T = {}
    T["identity"] = lambda v: [v]
    T["x2 (halved clock)"] = lambda v: [2 * v, 2 * v + 1]
    for k in range(3, 17):
        T[f"x{k} (clock/{k})"] = (lambda k: (lambda v: [k * v + r for r in range(k)]))(k)
    for k, name in ((60, "ticks60"), (100, "ticks100"), (256, "1/256-s clock"),
                    (1000, "milliseconds"), (1024, "1/1024-s clock")):
        T[f"/{k} ({name})"] = (lambda k: (lambda v: [v // k]))(k)
    for h in range(-12, 15):
        if h:
            T[f"tz{h:+d}h"] = (lambda h: (lambda v: [v - h * 3600]))(h)
    T["seed48 literal (state as seconds)"] = None          # handled on the full state
    return T


TRANSFORMS = _transforms()
N_TIMESTAMP_TRANSFORMS = sum(1 for v in TRANSFORMS.values() if v is not None)


def decode_value(v: int, t_lo: int, t_hi: int, state: int | None = None) -> list[dict]:
    """All readings of seed value v (and optionally its full state) that fall
    inside [t_lo, t_hi] (Unix seconds)."""
    out = []
    for name, fn in TRANSFORMS.items():
        if fn is None:
            continue
        for ts in fn(v):
            if t_lo <= ts <= t_hi:
                out.append({"transform": name, "unix": ts, "utc": _dt(ts)})
    if v < 65536:
        out.append({"transform": "small integer", "value": v})
    if state is not None:
        # seed48 literal: the 48-bit state read as seconds or milliseconds
        for name, ts in (("seed48 literal (s)", state), ("seed48 literal (ms)", state // 1000)):
            if t_lo <= ts <= t_hi:
                out.append({"transform": name, "unix": ts, "utc": _dt(ts)})
        # java.util.Random: state = (ms ^ 0x5DEECE66D) & (2^48-1)
        ms = state ^ JAVA_MULT
        if t_lo <= ms // 1000 <= t_hi:
            out.append({"transform": "java scramble + ms", "unix": ms // 1000,
                        "ms": ms, "utc": _dt(ms / 1000)})
    return out


def rewind_rand48(state: int, max_steps: int = 20 * 70000, stride: int = 20,
                  offset: int = 1, t_lo: int | None = None, t_hi: int | None = None,
                  seed_low: int = R48_SEED_LOW, require_aligned: bool = False) -> dict:
    """Walk back from `state` (the state that produced the first known
    output) and report every seeding-form state within `max_steps`.

    stride/offset: a hit at `steps` back is block-aligned when
    (steps - offset) % stride == 0; block index = (steps - offset)//stride + 1.
    Default date window: 1990-01-01 .. 2000-12-31 UTC.
    """
    if t_lo is None:
        t_lo = int(datetime(1990, 1, 1, tzinfo=timezone.utc).timestamp())
    if t_hi is None:
        t_hi = int(datetime(2000, 12, 31, 23, 59, 59, tzinfo=timezone.utc).timestamp())
    # first hit: step back one at a time (<= 65,536 steps)
    x, steps = state, 0
    first = None
    while steps <= min(max_steps, SEED_PERIOD):
        if (x & 0xFFFF) == seed_low:
            first = steps
            break
        x = r48_prev(x)
        steps += 1
    hits: list[Hit] = []
    if first is None:
        return {"hits": [], "hits_examined": 0, "first_hit": None,
                "period": SEED_PERIOD, "window": (t_lo, t_hi)}
    steps = first
    x = r48_jump(state, -steps)
    while steps <= max_steps:
        aligned = (steps - offset) % stride == 0
        block = (steps - offset) // stride + 1 if aligned else None
        if not require_aligned or aligned:
            v = x >> 16
            h = Hit(steps, x, v, block, decode_value(v, t_lo, t_hi, state=x),
                    is_default_state=(x == R48_DEFAULT_STATE))
            hits.append(h)
        steps += SEED_PERIOD
        x = r48_jump(x, -SEED_PERIOD)
    return {"hits": hits, "hits_examined": len(hits), "first_hit": first,
            "period": SEED_PERIOD, "window": (t_lo, t_hi), "stride": stride,
            "offset": offset, "max_steps": max_steps}


def search_bits_for(hits_examined: int, window_seconds: int, n_transforms: int = N_TIMESTAMP_TRANSFORMS,
                    transform_multiplicity: float = 1.0) -> float:
    """Hypotheses covered by a rewind+decode: hits x transforms x window
    width (in seconds, since a 'match' is any second in the window)."""
    return (math.log2(max(hits_examined, 1)) + math.log2(n_transforms)
            + math.log2(max(window_seconds, 1)) + math.log2(transform_multiplicity))


def summarize(res: dict, only_decoded: bool = True) -> list[dict]:
    out = []
    for h in res["hits"]:
        if only_decoded and not h.decodes:
            continue
        out.append({"steps_back": h.steps_back, "block_index": h.block_index,
                    "seed_value": h.seed_value, "state": hex(h.state),
                    "decodes": h.decodes, "default_state": h.is_default_state})
    return out


def rewind_generic(a: int, c: int, m: int, state: int, predicate, max_steps: int) -> list[tuple[int, int]]:
    """Generic backward walk for any LCG with invertible a: returns
    (steps_back, state) for every state satisfying predicate(state)."""
    ainv = pow(a, -1, m)
    x, out = state % m, []
    for s in range(max_steps + 1):
        if predicate(x):
            out.append((s, x))
        x = (ainv * (x - c)) % m
    return out
