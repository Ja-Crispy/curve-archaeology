# HANDOVER — Curve Archaeology

For an agent joining this project. Read this, then `CLAUDE.md` (binding rules), then `PROPOSAL.md`. Everything you need to verify, plan, and build on the existing work is here or linked from here. Last updated 2026-12-24.

## 1. What the project is, in one paragraph

Deployed cryptographic standards contain "random-looking" constants whose origin was never documented (NIST curve seeds and base points, the secp256k1 base point, Dual_EC_DRBG's point Q, the French/Chinese/Russian national curves, several S-boxes). In October 2026 Anthropic's Frontier Red Team showed the NIST prime-curve seeds are consecutive bytes of the C library's `drand48()` after `srand48(unix_time)` for timestamps in 1997–98 — a 25-year mystery closed by recognizing a weak PRNG's fingerprint, recovering its state by lattice reduction, and reading the clock back out. This project applies that method, with rigorous evidence accounting, to every other constant that is still unexplained. It is legitimate, defensive, publishable research; its results *increase* trust in the standards. See PROPOSAL §1 for scope and non-goals.

## 2. Repository state

- GitHub: `Ja-Crispy/curve-archaeology`. Work branch: **`ccr-bcbf96ff-k8l4w5`**. `main` is the empty initial commit.
- **PR #1** (open): merges the proposal into `main`. https://github.com/Ja-Crispy/curve-archaeology/pull/1
- Commits so far (oldest first):
  - `bb5c336` Finalize proposal (Rev. 2) — `PROPOSAL.md`, `CLAUDE.md`, `README.md`
  - `8ddb5ff` Phase 6 / evidence-standard refinements from the S-box pilot
  - `b605c6d` Phase 1 rigor and budget corrections from the enumeration pilot
  - `e7add8b`, `6ab9f9f` (Codex) standalone ECDSA interop suite, `research/interop/` — supplementary, not provenance
  - `3d5e283` (Codex) `research/timeline.md` (Federal Register / Crossref records; an effective-date discrepancy between the FIPS 186-2 notice and NIST's 2015 retrospective) and `research/prior_art.md` (preliminary bibliography, 12 full digests)
  - `ebe2102` **wave 1** Phase 0 implementation: `gens/` (196 vectors), `x962/` (16 tests) + `curves/` (6) + `data/params/` (10 pinned docs, crosscheck 0 problems), `solvers/` (139 tests incl. rule-8 controls), `registry/` (validator), `reports/phase0.md`, `research/*.md`, `seeds/` (shared run tables), `scripts/setup_env.sh`, this file
  - **Phase 1/2/5 results** (`b807262` families, `00f5dd8` mechanism, `929b0f0` GOST siblings, `57cf9e5` base points, `3b56358` B-163, + registry merges): see `reports/phase1.md`, `reports/phase2.md`, `git log`. Gates 0, 1 and 2 passed (sign-offs recorded in the reports).
  - `1fb4145` **archive track**: 1997-11-17 X9.62 draft obtained and parsed — curve list identical to 1998; hash-formula draft-difference claim refuted; outreach asks prepared, nothing sent (`phases/p1/archive/`).
  - `048c385` + `1f3b892` **GOST Tier-A push**: no second GOST constant carries the Procedure A′ signature (controlled negatives; CryptoPro-C stays Tier B); TC26 Edwards seeds pinned with provenance and verified Streebog → d (`phases/p5/tierA/`).
  - `d0ae004` + `80099ce` **Phase 3 (SECG/X9.62 base points)**: census of 691,808 G-preimages over 59 curves; 25 of 57 distinct curves structured (reuse graph); sect113r1/r2 explained (Tier A, canonical choice); stored strings a controlled negative at ≈64 bits; `c2onb239v5` published G has order 6n (`phases/p3/`, `reports/phase3.md`, `research/secg.md`). Gate 3 awaiting sign-off.
  - `8f0a762` + `4a1ae08` **wave 2**: `phases/p1/census.py` + `data/candidates/` (frozen 38,900-candidate census, MANIFEST sha256, exact Appendix A reproduction, 136 tests); `phases/p1/binary/` (Phase 1 Step 2: all four binary runs enumerated with a validated GF(2^m) counting path — **zero skipped acceptable candidates**, published curve first-acceptable in every run); `phases/p5/` (GOST CryptoPro-C prime **reproduced** with the verified generator, full controls, ruled Tier B); 11 registry rows merged
- Layout target (PROPOSAL §4): `gens/` bit-exact PRNGs · `solvers/` lattice/rewind/CVP/fingerprint/shuffle · `x962/` verifiable generation (prime + binary) · `curves/` point counting + features · `data/params/` pinned primary-source constants · `data/candidates/` frozen census · `registry/` hypothesis ledger · `reports/` gate reports · `research/` agent notes · `phases/p0..p7/`.

## 3. What is established (and how to re-verify it)

Everything below was reproduced from scratch in a sandbox pilot (PROPOSAL Appendix A). The pilot's code and data lived in ephemeral scratch space and were **lost in a container swap**; wave 1 is rebuilding them inside the repo. Until that lands, Appendix A is the record.

| Claim | Status | How to re-verify |
| --- | --- | --- |
| Ten NIST/X9.62 prime seeds = blocks of `(int)(drand48()*256)` after `srand48(t)`; four binary seeds = five 31-bit `lrand48()` words after `srand48(t/2)` | Published result, reproduced | `gens/test_vectors.py` (wave 1); the two scripts printed in the Anthropic post |
| Six base points (P-192 + five X9.62 example curves) = FreeLIP `zrandom`, seeds 20000/20420/20507/20509/20512/20517, 7 discarded draws | Published result, reproduced | `gens/` FreeLIP tests |
| `srand48` state + 1997-98 timestamp recovered from the 20 seed bytes alone, all ten seeds, by LLL+Babai (dim ≤ 20; 6–7 outputs suffice) | Reproduced | `solvers/tests.py` (lattice + rewind acceptance) |
| Full candidate census: 21 viable (prime order, `bitlen(n) ≤ bitlen(p)`, MOV ok) up to the last published index; 10 published, 11 skipped; agrees exactly with Valsorda and with Anthropic's figure | Reproduced (3 independent computations) | wave 2 `phases/p1/census.py` → `data/candidates/` |
| 17 further prime-order candidates rejected only by the length rule (P-192 run 7, P-224 8, P-384 2); the rule and "prime order" are **absent from the X9.62 text** | Verified from primary text | PROPOSAL Appendix B; `data/params/SOURCES.json` |
| B-163 seed regenerates its published normal-basis `b` bit-for-bit → genuine seed, not an erratum | Reproduced | `x962/` binary tests |
| FreeLIP state-complete test (26-bit limbs, 4 layouts, controls 60/60, 0 false positives/1000+) excludes the recipe for P-224/256/384/521 base points | Reproduced | `solvers/zr_state.py` acceptance test |
| Early-abort `ellsea(E,1)` is sound (0 false aborts in a full audit of the P-192 run) and returns the complete order when non-zero | Verified | `curves/count.py` tests |
| Census cost: 46 CPU-min for all six runs (31 min wall, 2 procs); ≈9 min wall for 10k candidates/size on 32 cores | Measured | benchmarks in wave 2 |

**Negative results already spent** (count against the Phase 1 budget; see `registry/hypotheses.yaml`): ≈64 pre-registered rules (auxiliary factorizations; residues mod 3/4/8; quadratic characters; Kronecker symbols ℓ≤23; six RNG-consumption walks); the X9.62 random-point replay mechanism across 2,952 parameterizations — **none** separates the 10/11 split. Two Tier-C leads only: `t mod 8 ∈ {5,7}`; `Kronecker(D/11)`.

**One new positive, UNCONFIRMED** (reproduce before any claim; `registry` status `claimed-positive-unverified`): the GOST CryptoPro-C field prime is the output of the GOST R 34.10-94 Procedure A′ LCG (`97781173·x + c mod 2³²`) with `x0=3, c=0x123`, validated on all eight RFC 4357 vectors. The generator was transcribed from Bouncy Castle, not the standard; re-implement from the standard's text first (PROPOSAL Phase 5).

## 4. The intellectual core you must internalize

- **Capacity first (PROPOSAL §2).** Before searching, write the target's entropy and the best reachable tier. The #1 target (why 10 of 21 curves) carries only **18.4 bits**; no rule found from its labels can exceed Tier C. Evidence must come from a *mechanism* that reproduces something else bit-exactly. The S-box π (≈78.5 free bits, best-case margin ≈30) is "accounting only".
- **Every hypothesis is registered before it runs, and every negative needs controls** (CLAUDE.md rules 2, 8). A negative without a passing planted-target control is "not tested".
- **The length-rule trap:** `bitlen(n) ≤ bitlen(p)`, "trace positive", and `n ≤ p` coincide on every prime-order candidate in five of six runs; only prime239-run candidates 1562, 2491, 2682 (skipped) and 2320 (published) separate them. Any proposed filter rule must be checked against these four or it is just restating the size rule.
- **Dead features:** MOV (`k ≤ 1023`) and anomalous never fire on any prime-order candidate; root choice is not a filter on P-224.
- **Disclosure (rules 7, 13):** the agent publishes nothing and contacts no one; the user does. The Dual_EC phase has a hard stop: a recovered trapdoor scalar is a live key — do not commit it, do not publish, write a private note.

## 5. Environment setup (verified 2026-12-24)

One command from the repo root: **`bash scripts/setup_env.sh`** (≈2 min; idempotent). It creates `.venv` (cypari = PARI 2.15.x, fpylll + cysignals, gmpy2, numpy, pyyaml, pypdf) and installs PARI's `seadata` package into `.paridata/data`, then self-tests by counting P-192. Activate with `. .venv/bin/activate && . .venv/ca_env.sh` (sets `CA_PARI_DATADIR`). Note: `pari.math.u-bordeaux.fr` often resets connections; the script falls back to the identical Debian `pari-seadata` orig tarball (sha256 prefix `c9282a525ea3f92c`, 19.2 MB). Without seadata SEA is 3–4× slower (P-192: 3.2 s vs 0.7 s). Manual equivalent:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install cypari gmpy2 numpy pyyaml cysignals fpylll      # fpylll needs cysignals
curl -sSL -o seadata.tgz https://deb.debian.org/debian/pool/main/p/pari-seadata/pari-seadata_0.20090618.orig.tar.gz
mkdir -p .paridata && tar -xzf seadata.tgz --no-same-owner -C .paridata   # → .paridata/data/seadata/
```
```python
from cypari import pari
try: pari('default(parisizemax, 2000000000)')
except Exception: pass                 # raises but takes effect
pari('default(datadir, "<abs path>/paridata/data")')
n = int(pari.ellsea(pari.ellinit([-3, b], p), 1))   # 0 = small factor found; else the FULL order. Never negative tors.
```
Tools on the box: `gcc`, `openssl` 3.0 (`openssl ecparam -name X -param_enc explicit -text -noout` is the second parameter source), `curl` via an HTTPS proxy (never disable TLS). `pip` works; `apt` does not. Known to block scripted fetches: eprint.iacr.org, web.archive.org, legifrance, tc26.ru, cyber.gouv.fr. Budget 0.5 GB RAM per SEA worker at 521 bits. `curves/pari_env.py` (wave 1) wraps the PARI setup; `CA_PARI_DATADIR` env var points at the seadata dir.

## 6. Work in flight (wave 1, four parallel builders) and what comes next

| Area | Owner dir | Deliverable | Acceptance |
| --- | --- | --- | --- |
| Generators | `gens/` | three-layer library (core/seeding/consumers), `test_vectors.py`, `vectors/*.json` | every generator: 2 independent vectors; rand48 bit-exact vs compiled libc for 8000 blocks × 10 runs; FreeLIP regenerates 6 base points |
| Procedures + params | `x962/`, `curves/`, `data/params/` | seed→c→b prime & binary; pinned sources with sha256; params parsed by script; `count.py`, `features.py` | all 10 prime + 5 binary (incl. B-163) seeds regenerate published `b`; orders of all 10 curves |
| Solvers | `solvers/` | `lcg_lattice`, `rewind`, `zr_state`, `fingerprint` (+ skeletons `seed_sweep`, `default_stream`, `shuffle`, `bm_profile`), `tests.py` | 10 seeds → timestamps; FreeLIP: 6 known recovered, 4 later NOT; controls per rule 8 |
| Registry | `registry/`, `reports/`, `research/`, `phases/` | `hypotheses.yaml`, `phase1_families.yaml`, `prior_art.yaml`, `budget.yaml`, `validate.py`, `reports/phase0.md` | `validate.py` passes; every row traces to PROPOSAL |

**Wave 2:** `phases/p1/census.py` regenerates the full enumeration into `data/candidates/` (six runs to 8000; P-384/P-521 as far as budget allows), the Valsorda comparison, benchmarks, the early-abort audit. Then **Gate 0** (`reports/phase0.md`) and user sign-off.

**State at 2026-12-26 (after Gate 3 report):** Phases 0, 1, 2 (2a/2b), 3 and 5 are run and merged; see `reports/phase{0,1,2,3}.md`. Open: Phase 2c (halved clock; binary base points via `[h]`-preimages — note Phase 3's census already covers `[h]` and `k ≤ 64` preimages of every NIST K/B base point: no structure except K-163), Phase 4-DualEC (under its own gate; nothing run), the typed-input lead on the Certicom strings (needs a pre-fixed confirmation test), and unported generators (MIRACL, Crypto++, Security Builder, Maple ≥ 10). Codex asks outstanding: 13 `url: null` prior-art entries; `x962/` conformance checks → `research/conformance.md`.

**Original plan after Gate 0, in priority order:** Phase 1 Steps 1–2 (freeze census; enumerate the four **binary** runs for held-out labels — nobody has done this publicly); Phase 1 mechanism track (rebuild period point-counting code on FreeLIP; tie any mechanism to the six base-point seeds); Phase 5 GOST reproduction (cheap, possibly the first Tier-A result); Phase 2 B-163 seed-sweep with the full generator library; Phase 4-DualEC under its gate.

## 7. Conventions for collaborating agents

- Own a directory; do not edit another agent's. Notes go in `research/<key>.md` **in the repo**, never only in scratch space (that is how the pilot was lost).
- Do not commit on behalf of a wave in progress; the lead commits per wave. If you are the lead, commit with the attribution footer in the session's system reminder.
- No constants from memory; parse from pinned sources; cross-check against OpenSSL or std-curves. Tag every claim `[FP]/[FS]/[C]/[MU]`.
- Run the tests before reporting; report the exact command and output. Say plainly what is unfinished.
- Prior-art first (rule 12): a large public negative-result corpus exists (`registry/prior_art.yaml`, PROPOSAL Appendix D). Do not re-derive it; import, sample-reverify, cite.

## 8. Quick verification checklist for a newcomer (≈15 minutes once wave 1 lands)

1. `git log --oneline` shows the commits in §2. `python registry/validate.py` passes.
2. `python gens/test_vectors.py` — all vectors pass.
3. `python solvers/tests.py` — ten timestamps recovered; FreeLIP 6-yes/4-no; controls pass.
4. `python -m x962.tests` (or as documented in `x962/README.md`) — 15 seeds regenerate `b`.
5. Read `reports/phase0.md` for what remains open before Gate 0.
