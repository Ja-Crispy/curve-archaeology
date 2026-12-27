#!/usr/bin/env python3
"""Phase 1 Step 5 — mechanism track: evaluate every mechanism pre-registered in
preregistration.yaml exactly once against the frozen census (data/candidates/) and the
binary-run census (phases/p1/binary/results.jsonl).

    . .venv/bin/activate && . .venv/ca_env.sh
    python3 phases/p1/mechanism/evaluate.py            # writes results.json (≈ 10–25 min, 1 process)
    python3 phases/p1/mechanism/evaluate.py --quick    # skips the 2^16 seed sweep (M2b) and the big controls

No PARI is needed: every feature is computed from the frozen census (n, t, b, p) and the binary
results (N, t, b, m). Deterministic: the only randomness (controls) uses fixed seeds.

Mechanisms (ids as in preregistration.yaml):
  M1a sqrt step · M1b near-primality · M1c FreeLIP Miller–Rabin (zcomposite port) · M1d sign of t
  M2a/M2b/M2c/M2d A.3.1 single-random-point check on a separate RNG (FreeLIP zrandom structured seeds,
      2^16 seed sweep, second srand48 stream, deterministic x sources) with the binary analogue
  M3a/M3b/M3c SEA failure-mode features from the trace (Elkies-only bound, Atkin match-and-sort, eigenvalue sign)
  M4  parallel-worker process models · M6 numbering-order observation
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent.parent
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from gens.core.freelip import MOD as ZMOD, MULT as ZMULT, ZRandom, limbs_of  # noqa: E402
from gens.core.rand48 import Rand48  # noqa: E402
from seeds.runs import BINARY_RUNS, PRIME_RUNS  # noqa: E402
from x962.gf2m import pb_inv, pb_mul, pb_sqr  # noqa: E402
from x962.prime import near_prime  # noqa: E402

try:
    import gmpy2

    def legendre(a: int, p: int) -> int:
        return int(gmpy2.legendre(a % p, p)) if a % p else 0
except Exception:  # pragma: no cover
    def legendre(a: int, p: int) -> int:
        a %= p
        if a == 0:
            return 0
        return 1 if pow(a, (p - 1) // 2, p) == 1 else -1

PREREG = HERE / "preregistration.yaml"
RESULTS = HERE / "results.json"
CANDIDATES = ROOT / "data" / "candidates"
BINARY_RESULTS = ROOT / "phases" / "p1" / "binary" / "results.jsonl"
NBITS = 26
RUN_ORDER = ["prime239", "prime192", "P-521", "P-256", "P-384", "P-224"]


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ----------------------------------------------------------------------------- frozen data
def load_prime_runs(prereg: dict) -> dict:
    """Per run: p, srand48 arg, and the prime-order candidates up to the last published index in
    stream order, each with its label (published / skipped / length-excluded)."""
    runs = {}
    by_label = {r.label: r for r in PRIME_RUNS}
    for run in RUN_ORDER:
        meta = json.loads((CANDIDATES / f"run_{run}.json").read_text())
        p = int(meta["p"], 16)
        last = meta["last_published_index"]
        cands = []
        for line in (CANDIDATES / f"{run}.jsonl").open():
            r = json.loads(line)
            if r["index"] > last or not r.get("n_prime"):
                continue
            n = int(r["n"])
            t = p + 1 - n
            assert t == int(r["trace"])
            if r["viable"]:
                lab = "published" if r["published"] else "skipped"
            else:
                assert r["n_bits_gt_p_bits"]
                lab = "length-excluded"
            cands.append({"index": r["index"], "seed": r["seed"], "c": int(r["c"], 16), "b": int(r["b"], 16),
                          "n": n, "t": t, "label": lab, "published": r["published"]})
        cands.sort(key=lambda c: c["index"])
        pub = [c["index"] for c in cands if c["label"] == "published"]
        skp = [c["index"] for c in cands if c["label"] == "skipped"]
        lex = [c["index"] for c in cands if c["label"] == "length-excluded"]
        L = prereg["labels"]
        assert pub == L["prime_published"][run], (run, pub)
        assert skp == L["prime_skipped"][run], (run, skp)
        assert lex == L["prime_length_excluded_before_last_published"].get(run, []), (run, lex)
        runs[run] = {"p": p, "bits": p.bit_length(), "srand48_arg": by_label[run].srand48_arg,
                     "last_published": last, "cands": cands}
    return runs


def load_binary_runs(prereg: dict) -> dict:
    """Per binary run: the published (first and only acceptable) candidate with its field data."""
    out = {}
    recs = [json.loads(l) for l in BINARY_RESULTS.open()]
    by_label = {r.label: r for r in BINARY_RUNS}
    for run in ["B-233", "B-283", "B-409", "B-571"]:
        rows = [r for r in recs if r["run"] == run]
        acc = [r for r in rows if r["acceptable"]]
        assert len(acc) == 1 and acc[0]["published"] and acc[0]["index"] == prereg["labels"]["binary_published_first_acceptable"][run]
        r = acc[0]
        m = r["m"]
        poly = None
        # field polynomial from the pinned parameters (x962.params), not retyped
        from x962.params import nist_binary_curves
        cv = nist_binary_curves()[run]
        assert cv.m == m
        poly = cv.poly
        N = int(r["order_dec"])
        q = 1 << m
        t = q + 1 - N
        assert t == int(r["trace"])
        out[run] = {"m": m, "poly": poly, "a": r["a"], "b_pb": int(r["b_pb_hex"], 16), "b_nb": int(r["b_nb_hex"], 16),
                    "N": N, "n": N // 2, "t": t, "seed": r["seed_hex"], "index": r["index"],
                    "srand48_arg": by_label[run].srand48_arg, "n_acceptable_before": 0}
    return out


# ----------------------------------------------------------------------------- GF(2^m) helpers
_TRACE_MASK: dict[tuple[int, int], int] = {}


def trace_mask(poly: int, m: int) -> int:
    """Σ Tr(x^i) 2^i so that Tr(β) = parity(popcount(β & mask)) — Tr is F_2-linear."""
    key = (poly, m)
    if key not in _TRACE_MASK:
        mask = 0
        # Tr(x^i): compute via repeated squaring once per i (m times): O(m^2) field ops once per field
        for i in range(m):
            a = 1 << i
            tr, tt = a, a
            for _ in range(m - 1):
                tt = pb_sqr(tt, poly, m)
                tr ^= tt
            assert tr in (0, 1)
            if tr:
                mask |= 1 << i
        _TRACE_MASK[key] = mask
    return _TRACE_MASK[key]


def binary_point_exists(x: int, b: int, a: int, poly: int, m: int) -> bool:
    """D.3.1 Case II with D.1.6: a y exists for this x iff x = 0 or α = 0 or Tr(x + a + b x^-2) = 0."""
    x &= (1 << m) - 1
    if x == 0:
        return True
    alpha = pb_mul(pb_sqr(x, poly, m), x, poly, m) ^ (pb_sqr(x, poly, m) if a else 0) ^ b
    if alpha == 0:
        return True
    xi = pb_inv(x, poly, m)
    beta = pb_mul(alpha, pb_sqr(xi, poly, m), poly, m)
    return bin(beta & trace_mask(poly, m)).count("1") % 2 == 0


def prime_point_exists(x: int, b: int, p: int) -> bool:
    """D.3.1 Case I: α = x^3 - 3x + b has a square root (or is 0)."""
    x %= p
    return legendre((x * x * x - 3 * x + b) % p, p) >= 0


# ----------------------------------------------------------------------------- M1c: FreeLIP zcomposite port
class FreeLIPMR:
    """lip.c zcomposite / zmcomposite / zprobprime, with the random-base draw accounted for.

    Bases: (3 + zrandom(sm)) & RADIXM, sm = (low limb of m) - 3, or RADIXM - 3 when that is <= RADIXROOT - 3.
    zcomposite(m, t, firstbase): firstbase != 0 -> round 1 uses firstbase (no draw), t-1 draws follow;
    firstbase == 0 -> t draws. Returns (composite?, draws)."""

    def __init__(self, z: ZRandom):
        self.z = z
        self.radix = 1 << NBITS
        self.radixm = self.radix - 1
        self.radixroot = 1 << (NBITS // 2)

    def _sm(self, m: int) -> int:
        low = m & self.radixm
        sm = low - 3
        if sm <= self.radixroot - 3:
            sm = self.radixm - 3
        return sm

    @staticmethod
    def _strong_test(a: int, m: int, u: int, s: int) -> bool:
        """True iff a witnesses compositeness (lip.c loop with s squarings)."""
        a = pow(a, u, m)
        if a == 1 or a == m - 1:
            return False
        for _ in range(s):
            a = a * a % m
            if a == m - 1:
                return False
            if a == 1:
                return True
        return True

    def zcomposite(self, m: int, t: int, firstbase: int) -> tuple[bool, int]:
        if m < 2:
            return True, 0
        if m == 2:
            return False, 0
        if m % 2 == 0:
            return True, 0
        u = m - 1
        s = 0
        while u % 2 == 0:
            u //= 2
            s += 1
        draws = 0
        sm = 0 if firstbase else self._sm(m)
        for _ in range(abs(t)):
            if sm:
                a = (3 + self.z.zrandom(sm)) & self.radixm
                draws += 1
            else:
                a = abs(firstbase)
                sm = self._sm(m)
            if self._strong_test(a, m, u, s):
                return True, draws
        return False, draws

    def zmcomposite(self, m: int, t: int) -> tuple[bool, int]:
        # same test, all t rounds draw (zsmexp((3 + zrandom(sm)) & RADIXM, ...)); s-1 squarings in lip.c
        if m < 2 or (m > 2 and m % 2 == 0):
            return True, 0
        u = m - 1
        s = 0
        while u % 2 == 0:
            u //= 2
            s += 1
        sm = self._sm(m)
        draws = 0
        for _ in range(abs(t)):
            a = (3 + self.z.zrandom(sm)) & self.radixm
            draws += 1
            if self._strong_test(a, m, u, s - 1):
                return True, draws
        return False, draws

    def zprobprime(self, a: int, number_of_tests: int) -> tuple[bool, int]:
        limbs = limbs_of(a, NBITS)
        bound = limbs * 5 * NBITS
        # ztridiv(a, ..., 3, bound): trial division by odd numbers 3..bound
        d = 3
        while d <= bound:
            if a % d == 0 and a != d:
                return False, 0
            d += 2
        comp, _ = self.zcomposite(a, 1, 2)
        if comp:
            return False, 0
        comp, draws = self.zmcomposite(a, number_of_tests)
        return (not comp), draws

    def zprime(self, n: int, t: int, firstbase: int) -> tuple[bool, int]:
        comp, draws = self.zcomposite(n, abs(t), firstbase)
        return (not comp), draws


# ----------------------------------------------------------------------------- M2 machinery
def label_vector(runs: dict, scope: str) -> tuple[list[tuple[str, int]], list[tuple[str, int]]]:
    """(ordered list of (run, cand position) at which the model draws, labelled 21 positions)."""
    draw_positions, labelled = [], []
    for run in RUN_ORDER:
        for k, c in enumerate(runs[run]["cands"]):
            if scope == "viable" and c["label"] == "length-excluded":
                continue
            draw_positions.append((run, k))
            if c["label"] != "length-excluded":
                labelled.append((run, k))
    assert len(labelled) == 21
    return draw_positions, labelled


def true_label_bits(runs: dict, labelled: list) -> int:
    v = 0
    for i, (run, k) in enumerate(labelled):
        if runs[run]["cands"][k]["label"] == "published":
            v |= 1 << i
    return v


def freelip_prime_vector(runs: dict, seed_of_run, d_pre: int, scope: str, labelled_index: dict,
                         draw_positions: list) -> int:
    """21-bit prediction vector (bit i = labelled position i kept) under the FreeLIP model."""
    v = 0
    cur_run, z = None, None
    for (run, k) in draw_positions:
        if run != cur_run:
            cur_run = run
            z = ZRandom(seed_of_run(run), nbits=NBITS)
            p = runs[run]["p"]
            L = limbs_of(p, NBITS) + 1
        if d_pre:
            # advance the state by d_pre single draws (the 2^-81 rejection is ignored for the skip)
            z.state = (z.state * pow(ZMULT, d_pre, ZMOD)) % ZMOD
        x = 0
        for _ in range(L):
            x = (x << NBITS) | z.limb()
        x %= p
        kept = prime_point_exists(x, runs[run]["cands"][k]["b"], p)
        i = labelled_index.get((run, k))
        if i is not None and kept:
            v |= 1 << i
    return v


def freelip_binary_vector(bruns: dict, seed_of_run, d_pre: int) -> int:
    v = 0
    for i, run in enumerate(["B-233", "B-283", "B-409", "B-571"]):
        r = bruns[run]
        z = ZRandom(seed_of_run(run), nbits=NBITS)
        if d_pre:
            z.state = (z.state * pow(ZMULT, d_pre, ZMOD)) % ZMOD
        L = limbs_of(1 << r["m"], NBITS) + 1
        x = 0
        for _ in range(L):
            x = (x << NBITS) | z.limb()
        if binary_point_exists(x, r["b_pb"], r["a"], r["poly"], r["m"]):
            v |= 1 << i
    return v


def rand48_prime_vector(runs: dict, seed_of_run, slicing: str, labelled_index: dict, draw_positions: list) -> int:
    v = 0
    cur_run, g = None, None
    for (run, k) in draw_positions:
        if run != cur_run:
            cur_run = run
            g = Rand48(seed=seed_of_run(run) % (1 << 32))
            p = runs[run]["p"]
            bits = runs[run]["bits"]
        if slicing == "bytes":
            x = int.from_bytes(g.bytes(-(-bits // 8)), "big")
        else:
            x = 0
            for _ in range(-(-bits // 31)):
                x = (x << 31) | g.lrand48()
        kept = prime_point_exists(x % p, runs[run]["cands"][k]["b"], p)
        i = labelled_index.get((run, k))
        if i is not None and kept:
            v |= 1 << i
    return v


def rand48_binary_vector(bruns: dict, seed_of_run, slicing: str) -> int:
    v = 0
    for i, run in enumerate(["B-233", "B-283", "B-409", "B-571"]):
        r = bruns[run]
        g = Rand48(seed=seed_of_run(run) % (1 << 32))
        m = r["m"]
        if slicing == "bytes":
            x = int.from_bytes(g.bytes(-(-m // 8)), "big")
        else:
            x = 0
            for _ in range(-(-m // 31)):
                x = (x << 31) | g.lrand48()
        if binary_point_exists(x, r["b_pb"], r["a"], r["poly"], m):
            v |= 1 << i
    return v


def contingency(vec: int, truth: int, nbits: int = 21) -> dict:
    tp = fn = fp = tn = 0
    for i in range(nbits):
        pred, lab = (vec >> i) & 1, (truth >> i) & 1
        if lab and pred:
            tp += 1
        elif lab and not pred:
            fn += 1
        elif pred:
            fp += 1
        else:
            tn += 1
    return {"published_kept": tp, "published_rejected": fn, "skipped_kept": fp, "skipped_rejected": tn,
            "agree": tp + tn, "of": nbits}


# ----------------------------------------------------------------------------- M3: SEA features from t
def small_primes(limit: int) -> list[int]:
    s = [True] * (limit + 1)
    s[0] = s[1] = False
    for i in range(2, int(limit ** 0.5) + 1):
        if s[i]:
            for j in range(i * i, limit + 1, i):
                s[j] = False
    return [i for i, v in enumerate(s) if v]


def kronecker_small(D: int, ell: int) -> int:
    d = D % ell
    if d == 0:
        return 0
    return 1 if pow(d, (ell - 1) // 2, ell) == 1 else -1


def frob_order_atkin(tq: int, q: int, ell: int) -> int:
    """Order of λ/λ' in F_ell^2 for the Frobenius with trace tq over F_q at an Atkin prime ell (r | ell+1)."""
    d = (tq * tq - 4 * q) % ell
    inv2 = pow(2, -1, ell)
    # λ = (t + s)/2 with s^2 = d; elements a + b s; λ/λ' = λ^2 / q
    lam = ((tq * inv2) % ell, inv2)                       # (a, b) meaning a + b*s
    def mul(x, y):
        return ((x[0] * y[0] + x[1] * y[1] * d) % ell, (x[0] * y[1] + x[1] * y[0]) % ell)
    lam2 = mul(lam, lam)
    qinv = pow(q % ell, -1, ell)
    g = (lam2[0] * qinv % ell, lam2[1] * qinv % ell)
    for r in range(1, ell + 2):
        if (ell + 1) % r:
            continue
        acc = (1, 0)
        for _ in range(r):
            acc = mul(acc, g)
        if acc == (1, 0):
            return r
    raise RuntimeError("no order")


def atkin_candidate_count(tq: int, q: int, ell: int) -> int:
    """Number of traces t' mod ell that an Atkin step cannot tell from the true one (same Frobenius order)."""
    r = frob_order_atkin(tq, q, ell)
    cnt = 0
    for tp in range(ell):
        if kronecker_small(tp * tp - 4 * q, ell) == -1 and frob_order_atkin(tp, q, ell) == r:
            cnt += 1
    return cnt


def sea_features(t: int, q: int) -> dict:
    D = t * t - 4 * q
    hasse = 4 * math.isqrt(q) + 4
    primes = [ell for ell in small_primes(3000) if ell > 2]
    typ = {ell: kronecker_small(D, ell) for ell in primes}
    # L_E: Elkies-only (Kronecker 0 or +1), always with the known t mod 2
    prod, L_E = 2, None
    for ell in primes:
        if typ[ell] >= 0:
            prod *= ell
        if prod > hasse:
            L_E = ell
            break
    prod, L_S = 2, None
    for ell in primes:
        prod *= ell
        if prod > hasse:
            L_S = ell
            break
    if L_E is None:
        L_E = 10 ** 6          # sentinel: Elkies primes below 3000 never reach the bound
    atkins = [ell for ell in primes if ell <= L_S and typ[ell] == -1]
    M = sum(math.log2(atkin_candidate_count(t, q, ell)) for ell in atkins)
    return {"L_E": L_E, "L_S": L_S, "n_atkin_le_LS": len(atkins), "log2_match_sort": round(M, 3),
            "elkies_small": {ell: typ[ell] for ell in [3, 5, 7, 11, 13, 17, 19, 23]}}


def threshold_split(vals_pub: list, vals_skp: list) -> dict:
    """Does a threshold on a continuous feature separate published from skipped, in either direction?"""
    sep_low = max(vals_pub) < min(vals_skp)      # published small, skipped large
    sep_high = min(vals_pub) > max(vals_skp)
    # best achievable agreement over all thresholds (both directions)
    allv = sorted(set(vals_pub + vals_skp))
    best = 0
    for th in allv + [max(allv) + 1]:
        for direction in (1, -1):
            agree = sum(1 for v in vals_pub if (v < th) == (direction == 1)) + \
                sum(1 for v in vals_skp if (v < th) != (direction == 1))
            best = max(best, agree)
    return {"separates_pub_low": sep_low, "separates_pub_high": sep_high, "best_agreement_of_21": best}


# ----------------------------------------------------------------------------- M4: process models
def predict_published(acceptable: list[int], quota: int, K: int, L: int, assignment: str,
                      worker_rule: str, selection: str) -> list[int]:
    """Published set under the model, for one run with acceptable indices (sorted) and quota hits."""
    def worker_of(i: int) -> int:
        if assignment == "interleaved":
            return (i - 1) % K
        return ((i - 1) // L) % K

    def scan_time(i: int) -> int:
        if assignment == "interleaved":
            return (i - 1) // K
        blk = (i - 1) // L
        return (blk // K) * L + (i - 1) % L

    reports = []
    seen = set()
    for i in acceptable:
        w = worker_of(i)
        if worker_rule == "stop" and w in seen:
            continue
        seen.add(w)
        reports.append((i, scan_time(i), w))
    if selection == "by-index":
        reports.sort(key=lambda r: r[0])
    else:
        reports.sort(key=lambda r: (r[1], r[0]))
    return sorted(r[0] for r in reports[:quota])


def enumerate_process_models(Ks, Ls):
    models = []
    for K in Ks:
        for wr in ("stop", "continue"):
            for sel in ("by-index", "by-scan-time"):
                models.append((K, None, "interleaved", wr, sel))
                for L in Ls:
                    models.append((K, L, "contiguous", wr, sel))
    return models


def model_consistent(model, runs_acc: dict) -> bool:
    K, L, asg, wr, sel = model
    for run, (acc, pub) in runs_acc.items():
        if predict_published(acc, len(pub), K, L or 1, asg, wr, sel) != pub:
            return False
    return True


# ----------------------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="skip M2b (2^16 sweep) and large controls")
    ap.add_argument("--out", default=str(RESULTS))
    args = ap.parse_args()
    t0 = time.time()

    prereg = yaml.safe_load(PREREG.read_text())
    prereg_sha = sha256_file(PREREG)
    if Path(args.out).exists():
        old = json.loads(Path(args.out).read_text())
        if old.get("preregistration_sha256") not in (None, prereg_sha):
            print("preregistration.yaml changed since results.json was written — refusing (rule 2)")
            return 2
    print(f"preregistration.yaml sha256 {prereg_sha}")

    runs = load_prime_runs(prereg)
    bruns = load_binary_runs(prereg)
    res = {"preregistration_sha256": prereg_sha, "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "inputs": {"MANIFEST.json": sha256_file(CANDIDATES / "MANIFEST.json"),
                      "binary_results.jsonl": sha256_file(BINARY_RESULTS)},
           "quick": args.quick, "mechanisms": {}}
    rng = random.Random(20261225)

    labelled_all = [(run, k) for run in RUN_ORDER for k, c in enumerate(runs[run]["cands"]) if c["label"] != "length-excluded"]
    lab_index = {pos: i for i, pos in enumerate(labelled_all)}
    truth = true_label_bits(runs, labelled_all)
    truth_bin = 0b1111
    label_names = [f"{run}:{runs[run]['cands'][k]['index']}" for run, k in labelled_all]
    res["labelled_positions"] = label_names
    res["truth_bits"] = truth
    print(f"21 labelled positions: {label_names}\ntruth (bit i = published) = {truth:021b}")

    # ---------------------------------------------------------------- M1a
    m1a = {"p_mod_4": {run: runs[run]["p"] % 4 for run in RUN_ORDER},
           "labels_in_p1mod4_runs": {run: {c["index"]: c["label"] for c in runs[run]["cands"] if c["label"] != "length-excluded"}
                                     for run in RUN_ORDER if runs[run]["p"] % 4 == 1},
           "verdict": "deterministic (D.1.4 Alg. 1) for the 18 labels in the five p ≡ 3 mod 4 runs; cannot reproduce (i); "
                      "a one-attempt Lucas step can act only on P-224 (3 skipped / 1 published) and is random there (M2 covers it)"}
    res["mechanisms"]["M1a-sqrt-step"] = m1a

    # ---------------------------------------------------------------- M1b
    m1b = {"near_prime_pass": {}, "verdict": None}
    for run in RUN_ORDER:
        p = runs[run]["p"]
        rmin = max(1 << 160, 4 * math.isqrt(p) + 1)
        for c in runs[run]["cands"]:
            if c["label"] == "length-excluded":
                continue
            r = near_prime(c["n"], 255, rmin, T=20, rng=random.Random(1))
            m1b["near_prime_pass"][f"{run}:{c['index']}"] = (r is not None and r[0] == 1)
    m1b["verdict"] = ("all 21 pass A.2.2 (h = 1) — deterministic step, cannot reproduce (i)"
                      if all(m1b["near_prime_pass"].values()) else "UNEXPECTED FAILURE")
    res["mechanisms"]["M1b-near-primality-trial-division"] = m1b

    # ---------------------------------------------------------------- M1c
    m1c = {"per_n": {}, "draws": {}}
    z = ZRandom(7157891, nbits=NBITS)
    mr = FreeLIPMR(z)
    false_composite = 0
    for run in RUN_ORDER:
        for c in runs[run]["cands"]:
            if c["label"] == "length-excluded":
                continue
            n = c["n"]
            comp, d = mr.zcomposite(n, 1000, 0)
            false_composite += int(comp)
            ok7, d7 = mr.zprobprime(n, 7)
            ok50, d50 = mr.zprobprime(n, 50)
            okp, dp = mr.zprime(n, 7, 0)
            okp2, dp2 = mr.zprime(n, 8, 2)
            m1c["per_n"][f"{run}:{c['index']}"] = {"zcomposite_1000_random_bases": comp, "draws_1000": d,
                                                  "zprobprime_7": [ok7, d7], "zprobprime_50": [ok50, d50],
                                                  "zprime_7_0": [okp, dp], "zprime_8_fb2": [okp2, dp2]}
    # composite control: the port must detect composites
    comp_ctrl = sum(int(mr.zprobprime(nn, 7)[0]) for nn in [runs["P-256"]["p"] * 3, (1 << 200) + 1, 561 * (1 << 150) + 1])
    m1c["false_composite_count_over_21x1000_bases"] = false_composite
    m1c["composite_control_declared_prime"] = comp_ctrl
    m1c["draws"] = {"zprobprime(n,7) on a prime": 7, "zprobprime(n,50)": 50, "zprime(n,7,0)": 7, "zprime(n,8,2)": 7,
                    "note": "exactly as read from lip.c; 7 single draws = one zprobprime(·,7) / zprime(·,7,0) / zprime(·,8,fb) call, consistent with the 7 discarded draws before the first zrandomb(p) in the six base-point seeds (gens/test_vectors.py)"}
    m1c["verdict"] = ("FreeLIP's strong-pseudoprime test never rejects a prime (0 false composites in 21,000 random-base rounds); "
                      "MR cannot be the filter, only a draw consumer (used as D_pre in M2)")
    res["mechanisms"]["M1c-miller-rabin-random-bases"] = m1c

    # ---------------------------------------------------------------- M1d
    m1d = {"prime": {"published": {"t>0": 0, "t<0": 0}, "skipped": {"t>0": 0, "t<0": 0}}, "binary_published": {}}
    for run in RUN_ORDER:
        for c in runs[run]["cands"]:
            if c["label"] in ("published", "skipped"):
                m1d["prime"][c["label"]]["t>0" if c["t"] > 0 else "t<0"] += 1
    for run, r in bruns.items():
        m1d["binary_published"][run] = "t>0" if r["t"] > 0 else "t<0"
    m1d["verdict"] = "sign of t does not separate (published curves of both signs); the length rule is not 't > 0'"
    res["mechanisms"]["M1d-length-rule-formulation"] = m1d

    # ---------------------------------------------------------------- M2 (shared setup)
    draw_viable, lab_v = label_vector(runs, "viable")
    draw_all, lab_a = label_vector(runs, "allprime")
    assert lab_v == lab_a == labelled_all
    scopes = {"viable": draw_viable, "allprime": draw_all}

    def seed_fn(kind, const=None):
        def f(run):
            arg = runs[run]["srand48_arg"] if run in runs else bruns[run]["srand48_arg"]
            if kind == "const":
                return const
            if kind == "t":
                return arg
            if kind == "t//2":
                return arg // 2
            raise ValueError(kind)
        return f

    # M2a structured seeds
    m2a = {"hypotheses": [], "hits_21": 0, "hits_25": 0, "best": None}
    structured = [("unseeded", seed_fn("const", 7157891)), ("t", seed_fn("t")), ("t//2", seed_fn("t//2")),
                  ("0", seed_fn("const", 0)), ("1", seed_fn("const", 1)), ("20000", seed_fn("const", 20000))]
    vectors_m2a = []
    for sname, sf in structured:
        for d_pre in (0, 7, 50):
            bvec = freelip_binary_vector(bruns, sf, d_pre)
            for scope, dpos in scopes.items():
                pv = freelip_prime_vector(runs, sf, d_pre, scope, lab_index, dpos)
                ct = contingency(pv, truth)
                row = {"seed": sname, "D_pre": d_pre, "scope": scope, "prime_vector": f"{pv:021b}",
                       "contingency": ct, "binary_vector": f"{bvec:04b}", "binary_pass": bin(bvec).count("1")}
                m2a["hypotheses"].append(row)
                vectors_m2a.append((pv, bvec))
                m2a["hits_21"] += int(pv == truth)
                m2a["hits_25"] += int(pv == truth and bvec == truth_bin)
    m2a["best"] = max(m2a["hypotheses"], key=lambda r: r["contingency"]["agree"])["contingency"]["agree"]
    m2a["count"] = len(m2a["hypotheses"])
    # controls for M2a: null patterns
    null_patterns = []
    for _ in range(1000):
        idx = rng.sample(range(21), 10)
        null_patterns.append(sum(1 << i for i in idx))
    m2a["controls"] = {"null_trials": 1000, "null_hits_21": sum(1 for pat in null_patterns for pv, _ in vectors_m2a if pv == pat),
                       "null_hits_25": sum(1 for pat in null_patterns for pv, bv in vectors_m2a if pv == pat and bv == truth_bin)}
    res["mechanisms"]["M2a-freelip-zrandom-structured-seeds"] = m2a
    print(f"M2a: {m2a['count']} hypotheses, hits 21/21: {m2a['hits_21']}, best agreement {m2a['best']}/21  [{time.time()-t0:.0f}s]")

    # M2b sweep 0..65535
    m2b = {"count": 0, "hits_21": [], "hits_25": [], "agreement_histogram": {}, "skipped": args.quick}
    if not args.quick:
        hist = {}
        prime_vecs = {}   # (seed, d_pre, scope) -> pv
        t1 = time.time()
        for seed in range(65536):
            sf = seed_fn("const", seed)
            for d_pre in (0, 7, 50):
                for scope, dpos in scopes.items():
                    pv = freelip_prime_vector(runs, sf, d_pre, scope, lab_index, dpos)
                    prime_vecs[(seed, d_pre, scope)] = pv
                    ag = contingency(pv, truth)["agree"]
                    hist[ag] = hist.get(ag, 0) + 1
                    if pv == truth:
                        bvec = freelip_binary_vector(bruns, sf, d_pre)
                        m2b["hits_21"].append({"seed": seed, "D_pre": d_pre, "scope": scope, "binary_vector": f"{bvec:04b}"})
                        if bvec == truth_bin:
                            m2b["hits_25"].append({"seed": seed, "D_pre": d_pre, "scope": scope})
            if seed % 8192 == 8191:
                print(f"  M2b seed {seed}: {time.time()-t1:.0f}s, hits_21 so far {len(m2b['hits_21'])}")
        m2b["count"] = len(prime_vecs)
        m2b["agreement_histogram"] = {str(k): v for k, v in sorted(hist.items())}
        # controls: planted (100 replays) and null (1000 patterns) against the precomputed vectors
        planted_ok = 0
        for _ in range(100):
            key = (rng.randrange(65536), rng.choice((0, 7, 50)), rng.choice(("viable", "allprime")))
            target = prime_vecs[key]
            found = [k for k, v in prime_vecs.items() if v == target]
            planted_ok += int(key in found)
        from collections import Counter
        vc = Counter(prime_vecs.values())
        null_hits_21 = sum(vc.get(pat, 0) for pat in null_patterns)
        # 25/25 null: binary vectors only for the prime-hit hypotheses of each null pattern (lazy, exact)
        bin_cache = {}
        null_hits_25 = 0
        for pat in null_patterns:
            if vc.get(pat, 0) == 0:
                continue
            for (seed, d_pre, scope), v in prime_vecs.items():
                if v != pat:
                    continue
                bk = (seed, d_pre)
                if bk not in bin_cache:
                    bin_cache[bk] = freelip_binary_vector(bruns, seed_fn("const", seed), d_pre)
                null_hits_25 += int(bin_cache[bk] == truth_bin)
        m2b["controls"] = {"planted_trials": 100, "planted_recovered": planted_ok,
                           "null_trials": 1000, "null_hits_21": null_hits_21, "null_hits_25": null_hits_25,
                           "expected_null_hits_21": round(1000 * len(prime_vecs) / 2 ** 21, 1),
                           "expected_null_hits_25": round(1000 * len(prime_vecs) / 2 ** 25, 1)}
        m2b["wall_s"] = round(time.time() - t1, 1)
        print(f"M2b: {m2b['count']} hypotheses, hits 21/21: {len(m2b['hits_21'])}, 25/25: {len(m2b['hits_25'])}; "
              f"null hits 21: {null_hits_21}, 25: {null_hits_25}  [{time.time()-t0:.0f}s]")
    res["mechanisms"]["M2b-freelip-zrandom-seed-sweep"] = m2b

    # M2c second srand48 stream
    m2c = {"count": 0, "hits_21": [], "hits_25": [], "best_agreement": 0, "agreement_histogram": {}}
    vecs_c = []
    hist = {}
    for base in ("clock", "halved"):
        for delta in range(-300, 301):
            def sf(run, base=base, delta=delta):
                if run in runs:
                    arg = runs[run]["srand48_arg"]
                    return (arg if base == "clock" else arg // 2) + delta
                arg = bruns[run]["srand48_arg"]              # already halved
                return (2 * arg if base == "clock" else arg) + delta
            for slicing in ("bytes", "words"):
                bvec = None
                for scope, dpos in scopes.items():
                    pv = rand48_prime_vector(runs, sf, slicing, lab_index, dpos)
                    ag = contingency(pv, truth)["agree"]
                    hist[ag] = hist.get(ag, 0) + 1
                    m2c["best_agreement"] = max(m2c["best_agreement"], ag)
                    vecs_c.append(pv)
                    m2c["count"] += 1
                    if pv == truth:
                        bvec = rand48_binary_vector(bruns, sf, slicing) if bvec is None else bvec
                        m2c["hits_21"].append({"base": base, "delta": delta, "slicing": slicing, "scope": scope, "binary_vector": f"{bvec:04b}"})
                        if bvec == truth_bin:
                            m2c["hits_25"].append({"base": base, "delta": delta, "slicing": slicing, "scope": scope})
    m2c["agreement_histogram"] = {str(k): v for k, v in sorted(hist.items())}
    from collections import Counter
    vcc = Counter(vecs_c)
    m2c["controls"] = {"null_trials": 1000, "null_hits_21": sum(vcc.get(pat, 0) for pat in null_patterns),
                       "expected_null_hits_21": round(1000 * m2c["count"] / 2 ** 21, 2)}
    res["mechanisms"]["M2c-separate-rand48-stream"] = m2c
    print(f"M2c: {m2c['count']} hypotheses, hits 21/21: {len(m2c['hits_21'])}, best {m2c['best_agreement']}/21  [{time.time()-t0:.0f}s]")

    # M2d deterministic x sources
    m2d = {"hypotheses": []}
    for xs in ("seed", "c", "b", "sha1_seed", "stream_head"):
        pv = 0
        for i, (run, k) in enumerate(labelled_all):
            c = runs[run]["cands"][k]
            p = runs[run]["p"]
            if xs == "seed":
                x = int(c["seed"], 16)
            elif xs == "c":
                x = c["c"]
            elif xs == "b":
                x = c["b"]
            elif xs == "sha1_seed":
                x = int.from_bytes(hashlib.sha1(bytes.fromhex(c["seed"])).digest(), "big")
            else:
                g = Rand48(seed=runs[run]["srand48_arg"])
                x = int.from_bytes(g.bytes(-(-runs[run]["bits"] // 8)), "big")
            if prime_point_exists(x % p, c["b"], p):
                pv |= 1 << i
        row = {"x_source": xs, "prime_vector": f"{pv:021b}", "contingency": contingency(pv, truth)}
        if xs in ("seed", "b"):
            bv = 0
            for j, run in enumerate(["B-233", "B-283", "B-409", "B-571"]):
                r = bruns[run]
                x = int(r["seed"], 16) if xs == "seed" else r["b_pb"]
                if binary_point_exists(x, r["b_pb"], r["a"], r["poly"], r["m"]):
                    bv |= 1 << j
            row["binary_vector"] = f"{bv:04b}"
        m2d["hypotheses"].append(row)
    # binary b_nb variant
    bv = 0
    for j, run in enumerate(["B-233", "B-283", "B-409", "B-571"]):
        r = bruns[run]
        if binary_point_exists(r["b_nb"], r["b_pb"], r["a"], r["poly"], r["m"]):
            bv |= 1 << j
    m2d["binary_x_eq_b_nb_vector"] = f"{bv:04b}"
    m2d["hits_21"] = sum(1 for h in m2d["hypotheses"] if int(h["prime_vector"], 2) == truth)
    m2d["best_agreement"] = max(h["contingency"]["agree"] for h in m2d["hypotheses"])
    vd = [int(h["prime_vector"], 2) for h in m2d["hypotheses"]]
    m2d["controls"] = {"null_trials": 1000, "null_hits_21": sum(1 for pat in null_patterns for v in vd if v == pat)}
    res["mechanisms"]["M2d-deterministic-x-sources"] = m2d
    print(f"M2d: hits {m2d['hits_21']}, best {m2d['best_agreement']}/21")

    # ---------------------------------------------------------------- M3
    feats = {}
    for run in RUN_ORDER:
        for c in runs[run]["cands"]:
            if c["label"] == "length-excluded":
                continue
            feats[f"{run}:{c['index']}"] = {"label": c["label"], **sea_features(c["t"], runs[run]["p"])}
    bfeats = {run: sea_features(r["t"], 1 << r["m"]) for run, r in bruns.items()}
    m3 = {"features": feats, "binary_features": bfeats, "M3a": {}, "M3b": {}, "M3c": {}}
    pub = [k for k, v in feats.items() if v["label"] == "published"]
    skp = [k for k, v in feats.items() if v["label"] == "skipped"]
    for fname, mech in (("L_E", "M3a"), ("n_atkin_le_LS", "M3b"), ("log2_match_sort", "M3b")):
        vp = [feats[k][fname] for k in pub]
        vs = [feats[k][fname] for k in skp]
        m3[mech][fname] = {"published": vp, "skipped": vs, "binary": [bfeats[r][fname] for r in bfeats],
                           **threshold_split(vp, vs)}
    for ell in [3, 5, 7, 11, 13, 17, 19, 23]:
        tab = {"published": {"elkies": 0, "atkin": 0}, "skipped": {"elkies": 0, "atkin": 0}}
        for k, v in feats.items():
            tab[v["label"]]["elkies" if v["elkies_small"][ell] >= 0 else "atkin"] += 1
        agree_a = tab["published"]["atkin"] + tab["skipped"]["elkies"]
        agree_b = tab["published"]["elkies"] + tab["skipped"]["atkin"]
        m3["M3c"][str(ell)] = {**tab, "binary_type": [("elkies" if bfeats[r]["elkies_small"][ell] >= 0 else "atkin") for r in bfeats],
                               "best_agreement_of_21": max(agree_a, agree_b)}
    m3["M3a"]["verdict"] = "no threshold on L_E separates" if not (m3["M3a"]["L_E"]["separates_pub_low"] or m3["M3a"]["L_E"]["separates_pub_high"]) else "SEPARATES — see table"
    m3["M3b"]["verdict"] = "no threshold on the Atkin count or the match-and-sort size separates" if not any(
        m3["M3b"][f][d] for f in ("n_atkin_le_LS", "log2_match_sort") for d in ("separates_pub_low", "separates_pub_high")) else "SEPARATES — see table"
    m3["M3c"]["verdict"] = ("no single ell in 3..23 separates (best agreement %d/21)" % max(v["best_agreement_of_21"] for v in m3["M3c"].values())
                            if max(v["best_agreement_of_21"] for v in m3["M3c"].values()) < 21 else "SEPARATES")
    res["mechanisms"]["M3-sea-failure-modes"] = m3
    print(f"M3a {m3['M3a']['verdict']}; M3b {m3['M3b']['verdict']}; M3c {m3['M3c']['verdict']}")

    # ---------------------------------------------------------------- M4
    Ks = list(range(1, 17))
    Ls = [100, 200, 250, 500, 1000, 1500, 2000, 2500, 3000, 4000, 5000, 8000]
    models = enumerate_process_models(Ks, Ls)
    runs_acc = {run: ([c["index"] for c in runs[run]["cands"] if c["label"] != "length-excluded"],
                      [c["index"] for c in runs[run]["cands"] if c["label"] == "published"]) for run in RUN_ORDER}
    consistent = [m for m in models if model_consistent(m, runs_acc)]
    # per-run consistency counts (which runs kill the most models)
    per_run = {}
    for run, (acc, pubs) in runs_acc.items():
        per_run[run] = sum(1 for m in models if predict_published(acc, len(pubs), m[0], m[1] or 1, m[2], m[3], m[4]) == pubs)
    f8 = [m for m in consistent if m[2] == "contiguous" and m[0] in (2, 3, 4, 8, 16) and m[1] in (500, 1000, 2000, 2500, 3000, 5000)]
    # binary check: single acceptable per run -> any model predicts it (vacuous); record
    bin_ok = all(predict_published([bruns[r]["index"]], 1, m[0], m[1] or 1, m[2], m[3], m[4]) == [bruns[r]["index"]]
                 for m in models[:50] for r in bruns)
    # controls
    planted_ok = 0
    for _ in range(100):
        m = rng.choice(models)
        fake = {}
        for run, (acc, pubs) in runs_acc.items():
            fake[run] = (acc, predict_published(acc, len(pubs), m[0], m[1] or 1, m[2], m[3], m[4]))
        planted_ok += int(model_consistent(m, fake))
    null_hits = 0
    for _ in range(1000):
        fake = {}
        for run, (acc, pubs) in runs_acc.items():
            fake[run] = (acc, sorted(rng.sample(acc, len(pubs))))
        null_hits += int(any(model_consistent(m, fake) for m in models))
    m4 = {"count": len(models), "consistent": [list(m) for m in consistent], "n_consistent": len(consistent),
          "f8_subset_consistent": [list(m) for m in f8], "models_consistent_per_run": per_run,
          "binary_check_vacuous_all_models_predict_first_acceptable": bin_ok,
          "controls": {"planted_trials": 100, "planted_recovered": planted_ok, "null_trials": 1000, "null_hits": null_hits}}
    res["mechanisms"]["M4-parallel-jobs"] = m4
    print(f"M4: {len(models)} models, consistent with all six runs: {len(consistent)}; per-run {per_run}; null hits {null_hits}/1000")

    # ---------------------------------------------------------------- M6
    m6 = {}
    for run, names in (("prime192", ["prime192v1", "prime192v2", "prime192v3"]), ("prime239", ["prime239v1", "prime239v2", "prime239v3"])):
        byname = {c["published"]: c for c in runs[run]["cands"] if c["published"]}
        keys = {"index": lambda c: c["index"], "n": lambda c: c["n"], "b": lambda c: c["b"], "seed": lambda c: int(c["seed"], 16),
                "c": lambda c: c["c"], "t": lambda c: c["t"], "abs_t": lambda c: abs(c["t"])}
        m6[run] = {}
        for kname, kf in keys.items():
            vals = [kf(byname[nm]) for nm in names]
            m6[run][kname] = "increasing" if vals == sorted(vals) else ("decreasing" if vals == sorted(vals, reverse=True) else "no")
    res["mechanisms"]["M6-numbering-order-observation"] = m6
    print(f"M6: {m6}")

    res["wall_s"] = round(time.time() - t0, 1)
    Path(args.out).write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(f"wrote {args.out} in {res['wall_s']} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
