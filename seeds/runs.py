"""The ten prime and four binary generation runs of 1997-98.

Each run is one `srand48(t)` stream. Candidates are consecutive fixed-size
blocks drawn from it; the published SEED of a curve is the block at the index
recorded here.

Two slicings are in play:

  * prime runs   -- 20 bytes per candidate, one byte per draw: the top byte
                    of each new state, i.e. `(int)(drand48() * 256)`.
  * binary runs  -- 5 words per candidate, `lrand48()` in full (top 31 bits).
                    Their `srand48` arguments read as February 1984; doubled
                    they land on 1998-04-17, two weeks after the P-224 run,
                    which is why the program is believed to have halved the
                    clock. That reading is not settled -- see PROPOSAL.md
                    Phase 2c.

The timestamps and indices are the published result (Anthropic, 2026-10-16);
`tests/` checks that this table plus `gens/rand48.py` regenerates the SEED
values that OpenSSL reports, so nothing here is taken on trust.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import NamedTuple


class Run(NamedTuple):
    """One `srand48` stream and the curves drawn from it."""
    label: str
    when_utc: str           # the wall-clock time the run started
    halved_clock: bool      # True if srand48 received time/2 (binary runs)
    bytes_per_candidate: int
    shift: int              # state >> shift gives one output
    width_hex: int          # hex digits per output
    curves: dict[str, int]  # curve name -> 1-based candidate index

    @property
    def unix_time(self) -> int:
        dt = datetime.fromisoformat(self.when_utc).replace(tzinfo=timezone.utc)
        return int(dt.timestamp())

    @property
    def srand48_arg(self) -> int:
        """What was actually passed to srand48."""
        t = self.unix_time
        return t // 2 if self.halved_clock else t

    @property
    def draws_per_candidate(self) -> int:
        return self.bytes_per_candidate


PRIME_RUNS = [
    Run("prime239", "1997-05-15 15:49:03", False, 20, 40, 2,
        {"prime239v1": 2185, "prime239v2": 2320, "prime239v3": 3048}),
    Run("prime192", "1997-05-18 14:45:34", False, 20, 40, 2,
        {"prime192v1": 139, "prime192v3": 5228, "prime192v2": 6013}),
    Run("P-521", "1997-08-08 01:12:04", False, 20, 40, 2,
        {"secp521r1": 1136}),
    Run("P-256", "1997-08-16 01:52:34", False, 20, 40, 2,
        {"prime256v1": 1842}),
    Run("P-384", "1997-08-30 14:50:08", False, 20, 40, 2,
        {"secp384r1": 2688}),
    Run("P-224", "1998-04-03 12:52:07", False, 20, 40, 2,
        {"secp224r1": 7026}),
]

# Five 31-bit lrand48 words per candidate; srand48 received time/2.
BINARY_RUNS = [
    Run("B-233", "1998-04-17 15:24:18", True, 5, 17, 8, {"B-233": 155}),
    Run("B-283", "1998-04-17 15:27:44", True, 5, 17, 8, {"B-283": 32}),
    Run("B-409", "1998-04-17 15:30:18", True, 5, 17, 8, {"B-409": 60}),
    Run("B-571", "1998-04-17 15:32:08", True, 5, 17, 8, {"B-571": 73}),
]

ALL_RUNS = PRIME_RUNS + BINARY_RUNS

# Published binary-curve seeds. The prime seeds are read from
# data/params/prime_curves_openssl.json instead of being listed here.
# B-163 is included because it is the open case: its seed is genuine (it
# derives the published b in Gaussian normal basis) but no run produces it.
BINARY_SEEDS = {
    "B-233": "74D59FF07F6B413D0EA14B344B20A2DB049B50C3",
    "B-283": "77E2B07370EB0F832A6DD5B62DFC88CD06BB84BE",
    "B-409": "4099B5A457F9D69F79213D094C4BCD4D4262210B",
    "B-571": "2AA058F73A0E33AB486B0F610410C53A7F132310",
    "B-163": "85E25BFE5C86226CDB12016F7553F9D0E693A268",  # unexplained
}

UNEXPLAINED = {
    "B-163 seed": "genuine seed, no run reproduces it (PROPOSAL.md Phase 2a)",
    "base points P-224/256/384/521": "FreeLIP recipe excluded (Phase 2b)",
    "NIST binary base points": "untested across cofactor preimages (Phase 2b)",
    "the halved binary clock": "reading unconfirmed (Phase 2c)",
    "the candidate filter": "10 of 21 viable published, no rule known (Phase 1)",
}
