"""Week 5 — gold-blind post-processing of the Neo4j GraphRAG FREE baseline output.

1. Predicate rendering: relationship types (e.g. HAS_WEBSITE) become natural phrases
   ("has website") so that the frozen Week 4b v2 normalizer can lemmatize them like any other
   predicate. Applied identically to every row; no Gold information.
2. Two localization variants of endpoint offsets (the baseline returns names, not offsets):
   * UNIQUE (official, eval_spec v2 §3): endpoint localized only if its surface occurs exactly
     once in the source chunk (already done at export); otherwise unresolved → counted as FP.
   * FIRST_OCCURRENCE (diagnostic, plan Week 5 step 5 wording): ambiguous surfaces are placed at
     their first occurrence in the source chunk (exact, then case-insensitive). Surfaces absent
     from the chunk stay unresolved.
Output: outputs/week5/gold25-v2_1/predictions/neo4j_graphrag_free_{unique,firstocc}/
"""
from __future__ import annotations
import csv, json, re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "outputs/week5/baseline-neo4j-graphrag-free-v2_1"
OUT = ROOT / "outputs/week5/gold25-v2_1/predictions"
REPORTS = {r["report_id"]: ROOT / r["path"] for r in csv.DictReader(open(ROOT / "outputs/week5/baseline_inputs/full_gold_reports.csv", encoding="utf-8-sig"))}

def nul(f):
    for line in f: yield line.replace("\x00", "␀")

def first_occ(text, surface, a, b):
    ev = text[a:b]
    for flags in (0, re.IGNORECASE):
        m = re.search(re.escape(surface), ev, flags)
        if m: return a + m.start(), a + m.start() + len(surface)
    return None, None

def main():
    rows = list(csv.DictReader(nul(open(SRC / "pred_relations.csv", encoding="utf-8-sig"))))
    fields = list(rows[0].keys())
    texts = {rid: p.read_text(encoding="utf-8-sig") for rid, p in REPORTS.items()}
    summ = {}
    for variant in ("unique", "firstocc"):
        c = Counter(); out = []
        for r in rows:
            r = dict(r); r["predicate"] = " ".join(r["predicate"].replace("_", " ").lower().split())
            if variant == "firstocc":
                t = texts[r["report_id"]]; a, b = int(r["evidence_start_char"]), int(r["evidence_end_char_exclusive"])
                for role in ("subject", "object"):
                    if not r[f"{role}_start_char"]:
                        s, e = first_occ(t, r[f"{role}_surface"], a, b)
                        if s is not None:
                            r[f"{role}_start_char"], r[f"{role}_end_char_exclusive"] = s, e; c[f"{role}_first_occurrence"] += 1
            c["resolved_both"] += bool(r["subject_start_char"] and r["object_start_char"]); out.append(r)
        d = OUT / f"neo4j_graphrag_free_{variant}"; d.mkdir(parents=True, exist_ok=True)
        with open(d / "pred_relations.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, quoting=csv.QUOTE_ALL); w.writeheader(); w.writerows(out)
        # entities = distinct localized endpoints
        ents = {}
        for r in out:
            for role in ("subject", "object"):
                if r[f"{role}_start_char"]:
                    k = (r["report_id"], r[f"{role}_start_char"], r[f"{role}_end_char_exclusive"])
                    ents[k] = {"mention_id": "BE::" + "::".join(map(str, k)), "report_id": k[0], "surface": r[f"{role}_surface"],
                               "absolute_start_char": k[1], "absolute_end_char_exclusive": k[2]}
        with open(d / "pred_entities.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["mention_id", "report_id", "surface", "absolute_start_char", "absolute_end_char_exclusive"], quoting=csv.QUOTE_ALL)
            w.writeheader(); w.writerows(ents.values())
        summ[variant] = {"relations": len(out), "entities": len(ents), **c}
    (OUT / "neo4j_graphrag_free_postprocess_summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8")
    print(json.dumps(summ, indent=1))

if __name__ == "__main__":
    main()
