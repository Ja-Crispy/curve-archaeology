"""Reference-runtime vectors from installed software (not from this library).

Run inside the project venv (needs cypari + gmpy2):
    python gens/ref/runtime_vectors.py > gens/vectors/runtime_python_pari_gmpy2.json

Produces:
  * cpython_random: random.Random(seed).getrandbits(k) / random() / randrange,
    the CPython MT19937 seeding (init_by_array over 32-bit chunks of |seed|)
    and the getrandbits word assembly.
  * pari_xorgens: cypari (PARI 2.15.x) setrand(s); random(); random(N) for
    several N -- the xorgens generator and PARI's randomi consumer.
  * gmpy2_mt: gmpy2.random_state(seed) + mpz_urandomb / mpz_random -- GMP's
    Mersenne-Twister seeding (randseed_mt) and the urandomb consumer.
"""
import json
import random
import sys

out = {"_provenance": {"kind": "reference runtime",
                       "python": sys.version.split()[0]}}

# --- CPython random -------------------------------------------------------
cp = []
for seed in [0, 1, 42, 2**32 - 1, 2**32, 2**64 + 5, 863711343, -7, 12345678901234567890]:
    r = random.Random(seed)
    rec = {"seed": seed, "getrandbits32": [random.Random(seed).getrandbits(32) for _ in range(0)]}
    r = random.Random(seed)
    rec["getrandbits32"] = [r.getrandbits(32) for _ in range(6)]
    r = random.Random(seed)
    rec["getrandbits_var"] = [[k, hex(r.getrandbits(k))] for k in (1, 7, 31, 33, 64, 100, 192, 256, 521)]
    r = random.Random(seed)
    rec["random_bits"] = [r.random().hex() for _ in range(4)]
    r = random.Random(seed)
    rec["randrange_1000"] = [r.randrange(1000) for _ in range(8)]
    r = random.Random(seed)
    rec["randrange_1024"] = [r.randrange(1024) for _ in range(4)]
    cp.append(rec)
out["cpython_random"] = cp

# --- PARI via cypari --------------------------------------------------------
try:
    from cypari import pari
    out["_provenance"]["pari"] = str(pari.version())
    pv = []
    # setrand() accepts one machine word (or a full getrand() state), so seeds < 2**64 only
    for seed in [1, 2, 42, 2**32 - 1, 2**32 + 1, 2**64 - 1]:
        rec = {"seed": seed}
        pari.setrand(seed)
        rec["random_31"] = [int(pari.random()) for _ in range(6)]
        pari.setrand(seed)
        rec["random_2p64"] = [hex(int(pari.random(2**64))) for _ in range(3)]
        pari.setrand(seed)
        rec["random_1000"] = [int(pari.random(1000)) for _ in range(8)]
        pari.setrand(seed)
        rec["random_2p192"] = [hex(int(pari.random(2**192))) for _ in range(2)]
        p192 = 2**192 - 2**64 - 1
        pari.setrand(seed)
        rec["random_p192"] = [hex(int(pari.random(p192))) for _ in range(3)]
        pari.setrand(seed)
        rec["random_2p200_plus_1"] = [hex(int(pari.random(2**200 + 1))) for _ in range(2)]
        pari.setrand(seed)
        rec["random_7"] = [int(pari.random(7)) for _ in range(12)]
        pari.setrand(seed)
        rec["random_2p31"] = [int(pari.random(2**31)) for _ in range(4)]
        pv.append(rec)
    out["pari_xorgens"] = pv
except Exception as e:  # pragma: no cover
    out["pari_xorgens_error"] = repr(e)

# --- gmpy2 (GMP MT) ---------------------------------------------------------
try:
    import gmpy2
    out["_provenance"]["gmpy2"] = gmpy2.version()
    out["_provenance"]["gmp"] = gmpy2.mp_version()
    gv = []
    for seed in [0, 1, 5489, 4357, 123456789, 2**200 + 12345, 2**19937 - 20027 + 3]:
        rs = gmpy2.random_state(seed)
        rec = {"seed": seed if seed < 2**64 else hex(seed),  # hex: a 6000-digit decimal trips CPython's str-conversion limit
               "urandomb": [[k, hex(int(gmpy2.mpz_urandomb(rs, k)))] for k in (1, 7, 31, 32, 33, 48, 64, 65, 100, 163, 192, 256, 521)]}
        rs = gmpy2.random_state(seed)
        p192 = 2**192 - 2**64 - 1
        rec["urandomm_p192"] = [hex(int(gmpy2.mpz_random(rs, p192))) for _ in range(4)]
        gv.append(rec)
    out["gmpy2_mt"] = gv
except Exception as e:  # pragma: no cover
    out["gmpy2_mt_error"] = repr(e)

json.dump(out, sys.stdout, indent=1)
print()
