"""Entity types, stability (eval spec v2.1 §10): 3 bootstrap subsets of reports (seeds 1,2,3), same head rule.
Writes outputs/week11/types/boot_s{seed}/order.csv and extra_keys.csv (keys to define that are not in the full head).
Usage: python src/week11_types_bootstrap_prepare.py
"""
from __future__ import annotations
import json, random
from collections import Counter, defaultdict
from week11_types_common import OUT, rcsv, wcsv, head_of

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
            if k not in defined:
                if k not in ex: raise SystemExit(f"no examples for {k!r} (outside top 1200)")
                extra[k] = ex[k]
        summ[f"s{s}"] = {**m, "distinct_reports_in_sample": len(set(sample))}
    wcsv(OUT / "extra_keys.csv", list(extra.values()) or [], list(next(iter(ex.values())).keys()))
    summ["extra_keys_to_define"] = len(extra)
    (OUT / "bootstrap_prepare.json").write_text(json.dumps(summ, indent=1), encoding="utf-8"); print(json.dumps(summ, indent=1))

if __name__ == "__main__":
    main()
