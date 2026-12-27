"""Compatibility shim: the rand48 API that seeds/reproduce.py and solvers import.

The implementation lives in gens/core/rand48.py (re-written from the C
sources). Kept so `from gens.rand48 import Rand48, jump_state, srand48_state`
keeps working.
"""

from gens.core.rand48 import (  # noqa: F401
    A_DEFAULT as A, C_DEFAULT as C, M, SEED_LOW, UNSEEDED_STATE, SYSV_DEFAULT_STATE,
    GLIBC_DEFAULT_STATE, Rand48, srand48_state, seed48_state, jump_state, prev_state,
)

__all__ = ["A", "C", "M", "SEED_LOW", "UNSEEDED_STATE", "SYSV_DEFAULT_STATE", "GLIBC_DEFAULT_STATE",
           "Rand48", "srand48_state", "seed48_state", "jump_state", "prev_state"]
