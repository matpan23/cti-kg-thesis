"""Week 10 — report correlation: given a report, rank the other 987 reports (RQ4).

Methods (all unsupervised, no reference list used as input):
  TEXT_TFIDF / TEXT_BM25   lexical "more like this" on the report text (chunks.jsonl), top-300 query terms.
  NAMES_EXACT              shared entity names without entity resolution (EXACT system).
  KG_CONSERVATIVE          shared canonical entities, layer 3 conservative policy (ALIAS_TEXT clusters).
  KG_PROTOCOL              shared canonical entities, layer 3 protocol policy (FULL_LLM clusters).
  HYBRID_RRF               reciprocal rank fusion (k=60, standard value, not tuned) of TEXT_BM25 and KG_PROTOCOL.
  Entity methods use ACTOR / MALWARE / CAMPAIGN canonical entities and IoCs (system families), cosine of
  binary idf-weighted vectors.
Ground truths (evaluation side only):
  CAMPAIGN_FOLDER (primary)  CyberMonitor reports in the same campaign folder of the source collection
                             (24 folders, 54 reports); independent of the system and of the alias lists.
  SHARED_ACTOR (broad)       reports whose mentions match the same MITRE/Malpedia actor cluster
                             (labels.csv). Biased toward name-based methods: reported as secondary.
Metrics: P@1, P@5, P@10, R@10, MAP, MRR over queries with >= 1 relevant report.
Output: outputs/week10/<tag>/report_correlation_metrics.json and per-query ranks csv.
"""
from __future__ import annotations
import argparse, json, math, re
from collections import Counter, defaultdict
from week6_er_common import ROOT, read_csv, write_csv, family_of

ENT_FAM = ("ACTOR", "MALWARE", "CAMPAIGN")
TOK = re.compile(r"[a-z][a-z0-9_\-\.]{1,40}")

def cm_folders():
    idx = {r["SHA-1"]: r for r in read_csv(ROOT / "corpus/source/cybermonitor/metadata/index.csv")}
    fold = defaultdict(set)
    for r in read_csv(ROOT / "outputs/week2/chunking_v1/document_manifest.csv"):
        if r["collection"] != "cybermonitor": continue
        x = idx.get(r["report_id"].split(":", 1)[1])
        if x: fold[x["Download URL"].split("/master/")[1].rsplit("/", 1)[0]].add(r["report_id"])
    rel = {}
    for f, rs in fold.items():
        if len(rs) > 1:
            for q in rs: rel[q] = rs - {q}
    return rel

def shared_actor(base, M):
    rep_of = {m["mention_id"]: m["report_id"] for m in M}
    cl = defaultdict(set)
    for r in read_csv(base / "labels.csv"): cl[r["reference_cluster_id"]].add(rep_of[r["mention_id"]])
    by_rep = defaultdict(set)
    for c, rs in cl.items():
        for q in rs: by_rep[q] |= rs - {q}
    return {q: v for q, v in by_rep.items() if v}

def cosine_rank(vecs, reports):
    """vecs: report -> {feature: weight}. Returns function q -> ranked list of (report, score)."""
    norm = {r: math.sqrt(sum(w * w for w in v.values())) or 1.0 for r, v in vecs.items()}
    post = defaultdict(list)
    for r, v in vecs.items():
        for f, w in v.items(): post[f].append((r, w))
    def rank(q):
        acc = Counter()
        for f, w in vecs.get(q, {}).items():
            for r, w2 in post[f]:
                if r != q: acc[r] += w * w2
        sc = {r: s / (norm[q] * norm[r]) for r, s in acc.items()}
        return sorted(sc.items(), key=lambda x: (-x[1], x[0]))
    return rank

def entity_vectors(M, asg, reports):
    feats = defaultdict(set)
    for m in M:
        if m["ioc_kind"] or family_of(m["semantic_type"]) in ENT_FAM: feats[m["report_id"]].add(asg[m["mention_id"]])
    df = Counter(f for s in feats.values() for f in s); N = len(reports)
    return {r: {f: math.log(N / df[f]) for f in feats.get(r, ()) if df[f] < N * 0.5} for r in reports}

def text_vectors(reports, top=300, bm25=False, k1=1.2, b=0.75):
    tf = defaultdict(Counter)
    for c in read_csv_jsonl(ROOT / "outputs/week2/chunking_v1/chunks.jsonl"):
        tf[c["report_id"]].update(TOK.findall(c["text"].casefold()))
    N = len(reports); df = Counter(t for r in reports for t in tf[r])
    idf = {t: math.log((N - n + 0.5) / (n + 0.5) + 1) for t, n in df.items()}
    avg = sum(sum(tf[r].values()) for r in reports) / N
    vec = {}
    for r in reports:
        L = sum(tf[r].values()) or 1
        if bm25: w = {t: idf[t] * c * (k1 + 1) / (c + k1 * (1 - b + b * L / avg)) for t, c in tf[r].items() if df[t] < N * 0.5}
        else: w = {t: (1 + math.log(c)) * idf[t] for t, c in tf[r].items() if df[t] < N * 0.5}
        vec[r] = dict(sorted(w.items(), key=lambda x: -x[1])[:top])
    return vec

def read_csv_jsonl(p):
    with open(p, encoding="utf-8") as f:
        for l in f:
            if l.strip(): yield json.loads(l)

def evaluate(rank, gt, ks=(1, 5, 10)):
    res = defaultdict(float); n = 0; rows = []
    for q, rel in sorted(gt.items()):
        ranked = [r for r, _ in rank(q)]; n += 1
        hits = [i for i, r in enumerate(ranked) if r in rel]
        for k in ks: res[f"P@{k}"] += sum(1 for i in hits if i < k) / k
        res["R@10"] += sum(1 for i in hits if i < 10) / len(rel)
        res["MRR"] += 1 / (hits[0] + 1) if hits else 0.0
        res["MAP"] += sum((j + 1) / (i + 1) for j, i in enumerate(hits)) / len(rel)
        rows.append({"query": q, "n_relevant": len(rel), "first_hit_rank": hits[0] + 1 if hits else "",
                     "ap": round(sum((j + 1) / (i + 1) for j, i in enumerate(hits)) / len(rel), 6)})
    return {k: round(v / n, 4) for k, v in res.items()} | {"queries": n}, rows

def rrf(*ranks, k=60):
    def rank(q):
        acc = Counter()
        for rk in ranks:
            for i, (r, _) in enumerate(rk(q)): acc[r] += 1 / (k + i + 1)
        return sorted(acc.items(), key=lambda x: (-x[1], x[0]))
    return rank

def bootstrap_ci(per, ground_truth="CAMPAIGN_FOLDER", n=2000, seed=42):
    """95% percentile CI over queries for P@1, MRR, MAP per method, and paired differences vs TEXT_BM25."""
    import random
    by = defaultdict(dict)
    for r in per:
        if r["ground_truth"] == ground_truth:
            fh = r["first_hit_rank"]
            by[r["method"]][r["query"]] = (1.0 if fh == 1 else 0.0, 1 / fh if fh else 0.0, r["ap"])
    qs = sorted(next(iter(by.values()))); rng = random.Random(seed); out = {}
    samples = [[qs[rng.randrange(len(qs))] for _ in qs] for _ in range(n)]
    ci = lambda v: [round(sorted(v)[int(0.025 * n)], 3), round(sorted(v)[int(0.975 * n) - 1], 3)]
    for m, d in by.items():
        out[m] = {name: ci([sum(d[q][i] for q in s) / len(s) for s in samples]) for i, name in enumerate(("P@1", "MRR", "MAP"))}
        if m != "TEXT_BM25" and "TEXT_BM25" in by:
            b = by["TEXT_BM25"]
            out[m]["diff_vs_TEXT_BM25"] = {name: ci([sum(d[q][i] - b[q][i] for q in s) / len(s) for s in samples]) for i, name in enumerate(("P@1", "MRR", "MAP"))}
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tag", default="v5_2"); ap.add_argument("--methods", default="TEXT_TFIDF,TEXT_BM25,NAMES_EXACT,KG_CONSERVATIVE,KG_PROTOCOL,HYBRID_RRF"); a = ap.parse_args()
    base = ROOT / "outputs/week6" / a.tag; out = ROOT / "outputs/week10" / a.tag; out.mkdir(parents=True, exist_ok=True)
    reports = sorted(r["report_id"] for r in read_csv(ROOT / "outputs/week2/chunking_v1/document_manifest.csv"))
    M = read_csv(base / "mentions.csv")
    GT = {"CAMPAIGN_FOLDER": cm_folders(), "SHARED_ACTOR": shared_actor(base, M)}
    sysdir = {"NAMES_EXACT": "EXACT", "KG_CONSERVATIVE": "ALIAS_TEXT", "KG_PROTOCOL": "FULL_LLM"}
    res = {"ground_truth_queries": {k: len(v) for k, v in GT.items()}}; per = []
    ranks = {}
    for meth in a.methods.split(","):
        if meth == "HYBRID_RRF":
            for need in ("TEXT_BM25", "KG_PROTOCOL"):
                if need not in ranks: raise SystemExit("HYBRID_RRF needs TEXT_BM25 and KG_PROTOCOL earlier in --methods")
            rank = rrf(ranks["TEXT_BM25"], ranks["KG_PROTOCOL"])
        else:
            if meth.startswith("TEXT"): vec = text_vectors(reports, bm25=meth == "TEXT_BM25")
            else:
                asg = {r["mention_id"]: r["cluster_id"] for r in read_csv(base / "systems" / sysdir[meth] / "assignments.csv")}
                vec = entity_vectors(M, asg, reports)
            rank = cosine_rank(vec, reports)
        ranks[meth] = rank; res[meth] = {}
        for g, gt in GT.items():
            res[meth][g], rows = evaluate(rank, gt)
            per += [{"method": meth, "ground_truth": g, **r} for r in rows]
        print(meth, json.dumps(res[meth]), flush=True)
    res["ci95_campaign_folder"] = bootstrap_ci(per)
    (out / "report_correlation_metrics.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    write_csv(out / "report_correlation_per_query.csv", per, ["method", "ground_truth", "query", "n_relevant", "first_hit_rank", "ap"])

if __name__ == "__main__":
    main()
