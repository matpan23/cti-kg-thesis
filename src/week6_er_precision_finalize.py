"""Weeks 6–8 — score the blind human precision sample (review_100.csv + key_100.csv).

Per stratum: share of pairs judged SAME by the human, with Wilson 95% CI. UNSURE items are reported and
excluded from the denominator (sensitivity: counted as DIFFERENT also reported).
 S1 embedding SAME_AS -> merge precision of the embedding stage on pairs the alias gold cannot score
 S2 LLM SAME_AS       -> merge precision of LLM adjudication
 S3 LLM DISTINCT_FROM -> share of true matches the LLM rejected (1 - negative predictive value)
Writes precision_review/precision_results.json.
"""
from __future__ import annotations
import argparse, json, math
from collections import defaultdict
from week6_er_common import ROOT, read_csv

def wilson(k, n, z=1.959964):
    if n == 0: return (None, None)
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (round((c - h) / d, 4), round((c + h) / d, 4))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tag", default="v5_2")
    ap.add_argument("--review", default="review_100_annotated.csv"); a = ap.parse_args()
    d = ROOT / "outputs/week6" / a.tag / "precision_review"
    rev = {r["item_id"]: r["human_judgment"].strip().upper() for r in read_csv(d / a.review)}
    bad = {k: v for k, v in rev.items() if v not in ("SAME", "DIFFERENT", "UNSURE")}
    if bad: raise SystemExit(f"{len(bad)} items without a valid judgment, e.g. {list(bad.items())[:5]}")
    st = defaultdict(lambda: {"SAME": 0, "DIFFERENT": 0, "UNSURE": 0})
    for k in read_csv(d / "key_100.csv"): st[k["stratum"]][rev[k["item_id"]]] += 1
    out = {}
    for s, c in sorted(st.items()):
        n = c["SAME"] + c["DIFFERENT"]
        out[s] = {**c, "same_rate": round(c["SAME"] / n, 4) if n else None, "wilson95": wilson(c["SAME"], n),
                  "same_rate_unsure_as_different": round(c["SAME"] / (n + c["UNSURE"]), 4)}
    (d / "precision_results.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))

if __name__ == "__main__":
    main()
