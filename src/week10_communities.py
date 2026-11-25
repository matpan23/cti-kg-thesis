"""Week 10 — Leiden communities on the canonical graph (layer 3), RQ4.

Graph: nodes = canonical entities of kind ACTOR / MALWARE / CAMPAIGN / IOC_* (system families);
edges = OBSERVED_RELATION between them (weight = n_assertions) + co-occurrence in the same chunk (weight 1 per
chunk, chunks with <= 30 such entities, to avoid IoC-table cliques). Leiden (leidenalg, RBConfiguration,
resolution 1.0, seed 42) on the largest connected component and on the whole graph.
Evaluation (evaluation side only):
  - reference actor cohesion: for each MITRE/Malpedia actor cluster, share of its labelled mentions whose
    canonical entity falls in the cluster's majority community;
  - community purity w.r.t. reference actors (communities containing >= 2 labelled actors);
  - campaign folders: share of CyberMonitor campaign folders whose reports share a dominant community.
Run on Windows: pip install igraph leidenalg. Output: outputs/week10/<tag>/communities_<policy>.csv + summary.
"""
from __future__ import annotations
import argparse, json
from collections import Counter, defaultdict
from week6_er_common import ROOT, read_csv, write_csv, family_of

def main():
    import igraph as ig, leidenalg as la
    ap = argparse.ArgumentParser(); ap.add_argument("--tag", default="v5_2"); ap.add_argument("--policy", default="protocol")
    ap.add_argument("--max-chunk-entities", type=int, default=30); ap.add_argument("--resolution", type=float, default=1.0); a = ap.parse_args()
    base = ROOT / "outputs/week6" / a.tag; l3 = ROOT / "outputs/week9" / f"layer3_{a.tag}_{a.policy}"
    out = ROOT / "outputs/week10" / a.tag; out.mkdir(parents=True, exist_ok=True)
    ce = {r["canonical_id"]: r for r in read_csv(l3 / "canonical_entities.csv")}
    keep = {c for c, r in ce.items() if r["kind"] != "OTHER"}
    res_to = {r["mention_id"]: r["canonical_id"] for r in read_csv(l3 / "resolves_to.csv")}
    M = read_csv(base / "mentions.csv")
    l1 = lambda mid: mid.rsplit("::", 1)[0] + "::ENTITY::" + mid.rsplit("::", 1)[1]
    w = Counter()
    for r in read_csv(l3 / "observed_relations.csv"):
        if r["src"] in keep and r["dst"] in keep: w[tuple(sorted((r["src"], r["dst"])))] += int(r["n_assertions"])
    by_chunk = defaultdict(set); rep_of_c = {}
    for m in M:
        c = res_to[l1(m["mention_id"])]
        if c in keep: by_chunk[m["mention_id"].rsplit("::", 1)[0]].add(c)
    for ents in by_chunk.values():
        if 1 < len(ents) <= a.max_chunk_entities:
            e = sorted(ents)
            for i in range(len(e)):
                for j in range(i + 1, len(e)): w[(e[i], e[j])] += 1
    nodes = sorted({x for k in w for x in k}); ix = {n: i for i, n in enumerate(nodes)}
    g = ig.Graph(n=len(nodes), edges=[(ix[x], ix[y]) for x, y in w], directed=False); g.es["weight"] = list(w.values())
    part = la.find_partition(g, la.RBConfigurationVertexPartition, weights="weight", resolution_parameter=a.resolution, seed=42)
    comm = {nodes[i]: f"C{k:05d}" for k, mem in enumerate(part) for i in mem}
    write_csv(out / f"communities_{a.policy}.csv", [{"canonical_id": n, "community": comm[n], "kind": ce[n]["kind"], "name": ce[n]["name"],
              "n_reports": ce[n]["n_reports"]} for n in nodes], ["canonical_id", "community", "kind", "name", "n_reports"])
    sizes = Counter(comm.values())
    # evaluation
    lab = {r["mention_id"]: r["reference_cluster_id"] for r in read_csv(base / "labels.csv")}
    ref_comm = defaultdict(Counter); comm_ref = defaultdict(Counter)
    for mid, rc in lab.items():
        c = comm.get(res_to[l1(mid)])
        if c: ref_comm[rc][c] += 1; comm_ref[c][rc] += 1
    cohesion = sum(v.most_common(1)[0][1] for v in ref_comm.values()) / max(1, sum(sum(v.values()) for v in ref_comm.values()))
    multi = {c: v for c, v in comm_ref.items() if len(v) >= 2}
    purity = sum(v.most_common(1)[0][1] for v in multi.values()) / max(1, sum(sum(v.values()) for v in multi.values()))
    from week10_report_correlation import cm_folders
    rep_comm = defaultdict(Counter)
    for m in M:
        c = comm.get(res_to[l1(m["mention_id"])])
        if c: rep_comm[m["report_id"]][c] += 1
    dom = {r: v.most_common(1)[0][0] for r, v in rep_comm.items()}
    folders = {frozenset(rel | {q}) for q, rel in cm_folders().items()}
    same = sum(1 for f in folders if len({dom.get(r) for r in f}) == 1 and None not in {dom.get(r) for r in f})
    summ = {"tag": a.tag, "policy": a.policy, "nodes": g.vcount(), "edges": g.ecount(), "communities": len(sizes),
            "communities_size_ge_5": sum(1 for s in sizes.values() if s >= 5), "largest": sizes.most_common(5),
            "modularity": round(g.modularity(part.membership, weights="weight"), 4),
            "reference_actor_cohesion": round(cohesion, 4), "reference_actor_purity_multi": round(purity, 4),
            "reference_actors_seen": len(ref_comm), "campaign_folders_same_dominant_community": f"{same}/{len(folders)}",
            "params": {"max_chunk_entities": a.max_chunk_entities, "resolution": a.resolution, "seed": 42}}
    (out / f"communities_{a.policy}_summary.json").write_text(json.dumps(summ, indent=1), encoding="utf-8"); print(json.dumps(summ, indent=1))

if __name__ == "__main__":
    main()
