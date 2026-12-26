"""Load the pinned, cross-checked constants from `data/params/*.json`.

Every value returned here was parsed by script from a primary document and
agreed with every other source in `data/params/crosscheck.json` (CLAUDE.md
rule 1). The canonical document is FIPS 186-2 for the NIST curves, the
X9.62-1998 draft for the seven ANSI example curves, SEC 2 v2.0 for the
SECG curves and SP 800-90A (2012) for Dual_EC.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

PARAMS = Path(__file__).resolve().parent.parent / "data" / "params"


def _i(x) -> int | None:
    if x is None:
        return None
    if isinstance(x, dict):
        x = x.get("hex") if "hex" in x else x.get("dec")
    if isinstance(x, int):
        return x
    s = str(x)
    return int(s, 16) if s.lower().startswith("0x") else int(s)


@lru_cache(maxsize=None)
def _load(name: str) -> dict:
    return json.loads((PARAMS / f"{name}.json").read_text())


@dataclass
class PrimeCurve:
    name: str
    p: int
    a: int
    b: int
    gx: int
    gy: int
    n: int
    h: int
    seed: bytes | None = None
    c: int | None = None          # the hash output `c` (`r` in X9.62)
    source: str = ""
    aliases: tuple[str, ...] = ()

    @property
    def bits(self) -> int:
        return self.p.bit_length()


@dataclass
class BinaryCurve:
    name: str
    m: int
    poly_exponents: list[int]     # field polynomial, e.g. [163, 7, 6, 3, 0]
    T: int                        # Gaussian normal basis type
    a: int
    b_pb: int                     # polynomial-basis b
    gx_pb: int
    gy_pb: int
    n: int
    h: int
    b_nb: int | None = None       # normal-basis b (B-curves)
    gx_nb: int | None = None
    gy_nb: int | None = None
    seed: bytes | None = None
    source: str = ""
    nb_to_pb_top_row: int | None = None
    pb_to_nb_second_to_last_row: int | None = None

    @property
    def poly(self) -> int:
        return sum(1 << e for e in self.poly_exponents)


def _seed_bytes(v) -> bytes | None:
    x = _i(v)
    return None if x is None else x.to_bytes(20, "big")


def nist_prime_curves(doc: str = "fips186-2") -> dict[str, PrimeCurve]:
    d = _load("nist_prime")[doc]
    out = {}
    for name, e in d.items():
        if e.get("legacy_only"):
            continue
        p = _i(e["p"])
        out[name] = PrimeCurve(name, p, p - 3, _i(e["b"]), _i(e["gx"]), _i(e["gy"]), _i(e["n"]), 1,
                               _seed_bytes(e["seed"]), _i(e["c"]), doc)
    return out


def x962_prime_curves() -> dict[str, PrimeCurve]:
    """The seven Annex J.5 examples (prime192v1-3, prime239v1-3, prime256v1).
    G is given compressed in the draft; the decompressed value is taken from
    the cross-checked OpenSSL/std-curves record via crosscheck.json's verdict,
    so here only x(G) is reconstructed from the draft itself."""
    d = _load("x962_examples")["x962-1998-draft"]
    out = {}
    for name, e in d.items():
        p = _i(e["p"])
        gh = e["g_compressed"]["hex"][2:].rjust(2 + 2 * ((p.bit_length() + 7) // 8), "0")
        xg = int(gh[2:], 16)
        ybit = int(gh[:2], 16) & 1
        b = _i(e["b"])
        rhs = (pow(xg, 3, p) - 3 * xg + b) % p
        assert p % 4 == 3
        yg = pow(rhs, (p + 1) // 4, p)
        if yg & 1 != ybit:
            yg = p - yg
        assert (yg * yg - rhs) % p == 0
        out[name] = PrimeCurve(name, p, _i(e["a"]), b, xg, yg, _i(e["n"]), _i(e["h"]),
                               _seed_bytes(e["seed"]), _i(e["r"]), "x962-1998-draft")
    return out


def all_ten_prime_seed_curves() -> dict[str, PrimeCurve]:
    """The ten X9.62/NIST prime curves generated from a 160-bit seed in
    1997-98: P-192(=prime192v1), prime192v2, prime192v3, prime239v1-3,
    P-256(=prime256v1), P-224, P-384, P-521."""
    out = x962_prime_curves()
    nist = nist_prime_curves()
    for k in ("P-224", "P-384", "P-521"):
        out[k] = nist[k]
    # name the two overlaps by their NIST names too, same objects
    out["P-192"] = nist["P-192"]
    out["P-256"] = nist["P-256"]
    assert out["P-192"].b == out["prime192v1"].b and out["P-256"].b == out["prime256v1"].b
    return out


def nist_binary_curves(doc: str = "fips186-2") -> dict[str, BinaryCurve]:
    d = _load("nist_binary")
    rows = d["basis_conversion"]["fips186-2"]
    out = {}
    for m, fe in d[doc].items():
        for name, e in fe["curves"].items():
            out[name] = BinaryCurve(
                name, int(m), fe["poly_exponents"], fe["T"], _i(e["a"]),
                _i(e["pb"].get("b", {"hex": "0x1"})), _i(e["pb"]["gx"]), _i(e["pb"]["gy"]),
                _i(e["n"]), _i(e["h"]),
                _i(e["nb"].get("b")), _i(e["nb"]["gx"]), _i(e["nb"]["gy"]),
                _seed_bytes(e.get("seed")), doc,
                _i(rows["nb_to_pb_top_row"][m]), _i(rows["pb_to_nb_second_to_last_row"][m]))
    return out


def dual_ec_points() -> dict[str, dict[str, int]]:
    d = _load("dual_ec")["sp800-90a-2012"]
    return {k: {f: _i(v[f]) for f in ("p", "n", "b", "px", "py", "qx", "qy")} for k, v in d.items()}


def dsa_examples() -> dict:
    d = _load("dsa_examples")
    return {k: v for k, v in d.items() if not k.startswith("_")}


def crosscheck_ok() -> bool:
    """True if the last crosscheck.py run found no disagreement."""
    r = _load("crosscheck")
    for c in r["curves"].values():
        if any(f["verdict"] == "DISAGREE" for f in c["fields"].values()):
            return False
        if any(v is False for v in c["checks"].values()):
            return False
    return True
