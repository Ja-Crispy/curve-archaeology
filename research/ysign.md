# research/ysign.md — Phase 2b: the y-sign rule and the seeded FreeLIP sweep

Agent key `ysign`. Written 2026-12-25 on top of commit `929b0f0` (Gates 0 and 1 passed). Code and data:
`phases/p2/basepoints/`. Tags: `[FP]` fetched primary, `[FS]` fetched secondary, `[C]` computed here, `[MU]`
memory, unverified.

## Task, pre-registration, prior art

Two pre-registered tasks (PROPOSAL Phase 2b): (A) a bit-exact rule for the y-coordinate of the six X9.62 points
that FreeLIP `zrandom` explains; (B) extend the FreeLIP search to P-224/256/384/521 under the call-structure model
confirmed in `research/mechanism.md` M1c (one 7-round primality call = the 7 discarded draws).

* `phases/p2/basepoints/preregistration.yaml`, sha256
  `3b6000d1cb2c7d184529a903208d73dec843f3f0cd24c72d494835ff8911a105`, written 07:56 UTC (the file's own
  `registered_utc` field says 08:05 — written ahead; the hash was taken at 07:56 and nothing was evaluated before
  it). `evaluate.py` refuses to run if the hash changes; `test_basepoints.py` checks it against `results.json`.
* One smoke test of `common.py` (07:58) touched the P-224/256/384/521 consistency bits (canonical-root and Lucas
  checks) before `evaluate.py ysign` ran — after registration, so on the books; recorded here for completeness.
* Prior-art sweep (rule 12) `[FS]`, 2026-12-25, two web searches (NIST base-point origin / FreeLIP; X9.62
  prime192/239 base point y-sign): nothing beyond what `registry/prior_art.yaml` already holds — Go/NIST parameter
  listings, SEC 2, and DiSSECT's note that X9.62 base points are "found by generating random points until the point
  has the correct order". No public result on the sign convention or on the four NIST base points' RNG.
  Sources: [go.dev crypto/ecdh/nist.go](https://go.dev/src/crypto/ecdh/nist.go),
  [NIST recommended curves (archived)](https://webarchive.library.unt.edu/web/20121006193516/http://www.nsa.gov/ia/_files/ecdsa.pdf),
  [SEC 2 v1.0](https://secg.org/SEC2-Ver-1.0.pdf), [DiSSECT X9.62 page](https://dissect.crocs.fi.muni.cz/standards/x962).

## Primary text used

* FreeLIP 1.1 `lip.c` (sha256 `46dc20471651d4fe78db17857224e34b2eb6bcfa8be87ce97e59e418907d206d`, the copy in
  `SCRATCH/dl_solvers_1/`, read with the file tools only) `[FS]`:
  - `zrstarts(s)` lines 3790–3815: `zintoz(s, &zseed)`, `zranp = 2^107−1` limb-wise, `zprroot = 3^121 mod zranp`.
    `zrandom(b)` 3836–3860: one `zmulmod` per call plus the rejection loop (`bound = zranp − zranp mod b`).
    Seed 0 therefore gives the all-zero stream (the pointer test `!zseed` is on the pointer, not the value).
  - `zsqrtmod(a, p, &s)` 11734–11826: for `p ≡ 3 mod 4`, `s = a^((p+1)/4)` checked by squaring (no sign choice);
    otherwise Tonelli–Shanks with the smallest prime non-residue found by trial division. **For p ≡ 1 mod 4 and a
    non-residue input it does not terminate**: `b = a^q` has order exactly 2^r, so the `if (m == r)` guard (line
    11807) is never reached with `t ≠ 1`, the loop exits with `m = r`, and `for (i = r-m-1; i; i--)` starts at −1.
    A FreeLIP D.3.1 for P-224 must have tested `zjacobi` before calling it — consistent with the "accept the first
    residue" sub-model used in Task B.
  - `zcomposite` / `zmcomposite` / `zprobprime` 6178–6456, 9228–9272 (draw accounting as in mechanism.md M1c).
* ANSI X9.62 draft 1998-09-20 (sha256 `6cb44495bf816008afc11cc6cf65124b484654b2d260559dab6dde55e2609da7`,
  `SCRATCH/dl_x962_1/`, text via pypdf under `python -I`) `[FP]`: D.1.3 Lucas chain (the doubling/step formulas
  are garbled by extraction; the standard forms `(U,V) ← (UV, (V²+ΔU²)/2)`, `(U,V) ← ((PU+V)/2, (PV+ΔU)/2)` were
  implemented and verified against the recursion, 300 cases); D.1.4 Algorithms 1 and 3 (Algorithm 3: `Q = g`,
  random `P`, `U, V = U_{2u+1}, V_{2u+1}`, output `V/2` if `V² ≡ 4Q`, "no square roots" if `U ≢ ±1`, else new
  `P`); 4.2.1 point compression (used to decompress the draft's `02|03 ‖ x` base points).
* Parameters: `data/params/prime_curves_openssl.json` and `data/params/x962_examples.json` (the draft publishes
  the six example base points compressed only; `common.load_curves` decompresses them and requires equality with
  OpenSSL's `(gx, gy)` — all six agree `[C]`), `data/params/nist_prime.json` (FIPS 186-2) against OpenSSL for the
  NIST four.

## Task A — results `[C]` (`results.json['task_a']`)

Target: 6 sign bits, `s_i = [Gy == α^((p+1)/4)]`; capacity 6 bits ⇒ accounting-only (§2 rule 7). 61 rules,
`search_bits = 5.93`; survival threshold 6/6.

| curve | seed | c | L | j_x (last limb of x) | published y canonical? | state bit at draw 7 | seed parity |
| --- | --- | --- | --- | --- | --- | --- | --- |
| prime192v1 | 20000 | 1 | 9 | 25 | yes | 0 | 0 |
| prime192v2 | 20512 | 4 | 9 | 52 | yes | 0 | 0 |
| prime192v3 | 20517 | 0 | 9 | 16 | no | 1 | 1 |
| prime239v1 | 20420 | 2 | 11 | 40 | yes | 0 | 0 |
| prime239v2 | 20507 | 1 | 11 | 29 | no | 1 | 1 |
| prime239v3 | 20509 | 0 | 11 | 18 | no | 1 | 1 |

* **Two rules reach 6/6**: `f10-m1` (y canonical iff seed even — the pilot lead, reproduced) and `f5-m1` (y
  canonical iff the low bit of the zseed state after draw 7 is 0). The two features coincide on all six seeds.
* Everything else: canonical (D1) 3/6, negative 3/6, smaller 4/6, larger 2/6, even 3/6, odd 3/6, Lucas with the
  first working P (D7) 5/6 (misses prime192v1), Lucas with P from the stream after x (D8 `zrandomb(p)`, D9 one
  limb) 3/6; the draw right after x (`f1`, `f2`) at best 5/6. Histogram over 61 rules: 0:2 1:4 2:11 3:26 4:11 5:5
  6:2.
* **Null control**: 604 of 1000 random 6-bit sign vectors have at least one of the 61 rules at 6/6 (the remaining
  396 have a best of 5). The family saturates the target; two survivors are the chance expectation, margin
  6 − 5.93 = 0.07 bits → `noise`. Planted: 61/61.
* Reading. `f5-m1` has a cleaner mechanistic form than the seed-parity lead — "draw the sign first: `if
  (zrandom(2)) y = p − y`, with the primality call consuming the other six draws (e.g. `zprime(n, 7, 2)`, first
  round on base 2 without a draw)". But it is one of 61 rules on 6 bits, it coincides with seed parity on exactly
  these seeds, and no artefact can test it (the NIST four are not FreeLIP outputs, Task B). It is logged, not
  claimed. The strongest honest statement: **FreeLIP's `zsqrtmod` was not used unchanged** (3/6), i.e. the program
  applied some sign step after the root — which is also what the pilot lead says.
* NIST consistency (stream-free rules): P-256/384/521 published y = `α^((p+1)/4)` (3/3, reproduced). P-224's
  published y is **not** the `zsqrtmod` (Tonelli–Shanks, smallest non-residue) root. The Lucas first-P rule D7
  yields the published y for P-224 (P = 5), P-256 (P = 1), P-521 (P = 1) and not P-384 (P = 8): 3/4, a per-curve
  coin. No rule is 6/6 and 4/4.

## Task B — results `[C]` (`results.json['task_b']`)

Model H-B1 as pre-registered (seeds [0, 2^20) + 154,885 structured extras = 1,203,461; D ∈ {0, 7, 14, 50, 57, 100};
NBITS ∈ {26, 30, 62}; `zrandomb(p)` layout; P-224 also under Algorithm 3 with `P = zrandomb(p)`), H-B2 the
position-free superset (any window of L ∈ {limbs(p), limbs(p)+1} limbs, either order, first 512 draws), H-B3 the
unseeded stream to 2^22 draws.

| hypothesis | hits | search_bits (actual / registered) | controls | status |
| --- | --- | --- | --- | --- |
| H-B1 | 0 | 26.69 / 26.76 | six known points 6/6 (D = 7, c = 1/4/0/2/1/0); planted 120/120; null 0/1000 | negative |
| H-B2 | 0 | 34.76 / 34.8 | planted 120/120 at the generating position; null 0/1000 | negative, exploratory |
| H-B3 | 0 | 27.58 | same scanner | negative, exploratory/implausible |

* The registered seed count (1,267,891) over-estimated the timestamp windows — the four binary `srand48`
  arguments lie within 235 s, so their ±3600 s windows overlap; the registered (larger) `search_bits` is charged.
* Lossless scan: for each (p, NBITS, L) the bit-fields of `x_raw = Gx + k p`, `0 ≤ k < K = ⌈2^(NBITS·L)/p⌉`, that
  are independent of k up to one carry/borrow are found by the bound `(K−1)·min(p mod 2^w, 2^w − p mod 2^w) <
  2^u`; the exact allowed set per target is computed from the range of `(Gx mod 2^w) ± k·c`. Anchor widths
  26–62 bits for 25 of 26 layouts; (P-256, NBITS 62, L = 6) has K = 2^116 and no k-free field, so every window is
  reduced directly. Exactness is tested on sampled k including 0 and K−1 (`test_basepoints.py`). 48,567 anchor
  survivors in the seeded scan, 332 in the default stream, 0 false verifications.
* The NBITS-62 rejection (`zseed ≥ 2^107 − 2^62`, 2^-45 per draw) never occurred (checked per seed; a seed that
  triggers it is re-run with the exact `ZRandom` per NBITS).
* Era note: the sweep deliberately includes the same seed-style (small integers, PID range, dates) that produced
  the six May-1997 points; at NBITS 26 it is contained in the state-complete CVP negative
  (`solvers/test_report_full.json`, 100/100 planted, 0/1000 null per layout), so the new information is NBITS 30/62
  (default and ALPHA builds), the discard/Lucas models (relevant only to a seeded reading), the 8-digit dates and
  timestamp windows, and the default stream.
* CPU 1,912 s on two workers (≈ 16 min wall), 74 checkpoint chunks of 2^14 seeds (`sweep_chunks/`), resumable.

## Decisions

* The y-sign rule family was fixed at 61 before looking at any feature value; the post-hoc-flavoured features
  (x, x_raw, k, seed, c parity) are tagged `exploratory` in the pre-registration and the row.
* D.1.4 Algorithm 3 is applied as written for every odd p (it is correct for p ≡ 3 mod 4 as well: with Δ a
  non-residue, `V_{(p+1)/2}² = 2Q(1 + Q^((p−1)/2))`); the "first working P" rule is deterministic.
* The P-224 Lucas sub-model draws P with `zrandomb(p)` (the only verylong random in FreeLIP); a single-limb P is
  covered by the position-free scan only.
* `classify_hit` keeps every consistent (D, sub-model) reading: `det` and `alg3` coincide whenever no non-residue
  candidate preceded x, and D values differing by a multiple of L both fit — the planted control requires the
  generating reading to be among them.
* Registry rows are in `phases/p2/basepoints/registry_rows.yaml`, not applied (lead's job).

## Not done / caveats

* Binary base points (K-/B-curves, `h·R` preimages, normal basis) and the LiDIA/Magma period libraries of the
  Phase 2b list are outside this task.
* Seeds ≥ 2^20 other than the structured lists (e.g. full Unix-time windows of weeks, 32-bit counters) are not
  swept; the state-complete CVP covers NBITS 26 for any seed, but NBITS 30/62 beyond the lists are open
  (a CVP at NBITS 30/62 is a natural next step: the same `zr_state` method with 30-/62-bit limbs).
* Candidate windows beyond draw 512 (D = 100 with > 18 rejected P-521 candidates at NBITS 26) are not scanned
  (probability 2^-18 under the model).
* H-B3 scans the default stream only to 2^22 draws.
* The Task A null control is the informative one; the planted control is a code-path check (rules are
  deterministic functions).

## Commands

```
. .venv/bin/activate && . .venv/ca_env.sh
python phases/p2/basepoints/evaluate.py ysign
python phases/p2/basepoints/evaluate.py make-targets
python phases/p2/basepoints/evaluate.py sweep --worker 0 --workers 2 &  ;  python phases/p2/basepoints/evaluate.py sweep --worker 1 --workers 2
python phases/p2/basepoints/evaluate.py default-stream
python phases/p2/basepoints/evaluate.py report
python phases/p2/basepoints/test_basepoints.py        # 13 ok, 0 failures
```
