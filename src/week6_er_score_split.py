"""Weeks 6–8 — score any systems/<name>/assignments.csv on DEV / TEST / ALL (same split as the cascade).
Usage: python week6_er_score_split.py --systems GRAPHRAG_EXACT,GRAPHRAG_FUZZY,GRAPHRAG_SPACY
Writes systems/<name>/metrics.json with keys DEV, TEST, ALL (same layout as week6_er_decide.py)."""
from __future__ import annotations
import argparse, json
from week6_er_common import ROOT, read_csv, split_of
from week6_er_evaluate import evaluate

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tag", default="v5_2"); ap.add_argument("--systems", required=True); a = ap.parse_args()
    base = ROOT / "outputs/week6" / a.tag
    labels = {r["mention_id"]: r["reference_cluster_id"] for r in read_csv(base / "labels.csv")}
    lab_split = {s: {m: c for m, c in labels.items() if split_of(c) == s} for s in ("DEV", "TEST")}
    mby = {m["mention_id"]: m for m in read_csv(base / "mentions.csv")}
    for name in a.systems.split(","):
        asg = {r["mention_id"]: r["cluster_id"] for r in read_csv(base / "systems" / name / "assignments.csv")}
        res = {s: evaluate(asg, lab_split[s], mby) for s in ("DEV", "TEST")}; res["ALL"] = evaluate(asg, labels, mby)
        (base / "systems" / name / "metrics.json").write_text(json.dumps({"config": name, **res}, indent=1), encoding="utf-8")
        t = res["TEST"]
        print(name, "TEST b3", t["b3"], "ceaf", t["ceaf_e"]["f1"], "fm", t["false_merge_rate"], "xalias", t["cross_alias_recall"]["recall"],
              "xrep", t["cross_report_linking"]["strict_rate"], "trap", t["hard_negatives"]["violations"])

if __name__ == "__main__":
    main()
