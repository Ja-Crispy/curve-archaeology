"""Extract tables and test values from fetched primary/secondary source files by
script (operating rule 1: never retype a long constant) into gens/vectors/.

Usage:
  python3 -I gens/ref/parse_sources.py <dl_root> > gens/vectors/parsed_sources.json

where <dl_root> is the scratch download root holding the dl_gens_* dirs
(see research/gens.md for every URL and SHA-256). Emits:
  * bsd43_randtbl      -- 4.3BSD random.c default TYPE_3 table (32 words)
  * glibc_randtbl      -- glibc random.c default TYPE_3 table (32 words)
  * gsl_rng_tests      -- every rng_test(gsl_rng_X, seed, n, value) line in GSL rng/test.c
  * mt19937ar_out      -- the first 1000 genrand_int32 outputs of mt19937ar.out
  * gmp_lc_scheme_630  -- GMP 6.3.0 rand/randlc2s.c (m2exp, a hex, c) table
  * gmp_lc_scheme_311  -- GMP 3.1.1 rand.c table (decimal strings)
  * cpp_minstd         -- the 10000th-output values stated for minstd_rand0/minstd_rand in [rand.predef]
  * pari_235_compat_random -- the expected output of the PARI 2.3.5 test line
        setrand(1);a=matrix(3,5,j,k,vvector(5,l,random()\\10^8))   (src/test/32/compat)
  * illumos_driver     -- the sequence quoted in the illumos drand48.c DRIVER comment
"""
import hashlib
import html
import json
import os
import re
import sys

root = sys.argv[1]
out = {"_provenance": {"note": "values extracted by gens/ref/parse_sources.py from the fetched files named per key; sha256 of each file given"}}


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def rec(key, path, value, url):
    out[key] = {"file": os.path.basename(path), "sha256": sha(path), "url": url, "value": value}


# 4.3BSD randtbl
p = os.path.join(root, "dl_gens_7/bsd43_random.c")
t = open(p, errors="replace").read()
m = re.search(r"randtbl\[\s*DEG_3\s*\+\s*1\s*\]\s*=\s*\{\s*TYPE_3,(.*?)\};", t, re.S)
vals = [int(x, 16) for x in re.findall(r"0x[0-9a-fA-F]+", m.group(1))]
rec("bsd43_randtbl", p, vals, "https://raw.githubusercontent.com/dspinellis/unix-history-repo/BSD-4_3/usr/src/lib/libc/gen/random.c")

# glibc randtbl
p = os.path.join(root, "dl_gens_2/glibc_random.c")
t = open(p, errors="replace").read()
m = re.search(r"randtbl\[DEG_3 \+ 1\]\s*=\s*\{\s*TYPE_3,(.*?)\};", t, re.S)
vals = [int(x) for x in re.findall(r"-?\d+", m.group(1))]
rec("glibc_randtbl", p, [v & 0xFFFFFFFF for v in vals], "https://raw.githubusercontent.com/bminor/glibc/master/stdlib/random.c")

# GSL rng tests
p = os.path.join(root, "dl_gens_5/gsl_test.c")
t = open(p, errors="replace").read()
tests = []
for name, seed, n, val in re.findall(r"rng_test \(gsl_rng_(\w+),\s*([0-9]+),\s*([0-9*+ ]+),\s*(0x[0-9A-Fa-f]+|\d+)U?L?\)", t):
    tests.append({"rng": name, "seed": int(seed), "n": eval(n.replace(" ", "")), "value": int(val, 0)})
rec("gsl_rng_tests", p, tests, "https://git.savannah.gnu.org/cgit/gsl.git/plain/rng/test.c")

# mt19937ar.out
p = os.path.join(root, "dl_gens_5/mt19937ar.out")
t = open(p, errors="replace").read()
head, _, rest = t.partition("1000 outputs of genrand_int32()")
ints = re.findall(r"\d+", rest.split("1000 outputs of genrand_real2()")[0])
rec("mt19937ar_out", p, [int(x) for x in ints[:1000]], "http://www.math.sci.hiroshima-u.ac.jp/m-mat/MT/MT2002/CODES/mt19937ar.out")

# GMP LC tables
p = os.path.join(root, "dl_gens_10/x/gmp-6.3.0/rand/randlc2s.c")
t = open(p, errors="replace").read()
rows = re.findall(r"\{(\d+),\s*\"([0-9A-Fa-f]+)\",\s*(\d+)\}", t)
rec("gmp_lc_scheme_630", p, [{"m2exp": int(a), "a_hex": b, "c": int(c)} for a, b, c in rows], "https://ftp.gnu.org/gnu/gmp/gmp-6.3.0.tar.xz")
p = os.path.join(root, "dl_gens_10/x/gmp-3.1.1/rand.c")
t = open(p, errors="replace").read()
rows = re.findall(r"\{(\d+),\s*\"([0-9]+)\",\s*(\d+)\}", t)
rec("gmp_lc_scheme_311", p, [{"m2exp": int(a), "a_dec": b, "c": int(c)} for a, b, c in rows], "https://ftp.gnu.org/gnu/gmp/gmp-3.1.1.tar.gz")

# C++ [rand.predef]
p = os.path.join(root, "dl_gens_12/cpp_rand_predef.html")
t = html.unescape(re.sub(r"<[^>]+>", " ", open(p, errors="replace").read()))
t = re.sub(r"\s+", " ", t)
vals = {}
for name in ("minstd_rand0", "minstd_rand", "mt19937", "mt19937_64"):
    m = re.search(name + r"\b.*?10000 .*?(?:shall|is|produce|value)[^0-9]*?(\d{6,})", t)
    if m:
        vals[name] = int(m.group(1))
rec("cpp_minstd", p, vals, "https://eel.is/c++draft/rand.predef")

# PARI 2.3.5 compat test expected output
p = os.path.join(root, "dl_gens_11/x/pari-2.3.5/src/test/32/compat")
t = open(p, errors="replace").read()
i = t.index("? setrand(1);a=matrix(3,5,j,k,vvector(5,l,random()\\10^8))")
j = t.index("\n?", i + 5)
block = t[i:j]
# gp prints the 3x5 matrix row by row (one "[ ... ]" line per row, wrapped); the
# entries were EVALUATED column-major (a[1,1], a[2,1], a[3,1], a[1,2], ...).
rows = []
for rowtxt in re.findall(r"\[\[.*?\]~\]", block.split("\n", 1)[1].replace("\n", " "), re.S):
    rows.append([[int(x) for x in re.findall(r"-?\d+", v)] for v in re.findall(r"\[([0-9, ]+)\]~", rowtxt)])
assert len(rows) == 3 and all(len(r) == 5 for r in rows), rows
colmajor = [rows[r][c] for c in range(5) for r in range(3)]
rec("pari_235_compat_random", p, {"rows": rows, "evaluation_order_column_major": colmajor},
    "http://archive.debian.org/debian/pool/main/p/pari/pari_2.3.5.orig.tar.gz")

# illumos DRIVER comment
p = os.path.join(root, "dl_gens_1/illumos_drand48.c")
t = open(p, errors="replace").read()
m = re.search(r"\*\s+([0-9]{4}(?:, [0-9]{4})+), \.\.\.\s*\n\s*\*\s+([0-9A-F]{12}(?:, [0-9A-F]{12})+), \.\.\.", t)
rec("illumos_driver", p, {"int_4096_drand48": [int(x) for x in m.group(1).split(", ")], "states_hex": m.group(2).split(", ")},
    "https://raw.githubusercontent.com/illumos/illumos-gate/master/usr/src/lib/libc/port/gen/drand48.c")

json.dump(out, sys.stdout, indent=1)
print()
