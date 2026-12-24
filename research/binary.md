# research/binary.md — Phase 1 Step 2: the four NIST binary-curve runs

Agent key `binary`. Written 2026-12-24 on top of Wave 1 commit `ebe2102`. Code and data: `phases/p1/binary/`.
Tags: `[FP]` fetched primary, `[FS]` fetched secondary, `[C]` computed here, `[MU]` memory, unverified.

## Task

PROPOSAL Phase 1 Step 2: enumerate each binary run (B-233 idx 155, B-283 32, B-409 60, B-571 73; `srand48`
446413329 / 446413432 / 446413509 / 446413564, five `lrand48()` words per candidate) to 1.2 × its published
index, count points, mark candidates that are 2 × prime and pass the binary analogues of the known criteria,
and record the acceptable-but-skipped candidates as new Phase 1 labels — or establish that each published
candidate is the first acceptable one. Step 0: a *verified* GF(2^m) point-counting path.

## Prior-art sweep (rule 12) — 2026-12-24

Two web searches (binary-curve seeds, `lrand48`, skipped candidates, B-233/B-283). Found: the Anthropic
post (anthropic.com/research/ecdsa-curve-origins) and secondary write-ups (braindetox.kr, pbxscience.com,
Valsorda's seeds-bounty page). They give the candidate indices 155/32/60/73 and the halved-clock reading;
**none enumerates the binary streams, counts points on the skipped binary candidates, or states whether the
published binary candidates were the first acceptable ones.** The P-256 "candidate 876" skip is the only
skipped-candidate example any of them discusses. So this census is, as far as the sweep can tell, new. `[FS]`

## Step 0 — counting path `[C]`

* **Tool.** PARI 2.15.4 via the repo venv's `cypari` (`.venv`; `curves/pari_env.py` configures it).
  `ellcard` on `ellinit([1, a, 0, 0, b])` over `ffgen(Mod(1,2)*f, 'g)` with `f` the NIST field polynomial
  (`data/params/nist_binary.json` `poly_exponents`: 233/74/0, 283/12/7/5/0, 409/87/0, 571/10/5/2/0). Elements
  are built as Σ bit_i·g^i, i.e. the standards' polynomial-basis integers verbatim.
* **Which algorithm.** PARI's embedded `ellcard` documentation (string in `_pari.cpython-313-x86_64-linux-gnu.so`,
  sha256 `e51f592d…8329`): "In small characteristic we use Mestre's (p = 2), Kohel's (p = 3,5,7,13), Satoh-Harley
  (all in Õ(p² n²)) or Kedlaya's (in Õ(p n³)) algorithms." `[FS]` The symbol `F2xq_ellcard` is present. So the
  char-2 count is Mestre's AGM, not SEA — which is why it is milliseconds.
* **Timing** (this box, 1 process): B-163 0.007 s, B-233 0.015 s, B-283 0.026 s, B-409 0.063 s, B-571 0.15 s;
  K-curves 0.001–0.013 s. `[C]`
* **Verification.** `ellcard` == h·n for all ten NIST binary curves (five B, five K), n and h from the pinned,
  cross-checked FIPS 186-2 parse (`test_binary.py::test_count_path_reproduces_all_ten_nist_orders`, 10/10).
  `controls.py`: 1000 random `b` at m=233 and 100 at m=571 (a = 1) — every order in the Hasse interval,
  ≡ 2 mod 4, annihilates a random point under PARI's group law (1100/1100) and under the pure-Python
  `x962.ec.BinaryEC` arithmetic on 129 of them (129/129); all 11 random curves with N/2 prime certified
  PARI-independently. Certificate rejects a wrong order (B-233, N+4). Observed half-prime rate 9/1000 at
  m=233 vs the naive 2/ln(2^232) = 0.0124 (N/2 is always odd); 2/100 at m=571 vs 0.0051. `[C]`
* **Certificate** (`gf2m_count.certify_cofactor2_order`): N = 2n, n MR-50 probable prime, n > 4√q + 4 ⇒ unique
  multiple of n in the Hasse interval; two random points P with N·P = O and 2P ≠ O (pure Python) ⇒ n | #E ⇒
  #E = N. Applied to every acceptable and every published candidate in `results.jsonl`. `[C]`
* Option (b) of the task (no feasible char-2 counter) **does not arise**; no pip alternative was needed.

## Pipeline and criteria `[C]`

`enumerate.py`: SEED from `gens/core/rand48.py` (state ≫ 17, `%08X`); b_NB from `x962.binary.b_nb_from_seed`
(FIPS 186-2 App. 6.6: v = ⌊(m−1)/160⌋, w = m − 160v, h0 = w rightmost bits of SHA-1(SEED), no "−1"); b_PB via
`x962.gf2m.BasisConversion.from_top_row` (App. 6.9 matrix from the printed top row); a = 1 (published).
Regression: at the published indices the stream gives the published SEED, b_NB, b_PB and order 2n (4/4).

Criteria applied (binary analogues of X9.62 A.3.2 / FIPS 186-2 App. 6.6 `[FP]` via `research/x962.md` quotes):

| criterion | binary form | fired in 1..1.2×idx | fired in 1..1000 |
| --- | --- | --- | --- |
| b exists | b ≠ 0 (A.3.3.1 "if b = 0 then go to step 1") | 0/385 | 0/4000 |
| prime order (unwritten h = 1 of the prime runs) | N = 2n, n prime — h = 2 is the minimum because Tr(a) = Tr(1) = 1 for odd m forces N ≡ 2 mod 4 | rejects 381/385 | rejects 3965/4000 |
| MOV, B = 20 | q^k ≠ 1 mod n for k ≤ 20 (degree reported to 1023) | never on a half-prime | never |
| not anomalous | N ≠ q (vacuous, N even) | never | never |
| rmin | n > 2^160, n > 4√q (vacuous) | never | never |
| length rule | **recorded, not applied** — see below | — | — |

**Length analogue.** The prime-run rule `bitlen(n) ≤ bitlen(p)` has no non-vacuous binary form: N < 2^(m+1)
always, and n = N/2 has bit length m (t < 0) or m−1 (t > 0). The published curves split: B-233 and B-409 have
t < 0 (bitlen(n) = m); B-283 and B-571 have t > 0 (bitlen(n) = m−1). So neither "trace positive", "n < 2^(m−1)"
nor its negation is consistent with the labels, and no length-type rule was applied. (Among the 35 acceptable
candidates to index 1000: 20 have t > 0, 15 t < 0.) `[C]`

## Results `[C]`

Main range (`results.jsonl`, sha256 `0c1d1a37fa2c31fdd8339badb2eb50db808025f3fbf0c93ab267b9b11f4979e0`;
`results_summary.json`): **the published candidate is the first and only acceptable candidate in every run** —
B-233 {155} of 1..186, B-283 {32} of 1..39, B-409 {60} of 1..72, B-571 {73} of 1..88. **Zero acceptable-but-skipped
binary candidates.** Expected half-prime count in range under 2/ln(2^(m−1)): 2.3 / 0.4 / 0.5 / 0.4.

Extended range to 1000 (`results_extended.jsonl`, sha256 `4e5683df…1e1f`, informational — candidates the
generator never reached): acceptable at B-233 209, 404, 460, 492, 634, 642, 672, 764, 783, 816, 863, 885 (13 incl.
155; expected 12.4); B-283 93, 116, 229, 252, 364, 444, 528, 673, 811, 920 (11; expected 10.2); B-409 321, 326, 408,
536, 554 (6; 7.1); B-571 203, 520, 688, 954 (5; 5.1). Twist quarter-order prime (never on an acceptable curve):
B-233 213, 311, 499, 547; B-571 633, 905. All 4000 words have bit 31 = 0 (the B-163 discriminator).

**Interpretation for Phase 1.** Four positive labels, zero negative labels from the binary runs. Under a filter
that independently rejects each acceptable candidate with probability 1/2 (prime-run rate 10/21), the first
acceptable candidate is the kept one with probability 1/2 per run, so 4/4 first-acceptable has probability 2^−4
versus 1 under no filter: likelihood ratio 16 against a coin-flip-type filter on the binary runs, independent of
candidate density. It says nothing against a deterministic rule that accepts these four curves; such a rule gains
four constraints from `results.jsonl` (trace sign is *not* one of them). Registry rows:
`phases/p1/binary/registry_rows.yaml` (`p1-binary-count-path`, `p1-binary-run-census`,
`p1-binary-first-acceptable`; search_bits 0).

## Decisions

* a = 1 fixed (published); only the published seed→b reading enumerated (it reproduces 4/4; no variant search).
* 1.2 × index is the deliverable range (PROPOSAL); the 1000-range is extra because counting is cheap, and is
  labelled informational so it is not mistaken for labels.
* Primality: MR-50 (gmpy2 `is_prime`) — probable; APRCL not run.
* One worker process throughout (two other jobs shared the box); PARI stack `parisizemax` 2 GB via `curves/pari_env.py`.

## Not done / caveats

* No alternative binary-procedure variants (`x962.binary.VARIANTS`), no alternative `a`, no B-163 work.
* "Mestre's algorithm" is PARI's own description `[FS]`; the empirical verification (10 published orders, 1100
  random-curve consistency checks, PARI-independent certificates) is what the census rests on.
* `results_extended.jsonl` is 5.6 MB; drop it from the commit if size matters — it regenerates in ≈7 min.

## Commands

```
. .venv/bin/activate && . .venv/ca_env.sh
python phases/p1/binary/enumerate.py                                   # 31.5 s
python phases/p1/binary/enumerate.py --limit 1000 --out phases/p1/binary/results_extended.jsonl --no-certify   # 406.5 s
python phases/p1/binary/controls.py                                    # ≈95 s; CONTROLS PASSED
python phases/p1/binary/test_binary.py                                 # 5/5 passed
```
