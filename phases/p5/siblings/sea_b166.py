"""T3 / choice_b_166: re-verify 'b = 166 is the smallest b giving prime order'
for CryptoPro-A (p = 2^256 - 617, a = p - 3) with early-abort SEA, b = 1..166.
Usage: python sea_b166.py <lo> <hi> <out.json>   (two processes: 1..83, 84..166)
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
cpA = next(s for s in ps if s["name"] == "id-GostR3410-2001-CryptoPro-A-ParamSet")
p, a = int(cpA["p"], 16), int(cpA["a"], 16)
assert p == 2**256 - 617 and a == p - 3
lo, hi, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
rows = []
t0 = time.time()
for b in range(lo, hi + 1):
    t = time.time()
    if (4 * pow(a, 3, p) + 27 * b * b) % p == 0:
        rows.append({"b": b, "status": "singular", "s": 0.0}); continue
    E = pari.ellinit([a, b], p)
    n = int(pari.ellsea(E, 1))          # 0 = a small prime divides the order (early abort), else the full order
    if n == 0:
        rows.append({"b": b, "status": "aborted_small_factor", "s": round(time.time() - t, 3)})
    else:
        pr = bool(pari.isprime(n))
        rows.append({"b": b, "status": "prime_order" if pr else "composite_order", "order": str(n),
                     "s": round(time.time() - t, 3)})
    json.dump({"p": hex(p), "a": "p-3", "range": [lo, hi], "rows": rows, "wall_s": round(time.time() - t0, 1)},
              open(out, "w"), indent=1)
