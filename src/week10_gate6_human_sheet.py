"""Gate 6 — full human grading sheet (the LLM judge failed validation: kappa 0.08 on 29 items).

Rows: top-10 of every query except the construct-correct ones (Q03, Q10, Q12). Items already graded in
human_sample_30 are reused, except Q13 items, shown there with a misleading direction (raw passive predicate rendered
after "APT28"), which are graded again. Every evidence line shows subject | predicate | object exactly as extracted,
read from the frozen layer-1 file. Output: human_full_gate6.csv (column human_verdict to fill).
"""
import csv, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; Q = ROOT / "outputs/week10/v6_1/queries"
csv.field_size_limit(1 << 30)
REL = {}
for r in csv.DictReader((l.replace("\0", "") for l in open(ROOT / "outputs/week5/extraction_v6/full/grounding_r2/entity_relations.csv", encoding="utf-8-sig"))):
    REL[f"{r['chunk_id']}::ENTITY_RELATION::{r['local_id']}"] = r
MAN = {r["report_id"]: r for r in csv.DictReader(open(ROOT / "outputs/week2/chunking_v1/document_manifest.csv", encoding="utf-8-sig"))}
def ev(aid):
    r = REL.get(aid)
    if not r: return f"[{aid}] (not found)"
    m = MAN.get(r["report_id"], {})
    return f"[{m.get('publisher_raw','')} {m.get('date','')} | {r['report_id']}] {r['subject_surface']} | {r['relation_label']} | {r['object_surface']} :: {' '.join(r['evidence_text_original'].split())[:600]}"
done = {}
key = {k["item"]: k for k in csv.DictReader(open(Q / "human_sample_30_key.csv", encoding="utf-8-sig"))}
for h in csv.DictReader(open(Q / "human_sample_30_annotated.csv", encoding="utf-8-sig")):
    k = key[h["item"]]
    if h["human_verdict"].strip() and k["query"] != "Q13": done[(k["query"], int(k["row"]))] = h["human_verdict"].strip().upper()
SKIP = {"Q03", "Q10", "Q12"}
out = []
for f in sorted(Q.glob("Q*.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    if d["id"] in SKIP: continue
    for i, r in enumerate(d["rows"][:10], 1):
        aids = [a for a in (r.get("aids") or []) if a] + ([r["assertion_id"]] if r.get("assertion_id") else [])
        ans = {k: v for k, v in r.items() if k not in ("_evidence", "aids", "evidence", "assertion_id")}
        out.append({"query": d["id"], "row": i, "question": d["q"], "graph_answer": json.dumps(ans, ensure_ascii=False, default=str)[:700],
                    "evidence": "\n".join(ev(a) for a in aids[:3]), "human_verdict": done.get((d["id"], i), ""),
                    "already_graded": "yes" if (d["id"], i) in done else "", "note": ""})
with open(Q / "human_full_gate6.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
print(len(out), "rows;", sum(1 for o in out if o["already_graded"]), "already graded;", sum(1 for o in out if not o["already_graded"]), "to grade")
