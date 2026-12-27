"""The sliding scan: per target, slide bit offsets and test every
(generator, slicing, consumer) triple for consecutive-output consistency and
fixed-bit signatures.

A *slicing* says how the target is cut into fields: field width f bits,
value width w <= f inside each field (the f-w remaining bits are the
"fixed-bit signature", e.g. the always-zero top bit of a 31-bit lrand48
word stored in a 32-bit field). A *consumer* says how fields are ordered
and byte-swapped before they are compared with the generator's outputs. A
*generator* is an (a, c, m, shift, width) LCG window (lcg_lattice.py) with a
hidden-bit count = shift (for a power-of-two modulus): the scan recovers the
hidden bits of the first word by brute force (<= enum_bits) or by lattice,
then checks every later word (consecutive-output consistency).

Evidence accounting per hit: match_bits = signature bits over all fields +
value bits of every field after the first (the first word is consumed by
the state recovery); search_bits = log2(m) + log2(#offsets x #triples)
(whole state space, operating rule 3).

Acceptance (solvers/tests.py): the four binary-curve seeds are five 31-bit
lrand48 words each; the scan finds the lrand48/32-bit-field slicing at bit
offset 0, recovers the 17 hidden bits and checks the next four words.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from ._refgens import R48_A, R48_C, R48_M
from . import lcg_lattice as LL


@dataclass(frozen=True)
class Generator:
    name: str
    a: int
    c: int
    m: int
    shift: int
    width: int
    era: str = ""


@dataclass(frozen=True)
class Slicing:
    field_bits: int
    value_bits: int           # <= field_bits; signature = field_bits - value_bits top bits
    signature: str = "zero-top"   # 'zero-top' | 'none'


@dataclass(frozen=True)
class Consumer:
    name: str
    reverse_words: bool = False
    byteswap: bool = False


GENERATORS = [
    Generator("lrand48", R48_A, R48_C, R48_M, 17, 31, "SysV/POSIX libc, 1980s-"),
    Generator("mrand48", R48_A, R48_C, R48_M, 16, 32, "SysV/POSIX libc, 1980s-"),
    Generator("drand48*256 (top byte)", R48_A, R48_C, R48_M, 40, 8, "SysV/POSIX libc, 1980s-"),
    # TODO (gens/ catalogue, PROPOSAL §4): rand() tables, random() TYPE_n, PARI LCG,
    # Maple LCG, java.util.Random (next(32) = state >> 16 of the 48-bit LCG with
    # a=0x5DEECE66D, c=0xB -- same window as mrand48), GOST LCGs, MINSTD.
]

SLICINGS = [Slicing(32, 31), Slicing(32, 32, "none"), Slicing(8, 8, "none"),
            Slicing(16, 16, "none"), Slicing(31, 31, "none")]
CONSUMERS = [Consumer("in-order"), Consumer("reversed", reverse_words=True),
             Consumer("byteswap", byteswap=True),
             Consumer("reversed+byteswap", True, True)]


def fields_at(bits: int, nbits: int, offset: int, f: int) -> list[int]:
    """Consecutive f-bit fields of the nbits-bit integer `bits`, starting
    at bit offset `offset` from the most significant end."""
    out = []
    pos = offset
    while pos + f <= nbits:
        out.append((bits >> (nbits - pos - f)) & ((1 << f) - 1))
        pos += f
    return out


def _consume(words: list[int], f: int, cons: Consumer) -> list[int]:
    w = list(reversed(words)) if cons.reverse_words else list(words)
    if cons.byteswap and f % 8 == 0:
        w = [int.from_bytes(x.to_bytes(f // 8, "big"), "little") for x in w]
    return w


@dataclass
class Hit:
    generator: str
    slicing: Slicing
    consumer: str
    offset: int
    n_fields: int
    states: list[int]
    match_bits: int
    hidden_bits: int
    method: str


def brute_force_hidden(g: Generator, words: list[int]) -> list[int]:
    """The trivial path, spelled out: enumerate the 2^shift hidden low bits
    of the first word's state and check every following word."""
    mask = (1 << g.width) - 1
    hits = []
    for z in range(1 << g.shift):
        x = (words[0] << g.shift) | z
        ok = True
        for w in words[1:]:
            x = (g.a * x + g.c) % g.m
            if (x >> g.shift) & mask != w:
                ok = False
                break
        if ok:
            hits.append((words[0] << g.shift) | z)
    return hits


def scan(target: bytes, generators=None, slicings=None, consumers=None,
         enum_bits: int = 12, min_fields: int = 3, offsets=None) -> dict:
    generators = generators or GENERATORS
    slicings = slicings or SLICINGS
    consumers = consumers or CONSUMERS
    nbits = 8 * len(target)
    val = int.from_bytes(target, "big")
    hits: list[Hit] = []
    triples = 0
    offsets_tried = 0
    for sl in slicings:
        offs = offsets if offsets is not None else range(0, sl.field_bits)
        for off in offs:
            words = fields_at(val, nbits, off, sl.field_bits)
            if len(words) < min_fields:
                continue
            offsets_tried += 1
            sig = sl.field_bits - sl.value_bits
            if sl.signature == "zero-top" and any(w >> sl.value_bits for w in words):
                continue
            for cons in consumers:
                seq = _consume(words, sl.field_bits, cons)
                for g in generators:
                    if g.width != sl.value_bits:
                        continue
                    triples += 1
                    r = LL.recover(g.a, g.c, g.m, seq, g.shift, g.width, enum_bits=enum_bits)
                    if r.states:
                        mb = sig * len(words) + g.width * (len(words) - 1)
                        hits.append(Hit(g.name, sl, cons.name, off, len(words), r.states,
                                        mb, g.shift, r.method))
    # `triples` already counts every (offset, slicing, consumer, generator) tested
    tried = max(triples, 1)
    state_bits = max(math.log2(g.m) for g in generators)
    return {"hits": hits, "triples": triples, "offsets_tried": offsets_tried,
            "search_bits_total": state_bits + math.log2(tried)}


def describe(res: dict) -> list[str]:
    out = []
    for h in res["hits"]:
        out.append(f"{h.generator} fields={h.slicing.field_bits}/{h.slicing.value_bits} "
                   f"{h.consumer} offset={h.offset} n={h.n_fields} states={[hex(s) for s in h.states]} "
                   f"match_bits={h.match_bits} hidden={h.hidden_bits} ({h.method})")
    out.append(f"search_bits={res['search_bits_total']:.1f} (state bits + log2 of "
               f"{res['triples']} (offset, slicing, consumer, generator) tests)")
    return out
