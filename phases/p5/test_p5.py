"""Phase 5 GOST tests.  Run:  python -m pytest phases/p5/test_p5.py -q
Fast tests use the chain from a forward run; the factoring tests need cypari (~1 min).
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))
from chain_recover import FIXED, find_chain, forward_levels, levels, recover_seed  # noqa: E402
from gens.core.gost import procedure_A  # noqa: E402

PARAMS = json.load(open(HERE / "gost_ec_params.json"))["param_sets"]
RFC4357_94 = json.load(open(HERE.parents[1] / "gens" / "vectors" / "gost_rfc4357.json"))["param_sets"]
CRYPTOPRO_C = int(next(s for s in PARAMS if s["name"] == "id-GostR3410-2001-CryptoPro-C-ParamSet")["p"], 16)


def test_params_crosschecked_against_two_sources():
    for s in PARAMS:
        assert s["crosscheck_std_curves"], s["name"]
        assert s["crosscheck_gost_engine"], s["name"]
    xchb = next(s for s in PARAMS if s["name"].endswith("XchB-ParamSet"))
    assert int(xchb["p"], 16) == CRYPTOPRO_C and xchb["b"] == "0x805a"


def test_forward_reproduction_cryptopro_c():
    p, q, _ = procedure_A(3, 0x123, 256, 32)
    assert p == CRYPTOPRO_C
    assert q == 0xD7D63BAB0617FEC577E2932E3DF9EFF5  # computed here; = the 128-bit factor of p-1 (see results/)
    chain, info = forward_levels(3, 0x123, 32, 256)
    assert chain[0] == CRYPTOPRO_C and chain[-1] == FIXED[32] and info["k"] == {2: 46, 1: 62, 0: 76}


def test_backward_recovery_from_chain_is_unique():
    chain, _ = forward_levels(3, 0x123, 32, 256)
    hits = recover_seed(chain, 32, 256)
    assert [(h["x0"], h["c"]) for h in hits] == [(3, 0x123)]


@pytest.mark.parametrize("s", RFC4357_94, ids=[s["name"] for s in RFC4357_94])
def test_published_rfc4357_seeds_recovered_from_their_chain(s):
    if s["validation_algorithm"] == "id-GostR3410-94-a":
        w, t, target = 16, 512, int(s["p"], 16)
    else:
        w, t, target = 32, 256, int(s["q"], 16)
    chain, _ = forward_levels(s["x0"], s["c"], w, t)
    assert chain[0] == target
    hits = recover_seed(chain, w, t)
    assert [(h["x0"], h["c"]) for h in hits] == [(s["x0"], s["c"])]


def test_planted_random_seeds_recovered_from_chain():
    import random
    rng = random.Random(5)
    for _ in range(20):
        x0, c = rng.getrandbits(32), rng.getrandbits(32)
        chain, _ = forward_levels(x0, c, 32, 256)
        assert [(h["x0"], h["c"]) for h in recover_seed(chain, 32, 256)] == [(x0, c)]


def test_levels():
    assert levels(256, 32) == [256, 128, 64, 32]
    assert levels(512, 16) == [512, 256, 128, 64, 32, 16]
    assert levels(511, 32) == [511, 255, 127, 63, 31]


@pytest.mark.slow
def test_blind_chain_from_factoring():
    pytest.importorskip("cypari")
    chain, facs, note = find_chain(CRYPTOPRO_C, 32, 256, seconds=600)
    assert note == "chain complete"
    assert chain == forward_levels(3, 0x123, 32, 256)[0]


@pytest.mark.slow
def test_standalone_script_exits_zero():
    pytest.importorskip("cypari")
    r = subprocess.run([sys.executable, str(HERE / "gost_prime.py")], capture_output=True, text=True, timeout=900)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "equals target: True" in r.stdout


def test_results_on_disk_if_present():
    res = HERE / "results"
    if (res / "controls_A.json").exists():
        assert all(r["pass"] for r in json.load(open(res / "controls_A.json")))
    if (res / "sweep_x0.json").exists():
        rows = json.load(open(res / "sweep_x0.json"))["rows"]
        assert [r[0] for r in rows if r[4]] == [3]
        assert rows[2][1] == 3  # x0 = 2 already gives p = 3 mod 4
