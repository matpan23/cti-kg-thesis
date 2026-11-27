"""Week 12 — ER false merges by alias link + exploratory "alias supported by >= k reports" (engineer request 27/11).

POST-HOC ANALYSIS, declared as such: it is run after the official TEST results are known.
 1. Rebuild the in-text alias pairs with the same rules as week6_er_text_aliases.py, keeping the set of reports that
    state each pair; check that the pair set equals the frozen text_alias_pairs.csv.
 2. Link analysis on the official ALIAS_TEXT clustering: inside every predicted cluster that mixes TEST reference
    clusters, each applied alias link (decisions.csv, stage text_alias, SAME_AS) is removed in turn; the TEST
    false-merge pairs that the removal separates are attributed to that link (bridge links). Shows how a single
    statement, through transitive closure, produces thousands of pairwise false merges.
 3. Exploratory variant: SAME_AS from in-text aliases only when the pair is stated by >= k distinct reports
    (k in 1..3); k chosen on DEV (best B3 F1), result read on TEST. Frozen outputs are not modified.
Output: outputs/week12/er_alias_links/ (alias_support.csv, link_attribution.csv, k_variant.json, summary.json)
"""
from __future__ import annotations
import json, re
from collections import Counter, defaultdict
from itertools import combinations
import week6_er_decide as D
from week6_er_common import ROOT, read_csv, write_csv, split_of, norm_surface, family_of, ioc_kind
from week6_er_evaluate import evaluate
from week6_er_text_aliases import NAMING, PAREN

TAG = "v6_1"; BASE = ROOT / "outputs/week6" / TAG; OUT = ROOT / "outputs/week12/er_alias_links"
REL = ROOT / "outputs/week5/extraction_v6/full/grounding_r2/entity_relations.csv"

def alias_pairs_with_reports(mentions):
    fam = defaultdict(Counter)
    for m in mentions: fam[m["norm"]][family_of(m["semantic_type"])] += 1
    def entity_like(n):
        c = fam.get(n)
        return bool(c) and c.most_common(1)[0][0] in ("ACTOR", "MALWARE", "CAMPAIGN")
    clean = lambda n: bool(re.search(r"[a-z]", n)) and not any(ioc_kind(t) for t in n.split())
    reps = defaultdict(set)
    with open(REL, encoding="utf-8-sig", newline="") as f:
        import csv; csv.field_size_limit(1 << 30)
        for r in csv.DictReader((l.replace("\0", "") for l in f)):
            lab = r["relation_label"]
            if NAMING.search(lab) and not re.search(r"\boverlap", lab, re.I):
                x, y = norm_surface(r["subject_surface"]), norm_surface(r["object_surface"])
                if x and y and x != y: reps[(min(x, y), max(x, y), "relation")].add(r["report_id"])
    outers = defaultdict(set); paren = []
    for m in mentions:
        if family_of(m["semantic_type"]) not in ("ACTOR", "MALWARE", "CAMPAIGN"): continue
        s = " ".join(m["surface"].split()); mm = PAREN.match(s)
        if not mm or re.search(r"\b(and|or|groups|including)\b", s, re.I): continue
        outer = norm_surface(mm.group(1))
        if len(outer.split()) > 5: continue
        for part in re.split(r"[,/;]", mm.group(2)):
            p = norm_surface(part)
            if p and p != outer and len(p) >= 3: paren.append((outer, p, m["report_id"])); outers[p].add(outer)
    hubs = {p for p, o in outers.items() if len(o) >= 3}
    for outer, p, rid in paren:
        if p not in hubs: reps[(min(outer, p), max(outer, p), "parenthetical")].add(rid)
    return {k: v for k, v in reps.items() if clean(k[0]) and clean(k[1]) and entity_like(k[0]) and entity_like(k[1])}

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    mentions = read_csv(BASE / "mentions.csv"); mby = {m["mention_id"]: m for m in mentions}
    rep = alias_pairs_with_reports(mentions)
    frozen = {(r["a"], r["b"], r["source"]) for r in read_csv(BASE / "text_alias_pairs.csv")}
    assert set(rep) == frozen, (len(set(rep) ^ frozen), list(set(rep) ^ frozen)[:5])
    support = defaultdict(set)
    for (a, b, _), rs in rep.items(): support[(a, b)] |= rs
    write_csv(OUT / "alias_support.csv", [{"a": a, "b": b, "n_reports": len(rs), "reports": "|".join(sorted(rs))}
                                          for (a, b), rs in sorted(support.items())], ["a", "b", "n_reports", "reports"])
    # ---- 2. link attribution on the official ALIAS_TEXT clustering
    labels = {r["mention_id"]: r["reference_cluster_id"] for r in read_csv(BASE / "labels.csv")}
    test = {m: c for m, c in labels.items() if split_of(c) == "TEST"}
    asg = {r["mention_id"]: r["cluster_id"] for r in read_csv(BASE / "systems/ALIAS_TEXT/assignments.csv")}
    strc = {r["mention_id"]: r["cluster_id"] for r in read_csv(BASE / "systems/STRING/assignments.csv")}
    name2sc = defaultdict(set)
    for m in mentions:
        if not m["ioc_kind"]: name2sc[m["norm"]].add(strc[m["mention_id"]])
    applied = [(r["a"][3:], r["b"][3:]) for r in read_csv(BASE / "systems/ALIAS_TEXT/decisions.csv")
               if r["stage"] == "text_alias" and r["decision"] == "SAME_AS"]
    cl_test = defaultdict(list)
    for m, c in test.items(): cl_test[asg[m]].append(m)
    impure = {k: ms for k, ms in cl_test.items() if len({test[m] for m in ms}) > 1}
    total_fm = sum(1 for ms in impure.values() for a, b in combinations(ms, 2) if test[a] != test[b])
    sc_of_cluster = defaultdict(set)
    for m in mentions:
        if not m["ioc_kind"]: sc_of_cluster[asg[m["mention_id"]]].add(strc[m["mention_id"]])
    rows = []
    for k, ms in impure.items():
        nodes = sc_of_cluster[k]
        edges = []
        for a, b in applied:
            for x in name2sc.get(a, ()):
                for y in name2sc.get(b, ()):
                    if x in nodes and y in nodes and x != y: edges.append(((x, y), (a, b)))
        def comps(skip):
            adj = defaultdict(set)
            for i, ((x, y), _) in enumerate(edges):
                if i != skip: adj[x].add(y); adj[y].add(x)
            seen, comp = {}, 0
            for n in nodes:
                if n in seen: continue
                st = [n]; seen[n] = comp
                while st:
                    u = st.pop()
                    for v in adj[u]:
                        if v not in seen: seen[v] = comp; st.append(v)
                comp += 1
            return seen
        for i, (_, (a, b)) in enumerate(edges):
            c = comps(i)
            sep = sum(1 for p, q in combinations(ms, 2) if test[p] != test[q] and c[strc[p]] != c[strc[q]])
            if sep: rows.append({"cluster": k, "alias_a": a, "alias_b": b, "n_reports": len(support.get((min(a, b), max(a, b)), ())),
                                 "test_false_merge_pairs_separated": sep,
                                 "ref_clusters_in_cluster": "|".join(sorted({test[m] for m in ms}))})
    rows.sort(key=lambda r: -r["test_false_merge_pairs_separated"])
    write_csv(OUT / "link_attribution.csv", rows, list(rows[0]) if rows else ["cluster"])
    # ---- 3. exploratory k variant
    C = read_csv(BASE / "candidates.csv"); members = {r["mention_id"]: r["node"] for r in read_csv(BASE / "node_members.csv")}
    lab_split = {s: {m: c for m, c in labels.items() if split_of(c) == s} for s in ("DEV", "TEST")}
    base_pairs = read_csv(BASE / "text_alias_pairs.csv"); kres = {}
    for kk in (1, 2, 3):
        D.TEXT_ALIAS = [t for t in base_pairs if len(support.get((t["a"], t["b"]), ())) >= kk]
        d, _ = D.run_config(C, "ALIAS_TEXT", 99, {}); a2 = D.assignments(d, members, mentions)
        res = {s: evaluate(a2, lab_split[s], mby, ceaf_on=False) for s in ("DEV", "TEST")}
        kres[kk] = {"alias_pairs_used": len(D.TEXT_ALIAS), **{f"{s}_{m}": round(v, 4) for s in ("DEV", "TEST") for m, v in
                    (("b3_f1", res[s]["b3"]["f1"]), ("b3_p", res[s]["b3"]["precision"]), ("b3_r", res[s]["b3"]["recall"]),
                     ("false_merge", res[s]["false_merge_rate"]), ("cross_alias_recall", res[s]["cross_alias_recall"]["recall"]),
                     ("xreport_strict", res[s]["cross_report_linking"]["strict_rate"]))}}
    kbest = max(kres, key=lambda kk: kres[kk]["DEV_b3_f1"])
    (OUT / "k_variant.json").write_text(json.dumps({"post_hoc": True, "k_selected_on_DEV": kbest, "results": kres}, indent=1), encoding="utf-8")
    summ = {"alias_pairs": len(support), "alias_pairs_by_support": dict(Counter(min(len(v), 3) for v in support.values())),
            "applied_alias_links": len(set(applied)), "impure_test_clusters": len(impure), "test_false_merge_pairs": total_fm,
            "bridge_links_with_false_merges": len(rows), "pairs_attributed_to_bridges": sum(r["test_false_merge_pairs_separated"] for r in rows),
            "top_links": rows[:10], "k_selected_on_DEV": kbest}
    (OUT / "summary.json").write_text(json.dumps(summ, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summ, indent=1, ensure_ascii=False)); print(json.dumps(kres, indent=1))

if __name__ == "__main__":
    main()
