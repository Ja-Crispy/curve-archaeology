#!/usr/bin/env python3
"""Reproduce the published NIST / X9.62 curve seeds from a 1997 clock reading.

    python3 seeds/reproduce.py

For each generation run this steps the `srand48(t)` stream to the recorded
candidate index, prints the 20-byte block, and checks it against the SEED
OpenSSL reports for that curve. Then it derives the curve coefficient `b`
from that seed by the X9.62 procedure and checks that too.

This is the Phase 0 regression test for everything downstream: if it fails,
nothing built on top of it means anything.

Nothing here is a constant from memory -- the curve parameters come from
data/params/prime_curves_openssl.json (written by data/pin_openssl_params.py)
and the run table from seeds/runs.py.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gens.rand48 import Rand48, jump_state, srand48_state  # noqa: E402
from seeds.runs import BINARY_RUNS, BINARY_SEEDS, PRIME_RUNS  # noqa: E402
from x962.prime import b_from_seed, verify_seed  # noqa: E402

PARAMS = Path(__file__).resolve().parent.parent / "data" / "params" / \
    "prime_curves_openssl.json"


def candidate_block(srand48_arg: int, index: int, draws: int,
                    shift: int, width_hex: int) -> str:
    """The `index`-th candidate (1-based) of the stream, as uppercase hex.

    Jumps straight to the block instead of stepping the whole way: a run can
    be 7,000 candidates deep.
    """
    if index < 1:
        raise ValueError("candidate index is 1-based")
    start = jump_state(srand48_state(srand48_arg), draws * (index - 1))
    gen = Rand48(state=start)
    return "".join("%0*X" % (width_hex, gen.next_state() >> shift)
                   for _ in range(draws))


def main() -> int:
    curves = json.loads(PARAMS.read_text())["curves"]
    # OpenSSL name -> published seed, for the curves that carry one.
    published = {k: v["seed"] for k, v in curves.items() if v.get("seed")}

    ok = fail = 0
    print("=" * 78)
    print("PRIME RUNS  (srand48(t); 20 bytes/candidate; top byte of each state)")
    print("=" * 78)
    for run in PRIME_RUNS:
        print(f"\nsrand48({run.srand48_arg})  [{run.when_utc} UTC]")
        for name, index in sorted(run.curves.items(), key=lambda kv: kv[1]):
            got = candidate_block(run.srand48_arg, index,
                                  run.draws_per_candidate, run.shift,
                                  run.width_hex)
            want = published.get(name)
            seed_ok = (got == want)

            p = int(curves[name]["p"], 16)
            b_pub = int(curves[name]["b"], 16)
            b_got = b_from_seed(bytes.fromhex(got), p)
            b_ok = (b_got == b_pub)
            # Root-agnostic check, which is what the standard verifies.
            rel_ok = verify_seed(bytes.fromhex(got), p, b_pub)

            status = "ok" if (seed_ok and b_ok and rel_ok) else "MISMATCH"
            if seed_ok and b_ok and rel_ok:
                ok += 1
            else:
                fail += 1
            print(f"  block {index:>5}  {got}  {name:11} seed:{'ok' if seed_ok else 'BAD'}"
                  f" b:{'ok' if b_ok else 'BAD'} c*b^2=-27:{'ok' if rel_ok else 'BAD'}"
                  f"  [{status}]")

    print()
    print("=" * 78)
    print("BINARY RUNS  (srand48(t/2); 5 words/candidate; full lrand48())")
    print("=" * 78)
    for run in BINARY_RUNS:
        name = run.label
        index = run.curves[name]
        got = candidate_block(run.srand48_arg, index, run.draws_per_candidate,
                              run.shift, run.width_hex)
        want = BINARY_SEEDS[name]
        seed_ok = (got == want)
        ok, fail = (ok + 1, fail) if seed_ok else (ok, fail + 1)
        print(f"  srand48({run.srand48_arg})  [{run.when_utc} UTC, halved]"
              f"  block {index:>4}  {got}  {name}"
              f"  [{'ok' if seed_ok else 'MISMATCH'}]")

    print()
    print(f"B-163 seed {BINARY_SEEDS['B-163']} -- unexplained; no run reproduces it.")
    print()
    print(f"RESULT: {ok} reproduced, {fail} failed")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
