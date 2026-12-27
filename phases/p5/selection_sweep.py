"""Selection sub-problem sweeps (PROPOSAL Phase 5, §2 rule 6: 'rank r of N under ordering O').

Sweep 1: c = 0x123 fixed, x0 = 0 .. 2^16  -> p = A'(x0, c, t=256)
Sweep 2: x0 = 3 fixed,   c  = 0 .. 2^16  -> p = A'(x0, c, t=256)
For every output record p mod 4, p mod 8, bitlen, the chain k-values, and
whether p equals the CryptoPro-C prime.  Output: phases/p5/results/sweep_<name>.json
Usage: python phases/p5/selection_sweep.py x0|c [limit]
"""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from gens.core.gost import procedure_A  # noqa: E402

TARGET = int(json.load(open(HERE / "gost_ec_params.json"))["param_sets"][3]["p"], 16)
assert json.load(open(HERE / "gost_ec_params.json"))["param_sets"][3]["name"] == "id-GostR3410-2001-CryptoPro-C-ParamSet"


def main():
    which = sys.argv[1]
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else (1 << 16)
    rows = []
    t0 = time.time()
    for v in range(limit + 1):
        x0, c = (v, 0x123) if which == "x0" else (3, v)
        p, q, _ = procedure_A(x0, c, 256, 32)
        rows.append([v, p % 4, p % 8, p.bit_length(), p == TARGET, hex(p)[2:10]])
    out = {"sweep": which, "fixed": {"c": 0x123} if which == "x0" else {"x0": 3}, "range": [0, limit],
           "columns": ["value", "p_mod_4", "p_mod_8", "bits", "is_cryptopro_c", "p_top32_hex"],
           "wall_s": time.time() - t0, "rows": rows}
    os.makedirs(HERE / "results", exist_ok=True)
    json.dump(out, open(HERE / "results" / f"sweep_{which}.json", "w"))
    print(which, "done", len(rows), "rows in", round(out["wall_s"], 1), "s")


if __name__ == "__main__":
    main()
