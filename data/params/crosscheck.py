#!/usr/bin/env python3
"""Cross-check every parsed constant against every other source we hold.

    python3 -I data/params/crosscheck.py [--std-curves <clone dir>] [--out data/params/crosscheck.json]

Sources compared (CLAUDE.md rule 1 demands >= 2 independent ones per value):
  * the primary PDFs parsed by parse_sources.py (FIPS 186-2, NIST 1999,
    FIPS 186-4, SP 800-186, X9.62-1998 draft, SEC 2 v1.0/v2.0, SP 800-90A)
  * OpenSSL explicit parameters, run live (`openssl ecparam -param_enc explicit`)
  * the J08nY/std-curves database (shallow clone; HEAD recorded)

Besides equality, each curve is checked arithmetically: a = p-3 (prime
curves), G on the curve, 4a^3+27b^2 != 0, n a strong probable prime,
Dual_EC P equal to G and Q on the curve. The result is a per-value verdict
`agree` / `DISAGREE` / `single-source`, written to crosscheck.json and
summarised on stdout; the exit status is non-zero on any disagreement.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent

NIST_TO_SECG = {"P-192": "secp192r1", "P-224": "secp224r1", "P-256": "secp256r1",
                "P-384": "secp384r1", "P-521": "secp521r1",
                "K-163": "sect163k1", "B-163": "sect163r2", "K-233": "sect233k1", "B-233": "sect233r1",
                "K-283": "sect283k1", "B-283": "sect283r1", "K-409": "sect409k1", "B-409": "sect409r1",
                "K-571": "sect571k1", "B-571": "sect571r1"}
NIST_TO_OPENSSL = {"P-192": "prime192v1", "P-224": "secp224r1", "P-256": "prime256v1",
                   "P-384": "secp384r1", "P-521": "secp521r1"}
NIST_TO_OPENSSL.update({k: v for k, v in NIST_TO_SECG.items() if k[0] in "KB"})
X962_TO_NIST = {"prime192v1": "P-192", "prime256v1": "P-256"}


def I(x) -> int | None:
    """int from a value record (`{"hex": ...}`), a hex/dec string, or None."""
    if x is None:
        return None
    if isinstance(x, dict):
        x = x.get("hex") if "hex" in x else x.get("dec")
        if x is None:
            return None
    if isinstance(x, int):
        return x
    s = str(x).strip()
    if s == "":
        return None
    return int(s, 16) if s.lower().startswith("0x") else int(s)


def is_probable_prime(n: int, rounds: int = 32) -> bool:
    if n < 2:
        return False
    for sp in (2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37):
        if n % sp == 0:
            return n == sp
    d, s = n - 1, 0
    while d % 2 == 0:
        d //= 2
        s += 1
    import random
    rng = random.Random(0xC0FFEE)   # fixed bases: deterministic report
    for _ in range(rounds):
        a = rng.randrange(2, n - 1)
        x = pow(a, d, n)
        if x in (1, n - 1):
            continue
        for _ in range(s - 1):
            x = x * x % n
            if x == n - 1:
                break
        else:
            return False
    return True


# ---------------------------------------------------------------- OpenSSL

def _hexfield(text: str, label: str) -> int | None:
    m = re.search(re.escape(label) + r":\s*((?:\s*[0-9a-f]{2}(?::|\n|$))+)", text, re.S)
    return int(re.sub(r"[^0-9a-f]", "", m.group(1)), 16) if m else None


def openssl_params(name: str) -> dict | None:
    r = subprocess.run(["openssl", "ecparam", "-name", name, "-param_enc", "explicit", "-text", "-noout"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        return None
    t = r.stdout
    d = {"a": _hexfield(t, "A") if "A:" in t and _hexfield(t, "A") is not None else None,
         "b": _hexfield(t, "B"), "n": _hexfield(t, "Order")}
    m = re.search(r"A:\s+(\d+)\s*\(0x", t)
    if m:
        d["a"] = int(m.group(1))
    m = re.search(r"Cofactor:\s+(\d+)", t)
    d["h"] = int(m.group(1)) if m else None
    if "prime-field" in t:
        d["p"] = _hexfield(t, "Prime")
    else:
        d["poly"] = _hexfield(t, "Polynomial")
    g = _hexfield(t, "Generator (uncompressed)")
    gh = hex(g)[2:]
    if len(gh) % 2:
        gh = "0" + gh
    assert gh[:2] == "04"
    half = (len(gh) - 2) // 2
    d["gx"], d["gy"] = int(gh[2:2 + half], 16), int(gh[2 + half:], 16)
    m = re.search(r"Seed:\s*((?:\s*[0-9a-f]{2}(?::|\n|$))+)", t, re.S)
    d["seed"] = int(re.sub(r"[^0-9a-f]", "", m.group(1)), 16) if m else None
    return d


# ---------------------------------------------------------------- std-curves

def std_curves(root: Path) -> dict:
    out = {}
    for cat in ("nist", "x962", "secg"):
        f = root / cat / "curves.json"
        if not f.exists():
            continue
        for c in json.loads(f.read_text())["curves"]:
            d = {"category": cat, "field_type": c["field"]["type"],
                 "a": I(c["params"]["a"]["raw"]), "b": I(c["params"]["b"]["raw"]),
                 "n": I(c["order"]), "h": I(c["cofactor"])}
            if c["field"]["type"] == "Prime":
                d["p"] = I(c["field"]["p"])
            else:
                d["poly_exponents"] = [t["power"] for t in c["field"]["poly"]]
            if c.get("generator"):
                d["gx"], d["gy"] = I(c["generator"]["x"]["raw"]), I(c["generator"]["y"]["raw"])
            seed = c.get("characteristics", {}).get("seed")
            d["seed"] = int(seed, 16) if seed else None
            out[f"{cat}/{c['name']}"] = d
    return out


# ---------------------------------------------------------------- arithmetic checks

def gf2_mulmod(a: int, b: int, f: int, m: int) -> int:
    r = 0
    while b:
        if b & 1:
            r ^= a
        b >>= 1
        a <<= 1
        if a >> m & 1:
            a ^= f
    return r


def on_curve_prime(p, a, b, x, y) -> bool:
    return (y * y - (x * x * x + a * x + b)) % p == 0


def on_curve_binary(f, m, a, b, x, y) -> bool:
    # y^2 + xy = x^3 + a x^2 + b
    x2 = gf2_mulmod(x, x, f, m)
    lhs = gf2_mulmod(y, y, f, m) ^ gf2_mulmod(x, y, f, m)
    rhs = gf2_mulmod(x2, x, f, m) ^ gf2_mulmod(a, x2, f, m) ^ b
    return lhs == rhs


def poly_int(exps) -> int:
    return sum(1 << e for e in exps)


# ---------------------------------------------------------------- main

def compare(values: dict[str, int | None]) -> dict:
    """values: source -> int|None. Returns verdict + distinct values."""
    present = {k: v for k, v in values.items() if v is not None}
    distinct = sorted({v for v in present.values()})
    if not present:
        verdict = "missing"
    elif len(present) == 1:
        verdict = "single-source"
    elif len(distinct) == 1:
        verdict = "agree"
    else:
        verdict = "DISAGREE"
    return {"verdict": verdict, "n_sources": len(present), "sources": sorted(present),
            "distinct": [hex(v) for v in distinct]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--std-curves", default=None)
    ap.add_argument("--out", default=str(HERE / "crosscheck.json"))
    a = ap.parse_args()

    np_ = json.loads((HERE / "nist_prime.json").read_text())
    nb_ = json.loads((HERE / "nist_binary.json").read_text())
    x9 = json.loads((HERE / "x962_examples.json").read_text())["x962-1998-draft"]
    sg = json.loads((HERE / "secg.json").read_text())
    de = json.loads((HERE / "dual_ec.json").read_text())["sp800-90a-2012"]
    dsa = json.loads((HERE / "dsa_examples.json").read_text())
    std = {}
    std_head = None
    if a.std_curves:
        root = Path(a.std_curves)
        std = std_curves(root)
        r = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True)
        std_head = r.stdout.strip() or None

    report = {"generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
              "std_curves_head": std_head, "openssl": subprocess.run(["openssl", "version"], capture_output=True, text=True).stdout.strip(),
              "curves": {}, "dual_ec": {}, "dsa": {}, "basis_rows": {}}
    bad = 0

    # ---- prime curves ------------------------------------------------------
    for name in ("P-192", "P-224", "P-256", "P-384", "P-521"):
        srcs = {}
        for doc in ("fips186-2", "nistrecur-1999", "fips186-4", "sp800-186"):
            e = np_[doc].get(name)
            if e and not e.get("legacy_only"):
                srcs[doc] = {k: I(e.get(k)) for k in ("p", "n", "b", "gx", "gy", "seed", "c")}
        for doc in ("sec2-v1", "sec2-v2"):
            e = sg[doc].get(NIST_TO_SECG[name])
            if e:
                srcs[doc] = {"p": I(e.get("p")), "n": I(e.get("n")), "b": I(e.get("b")), "gx": I(e.get("gx")),
                             "gy": I(e.get("gy")), "seed": I(e.get("seed")), "a": I(e.get("a")), "h": I(e.get("h"))}
        for xname, nname in X962_TO_NIST.items():
            if nname == name:
                e = x9[xname]
                srcs["x962-1998-draft"] = {"p": I(e["p"]), "n": I(e["n"]), "b": I(e["b"]), "seed": I(e["seed"]),
                                           "c": I(e["r"]), "a": I(e["a"]), "h": I(e["h"])}
        o = openssl_params(NIST_TO_OPENSSL[name])
        if o:
            srcs["openssl"] = o
        for key in (f"nist/{name}", f"secg/{NIST_TO_SECG[name]}"):
            if key in std:
                srcs["std-curves:" + key] = std[key]
        fields = {}
        for fld in ("p", "n", "b", "gx", "gy", "seed", "c", "a", "h"):
            fields[fld] = compare({s: v.get(fld) for s, v in srcs.items()})
            if fields[fld]["verdict"] == "DISAGREE":
                bad += 1
        p, b, n = I(np_["fips186-2"][name]["p"]), I(np_["fips186-2"][name]["b"]), I(np_["fips186-2"][name]["n"])
        gx, gy = I(np_["fips186-2"][name]["gx"]), I(np_["fips186-2"][name]["gy"])
        checks = {"a_is_p_minus_3": all(v.get("a") in (None, p - 3) for v in srcs.values()),
                  "G_on_curve": on_curve_prime(p, p - 3, b, gx, gy),
                  "nonsingular": (4 * pow(p - 3, 3, p) + 27 * b * b) % p != 0,
                  "n_probable_prime": is_probable_prime(n), "p_probable_prime": is_probable_prime(p),
                  "hasse": abs(p + 1 - n) <= 2 * (p ** 0.5 + 1), "p_mod_4": p % 4, "p_bits": p.bit_length(), "n_bits": n.bit_length()}
        bad += sum(1 for k, v in checks.items() if v is False)
        report["curves"][name] = {"sources": sorted(srcs), "fields": fields, "checks": checks}

    # ---- X9.62 example curves not in FIPS ---------------------------------
    for xname in ("prime192v2", "prime192v3", "prime239v1", "prime239v2", "prime239v3"):
        e = x9[xname]
        srcs = {"x962-1998-draft": {"p": I(e["p"]), "n": I(e["n"]), "b": I(e["b"]), "seed": I(e["seed"]), "a": I(e["a"]), "h": I(e["h"])}}
        o = openssl_params(xname)
        if o:
            srcs["openssl"] = o
        if f"x962/{xname}" in std:
            srcs["std-curves:x962/" + xname] = std[f"x962/{xname}"]
        fields = {fld: compare({s: v.get(fld) for s, v in srcs.items()}) for fld in ("p", "n", "b", "seed", "a", "h")}
        bad += sum(1 for f in fields.values() if f["verdict"] == "DISAGREE")
        p, b, n = I(e["p"]), I(e["b"]), I(e["n"])
        gc = I(e["g_compressed"])
        # decompress G from the draft's compressed form and compare with OpenSSL
        gh = e["g_compressed"]["hex"][2:]
        gh = gh.rjust(2 + 2 * ((p.bit_length() + 7) // 8), "0")
        xg = int(gh[2:], 16)
        ybit = int(gh[:2], 16) & 1
        rhs = (pow(xg, 3, p) - 3 * xg + b) % p
        yg = pow(rhs, (p + 1) // 4, p)
        if yg & 1 != ybit:
            yg = p - yg
        checks = {"G_on_curve": on_curve_prime(p, p - 3, b, xg, yg) and p % 4 == 3,
                  "G_matches_openssl": (o is not None and o["gx"] == xg and o["gy"] == yg),
                  "n_probable_prime": is_probable_prime(n), "p_mod_4": p % 4, "p_bits": p.bit_length(), "n_bits": n.bit_length()}
        bad += sum(1 for k, v in checks.items() if v is False)
        report["curves"][xname] = {"sources": sorted(srcs), "fields": fields, "checks": checks}

    # ---- binary curves -----------------------------------------------------
    for m in (163, 233, 283, 409, 571):
        for kind in "KB":
            name = f"{kind}-{m}"
            srcs = {}
            for doc in ("fips186-2", "nistrecur-1999", "fips186-4"):
                fe = nb_[doc].get(str(m))
                e = fe["curves"].get(name) if fe else None
                if e:
                    srcs[doc] = {"n": I(e["n"]), "a": I(e["a"]), "b_pb": I(e["pb"].get("b")) if kind == "B" else 1,
                                 "gx_pb": I(e["pb"]["gx"]), "gy_pb": I(e["pb"]["gy"]),
                                 "b_nb": I(e["nb"].get("b")) if kind == "B" else None,
                                 "gx_nb": I(e["nb"]["gx"]), "gy_nb": I(e["nb"]["gy"]),
                                 "seed": I(e.get("seed")), "T": fe["T"],
                                 "poly": poly_int(fe["poly_exponents"]) if isinstance(fe["poly_exponents"], list) else None,
                                 "h": I(e["h"])}
            e = nb_["sp800-186"].get(name)
            if e and not e.get("legacy_only"):
                srcs["sp800-186"] = {"n": I(e["n"]), "b_pb": I(e["pb"].get("b")) if kind == "B" else 1,
                                     "gx_pb": I(e["pb"]["gx"]), "gy_pb": I(e["pb"]["gy"]),
                                     "b_nb": I(e["nb"].get("b")) if kind == "B" else None,
                                     "gx_nb": I(e["nb"]["gx"]), "gy_nb": I(e["nb"]["gy"]),
                                     "seed": I(e.get("seed")), "T": e.get("T"), "poly": poly_int(e["poly_exponents"]), "h": e.get("h")}
            for doc in ("sec2-v1", "sec2-v2"):
                e = sg[doc].get(NIST_TO_SECG[name])
                if e:
                    srcs[doc] = {"n": I(e["n"]), "a": I(e["a"]), "b_pb": I(e["b"]), "gx_pb": I(e.get("gx")), "gy_pb": I(e.get("gy")),
                                 "seed": I(e.get("seed")), "h": I(e["h"]),
                                 "poly": poly_int(e["poly_exponents"]) if e.get("poly_exponents") else None}
            o = openssl_params(NIST_TO_OPENSSL[name])
            if o:
                srcs["openssl"] = {"n": o["n"], "a": o["a"], "b_pb": o["b"], "gx_pb": o["gx"], "gy_pb": o["gy"], "poly": o["poly"],
                                   "seed": o.get("seed"), "h": o["h"]}
            for key in (f"nist/{name}", f"secg/{NIST_TO_SECG[name]}"):
                if key in std:
                    s_ = std[key]
                    srcs["std-curves:" + key] = {"n": s_["n"], "a": s_["a"], "b_pb": s_["b"], "gx_pb": s_["gx"], "gy_pb": s_["gy"],
                                                 "poly": poly_int(s_["poly_exponents"]), "seed": s_["seed"], "h": s_["h"]}
            fields = {fld: compare({s: v.get(fld) for s, v in srcs.items()})
                      for fld in ("n", "a", "b_pb", "gx_pb", "gy_pb", "b_nb", "gx_nb", "gy_nb", "seed", "T", "poly", "h")}
            bad += sum(1 for f in fields.values() if f["verdict"] == "DISAGREE")
            ref = srcs["fips186-2"]
            f = ref["poly"]
            checks = {"G_pb_on_curve": on_curve_binary(f, m, ref["a"], ref["b_pb"], ref["gx_pb"], ref["gy_pb"]),
                      "n_probable_prime": is_probable_prime(ref["n"]),
                      "h_n_in_hasse": abs((1 << m) + 1 - ref["h"] * ref["n"]) <= 2 * (2 ** (m / 2) + 1),
                      "n_bits": ref["n"].bit_length()}
            bad += sum(1 for k, v in checks.items() if v is False)
            report["curves"][name] = {"sources": sorted(srcs), "fields": fields, "checks": checks}

    # ---- basis-conversion rows across the three NIST documents -------------
    for which in ("pb_to_nb_second_to_last_row", "nb_to_pb_top_row"):
        for m in ("163", "233", "283", "409", "571"):
            vals = {doc: I(nb_["basis_conversion"][doc][which].get(m)) for doc in nb_["basis_conversion"]}
            c = compare(vals)
            bad += c["verdict"] == "DISAGREE"
            report["basis_rows"][f"{which}/{m}"] = c

    # ---- Dual_EC -----------------------------------------------------------
    for name in ("P-256", "P-384", "P-521"):
        e = de[name]
        ref = np_["fips186-2"][name]
        p, b, n = I(e["p"]), I(e["b"]), I(e["n"])
        checks = {"p_matches_fips186-2": p == I(ref["p"]), "n_matches_fips186-2": n == I(ref["n"]),
                  "b_matches_fips186-2": b == I(ref["b"]),
                  "P_equals_G": I(e["px"]) == I(ref["gx"]) and I(e["py"]) == I(ref["gy"]),
                  "Q_on_curve": on_curve_prime(p, p - 3, b, I(e["qx"]), I(e["qy"])),
                  "Q_not_P": I(e["qx"]) != I(e["px"])}
        bad += sum(1 for v in checks.values() if v is False)
        report["dual_ec"][name] = checks

    # ---- DSA examples --------------------------------------------------------
    d94, d98 = dsa["fips186-1994"], dsa["fips186-1"]
    report["dsa"] = {
        "xkey_equal": I(d94["xkey"]) == I(d98["xkey"]), "kkey_equal": I(d94["kkey"]) == I(d98["kkey"]),
        "seed_1998_minus_1994_hex": hex(I(d98["seed"]) - I(d94["seed"])),
        "counter_1994": d94["counter"], "counter_1998": d98["counter"],
        "q_1998_probable_prime": is_probable_prime(I(d98["q"])), "p_1998_probable_prime": is_probable_prime(I(d98["p"])),
        "q_1994_probable_prime": is_probable_prime(I(d94["q"])) if d94.get("q", {}).get("hex") else None,
        "p_1994_probable_prime": is_probable_prime(I(d94["p"])) if d94.get("p", {}).get("hex") else None,
        "ocr_corrected_fields_1994": [k for k, v in d94.items() if isinstance(v, dict) and v.get("ocr_corrected")],
        "note_1994": "scanned document: the OCR text layer misreads l/I as 1 and reads the 16 words of p in "
                     "two-column order; SEED, counter, q and p are confirmed by SHA-0 regeneration in "
                     "x962/test_x962.py::test_dsa_examples_regenerate",
    }

    Path(a.out).write_text(json.dumps(report, indent=1) + "\n")
    # ---- summary
    for name, c in report["curves"].items():
        verdicts = {k: v["verdict"] for k, v in c["fields"].items() if v["verdict"] != "missing"}
        nsrc = max(v["n_sources"] for v in c["fields"].values())
        flags = [k for k, v in c["checks"].items() if v is False]
        print(f"{name:12} sources={len(c['sources']):2} max_n={nsrc:2} "
              f"disagree={[k for k, v in verdicts.items() if v == 'DISAGREE']} single={[k for k, v in verdicts.items() if v == 'single-source']} failed_checks={flags}")
    print("basis rows:", {k: v["verdict"] for k, v in report["basis_rows"].items()})
    print("dual_ec:", report["dual_ec"])
    print("dsa:", report["dsa"])
    print(f"wrote {a.out}; problems={bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
