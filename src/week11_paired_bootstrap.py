"""Week 11 — paired bootstrap over Gold25 reports for the difference A − B in micro F1 (A1/A4, eval spec v2.1 §7, §9).
Relations: per_report_metrics.csv (tp, pred, gold per criterion). Entities: *_matches.csv / *_errors.csv per report.
Usage: python src/week11_paired_bootstrap.py --a THESIS_PIPELINE_V6_1_OS_DEDUP --b A4_LLAMA33_70B_DEDUP --out outputs/week11/a4/bootstrap_v61_vs_llama.json
"""
from __future__ import annotations
import argparse, csv, json, random
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "outputs/week5/gold25-v2_1/results"
csv.field_size_limit(1 << 30)

def per_report(sys):
    d = RES / f"{sys}__A_OR_B"; out = defaultdict(dict)
    for r in csv.DictReader(open(d / "per_report_metrics.csv", encoding="utf-8-sig")):
        for c in ("pair", "exact", "partial", "strict"):
            out[r["report_id"]][f"relation_{c}"] = (int(r[f"{c}_tp"]), int(r["pred_relations"]), int(r["gold_units"]))
    for c in ("exact", "partial"):
        tp, fp, fn = defaultdict(int), defaultdict(int), defaultdict(int)
        for r in csv.DictReader(open(d / f"entity_{c}_matches.csv", encoding="utf-8-sig")): tp[r["report_id"]] += 1
        for r in csv.DictReader(open(d / f"entity_{c}_errors.csv", encoding="utf-8-sig")):
            (fp if r["error_type"] == "FP" else fn)[r["report_id"]] += 1
        for rid in set(tp) | set(fp) | set(fn) | set(out):
            out[rid][f"entity_{c}"] = (tp[rid], tp[rid] + fp[rid], tp[rid] + fn[rid])
    return out

def f1(rows):
    tp = sum(x[0] for x in rows); p = sum(x[1] for x in rows); g = sum(x[2] for x in rows)
    return 0.0 if tp == 0 else 2 * tp / (p + g)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--a", required=True); ap.add_argument("--b", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--draws", type=int, default=2000); a = ap.parse_args()
    A, B = per_report(a.a), per_report(a.b); reps = sorted(set(A) & set(B)); rng = random.Random(42); res = {}
    for m in ("entity_exact", "entity_partial", "relation_pair", "relation_exact", "relation_partial", "relation_strict"):
        ga = [A[r].get(m, (0, 0, 0)) for r in reps]; gb = [B[r].get(m, (0, 0, 0)) for r in reps]
        obs = f1(ga) - f1(gb); ds = []
        for _ in range(a.draws):
            s = [rng.randrange(len(reps)) for _ in reps]; ds.append(f1([ga[i] for i in s]) - f1([gb[i] for i in s]))
        ds.sort()
        res[m] = {"f1_a": round(f1(ga), 3), "f1_b": round(f1(gb), 3), "diff_a_minus_b": round(obs, 3),
                  "ci95": [round(ds[int(.025 * len(ds))], 3), round(ds[int(.975 * len(ds)) - 1], 3)]}
    o = {"a": a.a, "b": a.b, "reports": len(reps), "draws": a.draws, "seed": 42, "metrics": res}
    p = ROOT / a.out; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(o, indent=1), encoding="utf-8"); print(json.dumps(o, indent=1))

if __name__ == "__main__":
    main()
