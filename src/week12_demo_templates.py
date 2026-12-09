"""Week 12 — checks the query templates of the demo script ("Scrivere una query nuova") on the v6.1 graph. Read-only.

  python src/week12_demo_templates.py      ->  outputs/week12/demo_check/templates.json
"""
from __future__ import annotations
import json, os, time
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parents[1]
L = "v6_1_conservative"
T = {
 "T1_trova_entita": ("""MATCH (c:CanonicalEntity {layer3:$l})
WHERE any(a IN c.aliases WHERE a CONTAINS $testo)
RETURN c.name AS entita, c.kind AS tipo, c.aliases[..8] AS alias, c.n_reports AS report
ORDER BY report DESC LIMIT 10""", {"testo": "turla"}),
 "T2_chi_usa": ("""MATCH (m:CanonicalEntity {layer3:$l}) WHERE $nome IN m.aliases
MATCH (a:CanonicalEntity {layer3:$l})-[r:OBSERVED_RELATION {layer3:$l}]->(m)
WHERE r.polarity = 'positive'
RETURN a.name AS chi, a.kind AS tipo, r.predicate AS relazione, r.n_reports AS report
ORDER BY report DESC, chi LIMIT 15""", {"nome": "cobalt strike"}),
 "T3_cosa_dice_un_vendor": ("""MATCH (c:CanonicalEntity {layer3:$l}) WHERE $nome IN c.aliases
MATCH (c)-[r:OBSERVED_RELATION {layer3:$l}]-(t:CanonicalEntity)
UNWIND r.assertion_ids AS aid
MATCH (x:RelationAssertion {assertion_id:aid})
MATCH (rep:Report {report_id:x.report_id})
WHERE toLower(rep.publisher_raw) CONTAINS $vendor
RETURN x.subject_surface AS soggetto, x.predicate AS predicato, x.object_surface AS oggetto,
       x.evidence_text_original AS frase, rep.date AS data
LIMIT 15""", {"nome": "turla", "vendor": "kaspersky"}),
 "T4_report_per_periodo": ("""MATCH (c:CanonicalEntity {layer3:$l}) WHERE $nome IN c.aliases
MATCH (rep:Report)-[:HAS_CHUNK]->(:Chunk)-[:HAS_ENTITY_MENTION]->(:EntityMention)-[:RESOLVES_TO]->(c)
WITH DISTINCT rep, CASE WHEN rep.date CONTAINS '/' THEN right(rep.date, 4) ELSE left(rep.date, 4) END AS anno
WHERE anno >= $da
RETURN anno, rep.publisher_raw AS editore, rep.title AS titolo
ORDER BY anno LIMIT 20""", {"nome": "apt29", "da": "2020"}),
 "T5_bersagli": ("""MATCH (a:CanonicalEntity {layer3:$l, kind:'ACTOR'})-[r:OBSERVED_RELATION {layer3:$l}]->(t:CanonicalEntity)
WHERE r.polarity = 'positive' AND r.predicate CONTAINS 'target' AND toLower(t.name) CONTAINS $testo
RETURN a.name AS attore, r.predicate AS relazione, t.name AS bersaglio, r.n_reports AS report
ORDER BY report DESC, attore LIMIT 15""", {"testo": "ukrain"}),
 "T6_collegamento": ("""MATCH (x:CanonicalEntity {layer3:$l}) WHERE $a IN x.aliases
MATCH (y:CanonicalEntity {layer3:$l}) WHERE $b IN y.aliases
MATCH p = allShortestPaths((x)-[:OBSERVED_RELATION*..4]-(y))
RETURN [n IN nodes(p) | n.name] AS percorso, [r IN relationships(p) | r.predicate] AS relazioni
LIMIT 5""", {"a": "turla", "b": "apt29"}),
 "T7_chi_cita_cve": ("""MATCH (v:CanonicalEntity {layer3:$l}) WHERE $nome IN v.aliases
MATCH (rep:Report)-[:HAS_CHUNK]->(:Chunk)-[:HAS_ENTITY_MENTION]->(:EntityMention)-[:RESOLVES_TO]->(v)
RETURN rep.publisher_raw AS editore, rep.date AS data, rep.title AS titolo
ORDER BY data LIMIT 20""", {"nome": "cve-2017-11882"}),
 "T8_nomi_e_decisioni": ("""MATCH (c:CanonicalEntity {layer3:$l}) WHERE $nome IN c.aliases
MATCH (g:NameGroup {layer3:$l})-[:PART_OF]->(c)
OPTIONAL MATCH (g)-[d:SAME_AS|POSSIBLY_SAME_AS]-(h:NameGroup)
RETURN g.name_key AS nome, type(d) AS decisione, h.name_key AS altro, d.stage AS regola
LIMIT 25""", {"nome": "turla"}),
}

def main():
    load_dotenv(ROOT / ".env")
    drv = GraphDatabase.driver(os.environ["NEO4J_URI_V61"], auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]))
    out = {}
    with drv.session(database=os.getenv("NEO4J_DATABASE", "neo4j")) as s:
        for k, (cy, p) in T.items():
            t = time.time()
            try:
                rows = [dict(r) for r in s.run(cy, l=L, **p)]; err = None
            except Exception as e:
                rows, err = [], str(e)[:300]
            ms = round((time.time() - t) * 1000)
            out[k] = {"params": p, "ms": ms, "error": err, "rows": rows}
            print(f"{k:24} {len(rows):3} righe {ms:5} ms" + (f"  ERRORE: {err}" if err else ""), flush=True)
    drv.close()
    d = ROOT / "outputs/week12/demo_check"; d.mkdir(parents=True, exist_ok=True)
    (d / "templates.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print("scritto", (d / "templates.json").relative_to(ROOT))

if __name__ == "__main__":
    main()
