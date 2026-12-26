#!/usr/bin/env python3
"""Phase 1 Step 2: enumerate the four NIST binary-curve generation runs.

    . .venv/bin/activate && . .venv/ca_env.sh
    python phases/p1/binary/enumerate.py                       # 1.2 x published index, all four runs
    python phases/p1/binary/enumerate.py --limit 1000 --out phases/p1/binary/results_extended.jsonl

Each run is one `srand48(t)` stream (seeds/runs.py: B-233 srand48(446413329)
index 155, B-283 446413432 / 32, B-409 446413509 / 60, B-571 446413564 / 73).
A candidate is five consecutive `lrand48()` words (31 bits, printed as 8 hex
digits each) = a 20-byte SEED.  For every candidate index 1..limit this
script

  1. regenerates the SEED (gens/core/rand48.py, verified bit-exact in gens/),
  2. derives b in the Gaussian normal basis (x962/binary.py, FIPS 186-2
     App. 6.6 / X9.62 A.3.3.1) and converts it to the polynomial basis with
     the App. 6.9 matrix (x962/gf2m.py); a is the published a = 1,
  3. counts #E(GF(2^m)) with PARI `ellcard` over the NIST field polynomial
     (gf2m_count.py; path verified on all ten NIST binary curves),
  4. applies the binary analogues of the known criteria (X9.62 A.3.2 /
     FIPS 186-2 App. 6.6 step list):
       - b != 0                                  (A.3.3.1: "if b = 0 then go to step 1")
       - near-prime with cofactor 2: N = 2 n, n prime   (every published B-curve has h = 2;
                                                   with a = 1 and m odd, Tr(a) = 1 so N = 2 mod 4
                                                   and h = 2 is the smallest possible cofactor)
       - MOV condition, B = 20 (A.3.2 / FIPS 186-2 "MOV condition ... B = 20")
       - not anomalous: N != q (vacuous for even N; recorded anyway)
       - n > 2^160 and n > 4 sqrt(q) (A.3.2 rmin bounds; vacuous at these sizes; recorded)
     and records the "length analogue" features (trace t = q + 1 - N, its sign,
     bitlen(n), bitlen(N)) WITHOUT applying them: the prime-run rule
     bitlen(n) <= bitlen(p) has no non-vacuous binary form (N < 2^(m+1) always),
     and the published curves fall on both sides of every candidate reading
     (see README.md).
  5. for every candidate that passes (and the published ones), certifies the
     order PARI-independently (gf2m_count.certify_cofactor2_order).

Output: one JSON record per candidate (results.jsonl), a per-run summary
(summary.json), and a table on stdout.  Deterministic; re-running
regenerates byte-identical records apart from timing fields.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from gens.core.rand48 import Rand48, srand48_state  # noqa: E402
from seeds.runs import BINARY_RUNS, BINARY_SEEDS  # noqa: E402
from x962.binary import b_nb_from_seed  # noqa: E402
from x962.gf2m import BasisConversion  # noqa: E402
from x962.params import nist_binary_curves  # noqa: E402

from gf2m_count import (Gf2mCounter, certify_cofactor2_order, embedding_degree,  # noqa: E402
                        is_probable_prime, twist_order)

MOV_B = 20            # X9.62 A.3.2 / FIPS 186-2 App. 6.6
MOV_SCAN = 1023       # also report the embedding degree up to this, as the prime census does
RMIN_BITS = 160       # X9.62 A.3.2: n > 2^160 (rmin)
LRAND48_SHIFT = 17    # lrand48() = state >> 17 (gens/core/rand48.py)
WORDS = 5


def seed_stream(srand48_arg: int):
    """Yield (index, seed_hex, words) for candidates 1, 2, ... of the run."""
    gen = Rand48(state=srand48_state(srand48_arg))
    i = 0
    while True:
        i += 1
        words = [gen.next_state() >> LRAND48_SHIFT for _ in range(WORDS)]
        yield i, "".join("%08X" % w for w in words), words


def small_factors(n: int, bound: int = 1 << 16) -> list[int]:
    out = []
    for p in range(2, bound):
        if p * p > n:
            break
        while n % p == 0:
            out.append(p)
            n //= p
    return out


def evaluate(run, cv, conv, counter, limit: int, certify: bool, log=print):
    m, q = cv.m, 1 << cv.m
    a = cv.a
    published_index = run.curves[run.label]
    rows = []
    stream = seed_stream(run.srand48_arg)
    for index, seed_hex, words in stream:
        if index > limit:
            break
        seed = bytes.fromhex(seed_hex)
        b_nb = b_nb_from_seed(seed, m)
        b_pb = conv.nb_to_pb(b_nb)
        rec = {
            "run": run.label, "srand48_arg": run.srand48_arg, "index": index,
            "published": index == published_index,
            "seed_hex": seed_hex, "words": words, "top_bits": [w >> 31 for w in words],
            "m": m, "a": a, "b_nb_hex": "%x" % b_nb, "b_pb_hex": "%x" % b_pb,
        }
        reasons = []
        if b_pb == 0:
            rec.update(order=None, acceptable=False, reasons=["b = 0 (A.3.3.1 step: go to step 1)"])
            rows.append(rec)
            continue
        c = counter.count(a, b_pb)
        N = c.order
        n = N // 2
        t = q + 1 - N
        half_prime = (N % 2 == 0) and is_probable_prime(n, 50)
        k = embedding_degree(q, n, MOV_SCAN) if half_prime else None
        mov_ok = half_prime and (k is None or k > MOV_B)
        anomalous = (N == q)
        tw = twist_order(q, N)
        rec.update({
            "order_dec": str(N), "order_hex": "%x" % N, "count_seconds": round(c.seconds, 4),
            "count_method": c.method,
            "N_mod_4": N % 4, "trace": str(t), "trace_sign": (t > 0) - (t < 0),
            "bitlen_N": N.bit_length(), "bitlen_n": n.bit_length(),
            "n_ge_2^(m-1)": n >= (1 << (m - 1)),
            "half_prime": half_prime, "cofactor": 2 if half_prime else None,
            "small_factors_of_N": small_factors(N) if not half_prime else [2],
            "embedding_degree_le_1023": k, "mov_ok_B20": mov_ok,
            "anomalous": anomalous,
            "n_gt_2^160": n > (1 << RMIN_BITS), "n_gt_4sqrtq": n > 4 * math.isqrt(q) + 4,
            "twist_order_dec": str(tw), "twist_mod_4": tw % 4,
            "twist_quarter_prime": tw % 4 == 0 and is_probable_prime(tw // 4, 25),
        })
        if not half_prime:
            reasons.append("N/2 not prime (cofactor > 2)")
        if half_prime and not mov_ok:
            reasons.append(f"MOV: embedding degree {k} <= {MOV_B}")
        if anomalous:
            reasons.append("anomalous")
        if not rec["n_gt_2^160"] or not rec["n_gt_4sqrtq"]:
            reasons.append("n below rmin / 4 sqrt(q)")
        acceptable = not reasons
        rec["acceptable"] = acceptable
        rec["reasons"] = reasons if reasons else ["passes: b != 0, N = 2*prime, MOV(B=20), not anomalous"]
        if certify and (acceptable or rec["published"]):
            rec["certificate"] = certify_cofactor2_order(m, cv.poly_exponents, a, b_pb, N)
        rows.append(rec)
        if acceptable or rec["published"]:
            log(f"  {run.label} #{index:4d} {seed_hex}  N=2*n, bitlen(n)={n.bit_length()} t{'<' if t < 0 else '>'}0"
                f"  k={'>1023' if k is None else k}  acceptable={acceptable}"
                f"{'  PUBLISHED' if rec['published'] else ''}"
                f"{'  certified' if rec.get('certificate', {}).get('certified') else ''}")
    return rows


def summarize(run, cv, rows):
    pub = run.curves[run.label]
    acc = [r["index"] for r in rows if r["acceptable"]]
    pubrow = next(r for r in rows if r["index"] == pub)
    return {
        "run": run.label, "srand48_arg": run.srand48_arg, "when_utc": run.when_utc,
        "published_index": pub, "limit": rows[-1]["index"],
        "published_seed_matches": pubrow["seed_hex"] == BINARY_SEEDS[run.label],
        "published_b_nb_matches": int(pubrow["b_nb_hex"], 16) == cv.b_nb,
        "published_b_pb_matches": int(pubrow["b_pb_hex"], 16) == cv.b_pb,
        "published_order_is_2n": pubrow.get("order_dec") == str(2 * cv.n),
        "published_acceptable": pubrow["acceptable"],
        "published_certified": pubrow.get("certificate", {}).get("certified"),
        "acceptable_indices": acc,
        "acceptable_before_published": [i for i in acc if i < pub],
        "acceptable_after_published": [i for i in acc if i > pub],
        "first_acceptable_index": acc[0] if acc else None,
        "published_is_first_acceptable": bool(acc) and acc[0] == pub,
        "n_candidates": len(rows),
        "n_b_zero": sum(1 for r in rows if r.get("order_dec") is None),
        "n_half_prime": sum(1 for r in rows if r.get("half_prime")),
        "n_mov_fail": sum(1 for r in rows if r.get("half_prime") and not r.get("mov_ok_B20")),
        "n_twist_quarter_prime": sum(1 for r in rows if r.get("twist_quarter_prime")),
        "count_seconds_total": round(sum(r.get("count_seconds", 0) for r in rows), 2),
        "all_top_bits_zero": all(all(tb == 0 for tb in r["top_bits"]) for r in rows),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", default="B-233,B-283,B-409,B-571")
    ap.add_argument("--factor", type=float, default=1.2, help="limit = ceil(factor * published index)")
    ap.add_argument("--limit", type=int, default=None, help="fixed limit for every run (overrides --factor)")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "results.jsonl"))
    ap.add_argument("--summary", default=None, help="default: <out stem>_summary.json")
    ap.add_argument("--no-certify", action="store_true")
    args = ap.parse_args(argv)

    curves = nist_binary_curves()
    wanted = args.runs.split(",")
    out = Path(args.out)
    summ_path = Path(args.summary) if args.summary else out.with_name(out.stem + "_summary.json")
    t_start = time.time()
    all_rows, summaries = [], []
    for run in BINARY_RUNS:
        if run.label not in wanted:
            continue
        cv = curves[run.label]
        pub = run.curves[run.label]
        limit = args.limit or math.ceil(args.factor * pub)
        print(f"== {run.label}: srand48({run.srand48_arg}) [{run.when_utc} UTC, halved]; "
              f"published index {pub}; enumerating 1..{limit}; m={cv.m} f=x^{'+x^'.join(map(str, cv.poly_exponents))}")
        conv = BasisConversion.from_top_row(cv.m, cv.poly, cv.nb_to_pb_top_row)
        counter = Gf2mCounter(cv.m, cv.poly_exponents)
        rows = evaluate(run, cv, conv, counter, limit, certify=not args.no_certify)
        s = summarize(run, cv, rows)
        print(f"   acceptable before {pub}: {s['acceptable_before_published']}; after: {s['acceptable_after_published']};"
              f" published acceptable={s['published_acceptable']} first-acceptable={s['published_is_first_acceptable']};"
              f" half-prime {s['n_half_prime']}/{s['n_candidates']}; count time {s['count_seconds_total']} s")
        all_rows += rows
        summaries.append(s)

    with out.open("w") as fh:
        for r in all_rows:
            fh.write(json.dumps(r) + "\n")
    meta = {
        "command": " ".join(["python", "phases/p1/binary/enumerate.py"] + (argv if argv is not None else sys.argv[1:])),
        "wall_seconds": round(time.time() - t_start, 1),
        "mov_B": MOV_B, "mov_scan": MOV_SCAN,
        "runs": summaries,
        "all_published_first_acceptable": all(s["published_is_first_acceptable"] for s in summaries),
        "total_acceptable_skipped": sum(len(s["acceptable_before_published"]) for s in summaries),
    }
    try:
        from curves.pari_env import info
        meta["pari"] = info()
    except Exception as e:      # pragma: no cover
        meta["pari"] = str(e)
    summ_path.write_text(json.dumps(meta, indent=1))
    print(f"wrote {out} ({len(all_rows)} records) and {summ_path}; wall {meta['wall_seconds']} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
