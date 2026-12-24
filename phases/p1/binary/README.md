# phases/p1/binary — Phase 1 Step 2: the four binary-curve generation runs

**Question (PROPOSAL.md Phase 1 Step 2).** The published B-233/B-283/B-409/B-571 seeds are candidates
155/32/60/73 of four `lrand48` streams (`srand48(446413329 / 446413432 / 446413509 / 446413564)`, five
31-bit words per candidate; `seeds/runs.py`). Were any *earlier* candidates in those streams acceptable
curves that the generator passed over — new held-out labels for the Phase 1 filter question — or is each
published candidate the first acceptable one?

**Answer (computed here, 2026-12-24, commit base `ebe2102`).** In all four runs the published candidate is
the **first and only** acceptable candidate up to 1.2 × its index (186 / 39 / 72 / 88 candidates examined).
Zero acceptable-but-skipped binary candidates exist. The binary runs therefore contribute **no new skipped
labels** (four positive labels, zero negative), and — as PROPOSAL Phase 1 Step 2 anticipates — "if all four
published binary candidates are the first acceptable ones, a 1/2 filter is disfavoured there at 2^−4": under a
filter that independently rejects each acceptable candidate with probability 1/2, the first acceptable candidate
is the kept one with probability 1/2 per run, so this outcome has probability 2^−4 versus 1 under no filter — a
likelihood ratio of 16 against a coin-flip filter on the binary runs, independent of how dense acceptable
candidates are. A *deterministic* rule that happens to accept all four published binary curves is not
disfavoured; the four binary labels constrain such a rule only by requiring it to accept them (their features
are in `results.jsonl`). The extended enumeration to index 1000 per run is in
`results_extended.jsonl` (see "Extended range" below).

## Step 0 — the verified counting path

PARI 2.15.4 (`cypari`, repo venv) `ellcard` on `y² + xy = x³ + a x² + b` over `ffgen(Mod(1,2)·f)` where `f` is
the NIST field polynomial itself (so the polynomial-basis `b` of the standard is used verbatim: bit *i* ↔ `g^i`).
PARI's embedded `ellcard` documentation states that in characteristic 2 it uses *Mestre's* algorithm
(AGM); the count is fast — **0.015 s at m=233, 0.026 s at 283, 0.063 s at 409, 0.15 s at 571** — so no
alternative tooling was needed and option (b) of the task does not apply.

Verification, all in `test_binary.py` / `controls.py`:

| check | result |
| --- | --- |
| `ellcard` == h·n for all ten NIST binary curves (B-163…B-571, K-163…K-571; n, h from `data/params/nist_binary.json`, FIPS 186-2, cross-checked) | 10/10 |
| 1000 random `b` at m=233 (a=1): N in the Hasse interval, N ≡ 2 mod 4 (Tr(a)=1), N·P = O for a random point via PARI's group law (a code path independent of the AGM counter) | 1000/1000 each |
| same with the pure-Python `x962.ec.BinaryEC` arithmetic (shares no code with PARI) on 107 of them | 107/107 |
| every random curve with N/2 prime certified PARI-independently (below) | 9/9 at m=233, 2/2 at m=571 |
| 100 random `b` at m=571, same checks | 100/100; Python 22/22 |
| certificate rejects a wrong order (N+4 for B-233) | rejected |

**PARI-independent certificate** (`gf2m_count.certify_cofactor2_order`, used on every acceptable and every
published candidate): N = 2n with n a 50-round Miller–Rabin probable prime and n > 4√q + 4, so the Hasse
interval contains exactly one multiple of n; two random points P (pure-Python arithmetic) satisfy N·P = O and
2P ≠ O, so n | #E and #E = N. This is what X9.62 5.1.1.2 lets a verifier check; it does not depend on PARI
being right.

## Pipeline (`enumerate.py`)

1. SEED = five consecutive `lrand48()` words (`gens/core/rand48.py`, verified bit-exact in `gens/`), printed
   `%08X` each; the stream at the published index reproduces the published SEED (4/4, `test_binary.py`).
2. `b` in the type-T Gaussian normal basis from SEED (`x962/binary.py`, FIPS 186-2 App. 6.6 / X9.62 A.3.3.1),
   converted to polynomial basis with the App. 6.9 matrix (`x962/gf2m.py`); `a = 1` as published. The
   published candidates reproduce the published NB and PB `b` (4/4).
3. Count N = #E(GF(2^m)) (above).
4. Criteria — binary analogues of the known prime-run criteria (X9.62 A.3.2 / FIPS 186-2 App. 6.6):
   * `b ≠ 0` (A.3.3.1 "if b = 0 then go to step 1") — never fired (0/385);
   * near-prime with cofactor 2: N = 2n, n prime. With a = 1 and m odd, Tr(a) = 1, so N ≡ 2 mod 4 and h = 2 is
     the smallest possible cofactor — the exact analogue of the prime runs' unwritten "h = 1";
   * MOV condition with B = 20 (and the embedding degree reported to 1023 as in the prime census) — never
     fired on a half-prime candidate (all four have k > 1023);
   * not anomalous (N ≠ q): vacuous for even N, recorded;
   * n > 2^160 and n > 4√q (A.3.2 rmin bounds): vacuous at these sizes, recorded.
5. The **length analogue is recorded, not applied**. The prime-run rule `bitlen(n) ≤ bitlen(p)` has no
   non-vacuous binary form (N < 2^(m+1) always), and the published curves sit on both sides of every candidate
   reading: B-233 and B-409 have t < 0 (bitlen(n) = m, n > 2^(m−1)); B-283 and B-571 have t > 0
   (bitlen(n) = m−1). So no sign-of-trace / bit-length rule is consistent with the four labels, and none was
   applied. Fields: `trace`, `trace_sign`, `bitlen_n`, `bitlen_N`, `n_ge_2^(m-1)`.
6. Also recorded per candidate: the quadratic-twist order 2q + 2 − N and whether its quarter is prime (never, 0/385),
   small factors of N when N/2 is composite, the five words and their bit 31 (always 0 — the B-163 discriminator of
   PROPOSAL Phase 2a), and for acceptable/published rows the certificate.

## Results (`results.jsonl`, 385 records; `results_summary.json`)

| run | srand48 | published idx | enumerated | half-prime (= acceptable) indices | skipped acceptable | first acceptable = published | trace sign of published |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B-233 | 446413329 | 155 | 1..186 | 155 | none | yes | t < 0 |
| B-283 | 446413432 | 32 | 1..39 | 32 | none | yes | t > 0 |
| B-409 | 446413509 | 60 | 1..72 | 60 | none | yes | t < 0 |
| B-571 | 446413564 | 73 | 1..88 | 73 | none | yes | t > 0 |

Every published candidate: seed, NB `b`, PB `b` and order 2n reproduced; acceptable; certified. Expected
number of half-prime candidates in these ranges under the naive 2/ln(2^(m−1)) rate (N/2 is always odd):
≈ 2.3 / 0.4 / 0.5 / 0.4 — observing exactly one each, at the published index, is unremarkable.

SHA-256: `results.jsonl` `0c1d1a37fa2c31fdd8339badb2eb50db808025f3fbf0c93ab267b9b11f4979e0`,
`results_summary.json` `f98f1d71…141a`, `controls.json` `f32bf6c0…4206`.

### Extended range (informational, `results_extended.jsonl`, index 1..1000 per run, no certificates)

Candidates the generator never reached; *not* labels, only a check of the half-prime rate and a pool of
same-generator curves. 4000 records, 407 s wall (B-571 counts dominate: 0.2 s each).

| run | acceptable (N = 2·prime, MOV ok) indices in 1..1000 | half-prime count / expected 2000/ln(2^(m−1)) |
| --- | --- | --- |
| B-233 | **155**, 209, 404, 460, 492, 634, 642, 672, 764, 783, 816, 863, 885 | 13 / 12.4 |
| B-283 | **32**, 93, 116, 229, 252, 364, 444, 528, 673, 811, 920 | 11 / 10.2 |
| B-409 | **60**, 321, 326, 408, 536, 554 | 6 / 7.1 |
| B-571 | **73**, 203, 520, 688, 954 | 5 / 5.1 |

In none of the 4000 candidates did `b = 0` occur, did the MOV condition fire on a half-prime curve, or did a
word have bit 31 set. Twist quarter-order prime: B-233 #213, 311, 499, 547; B-571 #633, 905 (none acceptable
themselves — so no "both curve and twist near-prime" candidate exists in range). Trace sign among the 35
acceptable: 20 positive, 15 negative. SHA-256 `results_extended.jsonl`
`4e5683df145f9fea96fdb888940b5421fb7a4d9413810612356054cba9a21e1f`.

## Reproduce

```
. .venv/bin/activate && . .venv/ca_env.sh
python phases/p1/binary/enumerate.py                 # ≈30 s, 1 process
python phases/p1/binary/controls.py                  # ≈100 s
python phases/p1/binary/test_binary.py               # 5 tests, ≈20 s
python phases/p1/binary/enumerate.py --limit 1000 --out phases/p1/binary/results_extended.jsonl --no-certify
```

Deterministic (controls use fixed RNG seeds); only timing fields vary.

## Registry

`registry_rows.yaml` holds the rows for `registry/hypotheses.yaml` (not applied here; the lead merges them):
`p1-binary-count-path` (regression: the counting path), `p1-binary-run-census` (observation: this census),
`p1-binary-first-acceptable` (observation: the 2^−4 statement). Search bits: 0 — a census, not a hypothesis.

## What this does not do

* It does not test alternative `a` values, alternative hash-length variants of the binary procedure
  (`x962.binary.VARIANTS`), or any other seed→curve reading; the published reading reproduces all four
  curves, so the census is of that reading only.
* It does not touch B-163 (no run produces its seed; PROPOSAL Phase 2a).
* Primality of n is probable (MR-50 with gmpy2) — adequate for the census; `pari.isprime` (APRCL) was not run.
