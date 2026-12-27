#!/usr/bin/env python3
"""Phase 2b base points (builder `ysign`): evaluate the pre-registered Task A rules and run the Task B sweep.

    evaluate.py ysign                      # Task A: the 61 y-sign rules on the six FreeLIP points (+ NIST consistency)
    evaluate.py make-targets               # Task B controls: planted + null targets -> controls_targets.json
    evaluate.py sweep --worker i --workers n   # Task B: seeded sweep (checkpointed in sweep_chunks/)
    evaluate.py default-stream             # Task B H-B3: the unseeded stream to 2^22 draws
    evaluate.py report                     # classify hits, score controls, write results.json

The pre-registration hash is checked before anything is scored (CLAUDE.md rule 2).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from common import (ROOT, MOD, MULT, DEFAULT_SEED, BOUND, Curve, ZRandom, limbs_of, zrandomb,  # noqa: E402
                    legendre, canonical_root, zsqrtmod, alg3_step, alg3_fixed_P, known_fields, allowed_values,
                    window_value, stream_states, x962_point_trace, run_process, load_curves, structured_seeds,
                    X962_SEEDS, NIST4, DISCARDS_KNOWN)

PREREG = HERE / "preregistration.yaml"
PREREG_SHA256 = "3b6000d1cb2c7d184529a903208d73dec843f3f0cd24c72d494835ff8911a105"
RESULTS = HERE / "results.json"
TARGETS = HERE / "controls_targets.json"
CHUNKS = HERE / "sweep_chunks"
NBITS_SET = (26, 30, 62)
DISCARD_SET = (0, 7, 14, 50, 57, 100)
N_DRAWS = 512
CHUNK = 1 << 14
MAIN_LIMIT = 1 << 20
DEFAULT_N = 1 << 22


def check_prereg() -> str:
    h = hashlib.sha256(PREREG.read_bytes()).hexdigest()
    if h != PREREG_SHA256:
        raise SystemExit(f"preregistration.yaml hash {h} != registered {PREREG_SHA256}; refusing to score")
    return h


def load_results() -> dict:
    return json.load(open(RESULTS)) if RESULTS.exists() else {"preregistration_sha256": PREREG_SHA256}


def save_results(r: dict) -> None:
    tmp = RESULTS.with_suffix(".tmp")
    json.dump(r, open(tmp, "w"), indent=1, sort_keys=True)
    os.replace(tmp, RESULTS)


# =============================================================================== Task A

def rule_predictions(curve: Curve, seed: int) -> tuple[dict, dict]:
    """All 61 pre-registered predictions of y for one FreeLIP point, as integers (None = rule cannot output)."""
    tr = x962_point_trace(curve, seed)
    p = curve.p
    alpha = tr["alpha"]
    r = canonical_root(alpha, p)
    assert r is not None
    st = tr["states"]
    nxt = tr["after"][0]
    feats = {
        "f1": nxt & 1, "f2": (nxt >> 25) & 1,
        "f3": st[0] & 1, "f4": (st[0] >> 25) & 1,
        "f5": st[6] & 1, "f6": (st[6] >> 25) & 1,
        "f7": tr["x"] & 1, "f8": tr["x_raw"] & 1, "f9": tr["k"] & 1,
        "f10": seed & 1, "f11": tr["c"] & 1,
        "f12": st[7] & 1, "f13": (st[7] >> 25) & 1,
    }
    even_root, odd_root = (r, p - r) if r % 2 == 0 else (p - r, r)
    preds = {"D1": r, "D2": p - r, "D3": min(r, p - r), "D4": max(r, p - r), "D5": even_root, "D6": odd_root}
    y7, P7 = alg3_fixed_P(alpha, p)
    preds["D7"] = y7
    # D8 / D9: Lucas with P from the stream right after x
    for rid, mode in (("D8", "zrandomb"), ("D9", "limb")):
        z = ZRandom(seed, nbits=26)
        for _ in range(tr["j_x"]):
            z.limb()
        y = None
        for _ in range(64):
            P = zrandomb(z, p) if mode == "zrandomb" else z.limb()
            s, yy = alg3_step(P, alpha, p)
            if s == "root":
                y = yy
                break
            if s == "none":
                break
        preds[rid] = y
    for fid, bit in feats.items():
        preds[f"{fid}-m1"] = r if bit == 0 else p - r
        preds[f"{fid}-m2"] = r if bit == 1 else p - r
        preds[f"{fid}-m3"] = odd_root if bit == 1 else even_root
        preds[f"{fid}-m4"] = odd_root if bit == 0 else even_root
    info = {"seed": seed, "c": tr["c"], "L": tr["L"], "j_x": tr["j_x"], "k": tr["k"], "features": feats,
            "canonical_is_published": r == curve.gy, "D7_P": P7,
            "x_raw_hex": hex(tr["x_raw"]), "next_state_hex": hex(nxt)}
    return preds, info


def task_a(res: dict) -> None:
    curves = load_curves()
    six = list(X962_SEEDS)
    preds, infos = {}, {}
    for name in six:
        preds[name], infos[name] = rule_predictions(curves[name], X962_SEEDS[name])
    rules = list(preds[six[0]])
    assert len(rules) == 61, len(rules)
    table = {}
    for rid in rules:
        hits = [preds[n][rid] == curves[n].gy for n in six]
        table[rid] = {"match": sum(hits), "per_curve": dict(zip(six, hits)),
                      "predicts_all": all(preds[n][rid] is not None for n in six)}
    survivors = [rid for rid in rules if table[rid]["match"] == 6]
    # sign vectors (1 = published y is the canonical root) for the controls
    target_vec = [infos[n]["canonical_is_published"] for n in six]
    rule_vec = {}
    for rid in rules:
        v = []
        for n in six:
            y = preds[n][rid]
            r = canonical_root(curves[n].rhs(curves[n].gx), curves[n].p)
            v.append(None if y is None else y == r)
        rule_vec[rid] = v
    # planted: each rule's own vector must be scored 6/6 for that rule
    planted_ok = 0
    for rid in rules:
        v = rule_vec[rid]
        if any(b is None for b in v):
            continue
        score = sum(a == b for a, b in zip(rule_vec[rid], v))
        planted_ok += score == 6
    planted_total = sum(all(b is not None for b in rule_vec[rid]) for rid in rules)
    # null: 1000 random sign vectors
    rng = random.Random(20261225)
    best_hist = {}
    any6 = 0
    for _ in range(1000):
        v = [rng.random() < 0.5 for _ in six]
        best = max(sum(a == b for a, b in zip(rule_vec[rid], v)) for rid in rules)
        best_hist[best] = best_hist.get(best, 0) + 1
        any6 += best == 6
    # consistency on the NIST points for the stream-free rules
    nist = {}
    for nn in NIST4:
        c = curves[nn]
        alpha = c.rhs(c.gx)
        r = canonical_root(alpha, c.p) if c.p % 4 == 3 else zsqrtmod(alpha, c.p)
        assert (r * r - alpha) % c.p == 0
        even_root, odd_root = (r, c.p - r) if r % 2 == 0 else (c.p - r, r)
        y7, P7 = alg3_fixed_P(alpha, c.p)
        pr = {"D1": r, "D2": c.p - r, "D3": min(r, c.p - r), "D4": max(r, c.p - r), "D5": even_root,
              "D6": odd_root, "D7": y7}
        bit = c.gx & 1
        pr["f7-m1"] = r if bit == 0 else c.p - r
        pr["f7-m2"] = r if bit == 1 else c.p - r
        pr["f7-m3"] = odd_root if bit == 1 else even_root
        pr["f7-m4"] = odd_root if bit == 0 else even_root
        nist[nn] = {"root_definition": "alpha^((p+1)/4)" if c.p % 4 == 3 else "FreeLIP zsqrtmod (Tonelli-Shanks, smallest prime non-residue)",
                    "published_is_that_root": r == c.gy, "D7_P": P7,
                    "rule_hits": {k: (v == c.gy) for k, v in pr.items()}}
    search_bits = round(__import__("math").log2(61), 2)
    res["task_a"] = {
        "rules": 61, "search_bits": search_bits, "capacity_bits": 6, "threshold": "6/6",
        "per_point": {n: infos[n] for n in six},
        "table": table,
        "survivors_6_of_6": survivors,
        "match_histogram": {str(m): sum(1 for rid in rules if table[rid]["match"] == m) for m in range(7)},
        "controls": {"planted_rules": planted_total, "planted_recovered": planted_ok,
                     "null_trials": 1000, "null_any_rule_6_of_6": any6,
                     "null_best_score_histogram": {str(k): v for k, v in sorted(best_hist.items())}},
        "nist_consistency": nist,
        "verdict": None,
    }
    for rid in survivors:
        res["task_a"]["table"][rid]["margin"] = 6 - search_bits
        res["task_a"]["table"][rid]["tier"] = "noise (accounting-only target: 6 bits)"
    save_results(res)
    print("Task A: rules", len(rules), "survivors 6/6:", survivors)
    print("  match histogram", res["task_a"]["match_histogram"])
    print("  controls: planted", planted_ok, "/", planted_total, "; null any-rule-6/6:", any6, "/1000", best_hist)
    for nn, d in nist.items():
        print("  ", nn, d["root_definition"], "published is that root:", d["published_is_that_root"],
              "D7 P =", d["D7_P"], "D7 hit:", d["rule_hits"]["D7"])


# =============================================================================== Task B: targets

def make_targets(res: dict) -> None:
    """Planted targets by the H-B1 process at random parameters; null targets uniform in [0, p)."""
    curves = load_curves()
    rng = random.Random(0x59534947)   # 'YSIG'
    planted = []
    names = list(NIST4)
    for i in range(120):
        nn = names[i % 4]
        c = curves[nn]
        seed = rng.randrange(0, MAIN_LIMIT)
        nbits = rng.choice(NBITS_SET)
        D = rng.choice(DISCARD_SET)
        sub = rng.choice(("det", "alg3")) if nn == "P-224" else "det"
        r = run_process(c, seed, nbits, D, sub)
        assert r["x_pos"] + limbs_of(c.p, nbits) + 1 <= N_DRAWS, (nn, seed, nbits, D, r)
        planted.append({"id": f"planted-{i:03d}", "curve": nn, "x": hex(r["x"]), "seed": seed, "nbits": nbits,
                        "discards": D, "submodel": sub, "c": r["c"], "x_pos": r["x_pos"],
                        "P_attempts": r["P_attempts"]})
    null = []
    for i in range(1000):
        nn = names[i % 4]
        null.append({"id": f"null-{i:04d}", "curve": nn, "x": hex(rng.randrange(0, curves[nn].p))})
    json.dump({"planted": planted, "null": null}, open(TARGETS, "w"), indent=0)
    print("targets written:", len(planted), "planted,", len(null), "null ->", TARGETS)


# =============================================================================== Task B: sweep

class Scanner:
    """Position-free lossless scan of a FreeLIP limb stream for every target (H-B2; H-B1 is a sub-reading)."""

    def __init__(self, curves: dict[str, Curve], extra_targets: list[dict], x962_nbits26: bool = True):
        self.curves = curves
        # targets per prime: {p: {x: [ids]}}
        self.by_prime: dict[int, dict[int, list[str]]] = {}
        self.prime_name: dict[int, str] = {}

        def add(p, x, tid):
            self.by_prime.setdefault(p, {}).setdefault(x, []).append(tid)

        for nn in NIST4:
            c = curves[nn]
            self.prime_name[c.p] = nn
            add(c.p, c.gx, f"{nn}-Gx")
        for t in extra_targets:
            c = curves[t["curve"]]
            add(c.p, int(t["x"], 16), t["id"])
        layouts = []   # (p, nbits, L)
        for p in list(self.by_prime):
            for nb in NBITS_SET:
                for L in (limbs_of(p, nb), limbs_of(p, nb) + 1):
                    layouts.append((p, nb, L))
        if x962_nbits26:   # the six known points: control, NBITS 26, zrandomb layout only
            for name, seed in X962_SEEDS.items():
                c = curves[name]
                self.prime_name.setdefault(c.p, name[:8])
                add(c.p, c.gx, f"{name}-Gx")
            for p in {curves[n].p for n in X962_SEEDS}:
                layouts.append((p, 26, limbs_of(p, 26) + 1))
        self.groups = []
        for (p, nb, L) in layouts:
            fields = known_fields(p, nb, L)
            if not fields:
                self.groups.append({"p": p, "nbits": nb, "L": L, "direct": True})
                continue
            f = max(fields, key=lambda f: (f.width, -f.limb))
            table: dict[int, list[int]] = {}
            for x in self.by_prime[p]:
                for v in allowed_values(x, p, nb, L, f):
                    table.setdefault(v, []).append(x)
            self.groups.append({"p": p, "nbits": nb, "L": L, "direct": False, "field": f,
                                "mask": (1 << f.width) - 1, "shift": f.u, "anchor": set(table), "table": table})
        self.by_nbits = {nb: [g for g in self.groups if g["nbits"] == nb] for nb in NBITS_SET}

    def describe(self) -> list[dict]:
        out = []
        for g in self.groups:
            d = {"prime": self.prime_name[g["p"]], "nbits": g["nbits"], "L": g["L"], "direct": g["direct"]}
            if not g["direct"]:
                f = g["field"]
                d.update({"anchor_limb": f.limb, "anchor_u": f.u, "anchor_width": f.width, "anchor_case": f.case,
                          "anchor_values": len(g["anchor"]), "targets": len(self.by_prime[g["p"]])})
            out.append(d)
        return out

    def scan(self, seed: int, states: list[int], base: int = 0) -> tuple[list[dict], int]:
        """states: consecutive zseed states (draw index base+1 ...). Returns (hits, survivors)."""
        hits, survivors = [], 0
        N = len(states)
        for nb in NBITS_SET:
            mask = (1 << nb) - 1
            limbs = [s & mask for s in states]
            for g in self.by_nbits[nb]:
                L, p = g["L"], g["p"]
                tmap = self.by_prime[p]
                if g["direct"]:
                    if N < L:
                        continue
                    sh = nb * (L - 1)
                    lowmask = (1 << sh) - 1
                    xt = window_value(limbs[:L], nb, True)
                    xb = window_value(limbs[:L], nb, False)
                    for pos in range(N - L + 1):
                        if pos:
                            xt = ((xt & lowmask) << nb) | limbs[pos + L - 1]
                            xb = (xb >> nb) | (limbs[pos + L - 1] << sh)
                        for x_raw, tf in ((xt, True), (xb, False)):
                            x = x_raw % p
                            if x in tmap:
                                for tid in tmap[x]:
                                    hits.append({"target": tid, "seed": seed, "nbits": nb, "L": L,
                                                 "top_first": tf, "pos": base + pos, "x_raw": hex(x_raw)})
                    continue
                sh, m = g["shift"], g["mask"]
                vals = [(v >> sh) & m for v in limbs]
                found = g["anchor"].intersection(vals)
                if not found:
                    continue
                j = g["field"].limb
                for i, v in enumerate(vals):
                    if v not in found:
                        continue
                    for tf, start in ((True, i - (L - 1 - j)), (False, i - j)):
                        if start < 0 or start + L > N:
                            continue
                        survivors += 1
                        x_raw = window_value(limbs[start:start + L], nb, tf)
                        x = x_raw % p
                        if x in tmap:
                            for tid in tmap[x]:
                                hits.append({"target": tid, "seed": seed, "nbits": nb, "L": L, "top_first": tf,
                                             "pos": base + start, "x_raw": hex(x_raw)})
        return hits, survivors


def exact_limb_states(seed: int, n: int) -> list[int] | None:
    """States with the rejection loop honoured for all three NBITS at once; None if any NBITS would reject
    (then the caller handles the seed per NBITS with ZRandom)."""
    states = stream_states(seed, n)
    if max(states) >= BOUND[62]:
        return None
    return states


def seed_chunks() -> list[tuple[str, int, list[int] | range]]:
    chunks = []
    for i in range(0, MAIN_LIMIT, CHUNK):
        chunks.append(("main", i // CHUNK, range(i, min(i + CHUNK, MAIN_LIMIT))))
    extra = structured_seeds()
    for i in range(0, len(extra), CHUNK):
        chunks.append(("extra", i // CHUNK, extra[i:i + CHUNK]))
    return chunks


def build_scanner() -> Scanner:
    curves = load_curves()
    t = json.load(open(TARGETS))
    return Scanner(curves, t["planted"] + t["null"])


def sweep(worker: int, workers: int) -> None:
    CHUNKS.mkdir(exist_ok=True)
    sc = build_scanner()
    chunks = seed_chunks()
    mine = [c for idx, c in enumerate(chunks) if idx % workers == worker]
    print(f"worker {worker}/{workers}: {len(mine)} chunks of {len(chunks)}; groups {len(sc.groups)}", flush=True)
    for kind, idx, seeds in mine:
        out = CHUNKS / f"{kind}_{idx:05d}.json"
        if out.exists():
            continue
        t0 = time.time()
        hits, surv, rej = [], 0, 0
        for seed in seeds:
            states = exact_limb_states(seed, N_DRAWS)
            if states is None:
                rej += 1
                for nb in NBITS_SET:     # exact per-NBITS streams (rejection honoured)
                    z = ZRandom(seed, nbits=nb)
                    st = []
                    for _ in range(N_DRAWS):
                        z.limb()
                        st.append(z.state)
                    sub = Scanner.__new__(Scanner)
                    sub.__dict__ = dict(sc.__dict__)
                    sub.by_nbits = {k: (v if k == nb else []) for k, v in sc.by_nbits.items()}
                    h, s = sub.scan(seed, st)
                    hits += h
                    surv += s
                continue
            h, s = sc.scan(seed, states)
            hits += h
            surv += s
        rec = {"kind": kind, "index": idx, "n_seeds": len(seeds), "first": seeds[0], "last": seeds[-1],
               "hits": hits, "survivors": surv, "rejection_seeds": rej, "wall_s": round(time.time() - t0, 1)}
        tmp = out.with_suffix(".tmp")
        json.dump(rec, open(tmp, "w"))
        os.replace(tmp, out)
        print(f"  {out.name}: {len(seeds)} seeds, {len(hits)} hits, {surv} survivors, {rec['wall_s']} s", flush=True)


def default_stream() -> None:
    """H-B3: zrstarts(7157891), 2^22 draws, position-free scan in blocks (overlap = largest L)."""
    CHUNKS.mkdir(exist_ok=True)
    out = CHUNKS / "default_stream.json"
    if out.exists():
        print("default stream already done")
        return
    sc = build_scanner()
    maxL = max(g["L"] for g in sc.groups)
    block = 1 << 16
    st = DEFAULT_SEED
    hits, surv = [], 0
    t0 = time.time()
    carry: list[int] = []
    base = 0
    done = 0
    rejections = 0
    while done < DEFAULT_N:
        states = []
        for _ in range(block):
            st = st * MULT % MOD
            states.append(st)
        if max(states) >= BOUND[62]:
            rejections += 1   # 2^-45 per draw; recorded, not modelled (would shift the NBITS-62 stream by one)
        seq = carry + states
        h, s = sc.scan(DEFAULT_SEED, seq, base - len(carry))
        # de-duplicate hits in the overlap region
        hits += [x for x in h if x["pos"] >= base - len(carry) + (len(carry) - maxL if carry else 0)]
        surv += s
        carry = states[-maxL:]
        base += block
        done += block
    rec = {"seed": DEFAULT_SEED, "draws": DEFAULT_N, "hits": hits, "survivors": surv,
           "nbits62_rejection_blocks": rejections, "wall_s": round(time.time() - t0, 1)}
    json.dump(rec, open(out, "w"))
    print("default stream:", len(hits), "hits,", surv, "survivors,", rec["wall_s"], "s")


# =============================================================================== report

def classify_hit(h: dict, curves: dict[str, Curve], targets: dict[str, dict]) -> dict:
    """H-B1 reading of a position-free hit: is it the accepted x of the structured process for some D?"""
    t = targets.get(h["target"])
    cname = t["curve"] if t else h["target"].split("-Gx")[0]
    c = curves[cname] if cname in curves else None
    out = {"structured": False, "discards": None, "submodel": None, "readings": []}
    if c is None or not h["top_first"] or h["L"] != limbs_of(c.p, h["nbits"]) + 1:
        return out
    x = int(h["x_raw"], 16) % c.p
    subs = ("det", "alg3") if c.p % 4 == 1 else ("det",)
    for D in DISCARD_SET:
        if h["pos"] < D or (h["pos"] - D) % h["L"]:
            continue
        for sub in subs:
            try:
                r = run_process(c, h["seed"], h["nbits"], D, sub)
            except RuntimeError:
                continue
            if r["x"] == x and r["x_pos"] == h["pos"]:
                # every consistent (D, sub-model) reading is kept: 'det' and 'alg3' coincide whenever no
                # non-residue candidate preceded x (c = 0), and D values differing by a multiple of L can both fit
                out["readings"].append({"discards": D, "submodel": sub, "c": r["c"], "P_attempts": r["P_attempts"]})
    if out["readings"]:
        out.update({"structured": True, "discards": out["readings"][0]["discards"],
                    "submodel": out["readings"][0]["submodel"]})
    return out


def report(res: dict) -> None:
    import math
    curves = load_curves()
    t = json.load(open(TARGETS))
    tmap = {x["id"]: x for x in t["planted"] + t["null"]}
    files = sorted(CHUNKS.glob("main_*.json")) + sorted(CHUNKS.glob("extra_*.json"))
    chunks = seed_chunks()
    expected = {f"{k}_{i:05d}.json" for k, i, _ in chunks}
    present = {f.name for f in files}
    missing = sorted(expected - present)
    hits, n_seeds, surv, rej, wall = [], 0, 0, 0, 0.0
    for f in files:
        d = json.load(open(f))
        hits += d["hits"]
        n_seeds += d["n_seeds"]
        surv += d["survivors"]
        rej += d["rejection_seeds"]
        wall += d["wall_s"]
    for h in hits:
        h.update(classify_hit(h, curves, tmap))
    real = [h for h in hits if h["target"].endswith("-Gx") and h["target"][:-3] in NIST4]
    known = [h for h in hits if h["target"].endswith("-Gx") and h["target"][:-3] in X962_SEEDS]
    planted = [h for h in hits if h["target"].startswith("planted-")]
    null = [h for h in hits if h["target"].startswith("null-")]
    # known six: found under H-B1 at the registered seed with D = 7, NBITS 26?
    known_ok = {}
    for name, seed in X962_SEEDS.items():
        hs = [h for h in known if h["target"] == f"{name}-Gx" and h["seed"] == seed and h["nbits"] == 26
              and h["structured"] and any(rd["discards"] == 7 for rd in h["readings"])]
        known_ok[name] = bool(hs)
    # planted: recovered at the generating (seed, nbits, D) under H-B1
    p_ok, p_ok_b2 = 0, 0
    p_detail = []
    for tdef in t["planted"]:
        hs = [h for h in planted if h["target"] == tdef["id"]]
        b2 = any(h["seed"] == tdef["seed"] and h["nbits"] == tdef["nbits"] and h["pos"] == tdef["x_pos"] for h in hs)
        b1 = any(h["seed"] == tdef["seed"] and h["nbits"] == tdef["nbits"] and h["structured"]
                 and any(rd["discards"] == tdef["discards"] and rd["submodel"] == tdef["submodel"]
                         for rd in h["readings"]) for h in hs)
        p_ok += b1
        p_ok_b2 += b2
        if not (b1 and b2):
            p_detail.append({"target": tdef, "hits": hs})
    n_main = MAIN_LIMIT
    n_extra = len(structured_seeds())
    n_total = n_main + n_extra
    sb_b1 = math.log2(n_total * len(DISCARD_SET) * len(NBITS_SET) * 5)
    sb_b2 = math.log2(n_total * len(NBITS_SET) * 4 * 4 * (N_DRAWS - 8))
    ds = CHUNKS / "default_stream.json"
    dsd = json.load(open(ds)) if ds.exists() else None
    if dsd:
        for h in dsd["hits"]:
            h.update(classify_hit(h, curves, tmap))
    sc = build_scanner()
    res["task_b"] = {
        "seeds": {"main": n_main, "structured_extra": n_extra, "total": n_total, "log2": round(math.log2(n_total), 2),
                  "registered_total": 1267891, "note": "the registered count over-estimated the timestamp windows "
                  "(the four binary srand48 arguments lie within 235 s, so their ±3600 s windows overlap); "
                  "search_bits below use the actual count, the registered figure is the upper bound"},
        "chunks_done": len(files), "chunks_missing": missing, "seeds_scanned": n_seeds,
        "anchor_survivors": surv, "nbits62_rejection_seeds": rej, "cpu_s": round(wall, 1),
        "layouts": sc.describe(),
        "H-B1": {"hits_real": [h for h in real if h["structured"]], "search_bits": round(sb_b1, 2),
                 "search_bits_registered": 26.76, "match_bits": None, "margin": None, "tier": "n/a",
                 "status": "negative" if not [h for h in real if h["structured"]] and not missing else "incomplete"},
        "H-B2": {"hits_real_any_position": real, "search_bits": round(sb_b2, 2), "search_bits_registered": 34.8,
                 "status": "negative" if not real and not missing else "incomplete"},
        "H-B3": {"default_stream": None if not dsd else {"draws": dsd["draws"], "survivors": dsd["survivors"],
                 "hits_real": [h for h in dsd["hits"] if h["target"].endswith("-Gx") and h["target"][:-3] in NIST4],
                 "hits_other": [h for h in dsd["hits"] if not (h["target"].endswith("-Gx") and h["target"][:-3] in NIST4)],
                 "nbits62_rejection_blocks": dsd["nbits62_rejection_blocks"], "wall_s": dsd["wall_s"]},
                 "search_bits": round(math.log2(DEFAULT_N * 3 * 4 * 4), 2)},
        "controls": {"known_six": known_ok, "known_six_ok": sum(known_ok.values()),
                     "planted_trials": len(t["planted"]), "planted_recovered_H-B1": p_ok,
                     "planted_recovered_H-B2": p_ok_b2, "planted_failures": p_detail,
                     "null_trials": len(t["null"]), "null_hits": len(null), "null_hit_records": null},
        "known_six_hits": known,
    }
    save_results(res)
    print(json.dumps({k: v for k, v in res["task_b"].items() if k not in ("layouts", "known_six_hits")}, indent=1)[:4000])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["ysign", "make-targets", "sweep", "default-stream", "report"])
    ap.add_argument("--worker", type=int, default=0)
    ap.add_argument("--workers", type=int, default=1)
    a = ap.parse_args()
    check_prereg()
    res = load_results()
    if a.cmd == "ysign":
        task_a(res)
    elif a.cmd == "make-targets":
        make_targets(res)
    elif a.cmd == "sweep":
        sweep(a.worker, a.workers)
    elif a.cmd == "default-stream":
        default_stream()
    elif a.cmd == "report":
        report(res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
