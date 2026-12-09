"""Week 12 — pre-demo check of the v6.1 graph in Neo4j (for the Neo4j demo to the co-supervisor, December 2026).

Read-only: it writes nothing to Neo4j. It checks that the v6.1 graph is loaded with the frozen counts reported in the
thesis (Sections 5.x, layer 3 conservative policy), re-runs the 20 frozen Gate 6 queries and compares every row with the
saved outputs (outputs/week10/v6_1/queries/Qxx.json), and runs a few exploratory queries used only in the demo
(E1–E6, never reported as results). Output: outputs/week12/demo_check/demo_check.json and demo_check.md.

  docker start neo4j-v61
  python src/week12_demo_check.py
"""
from __future__ import annotations
import json, os, sys, time
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from week10_queries_gate6 import Q, evidence  # frozen Gate 6 queries

L = "v6_1_conservative"
SAVED = ROOT / "outputs/week10/v6_1/queries"
OUT = ROOT / "outputs/week12/demo_check"

EXPECTED = {  # values reported in the thesis for the v6.1 graph, conservative layer 3
    "reports": 988, "chunks": 24570, "canonical_entities": 114521, "same_as": 1567,
    "possibly_same_as": 432, "distinct_from": 51338, "observed_relations": 44466}
HEALTH = {
    "reports": "MATCH (n:Report) RETURN count(n) AS n",
    "chunks": "MATCH (n:Chunk) RETURN count(n) AS n",
    "relation_assertions": "MATCH (n:RelationAssertion) RETURN count(n) AS n",
    "canonical_entities": "MATCH (n:CanonicalEntity {layer3:$l}) RETURN count(n) AS n",
    "name_groups": "MATCH (n:NameGroup {layer3:$l}) RETURN count(n) AS n",
    "same_as": "MATCH (g:NameGroup {layer3:$l})-[d:SAME_AS]->(:NameGroup) RETURN count(d) AS n",
    "possibly_same_as": "MATCH (g:NameGroup {layer3:$l})-[d:POSSIBLY_SAME_AS]->(:NameGroup) RETURN count(d) AS n",
    "distinct_from": "MATCH (g:NameGroup {layer3:$l})-[d:DISTINCT_FROM]->(:NameGroup) RETURN count(d) AS n",
    "observed_relations": "MATCH ()-[r:OBSERVED_RELATION {layer3:$l}]->() RETURN count(r) AS n",
    "observed_multi_report": "MATCH ()-[r:OBSERVED_RELATION {layer3:$l}]->() WHERE r.n_reports > 1 RETURN count(r) AS n",
    "layer3_versions": "MATCH (c:CanonicalEntity) RETURN collect(DISTINCT c.layer3) AS n",
}
EXTRA = [  # exploratory, demo only
 dict(id="E1", q="Quali entità canoniche portano i nomi del gruppo APT28 (Fancy Bear, Sofacy, Sednit, Pawn Storm…)?", p={"names": ["apt28", "apt 28", "apt-28", "fancy bear", "sofacy", "sednit", "pawn storm", "strontium", "forest blizzard", "tsar team"]},
      cy="""MATCH (c:CanonicalEntity {layer3:$l}) WHERE any(a IN c.aliases WHERE a IN $names)
  RETURN c.name AS entity, c.kind AS kind, c.aliases[..10] AS aliases, c.n_reports AS reports ORDER BY reports DESC LIMIT 15"""),
 dict(id="E2", q="In quali anni e da quali editori è citato APT28?", p={"name": "apt28"},
      cy="""MATCH (c:CanonicalEntity {layer3:$l}) WHERE $name IN c.aliases
  MATCH (rep:Report)-[:HAS_CHUNK]->(:Chunk)-[:HAS_ENTITY_MENTION]->(:EntityMention)-[:RESOLVES_TO]->(c)
  RETURN CASE WHEN rep.date CONTAINS '/' THEN right(rep.date, 4) ELSE left(rep.date, 4) END AS year,
         count(DISTINCT rep) AS reports, collect(DISTINCT rep.publisher_raw)[..8] AS publishers ORDER BY year"""),
 dict(id="E3", q="Quali fusioni il modello ha confermato ma il grafo lascia come POSSIBLY_SAME_AS?", p={},
      cy="""MATCH (g:NameGroup {layer3:$l})-[d:POSSIBLY_SAME_AS]->(h:NameGroup)
  RETURN g.name_key AS name, h.name_key AS other, d.stage AS stage, d.score AS score ORDER BY score DESC LIMIT 20"""),
 dict(id="E4", q="Quali relazioni di attori sono espresse con incertezza (hedged) nei report?", p={},
      cy="""MATCH (a:CanonicalEntity {layer3:$l, kind:'ACTOR'})-[r:OBSERVED_RELATION {layer3:$l}]->(b:CanonicalEntity)
  WHERE r.n_hedged > 0 AND r.polarity = 'positive'
  RETURN a.name AS subject, r.predicate AS predicate, b.name AS object, r.n_hedged AS hedged, r.n_assertions AS assertions,
         r.assertion_ids[..2] AS aids ORDER BY hedged DESC, assertions DESC LIMIT 15"""),
 dict(id="E5", q="Che nomi ha Lazarus nel grafo? (alias contesi tra vendor, es. APT37)", p={"name": "lazarus group"},
      cy="""MATCH (c:CanonicalEntity {layer3:$l}) WHERE $name IN c.aliases
  RETURN c.name AS entity, c.aliases[..25] AS aliases, c.n_reports AS reports"""),
 dict(id="E6", q="Che cosa dicono i report su un attore qualsiasi (vista Q04 su Lazarus)?", p={"name": "lazarus group"},
      cy=next(q["cy"] for q in Q if q["id"] == "Q04")),
]
VIEWS = {  # the 'graph' versions in docs/DEMO_CYPHER.md, counted instead of drawn
 "V1_apt28_2report_facts": ("""MATCH (c:CanonicalEntity {layer3:$l}) WHERE 'apt28' IN c.aliases
  MATCH p = (c)-[r:OBSERVED_RELATION {layer3:$l}]->(t:CanonicalEntity) WHERE r.polarity = 'positive' AND r.n_reports >= 2 RETURN count(p) AS n""", {}),
 "V2_paths_apt28_apt29": ("""MATCH (x:CanonicalEntity {layer3:$l}) WHERE 'apt28' IN x.aliases MATCH (y:CanonicalEntity {layer3:$l}) WHERE 'apt29' IN y.aliases
  MATCH p = allShortestPaths((x)-[:OBSERVED_RELATION*..4]-(y)) RETURN count(p) AS n""", {}),
 "V3_plugx_actors": ("""MATCH (m:CanonicalEntity {layer3:$l}) WHERE 'plugx' IN m.aliases
  MATCH p = (a:CanonicalEntity {layer3:$l, kind:'ACTOR'})-[r:OBSERVED_RELATION {layer3:$l}]->(m) WHERE r.polarity = 'positive' RETURN count(p) AS n""", {}),
 "V4_actor_malware_cve": ("""MATCH p = (a:CanonicalEntity {layer3:$l, kind:'ACTOR'})-[r1:OBSERVED_RELATION {layer3:$l}]->(m:CanonicalEntity {kind:'MALWARE'})
  -[r2:OBSERVED_RELATION {layer3:$l}]->(v:CanonicalEntity {kind:'IOC_CVE'})
  WHERE r1.polarity = 'positive' AND r2.polarity = 'positive' AND none(x IN r1.report_ids WHERE x IN r2.report_ids) RETURN count(p) AS n""", {}),
}

def norm(rows):
    return json.dumps([{k: v for k, v in r.items() if k != "_evidence"} for r in rows], sort_keys=True, ensure_ascii=False, default=str)

def main():
    load_dotenv(ROOT / ".env")
    drv = GraphDatabase.driver(os.environ["NEO4J_URI_V61"], auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]))
    OUT.mkdir(parents=True, exist_ok=True)
    res = {"layer3": L, "health": {}, "gate6": {}, "extra": {}, "views": {}}
    with drv.session(database=os.getenv("NEO4J_DATABASE", "neo4j")) as s:
        for k, cy in HEALTH.items():
            n = s.run(cy, l=L).single()["n"]
            res["health"][k] = {"value": n, "expected": EXPECTED.get(k), "ok": None if k not in EXPECTED else n == EXPECTED[k]}
            print(f"{k:24} {n}" + ("" if k not in EXPECTED else ("  OK" if n == EXPECTED[k] else f"  ATTESO {EXPECTED[k]}")), flush=True)
        for q in Q:
            t = time.time(); rows = [dict(r) for r in s.run(q["cy"], l=L, **q["p"])]; ms = round((time.time() - t) * 1000)
            saved = json.loads((SAVED / f"{q['id']}.json").read_text(encoding="utf-8"))["rows"]
            same = norm(rows) == norm(json.loads(json.dumps(saved)))
            same_set = sorted(norm([r]) for r in rows) == sorted(norm([r]) for r in saved)
            res["gate6"][q["id"]] = {"rows": len(rows), "saved_rows": len(saved), "identical": same, "same_rows_any_order": same_set, "ms": ms}
            print(f"{q['id']} {len(rows):3} righe (salvate {len(saved):3}) {'IDENTICHE' if same else ('stesse righe, ordine diverso' if same_set else 'DIVERSE')} {ms} ms", flush=True)
        for e in EXTRA:
            t = time.time(); rows = [dict(r) for r in s.run(e["cy"], l=L, **e["p"])]; ms = round((time.time() - t) * 1000)
            for r in rows:
                if r.get("aids"): r["_evidence"] = evidence(s, [x for x in r["aids"] if x][:1])
            res["extra"][e["id"]] = {"q": e["q"], "p": e["p"], "cypher": e["cy"].strip(), "ms": ms, "rows": rows}
            print(f"{e['id']} {len(rows):3} righe {ms} ms  {e['q']}", flush=True)
        for k, (cy, p) in VIEWS.items():
            res["views"][k] = s.run(cy, l=L, **p).single()["n"]; print(f"{k:24} {res['views'][k]} percorsi", flush=True)
    drv.close()
    (OUT / "demo_check.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    bad_h = [k for k, v in res["health"].items() if v["ok"] is False]
    bad_q = [k for k, v in res["gate6"].items() if not v["same_rows_any_order"]]
    md = [f"# Controllo pre-demo — grafo {L}", "", f"Conteggi diversi dalla tesi: {bad_h or 'nessuno'}",
          f"Query del Cancello 6 con righe diverse da quelle congelate: {bad_q or 'nessuna'}", "",
          "| Query | righe | salvate | esito | ms |", "|---|---|---|---|---|"]
    md += [f"| {k} | {v['rows']} | {v['saved_rows']} | {'identiche' if v['identical'] else ('ordine diverso' if v['same_rows_any_order'] else 'DIVERSE')} | {v['ms']} |" for k, v in res["gate6"].items()]
    (OUT / "demo_check.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\nCONTEGGI:", "OK" if not bad_h else f"DIVERSI {bad_h}", "| QUERY:", "OK" if not bad_q else f"DIVERSE {bad_q}", "| scritto", OUT.relative_to(ROOT))

if __name__ == "__main__":
    main()
