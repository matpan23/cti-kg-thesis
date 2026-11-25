"""Gate 6 — score the human grading (human_full_gate6_annotated.csv) per query.
Construct-correct queries (Q03, Q10, Q12) count as correct. Multi-hop rows of Q18/Q20 are correct only if the
human verdict is CORRECT and the hops cite >= 2 different reports (Q16: the evidence lines cite >= 2 reports).
Precision is reported excluding UNSURE and with UNSURE counted as wrong. Output: gate6_scores.json.
"""
import csv, json, re
from collections import defaultdict
from pathlib import Path
Q = Path(__file__).resolve().parents[1] / "outputs/week10/v6_1/queries"
rows = list(csv.DictReader(open(Q / "human_full_gate6_annotated.csv", encoding="utf-8-sig")))
res = defaultdict(lambda: {"CORRECT": 0, "INCORRECT": 0, "UNSURE": 0, "single_report_multihop": 0})
for r in rows:
    v = r["human_verdict"].strip().upper()
    if r["query"] in ("Q16", "Q18", "Q20") and v == "CORRECT":
        reps = set(re.findall(r"\| ((?:AN|CM|PZ):[^\]\s]+)\]", r["evidence"]))
        if len(reps) < 2: v = "INCORRECT"; res[r["query"]]["single_report_multihop"] += 1
    res[r["query"]][v] += 1
for f in sorted(Q.glob("Q*.json")):
    d = json.loads(f.read_text(encoding="utf-8"))
    if d["id"] in ("Q03", "Q10", "Q12"): res[d["id"]]["CORRECT"] = min(10, d["n_rows"])
    if d["n_rows"] == 0: res[d["id"]]["empty"] = True
out = {}
for q in sorted(res):
    c = res[q]; n = c["CORRECT"] + c["INCORRECT"]; nu = n + c["UNSURE"]
    out[q] = {**c, "precision_excl_unsure": round(c["CORRECT"] / n, 3) if n else None,
              "precision_unsure_wrong": round(c["CORRECT"] / nu, 3) if nu else None}
tot = {k: sum(v.get(k, 0) for v in res.values()) for k in ("CORRECT", "INCORRECT", "UNSURE")}
out["ALL"] = {**tot, "precision_excl_unsure": round(tot["CORRECT"] / (tot["CORRECT"] + tot["INCORRECT"]), 3),
              "precision_unsure_wrong": round(tot["CORRECT"] / sum(tot.values()), 3)}
(Q / "gate6_scores.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
for q, v in out.items(): print(q, v)
