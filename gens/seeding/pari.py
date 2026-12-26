"""PARI seeding forms.

    <= 2.3:  setrand(s): seed = s (31-bit state); default 1. getrand() returns it.
    >= 2.5:  setrand(v), one word: init_xor4096i(v) (core.pari.PariXorgens.seed);
             default pari_init_rand(): init_xor4096i(1).  setrand(getrand()) restores
             the full 64-word state + Weyl word + index.
"""

from gens.core.pari import PariXorgens

__all__ = ["lcg_state", "xorgens_state"]


def lcg_state(s: int) -> int:
    return int(s) & 0x7FFFFFFF


def xorgens_state(v: int):
    g = PariXorgens(v)
    return list(g.state), g.w, g.i
