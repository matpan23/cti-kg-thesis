"""Week 5 — export the frozen thesis-pipeline predictions for the 25 Gold reports.

Input: outputs/week2/extraction_full_v5_2_grounding_r1/{entity_mentions,entity_relations}.csv
(frozen Week 2 v5.2 + offline grounding R1; SHA-256 verified against artifact_hashes_sha256.csv).
Relation endpoints get explicit absolute offsets by joining (chunk_id, entity local_id) with
the accepted entity mentions of the same chunk. No Gold information is used. Stdlib only.
"""
from __future__ import annotations
import csv, hashlib, json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import argparse
_ap = argparse.ArgumentParser()
_ap.add_argument("--source-dir", default="outputs/week2/extraction_full_v5_2_grounding_r1")
_ap.add_argument("--system-name", default="thesis_pipeline_v5_2")
_ap.add_argument("--dedup", action="store_true",
                 help="Pipeline post-processing (no Gold use): drop self-relations (same subject/object span or same "
                      "normalized surface) and "
                      "duplicate assertions with identical subject span, object span and lower-cased predicate "
                      "(they arise from the 200-char chunk overlap); keep the first in chunk order.")
_A = _ap.parse_args()
SRC = ROOT / _A.source_dir
GOLD = ROOT / "outputs/week5/gold25-v2_1/inputs/gold_entities.csv"
OUT = ROOT / "outputs/week5/gold25-v2_1/predictions" / (_A.system_name + ("_dedup" if _A.dedup else ""))

def rcsv(p):
    with open(p, encoding="utf-8-sig", newline="") as f:
        return csv.DictReader(f), f

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def nul_safe(f):
    # frozen CSVs contain NUL characters (PDF artefacts) inside quoted text fields
    for line in f:
        yield line.replace("\x00", "\u2400")

def clean(v):
    return v.replace("\x00", "␀") if isinstance(v, str) else v

def main() -> int:
    hp = SRC / "artifact_hashes_sha256.csv"
    if hp.is_file():
        expected = {r["File"]: r["SHA256"] for r in csv.DictReader(open(hp, encoding="utf-8-sig"))}
        for name in ("entity_mentions.csv", "entity_relations.csv"):
            if sha(SRC / name) != expected[name]:
                print(f"FAIL: {name} does not match frozen SHA-256"); return 2
    else:
        expected = {n: sha(SRC / n) for n in ("entity_mentions.csv", "entity_relations.csv")}
    rids = {r["report_id"] for r in csv.DictReader(open(GOLD, encoding="utf-8-sig"))}
    ments = {}
    ent_rows = []
    with open(SRC / "entity_mentions.csv", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(nul_safe(f)):
            if r["report_id"] not in rids:
                continue
            ments[(r["chunk_id"], r["local_id"])] = r
            ent_rows.append({"mention_id": f"{r['chunk_id']}::{r['local_id']}", "report_id": r["report_id"],
                             "surface": r["surface_text_original"], "semantic_type": r["semantic_type"],
                             "absolute_start_char": r["absolute_start_char"],
                             "absolute_end_char_exclusive": r["absolute_end_char_exclusive"]})
    rel_rows = []; missing = Counter()
    with open(SRC / "entity_relations.csv", encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(nul_safe(f)):
            if r["report_id"] not in rids:
                continue
            s = ments.get((r["chunk_id"], r["subject_entity_local_id"]))
            o = ments.get((r["chunk_id"], r["object_entity_local_id"]))
            if s is None: missing["subject"] += 1
            if o is None: missing["object"] += 1
            rel_rows.append({
                "assertion_id": f"{r['chunk_id']}::{r['local_id']}", "report_id": r["report_id"],
                "chunk_id": r["chunk_id"], "assertion_kind": "ENTITY_RELATION",
                "subject_surface": r["subject_surface"], "predicate": r["relation_label"], "object_surface": r["object_surface"],
                "subject_start_char": s["absolute_start_char"] if s else "",
                "subject_end_char_exclusive": s["absolute_end_char_exclusive"] if s else "",
                "object_start_char": o["absolute_start_char"] if o else "",
                "object_end_char_exclusive": o["absolute_end_char_exclusive"] if o else "",
                "evidence_start_char": r["evidence_absolute_start_char"],
                "evidence_end_char_exclusive": r["evidence_absolute_end_char_exclusive"],
                "evidence_text": r["evidence_text_original"], "confidence": r["confidence"]})
    removed = Counter()
    if _A.dedup:
        seen = set(); kept = []
        for r in sorted(rel_rows, key=lambda x: (x["report_id"], x["chunk_id"], x["assertion_id"])):
            sp = (r["subject_start_char"], r["subject_end_char_exclusive"]); op = (r["object_start_char"], r["object_end_char_exclusive"])
            if sp == op or " ".join(r["subject_surface"].casefold().split()) == " ".join(r["object_surface"].casefold().split()):
                removed["self_relation"] += 1; continue
            k = (r["report_id"], sp, op, " ".join(r["predicate"].casefold().split()))
            if k in seen:
                removed["duplicate"] += 1; continue
            seen.add(k); kept.append(r)
        rel_rows = kept
    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in (("pred_entities.csv", ent_rows), ("pred_relations.csv", rel_rows)):
        with open(OUT / name, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), quoting=csv.QUOTE_ALL)
            w.writeheader(); w.writerows([{k: clean(v) for k, v in r.items()} for r in rows])
    summary = {"system": _A.system_name, "source_dir": _A.source_dir, "reports": len(rids),
               "pred_entities": len(ent_rows), "pred_relations": len(rel_rows),
               "per_report_relations": dict(sorted(Counter(r["report_id"] for r in rel_rows).items())),
               "endpoint_join_missing": dict(missing), "dedup": _A.dedup, "removed_by_dedup": dict(removed),
               "source_sha256": {n: expected[n] for n in ("entity_mentions.csv", "entity_relations.csv")},
               "output_sha256": {p.name: sha(p) for p in sorted(OUT.glob("*.csv"))}}
    (OUT / "export_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ("reports", "pred_entities", "pred_relations", "endpoint_join_missing", "removed_by_dedup")}))
    return 0

if __name__ == "__main__":
    sys.exit(main())
