# Week 5 â€” Valutazione pilot3 (baseline diagnostica)

## Integrita degli input
- Gold Week 4a: **169** relazioni semantiche sui 3 report congelati.
- Neo4j Week 3: **74** asserzioni (17 ENTITY_RELATION; 57 EVENT_ARGUMENT).
- SHA-256 dei file sorgenti e slice di evidence rispetto ai report: verificati.

## Valutazione attualmente possibile
- Criterio **exact lessicale operativo**: triple (soggetto, predicato, oggetto) identiche dopo NFKC, casefold e spazi, con direzione preservata; tipi ignorati.
- Exact su tutte le asserzioni: TP=0, F1=0.0.
- Exact solo ENTITY_RELATION: TP=0, F1=0.0.
- **Partial semantico: NON CALCOLATO.** Le evidenze sovrapposte, l uguaglianza degli endpoint o la similarita testuale non sono di per se un TP.
- **Strict con tipi: NON CALCOLATO.** I tipi delle due entita non sono forniti in maniera omogenea dal Gold e dall export disponibile.
- **Gate 4: NON VALUTATO.** Nessuna conclusione sulla soglia F1 partial â‰¥ 0,75.

## Allineamento da revisionare
- Universo completo di coppie Gold Ã— modello nello stesso report: **3626** (nessun filtro semantico).
- Shortlist di revisione prioritaria: **593** coppie; il punteggio e una priorita euristica, non un giudizio di correttezza.
- Ciascuna riga del template e PENDING; compilare i campi umani solo dopo verifica delle frasi e dei ruoli.
- Se un abbinamento corretto non appare nella shortlist, cercarlo nell universo completo delle coppie.

## Interpretazione
Una F1 exact lessicale bassa indica soprattutto divergenze di rappresentazione e predicati schema-free: non dimostra da sola che le asserzioni siano semanticamente errate.
Il Gold della Week 4a valuta relazioni su coppie di entita, mentre il Layer 1 contiene anche argomenti di evento. Definire in anticipo la proiezione comparabile e la policy per EVENT_ARGUMENT prima di attribuire una F1 partial.

## Prossime attivita
1. Revisionare le migliori associazioni e costruire un protocollo di adjudication semanticamente indipendente.
2. Stabilire come trattare gli EVENT_ARGUMENT (trasformazione giustificata oppure valutazione separata).
3. Estendere il Gold oppure dichiarare esplicitamente che il risultato e relativo solo al pilot3.
4. Eseguire Neo4j GraphRAG FREE e LlamaIndex sui medesimi report e identico protocollo di scoring.
