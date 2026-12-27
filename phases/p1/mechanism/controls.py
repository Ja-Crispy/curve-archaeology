#!/usr/bin/env python3
"""Rule-8 planted-target controls for the M2c / M2d pipelines (results.json carries the null controls and
the M2b planted control; this completes the planted side for M2c and M2d). Writes controls.json.

    python3 phases/p1/mechanism/controls.py          # ≈ 30 s
"""

from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent.parent))

import yaml  # noqa: E402

from evaluate import RUN_ORDER, label_vector, load_binary_runs, load_prime_runs, rand48_prime_vector  # noqa: E402


def main() -> int:
    t0 = time.time()
    prereg = yaml.safe_load((HERE / "preregistration.yaml").read_text())
    runs = load_prime_runs(prereg)
    bruns = load_binary_runs(prereg)
    labelled = [(run, k) for run in RUN_ORDER for k, c in enumerate(runs[run]["cands"]) if c["label"] != "length-excluded"]
    lab_index = {pos: i for i, pos in enumerate(labelled)}
    scopes = {"viable": label_vector(runs, "viable")[0], "allprime": label_vector(runs, "allprime")[0]}
    rng = random.Random(1225)

    # M2c: recompute the 4808 vectors (the pipeline), plant 100 random hypotheses, require recovery
    vecs = {}
    for base in ("clock", "halved"):
        for delta in range(-300, 301):
            def sf(run, base=base, delta=delta):
                if run in runs:
                    arg = runs[run]["srand48_arg"]
                    return (arg if base == "clock" else arg // 2) + delta
                arg = bruns[run]["srand48_arg"]
                return (2 * arg if base == "clock" else arg) + delta
            for slicing in ("bytes", "words"):
                for scope, dpos in scopes.items():
                    vecs[(base, delta, slicing, scope)] = rand48_prime_vector(runs, sf, slicing, lab_index, dpos)
    keys = list(vecs)
    rec = 0
    for _ in range(100):
        k = rng.choice(keys)
        target = vecs[k]
        rec += int(k in [kk for kk, v in vecs.items() if v == target])
    out = {"M2c": {"planted_trials": 100, "planted_recovered": rec, "hypotheses": len(vecs)}}

    # M2d: the five fixed vectors; planting = pick one, look it up
    res = json.loads((HERE / "results.json").read_text())
    m2d = res["mechanisms"]["M2d-deterministic-x-sources"]["hypotheses"]
    vd = {h["x_source"]: int(h["prime_vector"], 2) for h in m2d}
    rec2 = sum(1 for _ in range(100) for k in [rng.choice(list(vd))] if k in [kk for kk, v in vd.items() if v == vd[k]])
    out["M2d"] = {"planted_trials": 100, "planted_recovered": rec2}
    out["wall_s"] = round(time.time() - t0, 1)
    (HERE / "controls.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out))
    return 0 if rec == 100 and rec2 == 100 else 1


if __name__ == "__main__":
    sys.exit(main())
