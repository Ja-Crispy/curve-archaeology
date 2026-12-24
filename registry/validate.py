#!/usr/bin/env python3
"""registry/validate.py — consistency checker for the hypothesis registry.

Loads registry/hypotheses.yaml, phase1_families.yaml, prior_art.yaml and budget.yaml; checks required
fields and enums; recomputes margin = match_bits − search_bits (or, for method: algebraic, margin =
target_capacity_bits − recovered_seed_bits − search_bits) and the tier against the PROPOSAL §2 thresholds
(A ≥ 64, B 32–64 + corroboration, C 16–32, noise < 16), applies the caps (exploratory → ≤ C; one-target → ≤ B;
capacity < 80 → no A); flags negatives whose controls do not meet rule 8 (≥ 100 planted trials at ≥ 99 %,
≥ 1000 null trials with 0 hits); re-sums the budget ledger; cross-checks capacities between files.

Usage:  python3 registry/validate.py [--quiet]
Exit code 0 = no errors (warnings may be printed); 1 = at least one error.
Only stdlib + pyyaml.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("ERROR: pyyaml is required (pip install pyyaml)")
    sys.exit(1)

HERE = Path(__file__).resolve().parent

# PROPOSAL §2 — these are asserted against the values stored in hypotheses.yaml
TIER_A, TIER_B, TIER_C = 64, 32, 16
CAP_A_MIN = 80
ACCOUNTING_ONLY_BELOW = 20
CTRL_PLANTED_MIN, CTRL_PLANTED_RATE, CTRL_NULL_MIN = 100, 0.99, 1000

REQUIRED_BEFORE = [
    "id", "kind", "phase", "target", "target_capacity_bits", "best_reachable_tier", "generator",
    "generator_verified", "slicing", "transforms", "parameter_ranges", "search_bits", "search_bits_basis",
    "era", "tags", "controls", "source", "provenance",
]
REQUIRED_AFTER = ["status", "match_bits", "margin", "tier", "result", "commit", "wall_time_s"]
KINDS = {"hypothesis", "regression", "provenance", "observation"}
PHASES = {0, 1, 2, 3, 5, 6, 7, "4-dualec"}
STATUSES = {
    "registered", "running", "negative", "not-tested", "positive", "noise",
    "claimed-negative-unverified", "claimed-positive-unverified", "reproduced", "refuted", "withdrawn",
}
NEGATIVE_STATUSES = {"negative", "not-tested", "claimed-negative-unverified"}
RUN_STATUSES = STATUSES - {"registered", "running"}
TIERS = {"A", "B", "C", "noise", "n/a"}
BEST_TIERS = {"A", "B", "C", "accounting-only", "n/a"}
TAGS = {"exploratory", "implausible", "one-target", "label-rule", "pilot"}
PROVENANCE = {"repo", "pilot", "third-party"}
PRIOR_STATUSES = {"claimed-negative-unverified", "claimed-positive-unverified", "primary-source", "method",
                  "reproduced", "refuted"}
FAMILY_STATUSES = {"pilot-negative", "open", "dead", "negative", "positive", "running"}

errors: list[str] = []
warnings: list[str] = []


def err(msg: str) -> None:
    errors.append(msg)


def warn(msg: str) -> None:
    warnings.append(msg)


def load(name: str):
    path = HERE / name
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def is_num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def tier_from_margin(m: float) -> str:
    if m >= TIER_A:
        return "A"
    if m >= TIER_B:
        return "B"
    if m >= TIER_C:
        return "C"
    return "noise"


TIER_RANK = {"noise": 0, "C": 1, "B": 2, "A": 3}


def cap_tier(t: str, cap: str) -> str:
    return t if TIER_RANK[t] <= TIER_RANK[cap] else cap


def controls_pass(c) -> tuple[bool, str]:
    """rule 8: (a) planted ≥ 100 trials at ≥ 99 %; (b) ≥ 1000 null trials, 0 hits."""
    if not isinstance(c, dict):
        return False, "controls missing"
    pt, pr, nt, nh = (c.get(k) for k in ("planted_trials", "planted_recovered", "null_trials", "null_hits"))
    if not all(is_num(v) for v in (pt, pr, nt, nh)):
        return False, "controls incomplete (null fields)"
    probs = []
    if pt < CTRL_PLANTED_MIN:
        probs.append(f"planted trials {pt} < {CTRL_PLANTED_MIN}")
    if pt and pr / pt < CTRL_PLANTED_RATE:
        probs.append(f"planted recovery {pr}/{pt} < {CTRL_PLANTED_RATE:.0%}")
    if nt < CTRL_NULL_MIN:
        probs.append(f"null trials {nt} < {CTRL_NULL_MIN}")
    if nh != 0:
        probs.append(f"null hits {nh} ≠ 0")
    return (not probs), "; ".join(probs) if probs else "ok"


# ───────────────────────────────────────────────────────────────────────────── hypotheses.yaml
def check_hypotheses(doc, families: dict) -> dict:
    th = doc.get("thresholds", {})
    for key, want in (("tier_a_min_margin", TIER_A), ("tier_b_min_margin", TIER_B), ("tier_c_min_margin", TIER_C),
                      ("tier_a_min_capacity_bits", CAP_A_MIN), ("accounting_only_below_bits", ACCOUNTING_ONLY_BELOW),
                      ("controls_min_planted_trials", CTRL_PLANTED_MIN), ("controls_min_planted_rate", CTRL_PLANTED_RATE),
                      ("controls_min_null_trials", CTRL_NULL_MIN)):
        if th.get(key) != want:
            err(f"hypotheses.yaml thresholds.{key} = {th.get(key)!r}, PROPOSAL §2 says {want}")

    rows = doc.get("hypotheses") or []
    seen: set[str] = set()
    by_id: dict[str, dict] = {}
    for i, h in enumerate(rows):
        hid = h.get("id", f"<row {i}>")
        tag = f"[{hid}]"
        for f in REQUIRED_BEFORE:
            if f not in h:
                err(f"{tag} missing pre-run field '{f}'")
        if hid in seen:
            err(f"{tag} duplicate id")
        seen.add(hid)
        by_id[hid] = h
        if h.get("kind") not in KINDS:
            err(f"{tag} kind {h.get('kind')!r} not in {sorted(KINDS)}")
        if h.get("phase") not in PHASES:
            err(f"{tag} phase {h.get('phase')!r} not in {sorted(map(str, PHASES))}")
        if h.get("provenance") not in PROVENANCE:
            err(f"{tag} provenance {h.get('provenance')!r} invalid")
        tags = h.get("tags") or []
        bad = set(tags) - TAGS
        if bad:
            err(f"{tag} unknown tags {sorted(bad)}")
        if h.get("best_reachable_tier") not in BEST_TIERS:
            err(f"{tag} best_reachable_tier {h.get('best_reachable_tier')!r} invalid")
        cap = h.get("target_capacity_bits")
        if not is_num(cap):
            err(f"{tag} target_capacity_bits must be a number (capacity first, §2 rule 1)")
            cap = None
        else:
            brt = h.get("best_reachable_tier")
            if cap < CAP_A_MIN and brt == "A":
                err(f"{tag} capacity {cap} < {CAP_A_MIN} bits cannot reach Tier A (§2 rule 1)")
            if cap < ACCOUNTING_ONLY_BELOW and brt not in ("accounting-only", "n/a"):
                err(f"{tag} capacity {cap} < {ACCOUNTING_ONLY_BELOW} bits is accounting-only (§2 rule 7)")
        sb = h.get("search_bits")
        if sb is not None and not is_num(sb):
            err(f"{tag} search_bits must be a number or null")
        if sb is None:
            warn(f"{tag} search_bits is null — row cannot be charged to the ledger or relied on")
        if h.get("generator_verified") is False and h.get("status") in NEGATIVE_STATUSES:
            warn(f"{tag} negative touched by an unverified generator (rule 4): void until gens/ ships two vectors")
        fam = h.get("family")
        if fam is not None:
            if fam not in families:
                err(f"{tag} family {fam!r} not in phase1_families.yaml")
            if not is_num(h.get("rules")):
                err(f"{tag} family rows need a numeric 'rules' count")

        # ── after-run fields
        status = h.get("status")
        if status not in STATUSES:
            err(f"{tag} status {status!r} invalid")
            continue
        if status in RUN_STATUSES:
            for f in REQUIRED_AFTER:
                if f not in h:
                    err(f"{tag} missing post-run field '{f}'")
            if h.get("provenance") == "repo" and not h.get("commit"):
                err(f"{tag} repo-run row needs a commit hash (rule 2)")
            if status == "withdrawn" and not h.get("withdrawn_reason"):
                err(f"{tag} withdrawn rows need withdrawn_reason")
            if h.get("provenance") in ("pilot", "third-party") and status not in (
                    "claimed-negative-unverified", "claimed-positive-unverified", "withdrawn"):
                err(f"{tag} pilot/third-party rows must be claimed-*-unverified until a repo row supersedes them")

        # ── negatives need controls (rule 8)
        if status in NEGATIVE_STATUSES and h.get("kind") == "hypothesis":
            if "label-rule" in tags:
                # rule 8 controls are for PRNG pipelines; a Phase 1 label rule answers to Step 4 instead
                if "contingency" not in str(h.get("result", "")).lower():
                    warn(f"{tag} label rule without a full contingency table in 'result' (Phase 1 Step 4)")
            else:
                ok, why = controls_pass(h.get("controls"))
                if not ok:
                    lvl = err if status == "negative" else warn
                    lvl(f"{tag} negative without passing controls ({why}) → rule 8: 'not tested'")

        # ── scoring
        tier = h.get("tier")
        if tier not in TIERS:
            err(f"{tag} tier {tier!r} invalid")
            continue
        mb, mg = h.get("match_bits"), h.get("margin")
        method = h.get("method", "enumeration")
        if method not in ("enumeration", "algebraic"):
            err(f"{tag} method {method!r} invalid")
        if method == "algebraic" and status in RUN_STATUSES:
            if not is_num(h.get("recovered_seed_bits")):
                err(f"{tag} algebraic rows need recovered_seed_bits (rule 3)")
            if h.get("forward_reproduction") != "bit-exact":
                err(f"{tag} algebraic rows need forward_reproduction: bit-exact (rule 3)")
        scored = is_num(mb) and is_num(sb)
        if not scored:
            if is_num(mg):
                err(f"{tag} margin given but match_bits/search_bits missing")
            if tier in ("A", "B") :
                err(f"{tag} tier {tier} claimed without match_bits")
            if tier == "C" and "exploratory" not in tags and not h.get("tier_basis"):
                err(f"{tag} Tier C without a score needs tier_basis")
            if status in RUN_STATUSES and h.get("kind") == "hypothesis" and status not in NEGATIVE_STATUSES:
                warn(f"{tag} unscored positive/lead row (match_bits null): tier={tier}")
            continue
        if method == "algebraic" and is_num(cap) and is_num(h.get("recovered_seed_bits")):
            computed = cap - h["recovered_seed_bits"] - sb
        else:
            computed = mb - sb
        if not is_num(mg) or abs(mg - computed) > 0.05:
            err(f"{tag} margin stored {mg!r} ≠ recomputed {computed:.2f} ({method})")
        t = tier_from_margin(computed)
        caps = []
        if "exploratory" in tags:
            t = cap_tier(t, "C"); caps.append("exploratory→≤C")
        if "one-target" in tags:
            t = cap_tier(t, "B"); caps.append("one-target→≤B")
        if is_num(cap) and cap < CAP_A_MIN:
            t = cap_tier(t, "B"); caps.append("capacity<80→≤B")
        if t == "B" and not h.get("corroboration"):
            t = "C"; caps.append("B-without-corroboration→C")
        if t != tier:
            err(f"{tag} tier stored {tier!r} ≠ recomputed {t!r} (margin {computed:.1f}; caps {caps})")
        elif caps:
            warn(f"{tag} tier {t} after caps {caps} (nominal {tier_from_margin(computed)}, margin {computed:.1f})")
        if "exploratory" in tags and tier in ("A", "B"):
            err(f"{tag} exploratory rows are capped at Tier C (§2 rule 5)")
    return by_id


# ───────────────────────────────────────────────────────────────────────────── phase1_families.yaml
def check_families(doc, by_id: dict) -> dict:
    fams = {f["id"]: f for f in doc.get("families") or []}
    total = 0
    for fid, f in fams.items():
        for k in ("name", "description", "rules", "status", "hypothesis_rows", "source"):
            if k not in f:
                err(f"[family {fid}] missing '{k}'")
        if f.get("status") not in FAMILY_STATUSES:
            err(f"[family {fid}] status {f.get('status')!r} invalid")
        if not is_num(f.get("rules")):
            err(f"[family {fid}] rules must be numeric")
        else:
            total += f["rules"]
        for r in f.get("hypothesis_rows") or []:
            if r not in by_id:
                err(f"[family {fid}] hypothesis row {r!r} not in hypotheses.yaml")
            elif by_id[r].get("family") != fid:
                err(f"[family {fid}] row {r} declares family {by_id[r].get('family')!r}")
    acc = doc.get("accounting", {})
    reserve = (doc.get("reserve") or {}).get("rules", 0)
    if acc.get("family_table_total") != total:
        err(f"phase1_families accounting.family_table_total {acc.get('family_table_total')} ≠ Σ rules {total}")
    if acc.get("budget_check") != total + reserve or total + reserve != 256:
        err(f"phase1_families: families {total} + reserve {reserve} ≠ 256 (PROPOSAL Phase 1 'N ≤ 256')")
    cap = (doc.get("capacity") or {})
    c21 = math.log2(math.comb(21, 10))
    if abs(cap.get("capacity_bits", 0) - c21) > 0.05:
        err(f"phase1 capacity_bits {cap.get('capacity_bits')} ≠ log2 C(21,10) = {c21:.2f}")
    pr = cap.get("per_run_capacity_bits", {})
    want = {"prime239": math.log2(math.comb(8, 3)), "prime192": math.log2(math.comb(5, 3)), "p256": 1.0, "p224": 2.0}
    for k, v in want.items():
        if abs(pr.get(k, 0) - v) > 0.05:
            err(f"phase1 per-run capacity {k} {pr.get(k)} ≠ {v:.2f}")
    if abs(pr.get("total", 0) - sum(want.values())) > 0.05:
        err("phase1 per-run capacity total ≠ sum")
    spent57 = sum(f["rules"] for f in fams.values() if f.get("status") == "pilot-negative" and is_num(f.get("rules")))
    if acc.get("spent_pilot_family_rules") != spent57:
        err(f"phase1 spent_pilot_family_rules {acc.get('spent_pilot_family_rules')} ≠ Σ pilot-negative family rules {spent57}")
    s64 = acc.get("spent_pilot_proposal_says", 0)
    if abs(acc.get("spent_bits_conservative", 0) - math.log2(s64)) > 0.05:
        err("phase1 spent_bits_conservative ≠ log2(spent_pilot_proposal_says)")
    if abs(acc.get("margin_if_a_separator_appeared_now", 0) - (c21 - math.log2(s64))) > 0.06:
        err("phase1 margin_if_a_separator_appeared_now ≠ 18.4 − log2(spent)")
    return fams


# ───────────────────────────────────────────────────────────────────────────── prior_art.yaml
def check_prior_art(doc) -> None:
    seen = set()
    for e in doc.get("entries") or []:
        eid = e.get("id", "<no id>")
        for k in ("id", "reference", "url", "date", "phases", "covers", "status", "reverify", "reverify_sample", "notes"):
            if k not in e:
                err(f"[prior_art {eid}] missing '{k}'")
        if eid in seen:
            err(f"[prior_art {eid}] duplicate id")
        seen.add(eid)
        if e.get("status") not in PRIOR_STATUSES:
            err(f"[prior_art {eid}] status {e.get('status')!r} invalid")
        if not isinstance(e.get("reverify"), bool):
            err(f"[prior_art {eid}] reverify must be true/false")
        if e.get("reverify") and not e.get("reverify_sample"):
            err(f"[prior_art {eid}] reverify: true needs a reverify_sample")
        if e.get("url") is None:
            warn(f"[prior_art {eid}] url null — locate in the Phase 0 prior-art sweep (rule 12)")
    if not (doc.get("blocked_sources") or {}).get("list"):
        err("prior_art.yaml: blocked_sources.list missing")


# ───────────────────────────────────────────────────────────────────────────── budget.yaml
def logsum(bits: list[float]) -> float:
    return math.log2(sum(2.0 ** b for b in bits)) if bits else 0.0


def check_budget(doc, by_id: dict) -> list[tuple[str, float, float, str]]:
    th = doc.get("tier_thresholds", {})
    if (th.get("A"), th.get("B"), th.get("C")) != (TIER_A, TIER_B, TIER_C):
        err(f"budget.yaml tier_thresholds {th} ≠ §2 (64/32/16)")
    ledger = []
    for tname, t in (doc.get("targets") or {}).items():
        tag = f"[budget {tname}]"
        for k in ("description", "capacity_bits", "best_reachable_tier", "spent", "notes"):
            if k not in t:
                err(f"{tag} missing '{k}'")
        cap = t.get("capacity_bits")
        if not is_num(cap):
            err(f"{tag} capacity_bits must be numeric"); continue
        brt = t.get("best_reachable_tier")
        if cap < CAP_A_MIN and brt == "A":
            err(f"{tag} capacity {cap} < 80 cannot reach A")
        if cap < ACCOUNTING_ONLY_BELOW and brt not in ("accounting-only", "n/a"):
            err(f"{tag} capacity {cap} < 20 is accounting-only")
        charged = []
        rules = 0
        for s in t.get("spent") or []:
            for r in s.get("rows") or []:
                if r not in by_id:
                    err(f"{tag} spent row {r!r} not in hypotheses.yaml"); continue
                h = by_id[r]
                tg = h.get("target")
                tgs = tg if isinstance(tg, list) else [tg]
                if tname not in tgs and h.get("family") is None:
                    warn(f"{tag} charged row {r} names target {tgs} (pipeline-sibling charge; check search_bits_basis)")
                hc = h.get("target_capacity_bits")
                if is_num(hc) and tname in tgs and abs(hc - cap) > 0.05:
                    err(f"{tag} capacity {cap} ≠ row {r} target_capacity_bits {hc}")
            if t.get("unit") == "rules":
                if is_num(s.get("rules")):
                    rules += s["rules"]
            elif s.get("search_bits") is not None:
                if not is_num(s.get("search_bits")):
                    err(f"{tag} spent search_bits must be numeric or null")
                else:
                    charged.append(s["search_bits"])
        if t.get("unit") == "rules":
            if t.get("cumulative_rules") != rules:
                err(f"{tag} cumulative_rules {t.get('cumulative_rules')} ≠ Σ {rules}")
            csb = math.log2(rules) if rules else 0.0
            if abs(t.get("cumulative_search_bits", -1) - csb) > 0.05:
                err(f"{tag} cumulative_search_bits ≠ log2({rules}) = {csb:.2f}")
            if abs(t.get("current_margin_if_separator", -99) - (cap - csb)) > 0.06:
                err(f"{tag} current_margin_if_separator ≠ capacity − log2(rules) = {cap - csb:.2f}")
            if t.get("remaining_rules") != t.get("budget_rules_max", 0) - rules:
                err(f"{tag} remaining_rules ≠ budget − spent")
            ledger.append((tname, cap, csb, f"{rules} rules; margin floor now {cap - csb:.1f}"))
        else:
            csb = logsum(charged)
            if abs(t.get("cumulative_search_bits", -1) - csb) > 0.05:
                err(f"{tag} cumulative_search_bits {t.get('cumulative_search_bits')} ≠ log2 Σ 2^sb = {csb:.2f}")
            ledger.append((tname, cap, csb, f"headroom for a full-match claim: {cap - csb:.1f} bits"))
    ref = doc.get("catalogue_sweep_reference", {})
    for k, hyp in (("with_64bit_state_lcgs", 76.6), ("without_64bit_state_lcgs", 61.8)):
        v = ref.get(k, {})
        if v.get("hypotheses_log2") != hyp or abs(v.get("margin_on_160_bit_target", 0) - (160 - hyp)) > 0.05:
            err(f"budget catalogue_sweep_reference.{k} ≠ §6 figures (2^{hyp}, margin {160 - hyp:.1f})")
    return ledger


def main() -> int:
    quiet = "--quiet" in sys.argv
    hyp = load("hypotheses.yaml")
    fam_doc = load("phase1_families.yaml")
    prior = load("prior_art.yaml")
    budget = load("budget.yaml")

    families = {f["id"]: f for f in fam_doc.get("families") or []}
    by_id = check_hypotheses(hyp, families)
    check_families(fam_doc, by_id)
    check_prior_art(prior)
    ledger = check_budget(budget, by_id)

    rows = hyp.get("hypotheses") or []
    print(f"registry: {len(rows)} hypothesis rows, {len(families)} Phase 1 families, "
          f"{len(prior.get('entries') or [])} prior-art entries, {len(ledger)} budget targets")
    by_status: dict[str, int] = {}
    for h in rows:
        by_status[h.get("status")] = by_status.get(h.get("status"), 0) + 1
    print("status counts:", ", ".join(f"{k}={v}" for k, v in sorted(by_status.items())))
    if not quiet:
        print("\nledger (target, capacity, cumulative search_bits):")
        for tname, cap, csb, note in ledger:
            print(f"  {tname:44s} {cap:8.2f} {csb:8.2f}   {note}")
    if warnings and not quiet:
        print(f"\n{len(warnings)} warning(s):")
        for w in warnings:
            print("  WARN", w)
    if errors:
        print(f"\n{len(errors)} error(s):")
        for e in errors:
            print("  ERROR", e)
        return 1
    print(f"\nOK — no errors ({len(warnings)} warnings)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
