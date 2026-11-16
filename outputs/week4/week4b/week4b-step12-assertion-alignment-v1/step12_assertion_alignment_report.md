# STEP 12 â€” Audit di allineamento asserzioni Gold / Neo4j

**Stato: PASS_DIAGNOSTIC_NOT_PRF1**. Questo audit Ã¨ diagnostico e non assegna precision, recall o F1 canonica.

## Input congelati
- Week4a: 3 report, Gold v1.2 congelato e Gate 3 PASS.
- Gold presenza relazioni: 491 coppie candidate, 166 PRESENT.
- Gold semantico: **169 asserzioni**.
- Export Neo4j: **74 asserzioni**, 17 ENTITY_RELATION e 57 EVENT_ARGUMENT.

| Report ID | Gold | Model | ENTITY_RELATION | EVENT_ARGUMENT |
|---|---:|---:|---:|---:|
| AN:3de01836586fa9b94c0ab55e84ad715b2af4aa3c | 58 | 47 | 15 | 32 |
| AN:d3549e1f2aad3cadcae13a201f5291cc3d2eaec6 | 87 | 4 | 0 | 4 |
| CM:ca7fb7c0312305d20e41bff716082169ff5f5a01 | 24 | 23 | 2 | 21 |

## IntegritÃ  evidence
- Gold: **169/169** offset e slice testuali esatti.
- Neo4j: **74/74** offset e slice testuali esatti.

## Diagnostiche (NON metriche di accuratezza)
- Etichette predicato Neo4j che compaiono nel Gold dello **stesso report** dopo normalizzazione Unicode/casefold/spazi: **0/74**.
- Asserzioni Neo4j con span sovrapposto a una qualsiasi evidence Gold: **31/74** (13 ENTITY_RELATION; 18 EVENT_ARGUMENT).
- Asserzioni Gold con almeno un evidence span sovrapposto a un'asserzione Neo4j: **36/169**, di cui **26** con ENTITY_RELATION.
- `ENTITY_RELATION` con almeno un candidato Gold avente **stessi soggetto/oggetto direzionali**, dopo normalizzazione minimale, ed **evidence sovrapposta**: **3/17**; risultano **7** associazioni candidate (una predizione puÃ² collegarsi a piÃ¹ annotazioni Gold).

## Esempi di candidate strutturali
- `APT15 â€” used tool â†’ RemoteExec` (Neo4j) contro `APT15 â€” uses â†’ RemoteExec` (Gold).
- `APT15 â€” uses backdoor â†’ Royal DNS` (Neo4j) contro `APT15 â€” uses / operates through â†’ Royal DNS` (Gold, due annotazioni).
- `APT15 â€” uses backdoor â†’ BS2005` (Neo4j) contro alcune annotazioni Gold `uses / operates through` con gli stessi endpoint.

I candidati sono nel CSV `strict_endpoint_evidence_candidates.csv`. **Non vengono promossi a veri positivi**, nÃ© autorizzano merge semantici.

## ValutabilitÃ
Non sono calcolate **precision, recall e F1**: il Gold Ã¨ annotato su coppie di entitÃ , mentre l'export comprende 57 EVENT_ARGUMENT e predicati schema-free; il Gold non contiene giudizi indipendenti di equivalenza `predicate A == predicate B`. La mancata corrispondenza esatta delle etichette non significa errore semantico.

Per uno score dell'estrazione occorre una regola di allineamento tipizzato tra asserzioni del modello e candidate relation pair, con adjudication semantica dei match e gestione degli argomenti evento. Per valutare la **canonicalizzazione dei predicati** servirebbe un sottoinsieme Gold con giudizi indipendenti di equivalenza / non-equivalenza tra coppie, che non Ã¨ contenuto nel Gold corrente.

## ReproducibilitÃ
Il manifest `input_sha256` in JSON vincola gli input; lo script non modifica file originali, non interroga Neo4j e non usa Azure.
