"""Weeks 6–8 — ER evaluator (docs/WEEK6_ER_EVALUATION_SPEC.md). Stdlib only.

Input: assignments.csv (mention_id, cluster_id) produced by a resolver over ALL mentions;
labels.csv (evaluation only). Metrics are computed on the labeled subset.
"""
from __future__ import annotations
import argparse, json, math
from collections import Counter, defaultdict
from pathlib import Path
from week6_er_common import ROOT, REF, read_csv, norm_surface

def c2(n): return n * (n - 1) // 2

def prf(tp, pp, gp):
    p = tp / pp if pp else 0.0; r = tp / gp if gp else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(2*p*r/(p+r), 4) if p + r else 0.0}

def hungarian_max(w):
    """Maximum-weight assignment for a rectangular matrix (list of rows). Returns total weight."""
    n, m = len(w), (len(w[0]) if w else 0)
    if n == 0 or m == 0: return 0.0
    size = max(n, m); big = max(max(r) for r in w) if w else 0
    cost = [[big - (w[i][j] if i < n and j < m else 0) for j in range(size)] for i in range(size)]
    u = [0]*(size+1); v = [0]*(size+1); p = [0]*(size+1); way = [0]*(size+1)
    for i in range(1, size+1):
        p[0] = i; j0 = 0; minv = [math.inf]*(size+1); used = [False]*(size+1)
        while True:
            used[j0] = True; i0 = p[j0]; delta = math.inf; j1 = 0
            for j in range(1, size+1):
                if not used[j]:
                    cur = cost[i0-1][j-1] - u[i0] - v[j]
                    if cur < minv[j]: minv[j] = cur; way[j] = j0
                    if minv[j] < delta: delta = minv[j]; j1 = j
            for j in range(size+1):
                if used[j]: u[p[j]] += delta; v[j] -= delta
                else: minv[j] -= delta
            j0 = j1
            if p[j0] == 0: break
        while True:
            j1 = way[j0]; p[j0] = p[j1]; j0 = j1
            if j0 == 0: break
    total = 0.0
    for j in range(1, size+1):
        i = p[j]
        if i and i <= n and j <= m: total += w[i-1][j-1]
    return total

def evaluate(assign: dict, labels: dict, mentions: dict, ceaf_on: bool = True) -> dict:
    ids = [m for m in labels if m in assign]
    G = defaultdict(set); P = defaultdict(set); cell = Counter()
    for m in ids:
        g, p = labels[m], assign[m]; G[g].add(m); P[p].add(m); cell[(p, g)] += 1
    N = len(ids)
    tp = sum(c2(v) for v in cell.values()); pp = sum(c2(len(s)) for s in P.values()); gp = sum(c2(len(s)) for s in G.values())
    pair = prf(tp, pp, gp)
    # B3
    bp = sum(cell[(assign[m], labels[m])] / len(P[assign[m]]) for m in ids) / N
    br = sum(cell[(assign[m], labels[m])] / len(G[labels[m]]) for m in ids) / N
    b3 = {"precision": round(bp, 4), "recall": round(br, 4), "f1": round(2*bp*br/(bp+br), 4) if bp + br else 0.0}
    # MUC
    def muc(key, resp):
        num = den = 0
        for s in key.values():
            parts = len({resp_of[m] for m in s}) if False else None
        return None
    pof = {m: assign[m] for m in ids}; gof = {m: labels[m] for m in ids}
    mr_num = sum(len(s) - len({pof[m] for m in s}) for s in G.values()); mr_den = sum(len(s) - 1 for s in G.values())
    mp_num = sum(len(s) - len({gof[m] for m in s}) for s in P.values()); mp_den = sum(len(s) - 1 for s in P.values())
    muc = prf_ratio(mp_num, mp_den, mr_num, mr_den)
    # CEAF-e (phi4)
    gl, pl = list(G), list(P)
    pidx = {p: i for i, p in enumerate(pl)}
    rows = []
    for g in gl:
        row = [0.0]*len(pl)
        for p in {pof[m] for m in G[g]}:
            row[pidx[p]] = 2 * cell[(p, g)] / (len(G[g]) + len(P[p]))
        rows.append(row)
    # restrict columns to predicted clusters that touch some gold cluster (all do on labeled subset)
    phi = hungarian_max(rows) if ceaf_on and len(gl) * len(pl) <= 4_000_000 else float("nan")
    ceaf = {"precision": round(phi / len(pl), 4), "recall": round(phi / len(gl), 4)}
    ceaf["f1"] = round(2*ceaf["precision"]*ceaf["recall"]/(ceaf["precision"]+ceaf["recall"]), 4) if ceaf["precision"] + ceaf["recall"] else 0.0
    # ARI / NMI / purity
    sum_comb_c = tp; sum_a = gp; sum_b = pp; total = c2(N)
    exp = sum_a * sum_b / total if total else 0; mx = (sum_a + sum_b) / 2
    ari = (sum_comb_c - exp) / (mx - exp) if mx != exp else 1.0
    H = lambda cnts: -sum((c/N) * math.log(c/N) for c in cnts if c)
    I = sum((c/N) * math.log((c*N) / (len(P[p]) * len(G[g]))) for (p, g), c in cell.items())
    hg, hp = H([len(s) for s in G.values()]), H([len(s) for s in P.values()])
    nmi = 2*I/(hg+hp) if hg + hp else 1.0
    purity = sum(max(cell[(p, g)] for g in {gof[m] for m in P[p]}) for p in P) / N
    # cross-alias, cross-report positive pairs
    ca_tot = ca_hit = 0
    for g, s in G.items():
        grp = Counter((mentions[m]["norm"], mentions[m]["report_id"], pof[m]) for m in s)
        items = list(grp.items())
        for i in range(len(items)):
            (n1, r1, p1), k1 = items[i]
            for j in range(i+1, len(items)):
                (n2, r2, p2), k2 = items[j]
                if n1 != n2 and r1 != r2:
                    ca_tot += k1*k2; ca_hit += k1*k2 if p1 == p2 else 0
    # cross-report linking
    multi = [g for g, s in G.items() if len({mentions[m]["report_id"] for m in s}) >= 2]
    strict = sum(1 for g in multi if len({pof[m] for m in G[g]}) == 1)
    cr_tot = cr_hit = 0
    for g in multi:
        grp = Counter((mentions[m]["report_id"], pof[m]) for m in G[g]); items = list(grp.items())
        for i in range(len(items)):
            for j in range(i+1, len(items)):
                (r1, p1), k1 = items[i]; (r2, p2), k2 = items[j]
                if r1 != r2: cr_tot += k1*k2; cr_hit += k1*k2 if p1 == p2 else 0
    # hard negatives (trap cases)
    by_norm = defaultdict(set)
    for m in ids: by_norm[mentions[m]["norm"]].add(pof[m])
    traps = read_csv(REF / "trap_cases.csv"); att = viol = 0
    for t in traps:
        a, b = norm_surface(t["alias_a"]), norm_surface(t["alias_b"])
        if a in by_norm and b in by_norm:
            att += 1; viol += bool(by_norm[a] & by_norm[b])
    return {"labeled_mentions": N, "gold_clusters": len(G), "predicted_clusters_on_labeled": len(P),
            "pairwise": pair, "false_merge_rate": round(1 - pair["precision"], 4) if pp else 0.0,
            "missed_merge_rate": round(1 - pair["recall"], 4), "b3": b3, "muc": muc, "ceaf_e": ceaf,
            "ari": round(ari, 4), "nmi": round(nmi, 4), "purity": round(purity, 4),
            "cross_alias_recall": {"pairs": ca_tot, "merged": ca_hit, "recall": round(ca_hit/ca_tot, 4) if ca_tot else 0.0},
            "cross_report_linking": {"clusters_multi_report": len(multi), "strict_linked": strict,
                                     "strict_rate": round(strict/len(multi), 4) if multi else 0.0,
                                     "soft_pair_rate": round(cr_hit/cr_tot, 4) if cr_tot else 0.0},
            "hard_negatives": {"attested_trap_pairs": att, "violations": viol}}

def prf_ratio(pn, pd, rn, rd):
    p = pn / pd if pd else 0.0; r = rn / rd if rd else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(2*p*r/(p+r), 4) if p + r else 0.0}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="v5_2"); ap.add_argument("--system", required=True)
    a = ap.parse_args()
    base = ROOT / "outputs/week6" / a.tag
    mentions = {r["mention_id"]: r for r in read_csv(base / "mentions.csv")}
    labels = {r["mention_id"]: r["reference_cluster_id"] for r in read_csv(base / "labels.csv")}
    assign = {r["mention_id"]: r["cluster_id"] for r in read_csv(base / "systems" / a.system / "assignments.csv")}
    res = {"system": a.system, "tag": a.tag, **evaluate(assign, labels, mentions)}
    (base / "systems" / a.system / "metrics.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))

if __name__ == "__main__":
    main()
