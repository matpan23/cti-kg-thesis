"""Week 5 evaluation harness v2.1 (implements docs/eval_spec_v2_1.md).

Differences from v2 (all frozen before any Gold25 relation score was computed):
  1. Gold relation unit = one PRESENT relation candidate with >= 1 alternative assertions
     (A_OR_B: assertions of A and of B for agreed units; arbitrator final assertions for
     arbitrated units; frozen semantic gold for the pilot). A prediction matches a unit if
     it satisfies the criterion against at least one alternative. Each unit counts once.
  2. Bug fix: the Week 4b v2 map column `norm_key` is read as the Step-1 normalized
     predicate (v2 silently fell back to the lower-cased raw string).
  3. Predicates absent from the map are listed in predicates_missing_from_map.csv;
     relation Exact/Partial/Strict stay NOT_ASSESSED until the map is extended with
     src/week5_extend_predicate_map_v2_1.py (deterministic, no LLM, no Gold matching).
Everything else (entity criteria, overlap rules, tie-breaking, one-to-one greedy
matching, Gate 4 = pooled Partial F1 >= 0.75) is imported unchanged from v2.
"""
from __future__ import annotations
import argparse, csv, json, sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import week5_evaluation_harness_v2 as v2  # noqa: E402
from week5_evaluation_harness_v2 import (Span, PredicateInfo, read_csv, write_csv, lexical_norm,  # noqa: E402
    prf, entity_matches, orientation_scores, predicate_compat, greedy_match, unmatched_rows,
    load_pred_entities, load_pred_relations)

ROOT = Path(__file__).resolve().parents[1]
G = ROOT / "outputs/week5/gold25-v2_1"

def load_predicate_map(path: Path | None) -> dict[str, PredicateInfo]:
    if path is None or not path.is_file():
        return {}
    out = {}
    for r in read_csv(path):
        raw = r.get("predicate_raw") or r.get("raw_predicate") or r.get("predicate")
        if not raw:
            continue
        norm = r.get("norm_key") or r.get("normalized_predicate") or lexical_norm(raw)
        can = r.get("canonical_name") or r.get("canonical_predicate") or r.get("canonical_id") or norm
        d = (r.get("direction") or "").upper()
        out[lexical_norm(raw)] = PredicateInfo(raw, norm, can, d)
    return out

def pinfo(raw, pmap):
    return pmap.get(lexical_norm(raw))

def load_gold(entities_path: Path, rel_path: Path, reports_dir: Path):
    ents = read_csv(entities_path)
    rid2gid = {r["report_id"]: r["gold_id"] for r in ents}
    texts = {rid: (reports_dir / f"{gid}.txt").read_text(encoding="utf-8-sig") for rid, gid in rid2gid.items()}
    eidx = {(r["report_id"], r["candidate_id"]): r for r in ents}
    gold_ents = []
    for r in ents:
        if r["gold_decision"] != "PRESENT":
            continue
        sp = Span(int(r["start_char"]), int(r["end_char_exclusive"]))
        if not sp.valid_for(texts[r["report_id"]]):
            raise ValueError(f"invalid gold span {r}")
        gold_ents.append({"id": r["candidate_id"], "report_id": r["report_id"], "surface": r["surface"], "span": sp})
    units: dict[str, dict] = {}
    for r in read_csv(rel_path):
        rid = r["report_id"]
        uid = f"{r['gold_id']}::{r['relation_candidate_id']}"
        s, o = eidx[(rid, r["subject_candidate_id"])], eidx[(rid, r["object_candidate_id"])]
        alt = {"subject_span": Span(int(s["start_char"]), int(s["end_char_exclusive"])),
               "object_span": Span(int(o["start_char"]), int(o["end_char_exclusive"])),
               "subject_surface": s["surface"], "object_surface": o["surface"],
               "predicate": r["predicate"], "assertion_status": r["assertion_status"], "alt_source": r["alt_source"]}
        u = units.setdefault(uid, {"id": uid, "report_id": rid, "alternatives": []})
        u["alternatives"].append(alt)
    for u in units.values():
        sts = {a["assertion_status"].upper() for a in u["alternatives"]}
        u["assertion_status"] = "NEGATED" if "NEGATED" in sts else ("HEDGED" if "HEDGED" in sts else "ASSERTED")
        a0 = u["alternatives"][0]
        u.update({"subject_surface": a0["subject_surface"], "object_surface": a0["object_surface"], "predicate": a0["predicate"]})
    return texts, rid2gid, gold_ents, list(units.values())

def missing_predicates(gold, pred, pmap):
    miss = Counter()
    for u in gold:
        for a in u["alternatives"]:
            i = pinfo(a["predicate"], pmap)
            if i is None or i.direction not in {"FORWARD", "INVERSE"}:
                miss[("gold", a["predicate"])] += 1
    for p in pred:
        i = pinfo(p["predicate"], pmap)
        if i is None or i.direction not in {"FORWARD", "INVERSE"}:
            miss[("prediction", p["predicate"])] += 1
    return miss

def alt_candidate(alt, p, pmap, mode):
    """Return a candidate dict for one gold alternative vs prediction, or None (v2 rules)."""
    direct, reverse = orientation_scores(alt, p)
    reason, strength, chosen = "IGNORED", 0, None
    pick = lambda opts: sorted(opts, key=lambda z: (-z[0], -(z[1]["s_iou"] + z[1]["o_iou"]), z[1]["orientation"]))[0][1]
    if mode == "pair":
        el = [(x["s_ov"] + x["o_ov"], x) for x in (direct, reverse) if x["s_ov"] >= 1 and x["o_ov"] >= 1]
        if not el: return None
        chosen = pick(el)
    else:
        g, q = pinfo(alt["predicate"], pmap), pinfo(p["predicate"], pmap)
        if g is None or q is None: return None
        if mode == "exact":
            if lexical_norm(g.normalized) != lexical_norm(q.normalized): return None
            ex = [x for x in (direct, reverse) if x["exact"]]
            if not ex: return None
            chosen = sorted(ex, key=lambda x: x["orientation"])[0]; reason, strength = "SAME_NORMALIZED", 3
        elif mode == "partial":
            ok, reason, strength = predicate_compat(g, q)
            if not ok: return None
            el = [(x["s_ov"] + x["o_ov"], x) for x in (direct, reverse) if x["s_ov"] >= 1 and x["o_ov"] >= 1]
            if not el: return None
            chosen = pick(el)
        elif mode == "strict":
            if lexical_norm(g.canonical) != lexical_norm(q.canonical): return None
            chosen = direct if g.direction == q.direction else reverse
            if not chosen["exact"]: return None
            reason, strength = "STRICT_CANONICAL_DIRECTION", 4
    return {"orientation": chosen["orientation"], "subject_overlap": chosen["s_ov"], "object_overlap": chosen["o_ov"],
            "endpoint_overlap_total": chosen["s_ov"] + chosen["o_ov"], "endpoint_iou_sum": round(chosen["s_iou"] + chosen["o_iou"], 6),
            "predicate_match": reason, "predicate_strength": strength, "gold_predicate": alt["predicate"],
            "gold_alt_source": alt["alt_source"], "gold_subject": alt["subject_surface"], "gold_object": alt["object_surface"]}

def relation_matches(gold, pred, pmap, mode):
    by_rep = defaultdict(list)
    for pi, p in enumerate(pred):
        by_rep[p["report_id"]].append((pi, p))
    cands = []
    for gi, u in enumerate(gold):
        for pi, p in by_rep[u["report_id"]]:
            if not p.get("valid_endpoints"):
                continue
            best = None
            for alt in u["alternatives"]:
                c = alt_candidate(alt, p, pmap, mode)
                if c is None: continue
                k = (-c["endpoint_overlap_total"], -c["endpoint_iou_sum"], -c["predicate_strength"], c["gold_alt_source"])
                if best is None or k < best[0]: best = (k, c)
            if best:
                cands.append({"gi": gi, "pi": pi, "gold_id": u["id"], "prediction_id": p["id"], "report_id": u["report_id"],
                              "prediction_subject": p["subject_surface"], "prediction_predicate": p["predicate"],
                              "prediction_object": p["object_surface"], "gold_status": u["assertion_status"], **best[1]})
    if mode in {"exact", "strict"}:
        key = lambda c: (c["report_id"], c["gold_id"], c["prediction_id"])
    elif mode == "partial":
        key = lambda c: (-c["endpoint_overlap_total"], -c["endpoint_iou_sum"], -c["predicate_strength"], c["gold_id"], c["prediction_id"])
    else:
        key = lambda c: (-c["endpoint_overlap_total"], -c["endpoint_iou_sum"], c["gold_id"], c["prediction_id"])
    return greedy_match(cands, len(gold), len(pred), key)

def run(a):
    out = Path(a.output_dir)
    texts, rid2gid, gold_ents, gold_rel = load_gold(Path(a.gold_entities), Path(a.gold_relations), Path(a.reports_dir))
    pred_ents, ent_err = load_pred_entities(Path(a.pred_entities) if a.pred_entities else None, texts)
    pred_rel, ep_err, excl = load_pred_relations(Path(a.pred_relations), texts)
    pmap = load_predicate_map(Path(a.predicate_map) if a.predicate_map else None)
    miss = missing_predicates(gold_rel, pred_rel, pmap)
    have_ents = bool(a.pred_entities) and Path(a.pred_entities).is_file()
    m = {"version": "week5-evaluation-harness-v2_1", "scope": a.scope, "system_name": a.system_name,
         "gold_variant": a.gold_variant, "predicate_map": a.predicate_map or None,
         "counts": {"reports": len(texts), "gold_entities": len(gold_ents), "pred_entities": len(pred_ents) if have_ents else None,
                    "gold_relation_units": len(gold_rel), "gold_relation_alternatives": sum(len(u["alternatives"]) for u in gold_rel),
                    "pred_relations": len(pred_rel), "excluded_event_arguments": excl,
                    "relation_endpoint_failures": len(ep_err), "predicates_missing_from_map": len(miss)}}
    ledgers = {}
    if have_ents:
        for mode in ("exact", "partial"):
            ms = entity_matches(gold_ents, pred_ents, mode)
            m[f"entity_{mode}"] = {"status": "ASSESSED", **prf(len(ms), len(pred_ents), len(gold_ents))}
            ledgers[f"entity_{mode}"] = (ms, gold_ents, pred_ents)
    modes = ["pair", "exact", "partial", "strict"]
    for mode in modes:
        name = "pair_detection" if mode == "pair" else f"relation_{mode}"
        if mode != "pair" and miss:
            m[name] = {"status": "NOT_ASSESSED", "reason": "PREDICATE_MAP_INCOMPLETE", "missing": len(miss)}
            continue
        ms = relation_matches(gold_rel, pred_rel, pmap, mode)
        m[name] = {"status": "ASSESSED", **prf(len(ms), len(pred_rel), len(gold_rel))}
        ledgers[name] = (ms, gold_rel, pred_rel)
    part = m["relation_partial"]
    m["gate4"] = {"metric": "pooled_relation_partial_f1", "threshold": a.gate_threshold,
                  "status": ("NOT_ASSESSED_NOT_OFFICIAL_VARIANT" if a.gold_variant != "A_OR_B" or a.scope != "FULL_GOLD" else
                             "NOT_ASSESSED" if part["status"] != "ASSESSED" else
                             "PASS" if part["f1"] >= a.gate_threshold else "FAIL")}
    neg = {u["id"] for u in gold_rel if u["assertion_status"] == "NEGATED"}
    if "relation_partial" in ledgers:
        m["negation"] = {"gold_negated_units": len(neg), "partial_matches_on_negated": sum(1 for x in ledgers["relation_partial"][0] if x["gold_id"] in neg)}
    out.mkdir(parents=True, exist_ok=True)
    (out / "metrics.json").write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
    write_csv(out / "predicates_missing_from_map.csv", [{"side": s, "predicate": p, "count": c} for (s, p), c in sorted(miss.items())], ["side", "predicate", "count"])
    write_csv(out / "endpoint_localization_errors.csv", ep_err)
    for name, (ms, g, p) in ledgers.items():
        write_csv(out / f"{name}_matches.csv", [{k: v for k, v in x.items() if k not in ("gi", "pi")} for x in ms])
        fp, fn = unmatched_rows(g, p, ms, name.upper())
        write_csv(out / f"{name}_errors.csv", fp + fn)
    # per report
    rows = []
    for rid in sorted(rid2gid, key=lambda r: rid2gid[r]):
        g = [u for u in gold_rel if u["report_id"] == rid]; p = [x for x in pred_rel if x["report_id"] == rid]
        rec = {"report": rid2gid[rid], "report_id": rid, "gold_units": len(g), "pred_relations": len(p)}
        for mode in modes:
            name = "pair_detection" if mode == "pair" else f"relation_{mode}"
            if m[name]["status"] != "ASSESSED": continue
            r = prf(len(relation_matches(g, p, pmap, mode)), len(p), len(g))
            rec.update({f"{mode}_tp": r["tp"], f"{mode}_p": r["precision"], f"{mode}_r": r["recall"], f"{mode}_f1": r["f1"]})
        rows.append(rec)
    write_csv(out / "per_report_metrics.csv", rows)
    return m

def main():
    ap = argparse.ArgumentParser(description="Week5 evaluation harness v2.1")
    ap.add_argument("--gold-entities", default=str(G / "inputs/gold_entities.csv"))
    ap.add_argument("--gold-variant", choices=["A_OR_B", "A_ONLY", "B_ONLY"], default="A_OR_B")
    ap.add_argument("--gold-relations", default="")
    ap.add_argument("--reports-dir", default=str(G / "inputs/reports"))
    ap.add_argument("--pred-relations", default=str(G / "predictions/thesis_pipeline_v5_2/pred_relations.csv"))
    ap.add_argument("--pred-entities", default=str(G / "predictions/thesis_pipeline_v5_2/pred_entities.csv"))
    ap.add_argument("--predicate-map", default=str(G / "predicate_map/raw_to_canonical_v2_1_extended.csv"))
    ap.add_argument("--system-name", default="THESIS_PIPELINE_V5_2")
    ap.add_argument("--scope", choices=["PILOT3", "FULL_GOLD"], default="FULL_GOLD")
    ap.add_argument("--gate-threshold", type=float, default=0.75)
    ap.add_argument("--output-dir", default="")
    a = ap.parse_args()
    a.gold_relations = a.gold_relations or str(G / f"inputs/gold_relation_alternatives_{a.gold_variant}.csv")
    a.output_dir = a.output_dir or str(G / f"results/{a.system_name}__{a.gold_variant}")
    m = run(a)
    show = {k: (v.get("f1") if isinstance(v, dict) and "f1" in v else v.get("status") if isinstance(v, dict) and "status" in v else None)
            for k, v in m.items() if k.startswith(("entity_", "pair_", "relation_"))}
    print(json.dumps({"counts": m["counts"], "f1": show, "gate4": m["gate4"]["status"]}, indent=1))
    print("RESULTS:", a.output_dir)

if __name__ == "__main__":
    main()
