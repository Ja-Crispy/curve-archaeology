# research/registry.md — notes from the registry builder (key: `registry`)

Date: 2026-12-24. Scope: `registry/`, `reports/phase0.md`, `research/README.md`, `phases/README.md`, this file.
Pure writing and light scripting from `PROPOSAL.md`; no PARI, no downloads, no constants typed from memory.
Every number below is either `[C]` (recomputed here with the command shown) or `[PROPOSAL §x]` (copied from the
proposal, which is the only source these files trace to).

## What was built

| File | What it is |
| --- | --- |
| `registry/SCHEMA.md` | field-by-field schema of the four registry files; status enum; the scoring rules copied from §2 with the thresholds; the append-only rule |
| `registry/hypotheses.yaml` | 31 rows: every computation the proposal records as already run in the pilot (Appendix A + phase texts), each `claimed-*-unverified`, `provenance: pilot` |
| `registry/phase1_families.yaml` | F1–F10 with rule counts (167) + reserve (89) = 256; the capacity accounting (18.4 bits, per-run 12.1, rule-counting conventions, dead features, the four discriminating prime239 labels, the q = 1/2 baseline); the ≈64-rules-spent reconciliation |
| `registry/prior_art.yaml` | 15 entries from Appendix D and the public claims cited in Phases 0/2/3/5/6, each with `status` and `reverify` + a named re-verification sample; the blocked-source list |
| `registry/budget.yaml` | 23 targets with capacity, best reachable tier, `spent` entries naming hypothesis rows, cumulative `search_bits` (log-sum), the §6 catalogue-sweep figures (2^76.6 / 2^61.8 → margins 83.4 / 98.2 on 160 bits) |
| `registry/validate.py` | loads all four files; required fields/enums; recomputes margin and tier (with caps) and the ledger sums; flags negatives without rule-8 controls, unverified generators, unscored leads |
| `reports/phase0.md` | Gate 0 skeleton: every Phase 0 checklist item tagged done-in-pilot / open / n/a, the pinned-source manifest (hashes from the proposal), the pilot benchmark table with empty in-repo rows |
| `research/README.md`, `phases/README.md` | as specified |

## Verified here `[C]`

- `python3 -c` recomputation of every capacity figure the proposal states: log2 C(21,10) = 18.428 (proposal 18.4); per-run 5.807 + 3.322 + 1 + 2 = 12.13 (proposal 12.1); log2 16! = 44.250; 8·log2 16! = 354.00; log2 256! = 1683.996 (proposal 1684); F1–F10 sum = 167, +89 = 256; 160 − 76.6 = 83.4 and 160 − 61.8 = 98.2 (proposal "margin 83" / "margin 98"). All agree.
- `python3 registry/validate.py` → exit 0, 0 errors, 41 warnings (see below).
- Mutation test on a scratch copy (`/tmp/claude-0/s/503358631545/scratchpad/regtest/`): the unmodified copy passes; eight deliberate corruptions (wrong margin; Tier A despite the one-target cap; an exploratory row claiming B; `status: negative` with 60-trial controls; a missing required field; a duplicate id; capacity 50 with `best_reachable_tier: A`; a tampered §2 threshold) each exit 1 with the right error. Command and output are in the agent's final report; the test script is not kept in the repo (it mutates YAML in scratch).

## Decisions taken (and why)

1. **Pilot rows are imported as `claimed-*-unverified`, not as results.** The pilot's code and data are gone; CLAUDE.md rule 11 requires every reported number to be regenerable by one documented command. A new row with `provenance: repo`, a commit hash and `supersedes:` is how each pilot number becomes evidence. The Gate 0 skeleton tracks this.
2. **One row per Phase 1 family, not per rule.** The proposal gives the rule counts per family (8/26/9/8/6) but not the per-rule list; inventing 57 rules would be fabrication. The F5 walks are the exception (E ∈ {b exists, b missing} × m ∈ {1,2,3} is fully determined by the text) and are stated inside the single F5 row. Phase 1 Step 3 re-registers each rule individually before re-running.
3. **The two Tier-C leads are rows with `rules: 0`** (their family already paid), `exploratory`, `match_bits: null`, `tier: C` with a `tier_basis` and a `confirmation_test` fixed now (the four discriminating prime239 candidates and the Step 2 binary-run labels). They do not separate the labels (10/10 vs 4/11; 6/10 vs 1/11) and are not scored.
4. **FreeLIP negatives: controls below rule 8.** The pilot ran planted controls at 60/60; rule 8(a) requires ≥100 trials. The rows keep the pilot's numbers and `validate.py` flags them "not tested" until re-run. `search_bits = 111` = 107-bit state space (§4) + 2 (four slicings) + 2 (four siblings) — charged provisionally in `budget.yaml`.
5. **GOST CryptoPro-C prime: recorded at Tier C, status `claimed-positive-unverified`, `method: algebraic`.** Rule 3's algebraic accounting (256 target bits − 64 recovered-seed bits − 4 search bits = 188) is nominally Tier A, but: rule 5 caps a one-target explanation at B; §2's Tier B needs an independent corroboration and there is none on record (the generator's bit-exact reproduction of the eight RFC 4357 34.10-94 sets is a generator test vector, not a sibling explanation); the proposal itself says "Tier-B/C pending the choice's explanation" and "needs independent reproduction before any claim". `validate.py` encodes exactly these caps. The `search_bits = 4` is an **estimate** (pilot breadth unrecorded) and is labelled so.
6. **Repo reading of rule 3 for algebraic recoveries:** margin = target bits − recovered-seed bits − search_bits (the proposal's text says "target bits minus recovered-seed bits plus the bit-exact forward reproduction"; subtracting the scan breadth as well is the conservative choice and is documented in `SCHEMA.md`). Lead may relax it.
7. **Label rules are exempt from the PRNG planted/null control check** (rule 8 is about pipelines); instead `validate.py` warns when a label-rule row's `result` has no contingency table (Phase 1 Step 4). Four pilot family rows carry that warning because the tables were lost.
8. **Budget ledger uses log2 Σ 2^search_bits**, not a plain sum, because `search_bits` are log-sizes of hypothesis spaces. `validate.py` recomputes it. Phase 1 is kept in rules (margin = 18.4 − log2 N).
9. **Statuses** follow the task's wording (`claimed-negative-unverified → reproduced/refuted`) for both third-party and pilot provenance; `provenance` distinguishes them.

## Open questions for the lead (recorded in the YAML too)

- **Label-budget accounting** (`phase1_families.yaml: accounting.open_question_for_lead`; `budget.yaml: phase1-labels.outside_the_rule_count`): §2 says to count every hypothesis "across all phases, pilots included", yet the proposal charges only ≈64 rules, leaving (a) the ≈150 public pre-registered features and (b) the 2,952 mechanism-track parameterizations (`p1-mech-random-point-replay`, 11.5 bits) outside the N ≤ 256 budget. If both count, the label budget is exhausted before Phase 1 begins (log2(64 + 2952) ≈ 11.6 > 8) and only Step 2 / Step 5 / Step 6 can add evidence. Even at 64 rules the margin floor is 12.4 — already below Tier C — which is the proposal's own point ("Phase 1 cannot reach Tier A or B from the labels alone").
- The 57-vs-64 difference (F1–F5 tabulated vs Appendix A's "≈64") is charged as 7 unitemized rules; if the lead wants 57, edit `budget.yaml: phase1-labels.spent[1]` and `phase1_families.yaml: accounting`.
- Pilot breadth is unrecorded for three rows (`p5-gost-…` scan breadth, `p3-brainpool-sm2-…` curve count, `p6-gost-sbox-shuffle-scan` box count) and unknown for one (`p6-pi-not-a-shuffle`, `search_bits: null`). All are marked ESTIMATE/UNKNOWN in `search_bits_basis`.

## What the 41 validator warnings mean

13 negatives are "not tested" under rule 8 (controls missing, incomplete, or 60 < 100 trials); 9 negatives touch generators that do not yet have their two vectors in `gens/` (rule 4) — flip `generator_verified` as `gens/` lands; 4 label-rule rows lack contingency tables; 4 positive/lead rows are unscored by design (`match_bits: null`); 1 tier-cap notice (GOST); 2 sibling-charge notices in the budget; 13 prior-art entries have no URL in the proposal (`url: null`) — the Phase 0 prior-art sweep must locate and hash them. None is an error; all are meant to stay visible until fixed by in-repo work.

## Not done / could not verify

- No pilot result was re-derived here (out of scope for this key; no PARI, no fetches). Every `provenance: pilot` row awaits its `provenance: repo` successor.
- Prior-art URLs beyond the two the proposal gives (Anthropic post, Valsorda) are `null` — not guessed `[MU]`-free by design.
- `phases/p0 … p7/` directories were not created (only `phases/README.md` was in scope); `reports/phase1–7.md` do not exist yet.
- The Dockerfile / pinned container is listed as open in `reports/phase0.md`; it belongs to another key.

## Commands

```
python3 registry/validate.py            # 0 errors, 41 warnings, exit 0
python3 registry/validate.py --quiet    # summary only
```
