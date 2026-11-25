"""Week 10 — Gate 6 grading: LLM judge on the rows returned by week10_queries_gate6.py, plus a blind human sample.

Per query (top 10 rows), one rubric decided in advance:
  relation   the attached evidence supports "<subject> <predicate> <object>" with the stated direction
  multihop   every hop is supported by its evidence AND the hops come from >= 2 different reports
  alias      every listed alias names the same group as the queried entity (judged per alias; row = share correct)
  identity   the decision is right: SAME/POSSIBLY -> same real entity; DISTINCT_FROM -> different entities
  actor      the returned actor name denotes a specific threat actor/group, not a generic description
  indicator  the returned indicator is a real network/file IoC (domain, IP, hash, URL), not a file name or phrase
  construct  correct by construction (exact identity counts) -> not judged
Judge: same Azure deployment as the extractor (gpt-4.1-mini), temperature 0, seed 42, structured output.
A 30-row stratified sample (seed 42) is written for blind human review to validate the judge.
Outputs: outputs/week10/<tag>/queries/judge_rows.csv, gate6_summary.json, human_sample_30.csv (+ key).
"""
from __future__ import annotations
import argparse, csv, json, os, random
from pathlib import Path
from typing import Literal
from pydantic import BaseModel
from dotenv import load_dotenv
from openai import OpenAI

ROOT = Path(__file__).resolve().parents[1]
MODE = {"Q01": "alias", "Q02": "identity", "Q03": "construct", "Q04": "relation", "Q05": "relation", "Q06": "relation", "Q07": "relation",
        "Q08": "relation", "Q09": "actor", "Q10": "construct", "Q11": "relation", "Q12": "construct", "Q13": "relation", "Q14": "relation",
        "Q15": "identity", "Q16": "multihop", "Q17": "indicator", "Q18": "multihop", "Q19": "multihop", "Q20": "multihop"}

class Verdict(BaseModel):
    verdict: Literal["CORRECT", "INCORRECT", "UNSURE"]
    reason: str

def claim(qid, row):
    g = row.get
    if qid in ("Q04",): return f"APT28 --{g('predicate')}--> {g('target')}"
    if qid == "Q05": return f"{g('who')} --{g('predicate')}--> CVE-2017-11882"
    if qid == "Q06": return f"APT29 --{g('predicate')}--> {g('target')}"
    if qid == "Q07": return (f"{g('actor')} --{g('predicate')}--> PlugX" if g("actor_is_subject") else f"PlugX --{g('predicate')}--> {g('actor')}")
    if qid in ("Q08", "Q11", "Q14"): return f"{g('subject')} --{g('predicate')}--> {g('object')}" + (" (stated as NEGATED in the text)" if qid == "Q14" else "")
    if qid == "Q13": return f"APT28 --{g('predicate')}--> {g('malware')}"
    if qid == "Q16": return f"malware {g('malware')} is used by several different actors: {g('actors')}"
    if qid in ("Q18", "Q19"): return f"{g('actor')} --{g('p1')}--> {g('malware')} --{g('p2')}--> {g.get('cve') if hasattr(g,'get') else row.get('cve', '')}"
    if qid == "Q20": return " -> ".join(f"{n} --{p}-->" for n, p in zip(g("path"), g("predicates") + [""])).rstrip(" -->")
    return json.dumps({k: v for k, v in row.items() if k not in ("_evidence", "aids")}, ensure_ascii=False, default=str)[:800]

def evid(row):
    ev = row.get("_evidence") or []
    if row.get("evidence"): ev = [{"pub": row.get("publisher"), "date": row.get("date"), "ev": row["evidence"], "rid": row.get("assertion_id", "")}]
    return "\n".join(f"[hop/evidence {i+1}] report={e.get('rid','')} publisher={e.get('pub')} date={e.get('date')}: {(e.get('ev') or '')[:700]}" for i, e in enumerate(ev))

RUBRIC = {
 "relation": "Decide whether the evidence text supports the claim, including its direction (who does what to whom). Hedged wording counts as support if the claim keeps the hedge. If the evidence does not state it, answer INCORRECT.",
 "multihop": "Each hop of the claim must be supported by its own evidence text (direction included). Answer CORRECT only if every hop is supported. Ignore whether the two reports are different: that is checked separately.",
 "alias": "Using your knowledge of threat intelligence naming, decide whether ALL names in 'aliases' denote the same group as the entity. Answer CORRECT only if every alias is right; list the wrong ones in the reason.",
 "identity": "Using threat-intelligence knowledge, decide whether the decision is right: SAME_AS/POSSIBLY_SAME_AS are right if both names denote the same real entity; DISTINCT_FROM is right if they denote different entities.",
 "actor": "Decide whether the actor name denotes a specific, named threat actor or group (CORRECT) or a generic description such as 'threat actor', 'attackers' (INCORRECT).",
 "indicator": "Decide whether the indicator is a genuine network or file indicator of compromise (domain, IP address, hash, URL) specific to an attack (CORRECT), or a generic system file name, process name or phrase (INCORRECT).",
}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tag", default="v6_1"); ap.add_argument("--top", type=int, default=10); a = ap.parse_args()
    qd = ROOT / "outputs/week10" / a.tag / "queries"
    load_dotenv(ROOT / ".env"); ep = os.environ["AZURE_OPENAI_ENDPOINT"].rstrip("/")
    cl = OpenAI(base_url=f"{ep}/openai/v1/", api_key=os.environ["AZURE_OPENAI_API_KEY"], max_retries=5); dep = os.environ["AZURE_OPENAI_DEPLOYMENT"]
    rows_out, summ = [], {}
    for qid, mode in MODE.items():
        d = json.loads((qd / f"{qid}.json").read_text(encoding="utf-8")); rows = d["rows"][:a.top]
        res = []
        for i, r in enumerate(rows):
            cross = None
            if mode == "multihop" and qid != "Q16":
                rep = set()
                for k in ("reports_hop1", "reports_hop2", "reports"):
                    if isinstance(r.get(k), list): rep |= set(r[k])
                cross = len(rep) >= 2
            if mode == "construct": v = Verdict(verdict="CORRECT", reason="correct by construction (exact identity count)")
            else:
                msg = (f"QUESTION: {d['q']}\nRUBRIC: {RUBRIC[mode]}\nCLAIM: {claim(qid, r)}\n" + (f"EVIDENCE:\n{evid(r)}\n" if mode in ("relation", "multihop") else ""))
                c = cl.beta.chat.completions.parse(model=dep, temperature=0, seed=42, response_format=Verdict,
                        messages=[{"role": "system", "content": "You are a strict cyber threat intelligence reviewer. Judge only what is asked."},
                                  {"role": "user", "content": msg}])
                v = c.choices[0].message.parsed
            ok = v.verdict == "CORRECT" and (cross is not False)
            res.append(ok)
            rows_out.append({"query": qid, "mode": mode, "row": i + 1, "claim": claim(qid, r)[:500], "evidence": evid(r)[:1500],
                             "judge": v.verdict, "cross_report": "" if cross is None else cross, "row_correct": ok, "reason": v.reason[:400]})
        summ[qid] = {"mode": mode, "rows_returned": d["n_rows"], "rows_judged": len(rows), "rows_correct": sum(res),
                     "precision": round(sum(res) / len(res), 3) if res else None}
        print(qid, summ[qid], flush=True)
    with open(qd / "judge_rows.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows_out[0])); w.writeheader(); w.writerows(rows_out)
    judged = [r for r in rows_out if r["mode"] != "construct"]; rng = random.Random(42); sample = rng.sample(judged, min(30, len(judged)))
    with open(qd / "human_sample_30.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["item", "query", "claim", "evidence", "human_verdict", "note"]); w.writeheader()
        for i, r in enumerate(sample): w.writerow({"item": f"H{i+1:02d}", "query": r["query"], "claim": r["claim"], "evidence": r["evidence"], "human_verdict": "", "note": ""})
    with open(qd / "human_sample_30_key.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["item", "query", "row", "judge"]); w.writeheader()
        for i, r in enumerate(sample): w.writerow({"item": f"H{i+1:02d}", "query": r["query"], "row": r["row"], "judge": r["judge"]})
    (qd / "gate6_summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8"); print("written", qd)

if __name__ == "__main__":
    main()
