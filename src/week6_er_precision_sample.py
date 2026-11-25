"""Weeks 6–8 — blind human precision sample for ER merges that the alias-derived gold cannot score.

Population: FULL_LLM decisions on node pairs where at most one name carries a reference label.
Strata (seed 42): S1 embedding-score SAME_AS (40), S2 LLM SAME_AS (30), S3 LLM DISTINCT_FROM (30).
Outputs (outputs/week6/<tag>/precision_review/):
  review_100.csv  shuffled, blind (no stage/decision/score); column human_judgment to fill with SAME/DIFFERENT/UNSURE
  key_100.csv     item_id -> stratum, system decision, score (do not open before finishing the review)
"""
from __future__ import annotations
import argparse, random
from collections import defaultdict
from week6_er_common import ROOT, read_csv, write_csv

STRATA = [("S1_score_same", "score", "SAME_AS", 40), ("S2_llm_same", "llm", "SAME_AS", 30), ("S3_llm_different", "llm", "DISTINCT_FROM", 30)]

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tag", default="v5_2"); a = ap.parse_args()
    base = ROOT / "outputs/week6" / a.tag
    M = {m["mention_id"]: m for m in read_csv(base / "mentions.csv")}
    labelled = {M[r["mention_id"]]["norm"] for r in read_csv(base / "labels.csv")}
    dec = read_csv(base / "systems/FULL_LLM/decisions.csv")
    rng = random.Random(42); picked = []
    for name, stage, decision, n in STRATA:
        pool = sorted({(d["a"], d["b"], d["score"]) for d in dec if d["stage"] == stage and d["decision"] == decision
                       and ((d["a"].split("::", 1)[1] in labelled) + (d["b"].split("::", 1)[1] in labelled)) < 2})
        for x in rng.sample(pool, min(n, len(pool))): picked.append((name, decision, *x))
    need = {p[2] for p in picked} | {p[3] for p in picked}
    members = defaultdict(list)
    for r in read_csv(base / "node_members.csv"):
        if r["node"] in need: members[r["node"]].append(r["mention_id"])
    def ctx(node, k=2):
        out, seen = [], set()
        for mid in members[node]:
            m = M[mid]; t = " ".join(m["evidence_text"].split())[:300]
            if t and t not in seen: seen.add(t); out.append(f"[{m['report_id']}] {t}")
            if len(out) == k: break
        return out + [""] * (k - len(out))
    rng.shuffle(picked); review, key = [], []
    for i, (stratum, decision, na, nb, score) in enumerate(picked, 1):
        ca, cb = ctx(na), ctx(nb); iid = f"P{i:03d}"
        review.append({"item_id": iid, "family": na.split("::")[0], "name_a": na.split("::", 1)[1], "context_a1": ca[0], "context_a2": ca[1],
                       "name_b": nb.split("::", 1)[1], "context_b1": cb[0], "context_b2": cb[1], "human_judgment": "", "note": ""})
        key.append({"item_id": iid, "stratum": stratum, "system_decision": decision, "score": score, "a": na, "b": nb})
    out = base / "precision_review"; out.mkdir(exist_ok=True)
    write_csv(out / "review_100.csv", review, list(review[0])); write_csv(out / "key_100.csv", key, list(key[0]))
    print(len(review), "items ->", out)

if __name__ == "__main__":
    main()
