# Demo — query Cypher da incollare nel Neo4j Browser (grafo v6.1)

Apri il Browser del container v6.1: http://localhost:7475 (bolt sulla porta 7688). Prima di tutto imposta i parametri, una volta sola:

```cypher
:params {l: 'v6_1_conservative', name: 'apt28', a: 'apt28', b: 'apt29', names: ['apt28', 'apt29', 'apt-28']}
```

Per cambiare entità nella vista unificata: `:param name => 'lazarus group'` (nomi in minuscolo, come gli alias).

Le query sono identiche a quelle del Cancello 6 (`src/week10_queries_gate6.py`). Restituiscono tabelle; le versioni 'grafo' in fondo restituiscono percorsi, che il Browser disegna.

## Q04 — Vista unificata su APT28 (tabella)

_Vista unificata su APT28: cosa fa e verso chi, con gli editori che sostengono ogni fatto_

```cypher
MATCH (c:CanonicalEntity {layer3:$l}) WHERE $name IN c.aliases MATCH (c)-[r:OBSERVED_RELATION {layer3:$l}]->(t:CanonicalEntity) WHERE r.polarity='positive'
  UNWIND r.report_ids AS rid MATCH (rep:Report {report_id:rid})
  RETURN t.name AS target, t.kind AS kind, r.predicate AS predicate, count(DISTINCT rep) AS reports,
         collect(DISTINCT rep.publisher_raw) AS publishers, r.assertion_ids[..2] AS aids
  ORDER BY reports DESC, target LIMIT 15
```

## Q13 — Provenienza APT28 -> malware

_Da quali frasi, report ed editori deriva la relazione tra APT28 e i malware che usa?_

```cypher
MATCH (c:CanonicalEntity {layer3:$l}) WHERE $name IN c.aliases MATCH (c)-[r:OBSERVED_RELATION {layer3:$l}]->(t:CanonicalEntity {kind:'MALWARE'}) WHERE r.polarity='positive'
  WITH t, r ORDER BY r.n_assertions DESC LIMIT 5
  UNWIND r.assertion_ids AS aid MATCH (x:RelationAssertion {assertion_id:aid}) MATCH (rep:Report {report_id:x.report_id})
  RETURN t.name AS malware, x.predicate AS predicate, x.evidence_text_original AS evidence, rep.publisher_raw AS publisher, rep.date AS date, aid AS assertion_id
  LIMIT 15
```

## Q11 — Fatti confermati da più report

_Quali fatti (relazioni) sono confermati da più report?_

```cypher
MATCH (a:CanonicalEntity)-[r:OBSERVED_RELATION {layer3:$l}]->(b:CanonicalEntity)
  WHERE r.n_reports >= 3 AND a.kind <> 'OTHER' AND r.polarity='positive'
  RETURN a.name AS subject, r.predicate AS predicate, b.name AS object, r.n_reports AS reports, r.assertion_ids[..2] AS aids
  ORDER BY reports DESC, subject LIMIT 15
```

## Q15 — Nomi tenuti distinti da APT28/APT29

_Quali nomi simili ad APT28/APT29 sono stati tenuti separati, e da quale regola?_

```cypher
MATCH (g:NameGroup {layer3:$l})-[d:DISTINCT_FROM]-(h:NameGroup) WHERE g.name_key IN $names
  RETURN g.name_key AS name, h.name_key AS kept_distinct_from, d.stage AS rule ORDER BY name, kept_distinct_from LIMIT 20
```

## Q16 — Malware usati da più attori (multi-hop)

_Quali malware sono usati da più attori diversi, secondo report diversi?_

```cypher
MATCH (a:CanonicalEntity {layer3:$l, kind:'ACTOR'})-[r:OBSERVED_RELATION {layer3:$l}]->(m:CanonicalEntity {kind:'MALWARE'})
  WHERE r.polarity='positive' AND m.n_reports >= 3
  WITH m, collect(DISTINCT a.name) AS actors, collect(r.report_ids) AS rs, collect(r.assertion_ids[0]) AS aids
  WITH m, actors, aids, reduce(s=[], x IN rs | s + [y IN x WHERE NOT y IN s]) AS reports
  WHERE size(actors) >= 2 AND size(reports) >= 2
  RETURN m.name AS malware, actors[..8] AS actors, size(reports) AS reports, aids[..3] AS aids ORDER BY size(actors) DESC, reports DESC LIMIT 10
```

## Q18 — Attore -> malware -> CVE da report diversi (multi-hop)

_Catene attore → malware → vulnerabilità i cui due passi provengono da report diversi_

```cypher
MATCH (a:CanonicalEntity {layer3:$l, kind:'ACTOR'})-[r1:OBSERVED_RELATION {layer3:$l}]->(m:CanonicalEntity {kind:'MALWARE'})
        -[r2:OBSERVED_RELATION {layer3:$l}]->(v:CanonicalEntity {kind:'IOC_CVE'})
  WHERE r1.polarity='positive' AND r2.polarity='positive' AND none(x IN r1.report_ids WHERE x IN r2.report_ids)
  RETURN a.name AS actor, r1.predicate AS p1, m.name AS malware, r2.predicate AS p2, v.name AS cve,
         r1.report_ids[..2] AS reports_hop1, r2.report_ids[..2] AS reports_hop2, [r1.assertion_ids[0], r2.assertion_ids[0]] AS aids
  ORDER BY actor LIMIT 15
```

## Q20 — Percorso APT28 <-> APT29 (multi-hop)

_Come sono collegati APT28 e APT29 nel grafo (percorso più breve tra relazioni osservate)?_

```cypher
MATCH (x:CanonicalEntity {layer3:$l}) WHERE $a IN x.aliases MATCH (y:CanonicalEntity {layer3:$l}) WHERE $b IN y.aliases
  MATCH p = allShortestPaths((x)-[:OBSERVED_RELATION*..4]-(y))
  WITH p LIMIT 5
  RETURN [n IN nodes(p) | n.name] AS path, [r IN relationships(p) | r.predicate] AS predicates,
         [r IN relationships(p) | r.report_ids[0]] AS reports, [r IN relationships(p) | r.assertion_ids[0]] AS aids
```

## Versioni grafo (per la visualizzazione nel Browser)

Vista unificata su APT28, solo fatti sostenuti da almeno 2 report:

```cypher
MATCH (c:CanonicalEntity {layer3:$l}) WHERE $name IN c.aliases
MATCH p = (c)-[r:OBSERVED_RELATION {layer3:$l}]->(t:CanonicalEntity)
WHERE r.polarity = 'positive' AND r.n_reports >= 2
RETURN p LIMIT 25
```

Percorsi tra APT28 e APT29:

```cypher
MATCH (x:CanonicalEntity {layer3:$l}) WHERE $a IN x.aliases
MATCH (y:CanonicalEntity {layer3:$l}) WHERE $b IN y.aliases
MATCH p = allShortestPaths((x)-[:OBSERVED_RELATION*..4]-(y))
RETURN p LIMIT 5
```

PlugX e gli attori che lo usano:

```cypher
MATCH (m:CanonicalEntity {layer3:$l}) WHERE 'plugx' IN m.aliases
MATCH p = (a:CanonicalEntity {layer3:$l, kind:'ACTOR'})-[r:OBSERVED_RELATION {layer3:$l}]->(m)
WHERE r.polarity = 'positive'
RETURN p LIMIT 25
```

Catene attore -> malware -> CVE con i due passi da report diversi:

```cypher
MATCH p = (a:CanonicalEntity {layer3:$l, kind:'ACTOR'})-[r1:OBSERVED_RELATION {layer3:$l}]->(m:CanonicalEntity {kind:'MALWARE'})
          -[r2:OBSERVED_RELATION {layer3:$l}]->(v:CanonicalEntity {kind:'IOC_CVE'})
WHERE r1.polarity = 'positive' AND r2.polarity = 'positive' AND none(x IN r1.report_ids WHERE x IN r2.report_ids)
RETURN p LIMIT 15
```

Evidenza di un fatto (sostituisci l'assertion_id con uno della colonna `aids`):

```cypher
MATCH (x:RelationAssertion {assertion_id: 'AN:fb15f1de386ed3102956ff732b50c35ef56548b5::chunk-00001::ENTITY_RELATION::R1'})
MATCH (rep:Report {report_id: x.report_id})
RETURN x.subject_surface, x.predicate, x.object_surface, x.evidence_text_original, rep.publisher_raw, rep.date, rep.title
```
