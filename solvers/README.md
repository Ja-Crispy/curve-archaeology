# solvers/ — state recovery, rewinding, fingerprinting

Phase 0 machinery from PROPOSAL.md §4 ("solvers/ — expanded"), rebuilt inside
the repository. Everything here is pure Python plus one of `cypari` (PARI
`qflll`) or `fpylll` for LLL; the two backends are interchangeable
(`solvers/_lattice.set_backend`). Findings, provenance and the capacity
table are in `research/solvers.md`.

```
<venv>/bin/python -m solvers.tests          # quick: ~8 min, 10 planted / 20 null per layout (139 checks)
<venv>/bin/python -m solvers.tests --full   # rule-8 sizes: 100 planted / up to 1000 null, ~49 min
<venv>/bin/python -m solvers._params        # re-pin params_openssl.json from the local OpenSSL
```

The test run writes `solvers/test_report_{quick,full}.json` (per-target
numbers: minimal outputs, lattice dimension, hits examined, search/match
bits, control counts).

## Files

| file | what | status |
| --- | --- | --- |
| `_refgens.py` | private bit-exact `rand48` family and FreeLIP `zrandom`/`zrandomb`, re-implemented from POSIX/illumos and `lip.c` | verified: glibc (C) and an independent `__int128` C reference (`_cref/`), plus the published seeds and base points |
| `_params.py`, `params_openssl.json` | curve parameters parsed from `openssl ecparam … -param_enc explicit` with provenance | rule 1 private copy; second source is `data/params/` (lead) |
| `_lattice.py` | LLL (PARI / fpylll / exact Python), Babai, close-vector enumeration, generic hidden-number instance `HNPInstance` | verified through the solvers below |
| `lcg_lattice.py` | truncated-LCG recovery `(a, c, m, shift, width)`: lattice, hidden-bit enumeration, unknown-window sweep, unknown-increment two-word test | **acceptance passed**: all ten prime seeds from their 20 bytes; sweep finds (40, 8) alone |
| `rewind.py` | step back to seeding-form states (`…330E`, exact period 65 536), decode as clocks under 50 transforms | **acceptance passed**: ten srand48 arguments + block indices, both chance hits surfaced |
| `zr_state.py` | FreeLIP `zrandom` state-complete CVP recovery from `x = x_raw mod p`, four layouts, k-enumeration / NAF-region partial mode, close-vector enumeration, seeded sweep, controls | **acceptance passed** with one documented limit (239-bit L+1 layout needs the seeded sweep, see notes) |
| `fingerprint.py` | sliding bit-offset scan over (generator, slicing, consumer) triples with fixed-bit signatures | **acceptance passed** on the four binary seeds (brute force of the 17 hidden bits agrees with the lattice) |
| `seed_sweep.py` | seeding-form states × positions vs a hash table of target windows | skeleton, working core + TODO |
| `default_stream.py` | position scan of unseeded streams (SysV `0x1234ABCD330E`, glibc 0) | skeleton, working core + TODO |
| `shuffle.py` | exact inverses of three Fisher–Yates variants (P and P⁻¹), low-bit periodicity | skeleton, working core + TODO |
| `bm_profile.py` | Berlekamp–Massey, linear-complexity profile, additive-lag test | skeleton, working core + TODO |
| `tests.py` | all of the above, exit non-zero on failure | run before every gate |

## Registry-facing output

Every solver reports `search_bits` and `match_bits` (CLAUDE.md rule 3):

* `lcg_lattice`: `search_bits = log2(m) + log2(windows tried)` (whole state
  space), `match_bits = outputs × width`. Ten prime seeds: 160 vs 48 + 5.4.
* `rewind`: a seeding-form hit decoded into a date window is **not**
  evidence by itself — `search_bits_for(hits, window_seconds)` ≈ 4.4 + 5.6 +
  28.4 ≈ 38 bits for 21 hits × 50 transforms × an 11-year window against a
  32-bit seed value. The evidence is the lattice step (above) and the
  cross-target coincidence (three prime239 curves share one timestamp).
* `zr_state`: `search_bits = 107 + log2(Σ_layouts K)`; `match_bits = bits(p)`.
  P-192 base points: 192 − 150 = 42 (Tier B); P-521 negative covers 159 bits.
* `fingerprint`: `search_bits = 48 + log2(#(offset, slicing, consumer,
  generator) tests)`; `match_bits` = signature bits + value bits of every word
  after the first (binary seeds: 129 vs 56).

## Era / platform notes carried by the solvers

* `srand48` takes 32 bits; the low 16 bits of the state are `0x330E`, so
  seeding-form states recur every 65 536 steps along any rand48 stream.
* The unseeded default state is `0x1234ABCD330E` on SysV/Solaris (illumos
  `drand48.c`) but **0 on glibc** — both are scanned by `default_stream.py`.
* FreeLIP `zrandomb(p)` draws ⌈bits/26⌉+1 limbs most-significant-first and
  reduces mod p; every retry consumes exactly that many limbs; the library
  seeds itself with 7157891 if the program never calls `zrstarts`.
