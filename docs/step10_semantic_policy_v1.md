# Politica STEP 10 â€” tre strati, niente over-merge

## Strato A: raw assertion label

Ogni raw Ã¨ conservato come `(universe, predicate_id, predicate_raw)` con 0 perdita. Il bridge esatto usa `(assertion_kind, predicate_raw)`, non crea un join univoco `predicate_id â†’ assertion_id`. Un'etichetta puÃ² avere migliaia di asserzioni; `example_assertion_id` Ã¨ solo un riferimento di esempio.

## Strato B: normalizzazione lessicale

- Ãˆ obbligatorio solo `unicodedata.normalize('NFKC', predicate_raw)`; le **due** collisioni documentate derivano da legature `ï¬`.
- `actor`/`Actor` Ã¨ **una coppia candidata** a sola normalizzazione del case. Il programma NON applica il casefold a tutto il corpus. PuÃ² applicarlo solo ai due membri pre-registrati e solo dopo decisione firmata `ORTHOGRAPHIC_CASE_ONLY`.
- La vista lessicale Ã¨ ricalcolabile e non modifica mai ID raw, asserzioni, evidence o ID canonici semantici.

## Strato C: mapping canonico semantico

- Default: `canonical_predicate_id` e `canonical_predicate_name` **vuoti**. L'applicazione puÃ² continuare a usare l'ID raw senza interpretarlo come una nuova ontologia canonica.
- Sono necessarie prove dell'equivalenza di **significato, orientamento, soggetto/oggetto, modalitÃ  logica e contesto di utilizzo**. Le evidenze campionate e il testo delle relation label da soli non bastano.
- `REJECT_AS_PROPOSED` significa 'nucleo intero NON da fondere', non significa automaticamente che ogni sottocoppia sia vietata anche a un livello puramente lessicale.
- Ogni decisione Ã¨ versionata, nominativa e motivata. Le raccomandazioni dell'assistente hanno la colonna `assistant_recommendation_NOT_APPROVAL` e **non autorizzano merge**.
- Il parser supporta `APPROVE_SEMANTIC_MERGE` solo sui nuclei `HOLD_TYPED_REVIEW`, con approvazione umana firmata e checklist positiva; non lo utilizza di default.
- La stessa ID canonica, se approvata, Ã¨ generata deterministicamente dall'universo e dall'elenco completo di `predicate_id` del nucleo. Rimane reversibile e non sostituisce gli ID raw.

## Interpretazione delle metriche

**Non confondere:**

1. `NFKC_only_ratio` (riduzione di varianti tipografiche) con `canonical_semantic_compression_ratio_FINAL` (non calcolabile).
2. Copertura dei gruppi HDBSCAN (~29,12% degli embedding) con validazione dei cluster.
3. Le 41 evidence campionate con tutti i 4.384 casi presenti nel grafo per i 20 predicati revisionati.
4. La copertura Gate2 100% della provenance con precisione semantica delle asserzioni.
5. Il bridge tipo+etichetta al 100% con un ID per singola occorrenza: sono strutture diverse.

## Freeze

La baseline e il report STEP 11 si possono archiviare come **frozen experimental artifacts**. Non dichiarare il freeze della **canonicalizzazione semantica Week 4b** nÃ© un risultato Gold prima delle decisioni e della valutazione indipendente.
