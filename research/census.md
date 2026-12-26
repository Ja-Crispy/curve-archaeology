# research/census.md — Phase 1 Step 1: the candidate census (agent key `census`)

Date: 2026-12-24. Base commit: `ebe2102` (Wave 1). Files: `phases/p1/census.py`, `phases/p1/test_census.py`,
`phases/p1/README.md`, `phases/p1/registry_rows.yaml`, `phases/p1/audit.{jsonl,json}`, `phases/p1/benchmarks.json`,
`data/candidates/{prime239,prime192,P-256,P-224,P-384,P-521}.jsonl`, `data/candidates/run_<run>.json`,
`data/candidates/MANIFEST.json`. Registry rows (for the lead to merge): `phases/p1/registry_rows.yaml`
(`p1-census-freeze` supersedes `p1-census-pilot`; `p1-sea-benchmarks`; `p1-early-abort-audit`).

Tags: `[FP]` fetched primary, `[FS]` fetched secondary, `[C]` computed here, `[MU]` memory, `[PROPOSAL App. A]` pilot claim.

## 1. What was built

`phases/p1/census.py` regenerates PROPOSAL Appendix A's "Full candidate census" inside the repo, from the
Wave-1 library only: `gens.rand48.Rand48.byte` for the stream, `x962.prime.hash_seed` / `b_candidates` for
`c` and `b`, `curves.count.early_abort_order` (`ellsea(E,1)`) for the order, `curves.pari_env.configure` for
PARI 2.15.4 + seadata. It never types a constant: field primes and the published `(seed, b, n)` are read from
`data/params/prime_curves_openssl.json` [FS] and accepted only because `data/params/crosscheck.json` [FP/FS]
marks `p`, `b`, `seed`, `n` of all ten curves `agree` (9–10 sources for the NIST curves, 3 for the X9.62
examples); the run table (srand48 arguments, published indices) is `seeds/runs.py`.

Design decisions:
- **One JSON line per candidate, appended per finished chunk** (250 candidates for 192–256 bits, 50 at 384,
  20 at 521); a re-run reads what is on disk and computes only the rest. `finalize` sorts/de-duplicates so the
  frozen file does not depend on chunk completion order. Two worker processes; PARI only in workers (fork
  after the parent has *not* imported cypari).
- **Cheap runs first**: prime239, prime192, P-256, P-224, P-384, P-521 (cost per candidate grows with the
  field and with the share of non-aborted counts).
- **Other-root order without a second count** [C]: the curve with `−b` is `y² = x³ − 3x − b`; `x → −x` turns it
  into `y² = −(x³ − 3x + b)`, the twist by `−1`. For `p ≡ 3 mod 4` that is the non-trivial quadratic twist,
  order `2p + 2 − n`; for `p ≡ 1 mod 4` (P-224) `−1` is a square, the curves are isomorphic and the order is `n`.
  `test_census.py` checks the formula against `ellcard` of the `−b` curve for prime192v1.
- `n_prime` and `other_root_order_prime` are PARI `isprime` (proven, APRCL), not a probable-prime test.
- `mov_degree` is the smallest `k ≤ 1023` with `p^k ≡ 1 (mod n)` (null if none). This is the FIPS/X9.62-era
  "MOV condition" at the strength the pilot used; the X9.62 draft's `B ≥ 20` is implied.
- `viable` = prime order ∧ `bitlen(n) ≤ bitlen(p)` ∧ no MOV degree ≤ 1023 ∧ not anomalous. "Prime, excluded
  only by the length rule" = prime order ∧ `bitlen(n) > bitlen(p)` (MOV and anomalous never fired on any
  prime-order candidate in any run — the two "dead" features of PROPOSAL Phase 1 Step 3, confirmed [C]).

## 2. Verification before counting [C]

- The stream reproduces all ten published SEEDs at their recorded indices (checked by `census.py run` before
  any counting, and by `test_census.py`); `seed_at` (jump) equals sequential generation for blocks 1..50 of
  every run.
- The published `b` is one of the two roots of `−27/c` for all ten curves; `c·b² ≡ −27 (mod p)` holds.
  Root convention [C]: the nine `p ≡ 3 mod 4` curves print the **principal** root `(−27/c)^((p+1)/4)`;
  P-224 prints the **negative** of the Tonelli–Shanks root with the smallest non-residue (summary field
  `published_check.b_matches_other_root`). Matches PROPOSAL App. B.
- `c` equals the `c` printed in FIPS 186-2 for P-192/224/256/384/521 (`data/params/nist_prime.json` [FP]).
- The published `n` of each curve equals the census's `n` at that index (`published_check.n_matches`).

## 3. Results [C] — exact reproduction of PROPOSAL Appendix A

`python3 phases/p1/census.py check` exits 0: every list in Appendix A (and the brief's extensions for P-521 to 1400
and P-384 to 5500) is reproduced **exactly**. Wall 3832 s (64 min) with 2 workers on a 4-core box shared with other
agents (load ≈ 4); SEA CPU 6731 s (112 min). Frozen files and SHA-256s: `data/candidates/MANIFEST.json`.

| run (srand48 arg, field) | to index | b exists / no b | aborted / full counts | prime order | viable ≤ last published (**published**) | prime, length-excluded (≤ last) | viable after last published | prime, length-excluded after last |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| prime239 (863711343, 239-bit) | 8000 | 4065 / 3935 | 3828 / 237 | 12 | 36, 1562, **2185**, **2320**, 2491, 2682, 2863, **3048** | — | 3391, 5986, 6500, 7004 | — |
| prime192 (863966734, 192-bit) | 8000 | 4076 / 3924 | 3857 / 219 | 14 | **139**, 2198, **5228**, 5405, **6013** | 1006, 2678, 2771, 5242, 5674, 5701, 5964 | — | 6402, 7549 |
| P-521 (871002724) | 1400 | 724 / 676 | 688 / 36 | 2 | **1136** | — | 1187 | — |
| P-256 (871696354) | 8000 | 4028 / 3972 | 3754 / 274 | 14 | 876, **1842** | — | 3807, 4329, 4568, 5261, 5284, 5454, 5546, 5583, 5959, 6217, 7051, 7145 | — |
| P-384 (872952608) | 5500 | 2773 / 2727 | 2644 / 129 | 7 | **2688** | 1497, 1626 | 3965, 4460, 5214, 5267 | — |
| P-224 (891607927) | 8000 | 4035 / 3965 | 3748 / 287 | 13 | 777, 1485, 5736, **7026** | 77, 2232, 2328, 2938, 2954, 3191, 3199, 5861 | — | 7449 |

Totals: 38,900 candidates; 19,701 with a `b`; 1,182 full counts; 62 prime-order curves; **21 viable up to the last
published index** (10 published / 11 skipped — the Phase 1 labels), **17 prime-order candidates removed only by the
length rule** before the last published index, 21 viable after it. Agreement with Appendix A (and hence with
Valsorda's public list, which the proposal reports the pilot agreed with — not re-fetched here) is exact on all
three lists for all six runs. Per-run `other_root_order_prime` counts among full counts: 5 / 6 / 0 / 2 / 5 / 13
(P-224's 13 are its 13 prime-order curves, as the isomorphism predicts: `both_roots_prime` = 13 there, 0 / 0 / 0 /
0 / 1 elsewhere — the one is P-384 index 2688, the published P-384 itself: a prime-order curve whose quadratic
twist also has prime order. Twist security is already on the excluded-by-others list in PROPOSAL Phase 1, so
this is a check, not a lead; twist-prime-only indices per run are in the `.jsonl` field `other_root_order_prime`).

Published-curve checks (`run_<run>.json → published_check`): seed matches at the index, `n` matches OpenSSL, the
candidate is `viable`; `b` is the principal root for the nine `p ≡ 3 mod 4` curves and the *other* (negative of
Tonelli–Shanks, smallest non-residue) root for P-224.

## 4. Early-abort soundness audit [C]

`python3 phases/p1/census.py audit` recounted **231** aborted candidates (60 / 50 / 50 / 50 / 15 / 6 for prime192 /
prime239 / P-256 / P-224 / P-384 / P-521, drawn with a fixed seed) with plain `ellcard`: **0 false aborts** — every
recounted order is composite with a prime factor ≤ 79 (`smallest_factor_lt_1e4` ∈ {2, 3, 5, 7, 11, 13, 19, 23, 41, 43,
47, 67, 73, 79}). Wall 485 s with 2 workers; `phases/p1/audit.jsonl` holds every recount. This reproduces Appendix A's
"0 false aborts on 240 double-counted curves".

## 5. Benchmarks [C]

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

## 6. Facts for Phase 1 (new or sharpened here)

- **Three more length-excluded prime-order candidates after the last published index** (not in Appendix A,
  which stopped listing at the last published index): prime192 6402, 7549; P-224 7449. They are unlabelled (the
  run had stopped) but they are part of the frozen data for any rule that uses the post-stop stream (family F8).
- **The length-rule discriminators** (`t < 0`, `n > p`, `bitlen(n) = bitlen(p)`): among labelled candidates exactly
  the four prime239 ones the pilot named — 1562, 2491, 2682 (skipped), 2320 (published). After the last published
  index there are seven more (prime239 3391, 6500, 7004; P-256 5261, 5959, 7051, 7145), so no labelled candidate
  outside prime239 can tell `bitlen(n) ≤ bitlen(p)`, `n ≤ p` and `t > 0` apart (field `length_rule_discriminators`).
- **MOV (`k ≤ 1023`) and anomalous never fire** on any prime-order candidate in any run (`counts.mov_degree_le_1023_among_prime`
  and `counts.anomalous_among_full` are 0 everywhere): the two "dead" features of Phase 1 Step 3 are confirmed on
  the full data and carry zero information.
- **Share with a `b`** ≈ 50.8 % / 50.9 % / 51.7 % / 50.3 % / 50.4 % / 50.4 % (prime239 / prime192 / P-521 / P-256 /
  P-384 / P-224), as expected for a random `−27/c` (QR with probability 1/2).
- **Non-aborted counts are mostly composite**: of 1,182 full counts only 62 (5.2 %) are prime — `ellsea(E,1)`
  aborts only on the small primes it meets in its Elkies/Atkin schedule, so the "full count" share (4.7–7.1 %
  of candidates with a `b`) is a property of PARI's schedule, not of the curves.
- **Root convention** [C]: the printed `b` is the principal root `(−27/c)^((p+1)/4)` for all nine `p ≡ 3 mod 4`
  curves; for P-224 it is the negative of the Tonelli–Shanks root with the smallest non-residue. Phase 1 F3
  ("root conventions of b") can read this straight from `published_check`.
- Every run still stops at its last *published* index while viable candidates continue (prime239 4 more, P-256 12,
  P-384 4, P-521 1 at index 1187, 51 blocks after 1136): the stop is a quota, as the proposal says.

## 7. Not done / caveats

- The census was **not extended** beyond the brief's ranges (P-521 to 1400, P-384 to 5500): P-521 costs ≈ 1.8 CPU-s
  per candidate here (65 s per full count on the shared box) and the brief's budget was already exceeded by the
  run itself (64 min wall). `python3 phases/p1/census.py run --max-index P-521=N` resumes from 1400.
- Valsorda's public list was **not re-fetched**; agreement is with PROPOSAL Appendix A's transcription of it
  (`[PROPOSAL App. A]`). The lead's prior-art sweep (rule 12) should pin that page in `registry/prior_art.yaml`.
- Timings were measured on a 4-core box shared with other agents (load 3–5): the per-call CPU figures are
  reliable for ratios and projections, but absolute numbers are 10–30 % pessimistic relative to an idle core
  (compare `curves/timing.json` and Appendix A: 0.42/0.84/1.0/1.4/10/46 s full counts at 192/224/239/256/384/521
  bits there vs 0.80/1.23/1.79/2.14/17.0/65.1 s here for non-aborted `ellsea(E,1)` calls; the audit's plain
  `ellcard` calls are faster than non-aborted `ellsea(E,1)` — see §5).
- `data/candidates/run_<run>.json` carry a `generated_utc` field, so re-running `finalize` changes their hashes
  (the `.jsonl` files are byte-identical on re-finalize). `MANIFEST.json` therefore pins one freeze; the lead
  should record its `files` hashes in the registry row at merge time.
- No registry file was edited (brief): the three rows are in `phases/p1/registry_rows.yaml` with `commit:
  FILL-AT-MERGE`; `registry/validate.py` will reject them until the hash is filled in.
- `phases/p1/binary/` (binary runs, Step 2) is another agent's; nothing here touches it.

## 8. Commands

```
. .venv/bin/activate && . .venv/ca_env.sh
nohup python3 phases/p1/census.py run --workers 2 > census_run.log 2>&1 &
python3 phases/p1/census.py finalize && python3 phases/p1/census.py check
nohup python3 phases/p1/census.py audit --workers 2 > census_audit.log 2>&1 &
python3 phases/p1/census.py bench
python3 phases/p1/test_census.py
```
