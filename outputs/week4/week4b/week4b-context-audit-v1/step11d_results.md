# Week 4b â€” STEP 11D: audit delle evidenze e strategia di clustering

**Stato:** diagnostica esplorativa; nessuna equivalenza convalidata, nessun merge nel KG.

## Dataset verificato

- File di revisione: `review_members.csv` (538 righe).
- Universi separati: entity_relations=231, event_arguments=307.
- Gruppi candidati nel pilot: **49**.
- Coppie nella coda: **1286** (incluse 24 coppie note come controesempi).
- Coppie con alert lessicali: **8** (solo segnali, non verdetti).

## Provenance / contesto

| Stato | Predicati |
|---|---:|
| MISSING_PROVENANCE | 538 |

- CSV di provenienza forniti: **0**. Evidenze collegate per ID: **0**.
- Un match testuale indica che lo span esiste nel report, **non** che l'asserzione sia semanticamente corretta.
- `MISSING_PROVENANCE` significa soltanto che manca il collegamento agli originali, non che il predicato sia falso.

## Metodo corretto per STEP 11E

1. Collegare ogni predicato a ID della sua asserzione e frase sorgente (subject / relation / object oppure ruolo evento).
2. Separare relazioni direzionali da ruoli nominali di evento; non confrontare i due universi come stessa ontologia.
3. Revisionare prima le coppie contraddittorie note e le coppie vicine nei vettori **originali** a 3072 dimensioni.
4. Annotare `EQUIVALENT`, `DIFFERENT`, `INVERSE`, `UNCERTAIN` e verificare negazione, direzione, tipo degli argomenti.
5. Solo su un sottoinsieme di sviluppo separato dal gold set scegliere soglie / regole; eseguire poi nuovo pilot.
6. **NON** eseguire il vecchio `--full` e non calcolare ancora un compression ratio finale.

## File prodotti

- `predicate_context_register.csv`: 538 record e stato della provenance.
- `semantic_pair_review_queue.csv`: coppie prioritarie, coseno 3072D, alert e campi vuoti per annotazioni umane.
- `provenance_join_template.csv`: richieste e predicate IDs per collegare le frasi originali.
- `context_evidence.csv`: evidenze esatte da CSV di provenienza, quando disponibili.
- `manifest.json`: SHA-256 dei file e configurazione.

## Nota per la tesi

Il clustering iniziale basato su densitÃ  ha mostrato raggruppamenti tematici troppo ampi. Per garantire precisione
si aggiunge uno stadio di audit contestuale delle coppie e un protocollo di revisione umana prima della canonicalizzazione.
Le similaritÃ  dei vettori **non** sono confidenze, e non Ã¨ stata misurata precision/recall.
