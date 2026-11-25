"""Week 11 — QA / retrieval question set (70 questions, seed 42), built without new annotation.

Categories (plan week 11) and their ground truth:
  exact (20)       one Gold25 relation (human-annotated, A/B agreement or arbitration): "what does <S> <P>?";
                   relevant = the chunk(s) containing the gold evidence span; answer = gold object.
  local_multihop   two Gold25 relations of the same report sharing a bridge entity (S -p1-> B -p2-> O), B hidden;
  (15)             relevant = the chunks of BOTH evidence spans (both needed).
  cross_report     CyberMonitor campaign folders: "which other reports describe the same campaign as <title>?";
  (15)             relevant = the other reports of the folder (report level).
  temporal (10)    "which reports published in <year> discuss <actor>?"; relevant = reports of that year whose text
                   contains a non-ambiguous MITRE/Malpedia alias of the actor (text oracle, evaluation side only).
  global (10)      "which reports discuss <actor>?"; same text oracle, all years.
No graph output is used to build the set. Output: outputs/week11/qa/qa_set.jsonl + qa_summary.json.
"""
from __future__ import annotations
import json, random, re
from collections import defaultdict
from week6_er_common import ROOT, REF, read_csv
from week10_report_correlation import cm_folders

rng = random.Random(42)
def jl(p):
    with open(p, encoding="utf-8") as f:
        for l in f:
            if l.strip(): yield json.loads(l)

def year_of(d):
    m = re.search(r"(19|20)\d{2}", d or ""); return m.group(0) if m else ""

def main():
    G = ROOT / "outputs/week5/gold25-v2_1/inputs"
    chunks = list(jl(ROOT / "outputs/week2/chunking_v1/chunks.jsonl"))
    by_rep = defaultdict(list)
    for c in chunks: by_rep[c["report_id"]].append(c)
    man = {r["report_id"]: r for r in read_csv(ROOT / "outputs/week2/chunking_v1/document_manifest.csv")}
    ent = {r["candidate_id"]: r["surface"] for r in read_csv(G / "gold_entities.csv")}
    def ev_chunks(rid, s, e):
        return sorted(c["chunk_id"] for c in by_rep[rid] if int(c["start_char"]) < e and int(c["end_char_exclusive"]) > s)
    ok = lambda t: len(t) >= 3 and re.search(r"[A-Za-z]{3}", t) and not re.fullmatch(r"[0-9a-fA-F]{32,64}", t)
    rels = []
    for r in read_csv(G / "gold_relation_alternatives_A_OR_B.csv"):
        if r["assertion_status"] != "ASSERTED" or r["alt_source"] not in ("A", "FINAL"): continue
        s, o = " ".join(ent[r["subject_candidate_id"]].split()), " ".join(ent[r["object_candidate_id"]].split())
        if ok(s) and ok(o) and s.casefold() != o.casefold():
            rels.append({**r, "S": s, "O": o, "chunks": ev_chunks(r["report_id"], int(r["evidence_start_char"]), int(r["evidence_end_char_exclusive"]))})
    seen = set(); uniq = []
    for r in rels:
        k = (r["report_id"], r["S"].casefold(), r["predicate"].casefold(), r["O"].casefold())
        if k not in seen: seen.add(k); uniq.append(r)
    Q = []
    # exact: spread over reports
    per = defaultdict(list)
    for r in uniq: per[r["gold_id"]].append(r)
    gids = sorted(per); rng.shuffle(gids); pick = []
    while len(pick) < 20:
        for g in gids:
            if per[g] and len(pick) < 20: pick.append(per[g].pop(rng.randrange(len(per[g]))))
    for i, r in enumerate(pick, 1):
        Q.append({"id": f"EX{i:02d}", "category": "exact", "question": f"According to the threat reports, what does {r['S']} {r['predicate']}?",
                  "answer": r["O"], "level": "chunk", "relevant": r["chunks"], "source": f"{r['gold_id']}/{r['relation_candidate_id']}"})
    # local multi-hop
    used = {(q["source"]) for q in Q}; chains = []
    by_g = defaultdict(list)
    for r in uniq: by_g[r["report_id"]].append(r)
    for rid, rs in by_g.items():
        for a in rs:
            for b in rs:
                if a is not b and a["object_candidate_id"] == b["subject_candidate_id"] and a["S"].casefold() != b["O"].casefold():
                    chains.append((a, b))
    rng.shuffle(chains); seenc = set()
    for a, b in chains:
        k = (a["report_id"], a["S"].casefold(), b["O"].casefold())
        if k in seenc: continue
        seenc.add(k)
        Q.append({"id": f"LM{len([q for q in Q if q['category']=='local_multihop'])+1:02d}", "category": "local_multihop",
                  "question": f"{a['S']} {a['predicate']} something; what does that {b['predicate']}?", "answer": b["O"], "bridge": a["O"],
                  "level": "chunk", "relevant": sorted(set(a["chunks"]) | set(b["chunks"])), "require_all": True,
                  "source": f"{a['gold_id']}/{a['relation_candidate_id']}+{b['relation_candidate_id']}"})
        if sum(q["category"] == "local_multihop" for q in Q) == 15: break
    # cross-report
    rel = cm_folders(); folders = sorted({frozenset(v | {q}) for q, v in rel.items()}, key=lambda f: sorted(f)[0]); rng.shuffle(folders)
    for i, f in enumerate(folders[:15], 1):
        q = sorted(f)[0]
        Q.append({"id": f"CR{i:02d}", "category": "cross_report", "question": f"Which other reports describe the same campaign as the report titled \"{man[q]['title']}\"?",
                  "level": "report", "relevant": sorted(f - {q}), "query_report": q})
    # temporal + global from a text oracle over reference aliases
    amb = {r["alias_lower"] for r in read_csv(REF / "ambiguous_final_aliases.csv")}
    al = defaultdict(set); name = {}
    for r in read_csv(REF / "reference_cluster_aliases.csv"):
        if r["eligible_for_gate_matching"] == "YES" and r["alias_lower"] not in amb and len(r["alias_lower"]) >= 4:
            al[r["reference_cluster_id"]].add(r["alias_lower"]); name[r["reference_cluster_id"]] = r["canonical_name"]
    tok = lambda t: re.findall(r"[a-z0-9]+", t.casefold())
    grams = defaultdict(set)  # word n-grams (n <= 5) per report: alias match on whole-word boundaries
    for c in chunks:
        w = tok(c["text"]); g = grams[c["report_id"]]
        for n in range(1, 6):
            for i in range(len(w) - n + 1): g.add(" ".join(w[i:i + n]))
    hits = {}
    for cid, als in al.items():
        keys = {" ".join(tok(a)) for a in als if 0 < len(tok(a)) <= 5}
        hits[cid] = {rid for rid, g in grams.items() if keys & g}
    cand = sorted(c for c, h in hits.items() if 6 <= len(h) <= 40); rng.shuffle(cand)
    for i, cid in enumerate(cand[:10], 1):
        Q.append({"id": f"GL{i:02d}", "category": "global", "question": f"Which reports discuss {name[cid]}?", "level": "report",
                  "relevant": sorted(hits[cid]), "reference_cluster": cid})
    k = 0
    for cid in cand[10:]:
        years = defaultdict(set)
        for rid in hits[cid]:
            y = year_of(man[rid]["date"])
            if y: years[y].add(rid)
        good = sorted(y for y, v in years.items() if len(v) >= 2)
        if not good: continue
        y = good[rng.randrange(len(good))]; k += 1
        Q.append({"id": f"TE{k:02d}", "category": "temporal", "question": f"Which reports published in {y} discuss {name[cid]}?", "level": "report",
                  "relevant": sorted(years[y]), "reference_cluster": cid, "year": y})
        if k == 10: break
    out = ROOT / "outputs/week11/qa"; out.mkdir(parents=True, exist_ok=True)
    with open(out / "qa_set.jsonl", "w", encoding="utf-8") as f:
        for q in Q: f.write(json.dumps(q, ensure_ascii=False) + "\n")
    s = {c: sum(q["category"] == c for q in Q) for c in ("exact", "local_multihop", "cross_report", "temporal", "global")}
    (out / "qa_summary.json").write_text(json.dumps({"questions": len(Q), **s, "seed": 42}, indent=1), encoding="utf-8"); print(len(Q), s)

if __name__ == "__main__":
    main()
