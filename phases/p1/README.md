# phases/p1 — Phase 1: the unexplained candidate filter

Phase 1 asks why the 1997–98 generator published 10 of the 21 acceptable prime-field candidates
(PROPOSAL.md Phase 1). This directory holds **Step 1, the frozen candidate census**, which every
later Phase 1 hypothesis is evaluated against. (`phases/p1/binary/` — the binary-run census of
Step 2 — is built separately.)

| file | what |
| --- | --- |
| `census.py` | enumerates the six prime runs, counts points, writes `data/candidates/`; also `finalize`, `check`, `audit`, `bench` |
| `test_census.py` | `python3 phases/p1/test_census.py` — exits 1 on failure (details below) |
| `audit.jsonl`, `audit.json` | early-abort soundness audit: aborted curves recounted with plain `ellcard` |
| `benchmarks.json` | SEA cost per candidate / per full count, by field size; projection to 10,000 candidates per size |
| `registry_rows.yaml` | the registry rows this step produces (census freeze, benchmarks, audit) for the lead to merge into `registry/hypotheses.yaml` |
| `../../data/candidates/<run>.jsonl` | one JSON object per candidate (schema below) |
| `../../data/candidates/run_<run>.json` | per-run summary: counts, viable / length-only / after-last-published lists, published-curve checks, timing |
| `../../data/candidates/MANIFEST.json` | SHA-256 of every file in `data/candidates/`, of the inputs (`prime_curves_openssl.json`, `crosscheck.json`, `seeds/runs.py`, `census.py`), git HEAD |
| `../../research/census.md` | notes: what was verified, how, and the numbers |

## What a candidate is

For run `R` with `srand48` argument `t` (seeds/runs.py; the six prime runs are `863711343` → prime239 field,
`863966734` → P-192, `871002724` → P-521, `871696354` → P-256, `872952608` → P-384, `891607927` → P-224):

1. `SEED_i` = the `i`-th consecutive 20-byte block of `(int)(drand48()*256)` after `srand48(t)`, `i` 1-based
   (`gens/core/rand48.py`, `Rand48.byte`; the same slicing `seeds/reproduce.py` uses).
2. `c = hash_seed(SEED_i, bitlen(p))` — ANSI X9.62-1998 A.3.3.2 / FIPS 186-2 App. 6.4 (`x962/prime.py`, the
   "x962-1998" reading: `W0` = the `l − 160s` rightmost bits of SHA-1(SEED) with the top bit cleared).
3. `b` exists iff `c ≢ 0`, `4c + 27 ≢ 0` and `−27/c` is a quadratic residue mod `p`; the record stores both roots
   (`b` = principal root for `p ≡ 3 mod 4`, Tonelli–Shanks root with the smallest non-residue for P-224; `b_other = p − b`).
4. `ellsea(E, 1)` on `y² = x³ − 3x + b` (`curves/count.py`): `0` when a small prime divides `#E` (**aborted**), else the
   full order `n`.
5. For non-aborted candidates: `n`, trace `t = p + 1 − n`, `n_prime` (PARI `isprime`, proven), `bitlen(n)`,
   `n_bits_gt_p_bits`, `n_gt_p`, `mov_degree` (smallest `k ≤ 1023` with `p^k ≡ 1 mod n`, else `null`) and
   `mov_degree_le_1023`, `anomalous` (`n == p`), `published` (curve name or `null`), `other_root_order` and
   `other_root_order_prime` — the order of `y² = x³ − 3x − b`: for `p ≡ 3 mod 4` that is the quadratic twist
   (`x → −x` gives `y² = −(x³ − 3x + b)`, and `−1` is a non-residue), order `2p + 2 − n`; for `p ≡ 1 mod 4`
   (P-224 only) the two curves are isomorphic, order `n`. No second count is needed; `test_census.py` checks the
   formula against `ellcard` on prime192v1.
6. `viable` = `n_prime and bitlen(n) ≤ bitlen(p) and mov_degree is None and not anomalous`.
   "Prime, excluded only by the length rule" = `n_prime and n_bits_gt_p_bits` (MOV and anomalous never fire).

Inputs: field primes and the published `(seed, b, n)` come from `data/params/prime_curves_openssl.json` [FS],
accepted only because `data/params/crosscheck.json` marks `p`, `b`, `seed`, `n` of all ten curves `agree` with the
primary documents [FP] (`load_runs` refuses to start otherwise — rule 1). Nothing is typed in.

## Running

```
. .venv/bin/activate && . .venv/ca_env.sh          # PARI 2.15.4 + seadata (curves/pari_env.py)
nohup python3 phases/p1/census.py run --workers 2 > census_run.log 2>&1 &   # resumable; ≤ 2 workers
python3 phases/p1/census.py finalize                 # sort .jsonl, write run_<run>.json + MANIFEST.json
python3 phases/p1/census.py check                    # exit 1 on any disagreement with PROPOSAL App. A
nohup python3 phases/p1/census.py audit --workers 2 > census_audit.log 2>&1 &   # 231 aborted curves recounted
python3 phases/p1/census.py bench                    # benchmarks.json + table
python3 phases/p1/test_census.py
```

Ranges (brief): prime239 / prime192 / P-256 / P-224 to index 8000, P-384 to 5500, P-521 to 1400
(`--max-index P-521=2000` extends; a re-run only computes what is not on disk). Work is chunked (250
candidates for the small fields, 50 at 384 bits, 20 at 521 bits), cheapest runs first, two worker processes;
each finished chunk is appended to `data/candidates/<run>.jsonl` at once, so a killed run resumes where it
stopped. PARI is used only inside the workers. `finalize` sorts and de-duplicates the files, so the frozen
`.jsonl` is byte-reproducible given the same records.

## Results (2026-12-24, commit after Wave 1 `ebe2102`; details and timings in `research/census.md`)

`python3 phases/p1/census.py check` → **exact agreement with PROPOSAL Appendix A on every list**, all ten published
curves reproduced (seed at the index, `b` up to root, `n`). 38,900 candidates, 112 CPU-min of SEA, 64 min wall with 2
workers on a shared box.

| run (srand48 arg) | to index | b exists | full counts | prime order | viable ≤ last published (**published**) | prime, excluded only by length (≤ last) | viable after last published | prime, length-excluded after last |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| prime239 (863711343) | 8000 | 4065 | 237 | 12 | 36, 1562, **2185**, **2320**, 2491, 2682, 2863, **3048** | — | 3391, 5986, 6500, 7004 | — |
| prime192 (863966734) | 8000 | 4076 | 219 | 14 | **139**, 2198, **5228**, 5405, **6013** | 1006, 2678, 2771, 5242, 5674, 5701, 5964 | — | 6402, 7549 |
| P-521 (871002724) | 1400 | 724 | 36 | 2 | **1136** | — | 1187 | — |
| P-256 (871696354) | 8000 | 4028 | 274 | 14 | 876, **1842** | — | 3807, 4329, 4568, 5261, 5284, 5454, 5546, 5583, 5959, 6217, 7051, 7145 | — |
| P-384 (872952608) | 5500 | 2773 | 129 | 7 | **2688** | 1497, 1626 | 3965, 4460, 5214, 5267 | — |
| P-224 (891607927) | 8000 | 4035 | 287 | 13 | 777, 1485, 5736, **7026** | 77, 2232, 2328, 2938, 2954, 3191, 3199, 5861 | — | 7449 |

21 viable up to the last published index (10 published, 11 skipped); 17 prime-order candidates removed only by the
length rule before the last published index (and 3 more after it: new here); 21 viable candidates after the last
published index. The MOV degree (`≤ 1023`) and the anomalous check never fire on any prime-order candidate in any run.
The only candidates with `t < 0`, `n > p` and `bitlen(n) = bitlen(p)` — the ones that tell `bitlen(n) ≤ bitlen(p)`,
`n ≤ p` and `t > 0` apart — are prime239 1562, 2491, 2682 (skipped) and 2320 (published), as the pilot said, plus
unlabelled ones after the last published index: prime239 3391, 6500, 7004 and P-256 5261, 5959, 7051, 7145.

## Early-abort soundness audit

`python3 phases/p1/census.py audit` recounted **231** aborted candidates (60 / 50 / 50 / 50 / 15 / 6 for prime192 /
prime239 / P-256 / P-224 / P-384 / P-521, drawn with a fixed seed) with plain `ellcard`: **0 false aborts** — every
recounted order is composite with a prime factor ≤ 79 (`smallest_factor_lt_1e4` ∈ {2, 3, 5, 7, 11, 13, 19, 23, 41, 43,
47, 67, 73, 79}). Wall 485 s with 2 workers; `phases/p1/audit.jsonl` holds every recount. This reproduces Appendix A's
"0 false aborts on 240 double-counted curves".

## Benchmarks

CPU seconds per PARI call (`time.process_time` inside one worker; shared 4-core box, load 3–5, so absolute numbers are
10–30 % pessimistic). "abort" = `ellsea(E,1)` calls that returned 0; "full" = `ellsea(E,1)` calls that returned the order;
"ellcard" = the audit's plain full counts (no abort machinery). `phases/p1/benchmarks.json` holds the same numbers.

| run | bits | candidates | with b | full counts / with b | **CPU-s per candidate** (all, early abort) | abort avg / median / max | full `ellsea(E,1)` n / avg / median / max | `ellcard` avg / median / max (audit) | **10,000 candidates, CPU-min** |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| prime192 | 192 | 8000 | 50.9 % | 5.4 % | 0.0259 | 0.0081 / 0.0004 / 0.90 | 219 / 0.80 / 0.73 / 1.62 | 0.47 / 0.43 / 0.79 | 4.3 |
| P-224 | 224 | 8000 | 50.4 % | 7.1 % | 0.0506 | 0.0136 / 0.0005 / 1.27 | 287 / 1.23 / 1.17 / 2.84 | 1.33 / 1.24 / 2.48 | 8.4 |
| prime239 | 239 | 8000 | 50.8 % | 5.8 % | 0.0600 | 0.0146 / 0.0005 / 2.04 | 237 / 1.79 / 1.65 / 3.55 | 1.07 / 1.00 / 1.84 | 10.0 |
| P-256 | 256 | 8000 | 50.3 % | 6.8 % | 0.0869 | 0.0291 / 0.0005 / 3.55 | 274 / 2.14 / 2.05 / 5.88 | 1.65 / 1.42 / 4.30 | 14.5 |
| P-384 | 384 | 5500 | 50.4 % | 4.7 % | 0.4318 | 0.0686 / 0.0011 / 18.3 | 129 / 17.0 / 15.9 / 42.0 | 11.9 / 11.8 / 17.4 | 72.0 |
| P-521 | 521 | 1400 | 51.7 % | 5.0 % | 1.8346 | 0.329 / 0.0022 / 28.9 | 36 / 65.1 / 58.0 / 112.7 | 63.4 / 58.0 / 89.0 | 305.8 |

This census: 6,731 CPU-s (112 min) of SEA for 38,900 candidates, 64 min wall with 2 workers. 10,000 candidates at
every size: ≈ 415 CPU-min (6.9 CPU-h; 0.07–5.1 CPU-h by size), ≈ 3.5 h wall on 2 workers, ≈ 13 min on 32 cores —
same order as Appendix A (0.04–3.7 CPU-h by size, ≈ 9 min on 32 cores). Two things Appendix A did not say: an
*aborted* call is not always milliseconds (the median is, but the max is 2–29 s: the small factor can turn up late in
PARI's prime schedule), and plain `ellcard` is 1.0–2.2× faster than a non-aborting `ellsea(E,1)` below 384 bits, so
for a run that will be fully counted anyway the abort is not free.

## Tests

`python3 phases/p1/test_census.py` checks: the stream hits all ten published SEEDs at their indices and
`seed_at` (jump) equals sequential generation; the published `b` is one of the two roots and `c·b² ≡ −27`;
`c` equals the `c` FIPS 186-2 prints for P-224/256/384/521 (`data/params/nist_prime.json` [FP]); the published
`n` passes MOV/length/anomalous; the twist-order formula and `mov_degree` on small cases; the expected lists'
arithmetic (21 viable, 17 length-only, published ⊂ viable); with PARI: a 140-candidate census in a temp dir,
resume idempotence, summary and MANIFEST, `other_root_order == ellcard` of the `−b` curve; and, when the
frozen census exists, exact agreement with PROPOSAL Appendix A plus the MANIFEST hashes.
