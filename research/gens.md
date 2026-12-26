# research/gens.md — generator library notes (Phase 0, builder key `gens`)

Date: 2026-12-24. Scope: `gens/` only. Tags: `[FP]` fetched primary, `[FS]`
fetched secondary, `[C]` computed here, `[MU]` memory, unverified.

Result: `python3 gens/test_vectors.py` → **196 passed, 0 failed** (stdlib
only, ≈15 s; also passes under the project venv). Everything below that says
"verified" means both an independent spec/source vector and a reference-runtime
or C vector pass in that run.

## 1. What was built

Three layers (PROPOSAL.md §4) under `gens/`: `core/` (11 modules), `seeding/`
(8), `consumers/` (6), plus `draw.py`, `test_vectors.py`, `README.md`
(catalogue table), `vectors/*.json` (10 files, each with provenance), and
`ref/` (the C/Java/Python programs that produced the runtime vectors, plus
the parsers that extracted tables from the fetched sources). The earlier
single-file `gens/rand48.py` / `gens/freelip.py` were replaced by shims that
re-export the new implementation with the same names (`seeds/reproduce.py`
imports `Rand48, jump_state, srand48_state` — checked, still works).

## 2. Fetched sources (URL — SHA-256 — use)

All fetched 2026-12-24 with curl through the proxy into `SCRATCH/dl_gens_*`
(not stored in the repo). Parsed by script where a table or long value was
needed (`gens/ref/parse_sources.py`, `gens/ref/parse_rfc4357.py`).

| file | URL | sha256 | tag |
| --- | --- | --- | --- |
| illumos drand48.c | https://raw.githubusercontent.com/illumos/illumos-gate/master/usr/src/lib/libc/port/gen/drand48.c | 64228d229dbc99a8b0776cdc7cb1c3018bb7067006593b4f3ea0259ec8af0634 | [FP] AT&T 1988 code; SysV default X0/X1/X2; DRIVER vector |
| glibc drand48-iter.c | https://raw.githubusercontent.com/bminor/glibc/master/stdlib/drand48-iter.c | 9f948a780b9463a1e0a9f068817d92d9e2642be218fc2a32dcc7a769b089f45b | [FP] |
| glibc srand48_r.c / seed48_r.c / lcong48_r.c / erand48_r.c / nrand48_r.c / jrand48_r.c | …/stdlib/<name> | e66f5054…, ce460903…, 3f1db9ba…, 3af0c614…, 95853b93…, 8fc30bd2… | [FP] |
| glibc rand_r.c / rand.c / random.c / random_r.c | …/stdlib/<name> | 7f66ff2e…, dc8f9113…, a430dd68…, 4c8ffca5… | [FP] glibc randtbl, srandom_r, TYPE table |
| 4.3BSD random.c | https://raw.githubusercontent.com/dspinellis/unix-history-repo/BSD-4_3/usr/src/lib/libc/gen/random.c | 7a6d383a4a285be7e87c450499c9935f3a699edd1de096b4453516782fbac4a8 | [FP] 1983 Berkeley: randtbl, srandom, random |
| 4.3BSD compat-4.1/rand.c | …/BSD-4_3/usr/src/lib/libc/compat-4.1/rand.c | 1b478c9f8190ab0346080b3fb0db8167ba0be6afd1d8aa691e989697c3720ab1 | [FP] 31-bit rand() |
| V7 rand.c | …/Research-V7/usr/src/libc/gen/rand.c | eeb74ff04532d40865d7031619bb670ea3f82c3b4851794bb23be0412afd3bdb | [FP] 15-bit rand() |
| FreeBSD 12.0 rand.c | https://raw.githubusercontent.com/freebsd/freebsd-src/release/12.0.0/lib/libc/stdlib/rand.c | 431f0ae42f5dc153886a31e976657aa61b1055576a96bfe27359ad354ffbbe75 | [FP] Park–Miller with range transform |
| Wine msvcrt/misc.c | https://raw.githubusercontent.com/wine-mirror/wine/master/dlls/msvcrt/misc.c | 03556a45bd24a409ef796d8b47d5068ecffc17d99cf8a2d25470a2d8ecf9b96b | [FS] MSVC rand() (214013, 2531011) — Wine's own comment cites Wikipedia; MS CRT source not fetched |
| Open Watcom rand.c | https://raw.githubusercontent.com/open-watcom/open-watcom-v2/master/bld/clib/math/c/rand.c | bc97bf357dfb676e36b2110255cb014e8b4a9efa098135c95ddf37734557a287 | [FP] |
| C89 draft | http://port70.net/~nsz/c/c89/c89-draft.html | 00eed93f797a573c6a8efbd62771047654210101e34fbace0d0e98281792bb02 | [FP] §4.10.2.2 portable rand example |
| Wikipedia LCG | https://en.wikipedia.org/wiki/Linear_congruential_generator | dea0185a65506c4e9a3029dd754fee5e8bba57e3009adb6934f6b922b87d058a | [FS] only source reachable for Borland 22695477/1, VAX 69069/1, RANDU 65539 |
| C++ draft [rand.predef] | https://eel.is/c++draft/rand.predef | 551266851753f539e8367d54ecb29ce453af86aa03952475b9fc2b04e246a4de | [FP] 10000th outputs of minstd_rand0 (1043618065), minstd_rand (399268537), mt19937 (4123659995) |
| GSL rng/test.c | https://git.savannah.gnu.org/cgit/gsl.git/plain/rng/test.c | 1ad2a13965855ee95db21458aa5cdbdb9c6f1e1417e18d421c63af560b9174aa | [FS] 10000th/1000th test values (rand, randu, minstd, vax, borosh13, rand48, random*_bsd/libc5/glibc2, mt19937/_1998/_1999) |
| GSL rng/rand.c, minstd.c | same host | 5e43228a…, 3306022b… | [FS] |
| GSL rng/random.c, randu.c, vax.c, mt.c, rand48.c, borosh13.c | https://raw.githubusercontent.com/ampl/gsl/master/rng/<name> (savannah 502'd) | 91ddd027…, 8fcef705…, 4334afa5…, 3b9922cc…, 3f693531…, af9a1c7b… | [FS] libc5 multiplier 1103515145; MT 1998/1999 seedings and constants; GSL rand48 seeding |
| mt19937ar.out | http://www.math.sci.hiroshima-u.ac.jp/m-mat/MT/MT2002/CODES/mt19937ar.out | be6d89fbf6ffdd1b67ce830abda146b53a55a55e8fb2f0038413acee5779f683 | [FP] authors' 1000 outputs. The .c files on that site returned an anti-bot HTML page every time (12 KB "loading" page); constants were taken from GSL mt.c and CPython _randommodule.c instead |
| CPython _randommodule.c (main) | https://raw.githubusercontent.com/python/cpython/main/Modules/_randommodule.c | 5b1ded4bb2b129f091dcf21bb68702e315626c2713e366fdb00d59dea0b5ba20 | [FP] init_by_array, random_seed (32-bit LE chunks of \|n\|), getrandbits |
| CPython v2.2.3 Lib/random.py | https://raw.githubusercontent.com/python/cpython/v2.2.3/Lib/random.py | 488f12fc6f9e09130841071ecb17bdc9146a20263f5c7a63bd73fe3f8968d9e9 | [FP] Wichmann–Hill, seed(), whseed() |
| CPython v2.3.7 random.py / _randommodule.c | …/v2.3.7/… | 71e2e04d…, 4ed52c6b… | [FP] 2.3 seeding (same chunking) |
| OpenJDK Random.java | https://raw.githubusercontent.com/openjdk/jdk/master/src/java.base/share/classes/java/util/Random.java | 254dd5b5b2d6901d70b33be3b3d410ede53c5ed041342a608919e15b966198ea | [FP] |
| OpenJDK BigInteger.java | …/java/math/BigInteger.java | 6d69a1356a1c389bbc9bacc5e7b702c1f2659d6fd1505e2775048467a1d65191 | [FP] BigInteger(numBits, rnd) / randomBits |
| RFC 4357 | https://www.rfc-editor.org/rfc/rfc4357.txt | 384473bcec574b8934e45346006d91efaff7f92bdfd868ec3913cc713f6e21d2 | [FP] §11.3 GOST R 34.10-94 parameter sets with x0/c |
| Bouncy Castle GOST3410ParametersGenerator.java | https://raw.githubusercontent.com/bcgit/bc-java/main/core/src/main/java/org/bouncycastle/crypto/generators/GOST3410ParametersGenerator.java | 6600882dc9adbe8c47c23871fcf827e402a64b094168850d7afea6537e66408f | [FS] reference structure of procedures A/A′/B/B′ |
| FreeLIP 1.1 lip.c / lip.h / lippar.h (mirror 1) | https://raw.githubusercontent.com/lrobot/freelip/master/{lip.c,lip.h,lippar.h} | 46dc2047…, 9918f9ac…, 217caed7… | [FP] "Copyright Arjen K. Lenstra, 1989-1997", Citibank address → FreeLIP 1.1 |
| LIP 1.0 lip.c / lip.h (mirror 2) | https://raw.githubusercontent.com/oreparaz/crypto-archeology/master/freelip_1.0/{lip.c,lip.h} | 5c507451…, 6f71e725… | [FP] "Copyright 1989", Bellcore address. `zrstarts/zrstart/zrseed/zrandom/zrandomb` are **byte-identical** in both (checked by diff), so the random code did not change between LIP 1.0 and FreeLIP 1.1. cr.yp.to/speed/mult/freelip.html has no download link; the Debian `bo` archive index has no freelip package |
| GMP 2.0.2 / 3.1.1 / 4.1.4 / 6.3.0 tarballs | https://ftp.gnu.org/gnu/gmp/<name> | b6a3dc6b…, 6b3d878b…, 1a6ed0ea…, a3c2b802… | [FP] mpz/random.c + urandom.h (2.0.2); rand.c table + randraw.c (3.1.1); randdef.c = lc_2exp_size(32) (4.1.4); rand/randlc2x.c, randlc2s.c, randmt.c, randmts.c, randdef.c, mpz/urandomb.c, mpz/urandomm.c (6.3.0) |
| PARI 2.3.5 | http://archive.debian.org/debian/pool/main/p/pari/pari_2.3.5.orig.tar.gz (pari.math.u-bordeaux.fr resets scripted connections) | 47ddae1af73b4476660d2a89338483949067a97ffb8758c82e8189dfa4c89d88 | [FP] src/kernel/none/mp_indep.c pari_rand31/pari_rand/randomi; src/test/in/compat line 379 + src/test/32/compat expected output |
| PARI 2.15.2 | http://deb.debian.org/debian/pool/main/p/pari/pari_2.15.2.orig.tar.gz | b04628111ee22876519a4b1cdafb32febaa34eafa24f9e81f58f8d057fbee0dd | [FP] src/basemath/random.c (xorgens, setrand, randomi, random_Fl) |
| Maple help: RandomTools/LinearCongruence, …/NewGenerator, …/GenerateInteger, …/SetState | https://www.maplesoft.com/support/help/Maple/view.aspx?path=RandomTools/LinearCongruence{,/NewGenerator,/GenerateInteger,/SetState} | f22d41e9…, ac7e0d7a…, a5a7f608…, 4e1b6ad5… | [FP] recurrence (p = 427419669081, n = 999999999989), "same algorithm that was used by rand in Maple versions up to and including 9.5", example outputs |
| Maple help: rand, rand(deprecated) | …path=rand, …path=rand(deprecated) | c4c3e39a…, 58f011b2… | [FP] current rand is MT; no constants |

Reference runtimes used (`gens/ref/build.sh`): system glibc (Ubuntu, gcc),
OpenJDK 21.0.13.1, libgmp 6.3.0 (the `.so` + `gmp.h` bundled in the gmpy2
2.3.2 wheel; no system gmp-dev), cypari 2.5.x / PARI 2.15.4, CPython 3.13.18,
gmpy2 2.3.2.

## 3. Findings and decisions

### rand48
- Ported from the illumos `next()` (three 16-bit limbs) and glibc
  `__drand48_iterate`; both reduce to X ← aX + c mod 2⁴⁸. `lrand48 = X≫17`
  (illumos `(x[2]<<15) + (x[1]>>1)`), `mrand48 = X≫16` as int32,
  `drand48 = X/2⁴⁸` (glibc assembles the IEEE double from the 48 bits —
  identical since 48 < 53 mantissa bits). `[C]` the library confirms
  `lrand48()>>23 == (int)(drand48()*256)` and the C program confirmed it in
  glibc over 3000 states (`lrand48_shift23_equals_drand48_byte: true`).
- **Unseeded default differs by vendor** `[FP]/[C]`: SysV/illumos
  `X = 0x1234ABCD330E` (illumos DRIVER comment reproduced: 1623, 3442, 1447,
  1829, 1305 and states 657EB7255101, D72A0C966378, 5A743C062A23); **glibc
  starts at X = 0** (zero-initialised `__libc_drand48_data`; first
  `(int)(4096*drand48())` outputs 0, 4, 170, 723, …). Both are separate
  default-stream hypotheses. GSL's `rand48` seeds seed-0 to the SysV state.
- glibc quirk `[C]`: `nrand48/jrand48/erand48` take xsubi from the caller
  but **a and c from the global buffer**, so a preceding `lcong48()` changes
  them; the C vectors show this and the port models it (`Rand48(state=…, a=, c=)`).
- NIST runs: blocks 1..8000 of all ten `srand48` arguments (six prime runs
  as 20×byte, four binary runs as 5×lrand48) match glibc bit-for-bit
  (FNV-1a-64 fold of all 160 000 bytes/words per run plus first and last
  blocks). The OpenSSL SEEDs of all ten prime curves appear at the block
  indices in `seeds/runs.py` (cross-agent check; passes).
- `jump_state` (affine composition) and `prev_state` kept; a, c parameters
  added for lcong48 streams.

### `rand()` table
- Explicit rows with per-row source. Bit-exact spec vectors: GSL (bsd43_rand
  1910041713, randu 1623524161, minstd0 1043618065, vax 3051034865, borosh13
  2513433025 at 10000, seed 1) and the C++ draft (minstd_rand0/minstd_rand).
  ansi_c, v7, watcom, msvc, borland, FreeBSD12, glibc rand_r have only the
  gcc-compiled transcription of the same fetched source as a second path —
  **single-path**, flagged in README. Borland's constants are Wikipedia-only
  (`[FS]`); no Borland RTL source is reachable. MSVC's come from Wine, which
  itself cites Wikipedia — treat as `[FS]`.
- Modulus note `[C]`: for bits-16..30 outputs the state modulus (2³¹, 2³²,
  2⁶⁴ `unsigned long`) is irrelevant because low 31 bits of aX+c depend only
  on low 31 bits of X; rows use 2³².
- FreeBSD 12's `rand()` is **not** plain minstd: `x = (ctx % 0x7ffffffe)+1`,
  Park–Miller, `x−1`. The 1990s FreeBSD/4.4BSD form (plain 1103515245 LCG,
  then plain Park–Miller ~1998) was not fetched — gap for Phase 3 if a BSD
  box is hypothesised; `minstd0` covers the plain Park–Miller case.

### BSD `random()`
- Three `srandom` fills × five types implemented; `default_table('bsd')`
  regenerates the 4.3BSD compiled-in `randtbl` (32 words, parsed from the
  source) and `default_table('glibc2')` the glibc one, both from srandom(1)
  `[FP]`. GSL's 10000th values for every (form, size) pass; **libc5's
  1103515145 multiplier rests on GSL only** (`[FS]`; no libc5 source found —
  the Debian `bo` index lists libc5 but it was not fetched/parsed).
- 4.3BSD `srandom` does *not* map seed 0 → 1; glibc does. GSL maps 0 → 1 for
  all three. The port follows the sources (bsd: no substitution; glibc2: yes).

### FreeLIP `zrandom`
- `zrandom(b)` is not just "low 26 bits": it rejects states ≥ p − (p mod b)
  before reducing (`[FP]`, lip.c "I agree, this is sick"). For b = 2²⁶ the
  rejection probability is 2⁻⁸¹; implemented anyway. `zrandomb(B)` draws
  **len(B)+1 limbs, most significant first**, normalises, reduces mod B.
  Unseeded first call: `zrstarts(7157891)`.
- NBITS `[FP]`: lip.h default **30**; **26 only with `-DSINGLE_MUL`**; 62 on
  `-DALPHA`. The published base points need 26, so the 1997 build was a
  SINGLE_MUL build (or an NBITS=26 edit).
- **Base points** `[C]`: all six regenerate with 7 discarded limbs, but the
  seed→curve map is *not* the order given in the brief:
  20000→prime192v1 (2nd candidate), 20420→prime239v1 (3rd), 20507→prime239v2
  (2nd), 20509→prime239v3 (1st), 20512→prime192v2 (5th), 20517→prime192v3
  (1st) — found by running every seed against every curve. Candidate = first
  `zrandomb(p)` output whose x³−3x+b is a square mod p.
- **Original C** `[C]`: FreeLIP 1.1 assumes a 32-bit `long`
  (`SIZEOFLONG 4`). On this LP64 host the `-DSINGLE_MUL` (26) build corrupts
  the heap (`realloc(): invalid next size`) and `-DSIZEOFLONG=8` builds loop
  forever; no 32-bit toolchain (`gcc -m32` lacks headers, apt unavailable).
  The `-DALPHA` configuration (NBITS 62, 64-bit long) builds and runs:
  `gens/vectors/freelip_runtime_nbits62.json` (10 seeds × 12 limbs,
  zrandom(1000), zrandomb(p192)) matches the port with `nbits=62`, which
  checks the 3¹²¹ mod 2¹⁰⁷−1 state update, the rejection bound and the
  zrandomb limb order independently of the base points. **Not done:** an
  original-C run at NBITS 26/30 (needs a 32-bit build environment).
- `SINGLE_MUL` is `ILLEGAL` together with `KARAT` (the lrobot `lippar.h`
  sets KARAT), so the 26-bit build needs an empty lippar.h.

### PARI
- 2.3.5 `[FP]`: `random()` = `pari_rand31` (31-bit LCG). The test-suite line
  `setrand(1); a=matrix(3,5,j,k,vvector(5,l,random()\10^8))` (expected
  output in `src/test/32/compat`) reproduces **only when the matrix is
  filled column-major** (a[1,1], a[2,1], a[3,1], a[1,2], …) — gp prints rows
  but evaluates columns first. 75 values match. The `randomi` consumer
  (words MSW-first from 16-bit chunks `(rand31>>12)&0xffff`, top word
  rescaled by `mulll` high half) is ported from `mp_indep.c` for both word
  sizes but has **no runtime vector** (no PARI 2.3 binary; building it was
  out of the time box).
- 2.15 `[FP]+[C]`: xor4096i with PARI's Weyl constant, `setrand` one-word
  seeding, `random()` = `rand64()>>33`, `random_Fl` and `randomi` (64-bit
  packets) — all match cypari for 6 seeds × 8 argument shapes. `setrand`
  rejects seeds ≥ 2⁶⁴ unless they are a full `getrand()` state.

### Maple
- Help pages `[FP]` give the recurrence, 12-digit outputs from state 1 and
  from `SetState(1234567)`, and the base-10¹² chaining procedure verbatim for
  `range = 10^32`. All 40 published values reproduce, including the chain and
  the `Float(M(), -10)` views. No Maple runtime — spec-only.

### GOST R 34.10-94
- Procedures A/A′/B/B′ ported following Bouncy Castle's structure with the
  RFC 4357 parameter sets as vectors (parsed from the ASN.1 dumps; page
  breaks inside INTEGER dumps had to be skipped by the parser — the first
  parse silently truncated three values and produced false failures).
- **All 8 parameter sets reproduce p and q** with a **ceiling** in the first
  term of step 9 (`N = ⌈2^{t−1}/p_{m+1}⌉ + ⌊…⌋`). With Bouncy Castle's floor,
  7 of 8 still pass but **CryptoPro-B fails** — so BC's `divide` is a latent
  bug that happens not to bite for the other sets; the brief's note is
  confirmed by data `[C]`.
- The TestParamSet (procedure A, 16-bit) and the seven CryptoPro sets
  (procedure B′, 32-bit) are two independent primary vectors.

### MT19937
- 2002 `init_by_array({0x123,0x234,0x345,0x456})` reproduces all 1000
  `genrand_int32` values of `mt19937ar.out` (the key is `[MU]` from memory —
  the .out header does not state it — but a 1000-word match makes it
  certain). 1998 `sgenrand` (69069 multiplicative), 1999 (69069 LCG upper
  halves) and 2002 `init_genrand` match GSL's 1000th outputs; C++ 10000th for
  seed 5489 matches.

### Java
- `nextBytes` emits each `nextInt()` little-endian; `BigInteger(numBits)`
  masks the top byte and reads big-endian; `nextInt(bound)` has the
  power-of-two high-multiply path and int-overflow rejection; `nextLong`
  adds a signed low word. All match OpenJDK 21 for 7 seeds, 12 bit-widths.

### GMP
- Era table `[FP]`: GMP 2.0.2 has no state (libc glue: `random()^(random()<<1)`
  per 32-bit limb, `mrand48` on SVR4/HP-UX, Alpha `mrand48|mrand48<<32`);
  GMP 3.0–4.1.4 default = `lc_2exp_size(32)` (m2exp 64, a 0xBAECD515DAF0B49D)
  with the same multiplier table in 3.1.1 (decimal) and 6.3.0 (hex); GMP ≥
  4.2 default = MT with `randseed_mt`.
- `randseed_mt` (mod 2¹⁹⁹³⁷−20027, +2, power 0x40118124 by the exact
  square-and-multiply loop with partial reduction mod 2¹⁹⁹³⁷−20023, bit 19936
  → mt[0], warm-up 2000) matches libgmp for seeds 0, 1, 4357, 5489,
  123456789, 2²⁰⁰+12345 and gmpy2 for a 19937-bit seed; the unseeded
  `default_state` table equals seed 5489.
- `urandomb` on LC: for **odd m2exp** `lc()` returns ⌈m2exp/2⌉ bits while
  `randget_lc` steps by ⌊m2exp/2⌋, so chunks overlap by one bit, OR-ed when
  unaligned and overwritten at limb boundaries; the limb-exact model matches
  libgmp for a = 1103515245, m2exp = 31 (`[C]`). Even m2exp is the simple
  "low bits of the last chunk" rule.
- `urandomm`: 80-try rejection then `r − n`; matches libgmp and gmpy2.
- Era-1 glue has no runtime vector (no GMP 2.x build) — ported from source only.

### CPython
- `getrandbits`, `random()`, `_randbelow` and int seeding match CPython
  3.13 for 9 seeds (incl. 0, negative, > 2⁶⁴). Wichmann–Hill (≤ 2.2) is
  ported from the 2.2.3 source but **unverified** (no Python 2 runtime; no
  AS 183 test vector fetched).

### draw adapters
- `gens/draw.py`: `mod`, `highmul`, `float_scale` (exact when width ≤ 53),
  `drand48_scale`, `rejection` with Java / PARI / mod-bias rules, `Drawer`.
  The Java rule reproduces OpenJDK `nextInt(100)` (checked against
  `java_runtime.json`).

## 4. Not done / caveats (for the registry and Phase gates)

1. FreeLIP original C at NBITS 26/30 (needs 32-bit toolchain); 62-bit
   original-C run done instead.
2. PARI 2.3 `randomi` consumer, GMP 2.x libc glue, Wichmann–Hill: source
   ports without a runtime vector → **not usable for negatives** until a
   period binary is built (PARI 2.3.5 tarball is fetched and hashed; GMP
   2.0.2 likewise).
3. Borland (Wikipedia-only) and MSVC (Wine) constants are `[FS]`.
4. libc5 `random()` multiplier is GSL-only `[FS]`.
5. Not in this delivery (PROPOSAL §4 lists them): MIRACL, LiDIA, Crypto++
   LC_RNG, SHA1PRNG, Delphi/Turbo Pascal (134775813 is in the Wikipedia
   table but no vector), VB `Rnd`, MATLAB v4/v5, KISS/SWB/MWC, R250, TT800,
   ISAAC, FIPS 186 App. 3 / X9.17 / RSAREF / BSAFE / SSLeay structured-seed
   generators. The `rand()`/`random()`/rand48/MT/GMP/PARI/Maple/Java/CPython
   coverage is what the brief marked Tier 1 + Tier 2.
6. The MT `.c` files (1998/1999/2002) could not be fetched from the authors'
   site (anti-bot page); constants come from GSL and CPython sources and are
   confirmed by the authors' `.out` file and GSL's test values.
7. `gens/ref/build.sh` needs `LIPDIR` (fetched lip.c/lip.h) and `DLROOT`
   (download root) to regenerate the FreeLIP and parsed-source vectors;
   without them the committed JSON files are kept.
