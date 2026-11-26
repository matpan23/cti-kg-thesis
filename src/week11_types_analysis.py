"""Entity types, offline analysis (eval spec v2.1 §10). No API calls.
  metrics     step 5: compression raw -> key -> canonical, shared-unit share, units for 80/90% coverage
  sample      blind fusion-precision sheet: 100 fused key pairs + 50 nearby non-fused (seed 42)
  finalize    fusion precision (Wilson 95% CI) and missed-fusion rate from the annotated sheet
  stability   bootstrap subsets vs full run: types per subset, pairwise co-assignment P/R/F1, ARI
Usage: python src/week11_types_analysis.py metrics|sample|stability
       python src/week11_types_analysis.py finalize --annotated outputs/week11/types/fusion_sample_annotated.csv
"""
from __future__ import annotations
import argparse, json, math, random
from collections import Counter, defaultdict
from itertools import combinations
import numpy as np
from week11_types_common import OUT, rcsv, wcsv

def wilson(k, n, z=1.96):
    if n == 0: return [None, None]
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(c - h, 3), round(c + h, 3)]

def cover_units(counts, ths=(0.8, 0.9)):
    v = sorted(counts, reverse=True); tot = sum(v); out = {}; cum = 0; i = 0
    for th in ths:
        while cum / tot < th: cum += v[i]; i += 1
        out[f"units_for_{int(th*100)}pct"] = i
    return out

def load_full():
    k2c = {r["norm_key"]: r["canonical_id"] for r in rcsv(OUT / "full/key_to_canonical.csv")}
    reg = {r["canonical_id"]: r for r in rcsv(OUT / "full/canonical_register.csv")}
    return k2c, reg

def metrics():
    tn = rcsv(OUT / "type_normalized.csv"); cov = rcsv(OUT / "coverage_by_norm_key.csv"); k2c, reg = load_full()
    kn = {r["norm_key"]: int(r["n_mentions"]) for r in cov}; tot = sum(kn.values())
    raws_per_key = Counter(r["norm_key"] for r in tn)
    unit = lambda k: k2c.get(k, "TAIL::" + k)          # tail keys stay self-canonical
    cn = Counter(); keys_per_unit = Counter(); raws_per_unit = Counter()
    for k, n in kn.items(): u = unit(k); cn[u] += n; keys_per_unit[u] += 1; raws_per_unit[u] += raws_per_key[k]
    head = set(k2c); head_m = sum(kn[k] for k in head)
    m = {"mentions": tot, "raw_types": len(tn), "norm_keys": len(kn), "head_keys": len(head), "head_canonical_types": len(reg),
         "head_mentions_share": round(head_m / tot, 4), "units_total": len(cn),
         "L1_raw_to_key": {"compression": round(len(tn) / len(kn), 3),
                           "mentions_on_shared_key": round(sum(kn[k] for k in kn if raws_per_key[k] >= 2) / tot, 4), **cover_units(list(kn.values()))},
         "L2_key_to_canonical_head": {"compression": round(len(head) / len(reg), 3),
                                      "head_mentions_on_shared_canonical": round(sum(cn[c] for c in reg if keys_per_unit[c] >= 2) / head_m, 4),
                                      "canonical_with_2plus_keys": sum(1 for c in reg if keys_per_unit[c] >= 2)},
         "L3_raw_to_canonical": {"compression": round(len(tn) / len(cn), 3),
                                 "mentions_on_shared_unit": round(sum(cn[u] for u in cn if raws_per_unit[u] >= 2) / tot, 4), **cover_units(list(cn.values()))},
         "top_canonical_types": [{"canonical_id": c, "name": reg[c]["canonical_name"], "mentions": cn[c], "keys": reg[c]["member_keys"][:200]}
                                 for c in sorted(reg, key=lambda c: -cn[c])[:40]]}
    (OUT / "metrics_step5.json").write_text(json.dumps(m, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in m.items() if k != "top_canonical_types"}, indent=1))
    for t in m["top_canonical_types"][:25]: print(t["mentions"], t["name"], "|", t["keys"][:110])

def examples():
    ex = {}
    for r in rcsv(OUT / "key_examples_top1200.csv"):
        e = json.loads(r["examples_json"])[:2]
        ex[r["norm_key"]] = " || ".join(f"{x['surface']} — {x['evidence'][:160]}" for x in e)
    return ex

def sample():
    k2c, reg = load_full(); ex = examples(); rng = random.Random(42)
    by = defaultdict(list)
    for k, c in k2c.items(): by[c].append(k)
    fused = sorted((a, b) for ks in by.values() for a, b in combinations(sorted(ks), 2))
    fs = rng.sample(fused, min(100, len(fused)))
    z = np.load(OUT / "definition_embeddings.npz", allow_pickle=True); E = dict(zip(list(z["keys"]), list(z["vecs"])))
    keys = sorted(k for k in k2c if k in E); V = np.stack([E[k] for k in keys]); V /= np.linalg.norm(V, axis=1, keepdims=True)
    S = V @ V.T; iu = np.triu_indices(len(keys), 1); order = np.argsort(-S[iu]); near = []
    for j in order:
        a, b = keys[iu[0][j]], keys[iu[1][j]]
        if k2c[a] != k2c[b]: near.append((a, b, float(S[iu[0][j], iu[1][j]])))
        if len(near) >= 50: break
    items = [("FUSED", a, b, None) for a, b in fs] + [("NEAR_NONFUSED", a, b, s) for a, b, s in near]; rng.shuffle(items)
    sheet, key = [], []
    for i, (kind, a, b, s) in enumerate(items):
        if rng.random() < 0.5: a, b = b, a
        sheet.append({"item": f"P{i+1:03d}", "type_a": a, "examples_a": ex.get(a, ""), "type_b": b, "examples_b": ex.get(b, ""), "label": "", "note": ""})
        key.append({"item": f"P{i+1:03d}", "kind": kind, "type_a": a, "type_b": b, "canonical_a": k2c[a], "canonical_b": k2c[b], "cosine": "" if s is None else round(s, 4)})
    wcsv(OUT / "fusion_sample_blind.csv", sheet); wcsv(OUT / "fusion_sample_key_PRIVATE.csv", key)
    print(json.dumps({"fused_pairs_available": len(fused), "fused_sampled": len(fs), "near_nonfused": len(near), "items": len(items)}))

def finalize(path):
    ann = {r["item"]: r["label"].strip().upper() for r in rcsv(path)}; key = rcsv(OUT / "fusion_sample_key_PRIVATE.csv")
    bad = [i for i, l in ann.items() if l not in ("SAME", "DIFFERENT")]
    if bad: raise SystemExit(f"unlabelled/invalid items: {bad[:10]}")
    f = [ann[r["item"]] for r in key if r["kind"] == "FUSED"]; n = [ann[r["item"]] for r in key if r["kind"] == "NEAR_NONFUSED"]
    out = {"fusion_precision": round(f.count("SAME") / len(f), 3), "fusion_precision_wilson95": wilson(f.count("SAME"), len(f)), "n_fused": len(f),
           "missed_fusion_rate_near_nonfused": round(n.count("SAME") / len(n), 3), "missed_fusion_wilson95": wilson(n.count("SAME"), len(n)), "n_near": len(n),
           "target": 0.85, "meets_target": f.count("SAME") / len(f) >= 0.85, "annotator": "single human (Matteo), no kappa"}
    (OUT / "fusion_precision.json").write_text(json.dumps(out, indent=1), encoding="utf-8"); print(json.dumps(out, indent=1))

def ari(lab_a, lab_b):
    n = len(lab_a); cont = Counter(zip(lab_a, lab_b)); a = Counter(lab_a); b = Counter(lab_b)
    c2 = lambda x: x * (x - 1) / 2
    s = sum(c2(v) for v in cont.values()); sa = sum(c2(v) for v in a.values()); sb = sum(c2(v) for v in b.values()); e = sa * sb / c2(n)
    return round((s - e) / ((sa + sb) / 2 - e), 4) if (sa + sb) / 2 != e else None

def stability():
    full = {r["norm_key"]: r["canonical_id"] for r in rcsv(OUT / "full/key_to_canonical.csv")}; out = {}
    for s in (1, 2, 3):
        p = OUT / f"boot_s{s}/key_to_canonical.csv"
        if not p.is_file(): out[f"s{s}"] = "missing"; continue
        b = {r["norm_key"]: r["canonical_id"] for r in rcsv(p)}; shared = sorted(set(full) & set(b))
        tp = fp = fn = 0
        for x, y in combinations(shared, 2):
            sf, sb = full[x] == full[y], b[x] == b[y]; tp += sf and sb; fp += sb and not sf; fn += sf and not sb
        P = tp / (tp + fp) if tp + fp else None; R = tp / (tp + fn) if tp + fn else None
        out[f"s{s}"] = {"head_keys": len(b), "canonical_types": len(set(b.values())), "shared_keys_with_full": len(shared),
                        "pairwise_precision_vs_full": None if P is None else round(P, 3), "pairwise_recall_vs_full": None if R is None else round(R, 3),
                        "pairwise_f1": None if not (P and R) else round(2 * P * R / (P + R), 3),
                        "ari_vs_full": ari([full[k] for k in shared], [b[k] for k in shared])}
    out["full"] = {"head_keys": len(full), "canonical_types": len(set(full.values()))}
    (OUT / "stability.json").write_text(json.dumps(out, indent=1), encoding="utf-8"); print(json.dumps(out, indent=1))

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["metrics", "sample", "finalize", "stability"]); ap.add_argument("--annotated", default="")
    a = ap.parse_args()
    {"metrics": metrics, "sample": sample, "stability": stability}.get(a.cmd, lambda: finalize(a.annotated))()
