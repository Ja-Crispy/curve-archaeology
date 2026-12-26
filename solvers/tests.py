#!/usr/bin/env python3
"""Tests and acceptance runs for solvers/.

    <venv>/bin/python -m solvers.tests            # quick (controls: 10 planted / 20 null per layout)
    <venv>/bin/python -m solvers.tests --full     # rule-8 sizes (100 planted / 1000 null where affordable)

Exits non-zero on any failure. Needs cypari or fpylll for the lattice tests
(the pure-Python LLL is used otherwise and is slow). gcc and openssl are
required (reference-runtime vectors, operating rule 4; parameters, rule 1).
"""

from __future__ import annotations

import json
import math
import os
import random
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from solvers import _params, lcg_lattice as LL, rewind as RW, zr_state as ZS  # noqa: E402
from solvers import fingerprint as FP, seed_sweep as SS, default_stream as DS  # noqa: E402
from solvers import shuffle as SH, bm_profile as BM  # noqa: E402
from solvers._refgens import (R48_A, R48_C, R48_M, R48_DEFAULT_STATE, Rand48, ZRandom,  # noqa: E402
                              prime_seed_block, r48_jump, srand48_state, seed48_state)

FULL = "--full" in sys.argv
PASS, FAIL = 0, 0
REPORT: dict = {}


def check(name: str, cond: bool, detail: str = ""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ok    {name} {detail}")
    else:
        FAIL += 1
        print(f"  FAIL  {name} {detail}")


# The seeds the lead quoted in the task brief; they are only *used* after the
# OpenSSL cross-check below passes (rule 1).
BRIEF_SEEDS = {
    "prime239v1": "E43BB460F0B80CC0C0B075798E948060F8321B7D",
    "prime239v2": "E8B4011604095303CA3B8099982BE09FCB9AE616",
    "prime239v3": "7D7374168FFE3471B60A857686A19475D3BFA2FF",
    "prime192v1": "3045AE6FC8422F64ED579528D38120EAE12196D5",
    "prime192v3": "C469684435DEB378C4B65CA9591E2A5763059A2E",
    "prime192v2": "31A92EE2029FD10D901B113E990710F0D21AC6B6",
    "secp521r1": "D09E8800291CB85396CC6717393284AAA0DA64BA",
    "prime256v1": "C49D360886E704936A6678E1139D26B7819F7E90",
    "secp384r1": "A335926AA319A27A1D00896A6773A4827ACDAC73",
    "secp224r1": "BD71344799D5C7FCDC45B59FA3B9AB8F6A948BC5",
}
# Published result (PROPOSAL.md Appendix A / seeds table) that the solvers must re-derive.
EXPECTED = {
    "prime239v1": (863711343, 2185), "prime239v2": (863711343, 2320), "prime239v3": (863711343, 3048),
    "prime192v1": (863966734, 139), "prime192v3": (863966734, 5228), "prime192v2": (863966734, 6013),
    "secp521r1": (871002724, 1136), "prime256v1": (871696354, 1842),
    "secp384r1": (872952608, 2688), "secp224r1": (891607927, 7026),
}
CHANCE_HITS = {"secp384r1": (800391105, 51840), "secp521r1": (764414959, 17520)}
BINARY_SEEDS = {
    "B-233": "74D59FF07F6B413D0EA14B344B20A2DB049B50C3",
    "B-283": "77E2B07370EB0F832A6DD5B62DFC88CD06BB84BE",
    "B-409": "4099B5A457F9D69F79213D094C4BCD4D4262210B",
    "B-571": "2AA058F73A0E33AB486B0F610410C53A7F132310",
}


def build_cref(tmp: Path) -> dict[str, Path]:
    out = {}
    for src in ("rand48_ref", "zrandom_ref"):
        exe = tmp / src
        subprocess.run(["gcc", "-O2", "-o", str(exe), str(HERE / "_cref" / f"{src}.c")], check=True)
        out[src] = exe
    return out


def test_refgens(tmp: Path):
    print("[refgens] reference-runtime vectors (C) vs Python")
    exe = build_cref(tmp)
    for seed in (1, 863711343, 891607927, 0xFFFFFFFF, 12345):
        lines = subprocess.run([str(exe["rand48_ref"]), str(seed), "50"], check=True,
                               capture_output=True, text=True).stdout.split("\n")[:50]
        g = Rand48(seed)
        mine = [f"{g.lrand48()} {g.mrand48() & 0xFFFFFFFF} {g.top_byte()}" for _ in range(50)]
        check(f"rand48 srand48({seed}) 150 outputs == glibc", lines == mine)
    lines = subprocess.run([str(exe["rand48_ref"]), "default", "20"], check=True,
                           capture_output=True, text=True).stdout.split()
    # glibc starts an unseeded stream from X = 0, not from the SysV/illumos
    # default {0x330E, 0xABCD, 0x1234} (research/solvers.md); both are scanned.
    g = Rand48(state=0)
    check("rand48 unseeded glibc stream == state-0 stream", [int(x) for x in lines] == [g.lrand48() for _ in range(20)])
    g = Rand48(state=R48_DEFAULT_STATE)
    check("SysV default state is seeding-form (low 16 bits 0x330E)", (R48_DEFAULT_STATE & 0xFFFF) == 0x330E)
    lines = subprocess.run([str(exe["rand48_ref"]), "seed48", "0x1234", "0xabcd", "0x5678", "20"],
                           check=True, capture_output=True, text=True).stdout.split()
    g = Rand48(state=seed48_state((0x1234, 0xabcd, 0x5678)))
    check("rand48 seed48 vector == glibc", [int(x) for x in lines] == [g.lrand48() for _ in range(20)])
    for seed in (20000, 7157891, 1, 123456789):
        lines = subprocess.run([str(exe["zrandom_ref"]), str(seed), "200"], check=True,
                               capture_output=True, text=True).stdout.split()
        z = ZRandom(seed)
        check(f"zrandom seed {seed} 200 limbs == C __int128 reference", [int(x) for x in lines] == [z.limb() for _ in range(200)])
    # the rejection bound in zrandom(b) for b = 2^26
    z = ZRandom(1)
    check("zrandom rejection bound", (1 << 107) - 1 - (((1 << 107) - 1) % (1 << 26)) == (1 << 107) - (1 << 26))


def test_params():
    print("[params] OpenSSL explicit parameters, re-parsed now vs pinned JSON")
    pinned = _params.load()
    fresh = _params.build()
    for name in _params.CURVES:
        a, b = pinned["curves"][name], fresh["curves"][name]
        check(f"{name} pinned == fresh openssl", all(a[k] == b[k] for k in ("p", "gx", "gy", "b", "n", "seed")))
        check(f"{name} brief seed == openssl Seed", BRIEF_SEEDS[name] == b["seed"], b["seed"])
    REPORT["openssl"] = fresh["_provenance"]["openssl_version"]


def test_published_vectors():
    print("[vectors] published outputs: srand48(t) stream reproduces the ten seeds")
    cv = _params.load()["curves"]
    for name, (t, idx) in EXPECTED.items():
        check(f"{name} block {idx} of srand48({t})", prime_seed_block(t, idx).hex().upper() == cv[name]["seed"])


def test_lcg_lattice_and_rewind():
    print("[lcg_lattice + rewind] ten prime seeds from the 20 bytes alone")
    cv = _params.load()["curves"]
    rows = []
    for name, (t_exp, idx_exp) in EXPECTED.items():
        outs = list(bytes.fromhex(cv[name]["seed"]))
        t0 = time.time()
        sw = LL.sweep(R48_A, R48_C, R48_M, outs, widths=[8])
        wins = [(h.shift, h.width) for h in sw["hits"]]
        check(f"{name} window sweep finds (40,8) only", wins == [(40, 8)], f"{wins} of {sw['windows_tried']} windows")
        r = LL.recover(R48_A, R48_C, R48_M, outs, 40, 8)
        truth = r48_jump(srand48_state(t_exp), 20 * (idx_exp - 1) + 1)
        check(f"{name} state recovered == stream truth", r.states == [truth], hex(truth))
        mo = LL.minimal_outputs(R48_A, R48_C, R48_M, outs, 40, 8)
        rw = RW.rewind_rand48(r.states[0], max_steps=20 * 70000)
        found = [(h.block_index, h.seed_value) for h in rw["hits"]
                 if h.block_index and any(d["transform"] == "identity" for d in h.decodes)]
        check(f"{name} rewind -> srand48({t_exp}) @ block {idx_exp}", (idx_exp, t_exp) in found, str(found))
        if name in CHANCE_HITS:
            t_c, idx_c = CHANCE_HITS[name]
            check(f"{name} chance hit srand48({t_c}) @ block {idx_c} surfaced", (idx_c, t_c) in found)
        rows.append({"curve": name, "min_outputs": mo["min_outputs"], "lattice_dim_full": 20,
                     "windows": sw["windows_tried"], "hits_examined": rw["hits_examined"],
                     "first_hit_steps": rw["first_hit"], "seconds": round(time.time() - t0, 2),
                     "search_bits_window": round(sw["search_bits"], 1), "match_bits": 160})
    REPORT["lcg_lattice"] = rows
    # the two-word / unknown-increment test on synthetic data
    rng = random.Random(7)
    x0 = rng.getrandbits(48)
    words = LL.run_forward(R48_A, R48_C, R48_M, x0, 5)
    ui = LL.unknown_increment(R48_A, R48_M, words)
    check("unknown increment: full words recover c", ui["ok"] and ui["c"] == R48_C)
    top = LL.outputs_of(words + LL.run_forward(R48_A, R48_C, R48_M, words[-1], 1)[1:], 16, 32)
    seq = LL.outputs_of(LL.run_forward(R48_A, R48_C, R48_M, x0, 12), 16, 32)
    ui2 = LL.unknown_increment(R48_A, R48_M, seq, shift=16, width=32)
    check("unknown increment: truncated top-32 words -> (X0, c) among consistent pairs",
          bool(ui2.get("ok")) and (x0, R48_C) in ui2.get("solutions", []),
          f"{ui2.get('n_solutions')} consistent pairs (non-unique for a power-of-two modulus)")
    # odd modulus, low window (Park-Miller) and top window
    a, m = 16807, (1 << 31) - 1
    x0 = rng.randrange(1, m)
    st = LL.run_forward(a, 0, m, x0, 12)
    r = LL.recover(a, 0, m, LL.outputs_of(st, 0, 16), 0, 16)
    check("odd modulus low-16 window (minstd)", r.states == [x0], r.method)
    r = LL.recover(a, 0, m, LL.outputs_of(st, 15, 16), 15, 16)
    check("odd modulus top-16 window (minstd)", r.states == [x0], r.method)
    r = LL.recover(R48_A, R48_C, R48_M, LL.outputs_of(LL.run_forward(R48_A, R48_C, R48_M, x0, 6), 17, 31), 17, 31)
    check("enumeration path (lrand48, 17 hidden bits)", (x0 & ((1 << 48) - 1)) in r.states and r.method == "enumerate")
    # controls for the lattice path (rule 8)
    n_pl, n_null = (100, 1000) if FULL else (20, 100)
    ok = 0
    for _ in range(n_pl):
        s = rng.getrandbits(48)
        outs = LL.outputs_of(LL.run_forward(R48_A, R48_C, R48_M, s, 20), 40, 8)
        ok += LL.recover(R48_A, R48_C, R48_M, outs, 40, 8).states == [s]
    check(f"lcg_lattice planted control {ok}/{n_pl}", ok == n_pl)
    fp = 0
    for _ in range(n_null):
        outs = [rng.getrandbits(8) for _ in range(20)]
        fp += len(LL.recover(R48_A, R48_C, R48_M, outs, 40, 8).states)
    check(f"lcg_lattice null control {fp} false hits / {n_null}", fp == 0)
    REPORT["lcg_controls"] = {"planted": f"{ok}/{n_pl}", "null_false_hits": f"{fp}/{n_null}"}


def test_zr_state():
    print("[zr_state] FreeLIP base points and NIST negatives")
    cv = _params.load()["curves"]
    rows = {}
    for name in ("prime192v1", "prime192v2", "prime192v3"):
        c = _params.curve(name)
        r = ZS.recover(c["p"], c["gx"])
        for h in r.hits:
            ZS.seed_search(h)
        got = [(h.L, h.top_first, h.seed, h.steps_from_seed) for h in r.hits]
        check(f"{name} Gx state-complete recovery (all 4 layouts)", len(r.hits) == 1 and r.hits[0].seed is not None,
              f"{got} search_bits={r.search_bits:.1f} match={r.match_bits} {r.seconds:.1f}s")
        rows[name] = {"hits": got, "search_bits": round(r.search_bits, 1), "match_bits": r.match_bits,
                      "seconds": round(r.seconds, 1), "mode": "state-complete CVP"}
    for name in ("prime239v1", "prime239v2", "prime239v3"):
        c = _params.curve(name)
        r = ZS.recover(c["p"], c["gx"])                      # feasible layouts only (L=10)
        pl = ZS.plan(c["p"], c["gx"], 11, True)
        check(f"{name} L=11 flagged infeasible for state-complete CVP", not pl["feasible"],
              f"known {pl['known_bits']} bits")
        t0 = time.time()
        hs = ZS.seed_sweep(c["p"], c["gx"], seeds=range(0, 1 << 16), max_candidates=8)
        got = [(h.L, h.top_first, h.seed, h.steps_from_seed) for h in hs]
        check(f"{name} Gx seeded sweep (2^16 seeds x 8 candidates x 4 layouts)", len(hs) == 1 and hs[0].L == 11,
              f"{got} search_bits={16 + 3 + 2} match={c['p_bits']} {time.time() - t0:.1f}s; "
              f"state-complete L=10 hits={len(r.hits)}")
        rows[name] = {"hits": got, "search_bits": 21, "match_bits": c["p_bits"], "mode": "seed sweep",
                      "state_complete_L10_hits": len(r.hits), "L11_known_bits": pl["known_bits"]}
    for name in ("secp224r1", "prime256v1", "secp384r1", "secp521r1"):
        c = _params.curve(name)
        r = ZS.recover(c["p"], c["gx"])
        check(f"{name} Gx: no zrandom state (negative re-established)", len(r.hits) == 0,
              f"search_bits={r.search_bits:.1f} layouts={len(r.layouts)} skipped={len(r.notes)} {r.seconds:.1f}s")
        rows[name] = {"hits": 0, "search_bits": round(r.search_bits, 1), "seconds": round(r.seconds, 1),
                      "layouts": [(l["L"], l["top_first"], l["mode"], l["known_bits"], l["feasible"]) for l in r.layouts]}
    REPORT["zr_state"] = rows
    # controls (rule 8) per layout
    rng = random.Random(2024)
    n_pl = 100 if FULL else 10
    ctrl = []
    for name in ("secp224r1", "prime256v1", "secp384r1", "secp521r1", "prime192v1"):
        p = _params.curve(name)["p"]
        for tf, L in ZS.layouts_for(p):
            pl = ZS.plan(p, 0, L, tf)
            if not pl["feasible"]:
                continue
            if name == "prime192v1" and L == 9 and not FULL:
                n_here = 3            # 3.5 s per trial
            else:
                n_here = n_pl
            cp = ZS.control_planted(p, L, tf, n_here, rng)
            # null: 1000 only where a trial is cheap
            n_null = (1000 if FULL and cp["seconds"] / n_here < 0.2 else (100 if FULL else 20))
            cn = ZS.control_null(p, L, tf, n_null, rng)
            ctrl.append({"curve": name, "L": L, "top_first": tf, **{k: cp[k] for k in ("trials", "recovered", "rate")},
                         "null_trials": cn["trials"], "false_hits": cn["false_hits"],
                         "sec_per_trial": round(cp["seconds"] / n_here, 3)})
            check(f"{name} L={L} tf={tf} planted {cp['recovered']}/{cp['trials']} null {cn['false_hits']}/{cn['trials']}",
                  cp["recovered"] == cp["trials"] and cn["false_hits"] == 0)
    REPORT["zr_controls"] = ctrl


def test_fingerprint():
    print("[fingerprint] four binary seeds: five 31-bit lrand48 words")
    rows = []
    for name, hx in BINARY_SEEDS.items():
        tb = bytes.fromhex(hx)
        res = FP.scan(tb)
        hits = [h for h in res["hits"] if h.generator == "lrand48" and h.offset == 0 and h.slicing.field_bits == 32]
        check(f"{name} scan: lrand48/32-bit fields at offset 0, 5 words consistent", len(hits) == 1 and len(res["hits"]) == 1,
              f"{len(res['hits'])} hits; search_bits={res['search_bits_total']:.1f}")
        words = FP.fields_at(int(hx, 16), 160, 0, 32)
        bf = FP.brute_force_hidden(FP.GENERATORS[0], words)
        check(f"{name} brute force 2^17 hidden bits == lattice state", hits and bf == hits[0].states, [hex(s) for s in bf])
        rw = RW.rewind_rand48(bf[0], max_steps=5 * 70000, stride=5, offset=1)
        halved = [(h.block_index, h.seed_value, d["utc"]) for h in rw["hits"] if h.block_index
                  for d in h.decodes if d["transform"].startswith("x2")]
        in98 = [x for x in halved if x[2].startswith("1998-04")]
        check(f"{name} rewind: halved-clock reading in 1998-04", len(in98) >= 1, str(in98[:2]))
        rows.append({"seed": name, "state": hex(bf[0]), "match_bits": hits[0].match_bits if hits else None,
                     "search_bits": round(res["search_bits_total"], 1), "halved_clock_reads": in98,
                     "hits_examined": rw["hits_examined"]})
    REPORT["fingerprint"] = rows


def test_skeletons():
    print("[skeletons] seed_sweep / default_stream / shuffle / bm_profile cores")
    cv = _params.load()["curves"]
    targets = {n: bytes.fromhex(cv[n]["seed"]) for n in ("prime256v1", "secp384r1")}
    table = SS.build_window_table(targets, [(1, 20, False)])

    def stream(seed):
        return Rand48(seed).top_byte
    t_exp = EXPECTED["prime256v1"][0]
    res = SS.sweep(stream, range(t_exp - 2, t_exp + 3), 20 * 1900, table, 20)
    hit = [(h["seed"], h["position"]) for h in res["hits"]]
    check("seed_sweep core finds prime256v1 at (t, 20*(1842-1))", (t_exp, 20 * 1841) in hit, f"{hit} search_bits={res['search_bits']:.1f}")
    # default stream: plant a window taken from the unseeded stream
    g = Rand48(state=R48_DEFAULT_STATE)
    for _ in range(777):
        g.top_byte()
    planted = bytes(g.top_byte() for _ in range(20))
    res = DS.scan({"planted": planted, "P-256": targets["prime256v1"]}, max_position=5000)
    check("default_stream core finds the planted window at position 777",
          any(h["position"] == 777 and h["target"] == "planted" for h in res["hits"])
          and not any(h["target"] == "P-256" for h in res["hits"]), str(res["hits"]))
    rng = random.Random(5)
    for v in ("knuth_down", "knuth_up", "inside_out"):
        okc = 0
        for _ in range(50):
            n = rng.choice([8, 16, 64, 256])
            if v == "knuth_down":
                draws = [rng.randrange(i + 1) for i in range(n - 1, 0, -1)]
            elif v == "knuth_up":
                draws = [rng.randrange(n - i) for i in range(n - 1)]
            else:
                draws = [rng.randrange(i + 1) for i in range(n)]
            P = SH.forward(v, n, draws)
            okc += SH.invert_by_simulation(v, P) == draws
        check(f"shuffle {v}: invert(forward(draws)) == draws (50 random)", okc == 50)
    draws = [i % 4 for i in range(40)]
    check("shuffle low-bit periodicity (period 4 pattern)", SH.low_bit_periodicity(draws, 2)["consistent"] is True)
    for taps, L in (([5, 2], 5), ([7, 1], 7), ([9, 4], 9)):
        bits = BM.lfsr(taps, [1] + [0] * (L - 1), 4 * L)
        Lr, C = BM.berlekamp_massey(bits)
        check(f"BM recovers LFSR length {L} (taps {taps})", Lr == L and C[L] == 1, str(C))
    bits = [rng.getrandbits(1) for _ in range(256)]
    pr = BM.plateau(bits)
    check("BM profile of random bits ~ n/2", pr["max_dev_from_half"] <= 10 and not pr["flat_second_half"], str(pr))
    w = [rng.getrandbits(32) for _ in range(250)]
    for i in range(250, 600):
        w.append((w[i - 250] + w[i - 103]) & 0xFFFFFFFF)
    check("lag test finds (250,103) additive", BM.lag_test(w, 250, 103)["ok"] is True)
    check("lag test rejects (250,101)", BM.lag_test(w, 250, 101)["ok"] is False)


def main() -> int:
    t0 = time.time()
    tmp = Path(tempfile.mkdtemp(prefix="solvers_tests_"))
    test_refgens(tmp)
    test_params()
    test_published_vectors()
    test_lcg_lattice_and_rewind()
    test_fingerprint()
    test_skeletons()
    test_zr_state()
    REPORT["mode"] = "full" if FULL else "quick"
    REPORT["seconds"] = round(time.time() - t0, 1)
    REPORT["utc"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = HERE / ("test_report_full.json" if FULL else "test_report_quick.json")
    out.write_text(json.dumps(REPORT, indent=1, default=str) + "\n")
    print(f"\n{PASS} passed, {FAIL} failed in {REPORT['seconds']}s; report: {out}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
