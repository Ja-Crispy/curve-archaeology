# phases/p1/mechanism — Phase 1 Step 5: the mechanism track

Question (PROPOSAL Phase 1 Step 5): is there a *mechanism* in the 1997–98 generator that (i) reproduces the
10-of-21 published/skipped split on the six prime runs, (ii) accepts 4/4 on the four binary runs eleven days later
(the published binary curve is the first acceptable candidate in every run — `phases/p1/binary/`), and (iii)
reproduces a second artefact bit-exactly (the only route above the 18.4-bit label capacity)?

**Answer (2026-12-25, on top of Gate 0 commit 995c453): no.** Every pre-registered mechanism is negative or
analytically dead; the only exact label fit in ≈400k hypotheses is a seed-sweep chance hit that fails the binary
check, as the null control predicted. Full numbers: `results.json`, `results_supplement.json`, `controls.json`;
discussion: `research/mechanism.md`.

| file | what |
| --- | --- |
| `preregistration.yaml` | the 15 mechanisms with predicate, parameters, search_bits and the three checks, written **before** running (sha256 `17095d32f18249cc1843c0a20790b1b89e4c5eb124c40081ef87d0f77c0a85ec`, 2026-12-25 05:46 UTC) |
| `preregistration_supplement.yaml` | one `exploratory` model suggested by the fetched LiDIA ECO source (M3e) and the M2c 25/25 null completion, written before `evaluate_supplement.py` ran (sha256 `06fa136d32780ace8cb1689e40450cc241ea1197a5190d5993818e956a68555d`, 06:00 UTC) |
| `evaluate.py` | evaluates M1–M4, M6 once; writes `results.json` (181 s, one process, no PARI); refuses to run if `preregistration.yaml` changed after `results.json` was written |
| `evaluate_supplement.py` | M3e and the M2c null completion; writes `results_supplement.json` (72 s) |
| `controls.py` | rule-8 planted controls for the M2c/M2d pipelines; `controls.json` |
| `test_mechanism.py` | exits 1 on failure (hash consistency, label freeze, FreeLIP MR port, point tests, process-model and LiDIA-rule unit cases) |
| `registry_rows.yaml` | rows for `registry/hypotheses.yaml` (the lead merges them) |

Inputs: `data/candidates/*.jsonl` (MANIFEST sha256 recorded in `results.json`), `phases/p1/binary/results.jsonl`,
`data/params/nist_binary.json` (field polynomials), `seeds/runs.py` (srand48 arguments), `gens/core/freelip.py`,
`gens/core/rand48.py`, `x962/gf2m.py`. Nothing typed in.

## Labels

21 labelled positions (bit i of every "prime vector" below), stream order within run:
`prime239: 36 1562 **2185** **2320** 2491 2682 2863 **3048** · prime192: **139** 2198 **5228** 5405 **6013** · P-521: **1136** ·
P-256: 876 **1842** · P-384: **2688** · P-224: 777 1485 5736 **7026**` (bold = published). The 17 prime-order
candidates removed only by the length rule are unlabelled and enter only the draw-accounting scope `allprime`.
Binary: B-233 155, B-283 32, B-409 60, B-571 73 are each the first and only acceptable candidate.

## Results by mechanism

| id | mechanism | hypotheses | (i) prime 21 labels | (ii) binary 4/4 | (iii) second artefact | verdict |
| --- | --- | --- | --- | --- | --- | --- |
| M1a | D.1.4 square root of −27/c randomised | 0 (analytic) | deterministic for 18/21 (p ≡ 3 mod 4); only P-224 (3 skipped/1 published) has the Lucas branch | n/a | — | cannot act in five of six runs |
| M1b | A.2.2 near-primality / rmin | 0 | all 21 pass (recomputed) | trivially | — | dead |
| M1c | Miller–Rabin with FreeLIP `zrandom` bases | 0 | 0 false composites in 21 × 1000 random-base rounds (lip.c `zcomposite` port); composites detected | cannot differ | draw count: `zprobprime(n,7)`, `zprime(n,7,0)`, `zprime(n,8,2)` each consume **exactly 7** single draws on a prime — consistent with the 7 discarded draws before the first `zrandomb(p)` of the six base-point seeds; `zprobprime(n,50)` would consume 50 | dead as a filter; alive as a draw consumer (D_pre ∈ {0, 7, 50} in M2) |
| M1d | length rule = sign of t | 2 | published t>0: 9, t<0: 1; skipped 8 / 3 | binary published: two of each sign | — | does not separate (prime239v2 has t < 0) |
| M2a | A.3.1 one-random-x check, FreeLIP zrandom, structured seeds × D_pre × scope | 36 | 0 hits; best 14/21 | — | none available | negative; null 0/1000 |
| M2b | same, `zrstarts(s)`, s = 0..65535 | 393,216 | **1 hit** (s = 11031, D_pre 7, viable) — chance expectation 0.19 | the hit passes 2/4 binary runs → fails 25/25 | none | enumeration only: null control 200/1000 at 21/21 (expected 187.5), 15 at 25/25 (expected 11.7) ⇒ **not tested** (rule 8); the hit is noise by construction |
| M2c | same, second `srand48(t+δ)` stream, δ ∈ [−300, 300], bytes/words, clock/halved, scope | 4,808 | 0 hits; best 18/21 | — | none | negative at 25/25 (null 0/1000; at 21/21 the null gives 2 chance hits, expected 2.3); planted 100/100 |
| M2d | x from the candidate itself (SEED, c, b, SHA-1(SEED), stream head) | 5 | 0 hits; best 11/21 | binary x=seed 3/4, x=b_pb 2/4, x=b_nb 2/4 | none | negative; null 0/1000; planted 100/100 |
| M3a | Elkies-only SEA abort: L_E = least L with 2∏Elkies ℓ ≤ L > 4√q | 2 (F6) | published L_E 167–401, skipped 139–233; no threshold separates; best 17/21 **with published = harder** | binary L_E 179/197/269/457 | — | negative |
| M3b | Atkin count and exact match-and-sort size at the Schoof bound | 4 (F6) | no threshold separates; best 16/21 and 18/21, again **published = larger set** (27.5–81.3 bits vs 16.8–47.4) | binary 30/39/60/102 bits | — | negative; the direction matches pilot lead L2 (ℓ = 11) |
| M3c | eigenvalue sign error at one ℓ ∈ {3..23} (= family F4) | 16 | best 16/21 at ℓ = 11: published Elkies 4 / Atkin 6, skipped Elkies 10 / Atkin 1 — **the pilot's L2 numbers reproduced exactly** | types recorded | — | F4 pilot negative **reproduced** in-repo |
| M3d | binary counts by a different program | 0 | — | explains (ii) for any prime-only mechanism | — | documentary; period software obtainable: see below |
| M3e | LiDIA ECO stopping rule (exploratory, from the fetched source) | 20 | 0 hits; best 10/21; with the fetched table (ℓ ≤ 293, cap 9·10⁶) the rule **rejects the published P-521** (and B-571) and keeps all 20 others | 3/4 | — | negative; whatever counted P-521 had a bigger table or cap |
| M4 | K workers × block L × assignment × worker rule × selection | 832 (pre-reg said 1,600: arithmetic slip, charged at 1,600) | **0 consistent**; prime239 alone excludes all 832 (its first acceptable, 36, is always the first report), prime192 leaves 28, P-256 118, P-224 22 | vacuous (one acceptable per run) | — | negative; contains F8's 60 rules (0 consistent); planted 100/100, null 11/1000 |
| M5 | editorial choice | 0 | untestable | trivially | — | archive evidence listed in `research/mechanism.md` |
| M6 | numbering key of v1/v2/v3 | 7 | prime239 numbered by stream index (and by decreasing b); prime192 by increasing SEED value only — no key orders both runs | — | — | observation |

Search bits spent on this track: log2(36 + 393,216 + 4,808 + 5 + 2 + 6 + 16 + 20 + 1,600 + 7) ≈ **18.6**, dominated
by the M2b enumeration (which is reported as an enumeration, not a test). Label families touched: F4 (reproduced),
F6 (6 rules, negative), F8 (60 rules inside M4, negative) — the lead charges each once.

## Period software (M3d)

* **LiDIA with the ECO package** (Müller/Maurer, `src/ec_order/eco_gfp`, 61 modular-polynomial files to ℓ = 293,
  `MAX_MEQ_PRIME = 1019`, `trace_list::MAX_NOF_TRACES = 9000000`, early-abort curve generator
  `EC_domain_parameters_P1363.cc`) is obtainable: GitHub `mkoeppe/LiDIA` (= `passagemath/upstream-LiDIA`), master
  tarball sha256 `3c3322a3c037f87f0ee118c01c2642ee766873d9c887a3d6524147fd40871876`, 22.0 MB, fetched 2026-12-25
  into the untrusted directory. It is the 2001–2006 tree (ChangeLog from 2001; copyright 1994–2001), not a 1997
  snapshot; `mkoeppe/LiDIA-history` (SVN conversion) returned 404 for every branch tried. **Not built** (time box;
  it is C++ of 2001 vintage and needs GMP/libtool work) — the stopping rule was transcribed instead (M3e).
* **ECPP** (Morain): the home page is reachable but offers no download of ECPP V3.4.1 (binary-only distribution
  historically); the 1997 version is not obtainable.
* **Lercier's F_2^n code** (X9.62 refs [24][25]): perso.univ-rennes1.fr resets the connection; not obtainable.
* **PARI OLD/1.39**: pari.math.u-bordeaux.fr resets the connection (and 1.39 had no SEA). **NTL**: only 11.x on
  the download page; 1997 NTL had no point counting. **SIMATH**: 404. **KASH**: page reachable, no 1990s source.

## Reproduce

```
. .venv/bin/activate && . .venv/ca_env.sh
python3 phases/p1/mechanism/evaluate.py             # 181 s → results.json
python3 phases/p1/mechanism/evaluate_supplement.py  # 72 s  → results_supplement.json
python3 phases/p1/mechanism/controls.py             # 30 s  → controls.json
python3 phases/p1/mechanism/test_mechanism.py
```
