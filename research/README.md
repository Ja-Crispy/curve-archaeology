# research/ — working notes that live in the repository

**Why this directory exists.** The sandbox pilot that produced `PROPOSAL.md` Appendix A kept its code, data and
notes in ephemeral scratch space, and all of it was lost. The conclusions survived only because they were copied
into the proposal. From now on **every note goes in the repo, never in scratch**: each agent writes
`research/<key>.md` as it works (findings, decisions, what was verified and how, what could not be verified), and
the lead commits it at the end of each wave. Scratch space is for temporary files only; anything worth keeping is
written here before the task ends.

## What lives here

| File | Owner (agent key) | Contents |
| --- | --- | --- |
| `README.md` | registry | this page |
| `registry.md` | registry | notes on the hypothesis registry, budget ledger, prior-art import, Gate 0 skeleton; open accounting questions |
| `<key>.md` | each builder | one file per agent key (`gens`, `seeds`, `x962`, `curves`, `solvers`, `data`, …) |

Notes are factual and dated. Decisions are stated with their reason. Numbers carry the command that produced them.

## Evidence tags (use in every note)

| Tag | Meaning |
| --- | --- |
| `[FP]` | fetched_primary — read from a primary source fetched here (URL, SHA-256 and fetch date recorded) |
| `[FS]` | fetched_secondary — from a second, independent source (OpenSSL explicit params, std-curves, PARI, a library test vector) |
| `[C]` | computed here — produced in this repository by a named command, reproducible |
| `[MU]` | memory_unverified — recalled, not yet checked against a source; **may not be used as a constant, test vector or claim** (CLAUDE.md rule 1) until it is replaced by `[FP]`/`[FS]`/`[C]` |

Everything in `PROPOSAL.md` Appendix A is, from the repository's point of view, a *claim to re-derive*: cite it as
`[PROPOSAL App. A]`, not as `[C]`, until the number has been regenerated here.

## Rules that apply to notes

1. Nothing is tested off the books: a note that mentions a check also points at its row in `registry/hypotheses.yaml` (rule 2).
2. No constants from memory: a note may quote a value only with its tag and source (rule 1). Never retype a multi-hundred-bit value; refer to `data/params/*.json`.
3. Report margin and tier with every claim (rule 3); a negative without passing controls is "not tested" (rule 8).
4. Weakness or trapdoor: stop, private note to the user, wait (rule 13). Such a note is **not** written here or anywhere in the repo if it would contain a recoverable secret (Phase 4-DualEC gate).
5. No public disclosure; notes go only to the private remote (rule 7).
6. Say plainly what was not finished or could not be verified.
