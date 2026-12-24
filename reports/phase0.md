# Gate 0 report — environment and ground truth

**Status: SKELETON (open).** Written 2026-12-24 from `PROPOSAL.md` Phase 0. Every checklist item is marked one of
`done-in-pilot (to be re-run in repo)`, `open`, or `n/a`; the lead ticks items as the wave-1 builders finish and
replaces the pilot numbers with in-repo numbers (one documented command each, CLAUDE.md rule 11). Nothing below is
evidence until it has been regenerated in this repository: the pilot's code and data were lost (agent brief).

**Gate 0 criterion** (PROPOSAL Phase 0): every regression test passes; the generator library reproduces its vectors;
this report holds the benchmark table and the pinned-source manifest. Phase 0 blocks everything (§5, §6).

Legend: `[P]` done-in-pilot (to be re-run in repo) · `[ ]` open · `[–]` n/a

## 0.1 Reproduce the published result

| | Item | Status | Where | Registry row |
| --- | --- | --- | --- | --- |
| [P] | Pinned container; `cypari`/PARI with `seadata`, `fpylll`, SEA at 521 bits | done-in-pilot (to be re-run in repo) — pilot: cypari 2.5.7 / PARI 2.15.4 + seadata; brief: venv at `SCRATCH/venv`, Docker pin still to be written | `Dockerfile` (open) | — |
| [P] | Ten prime seeds + four binary seeds from `srand48`+`drand48`/`lrand48`, independently written code | done-in-pilot (to be re-run in repo) | `seeds/`, `gens/rand48.py` | `p0-nist-seed-regression` |
| [P] | Six FreeLIP base points from `zrandom` (seeds 20000, 20420, 20507, 20509, 20512, 20517) | done-in-pilot (to be re-run in repo) | `gens/freelip.py`, `seeds/` | `p0-nist-seed-regression` |
| [P] | One prime seed's `srand48` state from its 20 bytes alone (truncated-LCG lattice, no timestamp) | done-in-pilot (to be re-run in repo) — pilot recovered all ten; alternate readings caveat recorded | `solvers/lcg_lattice.py` | `p0-lattice-state-recovery` |

## 0.2 Fetch and pin every primary source (`data/params/`, URL + SHA-256 + section + date; cross-checked)

Pinned manifest from the Rev. 2 review (PROPOSAL Phase 0 table). An in-repo fetch must **match these hashes**; a mismatch is a finding, not a typo to fix.

| Document | SHA-256 (first 16, from PROPOSAL) | Note | Status |
| --- | --- | --- | --- |
| FIPS 186-2 | `7384ae9ddbf8e36e` | Appendix 6: all 100 curve values | [ ] open (re-fetch, match) |
| ANSI X9.62 draft 1998-09-20 | `6cb44495bf816008` | the only non-paywalled X9.62; procedure text (Appendix B) | [ ] open |
| FIPS 186 (1994) / 186-1 | `1ee5bf0d397dbd51` / `b2701fb61cb7fd3e` | DSA example seeds | [ ] open |
| SP 800-186 | `53c7cf3340528aaa` | current; names Gaussian normal basis | [ ] open |
| SEC 2 v1.0 / v2.0 | `d1b16728ad83888f` / `87b8f3703364ed5b` | SECG seeds, `MinghuaQu` markers | [ ] open |
| NIST "Recommended Elliptic Curves" (1999-07) | `5920a161d9706d39` | PDF metadata (DVILASER/PS, Distiller 3.01) is a provenance datum | [ ] open |
| SP 800-90A (2012) | (fetch) | Dual_EC P, Q — pin before Phase 4-DualEC | [ ] open |
| J08nY/std-curves | git HEAD pinned | machine-readable second source | [ ] open |
| X9.62 working draft 1997-11-17 (and earlier if recoverable) | — | archive track's primary evidence (Phase 1 Step 6) | [ ] open |

- [ ] Second-source cross-check of every value (OpenSSL explicit params — `data/pin_openssl_params.py` exists; std-curves; PARI; library vectors). A failing cross-check blocks the phase (rule 1).
- [ ] Prior-art sweep at phase start (rule 12): locate URLs for the `url: null` entries in `registry/prior_art.yaml`; retry the blocked sources listed there; record outcomes.

## 0.3 Implement and test the two generation procedures (`x962/`)

| | Item | Status | Registry row |
| --- | --- | --- | --- |
| [P] | Prime: `seed → c → b`, `a = −3`, `b² ≡ −27/c`, root `(−27/c)^((p+1)/4)` for `p ≡ 3 mod 4`; all ten `(seed, b)`; record which root each curve published (P-224: negative of the Tonelli–Shanks root with non-residue 11) | done-in-pilot (to be re-run in repo) | `p0-prime-root-convention` |
| [P] | Binary: `seed → b` via SHA-1 read in the Gaussian normal basis, converted to polynomial basis; all five B-curves incl. B-163 bit-for-bit | done-in-pilot (to be re-run in repo) | `p0-b163-seed-is-genuine` |
| [ ] | Hash-length formula: `s = ⌊(l−1)/160⌋`, `W₀` = `(l−160s)` rightmost bits with top bit cleared; implement **both** draft variants of the competing public claim and record which the published curves use | open | prior_art `hash-length-formula-draft-difference` |

## 0.4 Build and verify the generator library (`gens/`)

| | Item | Status |
| --- | --- | --- |
| [ ] | Every catalogue entry (§4: 55 entries; pilot had 40 bit-exact ports) ships two independent test vectors (source-embedded/published + reference runtime, e.g. compiled C or system libc) — rule 4 | open (pilot's 40 ports lost; `gens/rand48.py`, `gens/freelip.py` present, vectors dir empty at time of writing) |
| [ ] | `lrand48` and FreeLIP `zrandom` re-implemented from their C sources (not the published Python), checked against compiled C output | open |
| [ ] | Flip `generator_verified: true` on the registry rows that use each verified generator (`registry/validate.py` warns on every negative touched by an unverified one) | open |

## 0.5 Shuffle-tooling regression tests (`solvers/shuffle.py`)

| | Item | Status | Registry row |
| --- | --- | --- | --- |
| [ ] | MD2 S-table (RFC 1319) from its digit-driven Fisher–Yates shuffle | open | — |
| [ ] | Both RC2 tables (RFC 2268; 828 π-digits, 21 discards each) | open | prior_art `secg-generator-writeup-2026` (RC2 solved there) |
| [P] | Kuznyechik/Streebog π from the TKlog over `0x11D`; unique fit among all 3840 (polynomial, generator) pairs | done-in-pilot (to be re-run in repo) | `p6-tklog-pi-reproduction`, `p6-tklog-field-uniqueness` |
| [ ] | Recover a synthetic S-box set from a known `rand()` seed (planted control) | open | — |

## 0.6 Benchmark (fixes the Phase 1 budget)

Pilot numbers (PROPOSAL Appendix A; CPU-s per SEA call, one core). **Replace with in-repo measurements** and the command that produced them.

| bits | 192 | 224 | 239 | 256 | 384 | 521 |
| --- | --- | --- | --- | --- | --- | --- |
| early-abort avg (s) | 0.004 | 0.009 | 0.008 | 0.019 | 0.26 | 1.3 |
| full count avg (s) | 0.42 | 0.84 | 1.0 | 1.4 | 10 | 46 |
| in-repo early-abort | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |
| in-repo full count | [ ] | [ ] | [ ] | [ ] | [ ] | [ ] |

- Pilot: full six-run census ≈21,750 candidates = **46 CPU-min, 31 min wall, 2 processes**; to index 8000: 75 CPU-min. Early-abort SEA sound: 0 false aborts on 240 double-counted curves. Enumerating 10,000 candidates with early abort: 0.04–3.7 CPU-h by size. (Brief: full count ≈0.6/1.7/13.5/59 s at 192/256/384/521 bits on this machine; at most 2 worker processes.)
- [ ] In-repo benchmark command: `________` (to be filled).

## 0.7 Registry and bookkeeping (this agent)

| | Item | Status |
| --- | --- | --- |
| [x] | `registry/SCHEMA.md`, `hypotheses.yaml` (31 rows seeded from Appendix A and the phase texts), `phase1_families.yaml` (F1–F10 = 167 + 89 reserve = 256), `prior_art.yaml` (15 entries + blocked-source list), `budget.yaml` (23 targets), `validate.py` | done 2026-12-24; `python3 registry/validate.py` → 0 errors, 41 warnings (all deliberate flags) |
| [ ] | Supersede every `provenance: pilot` row with a `provenance: repo` row carrying a commit hash as each builder's regression test lands | open |
| [ ] | Decide the open accounting question in `phase1_families.yaml` (do the ~150 public features and the 2,952 mechanism parameterizations count against the N ≤ 256 label budget?) — lead/user decision before Phase 1 Step 3 | open |

## 0.8 Gate 0 decision

- [ ] All regression tests pass (`python -m pytest` from the repo root; command and output pasted here).
- [ ] Generator library reproduces its vectors (count: `__ / 55` entries with two vectors each).
- [ ] Benchmark table filled with in-repo numbers.
- [ ] Pinned-source manifest matched (all hashes above reproduced; mismatches listed).
- [ ] Prior-art sweep recorded.
- [ ] User sign-off (rule 6). Phases 1, 2, 5, 6 may then start in parallel (§6).

## Appendix — things the pilot did that are NOT Phase 0 deliverables but are registered (so nothing is off the books)

Phase 1 census and probes (`p1-*`), Phase 2 FreeLIP state negatives and y-sign observation (`p2-*`), Phase 3 half-point survey (`p3-*`), Phase 5 GOST/FRP/TC26 results (`p5-*`), Phase 6 S-box results (`p6-*`) — all `claimed-*-unverified`, `provenance: pilot`, in `registry/hypotheses.yaml`. Re-running them is Phase 1/2/3/5/6 work, not Gate 0.
