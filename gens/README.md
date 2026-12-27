# gens/ — the generator library

Bit-exact ports of the pseudo-random generators that could have produced a
1990s–2000s standard constant, in three layers (PROPOSAL.md §4):

| layer | what | modules |
| --- | --- | --- |
| `gens/core/` | state update + native outputs | `rand48`, `lcg` (the `rand()` table), `bsd_random`, `freelip`, `pari`, `maple`, `gost`, `mt19937`, `java`, `gmp`, `cpython` |
| `gens/seeding/` | seed → state idioms (pure functions, for `solvers/rewind.py` / `seed_sweep.py`) | `rand48`, `bsd_random`, `freelip`, `pari`, `mt19937`, `java`, `gmp`, `cpython` |
| `gens/consumers/` | word stream → big integer / byte string | `words` (generic), `freelip` (zrandomb), `java` (nextBytes, BigInteger), `cpython` (getrandbits), `gmp` (urandomb/urandomm/2.x glue), `maple` (base-10¹² chain); PARI's `randomi` lives in `core/pari.py` |
| `gens/draw.py` | `draw(n)` adapters for shuffles: `% n`, high-multiply, float scaling, rejection (Java / PARI / mod-bias rules) | |

Every generator exposes `seed(x)`, `next_raw()` and its native outputs.
`gens/rand48.py` and `gens/freelip.py` are compatibility shims for the
earlier single-file API (`seeds/reproduce.py` imports them).

**Verification.** `python3 gens/test_vectors.py` (stdlib only, ≈15 s) runs
196 checks and exits non-zero on any failure. Vectors live in `gens/vectors/`
with provenance; `gens/ref/` holds the programs that produced the
reference-runtime vectors (`build.sh` regenerates them: system glibc, OpenJDK
21, libgmp 6.3.0 from the gmpy2 wheel, cypari/PARI 2.15.4, CPython 3.13, the
original FreeLIP `lip.c`). A row is **verified** only when an independent
spec/source-embedded vector *and* a runtime/C vector both pass (operating rule 4).
Fetched-source URLs and SHA-256s: `research/gens.md`.

## Catalogue

| generator | recurrence / state | output | seeding idioms | era / users | test method | vector sources | status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `rand48` family (`core/rand48.py`) | X ← 0x5DEECE66D·X + 0xB mod 2⁴⁸ (a, c changeable by `lcong48`) | `drand48` X/2⁴⁸; `lrand48` X≫17; `mrand48` X≫16 as int32; `byte` X≫40 = (int)(drand48()·256) = lrand48()≫23; `erand48/nrand48/jrand48` on caller xsubi | `srand48(s)`: (s&2³²−1)≪16 \| 0x330E; `seed48(v)`; `lcong48(p)`; unseeded SysV 0x1234ABCD330E, unseeded glibc 0 | AT&T 1988 → every SysV/BSD/glibc libc; the 1997–98 NIST seed runs | illumos DRIVER comment; GSL rand48 10000th; system glibc: all entry points, blocks 1..8000 of the six prime runs (863711343, 863966734, 871002724, 871696354, 872952608, 891607927; 20×byte) and four binary runs (446413329, 446413432, 446413509, 446413564; 5×lrand48) via FNV-folded digests + first/last blocks; OpenSSL SEEDs of the ten prime curves at their published block indices | `parsed_sources.json` (illumos, GSL), `rand48_runtime.json`, `data/params/prime_curves_openssl.json` | **verified** (spec + runtime) |
| `rand()` table (`core/lcg.py` `RAND_TABLE`) | ansi_c / v7 / watcom: 1103515245·X+12345 mod 2³², bits 16..30; bsd43_rand: same, bits 0..30; msvc: 214013·X+2531011 mod 2³², bits 16..30; borland_rand/lrand: 22695477·X+1; minstd0: 16807·X mod 2³¹−1; minstd: 48271; randu: 65539·X mod 2³¹; vax: 69069·X+1 mod 2³²; borosh13 | per row | `srand(s)`: X = s; unseeded X = 1 | C89 example; V7/SysV; 4.3BSD/SunOS; MSVC; Borland; Park–Miller (Apple CarbonLib, C++ minstd_rand0); IBM; VMS | GSL 10000th values (rand, randu, minstd, vax, borosh13); C++ [rand.predef] 10000th (minstd_rand0/minstd_rand); C transcriptions compiled with gcc (10 outputs, seeds 1/12345) | `parsed_sources.json`, `rand_table_runtime.json` | **verified** for bsd43_rand, minstd0, minstd, randu, vax, borosh13 (spec + C); ansi_c/v7/watcom/msvc: C transcription only (same fetched source as the port) — *single-path*; borland: Wikipedia-only constants ([FS]) — *unverified constants* |
| `FreeBSD12Rand`, `GlibcRandR` (`core/lcg.py`) | FreeBSD 12 do_rand: minstd0 inside a +1/−1 transform; glibc rand_r: three 2³² LCG steps, 11+10+10 bits | 31-bit | ctx = seed; unseeded 1 | FreeBSD ≥ ~2005; glibc | C transcription (gcc) | `rand_table_runtime.json` | single-path (C transcription of the same source) |
| BSD `random()` (`core/bsd_random.py`) | additive feedback x[f] += x[r] on a table of deg 7/15/31/63 (TYPE_1–4), TYPE_0 = LCG | (x[f] mod 2³²) ≫ 1 | `srandom(s)` fills the table with **bsd** 1103515245·x+12345, **libc5** 1103515145·x+12345, or **glibc2** 16807·x mod 2³¹−1, then discards 10·deg; unseeded = srandom(1) | 4.3BSD/SunOS/BSD-era Unix; Linux libc5; glibc 2 (`rand()` == `random()` TYPE_3) | 4.3BSD and glibc compiled-in `randtbl` regenerated from srandom(1); GSL 10000th outputs for all 3 forms × 5 sizes | `parsed_sources.json` | **verified** bsd & glibc2 (source table + GSL); libc5: GSL only ([FS]) |
| FreeLIP `zrandom` (`core/freelip.py`, `consumers/freelip.py`) | zseed ← zseed·3¹²¹ mod 2¹⁰⁷−1 | `zrandom(b)`: rejection to a multiple of b, then zseed mod b; `zrandom(RADIX)` = low NBITS bits; `zrandomb(B)`: len(B)+1 limbs MSB-first mod B; NBITS 26 (`-DSINGLE_MUL`), 30 (default), 62 (`-DALPHA`) | `zrstarts(s)`: zseed = s; `zrstart(S)`: S mod p; unseeded 7157891 | LIP 1989 / FreeLIP 1997, early NTL; the X9.62 example and P-192 base points | six base points: seeds 20000→prime192v1 (candidate 2), 20420→prime239v1 (3), 20507→prime239v2 (2), 20509→prime239v3 (1), 20512→prime192v2 (5), 20517→prime192v3 (1), 7 discarded limbs, NBITS 26, x from zrandomb(p) until x³−3x+b is a square; original `lip.c` compiled `-DALPHA` (NBITS 62) for 10 seeds: 12 limbs, zrandom(1000), zrandomb(p192) | `data/params/prime_curves_openssl.json`, `freelip_runtime_nbits62.json` | **verified** (base points + original C at NBITS 62); NBITS 26/30 original-C runs impossible on this LP64 host (see research/gens.md) |
| PARI ≤ 2.3 (`core/pari.py` `PariLCG`) | seed ← 1000276549·seed+12347 mod 2³¹ | `random()` = rand31; `pari_rand()` word from 16-bit chunks (rand31≫12)&0xffff, high first; `randomi(N)` words MSW-first, top word rescaled by high-multiply with MSW(N)+1 | `setrand(s)`; default 1 | PARI 1.39–2.3.5 (1990s–2010) | 2.3.5 test suite `setrand(1); random()\10^8` (75 values, column-major matrix fill) | `parsed_sources.json` | rand31 **verified** (spec); `randomi` consumer: port of source, no 2.3 runtime — *unverified* |
| PARI ≥ 2.5 xorgens (`core/pari.py` `PariXorgens`) | Brent xor4096i: 64×64-bit words, Weyl 0x61C8864680B583EB | `rand64`, `random()` = rand64≫33, `random(N)` (random_Fl / randomi 2.15) | `setrand(v)` one word → init_xor4096i; default 1 | PARI 2.5+ (2011–) | cypari 2.15.4: random(), random(N) for 8 shapes × 6 seeds | `runtime_python_pari_gmpy2.json` | **verified** (source + runtime) |
| Maple ≤ 9.5 (`core/maple.py`) | s ← 427419669081·s mod 999999999989 | `rand()` = s; ranges by `irem`; wide ranges by base-10¹² chaining | `SetState`/`_seed`; default 1 | Maple V–9.5 (Waterloo/Certicom era) | help-page examples: state 1 and 1234567, ranges 1..6, 10¹⁰, 1000..2000, 10³² | `maple_spec.json` | spec only (no Maple runtime) — recurrence + consumer match 40 published values |
| GOST R 34.10-94 (`core/gost.py`) | y ← 19381·y+c mod 2¹⁶; y ← 97781173·y+c mod 2³² | procedures A/A′/B/B′ → (p, q) | x0, c from the parameter set | GOST R 34.10-94 / CryptoPro (RFC 4357) | all 8 RFC 4357 §11.3 parameter sets reproduce p and q (TestParamSet by procedure A, seven 1024-bit sets by B′) | `gost_rfc4357.json` | **verified** (two independent primary vectors: test set + CryptoPro sets). Step 9 needs the **ceiling** in its first term: with Bouncy Castle's floor, CryptoPro-B fails |
| MT19937 (`core/mt19937.py`, `seeding/mt19937.py`) | standard twist/temper | `genrand_int32`, `genrand_res53` | `sgenrand_1998` (69069 multiplicative), `init_1999` (69069 LCG halves), `init_genrand` 2002, `init_by_array`, CPython key | 1998–; CPython 2.3+, GMP ≥ 4.2, Maple ≥ 10 | authors' `mt19937ar.out` (1000 outputs of init_by_array{0x123,…}); GSL 1000th for 1998/1999/2002 seed 4357; C++ 10000th seed 5489 | `parsed_sources.json` | **verified** |
| `java.util.Random` (`core/java.py`, `consumers/java.py`) | 48-bit LCG 0x5DEECE66D/0xB | `next(bits)`, `nextInt`, `nextInt(bound)`, `nextLong`, `nextDouble`, `nextBytes` (little-endian words), `BigInteger(numBits, rnd)` (big-endian bytes, masked top) | `setSeed`: (seed ^ 0x5DEECE66D) & 2⁴⁸−1 | JDK 1.0 (1996) – | OpenJDK 21 for 7 seeds | `java_runtime.json` | **verified** (source constants + runtime) |
| GMP (`core/gmp.py`, `consumers/gmp.py`, `seeding/gmp.py`) | era 2: X ← aX+c mod 2^m2exp with the randlc2s table (size 32 → m2exp 64, a=0xBAECD515DAF0B49D); era 3: MT with `randseed_mt` (mod 2¹⁹⁹³⁷−20027, +2, ^0x40118124 mod 2¹⁹⁹³⁷−20023, warm-up 2000); era 1: `mpz_random` limbs from libc `random()`/`mrand48` | `urandomb` (LC: top-half chunks LSB-first, last chunk low bits, limb-exact incl. odd m2exp; MT: 32-bit words), `urandomm` (80-try rejection) | `gmp_randseed(_ui)`; unseeded MT = seed 5489 | GMP 3.0–4.1 (2000–05) LC default; GMP ≥ 4.2 MT default; GMP 1–2 libc glue | libgmp 6.3.0: 6 sizes × 4 seeds × 13 widths, explicit LC (incl. m2exp 31), MT 6 seeds, urandomm; gmpy2 7 seeds | `gmp_runtime.json`, `runtime_python_pari_gmpy2.json`, table in `parsed_sources.json` | **verified** LC + MT (source + runtime); era-1 glue: source only, no 2.x runtime — *unverified* |
| CPython (`core/cpython.py`, `consumers/cpython.py`) | MT19937 | `getrandbits(k)` (LSB words, last word keeps its top bits), `random()`, `_randbelow` | int seed → init_by_array(32-bit LE chunks of \|seed\|) | Python 2.3+ / 3.x | CPython 3.13 for 9 seeds | `runtime_python_pari_gmpy2.json` | **verified** |
| Wichmann–Hill (`core/cpython.py`) | AS 183 triple LCG | `random()` | Python 2.2 `seed(int)` divmod form; `whseed` | Python ≤ 2.2 (1992–2002) | — | — | **unverified** (ported from the 2.2 source; no Python 2 runtime, no published vector fetched) |

Default-unseeded streams (PROPOSAL.md §4 "default stream" class): SysV
drand48 `0x1234ABCD330E`, glibc drand48 `0`, `rand()` 1, `random()` =
srandom(1) (two tables), PARI 1 (both eras), Maple 1, GMP-LC 0 / GMP-MT 5489,
FreeLIP 7157891, MT reference 4357 (1998/1999) / 5489 (2002), Java (none —
time-seeded).

## Regenerating vectors

```
VENV=/path/to/venv LIPDIR=/dir/with/lip.c DLROOT=/dir/with/dl_gens_* bash gens/ref/build.sh
python3 gens/test_vectors.py
```
