"""run.py -- GOST Tier-A corroboration search (phases/p5/tierA/preregistration.yaml).

  python run.py verify-seeds            # H1a: Streebog relation seed -> d (gostcrypto) + params cross-check summary
  python run.py build                   # target files (T5 real + planted + null) and results/manifest.json
  python run.py run-S <lo> <hi> <out>   # C stage S for classes lo..hi
  python run.py run-D <out>             # C stage D
  python run.py run-F <out>             # C stage F
  python run.py run-py <out>            # drand48 byte lattice + GOST any-c on T5 (+ controls)
  python run.py run-cont <out>          # H2b: CryptoPro-C stream continuation (3 streams) vs all 27 targets (+ controls)
  python run.py run-chain <out>         # H2a: chain test on the 9 curve orders (+ smoke controls)
  python run.py score                   # -> results.json
Inside the repo venv (`. .venv/bin/activate && . .venv/ca_env.sh`); binary from
`gcc -O2 -o $SWEEP_BIN ../siblings/sweep_core.c` (SWEEP_BIN env; default SCRATCH/sweep_core_gost3).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SIB = os.path.join(HERE, "..", "siblings")
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
RES = os.path.join(HERE, "results")
os.environ.setdefault("SWEEP_BIN", "/tmp/claude-0/s/503358631545/scratchpad/sweep_core_gost3")
BIN = os.environ["SWEEP_BIN"]
sys.path.insert(0, ROOT)
sys.path.insert(0, SIB)
sys.path.insert(0, os.path.join(HERE, ".."))
import sweep as SW  # noqa: E402  (the gost2 harness: CLASSES, py_stream, pack, ...)
from gens.core.gost import GostLCG  # noqa: E402

SEED_HI, POSITIONS_S, POSITIONS_D = SW.SEED_HI, SW.POSITIONS_S, SW.POSITIONS_D
CONT_POS32, CONT_POS16 = (1 << 24) + 64, 1 << 16
X0, C32, XBACK = 3, 0x123, 0x47000003      # XBACK = state 2^24 steps before x0 = 3 (checked in build())


def wordpad(v: int) -> bytes:
    return v.to_bytes(4 * ((v.bit_length() + 31) // 32), "big")


def t5_targets() -> dict[str, bytes]:
    seeds = json.load(open(os.path.join(HERE, "seeds.json")))["sets"]
    par = json.load(open(os.path.join(HERE, "params.json")))["sets"]
    tst = par["id-tc26-gost-3410-2012-512-paramSetTest"]
    assert all(tst["cross_checked"][k] for k in ("p", "b", "x")), "2012-512 Test set not cross-checked"
    return {"seed_256A": bytes.fromhex(seeds["id-tc26-gost-3410-2012-256-paramSetA"]["seed_hex"]),
            "seed_512C": bytes.fromhex(seeds["id-tc26-gost-3410-2012-512-paramSetC"]["seed_hex"]),
            "p_512test": wordpad(int(tst["p"], 16)), "b_512test": wordpad(int(tst["b"], 16)), "x_512test": wordpad(int(tst["x"], 16))}


def all27_targets() -> dict[str, bytes]:
    t = dict(SW.real_targets())           # the 22 gost2 targets (same files, same layouts)
    t.update(t5_targets())
    return t


def q_targets() -> dict[str, int]:
    par = json.load(open(os.path.join(HERE, "params.json")))["sets"]
    names = {"q_test2001": "id-GostR3410-2001-TestParamSet", "q_cpA": "id-GostR3410-2001-CryptoPro-A-ParamSet",
             "q_cpB": "id-GostR3410-2001-CryptoPro-B-ParamSet", "q_cpC": "id-GostR3410-2001-CryptoPro-C-ParamSet",
             "q_512A": "id-tc26-gost-3410-12-512-paramSetA", "q_512B": "id-tc26-gost-3410-12-512-paramSetB",
             "q_2012_256A": "id-tc26-gost-3410-2012-256-paramSetA", "q_512C": "id-tc26-gost-3410-2012-512-paramSetC",
             "q_512test": "id-tc26-gost-3410-2012-512-paramSetTest"}
    out = {}
    for k, n in names.items():
        assert par[n]["cross_checked"]["q"], n
        out[k] = int(par[n]["q"], 16)
    return out


# ----------------------------------------------------------------------------- H1a
def verify_seeds():
    import gostcrypto
    seeds = json.load(open(os.path.join(HERE, "seeds.json")))
    out = {"gostcrypto_version": getattr(gostcrypto, "__version__", "1.2.5"), "sets": {}}
    ok = True
    for n, s in seeds["sets"].items():
        seed = bytes.fromhex(s["seed_hex"])
        h = gostcrypto.gosthash.new("streebog512", data=seed).digest()
        p, d = int(s["p_rfc7836"], 16), int(s["d_rfc7836"], 16)
        r = {"seed_bytes": len(seed), "H512_equals_paper": h.hex() == s["H512_seed_hex_paper"],
             "d_relation": ("last32(H512) mod p == d" if n.endswith("256-paramSetA") else "H512 mod p == d"),
             "d_relation_holds": (int.from_bytes(h[-32:], "big") % p == d) if n.endswith("256-paramSetA") else (int.from_bytes(h, "big") % p == d),
             "paper_delta_equals_rfc_d": s["delta_paper_equals_d_rfc7836"]}
        ok &= r["H512_equals_paper"] and r["d_relation_holds"] and r["paper_delta_equals_rfc_d"]
        out["sets"][n] = r
    out["all_ok"] = ok
    par = json.load(open(os.path.join(HERE, "params.json")))["sets"]
    out["params_crosscheck"] = {n: {"all_cross_checked": all(r["cross_checked"].values()), "generator_on_curve": r["generator_on_curve"],
                                    "sources": {k: v for k, v in r["_sources"].items()}} for n, r in par.items()}
    os.makedirs(RES, exist_ok=True)
    json.dump(out, open(os.path.join(RES, "verify_seeds.json"), "w"), indent=1)
    print(json.dumps(out["sets"], indent=1), "ALL OK" if ok else "FAILED")
    return ok


# ----------------------------------------------------------------------------- build
def build():
    rng = random.Random(20261226)
    real = t5_targets()
    os.makedirs(RES, exist_ok=True)
    # sanity: backward state
    y = XBACK
    for _ in range(1 << 24):
        y = (97781173 * y + C32) & 0xFFFFFFFF
    assert y == X0, "XBACK is not 2^24 steps before x0"
    manifest = {"real": {k: v.hex() for k, v in real.items()}, "planted_SD": [], "planted_F": [], "planted_D": [], "planted_C": [],
                "preregistration_sha256": hashlib.sha256(open(os.path.join(HERE, "preregistration.yaml"), "rb").read()).hexdigest()}
    # S/D files (as gost2 build(), with this run's targets)
    sd = dict(real)
    for i in range(100):
        name = rng.choice(SW.S_CLASSES); idx, f, w, _ = SW.CLASSES[name]
        seed, pos = rng.randrange(SEED_HI), rng.randrange(POSITIONS_S)
        e, rev = (rng.randrange(2) if f > 1 else 0), rng.randrange(2)
        nxt = SW.py_stream(name, seed)
        for _ in range(pos): nxt()
        fields = [nxt() for _ in range(8 // f)]
        sd[f"plantedSD_{i}"] = SW.pack(fields, f, e, rev)
        manifest["planted_SD"].append({"id": f"plantedSD_{i}", "gen": name, "seed": seed, "position": pos, "f": f, "e": e, "rev": rev})
    for i in range(1000):
        sd[f"nullSD_{i}"] = rng.randbytes(8)
    with open(os.path.join(HERE, "targets_SD.txt"), "w") as fp:
        for k, v in sd.items(): fp.write(f"{k} {v.hex()}\n")
    ft = dict(real)
    for name in SW.F_CLASSES:
        idx, f, w, _ = SW.CLASSES[name]
        for i in range(100):
            seed = rng.randrange(1 << 48)
            nxt = SW.py_stream(name, seed)
            for _ in range(rng.randrange(50)): nxt()
            nf = 56 // f; fields = [nxt() for _ in range(nf)]
            e, rev, off = (rng.randrange(2) if f > 1 else 0), rng.randrange(2), rng.randrange(4)
            ft[f"plantedF_{name}_{i}"] = rng.randbytes(off) + SW.pack(fields, f, e, rev) + rng.randbytes(3 - off)
            manifest["planted_F"].append({"id": f"plantedF_{name}_{i}", "gen": name, "f": f, "e": e, "rev": rev, "off": off, "nf": nf})
    for i in range(1000):
        ft[f"nullF_{i}"] = rng.randbytes(56)
    with open(os.path.join(HERE, "targets_F.txt"), "w") as fp:
        for k, v in ft.items(): fp.write(f"{k} {v.hex()}\n")
    dt = dict(real)
    for i in range(100):
        name = rng.choice(list(SW.DEFAULTS)); idx, f, w, _ = SW.CLASSES[name]
        pos = rng.randrange(1 << 16); e, rev = (rng.randrange(2) if f > 1 else 0), rng.randrange(2)
        nxt = SW.py_default_stream(name)
        for _ in range(pos): nxt()
        fields = [nxt() for _ in range(8 // f)]
        dt[f"plantedD_{i}"] = SW.pack(fields, f, e, rev)
        manifest["planted_D"].append({"id": f"plantedD_{i}", "gen": name, "seed": SW.DEFAULTS[name], "position": pos, "f": f, "e": e, "rev": rev})
    for i in range(1000):
        dt[f"nullD_{i}"] = rng.randbytes(8)
    with open(os.path.join(HERE, "targets_D.txt"), "w") as fp:
        for k, v in dt.items(): fp.write(f"{k} {v.hex()}\n")
    # continuation file: all 27 real targets + planted windows of the three continuation streams + null
    ct = all27_targets()
    manifest["real_cont"] = {k: v.hex() for k, v in ct.items()}
    streams = [("gost32_c0x123", X0, CONT_POS32, 4), ("gost32_c0x123", XBACK, CONT_POS32, 4), ("gost16_c0x123", X0, CONT_POS16, 2)]
    for i in range(100):
        name, seed, npos, f = streams[i % 3]
        pos = rng.randrange(npos - 8)
        g = GostLCG(seed, C32, 32 if f == 4 else 16)
        for _ in range(pos): g.next_raw()
        fields = [g.next_raw() for _ in range(8 // f)]
        e, rev = rng.randrange(2), rng.randrange(2)
        ct[f"plantedC_{i}"] = SW.pack(fields, f, e, rev)
        manifest["planted_C"].append({"id": f"plantedC_{i}", "gen": name, "seed": seed, "position": pos, "f": f, "e": e, "rev": rev})
    for i in range(1000):
        ct[f"nullC_{i}"] = rng.randbytes(8)
    with open(os.path.join(HERE, "targets_C.txt"), "w") as fp:
        for k, v in ct.items(): fp.write(f"{k} {v.hex()}\n")
    json.dump(manifest, open(os.path.join(RES, "manifest.json"), "w"), indent=1)
    print(f"targets: T5 {len(real)}, SD {len(sd)}, F {len(ft)}, D {len(dt)}, C {len(ct)}")


def run_c(args, out):
    t0 = time.time()
    with open(out, "w") as fp:
        subprocess.run([BIN] + args, stdout=fp, check=True)
    print(f"{args[:3]} -> {out} in {time.time() - t0:.0f} s")


# ----------------------------------------------------------------------------- H2b continuation (stage S machinery, specific seeds)
def run_cont(out):
    gi32, gi16 = SW.CLASSES["gost32_c0x123"][0], SW.CLASSES["gost16_c0x123"][0]
    tf = os.path.join(HERE, "targets_C.txt")
    t0 = time.time()
    with open(out, "w") as fp:
        for gi, seed, npos in ((gi32, X0, CONT_POS32), (gi32, XBACK, CONT_POS32), (gi16, X0, CONT_POS16)):
            subprocess.run([BIN, tf, "S", str(seed), str(seed + 1), str(npos), str(gi), str(gi)], stdout=fp, check=True)
    print(f"continuation -> {out} in {time.time() - t0:.0f} s")


# ----------------------------------------------------------------------------- Python stages on T5 (as gost2 py_stage (1), (2))
def py_stage(out):
    from gens.core.rand48 import Rand48
    from solvers import lcg_lattice as LL
    rng = random.Random(778)
    real = t5_targets()
    res = {}
    A48, C48, M48 = 0x5DEECE66D, 0xB, 1 << 48

    def byte_scan(tb: bytes):
        found, n_tests = [], 0
        for rev in (0, 1):
            seq_all = list(tb)[::-1] if rev else list(tb)
            for st in range(0, len(seq_all) - 9):
                n_tests += 1
                r = LL.recover(A48, C48, M48, seq_all[st:st + 10], 40, 8, enum_bits=0)
                for x in r.states:
                    n = 10; y = x
                    for _ in range(9): y = (A48 * y + C48) % M48
                    while st + n < len(seq_all):
                        y = (A48 * y + C48) % M48
                        if (y >> 40) != seq_all[st + n]: break
                        n += 1
                    found.append({"rev": rev, "start": st, "matched_bytes": n, "state0": hex(x), "match_bits": 8 * (n - 1)})
        return found, n_tests

    t0 = time.time(); hits, tests = [], 0
    for tid, tb in real.items():
        f, n = byte_scan(tb); tests += n
        hits += [dict(target=tid, gen="drand48_byte", **h) for h in f if h["matched_bytes"] >= 9]
    planted_ok = 0
    for i in range(100):
        st = rng.randrange(1 << 48); g = Rand48(state=st); fields = [g.byte() for _ in range(96)]
        rev = rng.randrange(2); off = rng.randrange(4)
        tb = rng.randbytes(off) + bytes(fields[::-1] if rev else fields) + rng.randbytes(3 - off)
        f, _ = byte_scan(tb)
        if any(h["matched_bytes"] >= 96 and h["rev"] == rev for h in f): planted_ok += 1
    null_hits = 0
    for i in range(1000):
        f, _ = byte_scan(rng.randbytes(96))
        null_hits += sum(1 for h in f if h["matched_bytes"] >= 9)
    res["fingerprint_byte"] = {"hits": hits, "tests": tests, "search_bits": 48 + math.log2(max(tests, 1)),
                               "controls": {"planted_trials": 100, "planted_recovered": planted_ok, "null_trials": 1000, "null_hits": null_hits},
                               "wall_s": round(time.time() - t0, 1)}
    json.dump(res, open(out, "w"), indent=1)

    def words(tb, f, e, rev):
        ws = [int.from_bytes(tb[i:i + f], "little" if e else "big") for i in range(0, len(tb) - len(tb) % f, f)]
        return ws[::-1] if rev else ws
    t0 = time.time(); ghits, gtests = [], 0
    for tid, tb in real.items():
        for a, m, f in ((97781173, 1 << 32, 4), (19381, 1 << 16, 2)):
            for off in range(f):
                for e in (0, 1):
                    for rev in (0, 1):
                        ws = words(tb[off:], f, e, rev)
                        for start in range(0, len(ws) - 3):
                            seq = ws[start:]
                            if len(seq) < 4: break
                            gtests += 1
                            r = LL.unknown_increment(a, m, seq[:4])
                            if r.get("ok"):
                                c = r["c"]; n = 4
                                while n < len(seq) and (a * seq[n - 1] + c) % m == seq[n]: n += 1
                                mb = (n - 2) * (32 if f == 4 else 16)
                                if mb >= 64 or (f == 2 and mb >= 32):
                                    ghits.append({"target": tid, "a": a, "c": c, "off": off, "e": e, "rev": rev, "start": start, "words": n, "match_bits": mb})
    pl = 0
    for i in range(100):
        a, m, f = (97781173, 1 << 32, 4) if i % 2 == 0 else (19381, 1 << 16, 2)
        x0, c = rng.randrange(m), rng.randrange(m); g = GostLCG(x0, c, 32 if f == 4 else 16); seq = g.words(6)
        r = LL.unknown_increment(a, m, seq[:4])
        if r.get("ok") and r["c"] == c: pl += 1
    nh = 0
    for i in range(1000):
        seq = [rng.randrange(1 << 32) for _ in range(4)]
        if LL.unknown_increment(97781173, 1 << 32, seq).get("ok"): nh += 1
    res["gost_anyc"] = {"hits": ghits, "tests": gtests, "search_bits_32": 32 + math.log2(max(gtests, 1)),
                        "controls": {"planted_trials": 100, "planted_recovered": pl, "null_trials": 1000, "null_hits": nh}, "wall_s": round(time.time() - t0, 1)}
    json.dump(res, open(out, "w"), indent=1)
    print("py stage done")


# ----------------------------------------------------------------------------- H2a chain test on the curve orders
def run_chain(out, cap=120, n_planted=5, n_null=50):
    from chain_recover import find_chain, recover_seed, verify_with_repo_generator
    from gens.core.gost import procedure_A
    from cypari import pari
    rows = []
    for k, q in q_targets().items():
        t = q.bit_length()
        for w in (32, 16):
            t0 = time.time()
            chain, facs, note = find_chain(q, w, t, seconds=cap)
            rec = None
            if chain:
                hits = recover_seed(chain, w, t)
                rec = [{"x0": hex(h["x0"]), "c": hex(h["c"]), "forward_ok": verify_with_repo_generator(h["x0"], h["c"], w, t, q)} for h in hits]
            f = facs.get(q)
            rows.append({"target": k, "bits": t, "width": w, "chain": [hex(c) for c in chain] if chain else None, "note": note,
                         "q_minus_1_factor_bits": [[hex(p), e, p.bit_length()] for p, e in f] if f else None, "recovered": rec, "wall_s": round(time.time() - t0, 1)})
            print(k, t, "w =", w, "->", note, rows[-1]["wall_s"], "s", flush=True)
            json.dump({"rows": rows}, open(out, "w"), indent=1)
    # smoke controls through the same pipeline (full controls: phases/p5/results/controls_{A,B,C}.json)
    rng = random.Random(20261226)
    pl = []
    for i in range(n_planted):
        x0, c = rng.getrandbits(32), rng.getrandbits(32)
        p = procedure_A(x0, c, 256, 32)[0]
        chain, _, note = find_chain(p, 32, 256, seconds=600)
        rec = [(h["x0"], h["c"]) for h in recover_seed(chain, 32, 256)] if chain else []
        pl.append({"x0": x0, "c": c, "pass": rec == [(x0, c)]})
    nulls = []
    for i in range(n_null):
        p = int(pari.nextprime(rng.getrandbits(256) | (1 << 255)))
        chain, _, note = find_chain(p, 32, 256, seconds=8)
        nulls.append({"p": hex(p), "chain": chain is not None, "undecided": "undecided" in note})
    res = {"rows": rows, "factor_cap_s": cap, "tests": len(rows), "search_bits": math.log2(len(rows)),
           "smoke_controls": {"planted_trials": n_planted, "planted_recovered": sum(r["pass"] for r in pl), "null_trials": n_null,
                              "null_hits": sum(r["chain"] for r in nulls), "null_undecided": sum(r["undecided"] for r in nulls), "planted": pl},
           "full_controls": "phases/p5/results/controls_A.json (8/8), controls_B.json (100/100), controls_C.json (0/1000) — identical code path"}
    json.dump(res, open(out, "w"), indent=1)
    print("chain stage done; hits:", sum(1 for r in rows if r["chain"]))


# ----------------------------------------------------------------------------- scoring
def score():
    man = json.load(open(os.path.join(RES, "manifest.json")))
    real = set(man["real"]); real_c = set(man["real_cont"])
    out = {"preregistration_sha256": man["preregistration_sha256"], "date": "2026-12-26", "stages": {}}
    for stage in ("S", "D", "F", "C"):
        hits, summary = [], []
        for fn in sorted(os.listdir(RES)):
            if fn.startswith(f"stage{stage}") and fn.endswith(".jsonl"):
                for line in open(os.path.join(RES, fn)):
                    j = json.loads(line)
                    (summary if "summary" in j else hits).append(j)
        rl = real_c if stage == "C" else real
        real_hits = [h for h in hits if h["target"] in rl]
        pl = {"S": man["planted_SD"], "D": man["planted_D"], "F": man["planted_F"], "C": man["planted_C"]}[stage]
        found = 0
        for p in pl:
            ok = [h for h in hits if h["target"] == p["id"] and h["gen"] == p["gen"] and (stage == "F" or (h["seed"] == p["seed"] and h["position"] == p["position"]))]
            if stage == "F": ok = [h for h in ok if h["matched_fields"] >= p["nf"] and h["e"] == p["e"] and h["rev"] == p["rev"]]
            found += bool(ok)
        null_hits = sum(1 for h in hits if h["target"].startswith("null"))
        st = {"real_hits": real_hits, "summary": summary, "controls": {"planted_trials": len(pl), "planted_recovered": found, "null_trials": 1000, "null_hits": null_hits}}
        nwin_real = {k: bytes.fromhex(v) for k, v in (man["real_cont"] if stage == "C" else man["real"]).items() if len(v) >= 16}
        nreal = sum((len(b) - 7) * (1 * 2 + 2 * 2 + 2 * 2) for b in nwin_real.values())
        st["real_windows"] = nreal
        if stage == "S" and summary:
            classes = sum(s["classes"] for s in summary)
            st["search_bits"] = math.log2(classes) + 16 + 16 + math.log2(nreal)
        if stage == "D" and summary:
            st["search_bits"] = math.log2(summary[0]["streams"]) + math.log2(POSITIONS_D) + math.log2(nreal)
        if stage == "C" and summary:
            positions = sum(s["positions"] for s in summary)      # 2 x (2^24+64) + 2^16
            nreal32 = sum((len(b) - 7) * 4 for b in nwin_real.values())   # 32-bit windows: 2 e x 2 rev per offset
            st["search_bits"] = math.log2(positions) + math.log2(nreal32)
        if stage == "F" and summary:
            rf = os.path.join(HERE, "targets_F_real.txt")
            with open(rf, "w") as fp:
                fp.write("".join(l for l in open(os.path.join(HERE, "targets_F.txt")) if not (l.startswith("planted") or l.startswith("null"))))
            tr = [json.loads(l) for l in subprocess.run([BIN, rf, "F"], capture_output=True, text=True, check=True).stdout.splitlines()]
            tests_real = next(j["tests"] for j in tr if "summary" in j)
            st["tests_real"] = tests_real; st["search_bits_48bit_rows"] = 48 + math.log2(tests_real); st["search_bits_32bit_rows"] = 32 + math.log2(tests_real)
            st["real_hits_recount"] = [j for j in tr if "summary" not in j]
        out["stages"][stage] = st
    out["python_stages"] = json.load(open(os.path.join(RES, "py_stage.json")))
    out["chain"] = json.load(open(os.path.join(RES, "chain.json")))
    out["verify_seeds"] = json.load(open(os.path.join(RES, "verify_seeds.json")))
    verdict = {}
    for tid in man["real_cont"]:
        hs = [h for s in ("S", "D", "F", "C") for h in out["stages"][s]["real_hits"] if h["target"] == tid]
        if tid in real:
            hs += [h for h in out["python_stages"]["fingerprint_byte"]["hits"] if h["target"] == tid] + [h for h in out["python_stages"]["gost_anyc"]["hits"] if h["target"] == tid]
        verdict[tid] = {"bits": 4 * len(man["real_cont"][tid]), "stages": (["S", "D", "F", "byte", "anyc", "C"] if tid in real else ["C"]),
                        "hits_at_threshold": len(hs), "status": "negative" if not hs else "HIT: see hits"}
    out["verdict"] = verdict
    out["chain_verdict"] = {r["target"] + f"_w{r['width']}": ("HIT" if r["chain"] else ("undecided" if "undecided" in r["note"] else "negative")) for r in out["chain"]["rows"]}
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1)
    print(json.dumps({k: (v["controls"], len(v["real_hits"]), v.get("search_bits")) for k, v in out["stages"].items()}, indent=1))
    print(json.dumps(verdict, indent=1)); print(json.dumps(out["chain_verdict"], indent=1))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "verify-seeds": sys.exit(0 if verify_seeds() else 1)
    elif cmd == "build": build()
    elif cmd == "run-S": run_c([os.path.join(HERE, "targets_SD.txt"), "S", "0", str(SEED_HI), str(POSITIONS_S), sys.argv[2], sys.argv[3]], sys.argv[4])
    elif cmd == "run-D": run_c([os.path.join(HERE, "targets_D.txt"), "D", str(POSITIONS_D)], sys.argv[2])
    elif cmd == "run-F": run_c([os.path.join(HERE, "targets_F.txt"), "F"], sys.argv[2])
    elif cmd == "run-py": py_stage(sys.argv[2])
    elif cmd == "run-cont": run_cont(sys.argv[2])
    elif cmd == "run-chain": run_chain(sys.argv[2])
    elif cmd == "score": score()
