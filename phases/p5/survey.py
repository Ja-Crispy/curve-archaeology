"""Cross-target consistency (CLAUDE.md rule 5): does any other GOST field prime
carry a GOST R 34.10-94 Procedure A / A' chain?  For every distinct prime in
phases/p5/gost_ec_params.json and both word sizes (16, 32): factor p-1 (PARI,
time-capped), look for the half-size prime chain down to 0x8003 / 0x8000000B,
and if found run the backward seed recovery.  Also records the obvious
structured forms (2^k +- small).
Usage: python phases/p5/survey.py [alarm_seconds_256] [alarm_seconds_512]
Writes phases/p5/results/survey.json
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from chain_recover import FIXED, find_chain, levels, recover_seed  # noqa: E402


def structured_form(p):
    b = p.bit_length()
    for k in (b, b - 1):
        for base in (1 << k,):
            d = p - base
            if abs(d) < (1 << 24):
                return f"2^{k} {'+' if d >= 0 else '-'} {abs(d)}"
    return None


def main():
    s256 = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    s512 = int(sys.argv[2]) if len(sys.argv) > 2 else 180
    sets = json.load(open(HERE / "gost_ec_params.json"))["param_sets"]
    by_p = {}
    for s in sets:
        by_p.setdefault(s["p"], []).append(s["name"])
    out = []
    for phex, names in by_p.items():
        p = int(phex, 16)
        t = p.bit_length()
        row = {"names": names, "p": phex, "bits": t, "structured": structured_form(p), "tests": []}
        for w in (32, 16):
            t0 = time.time()
            chain, facs, note = find_chain(p, w, t, seconds=s256 if t <= 256 else s512)
            test = {"width": w, "levels": levels(t, w), "fixed_prime": hex(FIXED[w]), "chain": [hex(c) for c in chain] if chain else None,
                    "note": note, "p_minus_1_factors": None, "recovered": None, "wall_s": None}
            f = facs.get(p)
            if f:
                test["p_minus_1_factors"] = [[hex(q), e, q.bit_length()] for q, e in f]
            if chain:
                hits = recover_seed(chain, w, t)
                test["recovered"] = [{"x0": hex(h["x0"]), "c": hex(h["c"]), "k": h["info"]["k"]} for h in hits]
            test["wall_s"] = round(time.time() - t0, 1)
            row["tests"].append(test)
            print(names[0], t, "bits w =", w, "->", note, "| recovered:", test["recovered"], f"({test['wall_s']} s)", flush=True)
        out.append(row)
    json.dump(out, open(HERE / "results" / "survey.json", "w"), indent=1)


if __name__ == "__main__":
    main()
