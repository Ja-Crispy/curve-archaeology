"""default_stream.py -- position scan of documented unseeded streams
(PROPOSAL.md §4, "default-unseeded-stream class": the fixed stream a program
gets when the author forgets to seed).

Working core
------------
`DEFAULT_STREAMS` lists streams as (name, era note, next() factory). For the
rand48 family the SysV default state 0x1234ABCD330E is taken from the
POSIX text and checked against glibc in solvers/tests.py
(`rand48_ref default <n>`). `scan(targets, streams, max_position, windows)`
hashes every target window (seed_sweep.build_window_table) and walks each
stream once up to max_position, reporting every window hit with
search_bits = log2(#streams x #positions x #layouts).

TODO
----
- [ ] remaining documented defaults (PROPOSAL §4): rand()/random()/PARI/
      Maple/GMP-LC seed 1, GMP-MT 5489 table, MIRACL defaults, VB 0x50000,
      Delphi 0, MT reference 4357/5489 -- each needs its gens/ port and two
      test vectors before it is scanned (operating rule 4)
- [ ] consumer variants per stream (top byte, lrand48, mrand48, getrandbits)
- [ ] compiled loop + checkpointing for max_position >= 2^28
"""

from __future__ import annotations

from .seed_sweep import build_window_table
from ._refgens import R48_DEFAULT_STATE, Rand48


def _rand48_default_bytes():
    g = Rand48(state=R48_DEFAULT_STATE)
    return g.top_byte


def _rand48_default_lrand():
    g = Rand48(state=R48_DEFAULT_STATE)
    return g.lrand48


def _rand48_glibc_bytes():
    g = Rand48(state=0)
    return g.top_byte


def _rand48_glibc_lrand():
    g = Rand48(state=0)
    return g.lrand48


DEFAULT_STREAMS = [
    # SysV / illumos drand48.c: x = {0x330E, 0xABCD, 0x1234} (fetched, see research/solvers.md)
    ("drand48 unseeded, top byte", "SysV/Solaris libc; state 0x1234ABCD330E", 1, _rand48_default_bytes),
    ("lrand48 unseeded (31-bit words in 32-bit fields)", "SysV/Solaris libc", 4, _rand48_default_lrand),
    # glibc: the unseeded buffer is zero-initialised (checked against the system libc in tests.py)
    ("drand48 unseeded, top byte", "glibc; state 0", 1, _rand48_glibc_bytes),
    ("lrand48 unseeded (31-bit words in 32-bit fields)", "glibc; state 0", 4, _rand48_glibc_lrand),
]


def scan(targets: dict[str, bytes], max_position: int = 200000, n_words: int | None = None,
         streams=None) -> dict:
    streams = streams or DEFAULT_STREAMS
    hits = []
    import math
    for name, era, word_bytes, factory in streams:
        nw = n_words or max(1, min(len(t) for t in targets.values()) // word_bytes)
        table = build_window_table(targets, [(word_bytes, nw, False)])
        nxt = factory()
        buf = [nxt() for _ in range(nw - 1)]
        for pos in range(max_position):
            buf.append(nxt())
            key = tuple(buf[-nw:])
            if key in table:
                for tid, layout, off in table[key]:
                    hits.append({"stream": name, "era": era, "position": pos,
                                 "target": tid, "target_offset": off})
            if len(buf) > 2 * nw:
                del buf[:-nw]
    return {"hits": hits, "streams": len(streams), "positions": max_position,
            "search_bits": math.log2(len(streams)) + math.log2(max_position)}
