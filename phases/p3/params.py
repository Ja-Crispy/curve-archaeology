"""params.py -- Phase 3 curve set: every SEC 2 v1.0/v2.0 curve and every X9.62-1998 example curve,
parsed by script from the primary PDFs and cross-checked (CLAUDE.md rule 1), written to params_p3.json.

  python phases/p3/params.py [--sec2-text SEC2V1_DECODED.txt] [--x962-text X962DRAFT.txt] [--std-curves DIR]

Primary sources (SHA-256s pinned in data/params/secg.json / x962_examples.json provenance):
  * SEC 2 v1.0 PDF  -> data/params/secg.json["sec2-v1"] (p/a/b/G/n/h/seed) + the sect field polynomials parsed
    here from the glyph-decoded text of the same PDF (`f(x) = x^m + ... + 1` lines of §3.x.y)
  * SEC 2 v2.0 PDF  -> data/params/secg.json["sec2-v2"] (must agree where present)
  * X9.62-1998 draft PDF -> data/params/x962_examples.json (J.5 primes) + the J.4 binary examples parsed here
Cross-checks: `openssl ecparam -param_enc explicit` (all curves OpenSSL knows) and the std-curves database
(all curves). A disagreement EXCLUDES the curve (recorded under "excluded"). Every curve kept has G on the
curve and n*G = O (pure-Python x962/ec.py for on-curve, PARI for the order check).

The four X9.62 ONB curves (c2onb191v4/v5, c2onb239v4/v5) are published in a type-II optimal normal basis.
For arithmetic they are mapped to a polynomial basis through a computed isomorphism: beta = the NB element
(1 0 ... 0), its minimal polynomial f over GF(2) found by Gaussian elimination on 1, beta, ..., beta^m
(GNB multiplication of x962/gf2m.py), and NB coordinate a_i <-> x^(2^i) mod f. The resulting PB strings are
NOT standard and are tagged as such; the census scores the ONB strings as printed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "data", "params"))

from x962.ec import BinaryEC, PrimeEC  # noqa: E402
from x962.gf2m import GNB, BasisConversion, _gf2_matrix_inverse, pb_mul, is_irreducible  # noqa: E402

SCRATCH = os.environ.get("SCRATCH", "/tmp/claude-0/s/503358631545/scratchpad")
OUT = os.path.join(HERE, "params_p3.json")


def _i(x):
    if x is None:
        return None
    if isinstance(x, dict):
        x = x.get("hex") if "hex" in x else x.get("dec")
    if isinstance(x, int):
        return x
    s = str(x)
    return int(s, 16) if s.lower().startswith("0x") else int(s)


# ----------------------------------------------------------------------------- SEC 2
def sec2_polys(sec2_text: str) -> dict[str, list[int]]:
    """sect name -> field polynomial exponents from the per-curve `f(x) = x^m + ... + 1` lines of the
    glyph-decoded SEC 2 v1 text (pdftext.decode_sec2v1_glyphs writes `f /B4 x/B5 = x239 /B7 x158 /B7 1`)."""
    out, cur = {}, None
    for line in sec2_text.splitlines():
        m = re.match(r"^3\.\d+\.\d\s+Recommended Parameters (sect\d+[rk]\d)\s*$", line)
        if m:
            cur = m.group(1)
            continue
        m = re.match(r"^f\s*/B4\s*x\s*/B5\s*=\s*(.*)$", line)
        if m and cur and cur not in out:
            terms = [t.strip() for t in m.group(1).split("/B7")]
            exps = []
            for t in terms:
                if t == "1":
                    exps.append(0)
                else:
                    mm = re.fullmatch(r"x(\d+)", t.replace(" ", ""))
                    if not mm:
                        raise ValueError(f"{cur}: cannot parse polynomial term {t!r}")
                    exps.append(int(mm.group(1)))
            out[cur] = exps
    return out


def load_sec2(sec2_text: str) -> tuple[dict, dict]:
    d = json.load(open(os.path.join(ROOT, "data", "params", "secg.json")))
    polys = sec2_polys(sec2_text)
    curves, problems = {}, {}
    for name, e in d["sec2-v1"].items():
        c = {"name": name, "doc": "sec2-v1", "page": e["gx"]["page"], "a": _i(e["a"]), "b": _i(e["b"]), "gx": _i(e["gx"]), "gy": _i(e["gy"]),
             "n": _i(e["n"]), "h": _i(e["h"]), "seed": _i(e.get("seed")), "g_compressed": _i(e["g_compressed"])}
        if name.startswith("secp"):
            c.update(kind="prime", p=_i(e["p"]))
        else:
            m = int(re.match(r"sect(\d+)", name).group(1))
            if name not in polys:
                problems[name] = "field polynomial not found in SEC 2 v1 text"
                continue
            c.update(kind="binary", m=m, poly_exponents=polys[name])
            if polys[name][0] != m:
                problems[name] = f"polynomial degree {polys[name]} != m"
                continue
        # SEC 2 v2 agreement
        v2 = d["sec2-v2"].get(name)
        if v2:
            diffs = [k for k in ("a", "b", "gx", "gy", "n", "h") if _i(v2[k]) != c[k]]
            if "p" in v2 and _i(v2["p"]) != c.get("p"):
                diffs.append("p")
            if v2.get("seed") and c["seed"] is not None and _i(v2["seed"]) != c["seed"]:
                diffs.append("seed")
            c["sec2_v2"] = "agree" if not diffs else f"DISAGREE {diffs}"
        else:
            c["sec2_v2"] = "absent"
        curves[name] = c
    return curves, problems


# ----------------------------------------------------------------------------- X9.62 J.4 binary examples
def _hexint(s: str) -> int:
    return int(re.sub(r"[^0-9A-Fa-f]", "", s), 16)


def parse_x962_binary(text: str) -> dict:
    """The 20 J.4 example curves from the pypdf text of the 1998 draft."""
    from pdftext import lines_with_pages
    lines = lines_with_pages(text)
    # name <-> (section, example) from the ASN.1 module listing `{ ID c2pnb163v1 } | -- J.4.1,  example 1`
    names = {}
    for ln in lines:
        m = re.search(r"\{\s*ID\s+(c2\w+)\s*\}\s*\|?\s*--\s*(J\.4\.\d+),\s*example\s*(\d+)", ln.text)
        if m:
            names[(m.group(2), int(m.group(3)))] = m.group(1)
    if len(names) != 20:
        raise ValueError(f"expected 20 J.4 ids, got {len(names)}: {names}")
    # body: from the second occurrence of 'J.4.1 3 Examples' (the first is the TOC) to 'J.5 '
    starts = [i for i, ln in enumerate(lines) if re.match(r"^J\.4\.1\s+3 Examples", ln.text)]
    body_start = starts[-1]
    body_end = next(i for i in range(body_start, len(lines)) if re.match(r"^J\.5\s", lines[i].text))
    body = lines[body_start:body_end]
    joined = "\n".join(ln.text for ln in body)
    # split into sections J.4.k
    sec_idx = [(i, re.match(r"^(J\.4\.\d+)\s", ln.text).group(1)) for i, ln in enumerate(body) if re.match(r"^J\.4\.\d+\s", ln.text)]
    curves = {}
    for si, (i0, sec) in enumerate(sec_idx):
        i1 = sec_idx[si + 1][0] if si + 1 < len(sec_idx) else len(body)
        stext = "\n".join(ln.text for ln in body[i0:i1])
        page = body[i0].page
        # setups: '(pentanomial basis)' / '(trinomial basis)' / '(optimal normal basis)' each followed by f = ...
        setups = [(m.start(), m.group(1)) for m in re.finditer(r"Elliptic Curve Domain Parameter Setup \(([a-z ]+)\):", stext)]
        examples = [(m.start(), int(m.group(1) or 1)) for m in re.finditer(r"Example(?: (\d+))?:", stext)]
        for ei, (pos, exno) in enumerate(examples):
            end = examples[ei + 1][0] if ei + 1 < len(examples) else len(stext)
            blk = stext[pos:end]
            setup_pos, basis = max((s for s in setups if s[0] < pos), key=lambda s: s[0])
            setup_txt = stext[setup_pos:pos]
            m = re.search(r"\bf\s*=\s*([0-9A-F][0-9A-F \n]*)\.", setup_txt)
            f_hex = re.sub(r"\s", "", m.group(1))
            mm = re.search(r"F2(\d+)", setup_txt)
            mdeg = int(mm.group(1))
            def grab(label, s=blk):
                r = re.search(label + r"\s*=?\s*([0-9A-F][0-9A-F \n]*?)[,.]", s)
                return re.sub(r"\s", "", r.group(1)) if r else None
            seed = None if re.search(r"SEED\s*=\s*No", blk) else grab(r"SEED")
            a, b = grab(r"\ba"), grab(r"\bb")
            g = re.search(r"Base point G \(with point compression\):\s*([0-9A-F][0-9A-F \n]*?)\.", blk)
            gc = re.sub(r"\s", "", g.group(1))
            n = grab(r"\bn"); h = re.search(r"\bh\s*=\s*([0-9A-F]+)\s*\.", blk).group(1)
            name = names[(sec, exno)]
            curves[name] = {"name": name, "doc": "x962-1998-draft", "page": page, "section": sec, "example": exno, "kind": "binary", "m": mdeg,
                            "basis": basis, "f_hex_as_printed": f_hex, "a": int(a, 16), "b": int(b, 16), "g_compressed": int(gc, 16),
                            "n": int(n, 16), "h": int(h, 16), "seed": int(seed, 16) if seed else None}
    if len(curves) != 20:
        raise ValueError(f"parsed {len(curves)} J.4 curves: {sorted(curves)}")
    return curves


# ----------------------------------------------------------------------------- cross-check sources
def openssl_explicit(name: str) -> dict | None:
    r = subprocess.run(["openssl", "ecparam", "-name", name, "-param_enc", "explicit", "-text", "-noout"], capture_output=True, text=True)
    if r.returncode != 0:
        return None
    out, cur = {}, None
    for line in r.stdout.splitlines():
        m = re.match(r"^(Prime|Polynomial|A|B|Generator \(uncompressed\)|Order|Seed|Cofactor):\s*(.*)$", line)
        if m:
            cur = m.group(1); out[cur] = m.group(2).strip()
            continue
        if cur and re.match(r"^\s+[0-9a-f:]+\s*$", line):
            out[cur] += line.strip()
    def hx(k):
        v = out.get(k, "").strip()
        if not v:
            return None
        m = re.match(r"^(\d+)\s*\((0x[0-9a-fA-F]+)\)$", v)   # small values: "7 (0x7)"
        if m:
            return int(m.group(2), 16)
        if re.fullmatch(r"\d+", v):
            return int(v)
        return int(v.replace(":", ""), 16)
    d = {"a": hx("A"), "b": hx("B"), "n": hx("Order"), "seed": hx("Seed")}
    gen = out.get("Generator (uncompressed)", "").replace(":", "")
    if gen.startswith("04"):
        body = gen[2:]; half = len(body) // 2
        d["gx"], d["gy"] = int(body[:half], 16), int(body[half:], 16)
    cm = re.search(r"(\d+)", out.get("Cofactor", ""))
    d["h"] = int(cm.group(1)) if cm else None
    if "Prime" in out:
        d["p"] = hx("Prime")
    if "Polynomial" in out:
        d["f"] = hx("Polynomial")
    return d


def std_curves(dirpath: str) -> dict:
    out = {}
    for cat in ("secg", "x962", "nist"):
        p = os.path.join(dirpath, cat, "curves.json")
        if not os.path.exists(p):
            continue
        for c in json.load(open(p))["curves"]:
            fld = c["field"]
            try:
                gx = int(c["generator"]["x"]["raw"], 16)
            except (KeyError, ValueError, TypeError):
                continue
            yraw = (c["generator"].get("y") or {}).get("raw") or ""
            gy = int(yraw, 16) if yraw else None        # the ONB entries carry no y
            d = {"a": int(c["params"]["a"]["raw"], 16), "b": int(c["params"]["b"]["raw"], 16), "gx": gx, "gy": gy,
                 "n": int(c["order"], 16), "h": int(c["cofactor"], 16), "basis": fld.get("basis")}
            if fld["type"] == "Prime":
                d["p"] = int(fld["p"], 16)
            else:
                d["f"] = sum(1 << t["power"] for t in fld["poly"])
            s = (c.get("characteristics") or {}).get("seed")
            d["seed"] = int(s, 16) if s else None
            out[c["name"]] = d
    return out


# ----------------------------------------------------------------------------- ONB -> PB isomorphism
def onb_isomorphism(m: int) -> tuple[int, BasisConversion, GNB]:
    """Type-II ONB of GF(2^m): f = minimal polynomial of beta = (1 0 ... 0) and the conversion matrices."""
    gnb = GNB.make(m, 2)
    beta = 1 << (m - 1)                   # a_0 = 1: the element beta itself
    one = gnb.one
    pows = [one]
    for _ in range(m):
        pows.append(gnb.mul(pows[-1], beta))
    # find the (unique, monic degree-m) relation sum c_j beta^j = 0 -> Gaussian elimination on the m+1 vectors
    # Represent each power as an m-bit vector; solve c_m = 1: beta^m = sum_{j<m} c_j beta^j.
    f = _minpoly_gauss(pows, m)
    assert is_irreducible(f, m), "minimal polynomial not irreducible"
    rows_nb_to_pb = []
    x = 2
    for i in range(m):
        rows_nb_to_pb.append(x)           # x^(2^i) mod f
        x = pb_mul(x, x, f, m)
    conv = BasisConversion(m, f, rows_nb_to_pb, _gf2_matrix_inverse(rows_nb_to_pb, m))
    # checks: 1 maps to the all-ones NB string; beta maps to x; multiplication is a homomorphism on a sample
    assert conv.pb_to_nb(1) == one and conv.nb_to_pb(beta) == 2
    import random
    rng = random.Random(1)
    for _ in range(3):
        u, v = rng.getrandbits(m), rng.getrandbits(m)
        assert conv.pb_to_nb(pb_mul(conv.nb_to_pb(u), conv.nb_to_pb(v), f, m)) == gnb.mul(u, v)
    return f, conv, gnb


def _minpoly_gauss(pows: list[int], m: int) -> int:
    """Monic degree-m polynomial f with f(beta) = 0, by Gauss-Jordan on the matrix whose rows are the m+1 NB
    vectors (augmented with the combination identity)."""
    n = m + 1
    A = [(pows[j] << n) | (1 << j) for j in range(n)]   # [vector | e_j]
    r = 0
    for c in range(m):
        bit = 1 << (n + m - 1 - c)
        piv = next((i for i in range(r, n) if A[i] & bit), None)
        if piv is None:
            continue
        A[r], A[piv] = A[piv], A[r]
        for i in range(n):
            if i != r and A[i] & bit:
                A[i] ^= A[r]
        r += 1
    # a row whose vector part is zero gives the relation
    for row in A:
        if (row >> n) == 0 and row & ((1 << n) - 1):
            combo = row & ((1 << n) - 1)
            if combo >> m:                # involves beta^m: monic degree m
                return combo
    raise ValueError("no degree-m relation found")


# ----------------------------------------------------------------------------- build
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sec2-text", default=os.path.join(SCRATCH, "p3_work", "sec2v1_dec.txt"))
    ap.add_argument("--x962-text", default=os.path.join(SCRATCH, "p3_work", "x962draft.txt"))
    ap.add_argument("--std-curves", default=os.path.join(SCRATCH, "dl_x962_2", "std-curves"))
    args = ap.parse_args()
    from cypari import pari
    try:
        pari("default(parisizemax, 1000000000)")
    except Exception:
        pass

    sec2_text = open(args.sec2_text).read()
    x962_text = open(args.x962_text).read()
    curves, problems = load_sec2(sec2_text)
    # X9.62 primes from the pinned file (already cross-checked by data/params/crosscheck.py)
    from x962.params import x962_prime_curves
    for name, c in x962_prime_curves().items():
        curves[name] = {"name": name, "doc": "x962-1998-draft", "kind": "prime", "p": c.p, "a": c.a, "b": c.b, "gx": c.gx, "gy": c.gy,
                        "n": c.n, "h": c.h, "seed": int.from_bytes(c.seed, "big") if c.seed else None, "sec2_v2": "n/a"}
    xb = parse_x962_binary(x962_text)
    std = std_curves(args.std_curves)
    nist = json.load(open(os.path.join(ROOT, "data", "params", "nist_binary.json")))
    onb = {}
    for name, c in xb.items():
        m = c["m"]
        if c["basis"] == "optimal normal basis":
            if m not in onb:
                onb[m] = onb_isomorphism(m)
            f, conv, gnb = onb[m]
            c["poly_exponents"] = [i for i in range(m, -1, -1) if (f >> i) & 1]
            c["pb_nonstandard"] = True
            c["onb_minpoly_matches_printed_f"] = (f == c["f_hex_as_printed"] and f == int(c["f_hex_as_printed"], 16)) if False else (f == int(c["f_hex_as_printed"], 16))
            # NB values as printed; PB values through the isomorphism
            c["a_nb"], c["b_nb"] = c["a"], c["b"]
            c["a"], c["b"] = conv.nb_to_pb(c["a_nb"]), conv.nb_to_pb(c["b_nb"])
            gc = c["g_compressed"]
            hexbits = 4 * ((m + 3) // 4)              # the NB string is printed right-aligned in ceil(m/4) hex digits
            xs = gc & ((1 << hexbits) - 1)
            prefix = gc >> hexbits
            if prefix not in (2, 3) or xs >> m:
                problems[name] = f"ONB compressed G malformed (prefix {prefix})"; continue
            ybit = prefix & 1
            c["gx_nb"] = xs
            s = std.get(name)
            if s is None or s["gx"] not in (xs, gc):
                problems[name] = "ONB x(G) not confirmed by std-curves"; continue
            # decompress through the isomorphism (m odd: half-trace in PB), pick the root by the NB low bit of z = y/x
            from x962.gf2m import pb_inv
            x_pb = conv.nb_to_pb(xs)
            Epb = BinaryEC(m, f, c["a"], c["b"])
            P = Epb.lift_x(x_pb)
            if P is None:
                problems[name] = "ONB x(G) has no point"; continue
            xinv = pb_inv(x_pb, f, m)
            cands = []
            for y_pb in (P[1], P[1] ^ x_pb):
                z_nb = conv.pb_to_nb(pb_mul(y_pb, xinv, f, m))
                if z_nb & 1 == ybit:
                    cands.append(y_pb)
            if len(cands) != 1:
                problems[name] = "ONB compression bit does not select one root"; continue
            y_nb = conv.pb_to_nb(cands[0])
            c["gy_nb"] = y_nb
            c["gy_source"] = "decompressed here from the draft's compression bit (NB low bit of y/x); no second source prints y for the ONB curves"
            # on-curve in NB with the GNB rule (independent of the isomorphism)
            x, y = xs, y_nb
            lhs = gnb.mul(y, y) ^ gnb.mul(x, y)
            x2 = gnb.mul(x, x)
            rhs = gnb.mul(x2, x) ^ gnb.mul(c["a_nb"], x2) ^ c["b_nb"]
            if lhs != rhs:
                problems[name] = "ONB G not on curve under the GNB multiplication rule"; continue
            c["gx"], c["gy"] = x_pb, cands[0]
            c["nb_rows_nb_to_pb_top_row"] = conv.rows_nb_to_pb[0]
            c["nb_conversion"] = "computed isomorphism (params.py onb_isomorphism)"
        else:
            f = int(c["f_hex_as_printed"], 16)
            c["poly_exponents"] = [i for i in range(m, -1, -1) if (f >> i) & 1]
            E = BinaryEC(m, f, c["a"], c["b"])
            gc = c["g_compressed"]
            xs = gc & ((1 << m) - 1)
            ybit = (gc >> (4 * ((m + 7) // 4 + (0 if (m % 4) else 0)))) & 1 if False else None
            # compressed form: 02/03 prefix followed by the x string of ceil(m/8) bytes
            nbytes = (m + 7) // 8
            ybit = (gc >> (8 * nbytes)) & 1
            if m % 2 == 1:
                P = E.lift_x(xs, ybit)
                if P is None:
                    problems[name] = "x(G) has no point"; continue
            else:
                # even m: no half-trace; take y from the cross-check sources and verify it against the primary's
                # compression bit (z = y/x low bit) and the curve equation
                from x962.gf2m import pb_inv, pb_mul
                o = openssl_explicit(name); s = std.get(name)
                ys = {v["gy"] for v in (o, s) if v and v.get("gx") == xs}
                if len(ys) != 1:
                    problems[name] = f"even m: y(G) not available/consistent from second sources {ys}"; continue
                y = ys.pop(); P = (xs, y)
                z = pb_mul(y, pb_inv(xs, f, m), f, m)
                if not E.on_curve(P) or (z & 1) != ybit:
                    problems[name] = "even m: second-source y fails on-curve or compression bit"; continue
                c["gy_source"] = "openssl/std-curves (verified against the draft's compression bit)"
            c["gx"], c["gy"] = P
        curves[name] = c
    # pinned NB conversions for the SEC 2 curves sharing a NIST field (m = 163..571)
    rows = nist["basis_conversion"]["fips186-2"]
    for name, c in curves.items():
        if c["kind"] == "binary" and not c.get("pb_nonstandard"):
            m = str(c["m"])
            if m in rows["nb_to_pb_top_row"] and nist["fips186-2"][m]["poly_exponents"] == c["poly_exponents"]:
                c["nb_rows_nb_to_pb_top_row"] = _i(rows["nb_to_pb_top_row"][m])
                c["nb_T"] = nist["fips186-2"][m]["T"]
                c["nb_conversion"] = "FIPS 186-2 App. 6.9 (data/params/nist_binary.json)"
    # cross-checks, on-curve, order
    for name in list(curves):
        c = curves[name]
        if name in problems:
            continue
        xc = {}
        o = openssl_explicit(name)
        if o is None:
            xc["openssl"] = "absent"
        else:
            diffs = [k for k in ("a", "b", "gx", "gy", "n", "h") if o.get(k) != c.get(k)]
            if c["kind"] == "prime" and o.get("p") != c["p"]:
                diffs.append("p")
            if c["kind"] == "binary" and o.get("f") != sum(1 << e for e in c["poly_exponents"]):
                diffs.append("f")
            if c.get("seed") is not None and o.get("seed") is not None and o["seed"] != c["seed"]:
                diffs.append("seed")
            xc["openssl"] = "agree" if not diffs else f"DISAGREE {diffs}"
        s = std.get(name)
        if s is None:
            xc["std_curves"] = "absent"
        else:
            if c.get("pb_nonstandard"):
                diffs = [k for k in ("a_nb", "b_nb") if s[k[0]] != c[k]]
                if s["gx"] not in (c["gx_nb"], c["g_compressed"]):
                    diffs.append("gx_nb")
            else:
                diffs = [k for k in ("a", "b", "gx", "gy") if s[k] != c[k]]
            diffs += [k for k in ("n", "h") if s[k] != c[k]]
            if c["kind"] == "prime" and s.get("p") != c["p"]:
                diffs.append("p")
            if c["kind"] == "binary" and not c.get("pb_nonstandard") and s.get("f") != sum(1 << e for e in c["poly_exponents"]):
                diffs.append("f")
            if c.get("seed") is not None and s.get("seed") is not None and s["seed"] != c["seed"]:
                diffs.append("seed")
            xc["std_curves"] = "agree" if not diffs else f"DISAGREE {diffs}"
        c["crosscheck"] = xc
        if any(v.startswith("DISAGREE") for v in list(xc.values()) + [c.get("sec2_v2", "")]):
            problems[name] = f"cross-check disagreement {xc} {c.get('sec2_v2')}"
            continue
        if xc["openssl"] == "absent" and xc["std_curves"] == "absent":
            problems[name] = "no second source"
            continue
        # on-curve (pure Python) and order (PARI)
        if c["kind"] == "prime":
            E = PrimeEC(c["p"], c["a"], c["b"])
            if not E.on_curve((c["gx"], c["gy"])):
                problems[name] = "G not on curve"; continue
            Ep = pari.ellinit([0, 0, 0, c["a"], c["b"]], c["p"])
            Z = pari.ellmul(Ep, [c["gx"], c["gy"]], c["n"])
            c["order_check"] = (str(Z) == "[0]")
        else:
            f = sum(1 << e for e in c["poly_exponents"])
            E = BinaryEC(c["m"], f, c["a"], c["b"])
            if not E.on_curve((c["gx"], c["gy"])):
                problems[name] = "G not on curve (PB)"; continue
            from ecfast import BinaryPari
            Ep = BinaryPari(c["m"], f, c["a"], c["b"])
            c["order_check"] = Ep.mul(c["n"], (c["gx"], c["gy"])) is None
        if not c["order_check"]:
            problems[name] = "n*G != O"
    for name in problems:
        curves.pop(name, None)
    # same_as (identical p/f, a, b, G)
    sig = {}
    for name, c in curves.items():
        key = (c.get("p"), tuple(c.get("poly_exponents", [])), c["a"], c["b"], c["gx"], c["gy"])
        sig.setdefault(key, []).append(name)
    for names in sig.values():
        for nm in names:
            curves[nm]["same_as"] = [x for x in names if x != nm]
    # NIST aliases for information
    nist_alias = {"sect163k1": "K-163", "sect163r2": "B-163", "sect233k1": "K-233", "sect233r1": "B-233", "sect239k1": None, "sect283k1": "K-283",
                  "sect283r1": "B-283", "sect409k1": "K-409", "sect409r1": "B-409", "sect571k1": "K-571", "sect571r1": "B-571",
                  "secp192r1": "P-192", "secp224r1": "P-224", "secp256r1": "P-256", "secp384r1": "P-384", "secp521r1": "P-521"}
    for nm, al in nist_alias.items():
        if nm in curves and al:
            curves[nm]["nist_alias"] = al
    out = {"_provenance": {"generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "generator": "phases/p3/params.py",
                           "sec2_text_sha256": hashlib.sha256(sec2_text.encode()).hexdigest(), "x962_text_sha256": hashlib.sha256(x962_text.encode()).hexdigest(),
                           "primary_pdfs": json.load(open(os.path.join(ROOT, "data", "params", "secg.json")))["_provenance"]["sources"] |
                           json.load(open(os.path.join(ROOT, "data", "params", "x962_examples.json")))["_provenance"]["sources"],
                           "openssl": subprocess.run(["openssl", "version"], capture_output=True, text=True).stdout.strip(),
                           "std_curves_head": json.load(open(os.path.join(ROOT, "data", "params", "crosscheck.json"))).get("std_curves_head")},
           "excluded": problems,
           "curves": {k: {kk: (hex(vv) if isinstance(vv, int) and not isinstance(vv, bool) and kk not in ("m", "h", "page", "example", "nb_T") else vv)
                          for kk, vv in v.items()} for k, v in sorted(curves.items())}}
    json.dump(out, open(OUT, "w"), indent=1)
    print(f"{len(curves)} curves written to {OUT}; excluded: {problems}")
    for name, c in sorted(curves.items()):
        print(f"  {name:12s} {c['kind']:6s} {c.get('m') or c['p'].bit_length():4d} h={c['h']:<6d} xc={c['crosscheck']} v2={c.get('sec2_v2')} same_as={c.get('same_as')}")


if __name__ == "__main__":
    main()
