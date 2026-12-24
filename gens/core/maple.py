"""Maple's `rand` up to and including Maple 9.5 (RandomTools[LinearCongruence] since).

Source: Maplesoft help pages RandomTools/LinearCongruence, .../NewGenerator,
.../GenerateInteger, .../SetState (fetched; hashes in research/gens.md):

    x_{k+1} = 427419669081 * x_k  mod 999999999989        default state 1
    GenerateInteger()            -> the new state (a 12-digit integer in 0 .. 10^12 - 1)
    range = a..b  (b - a + 1 <= 10^12): irem(state, b - a + 1) + a
    range = R     (R <= 10^12):         irem(state, R)
    larger ranges: t = state; repeat (ceil(digits(R)/12) - 1) times: t = 10^12 * t + state_next;
                   irem(t, R)      -- the base-10^12 chain shown verbatim in the
                   NewGenerator(range = 10^32) example procedure.

Help-page vectors (state 1): 427419669081, 321110693270, 343633073697,
474256143563, 558458718976; (state 1234567): 218604127385, 665262624842, ...;
range=1..6 after the 5 draws from state 1: 4, 3, 4, 6, 5, 3, 6, 3, 2, 2, 2;
range=10^10: 75487163, 7179490457, ...; range=10^32: 92673709525428510973272600608981.
"""

from __future__ import annotations

from gens.consumers.maple import draws_for_range, generate_integer

A = 427419669081
M = 999999999989
BASE = 10 ** 12


class MapleLCG:
    __slots__ = ("state",)

    def __init__(self, state: int = 1):
        self.state = state % M

    def seed(self, s: int) -> None:
        """SetState(state = s) / the old _seed := s."""
        self.state = s % M

    set_state = seed

    def get_state(self) -> int:
        return self.state

    def next_raw(self) -> int:
        self.state = (A * self.state) % M
        return self.state

    rand = next_raw            # rand() in Maple <= 9.5

    def generate_integer(self, rng=None) -> int:
        """GenerateInteger(range = rng): an int R (0 <= x < R) or a (lo, hi) tuple."""
        return generate_integer(self, rng)

    @staticmethod
    def draws_for_range(R: int) -> int:
        return draws_for_range(R)
