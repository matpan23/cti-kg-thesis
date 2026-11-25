"""Weeks 6–8 — Neo4j GraphRAG built-in entity resolvers as ER baselines (neo4j-graphrag 1.24.0).

The library resolvers run inside Neo4j (Cypher + APOC mergeNodes). This script reproduces them offline
on the same v5.2 graph so they are scored by the same harness as the cascade:
  - node = (label, name); label = system family (ACTOR / MALWARE / CAMPAIGN), as node labels in Neo4j;
  - comparison is all-pairs WITHIN a label, as in BasePropertySimilarityResolver.run;
  - similarity functions are the library's own: FuzzyMatchResolver (rapidfuzz WRatio + default_process)
    and SpaCySemanticMatchResolver (cosine of spaCy en_core_web_lg doc vectors);
  - library default threshold 0.8, no tuning;
  - pairs are consolidated with the library's BasePropertySimilarityResolver._consolidate_sets; a node
    appearing in several consolidated sets is assigned to the first one (APOC deletes merged nodes, so a
    node can be merged only once; which node survives inside APOC is not modelled).
  - SinglePropertyExactMatchResolver = same name within a label.
Mentions outside the three families keep exact-name identity; IoC mentions keep refanged identity (as all systems).
Writes outputs/week6/<tag>/systems/GRAPHRAG_{EXACT,FUZZY,SPACY}/assignments.csv. Run on Windows (.venv).
Requires: python -m spacy download en_core_web_lg  (the library downloads the same model itself).
"""
from __future__ import annotations
import argparse, time
from collections import defaultdict
import numpy as np
from week6_er_common import ROOT, read_csv, write_csv

def first_set_assignment(names, pairs):
    from neo4j_graphrag.components.resolver import BasePropertySimilarityResolver
    sets = BasePropertySimilarityResolver._consolidate_sets([{a, b} for a, b in pairs])
    rep = {}
    for s in sets:
        r = min(s)
        for x in s: rep.setdefault(x, r)
    return {n: rep.get(n, n) for n in names}

def fuzzy_pairs(names, thr):
    from rapidfuzz import process, fuzz, utils
    out = []
    for i in range(0, len(names), 1000):
        M = process.cdist(names[i:i + 1000], names, scorer=fuzz.WRatio, processor=utils.default_process,
                          score_cutoff=thr * 100, dtype=np.uint8, workers=-1)
        r, c = np.nonzero(M)
        out += [(names[i + a], names[b]) for a, b in zip(r, c) if i + a < b]
    return out

def spacy_pairs(names, thr, nlp):
    V = np.asarray([d.vector for d in nlp.pipe(names, batch_size=512)], dtype=np.float64)
    n = np.linalg.norm(V, axis=1); ok = n > 0; V[ok] /= n[ok, None]
    out = []
    for i in range(0, len(names), 2000):
        S = V[i:i + 2000] @ V.T
        r, c = np.nonzero(S >= thr)
        out += [(names[i + a], names[b]) for a, b in zip(r, c) if i + a < b and ok[i + a] and ok[b]]
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tag", default="v5_2"); ap.add_argument("--threshold", type=float, default=0.8)
    ap.add_argument("--resolvers", default="EXACT,FUZZY,SPACY"); a = ap.parse_args()
    base = ROOT / "outputs/week6" / a.tag
    mentions = read_csv(base / "mentions.csv")
    node_of = {r["mention_id"]: r["node"] for r in read_csv(base / "node_members.csv")}
    by_label = defaultdict(list)
    for r in read_csv(base / "nodes.csv"): by_label[r["family"]].append(r["name"])
    nlp = None
    for res in a.resolvers.split(","):
        t0 = time.time(); rep = {}
        for lab, names in by_label.items():
            names = sorted(set(names))
            if res == "EXACT": pairs = []
            elif res == "FUZZY": pairs = fuzzy_pairs(names, a.threshold)
            else:
                if nlp is None:
                    import spacy; nlp = spacy.load("en_core_web_lg", disable=["parser", "ner", "tagger", "lemmatizer", "attribute_ruler", "senter"])
                pairs = spacy_pairs(names, a.threshold, nlp)
            for n, r in first_set_assignment(names, pairs).items(): rep[f"{lab}::{n}"] = f"{lab}::{r}"
            print(res, lab, len(names), "nodes", len(pairs), "pairs", flush=True)
        rows = []
        for m in mentions:
            mid = m["mention_id"]
            if m["ioc_kind"]: c = "IOC::" + m["ioc_id"]
            elif mid in node_of: c = "N::" + rep[node_of[mid]]
            else: c = "X::" + m["norm"]
            rows.append({"mention_id": mid, "cluster_id": c})
        out = base / "systems" / f"GRAPHRAG_{res}"; out.mkdir(parents=True, exist_ok=True)
        write_csv(out / "assignments.csv", rows, ["mention_id", "cluster_id"])
        print(res, "done in", round(time.time() - t0), "s")

if __name__ == "__main__":
    main()
