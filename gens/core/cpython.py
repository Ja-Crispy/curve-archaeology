"""CPython's random module in its two eras.

Python 2.3+ / 3.x (Modules/_randommodule.c, Lib/random.py, fetched): MT19937
with init_by_array over the 32-bit little-endian chunks of |seed| (an int; a
non-int seed is hashed first), random() = genrand_res53, getrandbits as in
consumers.cpython. Default-unseeded streams are OS-entropy seeded (no class).

Python <= 2.2 (Lib/random.py v2.2.3, fetched): Wichmann-Hill AS 183
    x = 171 x mod 30269;  y = 172 y mod 30307;  z = 170 z mod 30323
    random() = (x/30269.0 + y/30307.0 + z/30323.0) % 1.0
    seed(a) (int a):  a, x = divmod(a, 30268); a, y = divmod(a, 30306); a, z = divmod(a, 30322);
                      state = (x+1, y+1, z+1)
    whseed(a) (pre-2.1 compat): a = hash(a); a, x = divmod(a, 256); a, y = divmod(a, 256);
                      a, z = divmod(a, 256); x = (x + a) % 256 or 1; ... ; __whseed(x, y, z)
                      (zero components replaced by 1)
    unseeded: seed(long(time.time() * 256))
No Python 2.2 runtime is available here, so Wichmann-Hill has only the
source-derived vector (gens/vectors/wichmann_hill_spec.json) -- flagged in README.
"""

from __future__ import annotations

from gens.core.mt19937 import MT19937
from gens.consumers.cpython import getrandbits, random_res53, randbelow, randrange_py2


class CPythonRandom(MT19937):
    """random.Random(seed) for an int seed."""

    __slots__ = ()

    def __init__(self, seed: int | None = None):
        super().__init__(seed, seeding="cpython")

    def getrandbits(self, k: int) -> int:
        return getrandbits(self, k)

    def random(self) -> float:
        return random_res53(self)

    def randbelow(self, n: int) -> int:
        return randbelow(self, n)

    def randrange_py2(self, n: int) -> int:
        return randrange_py2(self, n)


class WichmannHill:
    __slots__ = ("x", "y", "z")

    def __init__(self, seed: int | None = None, state=None):
        if state is not None:
            self.x, self.y, self.z = state
        elif seed is not None:
            self.seed(seed)
        else:
            self.x = self.y = self.z = 1

    def seed(self, a: int) -> None:
        a, x = divmod(a, 30268)
        a, y = divmod(a, 30306)
        a, z = divmod(a, 30322)
        self.x, self.y, self.z = x + 1, y + 1, z + 1

    def whseed(self, a: int) -> None:
        """Python 2.0 seeding (random.whseed / pre-2.1 seed) for an int a (hash(a) == a for small ints)."""
        a, x = divmod(a, 256)
        a, y = divmod(a, 256)
        a, z = divmod(a, 256)
        x = (x + a) % 256 or 1
        y = (y + a) % 256 or 1
        z = (z + a) % 256 or 1
        self.x, self.y, self.z = x, y, z

    def next_raw(self) -> tuple[int, int, int]:
        self.x = (171 * self.x) % 30269
        self.y = (172 * self.y) % 30307
        self.z = (170 * self.z) % 30323
        return self.x, self.y, self.z

    def random(self) -> float:
        x, y, z = self.next_raw()
        return (x / 30269.0 + y / 30307.0 + z / 30323.0) % 1.0
