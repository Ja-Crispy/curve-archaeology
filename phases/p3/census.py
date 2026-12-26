"""census.py -- Phase 3 stage C: every preimage of G under [k], k in {1..64} ∪ {h}, torsion translates included,
for every curve in params_p3.json, scored by the pre-registered features (scoring.py), with null and planted
controls. Writes census.json.

  python census.py run [--curves a,b,...] [--out census.json]     # the census (≈ minutes)
  python census.py controls                                        # null + planted controls -> census_controls.json
  python census.py show [census.json]                              # ranked table

Pre-registration: phases/p3/preregistration.yaml (SHA-256 frozen before the first run; checked here).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from cypari import pari  # noqa: E402

from ecfast import BinaryPari, PrimePari  # noqa: E402
from scoring import FEATURES, score  # noqa: E402
from x962.ec import BinaryEC, PrimeEC  # noqa: E402
from x962.gf2m import BasisConversion  # noqa: E402

PREREG_SHA256 = "aede3537c7cc6ae8007961ddcbf59d638445d7832a3bf77b92cc0603a9e580e7"
THRESHOLD = 24.0
K_MAX = 64
GAP_CAP = 4096
KEEP_BITS = 16.0     # rows stored in census.json (>= 8 as pre-registered gives a 21 MB file; the >= 16 cut is storage only)


def prereg_check():
    cur = hashlib.sha256(open(os.path.join(HERE, "preregistration.yaml"), "rb").read()).hexdigest()
    if cur != PREREG_SHA256:
        raise SystemExit(f"preregistration.yaml hash {cur} != frozen {PREREG_SHA256}; refusing to run")
    return cur


# ----------------------------------------------------------------------------- curves
class Curve:
    def __init__(self, name: str, c: dict):
        self.name, self.c = name, c
        self.kind = c["kind"]
        h = lambda k: int(c[k], 16) if isinstance(c.get(k), str) else c.get(k)
        self.a, self.b, self.n, self.h = h("a"), h("b"), h("n"), int(c["h"])
        self.G = (h("gx"), h("gy"))
        self.seed = h("seed")
        self.same_as = c.get("same_as", [])
        self.reps = ["pb"] if self.kind == "binary" else ["fp"]
        self.conv = None
        if self.kind == "prime":
            self.p = h("p"); self.B = self.p.bit_length()
            self.fast = PrimePari(self.p, self.a, self.b)
            self.ref = PrimeEC(self.p, self.a, self.b)
        else:
            self.m = int(c["m"]); self.B = self.m
            self.f = sum(1 << e for e in c["poly_exponents"])
            self.fast = BinaryPari(self.m, self.f, self.a, self.b)
            self.ref = BinaryEC(self.m, self.f, self.a, self.b)
            top = c.get("nb_rows_nb_to_pb_top_row")
            if top is not None:
                self.conv = BasisConversion.from_top_row(self.m, self.f, int(top, 16) if isinstance(top, str) else top)
                self.reps = ["pb", "nb"]
                if c.get("pb_nonstandard"):
                    self.reps = ["nb", "pb"]          # ONB curves: the printed representation first
        self.nonstandard_pb = bool(c.get("pb_nonstandard"))
        self._H = None

    def coords(self, P, rep: str):
        if rep in ("fp", "pb"):
            return P
        return (self.conv.pb_to_nb(P[0]), self.conv.pb_to_nb(P[1]))

    # cofactor subgroup with element orders
    def cofactor_group(self) -> list[tuple]:
        """[(T, ord(T))] for every T in H (|H| = h), T = None for O."""
        if self._H is not None:
            return self._H
        if self.h == 1:
            self._H = [(None, 1)]
            return self._H
        rng = random.Random(1)
        elems = {None: 1}
        N = self.h * self.n
        fa = pari(f"matconcat([factor({self.h}); [{self.n}, 1]])")
        hint = pari([N, fa])
        E = self.fast
        tries = 0
        while len(elems) < self.h:
            tries += 1
            if tries > 200:
                raise RuntimeError(f"{self.name}: cofactor group not filled ({len(elems)}/{self.h})")
            P = E.random_point(rng)
            T = E.mul(self.n, P)
            if T is None or T in elems:
                continue
            # closure of the current subgroup under addition of T (one addition per new element)
            new = {}
            frontier = list(elems)
            while frontier:
                nxt = []
                for S in frontier:
                    R = T if S is None else E.add(S, T)
                    if R not in elems and R not in new:
                        new[R] = None; nxt.append(R)
                frontier = nxt
            for R in new:
                elems[R] = int(pari.ellorder(E.E, E._to(R), hint))
        self._H = list(elems.items())
        return self._H

    def preimages(self, G, k: int) -> list[tuple]:
        """All R with [k]R = G: (R, T) pairs."""
        R0 = self.fast.mul(pow(k, -1, self.n), G)
        out = []
        for T, o in self.cofactor_group():
            if k % o == 0:
                out.append((R0 if T is None else self.fast.add(R0, T), T))
        return out

    def check_k(self, k: int, R, G) -> bool:
        """Independent pure-Python check that k*R == G (double-and-add in x962/ec.py)."""
        return self.ref.mul(k, R) == G

    # last-digit-rule fields
    def is_valid_x(self, x: int) -> bool:
        if self.kind == "prime":
            return 0 <= x < self.p and self.fast.is_valid_x(x)
        return 0 <= x < (1 << self.m) and self.fast.is_valid_x(x)

    def gap_down(self, x: int) -> int:
        g = 0
        y = x - 1
        while y >= 0 and g < GAP_CAP and not self.is_valid_x(y):
            g += 1; y -= 1
        return g

    def bump_fields(self, x: int) -> dict:
        d = {"gap_down": self.gap_down(x)}
        for dd in (1, 2, 3):
            S = x & ~((1 << (4 * dd)) - 1)
            bump = x - S
            first = all(not self.is_valid_x(y) for y in range(S, x))
            d[f"bump_{dd}"] = bump
            d[f"first_valid_from_S_{dd}"] = first
        return d

    def ysign(self, R) -> dict:
        x, y = R
        if self.kind == "prime":
            p = self.p
            d = {"y_even": y % 2 == 0, "y_smaller": y < p - y}
            if p % 4 == 3:
                rhs = (pow(x, 3, p) + self.a * x + self.b) % p
                d["y_canonical_root"] = (y == pow(rhs, (p + 1) // 4, p))
            return d
        from x962.gf2m import pb_inv, pb_mul
        z = pb_mul(y, pb_inv(x, self.f, self.m), self.f, self.m) if x else None
        return {"z_low_bit": (z & 1) if z is not None else None}


def load_curves(names=None) -> dict[str, Curve]:
    d = json.load(open(os.path.join(HERE, "params_p3.json")))
    out = {}
    for name, c in d["curves"].items():
        if names and name not in names:
            continue
        out[name] = Curve(name, c)
    return out


# ----------------------------------------------------------------------------- census of one point
def census_point(cv: Curve, G, K=None, want_detail=False) -> list[dict]:
    K = K or sorted(set(range(1, K_MAX + 1)) | {cv.h})
    rows = []
    for k in K:
        pre = cv.preimages(G, k)
        for idx, (R, T) in enumerate(pre):
            # independent check (all for k <= 64; a sample for the big cofactors)
            if k <= K_MAX or idx < 8:
                if not cv.check_k(k, R, G):
                    raise RuntimeError(f"{cv.name}: k={k} preimage failed the pure-Python check")
            for rep in cv.reps:
                x, y = cv.coords(R, rep)
                for coord, v in (("x", x), ("y", y)):
                    sc = score(v, cv.B, want_detail)
                    rows.append({"curve": cv.name, "k": k, "translate": idx, "rep": rep, "coord": coord, "value": format(v, "x"),
                                 "structure_bits": sc["structure_bits"], "feature": sc["feature"], "features": sc["features"],
                                 "bitlen": sc["bitlen"], "hw": sc["hw"], **({"detail": sc["detail"]} if want_detail else {}),
                                 "_R": R})
    return rows


def enrich_structured(cv: Curve, row: dict):
    """gap/bump/y-sign fields for a structured x (in the native PB/Fp representation only)."""
    R = row["_R"]
    if row["rep"] in ("fp", "pb") and row["coord"] == "x" and not cv.nonstandard_pb:
        row["bump"] = cv.bump_fields(R[0])
    row["ysign"] = cv.ysign(R)
    row["R_x"], row["R_y"] = format(R[0], "x"), format(R[1], "x")


# ----------------------------------------------------------------------------- the run
def run(args):
    sha = prereg_check()
    names = args.curves.split(",") if args.curves else None
    curves = load_curves(names)
    t0 = time.time()
    out = {"preregistration_sha256": sha, "date": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "threshold": THRESHOLD,
           "k_max": K_MAX, "features": FEATURES, "curves": {}, "structured": [], "ranked": []}
    n_values = 0
    distinct = set()
    for name, cv in sorted(curves.items()):
        t1 = time.time()
        H = cv.cofactor_group()
        rows = census_point(cv, cv.G)
        n_values += len(rows)
        key = tuple(sorted([name] + cv.same_as))
        distinct.add(key)
        rows.sort(key=lambda r: -r["structure_bits"])
        structured = [r for r in rows if r["structure_bits"] >= THRESHOLD]
        for r in structured:
            enrich_structured(cv, r)
        keep = [r for r in rows if r["structure_bits"] >= KEEP_BITS]
        top = rows[:5]
        for r in keep + top:
            r.pop("_R", None)
        seen = set()
        listed = []
        for r in keep + top:
            kk = (r["k"], r["translate"], r["rep"], r["coord"])
            if kk not in seen:
                seen.add(kk); listed.append(r)
        xg, yg = cv.G
        info = {"kind": cv.kind, "bits": cv.B, "h": cv.h, "n_bits": cv.n.bit_length(), "same_as": cv.same_as,
                "cofactor_group_orders": sorted(o for _, o in H), "reps": cv.reps, "nonstandard_pb": cv.nonstandard_pb,
                "values_scored": len(rows), "structured_count": len(structured),
                "G": {"x": format(xg, "x"), "y": format(yg, "x")},
                "x_G_bits": xg.bit_length(), "best": {"k": rows[0]["k"], "coord": rows[0]["coord"], "rep": rows[0]["rep"], "structure_bits": rows[0]["structure_bits"], "feature": rows[0]["feature"]},
                "rows": listed, "wall_time_s": round(time.time() - t1, 1)}
        out["curves"][name] = info
        for r in structured:
            out["structured"].append(dict(r))
        print(f"{name:12s} values={len(rows):6d} structured={len(structured):2d} best k={rows[0]['k']:5d} {rows[0]['coord']}/{rows[0]['rep']} {rows[0]['structure_bits']:6.1f} ({rows[0]['feature']}) {time.time() - t1:5.1f}s", flush=True)
    out["structured"].sort(key=lambda r: -r["structure_bits"])
    out["ranked"] = [{k: r[k] for k in ("curve", "k", "translate", "rep", "coord", "structure_bits", "feature", "bitlen", "value")} for r in out["structured"]]
    out["rows_kept"] = f"structure_bits >= {KEEP_BITS} plus the top 5 per curve"
    out["n_values_scored"] = n_values
    out["n_distinct_curves"] = len(distinct)
    out["search_bits_census"] = round(math.log2(n_values) + math.log2(len(FEATURES)), 2)
    out["search_bits_basis"] = f"log2({n_values} coordinate values scored) + log2({len(FEATURES)} features)"
    out["wall_time_s"] = round(time.time() - t0, 1)
    json.dump(out, open(args.out, "w"), indent=1)
    print(f"-> {args.out}: {len(out['structured'])} structured values over {len(curves)} curves ({len(distinct)} distinct), search_bits {out['search_bits_census']}, {out['wall_time_s']} s")


# ----------------------------------------------------------------------------- controls
def plant_x(cv: Curve, rng: random.Random, mode: str, ix) -> tuple[int, int]:
    """A structured x on the curve: the stored value bumped upward to the first valid x."""
    if mode == "short":
        base = rng.getrandbits(rng.randrange(48, 97))
    elif mode == "ascii":
        L = rng.randrange(8, 17)
        base = int.from_bytes(bytes(rng.randrange(0x20, 0x7F) for _ in range(L)), "big")
    else:
        L = rng.randrange(16, 33)
        s = ix["pi_hex"]
        o = rng.randrange(len(s) - L)
        base = int(s[o:o + L], 16)
    x = base
    if cv.kind == "binary":
        x &= (1 << cv.m) - 1
    while not cv.is_valid_x(x):
        x += 1
    return base, x


def controls(args):
    sha = prereg_check()
    from constdigits import digits
    ix = digits()
    rng = random.Random(20261226)
    curves = load_curves(args.curves.split(",") if args.curves else None)
    names = sorted(curves)
    # null: 20 random points per curve
    null_vals, null_max, null_hits = 0, 0.0, 0
    null_hist = {}
    for name in names:
        cv = curves[name]
        for _ in range(args.null_per_curve):
            P = cv.fast.random_point(rng)
            for rep in cv.reps:
                x, y = cv.coords(P, rep)
                for v in (x, y):
                    sc = score(v, cv.B)
                    null_vals += 1
                    null_max = max(null_max, sc["structure_bits"])
                    b = int(sc["structure_bits"] // 4) * 4
                    null_hist[b] = null_hist.get(b, 0) + 1
                    if sc["structure_bits"] >= THRESHOLD:
                        null_hits += 1
    print(f"null: {null_vals} values, max structure_bits {null_max}, hits at {THRESHOLD}: {null_hits}; histogram {dict(sorted(null_hist.items()))}")
    # planted
    planted = []
    found = 0
    for i in range(args.planted):
        cv = curves[rng.choice(names)]
        K = sorted(set(range(1, K_MAX + 1)) | {cv.h})
        mode = rng.choice(["short", "ascii", "pi"])
        base, x = plant_x(cv, rng, mode, ix)
        R = cv.fast.lift_x(x)
        if rng.randrange(2):
            R = cv.fast.neg(R)
        H = cv.cofactor_group()
        # R = R_n + T0 with T0 in H; k*R has prime order n only if ord(T0) | k, so k is drawn from those k
        # (a structured x can only be a preimage of a prime-order base point under such a k)
        T0 = cv.fast.mul(cv.n, R)
        o = next(oo for oo in sorted({oo for _, oo in H}) if cv.fast.mul(oo, T0) is None)
        k = rng.choice([kk for kk in K if kk % o == 0])
        Ts = [T for T, oo in H if k % oo == 0]
        T = rng.choice(Ts)
        Gp = cv.fast.mul(k, R if T is None else cv.fast.add(R, T))
        rows = census_point(cv, Gp, K)
        rows.sort(key=lambda r: -r["structure_bits"])
        hit = [r for r in rows if r["k"] == k and r["coord"] == "x" and r["rep"] in ("fp", "pb") and int(r["value"], 16) == x]
        ok = bool(hit) and hit[0]["structure_bits"] >= THRESHOLD and rows[0]["curve"] == cv.name and int(rows[0]["value"], 16) == x
        found += ok
        planted.append({"curve": cv.name, "k": k, "mode": mode, "base_bits": base.bit_length(), "bump": x - base, "torsion": T is not None,
                        "structure_bits": hit[0]["structure_bits"] if hit else None, "rank1": ok, "top": {kk: rows[0][kk] for kk in ("k", "coord", "rep", "structure_bits", "feature")}})
        print(f"planted {i:3d} {cv.name:12s} k={k:5d} {mode:5s} bits={base.bit_length():3d} bump={x - base:3d} -> {'ok' if ok else 'MISS'} ({hit[0]['structure_bits'] if hit else None})", flush=True)
    out = {"preregistration_sha256": sha, "threshold": THRESHOLD, "null": {"trials": null_vals, "hits": null_hits, "max_structure_bits": null_max, "histogram": null_hist, "per_curve_points": args.null_per_curve},
           "planted": {"trials": args.planted, "recovered": found, "rows": planted}}
    json.dump(out, open(args.out, "w"), indent=1)
    print(f"-> {args.out}: planted {found}/{args.planted}, null {null_hits}/{null_vals}")


def show(args):
    d = json.load(open(args.file))
    print(f"{'curve':12s} {'k':>5s} {'t':>3s} rep c {'bits':>6s} feature   bitlen value")
    for r in d["ranked"]:
        print(f"{r['curve']:12s} {r['k']:5d} {r['translate']:3d} {r['rep']:3s} {r['coord']} {r['structure_bits']:6.1f} {r['feature']:9s} {r['bitlen']:4d} {r['value']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("run"); a.add_argument("--curves"); a.add_argument("--out", default=os.path.join(HERE, "census.json"))
    a = sub.add_parser("controls"); a.add_argument("--curves"); a.add_argument("--out", default=os.path.join(HERE, "census_controls.json"))
    a.add_argument("--null-per-curve", type=int, default=20); a.add_argument("--planted", type=int, default=100)
    a = sub.add_parser("show"); a.add_argument("file", nargs="?", default=os.path.join(HERE, "census.json"))
    args = ap.parse_args()
    {"run": run, "controls": controls, "show": show}[args.cmd](args)
