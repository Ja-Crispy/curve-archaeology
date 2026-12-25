"""T3 / choice_b_32858 confirmation test: early-abort SEA over b = 1..32858 for CryptoPro-C
(p = 0x9b9f..., a = p - 3): how many b < 32858 give prime group order (DiSSECT: 32858 is the 80th admissible).
Usage: python sea_b32858.py <lo> <hi> <out.json>   (checkpointed every 200 b)
"""
import json, os, sys, time
from cypari import pari
try:
    pari('default(parisizemax, 2000000000)')
except Exception:
    pass
dd = os.environ.get("CA_PARI_DATADIR") or os.environ.get("PARI_DATADIR")
if dd:
    pari(f'default(datadir, "{dd}")')
ps = json.load(open(os.path.join(os.path.dirname(__file__), "..", "gost_ec_params.json")))["param_sets"]
cpC = next(s for s in ps if s["name"] == "id-GostR3410-2001-CryptoPro-C-ParamSet")
p, a, q = int(cpC["p"], 16), int(cpC["a"], 16), int(cpC["q"], 16)
assert a == p - 3
lo, hi, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
rows, counts = [], {"aborted": 0, "composite": 0, "prime": 0, "singular": 0}
done = lo - 1
if os.path.exists(out):
    prev = json.load(open(out))
    rows, counts, done = prev["prime_or_composite_rows"], prev["counts"], prev["done_through"]
t0 = time.time()
for b in range(done + 1, hi + 1):
    if (4 * pow(a, 3, p) + 27 * b * b) % p == 0:
        counts["singular"] += 1
    else:
        n = int(pari.ellsea(pari.ellinit([a, b], p), 1))
        if n == 0:
            counts["aborted"] += 1
        elif pari.isprime(n):
            counts["prime"] += 1; rows.append({"b": b, "status": "prime_order", "order": str(n)})
        else:
            counts["composite"] += 1; rows.append({"b": b, "status": "composite_order", "order": str(n)})
    if b % 200 == 0 or b == hi:
        json.dump({"p": cpC["p"], "a": "p-3", "q_published": cpC["q"], "range": [lo, hi], "done_through": b,
                   "counts": counts, "prime_or_composite_rows": rows, "wall_s": round(time.time() - t0, 1)},
                  open(out, "w"), indent=1)
