#!/usr/bin/env python3
"""Feature set for the pre-registered Phase 1 families F1–F10 (phases/p1/families/preregistration.yaml).

    . .venv/bin/activate && . .venv/ca_env.sh
    python3 phases/p1/families/features.py --workers 2          # writes features.jsonl, features_binary.jsonl, positions.json

Computes every feature named in the pre-registration for ALL candidates of interest in the frozen census
(data/candidates/): the viable candidates up to the last published index (the labelled 21), the viable
candidates after it (unlabelled controls), and the prime-order candidates excluded only by the length rule
(unlabelled controls). Labels are NOT written to features.jsonl: evaluate.py joins them, once.
features_binary.jsonl holds the same features, where expressible, for the four published binary candidates
(phases/p1/binary/results.jsonl) used by the binary-run constraint.

Feature definitions (all [C] computed here; conventions fixed in preregistration.yaml):
  basic    p, b (program-convention root: principal root for p ≡ 3 mod 4; the larger root for P-224), n, t, D=t²−4p
  F1       lpf_bits_{n_minus_1,n_plus_1,twist,absD}: bit length of the largest prime factor under bounded effort
           (curves.features.bounded_factor: trial division to 2^20, PARI factor under a 3 s alarm); 100000 if incomplete
  F2       n_mod_3/4/8, t_mod_3/4/8
  F3       chi_x{p1,m1,p2,m2,p3,m3} = kronecker(x³−3x+b, p) == 1 at x = ±1, ±2, ±3; b_even, b_lt_half_p, b_is_qr
  F4       elkies_l = kronecker(D, l) in {0, +1} for l in 3..23
  F6       sea_L_elkies, sea_atkin_count_below_L, sea_log2_match_sort (see preregistration.yaml / sea_proxies())
  F7       t_mod_16_hi, t_mod_9_class, psi3_rational_roots, psi4_type (degree pattern of f4/f2), psi4_type_is_3_3,
           psi8_type (degree pattern of f8/f4), vol3_depth_pos, vol2_depth, vol3_depth
  F9       seed_top_bit, seed_low_bit, seed_neg_words_ge3, seed_has_zero_byte, seed_popcount_odd, seed_last_byte_top_bit,
           seed_mod_3, c_top_bit, c_low_bit, c_mod_3, c_popcount_odd, sha1_cleared_bit
  F10      bp_tries_s20000_d7, bp_first_ok_s20000_d7, bp_tries_inc_d7, bp_tries_s20000_d0, bp_first_ok_s20000_d0,
           bp_tries_default_d7, bp_first_ok_default_d7, bp_first_ok_s20000_d7_otherroot
           (FreeLIP ZRandom(seed, nbits=26), d discarded limbs, zrandomb(p) draws; success iff x³−3x+b is 0 or a square)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
HERE = Path(__file__).resolve().parent
CAND = ROOT / "data" / "candidates"
RUNS = ["prime239", "prime192", "P-521", "P-256", "P-384", "P-224"]
INCOMPLETE = 100000


# ----------------------------------------------------------------------------- small number theory (pure Python)
def primes_upto(n: int) -> list[int]:
    s = bytearray([1]) * (n + 1)
    s[0] = s[1] = 0
    for i in range(2, int(n ** 0.5) + 1):
        if s[i]:
            s[i * i::i] = bytearray(len(s[i * i::i]))
    return [i for i in range(n + 1) if s[i]]


PRIMES = primes_upto(5000)


def kron(a: int, n: int) -> int:
    """Kronecker symbol (a/n) for n > 0 — pure Python (cross-checked against PARI in test_families.py)."""
    if n == 0:
        return 1 if abs(a) == 1 else 0
    r = 1
    while n % 2 == 0:
        n //= 2
        if a % 2 == 0:
            return 0
        if a % 8 in (3, 5):
            r = -r
    a %= n
    while a:
        while a % 2 == 0:
            a //= 2
            if n % 8 in (3, 5):
                r = -r
        a, n = n, a
        if a % 4 == 3 and n % 4 == 3:
            r = -r
        a %= n
    return r if n == 1 else 0


def _f_l2_mul(u, v, c, l):
    """multiply in F_l[x]/(x² − c x + 1): (u0 + u1 x)(v0 + v1 x), x² = c x − 1."""
    u0, u1 = u
    v0, v1 = v
    a0 = u0 * v0
    a1 = u0 * v1 + u1 * v0
    a2 = u1 * v1
    return ((a0 - a2) % l, (a1 + c * a2) % l)


def _f_l2_pow(base, e, c, l):
    r = (1, 0)
    while e:
        if e & 1:
            r = _f_l2_mul(r, base, c, l)
        base = _f_l2_mul(base, base, c, l)
        e >>= 1
    return r


def atkin_order(t: int, p: int, l: int) -> int:
    """r_l = multiplicative order of ζ = π/π̄ in F_{l²}*, from ζ + 1/ζ = (t² − 2p)/p mod l.
    For an Atkin prime r | l+1; for an Elkies prime ζ ∈ F_l and r | l−1."""
    if t % l == 0:
        return 2                       # π = −π̄: ζ = −1 (the polynomial degenerates to (x+1)²); t ≡ 0 is the single candidate
    c = ((t * t - 2 * p) * pow(p, -1, l)) % l
    for N in (l + 1, l - 1):
        if _f_l2_pow((0, 1), N, c, l) != (1, 0):
            continue
        divs = sorted(d for d in range(1, N + 1) if N % d == 0)
        for d in divs:
            if _f_l2_pow((0, 1), d, c, l) == (1, 0):
                return d
    raise ArithmeticError((t, p, l))


def phi(n: int) -> int:
    r, m = n, n
    q = 2
    while q * q <= m:
        if m % q == 0:
            while m % q == 0:
                m //= q
            r -= r // q
        q += 1
    if m > 1:
        r -= r // m
    return r


def sea_proxies(p: int, t: int, skip_l2: bool = False) -> dict:
    """F6. Elkies iff kronecker(D, l) ∈ {+1, 0}; Atkin iff −1. L_elkies = least prime with the Elkies product > 4√p;
    atkin_count = Atkin primes < L_elkies; match-sort = ∏ φ(r_l) over Atkin l ≤ L_mix, L_mix = least prime with the
    product of ALL primes l ∤ D (Elkies and Atkin) > 4√p."""
    D = t * t - 4 * p
    bound = 4 * math.isqrt(p) + 4          # ≥ 4√p
    prod_e = 1
    L_elkies = None
    atkin_below = 0
    types = {}
    for l in PRIMES:
        if skip_l2 and l == 2:
            continue
        k = kron(D, l)
        types[l] = k
        if k >= 0:
            prod_e *= l
            if prod_e > bound:
                L_elkies = l
                break
        else:
            atkin_below += 1
    prod_all = 1
    L_mix = None
    log2_ms = 0.0
    atkin_orders = {}
    for l in PRIMES:
        if skip_l2 and l == 2:
            continue
        k = types.get(l, kron(D, l))
        if k == 0:
            continue                       # ramified: t ≡ 0 mod l known up to sign; excluded from both products
        prod_all *= l
        if k < 0:
            r = atkin_order(t, p, l)
            atkin_orders[l] = r
            log2_ms += math.log2(phi(r))
        if prod_all > bound:
            L_mix = l
            break
    return {"sea_L_elkies": L_elkies, "sea_atkin_count_below_L": atkin_below, "sea_L_mix": L_mix,
            "sea_log2_match_sort": round(log2_ms, 4),
            "sea_atkin_orders_le_Lmix": {str(l): r for l, r in atkin_orders.items()}}


def valuation(n: int, q: int) -> int:
    v = 0
    n = abs(n)
    while n and n % q == 0:
        n //= q
        v += 1
    return v


# ----------------------------------------------------------------------------- PARI-backed pieces
def _pari():
    from curves.pari_env import configure
    return configure()["pari"]


def division_poly_types(p: int, a: int, b: int) -> dict:
    """F7 splitting types over F_p: distinct roots of ψ3 (deg 4); degree patterns of f4/f2 (deg 6) and f8/f4 (deg 24)."""
    pari = _pari()
    E = pari.ellinit([a % p, b % p], p)
    f3 = pari.elldivpol(E, 3)
    f2 = pari.elldivpol(E, 2)
    f4 = pari.elldivpol(E, 4)
    f8 = pari.elldivpol(E, 8)
    g4 = f4 / f2
    g8 = f8 / f4
    assert int(pari.poldegree(f3)) == 4 and int(pari.poldegree(g4)) == 6 and int(pari.poldegree(g8)) == 24, \
        (pari.poldegree(f3), pari.poldegree(g4), pari.poldegree(g8))

    def degs(f):
        F = pari.factormod(f, p)
        out = []
        for i in range(int(pari.matsize(F)[0])):
            out += [int(pari.poldegree(F[i, 0]))] * int(F[i, 1])
        return sorted(out)

    d3, d4, d8 = degs(f3), degs(g4), degs(g8)
    roots3 = sum(1 for d in d3 if d == 1)        # distinct roots: factormod lists distinct factors; multiplicity counted in degs
    # count distinct linear factors, not multiplicity
    F3 = pari.factormod(f3, p)
    roots3 = sum(1 for i in range(int(pari.matsize(F3)[0])) if int(pari.poldegree(F3[i, 0])) == 1)

    def pattern(ds):
        from collections import Counter
        c = Counter(ds)
        return "+".join(f"{d}^{m}" if m > 1 else f"{d}" for d, m in sorted(c.items()))

    return {"psi3_degrees": d3, "psi3_rational_roots": roots3,
            "psi4_degrees": d4, "psi4_type": pattern(d4), "psi4_type_is_3_3": d4 == [3, 3],
            "psi8_degrees": d8, "psi8_type": pattern(d8)}


def lpf_bits(N: int) -> int:
    from curves.features import bounded_factor
    r = bounded_factor(N, alarm_seconds=3.0)
    return r["largest_prime_bits"] if r["complete"] else INCOMPLETE


# ----------------------------------------------------------------------------- F9 / F10
def seed_features(seed_hex: str, c: int, l: int) -> dict:
    sb = bytes.fromhex(seed_hex)
    assert len(sb) == 20
    seed_int = int.from_bytes(sb, "big")
    words = [int.from_bytes(sb[4 * i:4 * i + 4], "big") for i in range(5)]
    s = (l - 1) // 160
    idx = l - 160 * s - 1
    H = int.from_bytes(hashlib.sha1(sb).digest(), "big")
    return {"seed_top_bit": (sb[0] >> 7) & 1, "seed_low_bit": sb[19] & 1,
            "seed_neg_words": sum(1 for w in words if w >> 31), "seed_neg_words_ge3": sum(1 for w in words if w >> 31) >= 3,
            "seed_has_zero_byte": 0 in sb, "seed_popcount_odd": bin(seed_int).count("1") % 2 == 1,
            "seed_last_byte_top_bit": (sb[19] >> 7) & 1, "seed_mod_3": seed_int % 3,
            "c_bits": c.bit_length(), "c_top_bit": (c >> (l - 2)) & 1, "c_low_bit": c & 1, "c_mod_3": c % 3,
            "c_popcount_odd": bin(c).count("1") % 2 == 1, "sha1_cleared_bit": (H >> idx) & 1, "sha1_cleared_bit_index": idx}


def _is_square_or_zero(rhs: int, p: int) -> bool:
    return rhs == 0 or pow(rhs, (p - 1) // 2, p) == 1


def bp_tries_stream(seed: int | None, discard: int, p: int, b: int, cap: int = 400) -> int:
    from gens.consumers.freelip import zrandomb
    from gens.core.freelip import ZRandom
    z = ZRandom(seed, nbits=26)
    for _ in range(discard):
        z.limb()
    for i in range(1, cap + 1):
        x = zrandomb(z, p)
        if _is_square_or_zero((x * x * x - 3 * x + b) % p, p):
            return i
    return cap + 1


def bp_tries_increment(seed0: int, discard: int, p: int, b: int, cap: int = 400) -> int:
    from gens.consumers.freelip import zrandomb
    from gens.core.freelip import ZRandom
    for k in range(cap):
        z = ZRandom(seed0 + k, nbits=26)
        for _ in range(discard):
            z.limb()
        x = zrandomb(z, p)
        if _is_square_or_zero((x * x * x - 3 * x + b) % p, p):
            return k + 1
    return cap + 1


def basepoint_features(p: int, b: int, b_other: int) -> dict:
    t1 = bp_tries_stream(20000, 7, p, b)
    t0 = bp_tries_stream(20000, 0, p, b)
    td = bp_tries_stream(None, 7, p, b)
    ti = bp_tries_increment(20000, 7, p, b)
    t1o = bp_tries_stream(20000, 7, p, b_other)
    return {"bp_tries_s20000_d7": t1, "bp_first_ok_s20000_d7": t1 == 1,
            "bp_tries_inc_d7": ti,
            "bp_tries_s20000_d0": t0, "bp_first_ok_s20000_d0": t0 == 1,
            "bp_tries_default_d7": td, "bp_first_ok_default_d7": td == 1,
            "bp_tries_s20000_d7_otherroot": t1o, "bp_first_ok_s20000_d7_otherroot": t1o == 1}


# ----------------------------------------------------------------------------- per-candidate assembly
def program_root(rec: dict, p: int) -> tuple[int, int]:
    """(b, b_other) in the program's convention: principal root for p ≡ 3 mod 4 (census `b`); for p ≡ 1 mod 4
    (P-224) the larger of the two roots (b > p/2)."""
    b, bo = int(rec["b"], 16), int(rec["b_other"], 16)
    if p % 4 == 1:
        b, bo = max(b, bo), min(b, bo)
    return b, bo


def candidate_features(job: dict) -> dict:
    run, rec, p, group = job["run"], job["rec"], int(job["p"], 16), job["group"]
    t0 = time.perf_counter()
    b, bo = program_root(rec, p)
    n = int(rec["n"])
    t = p + 1 - n
    D = t * t - 4 * p
    twist = 2 * p + 2 - n
    l = p.bit_length()
    f = {"run": run, "index": rec["index"], "group": group, "seed": rec["seed"], "p_bits": l, "p_mod_4": p % 4,
         "b_hex": hex(b), "b_is_census_principal": b == int(rec["b"], 16), "n": str(n), "t": str(t), "D": str(D),
         "trace_sign": (t > 0) - (t < 0), "n_gt_p": n > p, "n_bits": n.bit_length(), "n_bits_gt_p_bits": n.bit_length() > l,
         "length_discriminator": (t < 0 and n > p and n.bit_length() == l)}
    # F1
    f.update({"lpf_bits_n_minus_1": lpf_bits(n - 1), "lpf_bits_n_plus_1": lpf_bits(n + 1),
              "lpf_bits_twist": lpf_bits(twist), "lpf_bits_absD": lpf_bits(abs(D))})
    # F2
    f.update({"n_mod_3": n % 3, "n_mod_4": n % 4, "n_mod_8": n % 8, "t_mod_3": t % 3, "t_mod_4": t % 4, "t_mod_8": t % 8})
    # F3
    for x in (1, -1, 2, -2, 3, -3):
        tag = f"{'m' if x < 0 else 'p'}{abs(x)}"
        f[f"chi_x{tag}_kron"] = kron((x * x * x - 3 * x + b) % p, p)
        f[f"chi_x{tag}"] = f[f"chi_x{tag}_kron"] == 1
    f.update({"b_even": b % 2 == 0, "b_lt_half_p": b < p // 2, "b_is_qr": kron(b % p, p) == 1})
    # F4
    for q in (3, 5, 7, 11, 13, 17, 19, 23):
        f[f"kron_D_{q}"] = kron(D, q)
        f[f"elkies_{q}"] = kron(D, q) >= 0
    f["kron_D_2"] = kron(D, 2)
    # F6
    f.update(sea_proxies(p, t))
    # F7
    f.update({"t_mod_16": t % 16, "t_mod_16_hi": (t % 16) >= 8, "t_mod_9": t % 9, "t_mod_9_class": (t % 9) // 3,
              "D_mod_8": D % 8, "vol2_depth": valuation(D, 2) // 2, "vol3_depth": valuation(D, 3) // 2,
              "vol3_depth_pos": valuation(D, 3) // 2 >= 1, "v3_D": valuation(D, 3)})
    f.update(division_poly_types(p, -3, b))
    # F9
    f.update(seed_features(rec["seed"], int(rec["c"], 16), l))
    # F10
    f.update(basepoint_features(p, b, bo))
    f["feature_seconds"] = round(time.perf_counter() - t0, 3)
    return f


def binary_candidate_features(rec: dict) -> dict:
    """Features for a binary candidate (phases/p1/binary/results.jsonl record), where expressible."""
    m = rec["m"]
    q = 1 << m
    N = int(rec["order_dec"])
    n = N // 2
    t = int(rec["trace"])
    D = t * t - 4 * q
    c = int(rec["b_nb_hex"], 16)
    f = {"run": rec["run"], "index": rec["index"], "group": "binary-published", "seed": rec["seed_hex"], "m": m,
         "n": str(n), "N": str(N), "t": str(t), "D": str(D), "trace_sign": (t > 0) - (t < 0)}
    f.update({"lpf_bits_n_minus_1": lpf_bits(n - 1), "lpf_bits_n_plus_1": lpf_bits(n + 1),
              "lpf_bits_twist": lpf_bits(2 * q + 2 - N), "lpf_bits_absD": lpf_bits(abs(D))})
    f.update({"n_mod_3": n % 3, "t_mod_3": t % 3, "t_mod_4": t % 4, "t_mod_8": t % 8})
    for l in (3, 5, 7, 11, 13, 17, 19, 23):
        f[f"kron_D_{l}"] = kron(D, l)
        f[f"elkies_{l}"] = kron(D, l) >= 0
    f.update(sea_proxies(q, t, skip_l2=True))
    f.update({"t_mod_16": t % 16, "t_mod_16_hi": (t % 16) >= 8, "t_mod_9": t % 9, "t_mod_9_class": (t % 9) // 3,
              "vol3_depth": valuation(D, 3) // 2, "vol3_depth_pos": valuation(D, 3) // 2 >= 1, "v3_D": valuation(D, 3)})
    f.update(seed_features(rec["seed_hex"], c, m))
    f["note"] = "ℓ = 2 excluded from the SEA proxies (char 2); ψ-types and F10 not expressible; c := b in the normal basis"
    return f


# ----------------------------------------------------------------------------- driver
def load_summary(run: str) -> dict:
    return json.loads((CAND / f"run_{run}.json").read_text())


def select_jobs() -> tuple[list[dict], dict]:
    jobs, positions = [], {}
    for run in RUNS:
        S = load_summary(run)
        groups = {}
        for i in S["viable_to_last_published"]:
            groups[i] = "labelled"
        for i in S["viable_after_last_published"]:
            groups[i] = "viable-after-last-published"
        for i in S["prime_excluded_by_length_only"]:
            groups[i] = "length-excluded"
        for i in S["prime_excluded_by_length_only_after_last_published"]:
            groups[i] = "length-excluded-after-last-published"
        b_exists = {}
        recs = {}
        with open(CAND / f"{run}.jsonl") as fh:
            for line in fh:
                r = json.loads(line)
                b_exists[r["index"]] = bool(r["b_exists"])
                if r["index"] in groups:
                    recs[r["index"]] = r
        missing = set(groups) - set(recs)
        assert not missing, (run, missing)
        for i, g in sorted(groups.items()):
            jobs.append({"run": run, "rec": recs[i], "p": S["p"], "group": g})
        positions[run] = {"p_bits": S["p_bits"], "max_index": S["max_index"], "last_published_index": S["last_published_index"],
                          "viable_to_last_published": S["viable_to_last_published"],
                          "viable_after_last_published": S["viable_after_last_published"],
                          "b_exists": "".join("1" if b_exists.get(i, False) else "0" for i in range(1, S["max_index"] + 1))}
    return jobs, positions


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--out", default=str(HERE / "features.jsonl"))
    args = ap.parse_args()
    jobs, positions = select_jobs()
    (HERE / "positions.json").write_text(json.dumps(positions, indent=1))
    print(f"{len(jobs)} prime candidates; writing {args.out}", flush=True)
    t0 = time.time()
    import multiprocessing as mp
    with mp.get_context("fork").Pool(min(2, max(1, args.workers))) as pool, open(args.out, "w") as out:
        for f in pool.imap(candidate_features, jobs, chunksize=1):
            out.write(json.dumps(f, sort_keys=True) + "\n")
            out.flush()
            print(f"  {f['run']:9} {f['index']:5} {f['group']:38} {f['feature_seconds']:7.1f}s", flush=True)
    # binary published candidates
    recs = []
    with open(ROOT / "phases" / "p1" / "binary" / "results.jsonl") as fh:
        for line in fh:
            r = json.loads(line)
            if r.get("acceptable"):
                recs.append(r)
    with open(HERE / "features_binary.jsonl", "w") as out:
        for r in recs:
            out.write(json.dumps(binary_candidate_features(r), sort_keys=True) + "\n")
    print(f"done in {time.time() - t0:.0f}s; {len(recs)} binary candidates", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
