"""Entity types, stability (eval spec v2.1 §10): 3 bootstrap subsets of reports (seeds 1,2,3), same head rule.
Writes outputs/week11/types/boot_s{seed}/order.csv and extra_keys.csv (keys to define that are not in the full head).
Usage: python src/week11_types_bootstrap_prepare.py
"""
from __future__ import annotations
import json, random
from collections import Counter, defaultdict
from week11_types_common import OUT, MENTIONS, rcsv, wcsv, head_of

def fill_missing_examples(extra):
    """Keys outside the full top-1200: take 3 examples (distinct reports and surfaces) straight from the mentions,
    with the same format and rule as week11_types_step01_2.py."""
    miss = {k for k, v in extra.items() if v is None}
    if not miss: return
    raw2key = {r["type_raw"]: r["norm_key"] for r in rcsv(OUT / "type_normalized.csv")}
    cov = {r["norm_key"]: r for r in rcsv(OUT / "coverage_by_norm_key.csv")}
    exs = defaultdict(list)
    for r in rcsv(MENTIONS):
        k = raw2key.get(" ".join(str(r["semantic_type"]).split()))
        if k in miss and len(exs[k]) < 3 and all(e["report_id"] != r["report_id"] and e["surface"].casefold() != r["surface_form"].casefold() for e in exs[k]):
            exs[k].append({"report_id": r["report_id"], "surface": r["surface_form"], "evidence": " ".join(r["evidence_text_original"].split())[:300],
                           "type_raw": " ".join(str(r["semantic_type"]).split())})
    for k in miss:
        c = cov[k]
        extra[k] = {"rank": c["rank"], "norm_key": k, "n_mentions": c["n_mentions"], "n_reports": c["n_reports"],
                    "raw_types_top": "", "examples_json": json.dumps(exs[k], ensure_ascii=False)}
    print("examples taken from mentions for", len(miss), "keys outside the top 1200", flush=True)

def main():
    pr = rcsv(OUT / "per_report_counts.csv"); by = defaultdict(list)
    for r in pr: by[r["report_id"]].append((r["norm_key"], int(r["n"])))
    reps = sorted(by); defined = {r["norm_key"] for r in rcsv(OUT / "head_norm_keys.csv")}
    ex = {r["norm_key"]: r for r in rcsv(OUT / "key_examples_top1200.csv")}; extra = {}; summ = {}
    for s in (1, 2, 3):
        rng = random.Random(s); sample = [rng.choice(reps) for _ in reps]; cnt = Counter()
        for rid in sample:
            for k, n in by[rid]: cnt[k] += n
        order, head, m = head_of(cnt)
        wcsv(OUT / f"boot_s{s}/order.csv", [{"rank": i + 1, "norm_key": k, "n_mentions": cnt[k]} for i, k in enumerate(head)])
        for k in head:
            if k not in defined: extra[k] = ex.get(k)
        summ[f"s{s}"] = {**m, "distinct_reports_in_sample": len(set(sample))}
    fill_missing_examples(extra)
    wcsv(OUT / "extra_keys.csv", list(extra.values()) or [], list(next(iter(ex.values())).keys()))
    summ["extra_keys_to_define"] = len(extra)
    (OUT / "bootstrap_prepare.json").write_text(json.dumps(summ, indent=1), encoding="utf-8"); print(json.dumps(summ, indent=1))

if __name__ == "__main__":
    main()
