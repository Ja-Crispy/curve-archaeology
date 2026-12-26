"""test_sweep.py -- bit-exactness of every C stream class in sweep_core.c against the verified
gens/ Python ports (CLAUDE.md rule 4): 8 seeds x 40 outputs per class, plus the stage-F2
solver on planted states (one per F2 class) and the stage-X mix on a planted pair.

    python phases/p2/b163/test_sweep.py [path/to/sweep_core]
exits non-zero on any failure.
"""
from __future__ import annotations

import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
BIN = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("SWEEP_BIN", "/tmp/claude-0/s/503358631545/scratchpad/b163/sweep_core")

import sweep as SW  # noqa: E402

SEEDS = [0, 1, 2, 12345, 65535, 446413329, 863711343, 0xFFFFFFFF]


def c_outputs(idx: int, seed: int, n: int) -> list[int]:
    out = subprocess.run([BIN, "selftest", str(idx), str(seed), str(n)], capture_output=True, text=True, check=True).stdout.split()
    return [int(x) for x in out[1:]]


def main() -> int:
    classes = SW.c_classes(BIN)
    checks = fails = 0
    for name, (idx, f, w, has_default, f2, sext) in classes.items():
        if name.endswith("glibc0"):
            continue
        for seed in SEEDS:
            nxt = SW.py_stream(name, seed)
            want = [nxt() for _ in range(40)]
            got = c_outputs(idx, seed, 40)
            checks += 1
            if want != got:
                fails += 1
                print(f"FAIL {name} seed {seed}: py {want[:4]} c {got[:4]}")
    # second reference for PARI 2.3 (gens.core.pari.PariLCG) and Java (gens.core.java.JavaRandom)
    from gens.core.pari import PariLCG
    from gens.core.java import JavaRandom
    for seed in SEEDS:
        p = PariLCG(seed); checks += 1
        if [p.next_raw() for _ in range(40)] != c_outputs(classes["pari23_31"][0], seed, 40): fails += 1; print("FAIL pari second ref", seed)
        j = JavaRandom(seed); checks += 1
        if [j.next_unsigned(32) for _ in range(40)] != c_outputs(classes["java_next32"][0], seed, 40): fails += 1; print("FAIL java second ref", seed)
    # stage F2: one planted 20-byte target per F2 class must be recovered at its planted offset
    rng = random.Random(7)
    targets, expect = {}, {}
    for name, (idx, f, w, has_default, f2, sext) in classes.items():
        if not f2:
            continue
        for trial in range(3):
            tb, meta = SW.plant_F2(name, rng)
            tid = f"t_{name}_{trial}"; targets[tid] = tb; expect[tid] = meta
    with tempfile.TemporaryDirectory() as td:
        tf = os.path.join(td, "t.txt")
        with open(tf, "w") as fp:
            for k, v in targets.items(): fp.write(f"{k} {v.hex()}\n")
        hits = SW.run_c_lines([tf, "F2"], BIN)
        for tid, meta in expect.items():
            checks += 1
            ok = [h for h in hits if h.get("stage") == "F2" and h["target"] == tid and h["gen"] == meta["gen"] and h["bitoff"] == meta["bitoff"]
                  and h["e"] == meta["e"] and h["rev"] == meta["rev"] and h["matched_fields"] >= meta["nf"]]
            if not ok:
                fails += 1; print(f"FAIL F2 planted {tid} {meta} hits={[h for h in hits if h.get('target') == tid]}")
        # stage X: planted mix
        xt, xm = SW.plant_X(rng, 1000000000, 300)
        with open(tf, "w") as fp:
            fp.write(f"xplanted {xt.hex()}\n")
        hits = SW.run_c_lines([tf, "X", "16", str(1000000000), "300"], BIN)
        checks += 1
        ok = [h for h in hits if h.get("stage") == "X" and h["class"] == xm["class"] and h["op"] == xm["op"] and {h["s1"], h["s2"]} == {xm["s1"], xm["s2"]}]
        if not ok:
            fails += 1; print(f"FAIL X planted {xm} hits={hits}")
    print(f"{checks} checks, {fails} failures")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
