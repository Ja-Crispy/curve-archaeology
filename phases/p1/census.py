#!/usr/bin/env python3
"""Phase 1 Step 1 -- the candidate census of the six NIST / X9.62 prime runs.

    python3 phases/p1/census.py run       [--workers 2] [--runs L ...] [--max-index L=N ...]
    python3 phases/p1/census.py finalize  # sort the .jsonl files, write run_<run>.json + MANIFEST.json
    python3 phases/p1/census.py check     # compare with PROPOSAL Appendix A; exit 1 on any disagreement
    python3 phases/p1/census.py audit     [--workers 2] [--sample 231]   # early-abort soundness
    python3 phases/p1/census.py bench     # benchmarks table (phases/p1/benchmarks.json)

Needs the repo venv (`. .venv/bin/activate && . .venv/ca_env.sh`): PARI via cypari with the
seadata package (curves/pari_env.py). Pure-Python parts (seed stream, c, b) need nothing.

What one candidate is (PROPOSAL Appendix B; x962/prime.py; seeds/runs.py)
    SEED_i  = the i-th consecutive 20-byte block of `(int)(drand48()*256)` after `srand48(t)`
              (i is 1-based; gens/core/rand48.py `Rand48.byte`)
    c       = hash_seed(SEED_i, bitlen(p))      X9.62-1998 A.3.3.2 == FIPS 186-2 App. 6.4
    b       = sqrt(-27 / c) mod p, principal root for p == 3 (mod 4) (x962.prime.b_candidates);
              "b exists" iff c != 0, 4c + 27 != 0 and -27/c is a quadratic residue
    count   = PARI ellsea(E, 1) on y^2 = x^3 - 3x + b: 0 when a small prime divides #E (early abort),
              otherwise the full order (curves/count.py early_abort_order)
For every non-aborted candidate the record carries n = #E, the trace t = p + 1 - n, primality of n
(PARI isprime, i.e. proven), bitlen(n), the length rule bitlen(n) > bitlen(p), the MOV embedding
degree if it is <= 1023, the anomalous check, whether the index is a published curve, and the order
of the curve with the other root -b (for p == 3 mod 4 that curve is the quadratic twist, order
2p + 2 - n; for p == 1 mod 4, -1 is a square and the two curves are isomorphic, same order) with
its primality.  `viable` = prime order and bitlen(n) <= bitlen(p) (and MOV/anomalous pass, which
they always do).

Inputs: field primes and published (seed, b) from data/params/prime_curves_openssl.json [FS],
whose p/b/seed/n agree with the primary documents per data/params/crosscheck.json [FP]; the run
table (srand48 arguments, published indices) from seeds/runs.py.  No constant is typed here.

Output: data/candidates/<run>.jsonl, one JSON object per candidate, appended as each work chunk
completes (resumable: a re-run skips indices already on disk); run_<run>.json summaries;
MANIFEST.json with SHA-256 of each file.  PARI runs only in the worker processes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import multiprocessing as mp
import os
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from gens.rand48 import Rand48, jump_state, srand48_state  # noqa: E402
from seeds.runs import PRIME_RUNS  # noqa: E402
from x962.prime import b_candidates, hash_seed  # noqa: E402

PARAMS = ROOT / "data" / "params" / "prime_curves_openssl.json"
CROSSCHECK = ROOT / "data" / "params" / "crosscheck.json"
OUT = Path(os.environ.get("CA_CANDIDATES_DIR") or ROOT / "data" / "candidates")   # override for tests
P1 = Path(os.environ.get("CA_P1_DIR") or ROOT / "phases" / "p1")

SEED_BYTES = 20
MOV_MAX = 1023

# Task limits (brief): 192/224/239/256 to 8000; P-384 to 5500; P-521 to 1400.
DEFAULT_MAX_INDEX = {"prime239": 8000, "prime192": 8000, "P-256": 8000, "P-224": 8000,
                     "P-384": 5500, "P-521": 1400}
# Cheap runs first (measured early-abort cost per candidate rises with the field size, and with
# the share of non-aborted counts; curves/timing.json).
RUN_ORDER = ["prime239", "prime192", "P-256", "P-224", "P-384", "P-521"]
CHUNK = {"prime239": 250, "prime192": 250, "P-256": 250, "P-224": 250, "P-384": 50, "P-521": 20}

# PROPOSAL Appendix A "Full candidate census" (pilot; lost sandbox) -- the numbers this census must
# reproduce exactly. Indices only, 1-based, in stream order.  [PROPOSAL App. A]
EXPECTED = {
    "viable_to_last_published": {
        "prime239": [36, 1562, 2185, 2320, 2491, 2682, 2863, 3048],
        "prime192": [139, 2198, 5228, 5405, 6013],
        "P-521": [1136],
        "P-256": [876, 1842],
        "P-384": [2688],
        "P-224": [777, 1485, 5736, 7026],
    },
    "prime_excluded_by_length_only": {
        "prime239": [],
        "prime192": [1006, 2678, 2771, 5242, 5674, 5701, 5964],
        "P-521": [],
        "P-256": [],
        "P-384": [1497, 1626],
        "P-224": [77, 2232, 2328, 2938, 2954, 3191, 3199, 5861],
    },
    "viable_after_last_published": {
        "prime239": [3391, 5986, 6500, 7004],
        "prime192": [],
        "P-521": [1187],          # brief; App. A table stops at 1148
        "P-256": [3807, 4329, 4568, 5261, 5284, 5454, 5546, 5583, 5959, 6217, 7051, 7145],
        "P-384": [3965, 4460, 5214, 5267],   # brief; App. A table stops at 2688
        "P-224": [],
    },
}

_CROSSCHECK_KEY = {"prime192v1": "P-192", "prime256v1": "P-256", "secp224r1": "P-224",
                   "secp384r1": "P-384", "secp521r1": "P-521"}


# ---------------------------------------------------------------------------------------------
# Run table
# ---------------------------------------------------------------------------------------------

def load_runs() -> dict[str, dict]:
    """label -> {srand48, p, p_bits, published: {index: name}, published_seed/b: {name: ...}}.

    Refuses to run unless every field prime, seed and b used here is marked 'agree' in
    data/params/crosscheck.json (operating rule 1: a value that fails its cross-check blocks)."""
    curves = json.loads(PARAMS.read_text())["curves"]
    xc = json.loads(CROSSCHECK.read_text())["curves"]
    runs = {}
    for run in PRIME_RUNS:
        names = sorted(run.curves, key=run.curves.get)
        ps = {int(curves[n]["p"], 16) for n in names}
        if len(ps) != 1:
            raise SystemExit(f"{run.label}: curves in one run must share p")
        p = ps.pop()
        for n in names:
            key = _CROSSCHECK_KEY.get(n, n)
            for f in ("p", "b", "seed", "n"):
                v = xc[key]["fields"][f]["verdict"]
                if v != "agree":
                    raise SystemExit(f"cross-check of {key}.{f} is {v!r}, not 'agree' -- blocked (rule 1)")
        runs[run.label] = {
            "label": run.label, "srand48": run.srand48_arg, "when_utc": run.when_utc,
            "p": p, "p_bits": p.bit_length(), "p_mod_4": p % 4,
            "published": {int(run.curves[n]): n for n in names},
            "published_seed": {n: curves[n]["seed"].upper() for n in names},
            "published_b": {n: int(curves[n]["b"], 16) for n in names},
            "published_n": {n: int(curves[n]["n"], 16) for n in names},
            "last_published": max(run.curves.values()),
        }
    return runs


def seed_at(srand48_arg: int, index: int) -> bytes:
    """The 20-byte block at 1-based `index` (same slicing as seeds/reproduce.py)."""
    start = jump_state(srand48_state(srand48_arg), SEED_BYTES * (index - 1))
    return Rand48(state=start).bytes(SEED_BYTES)


def mov_degree(p: int, n: int, limit: int = MOV_MAX) -> int | None:
    """Smallest k <= limit with p^k == 1 (mod n), else None."""
    t = 1
    for k in range(1, limit + 1):
        t = t * p % n
        if t == 1:
            return k
    return None


def other_root_order(p: int, n: int) -> int:
    """#E for y^2 = x^3 - 3x - b given #E = n for y^2 = x^3 - 3x + b.
    x -> -x maps the second curve to y^2 = -(x^3 - 3x + b): the quadratic twist by -1.
    p == 3 (mod 4): -1 is a non-residue, so it is the non-trivial twist, order 2p + 2 - n.
    p == 1 (mod 4): -1 is a square, the twist is trivial (isomorphic), order n."""
    return 2 * p + 2 - n if p % 4 == 3 else n


# ---------------------------------------------------------------------------------------------
# Workers (PARI lives here only)
# ---------------------------------------------------------------------------------------------

_PARI = None


def _init_worker():
    global _PARI
    from curves.pari_env import configure
    _PARI = configure()["pari"]


def analyse(run: dict, index: int, seed: bytes) -> dict:
    p, p_bits = run["p"], run["p_bits"]
    c = hash_seed(seed, p_bits)
    rec = {"run": run["label"], "index": index, "seed": seed.hex().upper(), "c": hex(c),
           "published": run["published"].get(index)}
    if c % p == 0:
        rec.update(b_exists=False, no_b_reason="c == 0 mod p")
        return rec
    if (4 * c + 27) % p == 0:
        rec.update(b_exists=False, no_b_reason="singular (4c + 27 == 0 mod p)")
        return rec
    bc = b_candidates(seed, p)
    if bc is None:
        rec.update(b_exists=False, no_b_reason="-27/c is a quadratic non-residue")
        return rec
    b, b_other = bc
    rec.update(b_exists=True, b=hex(b), b_other=hex(b_other))
    from curves.count import early_abort_order
    cpu0 = time.process_time()
    res = early_abort_order(p, -3, b)
    rec.update(sea_wall_s=round(res.seconds, 4), sea_cpu_s=round(time.process_time() - cpu0, 4),
               aborted=res.aborted)
    if res.aborted:
        return rec
    n = res.order
    cpu0 = time.process_time()
    n_prime = bool(_PARI.isprime(n))
    n2 = other_root_order(p, n)
    n2_prime = n_prime if n2 == n else bool(_PARI.isprime(n2))
    t = p + 1 - n
    k = mov_degree(p, n)
    rec.update(n=str(n), trace=str(t), n_prime=n_prime, n_bits=n.bit_length(),
               n_bits_gt_p_bits=n.bit_length() > p_bits, n_gt_p=n > p,
               mov_degree_le_1023=k is not None, mov_degree=k, anomalous=(n == p),
               other_root_order=str(n2), other_root_order_prime=n2_prime,
               other_root_is_twist=(p % 4 == 3),
               isprime_cpu_s=round(time.process_time() - cpu0, 4))
    rec["viable"] = bool(n_prime and not rec["n_bits_gt_p_bits"] and k is None and n != p)
    return rec


def _work(task):
    run, start, end, skip = task
    state = jump_state(srand48_state(run["srand48"]), SEED_BYTES * (start - 1))
    gen = Rand48(state=state)
    out = []
    for idx in range(start, end + 1):
        seed = gen.bytes(SEED_BYTES)
        if idx in skip:
            continue
        out.append(analyse(run, idx, seed))
    return run["label"], start, end, out


def _recount(task):
    """Audit task: full count without early abort (ellcard) of an aborted candidate."""
    from curves.count import full_order
    label, index, p, b = task
    cpu0 = time.process_time()
    res = full_order(p, -3, b)
    n = res.order
    small = None
    for q in range(2, 10_000):
        if n % q == 0:
            small = q
            break
    return {"run": label, "index": index, "ellcard_order": str(n), "ellcard_wall_s": round(res.seconds, 4),
            "ellcard_cpu_s": round(time.process_time() - cpu0, 4), "order_prime": bool(_PARI.isprime(n)),
            "smallest_factor_lt_1e4": small, "false_abort": bool(_PARI.isprime(n))}


# ---------------------------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------------------------

def jsonl_path(label: str) -> Path:
    return OUT / f"{label}.jsonl"


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------------------------

def cmd_run(args) -> int:
    runs = load_runs()
    labels = args.runs or RUN_ORDER
    maxidx = dict(DEFAULT_MAX_INDEX)
    for s in args.max_index or []:
        k, v = s.split("=")
        maxidx[k] = int(v)
    OUT.mkdir(parents=True, exist_ok=True)

    # published-seed regression before any counting: the stream must hit every published SEED
    for label in labels:
        run = runs[label]
        for idx, name in run["published"].items():
            got = seed_at(run["srand48"], idx).hex().upper()
            if got != run["published_seed"][name]:
                raise SystemExit(f"{label} block {idx} != published SEED of {name}: {got}")
    print(f"[{now()}] published seeds reproduced at their indices for {labels}", flush=True)

    tasks = []
    for label in labels:
        run = runs[label]
        done = {r["index"] for r in read_jsonl(jsonl_path(label))}
        top = maxidx[label]
        ch = CHUNK[label]
        for start in range(1, top + 1, ch):
            end = min(start + ch - 1, top)
            idxs = set(range(start, end + 1))
            if idxs <= done:
                continue
            tasks.append((run, start, end, idxs & done))
        print(f"[{now()}] {label}: {len(done)} on disk, target {top}", flush=True)
    if not tasks:
        print("nothing to do")
        return 0
    print(f"[{now()}] {len(tasks)} chunks, {args.workers} workers", flush=True)
    t0 = time.time()
    ctx = mp.get_context("fork")
    with ctx.Pool(args.workers, initializer=_init_worker) as pool:
        n_done = 0
        for label, start, end, recs in pool.imap_unordered(_work, tasks, chunksize=1):
            with jsonl_path(label).open("a") as fh:
                for r in recs:
                    fh.write(json.dumps(r, sort_keys=True) + "\n")
            n_done += 1
            full = sum(1 for r in recs if r.get("b_exists") and not r.get("aborted"))
            via = [r["index"] for r in recs if r.get("viable")]
            print(f"[{now()}] {n_done}/{len(tasks)} {label} {start}-{end}: {len(recs)} recs, "
                  f"{full} full counts, viable {via}  ({time.time() - t0:.0f}s)", flush=True)
    print(f"[{now()}] run finished in {time.time() - t0:.0f}s wall", flush=True)
    return 0


def _stats(xs: list[float]) -> dict:
    if not xs:
        return {"n": 0}
    return {"n": len(xs), "avg": round(statistics.fmean(xs), 4), "median": round(statistics.median(xs), 4),
            "max": round(max(xs), 4), "sum": round(sum(xs), 2)}


def summarize(label: str, run: dict, rows: list[dict]) -> dict:
    rows = sorted(rows, key=lambda r: r["index"])
    idx = [r["index"] for r in rows]
    assert idx == list(range(1, len(rows) + 1)), f"{label}: gaps in the census"
    last = run["last_published"]
    withb = [r for r in rows if r["b_exists"]]
    full = [r for r in withb if not r["aborted"]]
    prime = [r for r in full if r["n_prime"]]
    viable = [r for r in prime if r["viable"]]
    length_only = [r for r in prime if r["n_bits_gt_p_bits"] and not r["mov_degree_le_1023"] and not r["anomalous"]]
    pub_ok = {}
    for i, name in run["published"].items():
        if i > len(rows):
            pub_ok[name] = {"index": i, "beyond_enumerated_range": True}
            continue
        r = rows[i - 1]
        pub_ok[name] = {"index": i, "seed_matches": r["seed"] == run["published_seed"][name],
                        "b_matches_principal_root": r.get("b") == hex(run["published_b"][name]),
                        "b_matches_other_root": r.get("b_other") == hex(run["published_b"][name]),
                        "n_matches": r.get("n") == str(run["published_n"][name]), "viable": r.get("viable")}
    sea = [r["sea_cpu_s"] for r in withb]
    return {
        "run": label, "srand48": run["srand48"], "when_utc": run["when_utc"], "p": hex(run["p"]),
        "p_bits": run["p_bits"], "p_mod_4": run["p_mod_4"], "max_index": len(rows),
        "last_published_index": last, "published": {str(k): v for k, v in sorted(run["published"].items())},
        "published_check": pub_ok,
        "counts": {"candidates": len(rows), "b_exists": len(withb), "no_b": len(rows) - len(withb),
                   "aborted": len(withb) - len(full), "full_counts": len(full), "prime_order": len(prime),
                   "viable": len(viable), "prime_excluded_by_length_only": len(length_only),
                   "mov_degree_le_1023_among_prime": sum(1 for r in prime if r["mov_degree_le_1023"]),
                   "anomalous_among_full": sum(1 for r in full if r["anomalous"]),
                   "other_root_prime_among_full": sum(1 for r in full if r["other_root_order_prime"]),
                   "both_roots_prime": sum(1 for r in prime if r["other_root_order_prime"])},
        "viable_to_last_published": [r["index"] for r in viable if r["index"] <= last],
        "viable_after_last_published": [r["index"] for r in viable if r["index"] > last],
        "prime_excluded_by_length_only": [r["index"] for r in length_only if r["index"] <= last],
        "prime_excluded_by_length_only_after_last_published": [r["index"] for r in length_only if r["index"] > last],
        "prime_order_all": [r["index"] for r in prime],
        "length_rule_discriminators": [r["index"] for r in prime if int(r["trace"]) < 0 and r["n_gt_p"]
                                       and not r["n_bits_gt_p_bits"]],
        "timing": {
            "sea_cpu_s_per_candidate_with_b": _stats(sea),
            "sea_cpu_s_per_candidate_all": round(sum(sea) / len(rows), 5) if rows else None,
            "early_abort_only_cpu_s": _stats([r["sea_cpu_s"] for r in withb if r["aborted"]]),
            "full_count_cpu_s": _stats([r["sea_cpu_s"] for r in full]),
            "isprime_cpu_s": _stats([r["isprime_cpu_s"] for r in full]),
            "total_sea_cpu_s": round(sum(sea), 1),
            "projected_10000_candidates_cpu_s": round(10000 * sum(sea) / len(rows), 1) if rows else None,
        },
    }


def cmd_finalize(args) -> int:
    runs = load_runs()
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {"generated_utc": now(), "files": {}, "inputs": {}}
    for label in RUN_ORDER:
        path = jsonl_path(label)
        rows = read_jsonl(path)
        if not rows:
            print(f"{label}: no data")
            continue
        byidx = {}
        for r in rows:                      # de-duplicate (a resumed chunk can re-emit), keep first
            byidx.setdefault(r["index"], r)
        rows = [byidx[i] for i in sorted(byidx)]
        path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
        s = summarize(label, runs[label], rows)
        s["generated_utc"] = now()
        sp = OUT / f"run_{label}.json"
        sp.write_text(json.dumps(s, indent=1) + "\n")
        print(f"{label}: {s['counts']}")
        print(f"   viable<=last {s['viable_to_last_published']}; length-only {s['prime_excluded_by_length_only']};"
              f" viable>last {s['viable_after_last_published']}")
    for path in sorted(OUT.iterdir()):
        if path.name != "MANIFEST.json" and path.is_file():
            manifest["files"][path.name] = {"sha256": sha256_file(path), "bytes": path.stat().st_size}
    for path in (PARAMS, CROSSCHECK, ROOT / "seeds" / "runs.py", Path(__file__).resolve()):
        manifest["inputs"][str(path.relative_to(ROOT))] = sha256_file(path)
    try:
        import subprocess
        manifest["git_head"] = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                                              text=True).stdout.strip()
    except Exception:
        manifest["git_head"] = None
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    print(f"wrote {OUT / 'MANIFEST.json'}")
    return 0


def compare_expected(summaries: dict[str, dict]) -> list[str]:
    """Return a list of disagreements with PROPOSAL Appendix A (empty = exact reproduction)."""
    bad = []
    for key, per_run in EXPECTED.items():
        for label, want in per_run.items():
            s = summaries.get(label)
            if s is None:
                bad.append(f"{label}: no summary")
                continue
            got = s[key]
            if key == "viable_after_last_published":
                # App. A / brief lists extend only to the enumerated limit; compare within our range
                got = [i for i in got if i <= s["max_index"]]
                want = [i for i in want if i <= s["max_index"]]
            if got != want:
                bad.append(f"{label}.{key}: got {got}, expected {want}")
    return bad


def cmd_check(args) -> int:
    summaries = {}
    for label in RUN_ORDER:
        sp = OUT / f"run_{label}.json"
        if sp.exists():
            summaries[label] = json.loads(sp.read_text())
    bad = compare_expected(summaries)
    for label, s in summaries.items():
        for name, chk in s["published_check"].items():
            if chk.get("beyond_enumerated_range"):
                bad.append(f"{label}: published curve {name} at index {chk['index']} beyond enumerated range")
                continue
            if not (chk["seed_matches"] and chk["n_matches"] and chk["viable"]
                    and (chk["b_matches_principal_root"] or chk["b_matches_other_root"])):
                bad.append(f"{label}: published curve {name} not reproduced: {chk}")
    if bad:
        print("DISAGREEMENTS:")
        for b in bad:
            print("  " + b)
        return 1
    n_runs = len(summaries)
    print(f"all {n_runs} run summaries agree with PROPOSAL Appendix A on viable / length-only / after-last lists;"
          " every published curve reproduced (seed, b up to root, n)")
    return 0


def cmd_audit(args) -> int:
    """Early-abort soundness: recount a sample of aborted curves with ellcard (no abort);
    a false abort is one whose true order is prime."""
    import random
    runs = load_runs()
    per_run = {"prime192": 60, "prime239": 50, "P-256": 50, "P-224": 50, "P-384": 15, "P-521": 6}
    if args.sample:
        tot = sum(per_run.values())
        per_run = {k: max(1, round(v * args.sample / tot)) for k, v in per_run.items()}
    rng = random.Random(0x5EA_AB0_27)      # fixed: the sample is reproducible
    tasks = []
    for label in RUN_ORDER:
        rows = [r for r in read_jsonl(jsonl_path(label)) if r.get("b_exists") and r.get("aborted")]
        rows.sort(key=lambda r: r["index"])
        pick = rng.sample(rows, min(per_run[label], len(rows)))
        tasks += [(label, r["index"], runs[label]["p"], int(r["b"], 16)) for r in pick]
    print(f"[{now()}] auditing {len(tasks)} aborted curves with ellcard, {args.workers} workers", flush=True)
    out_path = P1 / "audit.jsonl"
    done = {(r["run"], r["index"]) for r in read_jsonl(out_path)}
    tasks = [t for t in tasks if (t[0], t[1]) not in done]
    t0 = time.time()
    ctx = mp.get_context("fork")
    with ctx.Pool(args.workers, initializer=_init_worker) as pool:
        for i, rec in enumerate(pool.imap_unordered(_recount, tasks, chunksize=1), 1):
            with out_path.open("a") as fh:
                fh.write(json.dumps(rec, sort_keys=True) + "\n")
            print(f"[{now()}] {i}/{len(tasks)} {rec['run']} {rec['index']} factor {rec['smallest_factor_lt_1e4']}"
                  f" prime={rec['order_prime']} {rec['ellcard_cpu_s']}s", flush=True)
    recs = read_jsonl(out_path)
    by = {}
    for r in recs:
        by.setdefault(r["run"], []).append(r)
    summary = {"generated_utc": now(), "sample_rng_seed": "0x5EAAB027", "n_recounted": len(recs),
               "false_aborts": sum(1 for r in recs if r["false_abort"]),
               "per_run": {k: {"n": len(v), "false_aborts": sum(1 for r in v if r["false_abort"]),
                               "ellcard_cpu_s": _stats([r["ellcard_cpu_s"] for r in v]),
                               "smallest_factors": sorted({r["smallest_factor_lt_1e4"] for r in v},
                                                          key=lambda x: (x is None, x))}
                           for k, v in sorted(by.items())},
               "wall_s": round(time.time() - t0, 1)}
    (P1 / "audit.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    return 0 if summary["false_aborts"] == 0 else 1


def cmd_bench(args) -> int:
    rows = {}
    for label in RUN_ORDER:
        sp = OUT / f"run_{label}.json"
        if sp.exists():
            s = json.loads(sp.read_text())
            rows[label] = {"bits": s["p_bits"], "candidates": s["max_index"], **s["timing"],
                           "share_with_b": round(s["counts"]["b_exists"] / s["max_index"], 4),
                           "share_full_among_b": round(s["counts"]["full_counts"] / max(1, s["counts"]["b_exists"]), 4)}
    audit = json.loads((P1 / "audit.json").read_text()) if (P1 / "audit.json").exists() else None
    out = {"generated_utc": now(), "note": "CPU seconds (time.process_time) per PARI call in one worker process; "
           "'full_count' = ellsea(E,1) calls that did not abort (they return the full order); 'ellcard' = the "
           "audit's plain full counts", "per_run": rows,
           "ellcard_from_audit": {k: v["ellcard_cpu_s"] for k, v in audit["per_run"].items()} if audit else None}
    from curves.pari_env import info
    out["pari"] = info()
    (P1 / "benchmarks.json").write_text(json.dumps(out, indent=1) + "\n")
    print(f"{'run':9} {'bits':>4} {'cands':>5} {'b%':>5} {'full%':>6} {'cpu/cand':>9} {'abort avg':>9} "
          f"{'full avg':>8} {'full med':>8} {'full max':>8} {'proj 10k (CPU-min)':>18}")
    for k, r in rows.items():
        print(f"{k:9} {r['bits']:4d} {r['candidates']:5d} {100*r['share_with_b']:5.1f} {100*r['share_full_among_b']:6.1f} "
              f"{r['sea_cpu_s_per_candidate_all']:9.4f} {r['early_abort_only_cpu_s'].get('avg', 0):9.4f} "
              f"{r['full_count_cpu_s'].get('avg', 0):8.2f} {r['full_count_cpu_s'].get('median', 0):8.2f} "
              f"{r['full_count_cpu_s'].get('max', 0):8.2f} {r['projected_10000_candidates_cpu_s']/60:18.1f}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--workers", type=int, default=2)
    r.add_argument("--runs", nargs="*", choices=RUN_ORDER)
    r.add_argument("--max-index", nargs="*", metavar="LABEL=N")
    sub.add_parser("finalize")
    sub.add_parser("check")
    a = sub.add_parser("audit")
    a.add_argument("--workers", type=int, default=2)
    a.add_argument("--sample", type=int, default=0, help="total sample size (default 231, >= 200)")
    sub.add_parser("bench")
    args = ap.parse_args(argv)
    if args.workers if hasattr(args, "workers") else 0:
        if args.workers > 2:
            raise SystemExit("at most 2 worker processes on the shared machine")
    return {"run": cmd_run, "finalize": cmd_finalize, "check": cmd_check, "audit": cmd_audit,
            "bench": cmd_bench}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
