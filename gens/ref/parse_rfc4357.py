"""Parse the GOST R 34.10-94 parameter sets out of RFC 4357 section 11.3.

Usage:  python3 -I gens/ref/parse_rfc4357.py /path/to/rfc4357.txt > gens/vectors/gost_rfc4357.json

The RFC prints each GostR3410-94-ParamSetParameters as a dumpasn1-style
listing:  SEQUENCE { OID <name>  SEQUENCE { INTEGER t  INTEGER p  INTEGER q
INTEGER a  SEQUENCE { OID <validation alg>  SEQUENCE { INTEGER x0  INTEGER c
[INTEGER d] } } } }.  Multi-line INTEGER bodies are hex byte dumps on the
continuation lines (":" column).  We parse the listing by script (operating
rule 1: never retype a multi-hundred-bit value) and emit, per parameter
set, t, p, q, a, the validation-algorithm OID and (x0, c, d).
"""
import hashlib
import json
import re
import sys

path = sys.argv[1]
raw = open(path, "rb").read()
text = raw.decode("ascii", errors="replace")
sha = hashlib.sha256(raw).hexdigest()

# cut section 11.3 .. 11.4
start = text.index("\n11.3.  GOST R 34.10-94 Public Key Algorithm Parameters")
end = text.index("\n11.4.  GOST R 34.10-2001 Public Key Algorithm Parameters")
sec = text[start:end]

# drop page headers/footers
lines = []
for ln in sec.splitlines():
    if ln.startswith("Popov, et al.") or ln.startswith("RFC 4357") or ln.startswith("\f"):
        continue
    lines.append(ln)

# tokenize dumpasn1 lines: "  off tag len:  TYPE value" or continuation ": hex"
tokens = []  # (kind, value)
i = 0
hdr = re.compile(r"^\s*\d+\s+[0-9A-F]{2}\s+(\d+):\s*(.*)$")
cont = re.compile(r"^\s*:\s*(.*)$")
while i < len(lines):
    m = hdr.match(lines[i])
    if m:
        body = m.group(2).strip()
        if body.startswith("INTEGER"):
            rest = body[len("INTEGER"):].strip()
            if rest:
                tokens.append(("int", int(rest)))
                i += 1
            else:
                hexs = []
                i += 1
                while i < len(lines):
                    if lines[i].strip() == "":        # blank lines around a page break inside a dump
                        i += 1
                        continue
                    c = cont.match(lines[i])
                    if not c or not re.fullmatch(r"([0-9A-F]{2}\s*)+", c.group(1).strip()):
                        break
                    hexs.append(c.group(1).strip())
                    i += 1
                tokens.append(("int", int("".join(hexs).replace(" ", ""), 16)))
        elif body.startswith("OBJECT IDENTIFIER"):
            name = body[len("OBJECT IDENTIFIER"):].strip()
            if not name:
                i += 1
                c = cont.match(lines[i])
                name = c.group(1).strip()
            tokens.append(("oid", name))
            i += 1
        else:
            i += 1
    else:
        i += 1

# walk: each param set is  oid(name) int(t) int(p) int(q) int(a) oid(valalg) int(x0) int(c) [int(d)]
sets = []
j = 0
while j < len(tokens):
    if tokens[j][0] == "oid" and tokens[j][1].startswith("id-GostR3410-94-") and tokens[j][1].endswith("ParamSet"):
        name = tokens[j][1]
        ints = []
        k = j + 1
        while k < len(tokens) and tokens[k][0] == "int":
            ints.append(tokens[k][1]); k += 1
        valalg = tokens[k][1] if k < len(tokens) and tokens[k][0] == "oid" else None
        k += 1
        vints = []
        while k < len(tokens) and tokens[k][0] == "int":
            vints.append(tokens[k][1]); k += 1
        t, p, q, a = ints[:4]
        rec = {"name": name, "t": t, "p": hex(p), "q": hex(q), "a": hex(a),
               "validation_algorithm": valalg, "x0": vints[0], "c": vints[1]}
        if len(vints) > 2:
            rec["d"] = vints[2]
        sets.append(rec)
        j = k
    else:
        j += 1

out = {"_provenance": {"source": "RFC 4357 section 11.3, parsed by gens/ref/parse_rfc4357.py",
                       "url": "https://www.rfc-editor.org/rfc/rfc4357.txt",
                       "sha256": sha, "fetched": "2026-12-24",
                       "note": "x0/c are the seed and increment of the GOST R 34.10-94 LCG "
                               "(id-GostR3410-94-a/aBis: 16-bit, a=19381; id-GostR3410-94-b/bBis: 32-bit, a=97781173); "
                               "d (bBis) is the extra parameter for the generator a (procedure C) and is not used here."},
       "param_sets": sets}
json.dump(out, sys.stdout, indent=1)
print()
