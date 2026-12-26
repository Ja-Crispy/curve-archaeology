#!/usr/bin/env python3
"""Phase 1 Step 4: evaluate every pre-registered rule exactly once on the frozen census.

    python3 phases/p1/families/evaluate.py          # reads preregistration.yaml, features.jsonl, positions.json,
                                                    # data/candidates/run_*.json (labels); writes results.json

This is the ONLY place labels (census `published`) are joined to features. For every rule it reports the full
2×2 table (predicted published/skipped × actual), accuracy in both orientations, the per-run breakdown, the
rule's values on the four length-rule discriminators (prime239 1562/2491/2682 skipped, 2320 published), its
predictions on the unlabelled controls, and — where the rule is expressible on binary curves — whether it
accepts all four published binary candidates (zero skips there). A 21/21 separator's margin is
18.4 − log2(N_total) with N_total = every rule charged in the pre-registration (pilot included).
The baseline (independent keep-probability q with quota stopping) and the likelihood ratios are in `baseline`.
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
CAND = ROOT / "data" / "candidates"
RUNS = ["prime239", "prime192", "P-521", "P-256", "P-384", "P-224"]
CAPACITY = 18.4
DISCRIMINATORS = [("prime239", 1562), ("prime239", 2491), ("prime239", 2682), ("prime239", 2320)]
BINARY_PUBLISHED = {"B-233": 155, "B-283": 32, "B-409": 60, "B-571": 73}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_head() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


# ----------------------------------------------------------------------------- set-valued models
def f5_visited(b_exists: str, event: str, m: int) -> set[int]:
    """Indices the program examines if, after every candidate with `event`, it swallows m more 20-byte blocks."""
    n = len(b_exists)
    visited, i = set(), 1
    while i <= n:
        visited.add(i)
        has_b = b_exists[i - 1] == "1"
        hit = has_b if event == "b_exists" else (not has_b)
        i += 1 + (m if hit else 0)
    return visited


def f8_predict(acceptable: list[int], L: int, W: int, mode: str, k: int, max_index: int) -> dict:
    """Chunked parallel search: block j=(i-1)//L → worker j mod W; worker-local time τ=(j//W)·L+((i-1)%L)+1.
    worker-first-hit: each worker reports its smallest-τ acceptable candidate; the run publishes the k smallest-τ of those.
    first-k-by-offset: the run publishes the k smallest-τ acceptable candidates overall.
    Truncated if any candidate with τ ≤ τ_k lies beyond the census range, or fewer than k hits exist."""
    def tau(i):
        j = (i - 1) // L
        return (j // W) * L + ((i - 1) % L) + 1, j % W
    rows = sorted(((tau(i)[0], i, tau(i)[1]) for i in acceptable))
    if mode == "worker-first-hit":
        first = {}
        for t, i, w in rows:
            if w not in first:
                first[w] = (t, i)
        rows = sorted((t, i, w) for w, (t, i) in first.items())
    pred = rows[:k]
    truncated = len(pred) < k
    tie = False
    if pred:
        tk = pred[-1][0]
        tie = len(pred) < len(rows) and rows[len(pred)][0] == tk
        q, r = divmod(tk - 1, L)
        need = (q * W + (W - 1)) * L + r + 1        # largest index any worker reaches by local time τ_k
        truncated = truncated or need > max_index
    else:
        need = None
    return {"predicted": sorted(i for _, i, _ in pred), "tau_k": pred[-1][0] if pred else None,
            "index_needed": need, "truncated": truncated, "tie_at_tau_k": tie}


# ----------------------------------------------------------------------------- tables
def table(pred: dict, actual: dict) -> dict:
    keys = list(actual)
    TP = sum(1 for k in keys if pred[k] and actual[k])
    FP = sum(1 for k in keys if pred[k] and not actual[k])
    FN = sum(1 for k in keys if not pred[k] and actual[k])
    TN = sum(1 for k in keys if not pred[k] and not actual[k])
    n = len(keys)
    acc = TP + TN
    return {"n": n, "TP_pred_pub_actual_pub": TP, "FP_pred_pub_actual_skip": FP, "FN_pred_skip_actual_pub": FN,
            "TN_pred_skip_actual_skip": TN, "correct": acc, "correct_complement": n - acc,
            "best_orientation_correct": max(acc, n - acc), "separates": acc in (0, n)}


def main() -> int:
    prereg_path = HERE / "preregistration.yaml"
    prereg = yaml.safe_load(prereg_path.read_text())
    feats = [json.loads(l) for l in (HERE / "features.jsonl").read_text().splitlines() if l.strip()]
    F = {(f["run"], f["index"]): f for f in feats}
    positions = json.loads((HERE / "positions.json").read_text())
    bin_feats = [json.loads(l) for l in (HERE / "features_binary.jsonl").read_text().splitlines() if l.strip()]

    # ---- the one label join
    published = {}
    quota = {}
    for run in RUNS:
        S = json.loads((CAND / f"run_{run}.json").read_text())
        published[run] = {int(i): name for i, name in S["published"].items()}
        quota[run] = len(S["published"])
    labelled = [(f["run"], f["index"]) for f in feats if f["group"] == "labelled"]
    actual = {k: (k[1] in published[k[0]]) for k in labelled}
    assert len(labelled) == 21 and sum(actual.values()) == 10, (len(labelled), sum(actual.values()))
    controls = [(f["run"], f["index"]) for f in feats if f["group"] != "labelled"]
    assert all(not (k[1] in published[k[0]]) for k in controls)

    N_total = prereg["accounting"]["total_charged"]
    margin_sep = CAPACITY - math.log2(N_total)

    results = []
    per_family = defaultdict(lambda: {"rules_charged": 0, "rules_evaluated": 0, "best_correct": 0, "best_rule": None,
                                      "separators": [], "truncated_rules": 0})
    exploratory = []

    for rule in prereg["rules"]:
        fam = rule["family"]
        per_family[fam]["rules_charged"] += rule["rules_charged"]
        kind = rule["kind"]
        out = {"id": rule["id"], "family": fam, "kind": kind, "feature": rule.get("feature"), "rules_charged": rule["rules_charged"],
               "status_registered": rule["status"]}
        if kind in ("accounting", "dead"):
            out["evaluated"] = False
            if kind == "dead":
                vals = Counter(F[k][rule["feature"]] for k in labelled + controls)
                out["dead_check"] = {"values_over_all_candidates": dict(vals), "D_mod_8": dict(Counter(F[k]["D_mod_8"] for k in labelled + controls))}
            results.append(out)
            continue
        out["evaluated"] = True
        per_family[fam]["rules_evaluated"] += 1
        pred, pred_ctrl, extra = {}, {}, {}
        feat = rule.get("feature")
        if kind in ("continuous-low", "continuous-high"):
            vals = sorted(F[k][feat] for k in labelled)
            if kind == "continuous-low":
                theta = vals[9]
                pred = {k: F[k][feat] <= theta for k in labelled}
                pred_ctrl = {k: F[k][feat] <= theta for k in controls}
            else:
                theta = sorted(vals, reverse=True)[9]
                pred = {k: F[k][feat] >= theta for k in labelled}
                pred_ctrl = {k: F[k][feat] >= theta for k in controls}
            extra = {"theta": theta, "values_published": sorted(F[k][feat] for k in labelled if actual[k]),
                     "values_skipped": sorted(F[k][feat] for k in labelled if not actual[k])}
        elif kind == "binary":
            pred = {k: bool(F[k][feat]) for k in labelled}
            pred_ctrl = {k: bool(F[k][feat]) for k in controls}
            extra = {"values_published": dict(Counter(str(F[k][feat]) for k in labelled if actual[k])),
                     "values_skipped": dict(Counter(str(F[k][feat]) for k in labelled if not actual[k]))}
        elif kind.endswith("-class subset"):
            S = rule["subset"]
            pred = {k: F[k][feat] in S for k in labelled}
            pred_ctrl = {k: F[k][feat] in S for k in controls}
            extra = {"subset": S, "values_published": dict(Counter(str(F[k][feat]) for k in labelled if actual[k])),
                     "values_skipped": dict(Counter(str(F[k][feat]) for k in labelled if not actual[k]))}
        elif kind == "set-valued" and fam == "F5":
            E = "b_exists" if "b_exists" in rule["id"] else "b_missing"
            m = int(rule["id"].rsplit("m", 1)[1])
            vis = {run: f5_visited(positions[run]["b_exists"], E, m) for run in RUNS}
            pred = {k: k[1] in vis[k[0]] for k in labelled}
            pred_ctrl = {k: k[1] in vis[k[0]] for k in controls}
            extra = {"event": E, "m": m, "visited_count": {run: len(vis[run]) for run in RUNS}}
        elif kind == "set-valued" and fam == "F8":
            P = rule["params"]
            per_run = {}
            for run in RUNS:
                acc = sorted(positions[run]["viable_to_last_published"] + positions[run]["viable_after_last_published"])
                per_run[run] = f8_predict(acc, P["L"], P["W"], P["mode"], quota[run], positions[run]["max_index"])
            pred = {k: k[1] in per_run[k[0]]["predicted"] for k in labelled}
            pred_ctrl = {k: k[1] in per_run[k[0]]["predicted"] for k in controls}
            extra = {"params": P, "f8_per_run": per_run, "truncated_runs": [r for r in RUNS if per_run[r]["truncated"]],
                     "predicts_unlabelled_after_last_published": sorted(f"{k[0]}:{k[1]}" for k in controls if pred_ctrl[k])}
            if extra["truncated_runs"]:
                per_family[fam]["truncated_rules"] += 1
            # Extending the census can only add candidates with smaller τ, i.e. push labelled candidates OUT of the
            # predicted set: a published candidate the model does not predict (FN) stays unpredicted, and a wrong
            # prediction (FP) in a run whose window is complete is final. Either falsifies the rule regardless of truncation.
            fn = sum(1 for k in labelled if actual[k] and not pred[k])
            fp_complete = sum(1 for k in labelled if pred[k] and not actual[k] and not per_run[k[0]]["truncated"])
            extra["falsified_regardless_of_truncation"] = fn > 0 or fp_complete > 0
            extra["falsified_by"] = {"FN_published_not_predicted": fn, "FP_in_complete_runs": fp_complete}
            if not extra["falsified_regardless_of_truncation"]:
                per_family[fam].setdefault("not_falsified_need_more_census", []).append(rule["id"])
        else:
            raise ValueError(rule["id"])
        T = table(pred, actual)
        out["table"] = T
        out.update(extra)
        out["per_run"] = {run: {"correct": sum(1 for k in labelled if k[0] == run and pred[k] == actual[k]),
                                "n": sum(1 for k in labelled if k[0] == run)} for run in RUNS if any(k[0] == run for k in labelled)}
        out["discriminators"] = {f"{r}:{i}": {"predicted_published": pred[(r, i)], "actual_published": actual[(r, i)]} for r, i in DISCRIMINATORS}
        out["controls_predicted_published"] = {g: sum(1 for k in controls if F[k]["group"] == g and pred_ctrl[k]) for g in
                                               ("viable-after-last-published", "length-excluded", "length-excluded-after-last-published")}
        out["controls_n"] = dict(Counter(F[k]["group"] for k in controls))
        # coincidence with the length-rule formulations (trace sign / n ≤ p) on the 21
        ts = {k: F[k]["trace_sign"] > 0 for k in labelled}
        out["coincides_with_trace_sign_on_21"] = all(pred[k] == ts[k] for k in labelled) or all(pred[k] != ts[k] for k in labelled)
        # binary-run constraint
        if rule.get("expressible_on_binary") and bin_feats and fam != "F8":
            bp = {}
            for bf in bin_feats:
                if feat not in bf:
                    bp[bf["run"]] = None
                    continue
                v = bf[feat]
                if kind == "continuous-low":
                    bp[bf["run"]] = bool(v <= extra["theta"])
                elif kind == "continuous-high":
                    bp[bf["run"]] = bool(v >= extra["theta"])
                elif kind == "binary":
                    bp[bf["run"]] = bool(v)
                else:
                    bp[bf["run"]] = v in rule["subset"]
            out["binary_constraint"] = {"predicted_published_as_stated": bp,
                                        "accepts_all_four_as_stated": all(v is True for v in bp.values()),
                                        "accepts_all_four_complement": all(v is False for v in bp.values()),
                                        "values": {bf["run"]: bf.get(feat) for bf in bin_feats}}
        elif fam == "F8":
            P = rule["params"]
            bres = {}
            ext = HERE.parent / "binary" / "results_extended.jsonl"
            if ext.exists():
                acc_b, maxi = defaultdict(list), {}
                for l in ext.read_text().splitlines():
                    if not l.strip():
                        continue
                    r = json.loads(l)
                    maxi[r["run"]] = max(maxi.get(r["run"], 0), r["index"])
                    if r.get("acceptable"):
                        acc_b[r["run"]].append(r["index"])
                for run, pub in BINARY_PUBLISHED.items():
                    pr = f8_predict(sorted(acc_b[run]), P["L"], P["W"], P["mode"], 1, maxi.get(run, 0))
                    bres[run] = {"predicted": pr["predicted"], "published": pub, "truncated": pr["truncated"],
                                 "accepts_published": pub in pr["predicted"]}
            out["binary_constraint"] = {"per_run": bres, "accepts_all_four_as_stated": bool(bres) and all(v["accepts_published"] for v in bres.values()),
                                        "note": "binary runs enumerated to index 1000 (results_extended.jsonl); acceptable = the published candidate only"}
        # separator?
        if T["separates"]:
            orient = "as stated" if T["correct"] == T["n"] else "complement"
            out["separator"] = {"orientation": orient, "margin_bits": round(margin_sep, 2),
                                "tier": "below Tier C threshold (16); reported as a lead for confirmation only (PROPOSAL Phase 1 'Tier C lead at best'), never an explanation",
                                "N_total_rules": N_total}
            per_family[fam]["separators"].append(rule["id"])
        if T["best_orientation_correct"] > per_family[fam]["best_correct"]:
            per_family[fam]["best_correct"] = T["best_orientation_correct"]
            per_family[fam]["best_rule"] = rule["id"]
        results.append(out)

    # ---- exploratory (formed AFTER seeing the labels; charged; never promoted) ----
    # E1: F6-log2-match-sort-high was the best pre-registered rule (19/21) but its raw value scales with the field
    # size, which is why it failed the binary check (B-233/283 small, B-409/571 large). A size-normalised variant,
    # log2(match-sort) / bitlen(field), is the obvious post-hoc fix: 2 rules (low/high), charged below.
    expl_charged = 0
    for direction in ("low", "high"):
        feat = "sea_log2_match_sort_per_bit"
        val = {k: F[k]["sea_log2_match_sort"] / F[k]["p_bits"] for k in labelled + controls}
        vals = sorted(val[k] for k in labelled)
        if direction == "low":
            theta = vals[9]
            pred = {k: val[k] <= theta for k in labelled}
        else:
            theta = sorted(vals, reverse=True)[9]
            pred = {k: val[k] >= theta for k in labelled}
        T = table(pred, actual)
        bp = {bf["run"]: (bf["sea_log2_match_sort"] / bf["m"] <= theta if direction == "low" else bf["sea_log2_match_sort"] / bf["m"] >= theta) for bf in bin_feats}
        expl_charged += 1
        exploratory.append({"id": f"X1-match-sort-per-bit-{direction}", "tags": ["exploratory"], "feature": feat, "rules_charged": 1,
                            "formed_after_labels": True, "theta": round(theta, 4), "table": T,
                            "values_published": [round(val[k], 4) for k in labelled if actual[k]],
                            "values_skipped": [round(val[k], 4) for k in labelled if not actual[k]],
                            "discriminators": {f"{r}:{i}": {"predicted_published": pred[(r, i)], "actual_published": actual[(r, i)]} for r, i in DISCRIMINATORS},
                            "binary_constraint": {"predicted_published_as_stated": bp, "accepts_all_four_as_stated": all(bp.values()),
                                                  "values": {bf["run"]: round(bf["sea_log2_match_sort"] / bf["m"], 4) for bf in bin_feats}},
                            "verdict": None})
        exploratory[-1]["verdict"] = ("separates — capped at Tier C, exploratory" if T["separates"] else
                                      f"does not separate ({T['best_orientation_correct']}/21 best orientation)")
    N_total_with_exploratory = N_total + expl_charged

    # ---- baseline: independent keep-probability q with quota stopping
    n_pub, n_skip = 10, 11
    q_hat = n_pub / (n_pub + n_skip)
    ll_hat = n_pub * math.log(q_hat) + n_skip * math.log(1 - q_hat)
    ll_half = (n_pub + n_skip) * math.log(0.5)
    skips_before_quota = {}
    for run in RUNS:
        acc = positions[run]["viable_to_last_published"]
        skips_before_quota[run] = {"quota": quota[run], "acceptable_to_last_published": len(acc), "skips": len(acc) - quota[run]}
    # two-sided binomial p-value of 10/21 under q = 1/2
    def binom_p(n, k):
        return math.comb(n, k) / 2 ** n
    pv = sum(binom_p(21, j) for j in range(22) if binom_p(21, j) <= binom_p(21, 10))
    baseline = {"model": "each acceptable candidate kept independently with probability q; a one-curve run stops at the first keep, a three-curve run at the third; likelihood q^10 (1−q)^11 regardless of stopping",
                "q_hat": round(q_hat, 4), "loglik_q_hat": round(ll_hat, 4), "loglik_q_half": round(ll_half, 4),
                "LR_q_hat_vs_half": round(math.exp(ll_hat - ll_half), 4),
                "binomial_two_sided_p_10_of_21_under_half": round(pv, 4),
                "skips_before_quota": skips_before_quota,
                "expected_skips_under_half": {"one-curve run": 1, "three-curve run": 3},
                "deterministic_separator_LR": {"vs_q_half": 2 ** 21, "vs_q_hat": round(math.exp(-ll_hat), 1),
                                               "note": "a rule that reproduces all 21 labels has likelihood 1 for the labels; a deterministic rule with any error has likelihood 0 — only separators have a finite LR. The LR is not evidence: the rule was chosen among N_total candidates (margin accounting)."},
                "binary_runs": {"published_is_first_acceptable": "4/4 (phases/p1/binary)", "probability_under_q_half": 2 ** -4,
                                "LR_no_filter_vs_q_half": 16},
                "statement": None}
    seps = [r for r in results if r.get("separator")]
    fam_summary = {k: dict(v) for k, v in per_family.items()}
    for k, v in fam_summary.items():
        v["upper_bound"] = f"best rule of the family reproduces {v['best_correct']}/21 labels (either orientation); a 21/21 rule would have margin {margin_sep:.2f} bits"
    if not seps:
        baseline["statement"] = (f"No pre-registered rule separates the 21 labels. The data are consistent with an independent keep-probability "
                                 f"q ≈ 1/2 (q̂ = {q_hat:.3f}; LR of q̂ against q = 1/2 is {math.exp(ll_hat - ll_half):.3f}; two-sided binomial p = {pv:.2f}).")
    else:
        baseline["statement"] = f"{len(seps)} separator(s) found: {[r['id'] for r in seps]} — each at margin {margin_sep:.2f} bits, below Tier C; see checks."

    summary = {"labelled": 21, "published": 10, "skipped": 11, "controls": dict(Counter(F[k]["group"] for k in controls)),
               "rules_in_preregistration": len(prereg["rules"]), "rules_evaluated": sum(1 for r in results if r["evaluated"]),
               "N_total_charged": N_total, "log2_N_total": round(math.log2(N_total), 3), "margin_of_a_separator": round(margin_sep, 2),
               "N_total_with_exploratory": N_total_with_exploratory,
               "margin_of_a_separator_with_exploratory": round(CAPACITY - math.log2(N_total_with_exploratory), 2),
               "F8_census_status": {"rules": 60, "fully_determined_by_census": sum(1 for r in results if r["family"] == "F8" and r["evaluated"] and not r["truncated_runs"]),
                                    "falsified_regardless_of_truncation": sum(1 for r in results if r["family"] == "F8" and r["evaluated"] and r["falsified_regardless_of_truncation"]),
                                    "not_falsified_need_more_census": per_family["F8"].get("not_falsified_need_more_census", []),
                                    "max_index_needed": {r["id"]: max(v["index_needed"] or 0 for v in r["f8_per_run"].values()) for r in results if r["family"] == "F8" and r["evaluated"] and not r["falsified_regardless_of_truncation"]}},
               "separators": [r["id"] for r in seps],
               "best_rules_overall": sorted(((r["table"]["best_orientation_correct"], r["id"]) for r in results if r["evaluated"]), reverse=True)[:12],
               "per_family": fam_summary}
    doc = {"meta": {"git_head": git_head(), "preregistration_sha256": sha256(prereg_path),
                    "features_sha256": sha256(HERE / "features.jsonl"), "positions_sha256": sha256(HERE / "positions.json"),
                    "features_binary_sha256": sha256(HERE / "features_binary.jsonl"),
                    "census_manifest_sha256": sha256(CAND / "MANIFEST.json"),
                    "label_source": "data/candidates/run_<run>.json `published`; labelled set = viable_to_last_published",
                    "capacity_bits": CAPACITY},
           "summary": summary, "baseline": baseline, "rules": results,
           "exploratory": {"note": "anything formed after seeing the labels; charged in search_bits; never promoted", "items": exploratory}}
    (HERE / "results.json").write_text(json.dumps(doc, indent=1, sort_keys=False))
    print(json.dumps(summary, indent=1))
    print(baseline["statement"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
