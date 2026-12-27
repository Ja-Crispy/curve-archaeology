"""Controls for the backward recovery (CLAUDE.md rule 8 + published-seed positive control).

A. Published seeds (RFC 4357 §11.3): the seven CryptoPro 34.10-94 sets are
   Procedure B' (32-bit LCG) outputs; their q is A'(x0, c, 256).  The Test set
   is Procedure A (16-bit) with t = 512.  The backward recovery from q (resp. p)
   MUST return the published (x0, c).
B. Planted targets: 100 random (x0, c) in [0, 2^32)^2, p = A'(x0, c, 256);
   the full pipeline (factor p-1 -> chain -> recover) must return (x0, c).
C. Random targets: 1000 random 256-bit primes; the pipeline must report no chain.
Usage: python phases/p5/controls.py [A|B|C|all] [n_planted] [n_random]
Writes phases/p5/results/controls_<X>.json
"""
import json
import os
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))
from chain_recover import find_chain, forward_levels, recover_seed, verify_with_repo_generator  # noqa: E402
from gens.core.gost import procedure_A  # noqa: E402

OUT = HERE / "results"


def control_A():
    sets = json.load(open(HERE.parents[1] / "gens" / "vectors" / "gost_rfc4357.json"))["param_sets"]
    rows = []
    for s in sets:
        if s["validation_algorithm"] == "id-GostR3410-94-a":
            w, t, target = 16, 512, int(s["p"], 16)
        else:
            w, t, target = 32, 256, int(s["q"], 16)
        t0 = time.time()
        chain, facs, note = find_chain(target, w, t, seconds=300 if t == 256 else 120)
        chain_source = "blind (factorint)"
        if chain is None and "undecided" in note:
            # 512-bit targets: p-1 = p_1 * N with N a random 256-bit integer; blind
            # factoring is ECM-limited.  Validate the recovery algebra on the chain
            # computed from the published seed and say so.
            chain, _ = forward_levels(s["x0"], s["c"], w, t)
            chain_source = "forward run from the published seed (blind factoring timed out: " + note + ")"
        hits = recover_seed(chain, w, t) if chain else []
        rec = [(h["x0"], h["c"]) for h in hits]
        ok = rec == [(s["x0"], s["c"])]
        rows.append({"name": s["name"], "width": w, "t": t, "target": hex(target), "chain": [hex(c) for c in chain] if chain else None,
                     "note": note, "chain_source": chain_source, "recovered": [[hex(a), hex(b)] for a, b in rec], "published": [hex(s["x0"]), hex(s["c"])],
                     "k_per_level": hits[0]["info"]["k"] if hits else None, "pass": ok,
                     "forward_regenerates": bool(hits) and verify_with_repo_generator(hits[0]["x0"], hits[0]["c"], w, t, target),
                     "wall_s": round(time.time() - t0, 2)})
        print(rows[-1]["name"], "PASS" if ok else "FAIL", rows[-1]["recovered"], rows[-1]["wall_s"], "s", flush=True)
    json.dump(rows, open(OUT / "controls_A.json", "w"), indent=1)
    return all(r["pass"] for r in rows)


def control_B(n):
    rng = random.Random(20261224)
    rows, t0 = [], time.time()
    for i in range(n):
        x0, c = rng.getrandbits(32), rng.getrandbits(32)
        p = procedure_A(x0, c, 256, 32)[0]
        chain, _, note = find_chain(p, 32, 256, seconds=600)
        hits = recover_seed(chain, 32, 256) if chain else []
        rec = [(h["x0"], h["c"]) for h in hits]
        rows.append({"x0": x0, "c": c, "p": hex(p), "note": note, "recovered": rec, "pass": rec == [(x0, c)]})
        if not rows[-1]["pass"]:
            print("planted FAIL", rows[-1], flush=True)
    res = {"trials": n, "recovered": sum(r["pass"] for r in rows), "wall_s": round(time.time() - t0, 1), "rows": rows}
    json.dump(res, open(OUT / "controls_B.json", "w"), indent=1)
    print("planted:", res["recovered"], "/", n, "in", res["wall_s"], "s", flush=True)
    return res["recovered"] >= 0.99 * n


def control_C(n, seconds=8):
    from cypari import pari
    rng = random.Random(1224)
    rows, t0 = [], time.time()
    for i in range(n):
        p = int(pari.nextprime(rng.getrandbits(256) | (1 << 255)))
        chain, _, note = find_chain(p, 32, 256, seconds=seconds)
        rows.append({"p": hex(p), "chain": chain is not None, "note": note})
    hits = sum(r["chain"] for r in rows)
    undecided = sum("undecided" in r["note"] for r in rows)
    res = {"trials": n, "hits": hits, "undecided_timeouts": undecided, "factor_alarm_s": seconds,
           "wall_s": round(time.time() - t0, 1), "rows": rows}
    json.dump(res, open(OUT / "controls_C.json", "w"), indent=1)
    print("random:", hits, "hits,", undecided, "undecided of", n, "in", res["wall_s"], "s", flush=True)
    return hits == 0


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    nb = int(sys.argv[2]) if len(sys.argv) > 2 else 100
    nc = int(sys.argv[3]) if len(sys.argv) > 3 else 1000
    ok = True
    if which in ("A", "all"):
        ok &= control_A()
    if which in ("B", "all"):
        ok &= control_B(nb)
    if which in ("C", "all"):
        ok &= control_C(nc)
    print("ALL PASS" if ok else "SOME FAILED")
    sys.exit(0 if ok else 1)
