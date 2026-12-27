# phases/p5 — GOST sub-phase: the CryptoPro-C / XchB field prime

Independent reproduction of the pilot claim (PROPOSAL Phase 5, "Pilot result to
reproduce first"): the 256-bit field prime of `id-GostR3410-2001-CryptoPro-C-ParamSet`
(= `…-XchB-ParamSet`) is the output of GOST R 34.10-94 **Procedure A′** (32-bit LCG
`y ← 97781173·y + c mod 2³²`) with `t = 256, x0 = 3, c = 0x123`.

**Result: reproduced.** Forward run is bit-exact; backward recovery from the
factorization of `p − 1` is unique and returns `(3, 0x123)`; the same recovery
returns the published `(x0, c)` of all eight RFC 4357 GOST R 34.10-94 sets
(positive control). Full notes: `research/gost.md`. Registry rows to merge:
`registry_rows.yaml` (not applied to `registry/` by this agent).

## Files

| file | purpose |
| --- | --- |
| `parse_sources.py` | parses RFC 4357 §11.4 and RFC 7836 App. A by script; cross-checks every field prime against std-curves and gost-engine |
| `gost_ec_params.json` | the parsed 2001/2012 parameter sets with provenance (URLs, SHA-256) and cross-check columns |
| `chain_recover.py` | chain finding (PARI `factorint`, time-capped) and the algebraic seed recovery; early-abort forward mirror of `gens.core.gost.procedure_A` |
| `gost_prime.py` | **standalone reproduction script** (< 100 lines, prints every value; exit 0 on success) |
| `controls.py` | A: published RFC 4357 seeds; B: 100 planted seeds; C: 1000 random primes |
| `survey.py` | rule-5 cross-target run over every other GOST field prime, both word sizes |
| `selection_sweep.py` | the §2 rule-6 "rank r of N" sweeps over x0 (c = 0x123) and over c (x0 = 3) |
| `test_p5.py` | pytest (fast tests stdlib-only; `-m slow` needs cypari) |
| `results/*.json` | outputs of the above (committed so every number is regenerable and inspectable) |
| `registry_rows.yaml` | rows for `registry/hypotheses.yaml` (lead merges) |

## Commands (inside the repo venv: `. .venv/bin/activate && . .venv/ca_env.sh`)

```
python phases/p5/gost_prime.py                       # ~30 s: forward + factor p-1 + backward recovery
python phases/p5/controls.py A                       # ~6 min: 8/8 RFC 4357 seeds recovered
python phases/p5/controls.py B 100                   # planted seeds, full blind pipeline
python phases/p5/controls.py C 1000                  # random 256-bit primes, 8 s factor cap each
python phases/p5/survey.py 300 180                   # every other GOST prime, w = 32 and 16
python phases/p5/selection_sweep.py x0 ; python phases/p5/selection_sweep.py c      # ~12 min each
python -m pytest phases/p5/test_p5.py -q             # add -m "not slow" to skip the factoring tests
```

Sources were fetched to `SCRATCH/dl_gost_{1..6}/` (RFC 4357, RFC 7836,
std-curves gost/curves.json, RFC 7091, RFC 5832, gost-engine gost_params.c);
hashes are in `gost_ec_params.json` and `research/gost.md`.
