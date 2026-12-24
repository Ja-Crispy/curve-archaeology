"""gens -- the bit-exact generator library of Curve Archaeology (PROPOSAL.md §4).

Three layers:

  gens.core       state update + native output functions, one module per family
                  (rand48, rand table, BSD/glibc random(), FreeLIP zrandom, PARI,
                  Maple, GOST, MT19937, java.util.Random, GMP, CPython)
  gens.seeding    seed -> state idioms (srand48/seed48/lcong48, Java scramble,
                  CPython key splitting, MT 1998/1999/2002/init_by_array, GMP
                  randseed_mt/_lc, BSD/libc5/glibc2 srandom tables, FreeLIP
                  zrstarts/zrstart, ...)
  gens.consumers  how a big integer / byte string is assembled from the word
                  stream (Java byte-reversed nextBytes + BigInteger(numBits),
                  CPython getrandbits keeps the top bits of the last word, GMP
                  urandomb keeps the low bits, PARI randomi 2.3 / 2.15, Maple
                  base-10^12 chaining, FreeLIP zrandomb MSB-limb-first, ...)

plus gens.draw (the draw(n) adapter set: % n, high-multiply, float scaling,
rejection) for shuffle archaeology.

Every generator exposes seed(x), next_raw() and its native outputs. Every
module is pure standard library. Operating rule 4 (CLAUDE.md): nothing here
is usable until gens/test_vectors.py passes; vectors and their provenance are
in gens/vectors/*.json, the fetched sources are listed in research/gens.md.
"""

__all__ = ["core", "seeding", "consumers", "draw"]
