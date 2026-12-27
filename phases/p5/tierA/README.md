# phases/p5/tierA — can the CryptoPro-C result be lifted to Tier A? (builder key `gost3`)

The CryptoPro-C field prime is bit-exactly GOST R 34.10-94 Procedure A′ with `x0 = 3, c = 0x123`
(`phases/p5/`, registry row `p5-gost-cryptopro-c-prime-procedure-a-repro`, **Tier B**: one target,
rule 5). Tier A needs a *second, independent* GOST-2001/2012 constant carrying the same or a related
generator signature. This directory pre-registers and runs every hypothesis tried for that.

**Result: no second constant found.** Every pre-registered hypothesis is a controlled negative; the
CryptoPro-C result stays Tier B. The main new fact is positive on provenance: the two 96-byte TC26
twisted-Edwards seeds — missing from the repository until now — were obtained from their primary
source, parsed by script, and the `d = Streebog-512(seed) mod p` relation is verified bit-exactly.
They are now controlled negatives of capacity 768 bits each. Notes: `research/gost3.md`.

| hypothesis (preregistration.yaml) | targets | bits | search_bits | match | margin | tier | controls (planted / null) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| H1a seed → d (regression) | 2 seeds | 768 ×2 | 0 | all | n/a | **reproduced** | deterministic |
| H1b/H2c S: 28 classes, seeds < 2¹⁶, positions < 2¹⁶ | seeds + 2012-512 Test p, b, x | 768/768/511/509/510 | 48.6 | 0 | −48.6 | noise (negative) | 100/100, 0/1000 |
| H1b D: 25 documented streams to 2²⁴ | same 5 | | 40.4 | 0 | −40.4 | negative | 100/100, 0/1000 |
| H1b F: any-state window consistency, 20 C classes | same 5 | | 62.7 (48-bit rows) / 46.7 (32-bit) | 0 | −62.7 / −46.7 | negative | 2000/2000, 0/1000 |
| H1b F: drand48 byte lattice | same 5 | | 57.4 | 0 | −57.4 | negative | 100/100, 0/1000 |
| H1b/H2c F: GOST LCG any state, any increment | same 5 | | 43.4 | 0 | −43.4 | negative | 100/100, 0/1000 |
| **H2b** CryptoPro-C stream continuation (fwd 2²⁴, bwd 2²⁴, 16-bit cycle) | all 27 GOST targets | 63–768 | 36.8 | 0 | −36.8 | negative | 100/100, 0/1000 |
| H2a chain test on the 9 curve orders (tag implausible) | q × {16, 32} | 255–512 | 4.2 | 0 | −4.2 | negative (14) / undecided (4: 510/511-bit q, factoring cap) | 5/5 + 0/50 smoke; full: `phases/p5/results/controls_{A,B,C}` |
| H3 params cross-check | 11 sets | | 0 | | | provenance | ≥ 2 sources per value |

## Files

| file | purpose |
| --- | --- |
| `preregistration.yaml` | hypotheses, targets, search costs, controls, decision rule — frozen before the first run (SHA-256 `529e7eb42bae729df6281772d8d068ddd0625b1b05bc54ac59193b824edf154a`, in `research/gost3.md` §0 and `results.json`) |
| `parse_seeds.py` → `seeds.json` | parses the seeds, `H512(seed)` and δ from the Alekseev–Nikolaev–Smyshlyaev 2018 PDF (Appendix C) and `p, d` from RFC 7836 App. A.2, by script (`python3 -I`) |
| `build_params.py` → `params.json` | the 11 parameter sets from three sources (RFC parse, gost-engine, std-curves) with a per-value cross-check column; adds the 2012-512 Test set's a, b, q, x, y that `phases/p5/gost_ec_params.json` lacked |
| `run.py` | driver: `verify-seeds`, `build`, `run-S/D/F/py/cont/chain`, `score` (re-uses `../siblings/sweep.py` + `sweep_core.c` unchanged) |
| `targets_{SD,D,F,C}.txt`, `results/manifest.json` | the target tables with their planted and null controls |
| `results/` | raw stage outputs (`stage{S,D,F,C}.jsonl`, `py_stage.json`, `chain.json`, `verify_seeds.json`). `stageS.jsonl` was de-duplicated after the run: the 16-bit GOST class walks its whole 2¹⁶ cycle from every seed, so each planted 16-bit window was reported 65 536 times at other (seed, position) pairs of the same stream; the 262 213 redundant planted lines were dropped (only the line matching the manifest's planted seed/position is kept per planted target; real-target and null lines were never dropped — there were none). Same clean-up as gost2. |
| `results.json` | scored results: per stage search_bits, real-target hits, controls, per-target verdict |
| `registry_rows.yaml` | rows for `registry/hypotheses.yaml` (lead merges) |
| `test_tierA.py` | runnable checks (seed → d with gostcrypto, params cross-check, backward-state identity, results/controls consistency) |

## Commands (inside the repo venv: `. .venv/bin/activate && . .venv/ca_env.sh`; `pip install gostcrypto==1.2.5`)

```
python3 -I phases/p5/tierA/parse_seeds.py <mvk260.pdf> <rfc7836.txt> > phases/p5/tierA/seeds.json
python3 -I phases/p5/tierA/build_params.py phases/p5/gost_ec_params.json <gost_params.c> <gost_curves.json> > phases/p5/tierA/params.json
gcc -O2 -o $SWEEP_BIN phases/p5/siblings/sweep_core.c && python phases/p5/siblings/test_sweep.py $SWEEP_BIN   # 256 checks
cd phases/p5/tierA
python run.py verify-seeds                 # H1a
python run.py build                        # ~1 min
python run.py run-S 0 30 results/stageS.jsonl      # 728 s
python run.py run-D results/stageD.jsonl           # 3 s
python run.py run-cont results/stageC.jsonl        # < 1 s
python run.py run-F results/stageF.jsonl           # 705 s
python run.py run-chain results/chain.json         # ~15 min (incl. smoke controls)
python run.py run-py results/py_stage.json         # ~10 min (lattice controls dominate)
python run.py score                                # -> results.json
python test_tierA.py                               # exits 0
```

## Reading the negatives

- The seeds are 24 32-bit words each; the any-state/any-increment GOST test (`gost_anyc`) would have
  found them as a run of the 34.10-94 LCG from *any* state with *any* increment at any word offset —
  it did not. Nor are they windows of the specific CryptoPro-C stream (stage C), nor of any catalogued
  small-seed/default/any-state stream (S/D/F). What they look like is what the paper says: random seeds.
- The 2012-512 Test curve's p, b, x behave the same way (and p − 1 was already fully factored with no
  Procedure-A chain, `phases/p5/results/survey.json`).
- No curve order has a Procedure A/A′ chain (14 decided negatives; the two 510/511-bit q's are
  ECM-limited and undecided — an order is not a generator output anyway; the test is tagged implausible).
- Stage search costs are reported per row; the shared chain-test breadth becomes 14 + 18 = 32 pairs (5.0 bits)
  for `p5-gost-cryptopro-c-prime-procedure-a-repro` (was 4), margin 187 — tier unchanged.
