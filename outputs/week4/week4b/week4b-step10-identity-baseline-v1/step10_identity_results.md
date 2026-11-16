# Week 4b â€” STEP 10: baseline di identitÃ  / audit ortografico

**Non Ã¨ la canonicalizzazione semantica definitiva.** Nessun merge, Azure, Neo4j o modifica al Gold.

- Predicati raw con identity mapping 1:1: **33,046**.
- Richieste embedding: **33,044**.
- Gruppi candidati HDBSCAN: **1,843**.
- Classi di duplicazione NFKC: **2**, da **4** raw in totale.
- Forme distinte dopo sola NFKC: **33,044** (dato lessicale, NON ratio canonico).
- Predicati semanticamente canonici approvati: **0**.
- `identity_effective_id` conserva un ID diverso per ogni raw; il campo `canonical_predicate_id` resta vuoto.
- NFKC `defines`/`deï¬nes` e `exfiltrated file`/`exï¬ltrated file` sono solo duplicazioni tipografiche candidate.
- Per la canonicalizzazione semantica servono decisioni versionate e provenance delle asserzioni; il QA su label e gli embedding da soli non bastano.
