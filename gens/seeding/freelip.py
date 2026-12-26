"""FreeLIP seeding forms (lip.c zrstarts / zrstart, fetched).

    zrstarts(long s): zseed = s          (a C long: 32-bit then; small integers like 20000)
    zrstart(verylong S): zseed = S mod (2^107 - 1)
    unseeded: zrstarts(7157891) on the first zrandom() call
A seeding-form state is therefore any small integer; the published base points
use seeds 20000..20517 (gens/vectors/freelip_spec.json).
"""

from gens.core.freelip import MOD, MULT, DEFAULT_SEED

__all__ = ["MOD", "MULT", "DEFAULT_SEED", "zrstarts_state", "zrstart_state", "state_after"]


def zrstarts_state(s: int) -> int:
    return int(s)


def zrstart_state(s: int) -> int:
    return int(s) % MOD


def state_after(seed: int, draws: int) -> int:
    """The state after `draws` single-limb zrandom() calls from zrstarts(seed) (ignoring the 2^-81 rejection)."""
    return (seed * pow(MULT, draws, MOD)) % MOD
