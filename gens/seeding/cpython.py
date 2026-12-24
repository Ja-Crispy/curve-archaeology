"""CPython seed -> state idioms.

    2.3+/3.x int seed:  init_by_array over 32-bit little-endian chunks of |seed| (seeding.mt19937.cpython_seed)
    2.3+ non-int seed:  hash(seed) first (string hashes differ by version/platform; not modelled)
    2.3+ unseeded:      random_seed_time_pid / OS entropy (no fixed default stream)
    <= 2.2 int seed:    Wichmann-Hill divmod form (core.cpython.WichmannHill.seed)
    <= 2.0 whseed:      core.cpython.WichmannHill.whseed
    <= 2.2 unseeded:    seed(long(time.time() * 256))   -- a 1/256-second clock
"""

from gens.seeding.mt19937 import cpython_key, cpython_seed

__all__ = ["cpython_key", "cpython_seed", "wh_state_from_int", "wh_state_from_time256"]


def wh_state_from_int(a: int) -> tuple[int, int, int]:
    a, x = divmod(a, 30268)
    a, y = divmod(a, 30306)
    a, z = divmod(a, 30322)
    return x + 1, y + 1, z + 1


def wh_state_from_time256(t256: int) -> tuple[int, int, int]:
    """The unseeded 2.1/2.2 form: seed(long(time.time() * 256))."""
    return wh_state_from_int(int(t256))
