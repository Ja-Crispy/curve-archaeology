"""test_tierA.py -- runnable checks for phases/p5/tierA (exit non-zero on failure).

  python phases/p5/tierA/test_tierA.py      # inside the repo venv (gostcrypto installed)
Checks: (1) seeds.json internal consistency and the Streebog seed -> d relation (gostcrypto);
(2) params.json: every value used is cross-checked (>= 2 sources) and every generator lies on its curve;
(3) the backward continuation state 0x47000003 is exactly 2^24 LCG steps before x0 = 3, and the 16-bit
stream from 3 has the full 2^16 cycle; (4) results.json: preregistration hash matches the file, every
stage's controls pass rule 8 (planted >= 99%, null 0/1000), and no real-target hit is recorded.
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
fails = 0


def check(cond, msg):
    global fails
    print(("ok   " if cond else "FAIL ") + msg)
    fails += 0 if cond else 1


seeds = json.load(open(os.path.join(HERE, "seeds.json")))
try:
    import gostcrypto
    for n, s in seeds["sets"].items():
        seed = bytes.fromhex(s["seed_hex"])
        h = gostcrypto.gosthash.new("streebog512", data=seed).digest()
        p, d = int(s["p_rfc7836"], 16), int(s["d_rfc7836"], 16)
        check(len(seed) == 96, f"{n}: seed is 96 bytes")
        check(h.hex() == s["H512_seed_hex_paper"], f"{n}: Streebog-512(seed) == paper's H512")
        rel = (int.from_bytes(h[-32:], "big") % p == d) if n.endswith("256-paramSetA") else (int.from_bytes(h, "big") % p == d)
        check(rel, f"{n}: H512 (last 32 bytes for 256-bit) mod p == d (RFC 7836)")
        check(int(s["delta_hex_paper"], 16) == d, f"{n}: paper delta == RFC d")
except ImportError:
    print("SKIP gostcrypto not installed: Streebog checks skipped (stored flags: %s)" % {n: s["H512_paper_mod_p_equals_d"] or s.get("H512_paper_last32_mod_p_equals_d") for n, s in seeds["sets"].items()})

par = json.load(open(os.path.join(HERE, "params.json")))["sets"]
for n, r in par.items():
    check(r["generator_on_curve"], f"{n}: generator on curve")
tst = par["id-tc26-gost-3410-2012-512-paramSetTest"]
check(all(tst["cross_checked"][k] for k in ("p", "a", "b", "q", "x", "y")), "2012-512 Test set: p, a, b, q, x, y each in >= 2 sources")
check(all(all(r["cross_checked"].values()) for n, r in par.items() if "Xch" not in n), "every non-alias set fully cross-checked")

a, c, M = 97781173, 0x123, 1 << 32
y = 0x47000003
for _ in range(1 << 24):
    y = (a * y + c) & 0xFFFFFFFF
check(y == 3, "0x47000003 -> (2^24 steps) -> x0 = 3")
y, seen = 3, set()
while y not in seen:
    seen.add(y); y = (19381 * y + 0x123) & 0xFFFF
check(len(seen) == 1 << 16, "16-bit (19381, 0x123) stream from 3 is a full 2^16 cycle")

res_path = os.path.join(HERE, "results.json")
if os.path.exists(res_path):
    res = json.load(open(res_path))
    h = hashlib.sha256(open(os.path.join(HERE, "preregistration.yaml"), "rb").read()).hexdigest()
    check(res["preregistration_sha256"] == h, "preregistration.yaml unchanged since the run (sha256 matches results.json)")
    for st, v in res["stages"].items():
        cc = v["controls"]
        check(cc["planted_recovered"] >= 0.99 * cc["planted_trials"] and cc["planted_trials"] >= 100 and cc["null_hits"] == 0 and cc["null_trials"] >= 1000,
              f"stage {st}: controls {cc}")
        check(len(v["real_hits"]) == 0, f"stage {st}: no real-target hit recorded")
    for k in ("fingerprint_byte", "gost_anyc"):
        cc = res["python_stages"][k]["controls"]
        check(cc["planted_recovered"] >= 99 and cc["null_hits"] == 0, f"python stage {k}: controls {cc}")
        check(len(res["python_stages"][k]["hits"]) == 0, f"python stage {k}: no real-target hit")
    check(all(v["status"] == "negative" for v in res["verdict"].values()), "every target verdict negative")
    check(not any(r["chain"] for r in res["chain"]["rows"]), "no curve order has a Procedure-A chain")
else:
    print("SKIP results.json not present")

print(f"{fails} failures")
sys.exit(1 if fails else 0)
