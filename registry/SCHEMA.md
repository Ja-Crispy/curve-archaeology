# registry/ — schema

The registry is the book of record required by `CLAUDE.md` rule 2 ("every hypothesis is a row … *before* it is run … rows are never deleted … nothing is tested off the books") and scored by the evidence standard of `PROPOSAL.md` §2. Four files:

| File | What it holds | Checked by |
| --- | --- | --- |
| `hypotheses.yaml` | one row per hypothesis (or per regression/provenance computation), before and after running | `validate.py` |
| `phase1_families.yaml` | the pre-registered Phase 1 rule families F1–F10 with rule counts and the label-capacity accounting (PROPOSAL Phase 1 Step 3) | `validate.py` |
| `prior_art.yaml` | the public-work corpus (PROPOSAL Appendix D and the public claims cited in the phase texts), imported with a status column and a re-verification flag (rule 2) | `validate.py` |
| `budget.yaml` | per-target capacity and the cumulative `search_bits` ledger (PROPOSAL §6 "Evidence-budget ledger") | `validate.py` |

Run `python3 registry/validate.py` after every edit. It exits non-zero on a hard error (missing required field, bad enum, duplicate id, arithmetic that disagrees with the stored numbers) and prints warnings for soft problems (negatives without passing controls, unscored rows, tier caps).

## Append-only

Rows are **never deleted or renumbered**. A wrong row gets `status: withdrawn` plus a `withdrawn_reason`, and stays. A re-run of a pilot row is a *new* row that names the old one in `supersedes`.

## `hypotheses.yaml`

Top level: `version`, `thresholds` (copied from PROPOSAL §2; validate.py asserts they are 64/32/16), `hypotheses: [ … ]`.

### Fields written **before** the run (required unless marked optional)

| Field | Meaning | Source rule |
| --- | --- | --- |
| `id` | unique, stable, lowercase; `p<phase>-<slug>` | rule 2 |
| `kind` | `hypothesis` (a provenance claim "H produced T"), `regression` (reproduces a published or already-explained value; no provenance claim scored), `provenance` (pins a value or a document fact; no PRNG claim), `observation` (a computed statistic registered so it is on the books; not a hypothesis) | §2 |
| `phase` | `0`–`7` or `4-dualec` | §5 |
| `target` | the constant(s) tested, named as in `data/params/` once pinned; a list for cross-target rows | rule 5 |
| `target_capacity_bits` | entropy of the target in bits, written **before** searching (§2 rule 1). Must agree with `budget.yaml` | §2 rule 1 |
| `best_reachable_tier` | `A`/`B`/`C`/`accounting-only`, from capacity alone: `< 80` bits cannot reach A; `< ~20` bits is accounting-only (§2 rules 1, 7) | §2 |
| `generator` | entry of the `gens/` catalogue, or `none` for a label rule / structural test | rule 4 |
| `generator_verified` | `true` only when the generator has its two independent test vectors in `gens/` (rule 4). A negative touched by an unverified generator is **void** | rule 4 |
| `slicing` | how PRNG output is assembled into the target (words, widths, byte/limb order, reduction/truncation) | §4 |
| `transforms` | seed/clock/consumer transforms applied (identity, ÷2, timezone, Java scramble, …) | §4 `rewind.py` |
| `parameter_ranges` | every free parameter and its range (seed window, offsets, L, k, …). Per-target parameters are paid per target (§2 rule 2) | §2 |
| `search_bits` | log2 of all hypotheses this row would have reported for T **or any sibling it scanned** (a whole state space counts in full; scanning M targets adds log2 M) | §2 |
| `search_bits_basis` | the arithmetic behind `search_bits`, in words | §2 |
| `era` | software, platform, date that would have produced it (rule 9) | rule 9 |
| `tags` | subset of `exploratory` (formed after seeing the target/labels; capped at C), `implausible` (cheap but era-implausible; still counted), `one-target` (no sibling run; capped at B, rule 5), `label-rule` (Phase 1 rule drawn from a family), `pilot` (computed in the lost sandbox) | §2 rule 5, rules 5, 9 |
| `controls` | `{planted_trials, planted_recovered, null_trials, null_hits}`; required for every negative (rule 8). Use `null` for unknown; `validate.py` then marks the negative "not tested" | rule 8 |
| `family` (optional) | Phase 1 family id from `phase1_families.yaml`, and `rules` = number of rules this row spends | Phase 1 Step 3 |
| `source` | where the row's claim comes from: a PROPOSAL section/appendix, a third-party reference in `prior_art.yaml`, or a repo path | brief |
| `provenance` | `repo` (run here, with commit), `pilot` (lost sandbox, Appendix A), `third-party` | rule 2 |

### Fields written **after** the run

| Field | Meaning |
| --- | --- |
| `status` | see enum below |
| `match_bits` | bits of T reproduced at positions fixed before comparison (`null` if unscored) |
| `margin` | `match_bits − search_bits` (recomputed by `validate.py`; for `method: algebraic`, see below) |
| `tier` | `A`/`B`/`C`/`noise`/`n/a`; recomputed from `margin`, then capped by tags (`exploratory` → ≤ C; `one-target` → ≤ B; `B` needs `corroboration`) |
| `corroboration` | for Tier B: the sibling explained at margin ≥ 16 with no new free parameters, or the pre-registered prediction that came true (§2 table) |
| `method` | `enumeration` (default) or `algebraic` (state recovered by lattice/factoring; rule 3 text: "report target bits minus recovered-seed bits plus the bit-exact forward reproduction"). For `algebraic` rows, `recovered_seed_bits` and `forward_reproduction: bit-exact` are required and `validate.py` computes `margin = target_capacity_bits − recovered_seed_bits − search_bits` — the repo's conservative reading of rule 3 (it also subtracts the breadth of the scan that found the structure) |
| `result` | free text: contingency table, best partial, what was and was not covered |
| `commit` | commit hash of the code that produced the result (`null` for pilot rows: the code is lost) |
| `wall_time_s` | wall time of the run |
| `confirmation_test` | for leads: the test fixed in advance that would confirm or kill it |
| `supersedes` / `withdrawn_reason` | append-only bookkeeping |

### `status` enum

| Value | Meaning |
| --- | --- |
| `registered` | written before running; not yet run |
| `running` | in progress (checkpointed job) |
| `negative` | run here; no hit at the reporting threshold **and** controls pass |
| `not-tested` | run here; no hit, but controls missing or failing (rule 8: "a negative without a passing control is not tested") |
| `positive` | run here; margin ≥ 16 and tier assigned |
| `noise` | run here; best margin < 16 |
| `claimed-negative-unverified` | imported (third party **or** the lost pilot); must be re-run here before it is relied on |
| `claimed-positive-unverified` | same, for a positive claim |
| `reproduced` | an imported claim re-run here and confirmed (new row names the imported row in `supersedes`) |
| `refuted` | an imported claim re-run here and contradicted |
| `withdrawn` | row kept, claim retracted (`withdrawn_reason` required) |

Pilot rows (Appendix A) are imported as `claimed-*-unverified` with `provenance: pilot`, because their code and data were lost with the sandbox; each must be re-run in-repo (new row, `supersedes`) before any gate report cites it as evidence.

## Scoring (PROPOSAL §2, verbatim thresholds)

- `margin = match_bits − search_bits`; false-positive chance ≈ 2^−margin **provided the registry is complete**.
- Tier A ≥ 64 (explained); Tier B 32 ≤ m < 64 **and** one independent corroboration (probable); Tier C 16 ≤ m < 32 (lead, "never as an explanation"); noise < 16 (logged only).
- Capacity first: a target with < 80 bits cannot reach A; < ~20 bits is accounting-only.
- Phase 1 label rules: capacity 18.4 bits; a rule from a cumulative pool of N rules that reproduces all 21 labels has margin `18.4 − log2 N` (**N counts every rule evaluated so far across all families**, Step 4); budget N ≤ 256; continuous feature = 2 rules; k-class feature = 2^(k−1) − 1 rules; two-feature Boolean search over F features = 10·F(F−1)/2 rules (admissible only for F ≤ 7).
- Canonical-choice explanations are "rank 1 of N under ordering O" with `search_bits = log2(orderings considered)` (§2 rule 6).

## `phase1_families.yaml`, `prior_art.yaml`, `budget.yaml`

Field lists are in the header comment of each file. `prior_art.yaml` entries carry `status ∈ {claimed-negative-unverified, claimed-positive-unverified, primary-source, reproduced, refuted}` and `reverify: true|false` (the re-verification sample required by rule 2). `budget.yaml` ledgers are per target: `capacity_bits`, `best_reachable_tier`, `spent` entries (each naming the hypothesis rows it sums), and `remaining_margin_floor` where the proposal defines one.
