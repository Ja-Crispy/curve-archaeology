"""seed_sweep.py -- seeding-form states x stream positions vs a hash table
of target windows (PROPOSAL.md §4; for large-state generators no lattice
can touch: random() TYPE_1-4, R250, TT800, MT19937, ...).

Working core
------------
`build_window_table(targets, layouts)` builds a dict from every window of
every target (for each layout = (word_bits, n_words, byte order)) to
(target id, layout, offset). `sweep(stream_fn, seeds, positions, table, ...)`
runs a generator stream from each seeding-form state, slides a window of
n_words consecutive outputs along the first `positions` outputs, and looks
each window up in the table. Any hit is a hypothesis with
search_bits = log2(#seeds x #positions x #layouts); match_bits = window
bits (the full window matched exactly).

The core is exercised in solvers/tests.py with the rand48 top-byte stream
against the ten prime seeds: srand48(t) for t in a small window around the
published timestamps, positions up to 20*7100 bytes, window = 20 bytes.

TODO
----
- [ ] generator adapters from gens/ once that library lands (random()
      TYPE_0..4 in the three srandom initialisations, R250, TT800, MT19937
      sgenrand/init_genrand, Knuth, MIRACL, xorgens, MATLAB 5)
- [ ] seeding-form enumerators per generator: time(0) windows, pid-mixed
      seeds, small integers, the default stream (default_stream.py)
- [ ] compiled hot loop (C) with the Python core as the test reference;
      checkpoint/resume on (seed, position)
- [ ] multiple word widths / consumers per generator (CPython getrandbits,
      Java BigInteger(numBits, rnd), GMP mpz_urandomb) -- the consumer
      matters, see PROPOSAL §4 gens/
"""

from __future__ import annotations

import math
from typing import Callable, Iterable


def windows_of(target: bytes, word_bytes: int, n_words: int, little_endian: bool = False):
    """All aligned-and-unaligned windows of n_words words in a target."""
    n = len(target)
    span = word_bytes * n_words
    for off in range(0, n - span + 1):
        chunk = target[off:off + span]
        words = []
        for i in range(n_words):
            w = chunk[i * word_bytes:(i + 1) * word_bytes]
            words.append(int.from_bytes(w, "little" if little_endian else "big"))
        yield off, tuple(words)


def build_window_table(targets: dict[str, bytes], layouts: Iterable[tuple[int, int, bool]]) -> dict:
    table: dict[tuple, list] = {}
    for tid, tb in targets.items():
        for word_bytes, n_words, le in layouts:
            for off, words in windows_of(tb, word_bytes, n_words, le):
                table.setdefault(words, []).append((tid, (word_bytes, n_words, le), off))
    return table


def sweep(stream_fn: Callable[[int], Callable[[], int]], seeds: Iterable[int],
          positions: int, table: dict, n_words: int) -> dict:
    """stream_fn(seed) -> next() producing one word per call."""
    hits, n_seeds = [], 0
    for seed in seeds:
        n_seeds += 1
        nxt = stream_fn(seed)
        buf = [nxt() for _ in range(n_words - 1)]
        for pos in range(positions):
            buf.append(nxt())
            key = tuple(buf[-n_words:])
            if key in table:
                for tid, layout, off in table[key]:
                    # window = outputs [pos, pos + n_words - 1] (0-based output index)
                    hits.append({"seed": seed, "position": pos,
                                 "target": tid, "layout": layout, "target_offset": off})
            if len(buf) > 2 * n_words:
                del buf[:-n_words]
    layouts = len({l for v in table.values() for _, l, _ in v}) or 1
    return {"hits": hits, "seeds": n_seeds, "positions": positions,
            "search_bits": math.log2(max(n_seeds, 1)) + math.log2(max(positions, 1)) + math.log2(layouts)}
