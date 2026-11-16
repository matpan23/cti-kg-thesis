# Week 3 â€” Evidence Graph v1

Schema:

```text
(:Report)-[:HAS_CHUNK]->(:Chunk)

(:Chunk)-[:HAS_EVIDENCE_SPAN]->(:EvidenceSpan)
(:Chunk)-[:HAS_ENTITY_MENTION]->(:EntityMention)
(:Chunk)-[:HAS_EVENT_MENTION]->(:EventMention)
(:Chunk)-[:HAS_ASSERTION]->(:RelationAssertion)

(:EntityMention)-[:EVIDENCED_BY]->(:EvidenceSpan)
(:EventMention)-[:EVIDENCED_BY]->(:EvidenceSpan)

(:RelationAssertion)-[:SUBJECT]->(:EntityMention|EventMention)
(:RelationAssertion)-[:OBJECT]->(:EntityMention)
(:RelationAssertion)-[:EVIDENCED_BY]->(:EvidenceSpan)
```

## AutoritÃ  testuale

- `chunks.jsonl` congelato dalla Week 2 Ã¨ la fonte testuale operativa autorevole.
- `Report.text` viene ricostruito deterministicamente dai chunk congelati usando gli offset assoluti.
- Il loader fallisce in caso di gap, overlap incoerente o SHA-256 del report ricostruito diverso dal `document_sha256`.
- Gli `EvidenceSpan` sono sempre slice esatte del chunk congelato.
- Gli snapshot `document_text/*.txt` non sono usati come autoritÃ  di caricamento, perchÃ© il diagnostico Week 3 ha trovato 1 snapshot mancante e 15 mismatch locali pur con `chunks.jsonl` frozen integro.

## ID deterministici

```text
Report:
<report_id>

Chunk:
<chunk_id>

EvidenceSpan:
<report_id>::SPAN::<absolute_start>:<absolute_end_exclusive>

EntityMention:
<chunk_id>::ENTITY::<local_id>

EventMention:
<chunk_id>::EVENT::<local_id>

RelationAssertion entity relation:
<chunk_id>::ENTITY_RELATION::<local_id>

RelationAssertion event argument:
<chunk_id>::EVENT_ARGUMENT::<local_id>
```

## ImmutabilitÃ  semantica

Week 3 non esegue:
- canonicalizzazione;
- entity resolution;
- SAME_AS;
- merge cross-report;
- inferenza di relazioni.

Carica esclusivamente la baseline grounded congelata della Week 2.
