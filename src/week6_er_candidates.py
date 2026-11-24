"""Weeks 6–8 — ER cascade, stages 1–5: nodes, blocking, candidate pairs and features.

Runs on the thesis machine (needs numpy, rapidfuzz, openai). Reads ONLY mentions.csv
(+ Layer-1 entity_relations.csv for graph context). No alias list is read (Option A).

Node = (family, normalized surface) for non-IoC mentions whose family (from the system's own
free-form semantic_type) is ACTOR, MALWARE or CAMPAIGN. IoC mentions and OTHER mentions are not
candidates here (IoC guard: exact refanged identity only; OTHER: exact string, see decide script).

Features per candidate pair (same family):
  str_ratio  rapidfuzz token_sort_ratio on normalized names (stage 2)
  squash_eq  names equal after removing spaces/hyphens/underscores/dots
  digit_conflict  the two names contain different digit sequences (e.g. APT28 vs APT29)
  cos        cosine of text-embedding-3-large vectors of "name (family): top contexts" (stage 3)
  graph_jacc weighted Jaccard of neighbour names (relation endpoints + same-chunk co-mentions) (stage 4)
  year_gap   gap in years between the two nodes' report-date ranges, 0 if overlapping (stage 5)
Output: outputs/week6/<tag>/candidates.csv, nodes.csv, embeddings cache (*.npy, gitignored).
"""
from __future__ import annotations
import argparse, json, math, os, re, time
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
from rapidfuzz import fuzz, process
from week6_er_common import ROOT, read_csv, write_csv, family_of, squash, digits

FAMS = ("ACTOR", "MALWARE", "CAMPAIGN")

def year(d):
    m = re.search(r"(19|20)\d{2}", d or "")
    return int(m.group(0)) if m else None

def embed_texts(texts, cache: Path, batch=128):
    from dotenv import load_dotenv
    from openai import OpenAI
    load_dotenv(ROOT / ".env")
    ep = (os.getenv("AZURE_OPENAI_EMBEDDING_ENDPOINT") or os.environ["AZURE_OPENAI_ENDPOINT"]).rstrip("/")
    base = ep + "/" if ep.endswith("/openai/v1") else ep + "/openai/v1/"
    key = os.getenv("AZURE_OPENAI_EMBEDDING_API_KEY") or os.environ["AZURE_OPENAI_API_KEY"]
    dep = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT") or "text-embedding-3-large"
    client = OpenAI(base_url=base, api_key=key, max_retries=5, timeout=120)
    vecs = np.load(cache) if cache.is_file() else np.zeros((0, 3072), dtype=np.float32)
    start = len(vecs); parts = [vecs]
    for i in range(start, len(texts), batch):
        r = client.embeddings.create(model=dep, input=texts[i:i+batch])
        parts.append(np.array([d.embedding for d in r.data], dtype=np.float32))
        if (i // batch) % 10 == 0:
            np.save(cache, np.vstack(parts)); print(f"embedded {i+batch}/{len(texts)}", flush=True)
    vecs = np.vstack(parts); np.save(cache, vecs)
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-12
    return vecs, dep

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="v5_2")
    ap.add_argument("--relations", default="outputs/week2/extraction_full_v5_2_grounding_r1/entity_relations.csv")
    ap.add_argument("--knn", type=int, default=20)
    ap.add_argument("--cos-min", type=float, default=0.55)
    ap.add_argument("--str-min", type=float, default=80)
    a = ap.parse_args()
    base = ROOT / "outputs/week6" / a.tag
    M = read_csv(base / "mentions.csv")
    node_of, nodes = {}, {}
    for m in M:
        if m["ioc_kind"]: continue
        f = family_of(m["semantic_type"])
        if f not in FAMS or not m["norm"]: continue
        k = f"{f}::{m['norm']}"
        node_of[m["mention_id"]] = k
        n = nodes.setdefault(k, {"node": k, "family": f, "name": m["norm"], "n": 0, "reports": set(), "years": [], "ctx": Counter()})
        n["n"] += 1; n["reports"].add(m["report_id"])
        y = year(m["date"]); n["years"] += [y] if y else []
        n["ctx"][m["evidence_text"][:300]] += 1
    # graph neighbours: same chunk co-mentions + relation endpoints (all mentions, by norm)
    by_chunk = defaultdict(set); norm_of = {}
    for m in M:
        norm_of[m["mention_id"]] = m["ioc_id"] or m["norm"]
        by_chunk[m["mention_id"].rsplit("::", 1)[0]].add(m["mention_id"])
    df = Counter()
    nb = defaultdict(Counter)
    for ch, mids in by_chunk.items():
        names = {norm_of[x] for x in mids}
        for x in mids:
            if x in node_of:
                for nm in names - {norm_of[x]}: nb[node_of[x]][nm] += 1
        for nm in names: df[nm] += 1
    for r in read_csv(ROOT / a.relations):
        s = f"{r['chunk_id']}::{r['subject_entity_local_id']}"; o = f"{r['chunk_id']}::{r['object_entity_local_id']}"
        if s in node_of and o in norm_of: nb[node_of[s]][norm_of[o]] += 2
        if o in node_of and s in norm_of: nb[node_of[o]][norm_of[s]] += 2
    nchunks = len(by_chunk)
    idf = lambda nm: math.log(nchunks / (1 + df[nm]))
    def wjacc(A, B):
        keys = set(A) | set(B)
        num = sum(min(A.get(k, 0), B.get(k, 0)) * idf(k) for k in keys)
        den = sum(max(A.get(k, 0), B.get(k, 0)) * idf(k) for k in keys)
        return num / den if den else 0.0
    keys = sorted(nodes)
    texts = [f"{nodes[k]['name']} ({nodes[k]['family'].lower()}): " + " | ".join(c for c, _ in nodes[k]["ctx"].most_common(2)) for k in keys]
    t0 = time.time()
    V, dep = embed_texts(texts, base / f"node_embeddings_{len(keys)}.npy")
    idx = {k: i for i, k in enumerate(keys)}
    pairs = {}
    for f in FAMS:
        fk = [k for k in keys if nodes[k]["family"] == f]
        if len(fk) < 2: continue
        X = V[[idx[k] for k in fk]]
        for s in range(0, len(fk), 1024):
            sims = X[s:s+1024] @ X.T
            top = np.argpartition(-sims, min(a.knn, len(fk)-1), axis=1)[:, :a.knn+1]
            for i, row in enumerate(top):
                gi = s + i
                for j in row:
                    if j == gi: continue
                    c = float(sims[i, j])
                    if c >= a.cos_min:
                        p = tuple(sorted((fk[gi], fk[j]))); pairs.setdefault(p, {})["cos"] = c
        names = [nodes[k]["name"] for k in fk]
        for i, nm in enumerate(names):
            for _, score, j in process.extract(nm, names, scorer=fuzz.token_sort_ratio, limit=15, score_cutoff=a.str_min):
                if j != i:
                    p = tuple(sorted((fk[i], fk[j]))); pairs.setdefault(p, {})["str_ratio"] = score
        print(f"{f}: nodes={len(fk)} candidate pairs so far={len(pairs)}", flush=True)
    rows = []
    for (x, y), d in pairs.items():
        X_, Y_ = nodes[x], nodes[y]
        yx, yy = [v for v in X_["years"] if v], [v for v in Y_["years"] if v]
        gap = 0 if not yx or not yy else max(0, max(min(yx), min(yy)) - min(max(yx), max(yy)))
        rows.append({"a": x, "b": y, "family": X_["family"],
                     "cos": round(d.get("cos", float(V[idx[x]] @ V[idx[y]])), 4),
                     "str_ratio": round(d.get("str_ratio", fuzz.token_sort_ratio(X_["name"], Y_["name"])), 1),
                     "squash_eq": int(squash(X_["name"]) == squash(Y_["name"])),
                     "digit_conflict": int(bool(digits(X_["name"]) or digits(Y_["name"])) and digits(X_["name"]) != digits(Y_["name"])),
                     "graph_jacc": round(wjacc(nb[x], nb[y]), 4), "year_gap": gap,
                     "shared_reports": len(X_["reports"] & Y_["reports"])})
    write_csv(base / "candidates.csv", rows)
    write_csv(base / "nodes.csv", [{"node": k, "family": nodes[k]["family"], "name": nodes[k]["name"], "mentions": nodes[k]["n"],
                                     "reports": len(nodes[k]["reports"])} for k in keys])
    write_csv(base / "node_members.csv", [{"mention_id": m, "node": k} for m, k in node_of.items()], ["mention_id", "node"])
    s = {"nodes": len(keys), "candidate_pairs": len(rows), "embedding_deployment": dep, "knn": a.knn, "cos_min": a.cos_min,
         "str_min": a.str_min, "seconds": round(time.time() - t0)}
    (base / "candidates_summary.json").write_text(json.dumps(s, indent=1), encoding="utf-8"); print(json.dumps(s))

if __name__ == "__main__":
    main()
