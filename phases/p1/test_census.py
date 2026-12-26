#!/usr/bin/env python3
"""Tests for phases/p1/census.py.   Run:  python3 phases/p1/test_census.py   (exit 1 on failure)

Pure-Python checks always run (seed stream, c, b, MOV degree, twist-order formula, the expected
lists' arithmetic). PARI-backed checks (a tiny census run in a temp dir, resume idempotence, the
twist-order formula against ellcard) run only when cypari imports; the frozen-census comparison
with PROPOSAL Appendix A runs only when data/candidates/run_*.json exist.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import phases.p1.census as census  # noqa: E402
from x962.prime import hash_seed, verify_seed  # noqa: E402

FAILS = []


def check(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def have_pari() -> bool:
    try:
        import cypari  # noqa: F401
        return True
    except Exception:
        return False


def main() -> int:
    runs = census.load_runs()
    check(set(runs) == set(census.RUN_ORDER), "six prime runs loaded, cross-checks 'agree'")

    # 1. the stream hits every published SEED at its index, and b follows (x962 1998 reading)
    for label, run in runs.items():
        for idx, name in run["published"].items():
            seed = census.seed_at(run["srand48"], idx)
            check(seed.hex().upper() == run["published_seed"][name], f"{label} block {idx} == SEED({name})")
            bc = census.b_candidates(seed, run["p"])
            check(bc is not None and run["published_b"][name] in bc, f"{name}: published b is one of the two roots")
            check(verify_seed(seed, run["p"], run["published_b"][name]), f"{name}: c b^2 == -27 (mod p)")
            # published n passes every acceptance field the census records
            n = run["published_n"][name]
            check(census.mov_degree(run["p"], n) is None, f"{name}: no MOV degree <= 1023")
            check(n.bit_length() <= run["p_bits"], f"{name}: bitlen(n) <= bitlen(p)")
            check(n != run["p"], f"{name}: not anomalous")
        # seed_at agrees with sequential generation
        g = census.Rand48(seed=run["srand48"])
        seq = [g.bytes(20) for _ in range(50)]
        check(all(census.seed_at(run["srand48"], i + 1) == seq[i] for i in range(50)),
              f"{label}: jump == sequential stream for blocks 1..50")

    # 2. hash_seed/c: the published c of P-224 (FIPS 186-2 prints c) matches
    nist = json.loads((ROOT / "data" / "params" / "nist_prime.json").read_text())["fips186-2"]
    for name, label in (("P-224", "P-224"), ("P-256", "P-256"), ("P-384", "P-384"), ("P-521", "P-521"), ("P-192", "prime192")):
        if "c" in nist[name]:
            run = runs[label]
            idx = [i for i, nm in run["published"].items()
                   if run["published_seed"][nm] == nist[name]["seed"]["hex"][2:].upper()]
            check(len(idx) == 1, f"{name}: FIPS seed found in run table")
            if idx:
                c = hash_seed(census.seed_at(run["srand48"], idx[0]), run["p_bits"])
                check(c == int(nist[name]["c"]["hex"], 16), f"{name}: c == FIPS 186-2 printed c")

    # 3. twist-order formula
    p3 = runs["prime192"]["p"]
    check(census.other_root_order(p3, 5) == 2 * p3 + 2 - 5 and runs["prime192"]["p_mod_4"] == 3,
          "other_root_order: p == 3 mod 4 gives 2p+2-n")
    p1 = runs["P-224"]["p"]
    check(census.other_root_order(p1, 5) == 5 and runs["P-224"]["p_mod_4"] == 1,
          "other_root_order: p == 1 mod 4 gives n (isomorphic curves)")
    check(census.mov_degree(2, 7) == 3 and census.mov_degree(3, 7) == 6 and census.mov_degree(7, 3) == 1,
          "mov_degree small cases")

    # 4. expected lists are self-consistent with the proposal's counts
    E = census.EXPECTED
    check(sum(len(v) for v in E["viable_to_last_published"].values()) == 21, "21 viable to last published")
    check(sum(len(v) for v in E["prime_excluded_by_length_only"].values()) == 17, "17 excluded by length only")
    for key, d in E.items():
        for label, v in d.items():
            check(v == sorted(v) and len(set(v)) == len(v), f"EXPECTED[{key}][{label}] sorted, unique")
            if key != "viable_after_last_published" and v:
                check(max(v) <= runs[label]["last_published"], f"EXPECTED[{key}][{label}] <= last published")
    for label, run in runs.items():
        check(all(i in E["viable_to_last_published"][label] for i in run["published"]),
              f"{label}: published indices are in the viable list")

    # 5. PARI-backed: tiny census in a temp dir, twice (resume must add nothing), with summaries
    if have_pari():
        with tempfile.TemporaryDirectory() as td:
            env = dict(os.environ, CA_CANDIDATES_DIR=td, CA_P1_DIR=td)
            cmd = [sys.executable, str(ROOT / "phases" / "p1" / "census.py")]
            r = subprocess.run(cmd + ["run", "--workers", "1", "--runs", "prime192", "--max-index", "prime192=140"],
                               env=env, capture_output=True, text=True)
            check(r.returncode == 0, "tiny census run exits 0")
            rows1 = census.read_jsonl(Path(td) / "prime192.jsonl")
            check(len(rows1) == 140, "140 records written")
            r = subprocess.run(cmd + ["run", "--workers", "1", "--runs", "prime192", "--max-index", "prime192=140"],
                               env=env, capture_output=True, text=True)
            rows2 = census.read_jsonl(Path(td) / "prime192.jsonl")
            check(len(rows2) == 140 and "nothing to do" in r.stdout, "resume adds nothing")
            r = subprocess.run(cmd + ["finalize"], env=env, capture_output=True, text=True)
            s = json.loads((Path(td) / "run_prime192.json").read_text())
            check(s["viable_to_last_published"] == [139] and s["counts"]["candidates"] == 140,
                  "summary: prime192v1 at 139 is the only viable candidate in 1..140")
            rec = next(r for r in rows2 if r["index"] == 139)
            check(rec["published"] == "prime192v1" and rec["n"] == str(runs["prime192"]["published_n"]["prime192v1"]),
                  "record 139: published name and n match OpenSSL")
            check(s["published_check"]["prime192v1"]["b_matches_principal_root"], "prime192v1 b is the principal root")
            check((Path(td) / "MANIFEST.json").exists(), "MANIFEST.json written")
            # twist-order formula against PARI on that curve
            from curves.pari_env import configure
            pari = configure()["pari"]
            p = runs["prime192"]["p"]
            b = int(rec["b"], 16)
            n_other = int(pari.ellcard(pari.ellinit([p - 3, (p - b) % p], p)))
            check(n_other == int(rec["other_root_order"]), "other_root_order == ellcard of the -b curve (prime192v1)")
    else:
        print("skip  PARI-backed checks (cypari not importable)")

    # 6. the frozen census, if present, reproduces PROPOSAL Appendix A
    summaries = {}
    for label in census.RUN_ORDER:
        sp = census.OUT / f"run_{label}.json"
        if sp.exists():
            summaries[label] = json.loads(sp.read_text())
    if len(summaries) == 6:
        bad = census.compare_expected(summaries)
        check(not bad, "frozen census == PROPOSAL Appendix A lists: " + ("; ".join(bad) if bad else "exact"))
        man = json.loads((census.OUT / "MANIFEST.json").read_text())
        for name, meta in man["files"].items():
            check(census.sha256_file(census.OUT / name) == meta["sha256"], f"MANIFEST sha256 of {name}")
    else:
        print(f"skip  frozen-census comparison ({len(summaries)}/6 summaries present)")

    print(f"\n{'PASS' if not FAILS else 'FAIL'}: {len(FAILS)} failures")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
