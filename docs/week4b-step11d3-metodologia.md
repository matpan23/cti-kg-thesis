# Week 4b â€” STEP 11D.3: metodologia del Context Bridge

## Motivazione

Lo STEP 11D.2 ha trovato ponti testuali esatti tra i predicati della Week 4b e diversi output della
Week 2, ma non una chiave di asserzione/report che certifichi la lineage. Per non bloccare la revisione
semantica dei cluster, questo step separa due concetti:

1. **provenance certificata**: richiede una chiave deterministica derivata dalla pipeline;
2. **contesto candidato**: una frase reale in cui compare esattamente lo stesso label di predicato.

Lo STEP 11D.3 produce esclusivamente il secondo.

## Vincoli

- confronto esatto di `predicate_raw` dopo rimozione degli spazi esterni;
- niente casefold;
- niente fuzzy matching;
- niente embedding similarity;
- niente LLM;
- niente merge automatico;
- tutti i match one-to-many restano one-to-many.

## Uso previsto

I contesti candidati servono solo a giudicare se i gruppi prodotti dal clustering raccolgono:
- sinonimi/equivalenti reali;
- relazioni inverse;
- relazioni tematicamente vicine ma diverse;
- negazioni/opposti;
- ruoli argomentali differenti.

La canonicalizzazione resta sospesa fino alla revisione.
