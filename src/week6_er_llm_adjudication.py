"""Weeks 6–8 — ER cascade stage 6: constrained LLM adjudication of uncertain candidate pairs.

Pairs: candidates of EMB_GRAPH_T whose score (cos + BETA*graph_jacc) lies in
[tau-BAND, tau+BAND), tau = the DEV-selected threshold of EMB_GRAPH_T, excluding digit conflicts
and temporal vetoes. The model sees only the two names, their family and up to 3 evidence
sentences each from the corpus (no alias list, no external knowledge requested) and answers
SAME / DIFFERENT / UNSURE. UNSURE leaves the pair undecided (no merge, no cannot-link).
Same deployment as the extractor (gpt-4.1-mini), temperature 0, seed 42, structured output.
Output: outputs/week6/<tag>/llm_judgments.csv (resumable).
"""
from __future__ import annotations
import argparse, csv, json, os
from collections import defaultdict
from pathlib import Path
from typing import Literal
from pydantic import BaseModel
from week6_er_common import ROOT, read_csv
from week6_er_decide import BETA, MAX_GAP, BAND

class Judgment(BaseModel):
    judgment: Literal["SAME", "DIFFERENT", "UNSURE"]
    rationale: str

SYSTEM = """You decide whether two names extracted from cyber-threat-intelligence reports refer to the
same real-world entity (the same threat actor, malware family/tool or campaign).
Use ONLY the evidence sentences provided. Do not use outside knowledge of vendor naming or alias
lists. Answer SAME only if the evidence explicitly equates them (e.g. "X, also known as Y",
"X (Y)", "tracked as") or describes them so specifically that they cannot be different entities.
Answer DIFFERENT if the evidence shows distinct entities (e.g. one uses/deploys/is a variant of
the other, different actors, different families, a family vs. one of its components).
Answer UNSURE otherwise. Related is not the same. Prefer DIFFERENT or UNSURE over a wrong SAME."""

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tag", default="v5_2"); ap.add_argument("--max-pairs", type=int, default=2500)
    a = ap.parse_args()
    from dotenv import load_dotenv
    from openai import OpenAI
    load_dotenv(ROOT / ".env")
    base = ROOT / "outputs/week6" / a.tag
    tau = json.load(open(base / "systems/EMB_GRAPH_T/metrics.json"))["tau_selected_on_DEV"]
    C = read_csv(base / "candidates.csv")
    sel = []
    for c in C:
        if c["digit_conflict"] == "1" or int(c["year_gap"]) > MAX_GAP or c["squash_eq"] == "1" or float(c["str_ratio"]) >= 95: continue
        s = float(c["cos"]) + BETA * float(c["graph_jacc"])
        if tau - BAND <= s < tau + BAND: sel.append((abs(s - tau), c, s))
    sel = [x for x in sorted(sel, key=lambda x: x[0])][: a.max_pairs]
    need = {x[1]["a"] for x in sel} | {x[1]["b"] for x in sel}
    members = defaultdict(list)
    for r in read_csv(base / "node_members.csv"):
        if r["node"] in need: members[r["node"]].append(r["mention_id"])
    ev = {}
    wanted = {m for v in members.values() for m in v}
    for m in read_csv(base / "mentions.csv"):
        if m["mention_id"] in wanted: ev[m["mention_id"]] = m["evidence_text"]
    def ctx(node):
        seen, out = set(), []
        for mid in members[node]:
            t = ev.get(mid, "")
            if t and t not in seen: seen.add(t); out.append(t[:350])
            if len(out) == 3: break
        return out
    outp = base / "llm_judgments.csv"
    done = {(r["a"], r["b"]) for r in read_csv(outp)} if outp.is_file() else set()
    ep = os.environ["AZURE_OPENAI_ENDPOINT"].rstrip("/")
    client = OpenAI(base_url=f"{ep}/openai/v1/", api_key=os.environ["AZURE_OPENAI_API_KEY"], max_retries=5)
    dep = os.environ["AZURE_OPENAI_DEPLOYMENT"]
    new = not outp.is_file()
    with open(outp, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["a", "b", "score", "judgment", "rationale", "tau", "model"])
        if new: w.writeheader()
        for k, (_, c, s) in enumerate(sel):
            if (c["a"], c["b"]) in done: continue
            fam = c["family"].lower()
            msg = (f"Entity type family: {fam}\n\nNAME A: {c['a'].split('::',1)[1]}\nEvidence A:\n- " + "\n- ".join(ctx(c["a"])) +
                   f"\n\nNAME B: {c['b'].split('::',1)[1]}\nEvidence B:\n- " + "\n- ".join(ctx(c["b"])))
            r = client.beta.chat.completions.parse(model=dep, temperature=0, seed=42, response_format=Judgment,
                    messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": msg}])
            j = r.choices[0].message.parsed
            w.writerow({"a": c["a"], "b": c["b"], "score": round(s, 4), "judgment": j.judgment, "rationale": j.rationale[:300], "tau": tau, "model": dep}); f.flush()
            if k % 50 == 0: print(f"{k}/{len(sel)}", flush=True)
    print("done", len(sel))

if __name__ == "__main__":
    main()
