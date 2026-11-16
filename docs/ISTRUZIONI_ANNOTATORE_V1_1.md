# Istruzioni operative â€” Pilot Week 4 v1.1

Segui esclusivamente:

`WEEK4_SCHEMAFREE_ANNOTATION_GUIDELINES_V1_1.md`

## Fase E1 â€” mention

Per ogni report:

1. leggi tutto il `.txt`;
2. controlla ogni candidate mention giÃ  presente nel file;
3. marca ogni candidate come `PRESENT` oppure `ABSENT`;
4. se trovi una mention valida non proposta, inseriscila in `new_mention_proposals`;
5. non assegnare tipi;
6. non usare conoscenza esterna.

Non vedere le decisioni dell'altro annotatore.

## Fase E2 â€” supplemento mention

Dopo che entrambi avete consegnato E1, riceverai un supplemento anonimizzato con le mention aggiunte manualmente.

Controllale indipendentemente e assegna `PRESENT`/`ABSENT`.

Solo dopo questa fase si calcola il Îº delle entity.

## Fase R1 â€” relazioni

Questa fase parte solo dopo il congelamento della mention inventory comune.

Riceverai gli stessi `relation_candidate_id` dell'altro annotatore.

Per ogni coppia:

- `PRESENT` se il testo, dentro l'evidence unit fornita, afferma esplicitamente almeno una relazione;
- `ABSENT` se Ã¨ semplice co-occorrenza o servirebbe inferenza.

Se `PRESENT`, compila direzione, predicate libero, evidence e assertion status.

## Regole rapide v1.1

Non annotare:

- titoli/header/footer;
- figure/caption;
- URL di semplice riferimento;
- `the group`, `the malware`, `victim`, `client`, ecc. come mention autonome;
- date o numeri isolati;
- relazioni che richiedono piÃ¹ frasi o conoscenza esterna.

Annota:

- nomi propri e identificatori CTI;
- IoC completi;
- organizzazioni/vittime/settori specifici quando sono argomenti di una claim;
- alias/abbreviazioni esplicitamente presenti.

GLiNER Ã¨ solo un suggeritore. Non vedi nÃ© tipo nÃ© confidence score.
