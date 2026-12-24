# Gate 0 report — environment and ground truth

**Status: READY FOR SIGN-OFF, with four named open items.** Written 2026-12-24 after wave 1 (`ebe2102`) and wave 2 (`8f0a762`, `4a1ae08`). Every number below was regenerated inside this repository by the command shown (CLAUDE.md rule 11); the sandbox pilot's figures (PROPOSAL Appendix A) are cited only for comparison.

**Gate 0 criterion** (PROPOSAL Phase 0): every regression test passes; the generator library reproduces its vectors; this report holds the benchmark table and the pinned-source manifest.

Legend: `[x]` done in repo · `[~]` partial (scope stated) · `[ ]` open · `[–]` n/a

## 0.1 Reproduce the published result

| | Item | In-repo result | Command |
| --- | --- | --- | --- |
| [x] | PARI with `seadata`, `fpylll`, SEA at 521 bits | `scripts/setup_env.sh` verified from a clean checkout (20 s cached / ≈2 min cold); P-521 full count 66.6 s | `bash scripts/setup_env.sh` |
| [–] | Docker pin | Replaced by the setup script + pinned pip set; a Dockerfile adds nothing the script does not reproduce | — |
| [x] | Ten prime + four binary seeds from `srand48`/`drand48`/`lrand48`, independently written | `gens/core/rand48.py` re-implemented from illumos/glibc C; bit-exact vs system libc for blocks 1..8000 of all ten runs; all ten OpenSSL seeds at the published indices | `python3 gens/test_vectors.py` → 196/196 |
| [x] | Six FreeLIP base points from `zrandom` | regenerated from OpenSSL params with 7 discards, seeds 20000/20420/20507/20509/20512/20517; original `lip.c` compiled (NBITS 62) as second vector | same |
| [x] | `srand48` state from the 20 seed bytes alone, no timestamp | **all ten** prime seeds recovered (dim 6–7 suffice; PARI `qflll` and fpylll agree); rewind gives the ten timestamps at the published blocks and surfaces the two documented chance hits | `python -m solvers.tests` → 139/139 (quick 457 s; `--full` 2914 s) |

## 0.2 Pinned primary sources (`data/params/SOURCES.json`)

| Document | SHA-256 prefix | Matched? |
| --- | --- | --- |
| FIPS 186-2 | `7384ae9ddbf8e36e` | [x] |
| ANSI X9.62 draft 1998-09-20 | `6cb44495bf816008` | [x] |
| FIPS 186 (1994) | `1ee5bf0d397dbd51` | [x] (csrc URL 404s; found at nvlpubs, same hash) |
| FIPS 186-1 | `b2701fb61cb7fd3e` | [x] |
| FIPS 186-4 | `081dcccbcd8a1ffe` | [x] (first pinned) |
| SP 800-186 | `53c7cf3340528aaa` | [x] |
| SEC 2 v1.0 / v2.0 | `d1b16728ad83888f` / `87b8f3703364ed5b` | [x] |
| NIST "Recommended Elliptic Curves" 1999-07 | `5920a161d9706d39` | [x] |
| SP 800-90A (2012) — Dual_EC P, Q | `57bb40e479fd08a8` | [x] (first pinned) |
| J08nY/std-curves | git `f2611a6b…` | [x] |
| X9.62 working draft 1997-11-17 | — | [ ] **open** (archive-track item; no URL on record) |

- [x] Every constant parsed by script (`data/params/parse_sources.py`); all ten documents re-fetched into a fresh directory with identical hashes (`fetch_sources.py`).
- [x] Second-source cross-check: OpenSSL 3.0.13 explicit params + std-curves + arithmetic checks, **0 disagreements** across 8–10 sources per curve (`data/params/crosscheck.py` → `crosscheck.json`).
- [~] Prior-art sweep (rule 12): `registry/prior_art.yaml` still has 13 `url: null`; Codex's `research/prior_art.md` holds 12 full digests to be merged — **open**. Valsorda's public list was not re-fetched; the census agrees with Appendix A's transcription of it.

## 0.3 Generation procedures (`x962/`, `curves/`)

| | Item | In-repo result | Command |
| --- | --- | --- | --- |
| [x] | Prime `seed → c → b`, both roots, published-root record | all ten reproduce the published `b`; QR root for the nine `p ≡ 3 mod 4`, P-224 = negative of the Tonelli–Shanks root (non-residue 11) | `python3 -m x962.test_x962` → 16/16 |
| [x] | Hash-length readings | 1998 reading (clear top bit) 10/10; "keep top bit" 6/10; others 0/10 — settled (`x962/results.json`) | same |
| [x] | Binary `seed → b` (Gaussian normal basis → polynomial) | all five B-curves **incl. B-163** bit-for-bit; conversion matrix independently confirmed (GNB rule is a ring homomorphism) | same |
| [x] | Point counting + PARI-independent certificate | published orders of all ten prime curves; certificate accepts all, rejects a planted wrong order | `python -m curves.test_curves` → 6/6 |
| [x] | GF(2^m) counting path (needed by Phase 1 Step 2) | PARI `ellcard` over `ffgen` reproduces `h·n` for all ten NIST binary curves; 1,100 random controls | `python phases/p1/binary/test_binary.py` → 5/5 |

## 0.4 Generator library (`gens/`)

| | Item | In-repo result |
| --- | --- | --- |
| [~] | Two independent vectors per catalogue entry (rule 4) | **Tier 1 complete** (rand48 family, FreeLIP, rand table ×12, random() ×3 inits ×4 sizes, GOST LCGs + procedures A/A′/B/B′ vs all eight RFC 4357 sets); **Tier 2 complete** (PARI 2.3 LCG, xorgens, Maple, Java, MT19937 ×3, GMP ×3 eras, CPython). ≈20 of the §4 catalogue's 55 entries; not yet: MIRACL, LiDIA, Crypto++, SHA1PRNG, Delphi/VB/MATLAB, KISS/R250/TT800/ISAAC, the structured-seed generators (X9.17/RSAREF/BSAFE/SSLeay). These are **Phase 2 prerequisites**, not Gate 0 blockers. |
| [x] | `lrand48` and FreeLIP from C sources, vs compiled C | yes (illumos + glibc; `lip.c` at NBITS 62 — the 32-bit build needs a 32-bit toolchain this box lacks) |
| [ ] | Flip `generator_verified: true` on registry rows | **open** (bookkeeping; validator warns until done) |
| [x] | Finding | GOST Procedure step 9 needs a **ceiling**; Bouncy Castle's floor fails CryptoPro-B. glibc's unseeded `drand48` state is 0, not SysV `0x1234ABCD330E` — two default streams. |

## 0.5 Shuffle-tooling regressions (`solvers/shuffle.py`)

| | Item | Status |
| --- | --- | --- |
| [x] | Three Fisher–Yates inverses round-trip; BM/lag tests | in `solvers/tests.py` |
| [ ] | MD2 / RC2 tables from π digits; synthetic S-box set from a known seed | **open** — Phase 6 prerequisite, not a Gate 0 blocker |
| [–] | TKlog π reproduction | registered as pilot row; Phase 6 work |

## 0.6 Benchmarks (in-repo; 4-core box shared with other jobs, load 3–5, so absolute CPU is 10–30 % pessimistic)

| bits | 192 | 224 | 239 | 256 | 384 | 521 |
| --- | --- | --- | --- | --- | --- | --- |
| CPU-s / candidate, early abort | 0.026 | 0.051 | 0.060 | 0.087 | 0.43 | 1.83 |
| non-aborted `ellsea` avg (s) | 0.80 | 1.23 | 1.79 | 2.14 | 17.0 | 65.1 |
| quiet-box full count (`curves/timing.json`) | 0.71 | 1.43 | 2.73 | 1.47 | 14.6 | 66.6 |

- Census of 38,900 candidates (six runs; 192/224/239/256 to 8000, P-384 to 5500, P-521 to 1400): 3,832 s wall with 2 workers, 6,731 CPU-s of SEA. Projected 10,000 candidates per size: 415 CPU-min (≈13 min on 32 cores). Command: `python phases/p1/census.py run --workers 2 && python phases/p1/census.py finalize && python phases/p1/census.py bench`.
- Early-abort soundness: 231 aborted curves recounted without abort, **0 false aborts** (`census.py audit`).

## 0.7 Registry and bookkeeping

| | Item | Status |
| --- | --- | --- |
| [x] | Ledger, families, prior-art, budget, validator | `python3 registry/validate.py` → 0 errors, 42 warnings (deliberate flags) |
| [x] | Wave-2 rows merged with commit hashes (`8f0a762`); `p1-census-freeze` supersedes `p1-census-pilot` | yes |
| [x] | Open accounting question decided | lead ruling appended to `phase1_families.yaml`: the 2,952 mechanism parameterizations count (mechanism track); public features do not consume the pre-registered budget but bar post-hoc feature claims |
| [ ] | Supersede remaining `provenance: pilot` rows (Phase 2/3/6 pilot results) | **open** — each is re-run in its own phase, not at Gate 0 |

## 0.8 Results obtained while building (registered; see `registry/hypotheses.yaml`)

- **Phase 1 Step 1 census frozen** (`data/candidates/`, MANIFEST sha256): exact reproduction of every Appendix A list; three further length-excluded candidates past the published indices (prime192 6402, 7549; P-224 7449); MOV/anomalous confirmed dead features; the four prime239 length-rule discriminators confirmed.
- **Phase 1 Step 2 binary runs** (`phases/p1/binary/`): in all four runs the published candidate is the **first and only acceptable candidate**; zero skipped. A 1/2 random filter is disfavoured at 2⁻⁴ on these runs; whatever skipped prime candidates did not act on the binary runs or is prime-field-specific. Four positive held-out labels.
- **Phase 5 GOST** (`phases/p5/`): the CryptoPro-C prime is bit-exactly Procedure A′ (`x0=3, c=0x123`), uniquely recovered from the `p−1` chain; method control recovers all eight published RFC 4357 seeds; planted 100/100, random 0/1000; no other GOST-2001/2012 prime has a chain. **Ruled Tier B** (rule-5 one-target cap). `x0=2` already gives `p ≡ 3 mod 4`; `c=0x123` is an unexplained ≈9-bit choice.

## 0.9 Gate 0 decision

- [x] All regression tests pass: `gens` 196/196 · `x962` 16/16 · `curves` 6/6 · `solvers` 139/139 (full controls) · `census` 136/136 · `binary` 5/5 · `p5` 16/16 · `registry/validate.py` 0 errors. Each re-run by the lead, not only by its builder.
- [x] Generator library reproduces its vectors (≈20/55 catalogue entries with two vectors each; tier 1 and tier 2 complete).
- [x] Benchmark table filled with in-repo numbers.
- [x] Pinned-source manifest matched (10/10; none mismatched).
- [~] Prior-art sweep: partial (URLs/digests to merge from Codex's work).
- [ ] **User sign-off (rule 6).**

**Open items carried past the gate** (none blocks Phases 1/2/5/6 starting): (1) merge Codex's bibliography into `registry/prior_art.yaml` and pin Valsorda's list; (2) flip `generator_verified` flags; (3) remaining catalogue generators before the Phase 2 B-163 sweep; (4) the 1997-11-17 X9.62 draft (archive track); (5) MD2/RC2 shuffle regressions before Phase 6.

**Recommendation:** pass Gate 0. Start Phase 1 Steps 3–5 (pre-registered families on the frozen census; mechanism track with the new binary-run constraint) and Phase 5's remaining GOST siblings in parallel.
