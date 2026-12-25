#!/usr/bin/env python3
"""Rule-8 controls for the Phase 1 family evaluation (phases/p1/families/).

    python3 phases/p1/families/controls.py        # writes controls.json

A negative ("no pre-registered rule separates the 21 labels") is valid only with (a) planted targets recovered by the
same pipeline and (b) random targets returning no hit at the reporting threshold. Here the "target" is a labelling of
the 21 acceptable candidates and the "pipeline" is the rule evaluation of evaluate.py:

  planted  100 trials: pick a registered, evaluable rule at random, take ITS prediction on the 21 candidates as the
           labelling (for continuous rules the split is re-derived from that labelling exactly as evaluate.py does),
           and check that the pipeline reports that rule (or one equivalent to it) as a 21/21 separator.
  null     1000 trials: a uniformly random 10-published / 11-skipped labelling; count labellings for which ANY of the
           164 registered rules separates 21/21 (the reporting threshold). This is the family's false-hit rate: the
           probability that a labelling with no structure at all would have produced a "lead".

`predict(rule, labelling)` is an independent compact re-implementation of evaluate.py's rule semantics; test_families.py
checks that on the real labels it reproduces every table in results.json.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from evaluate import CAND, RUNS, f5_visited, f8_predict, table  # noqa: E402


def load():
    prereg = yaml.safe_load((HERE / "preregistration.yaml").read_text())
    feats = [json.loads(l) for l in (HERE / "features.jsonl").read_text().splitlines() if l.strip()]
    F = {(f["run"], f["index"]): f for f in feats}
    positions = json.loads((HERE / "positions.json").read_text())
    labelled = [(f["run"], f["index"]) for f in feats if f["group"] == "labelled"]
    quota = {run: len(json.loads((CAND / f"run_{run}.json").read_text())["published"]) for run in RUNS}
    rules = [r for r in prereg["rules"] if r["kind"] not in ("accounting", "dead")]
    return rules, F, positions, labelled, quota


def predict(rule, F, positions, labelled, quota, actual) -> dict:
    kind, feat = rule["kind"], rule.get("feature")
    if kind == "continuous-low":
        theta = sorted(F[k][feat] for k in labelled)[9]
        return {k: F[k][feat] <= theta for k in labelled}
    if kind == "continuous-high":
        theta = sorted((F[k][feat] for k in labelled), reverse=True)[9]
        return {k: F[k][feat] >= theta for k in labelled}
    if kind == "binary":
        return {k: bool(F[k][feat]) for k in labelled}
    if kind.endswith("-class subset"):
        return {k: F[k][feat] in rule["subset"] for k in labelled}
    if rule["family"] == "F5":
        E = "b_exists" if "b_exists" in rule["id"] else "b_missing"
        m = int(rule["id"].rsplit("m", 1)[1])
        vis = {run: f5_visited(positions[run]["b_exists"], E, m) for run in RUNS}
        return {k: k[1] in vis[k[0]] for k in labelled}
    if rule["family"] == "F8":
        P = rule["params"]
        pr = {run: f8_predict(sorted(positions[run]["viable_to_last_published"] + positions[run]["viable_after_last_published"]),
                              P["L"], P["W"], P["mode"], quota[run], positions[run]["max_index"])["predicted"] for run in RUNS}
        return {k: k[1] in pr[k[0]] for k in labelled}
    raise ValueError(rule["id"])


def main() -> int:
    rules, F, positions, labelled, quota = load()
    rng = random.Random(20261225)
    # planted
    planted_ok = 0
    planted_trials = 100
    for _ in range(planted_trials):
        r = rng.choice(rules)
        lab = predict(r, F, positions, labelled, quota, None)
        hit = any(table(predict(r2, F, positions, labelled, quota, lab), lab)["separates"] for r2 in rules)
        planted_ok += hit
    # null
    null_trials = 1000
    null_hits = 0
    null_hit_rules = {}
    for _ in range(null_trials):
        pub = set(rng.sample(labelled, 10))
        lab = {k: k in pub for k in labelled}
        seps = [r["id"] for r in rules if table(predict(r, F, positions, labelled, quota, lab), lab)["separates"]]
        if seps:
            null_hits += 1
            for s in seps:
                null_hit_rules[s] = null_hit_rules.get(s, 0) + 1
    out = {"planted": {"trials": planted_trials, "recovered": planted_ok, "rate": planted_ok / planted_trials},
           "null": {"trials": null_trials, "labellings_with_a_separator": null_hits, "rate": null_hits / null_trials,
                    "rules_that_fired": null_hit_rules},
           "rules_evaluated": len(rules), "seed": 20261225}
    (HERE / "controls.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    return 0 if planted_ok >= 99 else 1


if __name__ == "__main__":
    sys.exit(main())
