"""Week 11 — retrieval comparison on the 70-question QA set (eval spec v2.1 §11, amendment Q). No API calls.
VECTOR (chunk embeddings) vs GRAPH (layer 3 v6.1 conservative, entity linking + one hop) vs HYBRID (RRF, k=60).
Usage: python src/week11_qa_retrieval.py   (add --link-only to print the entity linking without computing metrics)
Outputs: outputs/week11/qa/retrieval_results.json, retrieval_per_question.csv
"""
from __future__ import annotations
import argparse, csv, json, math, random, re
from collections import defaultdict
from pathlib import Path
import numpy as np
from week6_er_common import norm_surface

ROOT = Path(__file__).resolve().parents[1]
QA = ROOT / "outputs/week11/qa"; L3 = ROOT / "outputs/week9/layer3_v6_1_conservative"
csv.field_size_limit(1 << 30)
rcsv = lambda p: list(csv.DictReader(open(p, encoding="utf-8-sig", newline="")))
rep_of = lambda cid: cid.rsplit("::chunk-", 1)[0]

def year_of(d):
    m = re.search(r"(19|20)\d{2}", d or ""); return m.group(0) if m else ""

def load():
    cids = (ROOT / "outputs/week10/chunk_ids.txt").read_text(encoding="utf-8").split("\n")
    C = np.load(ROOT / "outputs/week10/chunk_embeddings_1024.npy").astype(np.float32); C /= np.linalg.norm(C, axis=1, keepdims=True)
    Q = [json.loads(l) for l in open(QA / "qa_set_final.jsonl", encoding="utf-8") if l.strip()]
    QE = np.load(QA / "question_embeddings_1024.npy").astype(np.float32); QE /= np.linalg.norm(QE, axis=1, keepdims=True)
    man = {r["report_id"]: r for r in rcsv(ROOT / "outputs/week2/chunking_v1/document_manifest.csv")}
    ce = {r["canonical_id"]: r for r in rcsv(L3 / "canonical_entities.csv")}
    names = defaultdict(set)
    for r in rcsv(L3 / "name_groups.csv"): names[r["name_key"]].add(r["canonical_id"])
    c2ch = defaultdict(set); ch2c = defaultdict(set)
    for r in rcsv(L3 / "resolves_to.csv"):
        ch = r["mention_id"].split("::ENTITY::")[0]; c2ch[r["canonical_id"]].add(ch); ch2c[ch].add(r["canonical_id"])
    nb = defaultdict(set)
    for r in rcsv(L3 / "observed_relations.csv"):
        if r["src"] != r["dst"]: nb[r["src"]].add(r["dst"]); nb[r["dst"]].add(r["src"])
    return cids, C, Q, QE, man, ce, names, c2ch, ch2c, nb

def link(text, names):
    toks = [t.rstrip("?!") for t in text.split()]; found = []   # sentence-final ? / ! are not part of names
    for n in range(min(8, len(toks)), 0, -1):
        for i in range(len(toks) - n + 1):
            k = norm_surface(" ".join(toks[i:i + n]))
            k2 = k[:-2] if k.endswith("'s") or k.endswith("’s") else k
            for kk in (k, k2):
                if len(kk) >= 3 and kk in names:
                    found.append((i, i + n, kk)); break
    found.sort(key=lambda x: -(x[1] - x[0])); used = set(); keys = []
    for a, b, k in found:
        if not used & set(range(a, b)): used |= set(range(a, b)); keys.append(k)
    return keys

def rrf(*lists, k=60):
    s = defaultdict(float)
    for L in lists:
        for r, x in enumerate(L): s[x] += 1 / (k + r + 1)
    return [x for x, _ in sorted(s.items(), key=lambda t: -t[1])]

def m_chunk(rank, rel, multihop):
    R = set(rel); pos = [i for i, x in enumerate(rank) if x in R]
    out = {"R@5": len(R & set(rank[:5])) / len(R), "R@10": len(R & set(rank[:10])) / len(R), "MRR": 1 / (pos[0] + 1) if pos else 0.0}
    if multihop: out["all@10"] = float(R <= set(rank[:10]))
    return out

def m_report(rank, rel):
    R = set(rel); hits = [1 if x in R else 0 for x in rank]
    dcg = sum(h / math.log2(i + 2) for i, h in enumerate(hits[:10])); idcg = sum(1 / math.log2(i + 2) for i in range(min(10, len(R))))
    ap, h = 0.0, 0
    for i, x in enumerate(hits):
        if x: h += 1; ap += h / (i + 1)
    return {"nDCG@10": dcg / idcg if idcg else 0.0, "P@10": sum(hits[:10]) / 10, "MAP": ap / len(R) if R else 0.0}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--link-only", action="store_true"); a = ap.parse_args()
    cids, C, Q, QE, man, ce, names, c2ch, ch2c, nb = load()
    reps = sorted({rep_of(c) for c in cids}); N = len(reps); idx = {c: i for i, c in enumerate(cids)}
    idf = lambda e: math.log(N / max(1, int(ce[e]["n_reports"]) if e in ce else 1))
    rep_chunks = defaultdict(list)
    for i, c in enumerate(cids): rep_chunks[rep_of(c)].append(i)
    RM = {r: C[ix].mean(0) for r, ix in rep_chunks.items()}; RM = {r: v / np.linalg.norm(v) for r, v in RM.items()}
    year = {r: year_of(man.get(r, {}).get("date", "")) for r in reps}
    rows, per = [], defaultdict(lambda: defaultdict(list))
    for qi, q in enumerate(Q):
        cat = q["category"]; keys = link(q["question_nl"], names); E = sorted({e for k in keys for e in names[k]})
        if a.link_only:
            print(q["id"], "|", q["question_nl"][:90], "| linked:", keys[:8]); continue
        if cat == "cross_report":
            qr = q["query_report"]; cand = [r for r in reps if r != qr]
            vrank = sorted(cand, key=lambda r: -float(RM[r] @ RM[qr]))
            qE = {e for ch in [cids[i] for i in rep_chunks[qr]] for e in ch2c.get(ch, ())}
            sc = defaultdict(float)
            for e in qE:
                for r in {rep_of(ch) for ch in c2ch[e]}:
                    if r != qr: sc[r] += idf(e)
            grank = [r for r, _ in sorted(sc.items(), key=lambda t: (-t[1], t[0]))]
            E = sorted(qE)
        elif q["level"] == "chunk":
            s = QE[qi] @ C.T; vrank = [cids[i] for i in np.argsort(-s)[:1000]]
            sc = defaultdict(float)
            for e in E:
                w = idf(e)
                for ch in c2ch[e]: sc[ch] += w
                for n in nb[e]:
                    wn = 0.5 * idf(n)
                    for ch in c2ch[n]: sc[ch] += wn
            grank = [c for c, _ in sorted(sc.items(), key=lambda t: (-t[1], idx[t[0]]))][:1000]
        else:
            s = QE[qi] @ C.T; best = defaultdict(lambda: -9.0)
            for i, v in enumerate(s):
                r = rep_of(cids[i]); best[r] = max(best[r], float(v))
            ok = (lambda r: year[r] == q["year"]) if cat == "temporal" else (lambda r: True)
            vrank = [r for r in sorted(best, key=lambda r: -best[r]) if ok(r)]
            sc = defaultdict(float)
            for e in E:
                for r in {rep_of(ch) for ch in c2ch[e]}: sc[r] += idf(e)
                for n in nb[e]:
                    for r in {rep_of(ch) for ch in c2ch[n]}: sc[r] += 0.5 * idf(n)
            grank = [r for r, _ in sorted(sc.items(), key=lambda t: (-t[1], t[0])) if ok(r)]
        hrank = rrf(vrank, grank)
        for name, rk in (("VECTOR", vrank), ("GRAPH", grank), ("HYBRID", hrank)):
            m = m_chunk(rk, q["relevant"], cat == "local_multihop") if q["level"] == "chunk" else m_report(rk, q["relevant"])
            for k, v in m.items(): per[cat][(name, k)].append(v)
            rows.append({"id": q["id"], "category": cat, "system": name, **{k: round(v, 4) for k, v in m.items()},
                         "linked_keys": " | ".join(keys[:10]), "n_linked_entities": len(E), "returned": len(rk)})
    if a.link_only: return
    rng = random.Random(42); res = {"per_category": {}, "bootstrap": {}}
    for cat, d in per.items():
        res["per_category"][cat] = {f"{s}:{k}": round(sum(v) / len(v), 3) for (s, k), v in sorted(d.items())}
        key = "R@10" if cat in ("exact", "local_multihop") else "nDCG@10"; base = d[("VECTOR", key)]; n = len(base)
        for other in ("GRAPH", "HYBRID"):
            o = d[(other, key)]; diffs = []
            for _ in range(2000):
                ix = [rng.randrange(n) for _ in range(n)]; diffs.append(sum(o[i] - base[i] for i in ix) / n)
            diffs.sort()
            res["bootstrap"][f"{cat}:{other}-VECTOR:{key}"] = {"diff": round(sum(o[i] - base[i] for i in range(n)) / n, 3),
                                                              "ci95": [round(diffs[50], 3), round(diffs[1949], 3)], "n": n}
    res["linking"] = {"questions_with_no_linked_entity": sum(1 for r in rows if r["system"] == "GRAPH" and r["n_linked_entities"] == 0)}
    (QA / "retrieval_results.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    with open(QA / "retrieval_per_question.csv", "w", encoding="utf-8", newline="") as f:
        fields = sorted({k for r in rows for k in r}, key=lambda k: list(rows[0]).index(k) if k in rows[0] else 99)
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)
    print(json.dumps(res, indent=1))

if __name__ == "__main__":
    main()
