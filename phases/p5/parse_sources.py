"""Parse the GOST R 34.10-2001 / -2012 elliptic-curve parameter sets by script
(operating rule 1: never retype a multi-hundred-bit value) and cross-check
every field prime against two independent secondary sources.

Usage (run with -I; the inputs are untrusted downloads):
  python3 -I phases/p5/parse_sources.py RFC4357.txt RFC7836.txt std-curves-gost.json gost_params.c > phases/p5/gost_ec_params.json

Primary sources:
  RFC 4357 §11.4  (dumpasn1 listing: SEQUENCE { OID name SEQUENCE { INTEGER a, b, p, q, x, y } })
  RFC 7836 App. A (SEQUENCE { OID name SEQUENCE { INTEGER p, a, b, m, q, x, y } })
Secondary sources: J08nY/std-curves gost/curves.json; gost-engine gost_params.c
(the only fetchable record of the GOST R 34.10-2012 512-bit *test* curve,
whose primary source — the standard text on tc26.ru — is not reachable here).
"""
import hashlib
import json
import re
import sys


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def strip_pages(text, headers):
    out = []
    for ln in text.splitlines():
        if any(ln.startswith(h) for h in headers) or ln.startswith("\f"):
            continue
        out.append(ln)
    return out


HEX = re.compile(r"^([0-9A-F]{2}\s*)+$")


def parse_rfc4357_2001(path):
    text = open(path, "rb").read().decode("ascii", errors="replace")
    start = text.index("\n11.4.  GOST R 34.10-2001 Public Key Algorithm Parameters")
    end = text.index("\n12.  Acknowledgements")
    lines = strip_pages(text[start:end], ("Popov, et al.", "RFC 4357"))
    hdr = re.compile(r"^\s*\d+\s+[0-9A-F]{2}\s+(\d+):\s*(.*)$")
    cont = re.compile(r"^\s*:\s*(.*)$")
    toks = []
    i = 0
    while i < len(lines):
        m = hdr.match(lines[i])
        if not m:
            i += 1
            continue
        body = m.group(2).strip()
        if body.startswith("OBJECT IDENTIFIER"):
            i += 1
            while lines[i].strip() == "":
                i += 1
            toks.append(("oid", cont.match(lines[i]).group(1).strip()))
            i += 1
        elif body.startswith("INTEGER"):
            rest = body[len("INTEGER"):].strip()
            if rest:
                toks.append(("int", int(rest)))
                i += 1
            else:
                hexs = []
                i += 1
                while i < len(lines):
                    if lines[i].strip() == "":
                        i += 1
                        continue
                    c = cont.match(lines[i])
                    if not c or not HEX.match(c.group(1).strip()):
                        break
                    hexs.append(c.group(1).strip())
                    i += 1
                toks.append(("int", int("".join(hexs).replace(" ", ""), 16)))
        else:
            i += 1
    sets = []
    cur = None
    for kind, val in toks:
        if kind == "oid":
            cur = {"name": val, "ints": []}
            sets.append(cur)
        else:
            cur["ints"].append(val)
    out = []
    for s in sets:
        assert len(s["ints"]) == 6, (s["name"], len(s["ints"]))
        a, b, p, q, x, y = s["ints"]
        out.append({"name": s["name"], "source": "RFC 4357 §11.4", "p": hex(p), "a": hex(a), "b": hex(b),
                    "q": hex(q), "x": hex(x), "y": hex(y)})
    return out


def parse_rfc7836(path):
    text = open(path, "rb").read().decode("ascii", errors="replace")
    start = text.index("\nAppendix A.  Values of the Parameter Sets")
    end = text.index("\nAppendix B.")
    lines = strip_pages(text[start:end], ("Smyshlyaev, et al.", "RFC 7836"))
    out = []
    cur = None
    i = 0
    while i < len(lines):
        ln = lines[i].strip()
        if ln.startswith("Parameter set:"):
            cur = {"name": ln.split(":", 1)[1].strip(), "ints": []}
            out.append(cur)
        elif ln == "INTEGER" and cur is not None:
            hexs = []
            i += 1
            while i < len(lines) and (lines[i].strip() == "" or HEX.match(lines[i].strip())):
                if lines[i].strip():
                    hexs.append(lines[i].strip())
                i += 1
            cur["ints"].append(int("".join(hexs).replace(" ", ""), 16))
            continue
        i += 1
    res = []
    for s in out:
        if not s["ints"]:
            continue
        assert len(s["ints"]) in (7, 11), (s["name"], len(s["ints"]))
        if len(s["ints"]) == 7:      # A.1 canonical: p a b m q x y
            p, a, b, m, q, x, y = s["ints"]
        else:                        # A.2 twisted Edwards: p a b e d m q x y u v
            p, a, b, e, d, m, q, x, y, u, v = s["ints"]
        res.append({"name": s["name"], "source": "RFC 7836 Appendix A", "p": hex(p), "a": hex(a), "b": hex(b),
                    "m": hex(m), "q": hex(q), "x": hex(x), "y": hex(y)})
    return res


def parse_gost_engine(path):
    text = open(path, "rb").read().decode("ascii", errors="replace")
    res = {}
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)          # drop comments
    for m in re.finditer(r"\{NID_(\w+),(.*?)NULL\}", text, flags=re.S):
        # adjacent C string literals concatenate ("...\n     "...")
        strs = [lit.replace('"', "").replace(" ", "").replace("\n", "")
                for lit in re.findall(r"\"[0-9A-Fa-f]+\"(?:\s*\"[0-9A-Fa-f]+\")*", m.group(2))]
        if len(strs) >= 3:
            res[m.group(1)] = hex(int(strs[2], 16))  # layout: a, b, p, q, x, y, cofactor
    return res


def main():
    rfc4357, rfc7836, stdc, engine = sys.argv[1:5]
    sets = parse_rfc4357_2001(rfc4357) + parse_rfc7836(rfc7836)
    std = {c["name"]: c for c in json.load(open(stdc))["curves"]}
    eng = parse_gost_engine(engine)
    # The 2012 512-bit test curve is not in any RFC; take it from gost-engine and std-curves only.
    sets.append({"name": "id-tc26-gost-3410-2012-512-paramSetTest", "source": "gost-engine gost_params.c (no primary reachable)",
                 "p": eng["id_tc26_gost_3410_2012_512_paramSetTest"]})
    std_by_p = {}
    for c in std.values():
        if c["field"].get("p"):
            std_by_p.setdefault(hex(int(c["field"]["p"], 16)), []).append(c["name"])
    eng_by_p = {}
    for k, v in eng.items():
        eng_by_p.setdefault(v, []).append(k)
    for s in sets:
        s["bits"] = int(s["p"], 16).bit_length()
        s["crosscheck_std_curves"] = std_by_p.get(s["p"], [])
        s["crosscheck_gost_engine"] = eng_by_p.get(s["p"], [])
    prov = {"rfc4357": {"url": "https://www.rfc-editor.org/rfc/rfc4357.txt", "sha256": sha(rfc4357)},
            "rfc7836": {"url": "https://www.rfc-editor.org/rfc/rfc7836.txt", "sha256": sha(rfc7836)},
            "std_curves": {"url": "https://raw.githubusercontent.com/J08nY/std-curves/master/gost/curves.json", "sha256": sha(stdc)},
            "gost_engine": {"url": "https://raw.githubusercontent.com/gost-engine/engine/master/gost_params.c", "sha256": sha(engine)},
            "fetched": "2026-12-24", "parser": "phases/p5/parse_sources.py"}
    json.dump({"_provenance": prov, "param_sets": sets}, sys.stdout, indent=1)
    print()


if __name__ == "__main__":
    main()
