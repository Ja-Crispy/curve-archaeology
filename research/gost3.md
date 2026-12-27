# research/gost3.md — Phase 5 GOST Tier-A corroboration search (builder key `gost3`)

Date: 2026-12-26. Scope: `phases/p5/tierA/` and this file. Tags: `[FP]` fetched
primary, `[FS]` fetched secondary, `[C]` computed here, `[MU]` memory, unverified.

## 0. Pre-registration (rule 2) — frozen before any search

`phases/p5/tierA/preregistration.yaml`, SHA-256
`529e7eb42bae729df6281772d8d068ddd0625b1b05bc54ac59193b824edf154a`
(computed 2026-12-26 before the first run; `results.json` repeats it).

(sections 1 ff. are written after the runs)

## 1. Bottom line `[C]`

(filled in §9 after the runs — see below)

## 2. Sources `[FP]`/`[FS]` (all fetched 2026-12-26 via the proxy into `SCRATCH/dl_gost3_<n>/`, untrusted, parsed with `python3 -I`)

| what | source | sha256 | tag |
| --- | --- | --- | --- |
| the two 96-byte TC26 twisted-Edwards seeds, their `H512(seed)` and δ | E. K. Alekseev, V. D. Nikolaev, S. V. Smyshlyaev, *On the security properties of Russian standardized elliptic curves*, Mat. Vopr. Kriptogr. 9:3 (2018) 5–32, DOI 10.4213/mvk260, **Appendix C "Curve generation"** (pp. 26–27). Full text `https://www.mathnet.ru/php/getFT.phtml?jrnid=mvk&paperid=260&what=fullt&option_lang=rus` (190 716 bytes, 28 pp., BaKoMa TeX, PDF dated 2018-09-09). DOI confirmed via api.crossref.org (title, journal, 9(3) 5–32, authors). | `db09c78f3b18316f853be1bdb5308763b3cb8e778cb561f2d63b1ee05c0859cd` | [FP]; parsed by `phases/p5/tierA/parse_seeds.py` (pdftotext -layout) → `seeds.json` |
| the Edwards sets' p, a, b, e, d, m, q, x, y, u, v | RFC 7836 App. A.2 (`SCRATCH/dl_gost_2/rfc7836.txt`, fetched by the gost agent) | `f92f3197751c5defd87e54b383d399d27f316761c379403af24efc8471577731` | [FP]; parsed by `parse_seeds.py` (second source for δ = d) |
| 2012-512 Test set a, b, q, x, y (+ every other set) | gost-engine `gost_params.c` (`SCRATCH/dl_gost_6/`) and J08nY/std-curves `gost/curves.json` (`SCRATCH/dl_gost_3/`), both fetched by the gost agent | `e7d84687a5d063ae4a66f8eb0f96f31360aed3765ecf4a8e36061fe1180acc25`, `3f5d3ccda6c88c9ba8e692cd3dbf4f130acec6a751e0d48b7a50ef30da3d8c3c` | [FS] ×2; parsed by `build_params.py` → `params.json` (every value used is equal in ≥ 2 sources; the 2001 sets are equal in all three) |
| Streebog-512 | `gostcrypto` 1.2.5 (PyPI wheel, installed into the repo venv) | wheel `5cfc8b4c33d2a110fea0cfcb693b4a5f2b021004b9cf8d6bba8b78aab23d2001` | [FS] reference runtime; its own 18 hash test vectors pass; independently confirmed here by reproducing the paper's printed `H512(seed)` for both seeds and RFC 7836's `d` |
| R 1323565.1.024-2019 (TC26 "Parameters of elliptic curves…", the recommendation that standardises the Edwards sets) | mirror `https://files.stroyinf.ru/Data2/1/4293730/4293730019.pdf` (16 pp., scanned, noisy OCR layer; also `nd.gostinfo.ru/document/6450987.aspx` card) | `4a448a1bd4cb852d6f51326c830c4e71518e0bf43ff648a615dc1128cf10d0d6` | [FS]; **contains no seeds** (only the DER parameter dumps in Annexes A/B) — not used for any value |

How the paper was reached (gost2 could not): `mathnet.ru` / `mi.mathnet.ru` reset or 503 every scripted
curl through the proxy (http and https, with and without `www`); `doi.org` resolves to `mi.mathnet.ru`
(503); Semantic Scholar's record (paperId e0fd6218…) points its open-access PDF back at mathnet;
CORE 429; archive.org availability API 429; ctcrypt.ru 2017 slide path 404; eprint 2020/097 is a
different paper (OpenSSL curve compliance) and its PDF is 403 here. The session's WebFetch tool
retrieved the mathnet full-text PDF directly (saved binary), which was then hashed and parsed like any
other download. GitHub code search (`"1323565.1.024" seed`, `paramSetA seed Streebog Edwards`,
`"seed" "Streebog" "Edwards" "paramSetC"`, Russian queries) found no library that embeds the seeds
(hits are RFC mirrors, OID tables, KDF code). `gostcrypto` has no curve seeds either.

Prior-art sweep (rule 12, 2026-12-26): web search on the TC26 seed generation turned up only the
DiSSECT standards page (which notes that ANS18 supplies seeds for the twisted-Edwards curves only)
and the RFC 7836 drafts; no public analysis of the seeds' structure or of the 2012-512 test curve's
origin; nothing new on the CryptoPro-C prime.

## 3. What was verified before searching `[C]` (`results/verify_seeds.json`)

- `H512(seed_256A)` and `H512(seed_512C)` computed with gostcrypto equal the paper's printed hashes byte for byte.
- `d_256A = (last 32 bytes of H512) mod p` and `d_512C = H512 mod p` equal the RFC 7836 `d` values
  (the paper says "as only the 512-bit variant was used, the last 32 bytes of the output were taken when
  generating 256-bit curves"); the paper's δ equals RFC `d` in both cases. The pilot's seed → d claim
  (`p5-tc26-edwards-seed-to-d`) is therefore **reproduced** with [FP] seeds.
- `params.json`: 11 sets, every value in ≥ 2 sources, generator on curve for every set; the 2012-512 Test
  set's `a = 7`, `b`, `q`, `x`, `y` come from gost-engine + std-curves (p also from RFC-derived JSON).
- Pre-run primality (PARI): every `b`, `x`, `y` is composite, so the only primes not yet chain-tested are
  the nine distinct curve orders `q` (H2a list).
- `x_{-2^24} = 0x47000003` steps forward 2²⁴ times to `x0 = 3` under `y ← 97781173·y + 0x123 mod 2³²`
  (checked in `run.py build`); the 16-bit LCG from 3 has the full 2¹⁶ cycle.

## 4. Pipeline `[C]`

`run.py` re-uses the gost2 harness unchanged (`phases/p5/siblings/sweep_core.c`, compiled fresh as
`SCRATCH/sweep_core_gost3`; `test_sweep.py` → 256 checks, 0 failures) with this run's own target files:
stages **S** (28 classes × seeds < 2¹⁶ × positions < 2¹⁶), **D** (25 documented unseeded streams to 2²⁴),
**F** (window consistency from any state, 20 C classes), the drand48 byte lattice and the GOST any-increment
algebraic test (Python, `solvers/`), all on the five T5 targets (two seeds; p, b, x of the 2012-512 Test set);
stage **C** (new): the CryptoPro-C LCG stream itself — forward from `x0 = 3` over 2²⁴+64 words, backward over
2²⁴ words (as the forward run from `0x47000003`), and the 16-bit (19381, 0x123) stream from 3 over its full
cycle — against all 27 targets (T5 + the 22 gost2 targets), run through the unchanged stage-S code with a
single seed; and the chain test (`phases/p5/chain_recover.py`, unchanged since 8f0a762) on the nine `q`.
Threshold everywhere: 64 target bits beyond what the hypothesis consumes; every stage carries planted (100)
and null (1000) controls through the identical code path.

## 5. Results `[C]` (`phases/p5/tierA/results.json`)

| stage | hypotheses | search_bits | real hits | planted | null | wall |
| --- | --- | --- | --- | --- | --- | --- |
| S (28 classes × 2¹⁶ seeds × 2¹⁶ positions × 3490 windows) | H1b, H2c | 48.6 | 0 | 100/100 | 0/1000 | 728 s |
| D (25 streams × 2²⁴ × 3490) | H1b | 40.4 | 0 | 100/100 | 0/1000 | 3 s |
| F C-stage (26 102 real-target tests × state space) | H1b | 62.7 (48-bit rows) / 46.7 (32-bit) | 0 | 2000/2000 | 0/1000 | 705 s |
| F drand48 byte lattice (678 starts) | H1b | 57.4 | 0 | 100/100 | 0/1000 | 605 s |
| F GOST any-state / any-increment (2632 starts) | H1b, H2c | 43.4 | 0 | 100/100 | 0/1000 | < 1 s |
| **C** CryptoPro-C stream continuation (33 620 096 positions × 3564 windows, 27 targets) | **H2b** | 36.8 | **0** | 100/100 | 0/1000 | < 1 s |
| chain test, 9 curve orders × 2 widths | H2a | 4.2 | 0 (14 negative, 4 undecided) | 5/5 smoke (+100/100 full) | 0/50 smoke (+0/1000 full) | 609 s + controls |

(`results/stageS.jsonl` was de-duplicated after the run exactly as gost2 did: the 16-bit GOST class
reports each planted 16-bit window once per seed of its 2¹⁶ cycle; 262 213 redundant planted lines were
dropped, keeping the manifest-matching line per planted target; no real-target or null line existed.
`score` re-run afterwards gives the same table.)

Per target: `seed_256A`, `seed_512C` (768 bits), `p_512test` (511), `b_512test` (509), `x_512test` (510)
— negative at every stage; the 22 gost2 targets — negative at stage C. Expected false-hit rates at the
64-bit threshold are 2^(search_bits − 64) ≤ 2⁻¹·³ (F, 48-bit rows) and ≤ 2⁻¹⁵ elsewhere, consistent with
the 0/1000 nulls. Nothing matched below the threshold either (no partial hit of any size was reported
on a real target).

## 6. Evidence accounting and the tier question

- **No second constant carries the CryptoPro-C generator signature.** H2b — the one hypothesis that
  would have corroborated the result directly (same procedure, zero new free parameters: the recovered
  stream itself) — is negative over 2²⁴ words in each direction for all 27 GOST targets, with passing
  controls. H2a finds no Procedure-A chain in any decided curve order. H1b/H2c find the seeds and the
  2012-512 Test parameters in no catalogued stream, including the 34.10-94 LCG from any state with any
  increment.
- Therefore `p5-gost-cryptopro-c-prime-procedure-a-repro` **stays Tier B** (rule-5 one-target cap; the
  lead's corroboration ruling unchanged). The pipeline-wide chain-test breadth grows from 14 to 32
  (generator, target) pairs → its `search_bits` 4 → 5.0, margin 188 → 187.
- The seeds (capacity 768 each, best reachable tier A) are now **controlled negatives**, replacing the
  gost2 "not run" row; the pilot's seed → d claim is reproduced with [FP] seeds.
- `search_bits` spent in this run, for `registry/budget.yaml`: S 48.6, D 40.4, F 62.7 / 46.7, byte
  lattice 57.4, GOST any-c 43.4, continuation 36.8, chain 4.2 (rows in `registry_rows.yaml`).

## 7. Era plausibility (rule 9)

- 2001 sets (RFC 4357 words, `d`, `b`): CryptoPro 2001–2005, one tool — the continuation hypothesis is
  the natural "same tool, same run" reading and is plausible; negative.
- The seeds: generated by CryptoPro for TC26 between 2012 and 2016 (R 50.1.114-2016), published 2018.
  A 2012-era tool would use a CSP RNG or a modern library PRNG; MT19937/CPython/libc rows are the
  plausible catalogue entries, the 1990s rows and the 34.10-94 LCG are tagged implausible-but-cheap.
- 2012-512 Test set: GOST R 34.10-2012 Annex A example, TC26/CryptoPro 2011–2012; its p − 1 is fully
  factored with no chain (gost agent), and p, b, x are catalogue-negative here.

## 8. Not done / open

- The two 510/511-bit curve orders (512-C, 2012-512 Test) are undecided in the chain test (factoring
  cap 120 s; ECM-limited like every 512-bit target in `phases/p5`). An order is not a generator output;
  no follow-up planned.
- Stream positions ≥ 2²⁴ in the continuation (a tool drawing more than 16 M words before/after the
  prime) and seeds ≥ 2¹⁶ in stage S are uncovered; the any-state GOST test covers any position for
  ≥ 4 consecutive in-order words, so only exotic layouts (non-consecutive words, truncation) remain.
- Generators not in the catalogue (Maple, FreeLIP limbs, GMP-LC, PARI xorgens, Wichmann–Hill, MIRACL,
  VB `Rnd`, MATLAB, the GOST R 34.11-based DRBG of R 1323565.1.006-2017) are uncovered, not negatives.
- CTCrypt 2017 slides (ctcrypt.ru) were not reachable; the paper suffices as the primary source.
- The Russian-text standards themselves remain unfetched (tc26.ru blocked); the only standard-body
  document reached (R 1323565.1.024-2019 mirror) carries no seeds.

## 9. Bottom line `[C]`

The TC26 twisted-Edwards seeds are obtained (**[FP]**, DOI 10.4213/mvk260 App. C, PDF sha256
`db09c78f…59cd`), parsed by script, and `d = Streebog-512(seed) mod p` holds bit-exactly for both sets
with an independent Streebog. **No GOST-2001/2012 constant other than the CryptoPro-C prime carries the
Procedure-A′ / 34.10-94-LCG signature**: the seeds, the 2012-512 Test p/b/x, the 2001/2012 b values, the
RFC 4357 words and d values are not windows of the recovered CryptoPro-C stream (±2²⁴ words), of the
34.10-94 LCG from any state with any increment, or of any of the 31 catalogued stream classes; no curve
order has a Procedure-A chain. All negatives carry passing rule-8 controls. The CryptoPro-C result
therefore remains **Tier B**; nothing in this run moves it in either direction.

## 10. Verified and how `[C]`

- `python phases/p5/tierA/test_tierA.py` (venv) — seed → d with gostcrypto, params cross-check,
  backward-state identity, results/controls consistency; exits 0.
- `python phases/p5/siblings/test_sweep.py $SWEEP_BIN` → `256 checks, 0 failures` (binary used here).
- `python phases/p5/tierA/run.py verify-seeds` → ALL OK.
- Every stage's planted ≥ 99 % and null 0/1000 through the identical code path (table in §5).
- `preregistration.yaml` SHA-256 unchanged after the run (checked by `test_tierA.py` against `results.json`).
