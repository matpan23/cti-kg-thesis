"""ER — split the TEST pairwise false merges by the stage that introduced them (engineer request, 2026-11-25).

A false merge = two TEST-labelled mentions with different reference clusters in the same predicted cluster. Each one
is attributed to the cheapest configuration that already makes it:
  string        already false-merged by STRING (exact/normalised string identity);
  in_text_alias false-merged by ALIAS_TEXT but not by STRING -> the union rests on an alias written in a report
                and rejected by the MITRE/Malpedia lists (attribution disagreement);
  rest          introduced by embeddings / graph / temporal / LLM stages (only for configs beyond ALIAS_TEXT).
Output: outputs/week6/<tag>/false_merge_split.json
"""
import argparse, json
from collections import defaultdict
from itertools import combinations
from week6_er_common import ROOT, read_csv, split_of

def fm_pairs(asg, lab):
    cl = defaultdict(list)
    for m, c in lab.items(): cl[asg[m]].append(m)
    out = set()
    for ms in cl.values():
        for a, b in combinations(sorted(ms), 2):
            if lab[a] != lab[b]: out.add((a, b))
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tag", default="v6_1"); a = ap.parse_args()
    base = ROOT / "outputs/week6" / a.tag
    lab = {r["mention_id"]: r["reference_cluster_id"] for r in read_csv(base / "labels.csv") if split_of(r["reference_cluster_id"]) == "TEST"}
    A = lambda s: {r["mention_id"]: r["cluster_id"] for r in read_csv(base / "systems" / s / "assignments.csv")}
    S, T = fm_pairs(A("STRING"), lab), fm_pairs(A("ALIAS_TEXT"), lab)
    res = {}
    for cfg in ("ALIAS_TEXT", "EMB_GRAPH", "FULL_LLM"):
        X = fm_pairs(A(cfg), lab); n = len(X)
        parts = {"string": len(X & S), "in_text_alias": len((X & T) - S), "rest": len(X - T - S)}
        clusters = defaultdict(int)
        for p in (X & T) - S: clusters[tuple(sorted((lab[p[0]], lab[p[1]])))] += 1
        res[cfg] = {"false_merge_pairs": n, **parts, "share": {k: round(v / n, 3) if n else 0 for k, v in parts.items()},
                    "top_alias_disagreements": sorted(([list(k), v] for k, v in clusters.items()), key=lambda x: -x[1])[:8]}
    (base / "false_merge_split.json").write_text(json.dumps(res, indent=1), encoding="utf-8"); print(json.dumps(res, indent=1))

if __name__ == "__main__":
    main()
