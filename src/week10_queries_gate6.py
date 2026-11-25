"""Week 10 — Gate 6: 20 queries on the v6.1 knowledge graph (layers 1 + 3), 5 of them multi-hop cross-report.

Queries are fixed in this file before being run. Each row of a relation answer carries the layer-1 assertion ids
behind it; the runner attaches the evidence sentence, report, publisher and date of up to 2 assertions per edge,
so every answer can be checked against the text. Correctness protocol (applied after the run, per query): a returned
row is correct if its evidence supports it; for multi-hop rows every hop must be supported and the hops must come
from at least two different reports. Results: outputs/week10/<tag>/queries/Qxx.json + gate6_results.md.
Run on Windows with the v6.1 Neo4j running:
  python src/week10_queries_gate6.py --uri-env NEO4J_URI_V61 --layer3 v6_1_conservative --tag v6_1
"""
from __future__ import annotations
import argparse, json, os, time
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parents[1]
ENT = "(c:CanonicalEntity {layer3:$l}) WHERE $name IN c.aliases"
YEAR = "CASE WHEN rep.date CONTAINS '/' THEN right(rep.date, 4) ELSE left(rep.date, 4) END"  # dates are MM/DD/YYYY or YYYY-MM-DD
REP = "(rep:Report)-[:HAS_CHUNK]->(:Chunk)-[:HAS_ENTITY_MENTION]->(m:EntityMention)"

Q = [
 # ---- A. lookup and identity
 dict(id="Q01", cat="lookup", q="Con quali nomi è chiamato APT28 nel corpus e da quanti editori/report?", p={"name": "apt28"}, cy=f"""
  MATCH {ENT} MATCH {REP}-[:RESOLVES_TO]->(c)
  RETURN c.name AS entity, c.aliases AS aliases, count(DISTINCT rep) AS reports, count(DISTINCT rep.publisher_raw) AS publishers,
         collect(DISTINCT rep.publisher_raw)[..15] AS publisher_sample"""),
 dict(id="Q02", cat="identity", q="Quali decisioni di identità riguardano PlugX (fusioni possibili e separazioni attive)?", p={"name": "plugx"}, cy="""
  MATCH (c:CanonicalEntity {layer3:$l}) WHERE $name IN c.aliases
  MATCH (g:NameGroup {layer3:$l})-[:PART_OF]->(c)
  MATCH (g)-[d:SAME_AS|POSSIBLY_SAME_AS|DISTINCT_FROM]-(h:NameGroup)
  RETURN g.name_key AS name, type(d) AS decision, h.name_key AS other, d.stage AS stage, d.score AS score
  ORDER BY decision, other LIMIT 25"""),
 dict(id="Q03", cat="ioc", q="Quali report ed editori citano CVE-2017-11882 e quali attori compaiono negli stessi report?", p={"name": "cve-2017-11882"}, cy=f"""
  MATCH {ENT} MATCH {REP}-[:RESOLVES_TO]->(c)
  OPTIONAL MATCH (rep)-[:HAS_CHUNK]->(:Chunk)-[:HAS_ENTITY_MENTION]->(:EntityMention)-[:RESOLVES_TO]->(a:CanonicalEntity {{layer3:$l, kind:'ACTOR'}})
  RETURN rep.report_id AS report, rep.publisher_raw AS publisher, rep.date AS date, rep.title AS title, collect(DISTINCT a.name)[..8] AS actors_in_report
  ORDER BY date"""),
 # ---- B. one-hop relations with provenance
 dict(id="Q04", cat="one_hop_cross_report_view", q="Vista unificata su APT28: cosa fa e verso chi, con gli editori che sostengono ogni fatto", p={"name": "apt28"}, cy=f"""
  MATCH {ENT} MATCH (c)-[r:OBSERVED_RELATION {{layer3:$l}}]->(t:CanonicalEntity) WHERE r.polarity='positive'
  UNWIND r.report_ids AS rid MATCH (rep:Report {{report_id:rid}})
  RETURN t.name AS target, t.kind AS kind, r.predicate AS predicate, count(DISTINCT rep) AS reports,
         collect(DISTINCT rep.publisher_raw) AS publishers, r.assertion_ids[..2] AS aids
  ORDER BY reports DESC, target LIMIT 15"""),
 dict(id="Q05", cat="one_hop", q="Chi sfrutta CVE-2017-11882?", p={"name": "cve-2017-11882"}, cy=f"""
  MATCH {ENT} MATCH (a:CanonicalEntity)-[r:OBSERVED_RELATION {{layer3:$l}}]->(c)
  RETURN a.name AS who, a.kind AS kind, r.predicate AS predicate, r.n_assertions AS assertions, r.n_reports AS reports, r.assertion_ids[..2] AS aids
  ORDER BY assertions DESC LIMIT 15"""),
 dict(id="Q06", cat="one_hop", q="Chi o cosa prende di mira APT29?", p={"name": "apt29"}, cy=f"""
  MATCH {ENT} MATCH (c)-[r:OBSERVED_RELATION {{layer3:$l}}]->(t:CanonicalEntity)
  WHERE r.polarity='positive' AND toLower(r.predicate) CONTAINS 'target'
  RETURN t.name AS target, t.kind AS kind, r.predicate AS predicate, r.n_reports AS reports, r.assertion_ids[..2] AS aids
  ORDER BY reports DESC, target LIMIT 15"""),
 dict(id="Q07", cat="one_hop", q="Quali attori sono collegati a PlugX e con quale relazione?", p={"name": "plugx"}, cy=f"""
  MATCH {ENT} MATCH (a:CanonicalEntity {{kind:'ACTOR'}})-[r:OBSERVED_RELATION {{layer3:$l}}]-(c)
  RETURN a.name AS actor, r.predicate AS predicate, startNode(r) = a AS actor_is_subject, r.n_reports AS reports, r.assertion_ids[..2] AS aids
  ORDER BY reports DESC, actor LIMIT 15"""),
 dict(id="Q08", cat="modality", q="Quali relazioni su Winnti sono espresse con incertezza (hedged)?", p={"name": "winnti"}, cy=f"""
  MATCH {ENT} MATCH (c)-[r:OBSERVED_RELATION {{layer3:$l}}]-(t:CanonicalEntity) WHERE r.n_hedged > 0
  RETURN startNode(r).name AS subject, r.predicate AS predicate, endNode(r).name AS object, r.n_hedged AS hedged, r.n_assertions AS assertions, r.assertion_ids[..2] AS aids
  ORDER BY hedged DESC LIMIT 15"""),
 # ---- C. aggregation and time
 dict(id="Q09", cat="aggregation", q="Quali attori sono citati dal maggior numero di report ed editori?", p={}, cy=f"""
  MATCH (c:CanonicalEntity {{layer3:$l, kind:'ACTOR'}}) WHERE c.n_reports >= 15
  MATCH {REP}-[:RESOLVES_TO]->(c)
  RETURN c.name AS actor, count(DISTINCT rep) AS reports, count(DISTINCT rep.publisher_raw) AS publishers ORDER BY publishers DESC, reports DESC LIMIT 10"""),
 dict(id="Q10", cat="temporal", q="In quali anni compaiono i report su Emotet?", p={"name": "emotet"}, cy=f"""
  MATCH {ENT} MATCH {REP}-[:RESOLVES_TO]->(c)
  RETURN {YEAR} AS year, count(DISTINCT rep) AS reports, collect(DISTINCT rep.publisher_raw) AS publishers ORDER BY year"""),
 dict(id="Q11", cat="aggregation", q="Quali fatti (relazioni) sono confermati da più report?", p={}, cy="""
  MATCH (a:CanonicalEntity)-[r:OBSERVED_RELATION {layer3:$l}]->(b:CanonicalEntity)
  WHERE r.n_reports >= 3 AND a.kind <> 'OTHER' AND r.polarity='positive'
  RETURN a.name AS subject, r.predicate AS predicate, b.name AS object, r.n_reports AS reports, r.assertion_ids[..2] AS aids
  ORDER BY reports DESC, subject LIMIT 15"""),
 dict(id="Q12", cat="aggregation", q="Quali CVE sono citate dal maggior numero di editori?", p={}, cy=f"""
  MATCH (c:CanonicalEntity {{layer3:$l, kind:'IOC_CVE'}}) WHERE c.n_reports >= 3
  MATCH {REP}-[:RESOLVES_TO]->(c)
  RETURN c.name AS cve, count(DISTINCT rep) AS reports, count(DISTINCT rep.publisher_raw) AS publishers, min({YEAR}) AS first_year
  ORDER BY publishers DESC, reports DESC LIMIT 10"""),
 # ---- D. provenance and non-merges
 dict(id="Q13", cat="provenance", q="Da quali frasi, report ed editori deriva la relazione tra APT28 e i malware che usa?", p={"name": "apt28"}, cy=f"""
  MATCH {ENT} MATCH (c)-[r:OBSERVED_RELATION {{layer3:$l}}]->(t:CanonicalEntity {{kind:'MALWARE'}}) WHERE r.polarity='positive'
  WITH t, r ORDER BY r.n_assertions DESC LIMIT 5
  UNWIND r.assertion_ids AS aid MATCH (x:RelationAssertion {{assertion_id:aid}}) MATCH (rep:Report {{report_id:x.report_id}})
  RETURN t.name AS malware, x.predicate AS predicate, x.evidence_text_original AS evidence, rep.publisher_raw AS publisher, rep.date AS date, aid AS assertion_id
  LIMIT 15"""),
 dict(id="Q14", cat="negation", q="Quali relazioni sono negate esplicitamente nei report?", p={}, cy="""
  MATCH (a:CanonicalEntity)-[r:OBSERVED_RELATION {layer3:$l}]->(b:CanonicalEntity) WHERE r.polarity='negated'
  RETURN a.name AS subject, r.predicate AS predicate, b.name AS object, r.n_reports AS reports, r.assertion_ids[..2] AS aids
  ORDER BY reports DESC LIMIT 15"""),
 dict(id="Q15", cat="non_merge", q="Quali nomi simili ad APT28/APT29 sono stati tenuti separati, e da quale regola?", p={"names": ["apt28", "apt29", "apt-28"]}, cy="""
  MATCH (g:NameGroup {layer3:$l})-[d:DISTINCT_FROM]-(h:NameGroup) WHERE g.name_key IN $names
  RETURN g.name_key AS name, h.name_key AS kept_distinct_from, d.stage AS rule ORDER BY name, kept_distinct_from LIMIT 20"""),
 # ---- E. multi-hop cross-report (each answer combines >= 2 reports)
 dict(id="Q16", cat="multi_hop_cross_report", q="Quali malware sono usati da più attori diversi, secondo report diversi?", p={}, cy="""
  MATCH (a:CanonicalEntity {layer3:$l, kind:'ACTOR'})-[r:OBSERVED_RELATION {layer3:$l}]->(m:CanonicalEntity {kind:'MALWARE'})
  WHERE r.polarity='positive' AND m.n_reports >= 3
  WITH m, collect(DISTINCT a.name) AS actors, collect(r.report_ids) AS rs, collect(r.assertion_ids[0]) AS aids
  WITH m, actors, aids, reduce(s=[], x IN rs | s + [y IN x WHERE NOT y IN s]) AS reports
  WHERE size(actors) >= 2 AND size(reports) >= 2
  RETURN m.name AS malware, actors[..8] AS actors, size(reports) AS reports, aids[..3] AS aids ORDER BY size(actors) DESC, reports DESC LIMIT 10"""),
 dict(id="Q17", cat="multi_hop_cross_report", q="Quali indicatori (domini, IP, hash) compaiono in report di editori diversi, e quali attori nominano quei report?", p={}, cy="""
  MATCH (i:CanonicalEntity {layer3:$l}) WHERE i.kind IN ['IOC_DOMAIN','IOC_IPV4','IOC_HASH','IOC_URL'] AND i.n_reports >= 2
  MATCH (rep:Report)-[:HAS_CHUNK]->(:Chunk)-[:HAS_ENTITY_MENTION]->(:EntityMention)-[:RESOLVES_TO]->(i)
  WITH i, collect(DISTINCT rep.publisher_raw) AS publishers, collect(DISTINCT rep.report_id) AS rids WHERE size(publishers) >= 2
  MATCH (r2:Report)-[:HAS_CHUNK]->(:Chunk)-[:HAS_ENTITY_MENTION]->(:EntityMention)-[:RESOLVES_TO]->(a:CanonicalEntity {layer3:$l, kind:'ACTOR'})
  WHERE r2.report_id IN rids AND a.n_reports >= 2
  RETURN i.name AS indicator, i.kind AS kind, publishers, size(rids) AS reports, collect(DISTINCT a.name)[..6] AS actors
  ORDER BY size(publishers) DESC, reports DESC LIMIT 10"""),
 dict(id="Q18", cat="multi_hop_cross_report", q="Catene attore → malware → vulnerabilità i cui due passi provengono da report diversi", p={}, cy="""
  MATCH (a:CanonicalEntity {layer3:$l, kind:'ACTOR'})-[r1:OBSERVED_RELATION {layer3:$l}]->(m:CanonicalEntity {kind:'MALWARE'})
        -[r2:OBSERVED_RELATION {layer3:$l}]->(v:CanonicalEntity {kind:'IOC_CVE'})
  WHERE r1.polarity='positive' AND r2.polarity='positive' AND none(x IN r1.report_ids WHERE x IN r2.report_ids)
  RETURN a.name AS actor, r1.predicate AS p1, m.name AS malware, r2.predicate AS p2, v.name AS cve,
         r1.report_ids[..2] AS reports_hop1, r2.report_ids[..2] AS reports_hop2, [r1.assertion_ids[0], r2.assertion_ids[0]] AS aids
  ORDER BY actor LIMIT 15"""),
 dict(id="Q19", cat="multi_hop_cross_report", q="Per chi sfrutta CVE-2017-11882: quali altri malware usano questi attori, secondo altri report?", p={"name": "cve-2017-11882"}, cy=f"""
  MATCH {ENT} MATCH (a:CanonicalEntity {{kind:'ACTOR'}})-[r1:OBSERVED_RELATION {{layer3:$l}}]->(c)
  MATCH (a)-[r2:OBSERVED_RELATION {{layer3:$l}}]->(m:CanonicalEntity {{kind:'MALWARE'}})
  WHERE r2.polarity='positive' AND none(x IN r2.report_ids WHERE x IN r1.report_ids)
  RETURN a.name AS actor, r1.predicate AS p1, m.name AS malware, r2.predicate AS p2, r1.report_ids[..2] AS reports_hop1,
         r2.report_ids[..2] AS reports_hop2, [r1.assertion_ids[0], r2.assertion_ids[0]] AS aids
  ORDER BY actor, malware LIMIT 15"""),
 dict(id="Q20", cat="multi_hop_cross_report", q="Come sono collegati APT28 e APT29 nel grafo (percorso più breve tra relazioni osservate)?", p={"a": "apt28", "b": "apt29"}, cy="""
  MATCH (x:CanonicalEntity {layer3:$l}) WHERE $a IN x.aliases MATCH (y:CanonicalEntity {layer3:$l}) WHERE $b IN y.aliases
  MATCH p = allShortestPaths((x)-[:OBSERVED_RELATION*..4]-(y))
  WITH p LIMIT 5
  RETURN [n IN nodes(p) | n.name] AS path, [r IN relationships(p) | r.predicate] AS predicates,
         [r IN relationships(p) | r.report_ids[0]] AS reports, [r IN relationships(p) | r.assertion_ids[0]] AS aids"""),
]

def evidence(s, aids):
    out = []
    for aid in aids:
        rec = s.run("""MATCH (x:RelationAssertion {assertion_id:$a}) MATCH (rep:Report {report_id:x.report_id})
                       RETURN x.subject_surface AS s, x.predicate AS p, x.object_surface AS o, x.evidence_text_original AS ev,
                              rep.publisher_raw AS pub, rep.date AS date, rep.report_id AS rid""", a=aid).single()
        if rec: out.append({"assertion_id": aid, **dict(rec)})
    return out

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--uri-env", default="NEO4J_URI_V61"); ap.add_argument("--layer3", default="v6_1_conservative")
    ap.add_argument("--tag", default="v6_1"); a = ap.parse_args()
    load_dotenv(ROOT / ".env")
    drv = GraphDatabase.driver(os.environ[a.uri_env], auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]))
    out = ROOT / "outputs/week10" / a.tag / "queries"; out.mkdir(parents=True, exist_ok=True)
    md = [f"# Gate 6 — 20 queries on {a.layer3}\n"]
    with drv.session(database=os.getenv("NEO4J_DATABASE", "neo4j")) as s:
        for q in Q:
            t = time.time()
            rows = [dict(r) for r in s.run(q["cy"], l=a.layer3, **q["p"])]
            ms = round((time.time() - t) * 1000)
            for r in rows:
                if "aids" in r and r["aids"]:
                    r["_evidence"] = evidence(s, [x for x in r["aids"] if x][:2])
            (out / f"{q['id']}.json").write_text(json.dumps({**{k: q[k] for k in ("id", "cat", "q", "p")}, "cypher": q["cy"].strip(),
                                                             "ms": ms, "n_rows": len(rows), "rows": rows}, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
            md.append(f"## {q['id']} ({q['cat']}) — {q['q']}\nrows: {len(rows)}, {ms} ms\n")
            for r in rows[:10]:
                md.append("- " + "; ".join(f"{k}={v}" for k, v in r.items() if k not in ("_evidence", "aids", "aliases"))[:400])
                for e in r.get("_evidence", [])[:1]:
                    md.append(f"  - evidence [{e['pub']} {e['date']}]: {(e['ev'] or '')[:250]}")
            md.append("")
            print(q["id"], len(rows), "rows", ms, "ms", flush=True)
    (out / "gate6_results.md").write_text("\n".join(md), encoding="utf-8")
    drv.close(); print("written", out)

if __name__ == "__main__":
    main()
