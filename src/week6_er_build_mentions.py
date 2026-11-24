"""Weeks 6–8 — build the ER mention table and the alias-derived evaluation labels (spec v1).

Input: Layer-1 entity mentions (default: frozen v5.2 + grounding R1; `--source` for v6.1 later),
document manifest (vendor, date). Output (outputs/week6/<tag>/):
  mentions.csv  — mention_id, report_id, vendor, date, surface, norm, semantic_type, ioc_kind,
                  evidence_text (context for embeddings)
  labels.csv    — mention_id, reference_cluster_id (labeled subset; evaluation only, Option A)
The resolver must read only mentions.csv; labels.csv is read only by the evaluator.
"""
from __future__ import annotations
import argparse, json
from collections import Counter
from week6_er_common import ROOT, REF, read_csv, write_csv, norm_surface, ioc_kind

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="outputs/week2/extraction_full_v5_2_grounding_r1")
    ap.add_argument("--tag", default="v5_2")
    a = ap.parse_args()
    docs = {r["report_id"]: r for r in read_csv(ROOT / "outputs/week2/chunking_v1/document_manifest.csv")}
    pub = {}
    for r in read_csv(REF / "publisher_normalization_audit.csv"):
        pub[(r["collection"], r["publisher_raw"])] = r["canonical_vendor"]
    amb = {r["alias_lower"] for r in read_csv(REF / "ambiguous_final_aliases.csv")}
    alias = {}
    for r in read_csv(REF / "reference_cluster_aliases.csv"):
        k = norm_surface(r["alias"])
        if r["eligible_for_gate_matching"] == "YES" and k not in amb:
            alias[k] = r["reference_cluster_id"]
    men, lab = [], []
    for r in read_csv(ROOT / a.source / "entity_mentions.csv"):
        d = docs.get(r["report_id"], {})
        n = norm_surface(r["surface_text_original"])
        ik = ioc_kind(n)
        mid = f"{r['chunk_id']}::{r['local_id']}"
        men.append({"mention_id": mid, "report_id": r["report_id"],
                    "vendor": pub.get((d.get("collection", ""), d.get("publisher_raw", "")), (d.get("publisher_raw") or "").casefold()),
                    "date": d.get("date", ""), "surface": r["surface_text_original"], "norm": n,
                    "semantic_type": r["semantic_type"], "ioc_kind": ik[0] if ik else "", "ioc_id": ik[1] if ik else "",
                    "start": r["absolute_start_char"], "end": r["absolute_end_char_exclusive"],
                    "evidence_text": " ".join(r["evidence_text_original"].split())[:600]})
        if n in alias:
            lab.append({"mention_id": mid, "reference_cluster_id": alias[n]})
    out = ROOT / "outputs/week6" / a.tag
    write_csv(out / "mentions.csv", men); write_csv(out / "labels.csv", lab)
    s = {"source": a.source, "mentions": len(men), "distinct_norm": len({m["norm"] for m in men}),
         "ioc_mentions": sum(1 for m in men if m["ioc_kind"]), "labeled_mentions": len(lab),
         "labeled_clusters": len({l["reference_cluster_id"] for l in lab}),
         "ioc_kinds": dict(Counter(m["ioc_kind"] for m in men if m["ioc_kind"]))}
    (out / "build_summary.json").write_text(json.dumps(s, indent=1), encoding="utf-8")
    print(json.dumps(s))

if __name__ == "__main__":
    main()
