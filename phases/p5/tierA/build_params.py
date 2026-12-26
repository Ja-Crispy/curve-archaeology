"""build_params.py -- pinned GOST R 34.10-2001/2012 parameters used by phases/p5/tierA
(CLAUDE.md rule 1, task H3): every value is parsed by script from a fetched file and
cross-checked against a second independent source; a value present in only one
source is marked so and is NOT used as a target.

Sources (all fetched by the gost/gost2 agents, hashes in phases/p5/gost_ec_params.json):
  A  phases/p5/gost_ec_params.json  -- RFC 4357 §11.4 / RFC 7836 App. A parsed by phases/p5/parse_sources.py
                                      (the Weierstrass sets: p, a, b, q, x, y; 2012-512 Test: p only)
  B  gost-engine gost_params.c       -- a, b, p, q, x, y, cofactor of every set incl. the 2012-512 Test set
  C  J08nY/std-curves gost/curves.json -- field p, a, b, generator, order, cofactor
Usage (untrusted inputs -> run with -I):
    python3 -I build_params.py <gost_ec_params.json> <gost_params.c> <gost_curves.json> > params.json
"""
from __future__ import annotations

import hashlib
import json
import re
import sys

ENGINE_NAMES = {   # gost-engine NID -> our name
    "NID_id_GostR3410_2001_TestParamSet": "id-GostR3410-2001-TestParamSet",
    "NID_id_GostR3410_2001_CryptoPro_A_ParamSet": "id-GostR3410-2001-CryptoPro-A-ParamSet",
    "NID_id_GostR3410_2001_CryptoPro_B_ParamSet": "id-GostR3410-2001-CryptoPro-B-ParamSet",
    "NID_id_GostR3410_2001_CryptoPro_C_ParamSet": "id-GostR3410-2001-CryptoPro-C-ParamSet",
    "NID_id_tc26_gost_3410_2012_512_paramSetTest": "id-tc26-gost-3410-2012-512-paramSetTest",
    "NID_id_tc26_gost_3410_2012_512_paramSetA": "id-tc26-gost-3410-12-512-paramSetA",
    "NID_id_tc26_gost_3410_2012_512_paramSetB": "id-tc26-gost-3410-12-512-paramSetB",
    "NID_id_tc26_gost_3410_2012_256_paramSetA": "id-tc26-gost-3410-2012-256-paramSetA",
    "NID_id_tc26_gost_3410_2012_512_paramSetC": "id-tc26-gost-3410-2012-512-paramSetC",
}
STD_NAMES = {"gost256": "id-GostR3410-2001-TestParamSet", "gost512": "id-tc26-gost-3410-2012-512-paramSetTest"}


def parse_engine(src: str) -> dict:
    out = {}
    # entries look like: {NID_x, /* a */ "..." "...", /* b */ "...", /* p */ ..., /* q */ ..., /* x */ ..., /* y */ ..., "cofactor", NULL}
    for m in re.finditer(r"\{\s*(NID_[A-Za-z0-9_]+)\s*,(.*?)\bNULL\s*\}", src, re.S):
        nid, body = m.group(1), m.group(2)
        body = re.sub(r"/\*.*?\*/", " ", body, flags=re.S)        # drop the /* a */ ... markers
        # positional fields a, b, p, q, x, y, cofactor; adjacent string literals are one C string
        chunks = [c for c in body.split(",") if '"' in c]
        vals = ["".join(re.findall(r'"([0-9A-Fa-f]*)"', c)) for c in chunks]
        if len(vals) != 7:
            continue
        a, b, p, q, x, y, cof = (int(v, 16) for v in vals)
        out[nid] = {"a": hex(a), "b": hex(b), "p": hex(p), "q": hex(q), "x": hex(x), "y": hex(y), "cofactor": hex(cof)}
    return out


def main():
    ec = json.load(open(sys.argv[1]))
    engine_src = open(sys.argv[2], "rb").read()
    std_src = open(sys.argv[3], "rb").read()
    eng = parse_engine(engine_src.decode("utf-8", "replace"))
    std = {c["name"]: c for c in json.loads(std_src)["curves"]}
    sets = {}
    # A: the parsed RFC values
    for s in ec["param_sets"]:
        sets[s["name"]] = {k: s[k] for k in ("p", "a", "b", "q", "x", "y") if k in s}
        sets[s["name"]]["_sources"] = {k: ["A"] for k in sets[s["name"]]}
    # B: gost-engine
    for nid, vals in eng.items():
        name = ENGINE_NAMES.get(nid)
        if not name:
            continue
        row = sets.setdefault(name, {"_sources": {}})
        for k in ("p", "a", "b", "q", "x", "y"):
            v = vals[k]
            if k in row and k != "_sources":
                row["_sources"][k].append("B" if int(row[k], 16) == int(v, 16) else "B:MISMATCH")
            else:
                row[k] = v
                row["_sources"][k] = ["B"]
        row["cofactor"] = vals["cofactor"]
    # C: std-curves (field p, params a/b, generator x/y, order)
    for sname, c in std.items():
        name = STD_NAMES.get(sname, sname)
        if name not in sets or c["form"] != "Weierstrass":
            continue
        row = sets[name]
        cand = {"p": c["field"]["p"], "a": c["params"]["a"]["raw"], "b": c["params"]["b"]["raw"],
                "x": c["generator"]["x"]["raw"], "y": c["generator"]["y"]["raw"], "q": c["order"]}
        for k, v in cand.items():
            if k in row:
                row["_sources"][k].append("C" if int(row[k], 16) == int(v, 16) else "C:MISMATCH")
            else:
                row[k] = v
                row["_sources"][k] = ["C"]
    for name, row in sets.items():
        row["bits_p"] = int(row["p"], 16).bit_length()
        row["cross_checked"] = {k: len([s for s in v if ":" not in s]) >= 2 and not any(":" in s for s in v) for k, v in row["_sources"].items()}
        # curve sanity: the generator lies on the curve
        p, a, b, x, y = (int(row[k], 16) for k in ("p", "a", "b", "x", "y"))
        row["generator_on_curve"] = (y * y - (x ** 3 + a * x + b)) % p == 0
    out = {"_provenance": {"A": {"file": "phases/p5/gost_ec_params.json", "inner": ec["_provenance"]},
                           "B": {"url": ec["_provenance"]["gost_engine"]["url"], "sha256": hashlib.sha256(engine_src).hexdigest()},
                           "C": {"url": ec["_provenance"]["std_curves"]["url"], "sha256": hashlib.sha256(std_src).hexdigest()},
                           "note": "sources column per value: A = RFC text parse, B = gost-engine, C = std-curves; cross_checked = present and equal in >= 2 sources"},
           "sets": sets}
    json.dump(out, sys.stdout, indent=1)
    print()


if __name__ == "__main__":
    main()
