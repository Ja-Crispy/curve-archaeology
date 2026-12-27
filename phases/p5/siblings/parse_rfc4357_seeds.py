"""Parse the (x0, c, d) validation triples of the eight GOST R 34.10-94
parameter sets out of RFC 4357 section 11.3 (dumpasn1-style listing), by
script (CLAUDE.md rule 1), and cross-check them against the independent
parse in gens/vectors/gost_rfc4357.json.

Usage: python3 -I phases/p5/siblings/parse_rfc4357_seeds.py /path/to/rfc4357.txt \
           gens/vectors/gost_rfc4357.json > phases/p5/siblings/rfc4357_triples.json
"""
import hashlib
import json
import re
import sys

path, vec_path = sys.argv[1], sys.argv[2]
raw = open(path, "rb").read()
sha = hashlib.sha256(raw).hexdigest()
text = raw.decode("ascii", errors="replace")
start = text.index("\n11.3.  GOST R 34.10-94 Public Key Algorithm Parameters")
end = text.index("\n11.4.  GOST R 34.10-2001 Public Key Algorithm Parameters")
lines = [ln for ln in text[start:end].splitlines()
         if not (ln.startswith("Popov, et al.") or ln.startswith("RFC 4357") or ln.startswith("\f"))]

hdr = re.compile(r"^\s*\d+\s+[0-9A-F]{2}\s+(\d+):\s*(.*)$")
cont = re.compile(r"^\s*:\s*(.*)$")
tokens = []
i = 0
while i < len(lines):
    m = hdr.match(lines[i])
    if not m:
        i += 1
        continue
    body = m.group(2).strip()
    if body.startswith("INTEGER"):
        rest = body[len("INTEGER"):].strip()
        if rest:
            tokens.append(("int", int(rest), int(m.group(1))))
            i += 1
        else:
            hexs, i = [], i + 1
            while i < len(lines):
                if lines[i].strip() == "":
                    i += 1
                    continue
                c = cont.match(lines[i])
                if not c or not re.fullmatch(r"([0-9A-F]{2}\s*)+", c.group(1).strip()):
                    break
                hexs.append(c.group(1).strip())
                i += 1
            tokens.append(("int", int("".join(hexs).replace(" ", ""), 16), int(m.group(1))))
    elif body.startswith("OBJECT IDENTIFIER"):
        name = body[len("OBJECT IDENTIFIER"):].strip()
        if not name:
            i += 1
            name = cont.match(lines[i]).group(1).strip()
        tokens.append(("oid", name, 0))
        i += 1
    else:
        i += 1

sets = []
j = 0
while j < len(tokens):
    if tokens[j][0] == "oid" and tokens[j][1].startswith("id-GostR3410-94-") and tokens[j][1].endswith("ParamSet"):
        name = tokens[j][1]
        k = j + 1
        ints = []
        while tokens[k][0] == "int":
            ints.append(tokens[k][1]); k += 1
        valalg = tokens[k][1]; k += 1
        v = []
        while k < len(tokens) and tokens[k][0] == "int":
            v.append(tokens[k]); k += 1
        width = 16 if valalg in ("id-GostR3410-94-a", "id-GostR3410-94-b") else 32
        rec = {"name": name, "t": ints[0], "validation_algorithm": valalg, "lcg_width": width,
               "x0": v[0][1], "c": v[1][1], "x0_der_len": v[0][2], "c_der_len": v[1][2]}
        if len(v) > 2:
            rec["d"] = str(v[2][1]); rec["d_bits"] = v[2][1].bit_length(); rec["d_der_len"] = v[2][2]
        else:
            rec["d"] = None
        sets.append(rec)
        j = k
    else:
        j += 1

# cross-check against the independent parse shipped with gens/
vec = json.load(open(vec_path))
ref = {s["name"]: s for s in vec["param_sets"]}
assert vec["_provenance"]["sha256"] == sha, "RFC text hash differs from gens/vectors provenance"
mism = []
for s in sets:
    r = ref[s["name"]]
    for key in ("x0", "c"):
        if s[key] != r[key]:
            mism.append((s["name"], key))
    rd = r.get("d")
    if (s["d"] is None) != (rd is None) or (s["d"] is not None and int(s["d"]) != rd):
        mism.append((s["name"], "d"))
assert len(sets) == 8 and not mism, mism

out = {"_provenance": {"source": "RFC 4357 section 11.3 (validation parameters x0, c, d of each GostR3410-94 set)",
                       "url": "https://www.rfc-editor.org/rfc/rfc4357.txt", "sha256": sha,
                       "fetched": "2026-12-24 (SCRATCH/dl_gost_1/rfc4357.txt)", "parsed": "2026-12-25",
                       "parser": "phases/p5/siblings/parse_rfc4357_seeds.py",
                       "crosscheck": f"all x0, c, d equal gens/vectors/gost_rfc4357.json ({vec_path}), same RFC hash"},
       "param_sets": sets}
json.dump(out, sys.stdout, indent=1)
print()
