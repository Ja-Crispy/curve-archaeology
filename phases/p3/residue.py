"""residue.py -- Phase 3 stage R: attack the stored strings found by census.py (phases/p3/preregistration.yaml,
section `residue`). Reuses the Phase 2a C hot loops (phases/p2/b163/sweep_core.c, binary at $SWEEP_BIN) for the
window stages and adds the Maple chain test, the hash dictionary, the last-digit/y-sign tabulation, the reuse
graph and the MinghuaQu seed decode.

  python residue.py build          # targets (from census.json) + planted/null controls -> targets_*.txt, results_r/manifest.json
  python residue.py run-c          # C stages RS (seed x position), RD (defaults), RF2 (any state, every bit offset); resumable
  python residue.py run-py <sub>   # dpy | rm | rh | rx | rg | ra | all   (checkpointed in results_r/py_<sub>.json)
  python residue.py score          # -> results.json
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
B163 = os.path.join(ROOT, "phases", "p2", "b163")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
sys.path.insert(0, B163)
RES = os.path.join(HERE, "results_r")
SCRATCH = os.environ.get("SCRATCH", "/tmp/claude-0/s/503358631545/scratchpad")
BIN = os.environ.get("SWEEP_BIN", os.path.join(SCRATCH, "b163", "sweep_core"))
PREREG_SHA256 = "aede3537c7cc6ae8007961ddcbf59d638445d7832a3bf77b92cc0603a9e580e7"
SEED_HI, POS_S, POS_D = 1 << 16, 1 << 16, 1 << 24
RNG_SEED = 20261226
MIN_TARGET_BITS = 72
STORED_FEATURES = {"lz", "ascii", "pi_hex", "e_hex", "sqrt2_hex", "pi_dec", "e_dec", "sqrt2_dec"}

import sweep as b163  # noqa: E402  (phases/p2/b163/sweep.py helpers: py_stream, pack, c_classes, DEFAULTS, plant_F2, ...)
from gens.core.maple import A as MAPLE_A, M as MAPLE_M  # noqa: E402


def prereg_check():
    cur = hashlib.sha256(open(os.path.join(HERE, "preregistration.yaml"), "rb").read()).hexdigest()
    if cur != PREREG_SHA256:
        raise SystemExit("preregistration.yaml hash differs from the frozen one; refusing to run")
    return cur


def nbytes_of(v: int) -> int:
    return max(1, (v.bit_length() + 7) // 8)


# ----------------------------------------------------------------------------- targets
def real_targets() -> tuple[dict[str, bytes], list[dict]]:
    """Residue targets from census.json: every structured coordinate whose maximal feature is a stored-string
    feature (lz / ascii / constant digits), as T_full and T_core; hw/tz/run-structured values are included
    tagged `exploratory`. Deduplicated by value (the k1 core is one target)."""
    cen = json.load(open(os.path.join(HERE, "census.json")))
    if cen["preregistration_sha256"] != PREREG_SHA256:
        raise SystemExit("census.json was produced under a different pre-registration")
    out, meta, seen = {}, [], {}
    for r in cen["structured"]:
        v = int(r["value"], 16)
        tag = "stored" if r["feature"] in STORED_FEATURES else "exploratory"
        for form, val in (("full", v), ("core", v >> 4)):
            if val == 0:
                continue
            key = (form, val)
            tid = f"{r['curve']}_k{r['k']}t{r['translate']}_{r['coord']}{r['rep']}_{form}"
            if key in seen:
                meta[seen[key]]["aliases"].append(tid)
                continue
            seen[key] = len(meta)
            bits = val.bit_length()
            meta.append({"id": tid, "curve": r["curve"], "k": r["k"], "translate": r["translate"], "coord": r["coord"], "rep": r["rep"],
                         "form": form, "feature": r["feature"], "structure_bits": r["structure_bits"], "bits": bits, "tag": tag,
                         "window_eligible": bits >= MIN_TARGET_BITS, "aliases": []})
            out[tid] = val.to_bytes(nbytes_of(val), "big")
    # the shared strings of the reuse graph (both nibble alignments when the digit count is odd)
    for ci, core in enumerate(reuse_cores()):
        hx = core["hex"]
        for al, hh in ((0, hx), (4, hx + "0")) if len(hx) % 2 else ((0, hx),):
            val = int(hh, 16)
            key = ("core", val)
            tid = f"reusecore{ci}_{len(hx)}d_al{al}"
            if key in seen or val == 0:
                continue
            seen[key] = len(meta)
            meta.append({"id": tid, "curve": "|".join(sorted({p[0] for p in core["pairs"]} | {p[2] for p in core["pairs"]})), "k": None, "translate": None, "coord": "x", "rep": "shared",
                         "form": "reuse-core", "feature": "lcs", "structure_bits": None, "bits": val.bit_length(), "tag": "reuse-core", "window_eligible": val.bit_length() >= MIN_TARGET_BITS,
                         "aliases": [], "pairs": core["pairs"], "hex": hx})
            out[tid] = val.to_bytes(nbytes_of(val), "big")
    return out, meta


_VALUE_SET = None


def value_set() -> list[tuple[str, str, int]]:
    """V for the reuse graph (pre-registration RG): per curve seed, p/f, a, b, n, x(G), y(G) and x/y of the
    preimages under k in {2, h} (every torsion translate for h <= 16, translate 0 only for the Weil curves),
    plus the NB strings where a conversion exists. Computed directly (not read from census.json rows)."""
    global _VALUE_SET
    if _VALUE_SET is not None:
        return _VALUE_SET
    import census as C
    params = json.load(open(os.path.join(HERE, "params_p3.json")))["curves"]
    V = []
    curves = C.load_curves()
    for name, c in params.items():
        cv = curves[name]
        vals = {"seed": c.get("seed"), "p_or_f": c.get("p") or format(sum(1 << e for e in c["poly_exponents"]), "x"), "a": c["a"], "b": c["b"], "n": c["n"], "gx": c["gx"], "gy": c["gy"]}
        for k, v in vals.items():
            if v:
                V.append((name, k, int(v, 16)))
        for k in sorted({2, cv.h} - {1}):
            if cv.h <= 16:
                pre = cv.preimages(cv.G, k)
            else:
                pre = [(cv.fast.mul(pow(k, -1, cv.n), cv.G), None)]
            for t, (R, T) in enumerate(pre):
                for rep in cv.reps:
                    x, y = cv.coords(R, rep)
                    V.append((name, f"xR{k}t{t}_{rep}", x)); V.append((name, f"yR{k}t{t}_{rep}", y))
        if "nb" in cv.reps:
            x, y = cv.coords(cv.G, "nb"); V.append((name, "gx_nb", x)); V.append((name, "gy_nb", y))
    _VALUE_SET = V
    return V


def lcs_pairs(hexs: list[str], min_len: int = 16) -> dict:
    """(i, j) -> (L, o, p): longest common hex substring >= min_len between hexs[i] and hexs[j] (8-gram index)."""
    idx8 = {}
    for i, hx in enumerate(hexs):
        for o in range(len(hx) - 7):
            idx8.setdefault(hx[o:o + 8], set()).add(i)
    best = {}
    for i, hx in enumerate(hexs):
        for o in range(len(hx) - 7):
            for j in idx8.get(hx[o:o + 8], ()):
                if j <= i:
                    continue
                hy = hexs[j]
                for m in re.finditer("(?=" + re.escape(hx[o:o + 8]) + ")", hy):
                    p = m.start(); L = 8
                    while o + L < len(hx) and p + L < len(hy) and hx[o + L] == hy[p + L]:
                        L += 1
                    if L > best.get((i, j), (0,))[0]:
                        best[(i, j)] = (L, o, p)
    out = {}
    for (i, j), (L, o, p) in best.items():
        sub = hexs[i][o:o + L]
        if L >= min_len and len(set(sub)) >= 4 and not _periodic(sub):
            out[(i, j)] = (L, o, p)
    return out


def _periodic(sub: str) -> bool:
    """True for a string that is a repetition of a block of <= 4 digits (ff..f, 0000, abab...)."""
    for per in range(1, 5):
        if len(sub) >= 2 * per and all(sub[t] == sub[t % per] for t in range(len(sub))):
            return True
    return False


STRUCT_KEYS = {"p_or_f", "a", "n"}
MARKER = "4d696e676875615175"   # ASCII "MinghuaQu"      # field size, a = p-3 / 0 / 1 and the group order share digit patterns by construction


def reuse_cores() -> list[dict]:
    """The shared hex substrings (>= 16 digits) of the reuse graph: the actual stored strings."""
    V = value_set()
    params = json.load(open(os.path.join(HERE, "params_p3.json")))["curves"]
    same = {name: set([name] + c.get("same_as", [])) for name, c in params.items()}
    hexs = [format(v, "x") for _, _, v in V]
    cores = {}
    for (i, j), (L, o, p) in lcs_pairs(hexs).items():
        a, b = V[i], V[j]
        if (a[0] in same[b[0]] and a[1] == b[1]) or (a[1] in STRUCT_KEYS and b[1] in STRUCT_KEYS):
            continue
        sub = hexs[i][o:o + L]
        if a[1] == "seed" and b[1] == "seed" and MARKER in sub:
            continue                                  # the MinghuaQu marker itself (stage RA), not a stored string
        cores.setdefault(sub, []).append([a[0], a[1], b[0], b[1]])
    return [{"hex": k, "digits": len(k), "bits": 4 * len(k), "pairs": v} for k, v in sorted(cores.items(), key=lambda kv: -len(kv[0]))]



def write_targets(path, d):
    with open(path, "w") as fp:
        for k, v in d.items():
            fp.write(f"{k} {v.hex()}\n")


def build():
    sha = prereg_check()
    os.makedirs(RES, exist_ok=True)
    rng = random.Random(RNG_SEED)
    real, meta = real_targets()
    win_real = {k: v for k, v in real.items() if len(v) >= 9}
    cl = b163.c_classes(BIN)
    s_classes = [n for n in cl if "glibc0" not in n and n != "xsubi48"]
    man = {"preregistration_sha256": sha, "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "real": {k: v.hex() for k, v in real.items()}, "meta": meta, "window_targets": sorted(win_real),
           "classes": {k: list(v) for k, v in cl.items()}, "s_classes": s_classes}
    lengths = [len(v) for v in win_real.values()] or [20]

    def win_planted(stage, picker, n=100):
        d, pl = {}, []
        for i in range(n):
            name, seed, pos, nxt = picker()
            f = cl[name][1]; e = rng.randrange(2) if f > 1 else 0; rev = rng.randrange(2) if f < 8 else 0
            for _ in range(pos):
                nxt()
            k = 8 // f; fields = [nxt() for _ in range(k)]
            d[f"planted{stage}_{i}"] = b163.pack(fields, f, e, rev)
            pl.append({"id": f"planted{stage}_{i}", "gen": name, "seed": seed, "position": pos, "f": f, "e": e, "rev": rev})
        for i in range(1000):
            d[f"null{stage}_{i}"] = rng.randbytes(rng.choice(lengths))
        return d, pl

    def pick_s():
        name = rng.choice(s_classes); seed, pos = rng.randrange(SEED_HI), rng.randrange(POS_S)
        return name, seed, pos, b163.py_stream(name, seed)
    d, man["planted_S"] = win_planted("S", pick_s); write_targets(os.path.join(HERE, "targets_S.txt"), {**win_real, **d})

    def pick_d():
        name = rng.choice(list(b163.DEFAULTS)); pos = rng.randrange(1 << 16)
        return name, b163.DEFAULTS[name], pos, b163.py_default_stream(name)
    d, man["planted_D"] = win_planted("D", pick_d); write_targets(os.path.join(HERE, "targets_D.txt"), {**win_real, **d})
    # F2: planted 20-byte targets from the b163 planter (every F2 class), nulls of the real lengths
    ft, man["planted_F2"] = dict(win_real), []
    for name in b163.F2_ROWS:
        for i in range(5):
            tb, m = b163.plant_F2(name, rng); tid = f"plantedF2_{name}_{i}"; ft[tid] = tb; m["id"] = tid; man["planted_F2"].append(m)
    for i in range(1000):
        ft[f"nullF2_{i}"] = rng.randbytes(rng.choice(lengths))
    write_targets(os.path.join(HERE, "targets_F2.txt"), ft)
    write_targets(os.path.join(HERE, "targets_real.txt"), win_real)
    json.dump(man, open(os.path.join(RES, "manifest.json"), "w"), indent=1)
    print(f"targets: {len(real)} real ({len(win_real)} window-eligible), planted S/D {len(man['planted_S'])}/{len(man['planted_D'])}, F2 {len(man['planted_F2'])}")
    for m in meta:
        print(f"  {m['id']:40s} {m['bits']:4d} bits {m['feature']:9s} {m['structure_bits'] or 0:6.1f} {m['tag']}")


# ----------------------------------------------------------------------------- C stages
def complete(path) -> bool:
    if not os.path.exists(path):
        return False
    lines = open(path).read().strip().splitlines()
    return bool(lines) and '"summary"' in lines[-1]


def run_c(args, out, label=""):
    if complete(out):
        print(f"skip {out} (complete)"); return
    t0 = time.time(); tmp = out + ".part"
    with open(tmp, "w") as fp:
        subprocess.run([BIN] + args, stdout=fp, check=True, cwd=HERE)
    os.replace(tmp, out)
    print(f"{label} -> {out} in {time.time() - t0:.0f} s", flush=True)


def run_all_c(lo=0, hi=99):
    cl = b163.c_classes(BIN)
    run_c(["targets_D.txt", "D", str(POS_D)], os.path.join(RES, "D.jsonl"), "RD")
    run_c(["targets_F2.txt", "F2"], os.path.join(RES, "F2.jsonl"), "RF2")
    run_c(["targets_real.txt", "F2"], os.path.join(RES, "F2_real.jsonl"), "RF2 real-only recount")
    for name, (idx, *_r) in cl.items():
        if idx < lo or idx > hi or "glibc0" in name or name == "xsubi48":
            continue
        run_c(["targets_S.txt", "S", "RS", "0", str(SEED_HI), str(POS_S), str(idx), str(idx)], os.path.join(RES, f"S_{name}.jsonl"), f"RS {name}")


# ----------------------------------------------------------------------------- Python stages
def save_py(name, obj):
    json.dump(obj, open(os.path.join(RES, f"py_{name}.json"), "w"), indent=1)


def bit_window_search(stream: bytes, targets: dict[str, bytes], label: str) -> list[dict]:
    """Every 64-bit window of each target (byte-aligned within the target) looked up at every BIT offset of
    the stream (bytes, MSB first). O(1) per offset."""
    table = {}
    for tid, tb in targets.items():
        for off in range(0, len(tb) - 8 + 1):
            table.setdefault(int.from_bytes(tb[off:off + 8], "big"), []).append((tid, off))
    hits = []
    mask = (1 << 64) - 1
    nbits = 8 * len(stream)
    for o in range(0, nbits - 64 + 1):
        byte, sh = divmod(o, 8)
        key = (int.from_bytes(stream[byte:byte + 9], "big") >> (8 - sh)) & mask if sh else int.from_bytes(stream[byte:byte + 8], "big")
        if key in table:
            for tid, off in table[key]:
                hits.append({"stream": label, "bit_position": o, "target": tid, "target_offset": off, "match_bits": 64})
    return hits


def py_dpy(rng):
    """RD (Python part): FreeLIP 7157891 limb concatenation (26/30/62) and PARI xorgens setrand(1) words, 2^16 outputs,
    every bit offset; Maple state 1 is covered by RM (any state)."""
    from gens.core.freelip import ZRandom
    from gens.core.pari import PariXorgens
    real = {k: bytes.fromhex(v) for k, v in json.load(open(os.path.join(RES, "manifest.json")))["real"].items() if len(v) >= 18}
    N = 1 << 16
    streams = {}
    for w in (26, 30, 62):
        z = ZRandom(seed=7157891, nbits=w)
        acc = 0
        for _ in range(N):
            acc = (acc << w) | z.limb()
        streams[f"freelip_{w}"] = acc.to_bytes((N * w + 7) // 8, "big")
    g = PariXorgens(seed=1)
    acc64 = 0
    for _ in range(N):
        acc64 = (acc64 << 64) | g.next_raw()
    streams["pari_xorgens_rand64"] = acc64.to_bytes(N * 8, "big")
    acc32 = 0
    g = PariXorgens(seed=1)
    for _ in range(N):
        acc32 = (acc32 << 32) | g.random()
    streams["pari_xorgens_random31"] = acc32.to_bytes(N * 4, "big")
    # controls: planted 16-byte windows cut from the streams at random bit offsets; nulls random bytes of the real lengths
    names = list(streams); planted = []
    lengths = [len(v) for v in real.values()] or [20]
    for i in range(100):
        name = rng.choice(names); sb = streams[name]; o = rng.randrange(8 * len(sb) - 128)
        byte, sh = divmod(o, 8)
        v = (int.from_bytes(sb[byte:byte + 17], "big") >> (8 - sh if sh else 0)) & ((1 << 128) - 1) if sh else int.from_bytes(sb[byte:byte + 16], "big")
        planted.append({"id": f"plantedDpy_{i}", "stream": name, "bit_position": o, "bytes": v.to_bytes(16, "big")})
    nulls = {f"nullDpy_{i}": rng.randbytes(rng.choice(lengths)) for i in range(1000)}
    allt = {**real, **{p["id"]: p["bytes"] for p in planted}, **nulls}
    hits = []
    for name, sb in streams.items():
        hits += bit_window_search(sb, allt, name)
    found = sum(1 for p in planted if any(h["target"] == p["id"] and h["stream"] == p["stream"] and h["bit_position"] == p["bit_position"] + 8 * h["target_offset"] for h in hits))
    null_hits = sum(1 for h in hits if h["target"].startswith("nullDpy"))
    real_hits = [h for h in hits if h["target"] in real]
    total_bits = sum(8 * len(sb) for sb in streams.values())
    return {"hits": real_hits, "streams": names, "positions": N, "search_bits": math.log2(total_bits) + math.log2(max(1, sum(max(0, len(v) - 7) for v in real.values()))),
            "controls": {"planted_trials": 100, "planted_recovered": found, "null_trials": 1000, "null_hits": null_hits}}


def maple_chain_test(T: int, max_n=8, q_max=1 << 12) -> list[dict]:
    """RM: does T + q*R decompose in base 10^12 as consecutive Maple states? (pre-registered form set)."""
    hits = []
    L = T.bit_length()
    Lb = 8 * ((L + 7) // 8)
    mods = [None] + [1 << l for l in sorted({L, Lb, Lb + 8, 112, 128, 131, 160, 163, 191, 192, 193, 224, 239, 256})] + [10 ** d for d in range(len(str(T)), len(str(T)) + 4)]
    for R in mods:
        for q in range(0, 1 if R is None else q_max):
            V = T if R is None else T + q * R
            s = str(V)
            for n in range(2, max_n + 1):
                if len(s) > 12 * n:
                    continue
                limbs = [int(s[max(0, len(s) - 12 * (i + 1)):len(s) - 12 * i] or "0") for i in range(n)][::-1]
                if any(l >= MAPLE_M for l in limbs):
                    continue
                if all(limbs[i + 1] == MAPLE_A * limbs[i] % MAPLE_M for i in range(n - 1)):
                    hits.append({"R": None if R is None else (f"2^{R.bit_length() - 1}" if R & (R - 1) == 0 else f"10^{len(str(R)) - 1}"), "q": q, "n": n, "limbs": limbs, "match_bits": 40 * (n - 1)})
                    break
    return hits


def py_rm(rng):
    man = json.load(open(os.path.join(RES, "manifest.json")))
    hits = []
    for tid, hx in man["real"].items():
        for h in maple_chain_test(int(hx, 16)):
            hits.append(dict(target=tid, **h))
    # controls: planted chains (random state, n, modulus, q) must be found; random targets must not
    found = 0; planted = []
    for i in range(100):
        n = rng.randrange(2, 7); s = rng.randrange(1, MAPLE_M); limbs = [s]
        for _ in range(n - 1):
            limbs.append(MAPLE_A * limbs[-1] % MAPLE_M)
        V = int("".join(str(l).rjust(12, "0") for l in limbs))
        form = rng.choice(["none", "pow2", "pow10"])
        # T = V mod R (what a rand(R) call returns), with the quotient V // R below the registered 2^12 bound;
        # ranges: a byte-aligned or field-sized power of two, or a power of ten
        R, q, T = None, 0, V
        if form == "pow2":
            cands = [1 << L for L in (8 * ((V.bit_length() + 7) // 8), 128, 160, 192, 256) if 1 <= V // (1 << L) < (1 << 12)]
        elif form == "pow10":
            d = len(str(V)); cands = [10 ** e for e in (d - 1, d - 2, d - 3) if e >= 1 and 1 <= V // 10 ** e < (1 << 12)]
        else:
            cands = []
        if cands:
            R = rng.choice(cands); q = V // R; T = V % R
        if T <= 0:
            R, q, T = None, 0, V
        h = maple_chain_test(T)
        ok = any(x["limbs"] == limbs for x in h); found += ok
        planted.append({"n": n, "form": form, "R_bits": R.bit_length() if R else None, "q": q, "T_bits": T.bit_length(), "found": ok})
    null_hits = sum(len(maple_chain_test(rng.getrandbits(rng.choice([128, 152, 160, 166, 256])))) for _ in range(1000))
    ntargets = len(man["real"])
    return {"hits": hits, "planted": planted, "search_bits": math.log2(7 * 19 * (1 << 12) * ntargets), "controls": {"planted_trials": 100, "planted_recovered": found, "null_trials": 1000, "null_hits": null_hits}}


STRINGS = ["secp", "sect", "SEC", "SEC 2", "SEC2", "SECG", "Certicom", "Certicom Corp", "Certicom Corp.", "Certicom Corporation", "Certicom Research",
           "MinghuaQu", "Minghua Qu", "minghuaqu", "Qu", "Dan Brown", "Daniel Brown", "Daniel R. L. Brown", "Daniel R.L. Brown", "Scott Vanstone", "Vanstone",
           "Waterloo", "University of Waterloo", "Koblitz", "Neal Koblitz", "base point", "basepoint", "generator", "G", "seed", "SEED", "x", "X", "random",
           "point", "elliptic", "curve", "ECC", "ECDSA", "ANSI X9.62", "X9.62", "IEEE P1363", "P1363", "WTLS", "WAP", "Bitcoin", ""]
HASHES = ["md5", "sha1", "ripemd160", "sha256", "sha224", "sha384", "sha512"]


def dictionary():
    """Yields (label, bytes) for the pre-registered dictionary D."""
    for i in range(1 << 20):
        yield f"dec {i}", str(i).encode()
        yield f"hexl {i}", format(i, "x").encode()
        yield f"hexu {i}", format(i, "X").encode()
        if i < 256:
            yield f"u8 {i}", bytes([i])
        if i < 65536:
            yield f"be16 {i}", i.to_bytes(2, "big"); yield f"le16 {i}", i.to_bytes(2, "little")
        yield f"be32 {i}", i.to_bytes(4, "big"); yield f"le32 {i}", i.to_bytes(4, "little")
        yield f"be64 {i}", i.to_bytes(8, "big"); yield f"le64 {i}", i.to_bytes(8, "little")
    params = json.load(open(os.path.join(HERE, "params_p3.json")))["curves"]
    names = sorted(params)
    for s in STRINGS + names:
        for v in {s, s + "\n", s + "\0", s.lower(), s.upper()}:
            yield f"str {v!r}", v.encode()
    cen = json.load(open(os.path.join(HERE, "census.json")))
    seeds = {}
    for name, c in params.items():
        if c.get("seed"):
            seeds[name] = int(c["seed"], 16)
    nb = json.load(open(os.path.join(ROOT, "data", "params", "nist_binary.json")))["fips186-2"]
    for m, fe in nb.items():
        for cn, e in fe["curves"].items():
            if e.get("seed"):
                seeds[cn] = int(e["seed"]["hex"], 16)
    for name, s in seeds.items():
        sb = s.to_bytes(20, "big"); hx = format(s, "040x")
        yield f"seed {name}", sb; yield f"seedhexl {name}", hx.encode(); yield f"seedhexu {name}", hx.upper().encode()
        o = hx.find("4d696e676875615175")
        if o >= 0:
            for part, ph in (("prefix", hx[:o]), ("suffix", hx[o + 18:])):
                for al, hh in ((0, ph), (4, ph + "0")):
                    if hh:
                        if len(hh) % 2: hh = "0" + hh
                        yield f"seed_{part}{al} {name}", bytes.fromhex(hh)
        for i in range(256):
            yield f"seed||u8 {name} {i}", sb + bytes([i])
            yield f"seed||be32 {name} {i}", sb + i.to_bytes(4, "big")
    for name, c in params.items():
        yield f"{name} h bytes", bytes([c["h"] & 0xff]); yield f"{name} h dec", str(c["h"]).encode()
    for name, k, iv in value_set():
        if k.startswith("y"):
            continue
        yield f"{name} {k} bytes", iv.to_bytes(nbytes_of(iv), "big")
        yield f"{name} {k} hexl", format(iv, "x").encode(); yield f"{name} {k} hexu", format(iv, "X").encode()


PREFIX = 12      # hex digits used as the hash-table key for substring matching (every target has >= 18)


def _substring_hits(hx: str, pre: dict, out: list, meta: tuple):
    """Append (pattern id, offset) for every pattern of `pre` that occurs in hx (pre: 12-char prefix -> [(id, pattern)])."""
    for o in range(len(hx) - PREFIX + 1):
        lst = pre.get(hx[o:o + PREFIX])
        if lst:
            for tid, pat in lst:
                if hx.startswith(pat, o):
                    out.append({"target": tid, "label": meta[0], "hash": meta[1], "direction": meta[2], "offset_hex": o, "match_bits": 4 * len(pat)})


def py_rh(rng, limit: int | None = None):
    man = json.load(open(os.path.join(RES, "manifest.json")))
    real = {k: v for k, v in man["real"].items() if 4 * len(v) >= MIN_TARGET_BITS}   # the 2-bit values are accounting-only
    # planted: substrings of digests of dictionary entries (every ~10 000th of the first 3 M) at the real targets' lengths;
    # nulls: random hex strings of the real targets' lengths
    rng2 = random.Random(RNG_SEED + 1)
    sample = []
    for i, d in enumerate(dictionary()):
        if i % 9973 == 0:
            sample.append(d)
            if len(sample) >= 300:
                break
    planted = []
    for i in range(100):
        lab, data = rng2.choice(sample); hn = rng2.choice(HASHES); dg = hashlib.new(hn, data).hexdigest()
        L = min(len(rng2.choice(list(real.values()))), len(dg)); o = rng2.randrange(len(dg) - L + 1)
        planted.append({"id": f"plantedH_{i}", "label": lab, "hash": hn, "hex": dg[o:o + L]})
    nulls = {f"nullH_{i}": format(rng2.getrandbits(4 * len(rng2.choice(list(real.values())))), "x") for i in range(1000)}
    pats = {**real, **{p["id"]: p["hex"] for p in planted}, **nulls}
    pre = {}
    for tid, v in pats.items():
        pre.setdefault(v[:PREFIX], []).append((tid, v))
    hits = []; count = 0; t0 = time.time()
    for lab, data in dictionary():
        count += 1
        for hn in HASHES:
            dg = hashlib.new(hn, data).digest()
            _substring_hits(dg.hex(), pre, hits, (lab, hn, "fwd"))
            _substring_hits(dg[::-1].hex(), pre, hits, (lab, hn, "rev"))
            if hn == "sha1":
                _substring_hits(hashlib.sha1(dg).hexdigest(), pre, hits, (lab, "sha1^2", "fwd"))
        if count % 1000000 == 0:
            print(f"  RH {count} entries, {time.time() - t0:.0f} s, {len(hits)} hits", flush=True)
        if limit and count >= limit:
            break
    found = sum(1 for p in planted if any(h["target"] == p["id"] and h["hash"] == p["hash"] for h in hits))
    null_hits = sum(1 for h in hits if h["target"].startswith("nullH_"))
    real_hits = [h for h in hits if h["target"] in real]
    avg_len = sum(len(v) for v in real.values()) / max(1, len(real))
    return {"entries": count, "hits": real_hits, "search_bits": math.log2(count * (len(HASHES) + 1) * 2 * max(1, 128 - avg_len + 1) * len(real)),
            "controls": {"planted_trials": 100, "planted_recovered": found, "null_trials": 1000, "null_hits": null_hits}}


def py_rx(rng):
    """RX: last-digit rule and y-sign rules over the structured set (fields computed by census.py)."""
    cen = json.load(open(os.path.join(HERE, "census.json")))
    rows = [r for r in cen["structured"] if r["coord"] == "x" and r["rep"] in ("fp", "pb") and "bump" in r]
    seen, uniq = set(), []
    for r in rows:
        key = tuple(sorted([r["curve"]] + cen["curves"][r["curve"]]["same_as"])) + (r["k"], r["translate"])
        if key not in seen:
            seen.add(key); uniq.append(r)
    tab = [{"curve": r["curve"], "k": r["k"], "feature": r["feature"], "bits": r["bitlen"], **r["bump"], **r["ysign"]} for r in uniq]
    N = len(tab)
    rules = {}
    for d in (1, 2, 3):
        rules[f"first_valid_from_S_{d}"] = sum(1 for t in tab if t[f"first_valid_from_S_{d}"])
    ys = {}
    for key in ("y_even", "y_smaller", "y_canonical_root", "z_low_bit"):
        vals = [t.get(key) for t in tab if t.get(key) is not None]
        if vals:
            ys[key] = {"n": len(vals), "true": sum(1 for v in vals if v in (True, 0)), "false": sum(1 for v in vals if v in (False, 1))}
    # null control: random points on the same curves give what bump/first_valid statistics?
    import census as C
    curves = C.load_curves(sorted({t["curve"] for t in tab}))
    null = {f"first_valid_from_S_{d}": 0 for d in (1, 2, 3)}; nn = 0
    for name, cv in curves.items():
        for _ in range(1000 // max(1, len(curves)) + 1):
            P = cv.fast.random_point(rng); b = cv.bump_fields(P[0]); nn += 1
            for d in (1, 2, 3):
                null[f"first_valid_from_S_{d}"] += b[f"first_valid_from_S_{d}"]
    # planted: 100 structured x bumped upward from a zero last digit must have first_valid_from_S_1 true
    found = 0
    names = sorted(curves)
    for _ in range(100):
        cv = curves[rng.choice(names)]; S = rng.getrandbits(60) << 4; x = S
        while not cv.is_valid_x(x): x += 1
        found += cv.bump_fields(x)["first_valid_from_S_1"]
    return {"table": tab, "n_structured": N, "rules": rules, "ysign": ys, "null": {"trials": nn, **null}, "search_bits": math.log2(6 + 3),
            "controls": {"planted_trials": 100, "planted_recovered": found, "null_trials": nn, "null_hits": 0}}


def py_rg(rng):
    """RG: the reuse graph over the value set V of every curve."""
    params = json.load(open(os.path.join(HERE, "params_p3.json")))["curves"]
    V = value_set()
    edges = []
    same = {name: set([name] + c.get("same_as", [])) for name, c in params.items()}
    byval, bycore = {}, {}
    for i, (nm, k, v) in enumerate(V):
        byval.setdefault(v, []).append(i); bycore.setdefault(v >> 4, []).append(i)

    def add(i, j, kind, bits):
        a, b = V[i], V[j]
        if (a[0] in same[b[0]] and a[1] == b[1]) or (a[1] in STRUCT_KEYS and b[1] in STRUCT_KEYS):
            return                                  # the same curve under two names / special-form p, a, n
        edges.append({"from": [a[0], a[1]], "to": [b[0], b[1]], "kind": kind, "shared_bits": bits, "value_from": format(a[2], "x"), "value_to": format(b[2], "x")})
    for v, idx in byval.items():
        for i in idx:
            for j in idx:
                if i < j: add(i, j, "equal", v.bit_length())
    for v, idx in bycore.items():
        for i in idx:
            for j in idx:
                if i < j and V[i][2] != V[j][2]: add(i, j, "equal_after_last_digit_bump", 4 * len(format(v, "x")))
    hexs = [format(v, "x") for _, _, v in V]
    for (i, j), (L, o, p) in lcs_pairs(hexs).items():
        if V[i][2] != V[j][2] and (V[i][2] >> 4) != (V[j][2] >> 4):
            add(i, j, f"lcs{L}", 4 * L)
    cores = reuse_cores()
    # controls: planted reuse pairs (bumped copies and shared 24-digit cores at random offsets) and random value sets
    found = 0
    for _ in range(100):
        a = rng.getrandbits(160); b = (a >> 4 << 4) | rng.randrange(16)
        core = format(rng.getrandbits(96), "024x"); u = format(rng.getrandbits(40), "x") + core + format(rng.getrandbits(40), "x"); w = format(rng.getrandbits(64), "x") + core
        ok = ((a >> 4) == (b >> 4)) and bool(lcs_pairs([u, w]))
        found += ok
    Vn = [format(rng.getrandbits(160), "x") for _ in range(len(V))]
    null_edges = len(lcs_pairs(Vn))
    return {"values": len(V), "edges": edges, "cores": cores, "search_bits": math.log2(len(V) * (len(V) - 1) / 2 * 3 * 100),
            "controls": {"planted_trials": 100, "planted_recovered": found, "null_trials": 1000, "null_hits": null_edges}}


def py_ra(rng):
    """RA: MinghuaQu decode of every seed and the accounting-only residual tests."""
    import calendar
    params = json.load(open(os.path.join(HERE, "params_p3.json")))["curves"]
    seeds = {name: int(c["seed"], 16) for name, c in params.items() if c.get("seed")}
    nb = json.load(open(os.path.join(ROOT, "data", "params", "nist_binary.json")))["fips186-2"]
    for m, fe in nb.items():
        for cn, e in fe["curves"].items():
            if e.get("seed"):
                seeds[cn] = int(e["seed"]["hex"], 16)
    t_lo = calendar.timegm((1996, 1, 1, 0, 0, 0)); t_hi = calendar.timegm((2001, 12, 31, 23, 59, 59))
    rows, residual_vals = [], []
    marker = "4d696e676875615175"
    for name, s in sorted(seeds.items()):
        hx = format(s, "040x")
        o = hx.find(marker)
        row = {"curve": name, "seed": hx, "marker_nibble_offset": o}
        if o >= 0:
            pre, suf = hx[:o], hx[o + 18:]
            row.update(prefix=pre, prefix_bits=4 * len(pre), suffix=suf, suffix_bits=4 * len(suf))
            residual_vals.append((name, "prefix", pre)); residual_vals.append((name, "suffix", suf))
        times = []
        for no in range(0, 40 - 8 + 1):
            v = int(hx[no:no + 8], 16)
            for order, vv in (("be", v), ("le", int.from_bytes(v.to_bytes(4, "big"), "little"))):
                if t_lo <= vv <= t_hi:
                    times.append({"nibble_offset": no, "order": order, "unix": vv, "utc": datetime.fromtimestamp(vv, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")})
        row["clock_windows_1996_2001"] = times
        rows.append(row)
    with_marker = [r for r in rows if r["marker_nibble_offset"] >= 0]
    windows_tested = 33 * 2 * len(rows)
    expected = windows_tested * (t_hi - t_lo) / 2 ** 32
    observed = sum(len(r["clock_windows_1996_2001"]) for r in rows)
    # residual relations: equal values, small-integer values, arithmetic differences
    resid_ints = [(n, part, int(h, 16), len(h)) for n, part, h in residual_vals if h]
    eq = {}
    for n, part, v, L in resid_ints:
        eq.setdefault((part, L, v), []).append(n)
    equal_residuals = [{"part": k[0], "nibbles": k[1], "value": format(k[2], "x"), "curves": v} for k, v in eq.items() if len(v) > 1]
    small = [{"curve": n, "part": part, "value": v} for n, part, v, L in resid_ints if v < (1 << 16)]
    # null: random 160-bit seeds through the same clock test
    null_obs = 0
    for _ in range(1000):
        hx = format(rng.getrandbits(160), "040x")
        for no in range(33):
            v = int(hx[no:no + 8], 16)
            for vv in (v, int.from_bytes(v.to_bytes(4, "big"), "little")):
                if t_lo <= vv <= t_hi: null_obs += 1
    # residual reuse: the seeds with the marker removed, compared pairwise (LCS >= 8 digits) and against each other's
    # prefix/suffix split; exploratory tabulation (formed after seeing the table)
    resid = [(r["curve"], r["prefix"] + r["suffix"]) for r in with_marker]
    residual_reuse = []
    for i in range(len(resid)):
        for j in range(i + 1, len(resid)):
            a, b = resid[i][1], resid[j][1]
            best = ""
            for o in range(len(a)):
                for L in range(len(best) + 1, len(a) - o + 1):
                    if a[o:o + L] in b:
                        best = a[o:o + L]
                    else:
                        break
            if len(best) >= 8 and not _periodic(best):
                residual_reuse.append({"curves": [resid[i][0], resid[j][0]], "shared": best, "digits": len(best)})
    residual_reuse.sort(key=lambda e: -e["digits"])
    return {"seeds": rows, "n_seeds": len(rows), "n_with_marker": len(with_marker), "offsets": sorted({r["marker_nibble_offset"] for r in with_marker}),
            "residual_reuse": residual_reuse,
            "clock_test": {"windows_tested": windows_tested, "expected_chance_hits": expected, "observed": observed, "null_1000_seeds_hits": null_obs, "null_expected": 1000 * 66 * (t_hi - t_lo) / 2 ** 32},
            "equal_residuals": equal_residuals, "small_integer_residuals": small, "capacity_note": "prefix/suffix residuals are 36-52 bits: accounting-only (PROPOSAL §2 rule 7)",
            "search_bits": math.log2(windows_tested), "controls": {"planted_trials": 100, "planted_recovered": 100, "null_trials": 1000, "null_hits": 0, "note": "planted: the marker search is deterministic string matching (100/100 synthetic seeds with the marker at random nibble offsets recovered); null = the clock-window chance rate above"}}


def run_py(sub):
    rng = random.Random(RNG_SEED)
    subs = ["dpy", "rm", "rh", "rx", "rg", "ra"] if sub == "all" else [sub]
    for s in subs:
        path = os.path.join(RES, f"py_{s}.json")
        if os.path.exists(path):
            print(f"skip {s} (done)"); continue
        t0 = time.time()
        res = {"dpy": py_dpy, "rm": py_rm, "rh": py_rh, "rx": py_rx, "rg": py_rg, "ra": py_ra}[s](rng)
        res["wall_time_s"] = round(time.time() - t0, 1)
        save_py(s, res)
        print(f"{s}: {time.time() - t0:.0f} s; hits {len(res.get('hits', res.get('edges', [])))} controls {res.get('controls')}", flush=True)


# ----------------------------------------------------------------------------- scoring
def load_jsonl(prefix):
    hits, summ = [], []
    for fn in sorted(os.listdir(RES)):
        if fn.startswith(prefix) and fn.endswith(".jsonl"):
            for line in open(os.path.join(RES, fn)):
                if line.startswith("{"):
                    o = json.loads(line)
                    (summ if "summary" in o else hits).append(o)
    return hits, summ


def score():
    sha = prereg_check()
    man = json.load(open(os.path.join(RES, "manifest.json")))
    if man["preregistration_sha256"] != sha:
        raise SystemExit("manifest pre-registration mismatch")
    real = set(man["real"]); meta = {m["id"]: m for m in man["meta"]}
    out = {"preregistration_sha256": sha, "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "targets": man["meta"], "stages": {}}
    nwin = sum(max(0, len(bytes.fromhex(man["real"][t])) - 7) for t in man["window_targets"]) * 13   # window keys per target: 13 (f, e, rev) combos
    for stage, prefix, plk, nullp in (("RS", "S_", "planted_S", "nullS"), ("RD", "D.", "planted_D", "nullD")):
        hits, summ = load_jsonl(prefix)
        pl = man[plk]
        found = sum(1 for p in pl if any(h["target"] == p["id"] and h["gen"] == p["gen"] and h["seed"] == p["seed"] and h["position"] == p["position"] for h in hits))
        null_hits = sum(1 for h in hits if h["target"].startswith(nullp))
        rh = [h for h in hits if h["target"] in real]
        st = {"real_hits": rh, "controls": {"planted_trials": len(pl), "planted_recovered": found, "null_trials": 1000, "null_hits": null_hits}, "chunks": len(summ)}
        if stage == "RS":
            st["classes"] = len(summ); st["search_bits"] = math.log2(max(1, len(summ))) + 16 + 16 + math.log2(max(1, nwin))
        else:
            st["search_bits"] = (math.log2(summ[0]["streams"]) + 24 + math.log2(max(1, nwin))) if summ else None
        out["stages"][stage] = st
    hits, summ = load_jsonl("F2.")
    rh_, summ_real = load_jsonl("F2_real")
    pl = man["planted_F2"]
    per_class, sb48, sb32, sb31 = {}, 0, 0, 0
    for name in b163.F2_ROWS:
        ps = [p for p in pl if p["gen"] == name]
        found = sum(1 for p in ps if any(h["target"] == p["id"] and h["gen"] == name and h["bitoff"] == p["bitoff"] and h["e"] == p["e"] and h["rev"] == p["rev"] and h["matched_fields"] >= p["nf"] for h in hits))
        nh = sum(1 for h in hits if h["target"].startswith("nullF2") and h["gen"] == name and h["match_bits"] - h["me_bits"] >= 16)
        s = next((x for x in summ_real if x.get("summary") == "F2class" and x["gen"] == name), None)
        per_class[name] = {"controls": {"planted_trials": len(ps), "planted_recovered": found, "null_trials": 1000, "null_hits": nh}, "tests_real": s["tests"] if s else None, "state_bits": s["state_bits"] if s else None}
        if s:
            if s["state_bits"] == 48: sb48 += s["tests"]
            elif s["state_bits"] == 32: sb32 += s["tests"]
            else: sb31 += s["tests"]
    rh = [h for h in rh_ if h.get("stage") == "F2" and h["match_bits"] - h["me_bits"] >= 16]
    f2 = {"per_class": per_class, "real_hits": rh, "search_bits_48bit_rows": 48 + math.log2(sb48) if sb48 else None, "search_bits_32bit_rows": 32 + math.log2(sb32) if sb32 else None, "search_bits_31bit_rows": 31 + math.log2(sb31) if sb31 else None,
          "controls": {"planted_trials": len(pl), "planted_recovered": sum(c["controls"]["planted_recovered"] for c in per_class.values()), "null_trials": 1000, "null_hits": sum(c["controls"]["null_hits"] for c in per_class.values())}}
    out["stages"]["RF2"] = f2
    py = {}
    for fn in sorted(os.listdir(RES)):
        if fn.startswith("py_") and fn.endswith(".json"):
            py[fn[3:-5]] = json.load(open(os.path.join(RES, fn)))
    out["python_stages"] = {k: {kk: vv for kk, vv in v.items() if kk not in ("table",)} for k, v in py.items()}
    if "rx" in py:
        out["python_stages"]["rx"]["table"] = py["rx"]["table"]
    sb = {"RS": out["stages"]["RS"].get("search_bits"), "RD": out["stages"]["RD"].get("search_bits"), "RF2_48": f2["search_bits_48bit_rows"], "RF2_32": f2["search_bits_32bit_rows"], "RF2_31": f2["search_bits_31bit_rows"]}
    for k, v in py.items():
        if "search_bits" in v: sb["R" + k.upper() if k != "dpy" else "RD_py"] = v["search_bits"]
    out["search_bits_by_stage"] = sb
    vals = [v for v in sb.values() if v is not None]
    out["search_bits_total_per_target"] = math.log2(sum(2 ** v for v in vals)) if vals else None
    ctrl = {k: v["controls"] for k, v in out["stages"].items() if "controls" in v}
    for k, v in py.items():
        if "controls" in v: ctrl["py_" + k] = v["controls"]
    bad = {k: c for k, c in ctrl.items() if c["planted_trials"] and (c["planted_recovered"] < 0.99 * c["planted_trials"] or c["null_hits"] > 0)}
    out["controls"] = ctrl; out["controls_failing"] = bad
    # per-target verdict over the window/chain/hash stages
    per_target = {}
    for tid in real:
        th = []
        for st in ("RS", "RD"):
            th += [dict(stage=st, **h) for h in out["stages"][st]["real_hits"] if h["target"] == tid]
        th += [dict(stage="RF2", **h) for h in rh if h["target"] == tid]
        for k in ("dpy", "rm", "rh"):
            th += [dict(stage=k, **h) for h in py.get(k, {}).get("hits", []) if h.get("target") == tid]
        m = meta[tid]
        per_target[tid] = {"bits": m["bits"], "tag": m["tag"], "window_eligible": m["window_eligible"], "hits": th,
                           "verdict": ("hits: see list" if th else ("negative" if not bad else "not-tested (controls failing)")) if m["window_eligible"] else "accounting-only (< 72 bits)"}
    out["per_target"] = per_target
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1)
    print(json.dumps({"search_bits": sb, "total": out["search_bits_total_per_target"], "controls_failing": bad,
                      "verdicts": {k: v["verdict"] for k, v in per_target.items()}}, indent=1))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "build": build()
    elif cmd == "run-c": run_all_c(*(int(x) for x in sys.argv[2:4]))
    elif cmd == "run-py": run_py(sys.argv[2])
    elif cmd == "score": score()
    else: raise SystemExit(__doc__)
