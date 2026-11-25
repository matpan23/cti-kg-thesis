"""Weeks 9–10 — load layer 3 (built by week9_layer3_build.py) into Neo4j on top of layer 1.

Nodes:   (:CanonicalEntity {canonical_id, kind, name, aliases[], n_mentions, n_reports, first_date, last_date, layer3})
         (:NameGroup {name_key, layer3})
Edges:   (:EntityMention)-[:RESOLVES_TO {layer3}]->(:CanonicalEntity)
         (:NameGroup)-[:PART_OF {layer3}]->(:CanonicalEntity)
         (:NameGroup)-[:SAME_AS | :POSSIBLY_SAME_AS | :DISTINCT_FROM {stage, score, layer3}]->(:NameGroup)
         (:CanonicalEntity)-[:OBSERVED_RELATION {predicate, canonical_predicate_id, norm_key, polarity, n_assertions,
                              n_hedged, n_reports, report_ids[], assertion_ids[], layer3}]->(:CanonicalEntity)
layer3 = "<tag>_<policy>" lets several layer-3 versions coexist; --replace deletes that version first.
Layer 1 is never modified. Run on Windows with Neo4j running (NEO4J_URI / NEO4J_USER / NEO4J_PASSWORD in .env).
Usage: python src/week9_layer3_load.py --dir outputs/week9/layer3_v5_2_conservative [--replace]
"""
from __future__ import annotations
import argparse, json, os, time
from pathlib import Path
from dotenv import load_dotenv
from neo4j import GraphDatabase
from week6_er_common import ROOT, read_csv

B = 5000
CONSTRAINTS = [
    "CREATE CONSTRAINT canonical_entity_id IF NOT EXISTS FOR (n:CanonicalEntity) REQUIRE n.canonical_id IS UNIQUE",
    "CREATE CONSTRAINT name_group_key IF NOT EXISTS FOR (n:NameGroup) REQUIRE (n.layer3, n.name_key) IS UNIQUE",
    "CREATE INDEX canonical_entity_kind IF NOT EXISTS FOR (n:CanonicalEntity) ON (n.kind)",
    "CREATE INDEX canonical_entity_layer3 IF NOT EXISTS FOR (n:CanonicalEntity) ON (n.layer3)",
]

def batches(rows):
    for i in range(0, len(rows), B): yield rows[i:i + B]

def run(s, q, rows, label):
    t = time.time(); n = 0
    for b in batches(rows):
        s.run(q, rows=b).consume(); n += len(b)
    print(f"{label}: {n} rows in {time.time() - t:.0f}s", flush=True)

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", required=True); ap.add_argument("--replace", action="store_true")
    ap.add_argument("--uri-env", default="NEO4J_URI", help="NEO4J_URI_V61 for the v6.1 instance"); a = ap.parse_args()
    d = ROOT / a.dir; summ = json.loads((d / "build_summary.json").read_text(encoding="utf-8"))
    L3 = f"{summ['tag']}_{summ['policy']}"
    load_dotenv(ROOT / ".env")
    drv = GraphDatabase.driver(os.environ[a.uri_env], auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]))
    with drv.session(database=os.getenv("NEO4J_DATABASE", "neo4j")) as s:
        for c in CONSTRAINTS: s.run(c).consume()
        n1 = s.run("MATCH (m:EntityMention) RETURN count(m) AS n").single()["n"]
        print("layer-1 EntityMention nodes:", n1, "| mentions in build:", summ["mentions"])
        if n1 != summ["mentions"]:
            raise SystemExit("Layer 1 in Neo4j does not match the extraction used for this layer 3: load the right layer 1 first")
        existing = s.run("MATCH (c:CanonicalEntity {layer3:$l}) RETURN count(c) AS n", l=L3).single()["n"]
        if existing and not a.replace: raise SystemExit(f"layer3={L3} already loaded ({existing} entities); use --replace")
        if existing:
            for lab in ("CanonicalEntity", "NameGroup"):
                s.run(f"MATCH (n:{lab} {{layer3:$l}}) CALL (n) {{ DETACH DELETE n }} IN TRANSACTIONS OF 10000 ROWS", l=L3).consume()
            print("deleted previous", L3)
        ce = read_csv(d / "canonical_entities.csv")
        for r in ce:
            r["aliases"] = r["aliases"].split("|") if r["aliases"] else []
            for k in ("n_aliases", "n_mentions", "n_reports"): r[k] = int(r[k])
        run(s, """UNWIND $rows AS r CREATE (c:CanonicalEntity {canonical_id:r.canonical_id, kind:r.kind, name:r.name, aliases:r.aliases,
                  n_aliases:r.n_aliases, n_mentions:r.n_mentions, n_reports:r.n_reports, first_date:r.first_date, last_date:r.last_date,
                  layer3:$l})""".replace("$l", f"'{L3}'"), ce, "CanonicalEntity")
        run(s, f"""UNWIND $rows AS r MATCH (m:EntityMention {{mention_id:r.mention_id}}) MATCH (c:CanonicalEntity {{canonical_id:r.canonical_id}})
                  CREATE (m)-[:RESOLVES_TO {{layer3:'{L3}'}}]->(c)""", read_csv(d / "resolves_to.csv"), "RESOLVES_TO")
        ng = read_csv(d / "name_groups.csv")
        for r in ng: r["n_mentions"] = int(r["n_mentions"])
        run(s, f"""UNWIND $rows AS r MATCH (c:CanonicalEntity {{canonical_id:r.canonical_id}})
                  CREATE (g:NameGroup {{name_key:r.name_key, n_mentions:r.n_mentions, layer3:'{L3}'}})-[:PART_OF {{layer3:'{L3}'}}]->(c)""", ng, "NameGroup")
        ie = read_csv(d / "identity_edges.csv")
        for t in ("SAME_AS", "POSSIBLY_SAME_AS", "DISTINCT_FROM"):
            rows = [{**r, "score": float(r["score"])} for r in ie if r["type"] == t]
            run(s, f"""UNWIND $rows AS r MATCH (a:NameGroup {{layer3:'{L3}', name_key:r.a}}) MATCH (b:NameGroup {{layer3:'{L3}', name_key:r.b}})
                      CREATE (a)-[:{t} {{stage:r.stage, score:r.score, layer3:'{L3}'}}]->(b)""", rows, t)
        orl = read_csv(d / "observed_relations.csv")
        for r in orl:
            for k in ("n_assertions", "n_hedged", "n_reports"): r[k] = int(r[k])
            r["report_ids"] = r["report_ids"].split("|"); r["assertion_ids"] = r["assertion_ids"].split("|")
        run(s, f"""UNWIND $rows AS r MATCH (a:CanonicalEntity {{canonical_id:r.src}}) MATCH (b:CanonicalEntity {{canonical_id:r.dst}})
                  CREATE (a)-[:OBSERVED_RELATION {{predicate:r.predicate, canonical_predicate_id:r.canonical_predicate_id, norm_key:r.norm_key,
                  polarity:r.polarity, n_assertions:r.n_assertions, n_hedged:r.n_hedged, n_reports:r.n_reports,
                  report_ids:r.report_ids, assertion_ids:r.assertion_ids, layer3:'{L3}'}}]->(b)""", orl, "OBSERVED_RELATION")
        # verification
        chk = s.run(f"""MATCH (m:EntityMention) WHERE NOT (m)-[:RESOLVES_TO {{layer3:'{L3}'}}]->() RETURN count(m) AS unresolved""").single()["unresolved"]
        bad = s.run(f"""MATCH ()-[r:OBSERVED_RELATION {{layer3:'{L3}'}}]->() UNWIND r.assertion_ids AS aid
                       OPTIONAL MATCH (x:RelationAssertion {{assertion_id:aid}}) WITH aid, x WHERE x IS NULL RETURN count(aid) AS missing""").single()["missing"]
        print(json.dumps({"layer3": L3, "mentions_without_RESOLVES_TO": chk, "observed_relation_assertion_ids_missing_in_layer1": bad}))
    drv.close()

if __name__ == "__main__":
    main()
