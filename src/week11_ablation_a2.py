"""Week 11 — ablation A2 (eval spec v2.1 §6): predicate canonicalisation, configurations C0/C1/C2.

Measure 1: Gold25 relation agreement (A_OR_B), endpoint rule = Pair Detection, predicate equality per config with
consistent direction; paired bootstrap (1,000 resamples of the 25 reports, seed 42) of F1 differences.
Measure 2: compression and fusion precision from the frozen Week 4b evaluations (Wilson 95% CI).
Measure 3: cross-report aggregation of v6.1 relations over layer-3 conservative canonical entities.
Output: outputs/week11/a2/a2_results.json + per-system match ledgers.
"""
from __future__ import annotations
import csv, json, math, random
from collections import Counter, defaultdict
from pathlib import Path
import week5_evaluation_harness_v2_1 as H
from week5_evaluation_harness_v2 import lexical_norm, orientation_scores, prf

ROOT = Path(__file__).resolve().parents[1]; G = ROOT / "outputs/week5/gold25-v2_1"; OUT = ROOT / "outputs/week11/a2"
_orig = H.alt_candidate

def alt_c(alt, p, pmap, mode):
    if mode not in ("c0", "c1", "c2"): return _orig(alt, p, pmap, mode)
    direct, reverse = orientation_scores(alt, p)
    if mode == "c0":
        if lexical_norm(alt["predicate"]) != lexical_norm(p["predicate"]): return None
        chosen = direct
    else:
        g, q = H.pinfo(alt["predicate"], pmap), H.pinfo(p["predicate"], pmap)
        if g is None or q is None: return None
        a, b = (g.normalized, q.normalized) if mode == "c1" else (g.canonical, q.canonical)
        if lexical_norm(a) != lexical_norm(b): return None
        chosen = direct if g.direction == q.direction else reverse
    if chosen["s_ov"] < 1 or chosen["o_ov"] < 1: return None
    return {"orientation": chosen["orientation"], "subject_overlap": chosen["s_ov"], "object_overlap": chosen["o_ov"],
            "endpoint_overlap_total": chosen["s_ov"] + chosen["o_ov"], "endpoint_iou_sum": round(chosen["s_iou"] + chosen["o_iou"], 6),
            "predicate_match": mode.upper(), "predicate_strength": 1, "gold_predicate": alt["predicate"],
            "gold_alt_source": alt.get("alt_source", ""), "gold_subject": alt.get("subject_surface", ""), "gold_object": alt.get("object_surface", "")}
H.alt_candidate = alt_c

def f1(tp, np_, ng):
    p = tp / np_ if np_ else 0; r = tp / ng if ng else 0
    return 2 * p * r / (p + r) if p + r else 0.0

def wilson(k, n, z=1.959964):
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round((c - h) / d, 4), round((c + h) / d, 4)]

def measure1(system, pred_path):
    texts, rid2gid, _, gold = H.load_gold(G / "inputs/gold_entities.csv", G / "inputs/gold_relation_alternatives_A_OR_B.csv", G / "inputs/reports")
    pred, _, _ = H.load_pred_relations(pred_path, texts)
    pmap = H.load_predicate_map(G / "predicate_map/raw_to_canonical_v2_1_extended.csv")
    reps = sorted(texts); ng = Counter(u["report_id"] for u in gold); npr = Counter(p["report_id"] for p in pred)
    res, tp_by = {}, {}
    for mode in ("pair", "c0", "c1", "c2", "partial"):
        ms = H.relation_matches(gold, pred, pmap, mode)
        tp_by[mode] = Counter(m["report_id"] for m in ms)
        res[mode] = prf(len(ms), len(pred), len(gold))
        with open(OUT / f"{system}_{mode}_matches.csv", "w", encoding="utf-8", newline="") as f:
            if ms:
                w = csv.DictWriter(f, fieldnames=[k for k in ms[0] if k not in ("gi", "pi")], extrasaction="ignore"); w.writeheader(); w.writerows(ms)
    rng = random.Random(42); diffs = {"c1-c0": [], "c2-c1": [], "c2-c0": []}
    for _ in range(1000):
        s = [reps[rng.randrange(len(reps))] for _ in reps]
        F = {m: f1(sum(tp_by[m][r] for r in s), sum(npr[r] for r in s), sum(ng[r] for r in s)) for m in ("c0", "c1", "c2")}
        diffs["c1-c0"].append(F["c1"] - F["c0"]); diffs["c2-c1"].append(F["c2"] - F["c1"]); diffs["c2-c0"].append(F["c2"] - F["c0"])
    res["bootstrap_f1_diff_ci95"] = {k: [round(sorted(v)[25], 4), round(sorted(v)[974], 4)] for k, v in diffs.items()}
    return res

def measure2():
    w = ROOT / "outputs/week4/week4b"
    m5 = json.loads((w / "week4b-v2-step5-postrepair/metrics_v2.json").read_text(encoding="utf-8-sig"))["levels"]
    det = json.loads((w / "week4b-v2-step7-deterministic-v2/evaluation_v2_1/final/FINAL_EVALUATION_SUMMARY.json").read_text(encoding="utf-8-sig"))
    sem = json.loads((w / "week4b-v2-postrepair-eval/final/metrics_postrepair_final.json").read_text(encoding="utf-8-sig"))
    pick = lambda d: {k: d[k] for k in ("input_distinct_units", "output_distinct_units", "compression_ratio", "assertion_share_on_shared_units")}
    return {"C0": {"distinct_units": m5["normalization_only"]["input_distinct_units"], "compression_ratio": 1.0, "fusions": "none"},
            "C1_normalisation": {**pick(m5["normalization_only"]), "fusion_precision": det["final_adjudicated"]["merge_precision"],
                                 "wilson95": det["final_adjudicated"]["merge_precision_wilson95"], "n_pairs": det["evaluation_pair_count"],
                                 "kappa_pre_arbitration": det["pre_arbitration_iaa"]["cohen_kappa"]},
            "C2_increment": {**pick(m5["canonicalization_increment"]), "fusion_precision": sem["official_postrepair"]["fusion_precision"]["estimate"],
                             "wilson95": [sem["official_postrepair"]["fusion_precision"]["ci95_low"], sem["official_postrepair"]["fusion_precision"]["ci95_high"]],
                             "n_pairs": sem["evaluation_design"]["n_fused"], "kappa": sem["agreement"]["cohens_kappa"]},
            "C2_total": pick(m5["total_raw_to_canonical"])}

def measure3():
    csv.field_size_limit(1 << 30)
    l3 = ROOT / "outputs/week9/layer3_v6_1_conservative"
    res_to = {r["mention_id"]: r["canonical_id"] for r in H.read_csv(l3 / "resolves_to.csv")}
    pm = {lexical_norm(r["predicate_raw"]): r for r in H.read_csv(ROOT / "outputs/week9/predicate_map/raw_to_canonical_v6_1_full.csv")}
    agg = {c: defaultdict(set) for c in ("c0", "c1", "c2")}
    with open(ROOT / "outputs/week5/extraction_v6/full/grounding_r2/entity_relations.csv", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader((l.replace("\0", "") for l in f)):
            s = res_to.get(f"{r['chunk_id']}::ENTITY::{r['subject_entity_local_id']}"); o = res_to.get(f"{r['chunk_id']}::ENTITY::{r['object_entity_local_id']}")
            if not s or not o or s == o: continue
            raw = lexical_norm(r["relation_label"]); p = pm.get(raw)
            agg["c0"][(s, raw, o)].add(r["report_id"])
            if p is None: continue
            a, b = (o, s) if p["direction"] == "inverse" else (s, o)
            agg["c1"][(a, p["norm_key"], b, p["polarity"])].add(r["report_id"])
            agg["c2"][(a, p["canonical_id"], b, p["polarity"])].add(r["report_id"])
    return {c: {"distinct_facts": len(v), "facts_in_2plus_reports": sum(len(x) >= 2 for x in v.values()),
                "facts_in_3plus_reports": sum(len(x) >= 3 for x in v.values()), "distinct_relation_types": len({k[1] for k in v})} for c, v in agg.items()}

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    res = {"measure1": {"v6_1": measure1("v6_1", G / "predictions/thesis_pipeline_v6_1_os_dedup/pred_relations.csv"),
                        "v5_2": measure1("v5_2", G / "predictions/thesis_pipeline_v5_2/pred_relations.csv")},
           "measure2": measure2(), "measure3_v6_1": measure3()}
    (OUT / "a2_results.json").write_text(json.dumps(res, indent=1), encoding="utf-8"); print(json.dumps(res, indent=1))

if __name__ == "__main__":
    main()
