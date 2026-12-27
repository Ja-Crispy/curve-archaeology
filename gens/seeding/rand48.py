"""rand48 seeding forms (illumos drand48.c, glibc srand48_r.c / seed48_r.c / lcong48_r.c, fetched).

    srand48(s):  X = ((s & 0xffffffff) << 16) | 0x330E        -- low 16 bits always 0x330E
    seed48(v):   X = v[2] << 32 | v[1] << 16 | v[0]            -- any 48-bit state
    lcong48(p):  X = p[0..2], a = p[3..5], c = p[6]
    unseeded:    SysV 0x1234ABCD330E (X2 X1 X0 = 0x1234 0xABCD 0x330E); glibc 0
"""

from gens.core.rand48 import (srand48_state, seed48_state, state_to_xsubi,
                              SYSV_DEFAULT_STATE, GLIBC_DEFAULT_STATE, A_DEFAULT, C_DEFAULT)

__all__ = ["srand48_state", "seed48_state", "state_to_xsubi", "is_srand48_form",
           "srand48_arg_of", "SYSV_DEFAULT_STATE", "GLIBC_DEFAULT_STATE", "A_DEFAULT", "C_DEFAULT"]


def is_srand48_form(state: int) -> bool:
    return (state & 0xFFFF) == 0x330E


def srand48_arg_of(state: int) -> int:
    """The 32-bit srand48 argument that produced a seeding-form state."""
    if not is_srand48_form(state):
        raise ValueError("not an srand48 state")
    return (state >> 16) & 0xFFFFFFFF
