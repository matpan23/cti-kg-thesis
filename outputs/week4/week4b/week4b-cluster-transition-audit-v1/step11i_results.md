# Week 4b â€” STEP 11I: audit delle transizioni di cluster

**Analisi offline, diagnostica e non supervisionata.** I giudizi LLM predicate-only non sono un Gold Standard; nessun nuovo embedding, Azure o merge.

## Cosa succede alle 229 sentinelle DIFFERENT

| Configurazione | Insieme | Gruppi distinti | Almeno un rumore |
|---|---:|---:|---:|
| baseline_step11b | 229 | 0 | 0 |
| baseline_split_0.60 | 26 | 203 | 0 |
| baseline_split_0.70 | 11 | 218 | 0 |
| hdbscan_leaf3_pca24 | 78 | 59 | 92 |
| hdbscan_leaf5_pca32 | 166 | 1 | 62 |

**Attenzione:** un giudizio DIFFERENT non piÃ¹ co-raggruppato perchÃ© un predicato Ã¨ rumore non Ã¨ prova di corretta separazione.

## Equivalenze LLM non identiche (12; da verificare)

| Configurazione | Insieme | Gruppi distinti | Almeno un rumore |
|---|---:|---:|---:|
| baseline_step11b | 12 | 0 | 0 |
| baseline_split_0.60 | 7 | 5 | 0 |
| baseline_split_0.70 | 6 | 6 | 0 |
| hdbscan_leaf3_pca24 | 9 | 2 | 1 |
| hdbscan_leaf5_pca32 | 10 | 0 | 2 |

## Transizioni e coppie nuove

| Configurazione | Universo | Raggruppati | Noise | Ex-noise recuperati | Raggruppati persi | Coppie baseline mantenute | Coppie nuove |
|---|---|---:|---:|---:|---:|---:|---:|
| baseline_step11b | entity_relations | 231 | 569 | 0 | 0 | 1186 | 0 |
| baseline_step11b | event_arguments | 307 | 493 | 0 | 0 | 2816 | 0 |
| baseline_split_0.60 | entity_relations | 231 | 569 | 0 | 0 | 125 | 0 |
| baseline_split_0.60 | event_arguments | 307 | 493 | 0 | 0 | 274 | 0 |
| baseline_split_0.70 | entity_relations | 231 | 569 | 0 | 0 | 44 | 0 |
| baseline_split_0.70 | event_arguments | 307 | 493 | 0 | 0 | 90 | 0 |
| hdbscan_leaf3_pca24 | entity_relations | 304 | 496 | 107 | 34 | 544 | 396 |
| hdbscan_leaf3_pca24 | event_arguments | 303 | 497 | 83 | 87 | 778 | 373 |
| hdbscan_leaf5_pca32 | entity_relations | 197 | 603 | 28 | 62 | 634 | 407 |
| hdbscan_leaf5_pca32 | event_arguments | 289 | 511 | 43 | 61 | 2042 | 839 |

### Dettaglio leaf3/pca24 (1.600 predicati campionati)

- Originalmente raggruppati ancora assegnati: **417**; originali raggruppati divenuti rumore: **121**.
- Ex-rumore ora assegnati a un gruppo: **190**; ex-rumore ancora nel rumore: **872**.
- Coppie conservate dalla baseline: **1322**; nuove coppie: **769**.
- Nuove coppie fra precedenti cluster differenti: **11**; vecchio cluster + ex-rumore: **525**; due ex-rumore: **233**.

Per leaf3 le coppie nuove comprendono tutte le coppie mai co-raggruppate nella baseline: ex-rumore/ex-rumore, ex-rumore/cluster, oppure fra cluster diversi. **Non** sono automaticamente vere equivalenze.

## Decisione metodologica

- Non approvare leaf3/pca24 solo dal calo delle sentinelle co-raggruppate; confrontare veri split contro astensioni e coppie nuove.
- Esaminare prioritariamente in `novel_pairs_leaf3.csv` le 11 coppie `BASELINE_DIFFERENT_GROUPS`, seguite da un campione stratificato delle 525 `BASELINE_GROUP_AND_NOISE` e 233 `BASELINE_BOTH_NOISE`.
- Non utilizzare i giudizi LLM per calcolare accuracy, precision, F1 o compression ratio finale.
- La fase successiva consigliata Ã¨ definire semanticamente e verificare gruppi candidati in stile Extract â†’ Define â†’ Canonicalize; prima del KG canonico va ripristinato il legame con le evidence span sorgenti (Cancello 2).
- Conservare inalterati Layer 1, Gold Standard Week 4a e tutti gli output di esperimento precedenti.

## TracciabilitÃ

- Input: STEP 11H, due CSV originali. Cross-check completo ID, testo, indici, gruppo di origine e flags di rumore.
- Metodo: conteggio esaustivo di tutte le coppie co-raggruppate, separate per provenienza dalla baseline; nessun campionamento casuale in questo audit.
- Coppie nuove leaf3 esportate: 769.
