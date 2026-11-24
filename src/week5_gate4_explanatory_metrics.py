"""Week 5 — explanatory metrics for the Gate 4 result (requested by the thesis engineer).

For each scored system (results/<SYSTEM>__A_OR_B, spec v2.1, no new matching rules):
 1. P/R/F1 for entities (exact, partial), pair detection, relations (exact, partial, strict);
 2. predicate correctness CONDITIONAL on a correctly detected pair: over the pair-detection
    matches, share whose predicate also satisfies the Exact / Partial / Strict predicate rule
    against at least one Gold alternative (endpoint condition of each rule ignored, since the
    pair is already matched);
 3. entity P/R/F1 by reference type. Types come from public lists used ONLY for evaluation
    (Option A): ACTOR = MITRE ATT&CK groups + Malpedia actors aliases; MALWARE_TOOL = MITRE
    ATT&CK software (malware + tool) names and aliases; IOC = full-match regex for hashes,
    IPv4, CVE IDs, URLs/domains (defanged forms included). A mention (Gold or predicted) gets a
    type iff its normalized surface is in the list / matches the pattern. Recall = typed Gold
    mentions matched by the frozen one-to-one entity ledger; precision = typed predicted mentions
    matched.
Stdlib only.
"""
from __future__ import annotations
import csv, glob, json, re, sys, unicodedata
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import week5_evaluation_harness_v2_1 as h  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
G = ROOT / "outputs/week5/gold25-v2_1"

def norm(s):
    s = unicodedata.normalize("NFKC", s).casefold()
    return " ".join(s.split()).strip(" .,;:()[]{}\"'“”‘’")

def ref_lists():
    actors = set()
    for r in csv.DictReader(open(ROOT / "outputs/week1/cross_vendor_expanded_v2/reference_cluster_aliases.csv", encoding="utf-8-sig")):
        if len(r["alias"]) >= 3: actors.add(norm(r["alias"]))
    mal = set()
    f = glob.glob(str(ROOT / "corpus/source/reference_aliases/mitre/enterprise-attack-*.json"))[0]
    for o in json.load(open(f, encoding="utf-8"))["objects"]:
        if o.get("type") in ("malware", "tool") and not o.get("revoked") and not o.get("x_mitre_deprecated"):
            for n in [o.get("name", "")] + o.get("x_mitre_aliases", []):
                if len(n) >= 3: mal.add(norm(n))
    return actors, mal - actors  # names in both lists are left to ACTOR

IOC_RE = re.compile(r"""^(?:[a-f0-9]{32}|[a-f0-9]{40}|[a-f0-9]{64}
 |cve-\d{4}-\d{4,}
 |\d{1,3}(?:\[?\.\]?\d{1,3}){3}(?::\d+)?
 |(?:hxxps?|https?)(?:\[:\]|:)//\S+
 |(?:[a-z0-9-]+(?:\[\.\]|\.))+[a-z]{2,}(?:/\S*)?)$""", re.X)

def etype(surface, actors, mal):
    n = norm(surface)
    if n in actors: return "ACTOR"
    if n in mal: return "MALWARE_TOOL"
    if IOC_RE.match(n.replace(" ", "")): return "IOC"
    return None

def prf(tp_p, n_p, tp_g, n_g):
    p = tp_p / n_p if n_p else 0.0; r = tp_g / n_g if n_g else 0.0
    return {"gold": n_g, "pred": n_p, "precision": round(p, 4), "recall": round(r, 4), "f1": round(2*p*r/(p+r), 4) if p + r else 0.0}

def main():
    actors, mal = ref_lists()
    out = {}
    for d in sorted(glob.glob(str(G / "results/*__A_OR_B"))):
        name = Path(d).name.split("__")[0]
        m = json.load(open(Path(d) / "metrics.json"))
        rec = {"pred_relations": m["counts"]["pred_relations"]}
        for k in ("entity_exact", "entity_partial", "pair_detection", "relation_exact", "relation_partial", "relation_strict"):
            if k in m and m[k].get("status") == "ASSESSED":
                rec[k] = {x: m[k][x] for x in ("precision", "recall", "f1", "tp", "fp", "fn")}
        # conditional predicate correctness
        pred_path = Path(m.get("pred_relations_path", "")) if m.get("pred_relations_path") else None
        sysdir = {"THESIS_PIPELINE_V5_2": "thesis_pipeline_v5_2", "THESIS_PIPELINE_V5_2_DEDUP": "thesis_pipeline_v5_2_dedup",
                  "THESIS_PIPELINE_V6_1_OS_DEDUP": "thesis_pipeline_v6_1_os_dedup"}.get(name, name.lower())
        pr = G / "predictions" / sysdir / "pred_relations.csv"
        pe = G / "predictions" / sysdir / "pred_entities.csv"
        texts, rid2gid, gold_ents, gold_rel = h.load_gold(G / "inputs/gold_entities.csv", G / "inputs/gold_relation_alternatives_A_OR_B.csv", G / "inputs/reports")
        pred_rel, _, _ = h.load_pred_relations(pr, texts)
        pmap = h.load_predicate_map(G / "predicate_map/raw_to_canonical_v2_1_extended.csv")
        U = {u["id"]: u for u in gold_rel}; P = {p["id"]: p for p in pred_rel}
        pairs = list(csv.DictReader(open(Path(d) / "pair_detection_matches.csv", encoding="utf-8-sig")))
        c = {"pairs": len(pairs), "exact_predicate": 0, "partial_predicate": 0, "canonical_and_direction": 0}
        for row in pairs:
            u, p = U[row["gold_id"]], P[row["prediction_id"]]
            q = h.pinfo(p["predicate"], pmap)
            ex = pa = st = False
            for a in u["alternatives"]:
                g = h.pinfo(a["predicate"], pmap)
                if g is None or q is None: continue
                ex |= h.lexical_norm(g.normalized) == h.lexical_norm(q.normalized)
                pa |= h.predicate_compat(g, q)[0]
                if h.lexical_norm(g.canonical) == h.lexical_norm(q.canonical):
                    same = (g.direction == q.direction)
                    direct = a["subject_span"].overlap(p["subject_span"]) > 0 and a["object_span"].overlap(p["object_span"]) > 0
                    st |= (same and direct) or ((not same) and not direct)
            c["exact_predicate"] += ex; c["partial_predicate"] += pa; c["canonical_and_direction"] += st
        rec["predicate_given_correct_pair"] = {**c, **{k + "_rate": round(c[k] / c["pairs"], 4) for k in ("exact_predicate", "partial_predicate", "canonical_and_direction")}}
        # entity by type
        gsurf = {r["candidate_id"]: r["surface"] for r in csv.DictReader(open(G / "inputs/gold_entities.csv", encoding="utf-8-sig")) if r["gold_decision"] == "PRESENT"}
        psurf = {r["mention_id"]: r["surface"] for r in csv.DictReader(open(pe, encoding="utf-8-sig"))}
        bytype = {}
        for mode in ("exact", "partial"):
            led = list(csv.DictReader(open(Path(d) / f"entity_{mode}_matches.csv", encoding="utf-8-sig")))
            mg = {r["gold_id"] for r in led}; mp = {r["prediction_id"] for r in led}
            for t in ("ACTOR", "MALWARE_TOOL", "IOC"):
                gt = [k for k, s in gsurf.items() if etype(s, actors, mal) == t]
                pt = [k for k, s in psurf.items() if etype(s, actors, mal) == t]
                bytype.setdefault(t, {})[mode] = prf(sum(k in mp for k in pt), len(pt), sum(k in mg for k in gt), len(gt))
        rec["entity_by_reference_type"] = bytype
        out[name] = rec
    od = G / "explanatory"; od.mkdir(parents=True, exist_ok=True)
    (od / "gate4_explanatory_metrics.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=1))

if __name__ == "__main__":
    main()
