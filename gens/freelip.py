"""Compatibility shim for the FreeLIP zrandom API (implementation: gens/core/freelip.py,
consumer: gens/consumers/freelip.py). `ZRandom(seed)` defaults to NBITS = 26."""

from gens.core.freelip import (  # noqa: F401
    MOD, MULT, DEFAULT_SEED, DISCARDED_DRAWS, ZRandom, limb_count_for, limbs_of,
)
from gens.consumers.freelip import zrandomb, zrandomb_raw  # noqa: F401

LIMB_BITS = 26
LIMB_MASK = (1 << LIMB_BITS) - 1

__all__ = ["MOD", "MULT", "DEFAULT_SEED", "DISCARDED_DRAWS", "LIMB_BITS", "LIMB_MASK",
           "ZRandom", "limb_count_for", "limbs_of", "zrandomb", "zrandomb_raw"]
