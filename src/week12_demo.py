"""Week 12 — demo for the thesis defence: entity-centred and multi-hop queries on the v6.1 graph, with evidence.

Reuses the frozen Cypher of the Gate 6 queries (src/week10_queries_gate6.py). Each answer row is shown with the sentence,
publisher and date of the layer-1 assertion behind it, and with the human verdict of the Gate 6 grading when the row was
graded (V = verified correct, X = judged incorrect, ? = unsure, blank = not graded).

  python src/week12_demo.py                       # live on Neo4j (NEO4J_URI_V61), default demo sequence
  python src/week12_demo.py --offline             # same, from the saved Gate 6 outputs (fallback if Neo4j is down)
  python src/week12_demo.py --queries Q04 Q20     # only some queries
  python src/week12_demo.py --entity lazarus      # live: unified view (Q04 query) on any entity alias
  python src/week12_demo.py --verified-only       # show only rows verified correct by the human grading
"""
from __future__ import annotations
import argparse, csv, json, os, re, textwrap, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QD = ROOT / "outputs/week10/v6_1/queries"
DEMO = ["Q04", "Q13", "Q11", "Q15", "Q16", "Q18", "Q20"]
TITLE = {"Q04": "1. Vista unificata su un attore: cosa fa, verso chi, e quali editori sostengono ogni fatto",
         "Q13": "2. Provenienza: da quali frasi e report deriva la relazione APT28 -> malware",
         "Q11": "3. Fatti confermati da piu' report indipendenti",
         "Q15": "4. Non-fusioni: nomi simili ad APT28/APT29 tenuti separati, e da quale regola",
         "Q16": "5. Multi-hop: malware usati da piu' attori diversi, secondo report diversi",
         "Q18": "6. Multi-hop: catene attore -> malware -> vulnerabilita' con passi da report diversi",
         "Q20": "7. Multi-hop: percorso tra APT28 e APT29 nel grafo"}
MULTI = {"Q16", "Q18", "Q20"}
SKIP = {"_evidence", "aids", "aliases", "assertion_id", "evidence"}
W = 110

def verdicts():
    v = {}
    p = QD / "human_full_gate6_annotated.csv"
    if p.is_file():
        for r in csv.DictReader(open(p, encoding="utf-8-sig")):
            v[(r["query"], int(r["row"]))] = {"CORRECT": "V", "INCORRECT": "X", "UNSURE": "?"}.get(r["human_verdict"], "")
    return v

PRED = {"predicate", "predicates", "p1", "p2"}
pretty = lambda v: re.sub(r"_\d+$", "", str(v)).replace("_", " ")   # canonical ids like "exploits_2" -> "exploits"

def short(x, n=60, k=""):
    if k in PRED: x = [pretty(v) for v in x] if isinstance(x, list) else pretty(x)
    s = ", ".join(map(str, x)) if isinstance(x, list) else str(x)
    return s if len(s) <= n else s[:n - 1] + "…"

def show(qid, question, rows, ms, mark, top, verified_only, precision):
    print("\n" + "=" * W); print(TITLE.get(qid, qid)); print(textwrap.fill(f"Domanda: {question}", W))
    info = f"{len(rows)} righe" + (f" in {ms} ms" if ms is not None else "") + (f" | precisione verificata a mano: {precision}" if precision else "")
    print(info); print("-" * W)
    shown = 0
    for i, r in enumerate(rows, 1):
        tag = mark(i, r)
        if verified_only and tag != "V": continue
        fields = "  ".join(f"{k}={short(v, k=k)}" for k, v in r.items() if k not in SKIP)
        print(textwrap.fill(f"[{tag or ' '}] {fields}", W, subsequent_indent="      "))
        ev = r.get("_evidence") or ([{"pub": r.get("publisher"), "date": r.get("date"), "ev": r.get("evidence")}] if r.get("evidence") else [])
        for e in ev[:2 if qid in MULTI else 1]:
            sent = " ".join(str(e.get("ev") or "").split())[:260]
            print(textwrap.fill(f"evidenza [{e.get('pub')}, {e.get('date')}]: \"{sent}\"", W, initial_indent="      ", subsequent_indent="      "))
        shown += 1
        if shown >= top: break

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--offline", action="store_true"); ap.add_argument("--queries", nargs="*", default=DEMO)
    ap.add_argument("--entity", default=""); ap.add_argument("--top", type=int, default=5); ap.add_argument("--verified-only", action="store_true")
    ap.add_argument("--layer3", default="v6_1_conservative"); a = ap.parse_args()
    V = verdicts()
    scores = json.loads((QD / "gate6_scores.json").read_text(encoding="utf-8")) if (QD / "gate6_scores.json").is_file() else {}
    prec = lambda q: (f"{scores[q]['precision_excl_unsure']:.2f}".replace(".", ",") if q in scores and scores[q].get("precision_excl_unsure") is not None else "")
    if a.offline:
        for q in a.queries:
            d = json.loads((QD / f"{q}.json").read_text(encoding="utf-8"))
            show(q, d["q"], d["rows"], d.get("ms"), lambda i, r, q=q: V.get((q, i), ""), a.top, a.verified_only, prec(q))
        return
    from dotenv import load_dotenv; from neo4j import GraphDatabase
    import week10_queries_gate6 as G
    load_dotenv(ROOT / ".env")
    drv = GraphDatabase.driver(os.environ["NEO4J_URI_V61"], auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]))
    Q = {q["id"]: q for q in G.Q}
    with drv.session(database=os.getenv("NEO4J_DATABASE", "neo4j")) as s:
        todo = [("Q04", {"name": a.entity.casefold()})] if a.entity else [(q, Q[q]["p"]) for q in a.queries]
        for qid, params in todo:
            q = Q[qid]; t = time.time()
            rows = [dict(r) for r in s.run(q["cy"], l=a.layer3, **params)]; ms = round((time.time() - t) * 1000)
            for r in rows:
                if r.get("aids"): r["_evidence"] = G.evidence(s, [x for x in r["aids"] if x][:2 if qid in MULTI else 1])
            saved = json.loads((QD / f"{qid}.json").read_text(encoding="utf-8"))["rows"] if (QD / f"{qid}.json").is_file() and not a.entity else []
            key = lambda r: json.dumps({k: v for k, v in r.items() if k not in SKIP}, sort_keys=True, default=str)
            pos = {key(r): i for i, r in enumerate(saved, 1)}
            mark = (lambda i, r, qid=qid: V.get((qid, pos.get(key(r), -1)), "")) if not a.entity else (lambda i, r: "")
            question = q["q"] if not a.entity else f"Vista unificata su '{a.entity}': cosa fa e verso chi, con gli editori di ogni fatto"
            show(qid if not a.entity else "Q04", question, rows, ms, mark, a.top, a.verified_only, prec(qid) if not a.entity else "")
    drv.close()

if __name__ == "__main__":
    main()
