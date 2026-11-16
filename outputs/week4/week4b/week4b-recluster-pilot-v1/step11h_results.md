# Week 4b â€” STEP 11H: pilot offline ricalibrato

**Stato:** esperimento comparativo non supervisionato; nessun Gold, merge, Azure o nuova generazione di embedding.

## Metodo
- Stesso campione deterministico di STEP 11B: 800 richieste embedding per universo, 1.600 in totale.
- Baseline originale + post-split completo-linkage su gruppi esistenti + nuove configurazioni HDBSCAN/PCA.
- Sentinelle LLM della Week 4b v2: diagnostiche, NON metriche di accuracy/F1 e NON fonte per scegliere da sole il modello.
- Ogni esperimento mantiene entity_relations ed event_arguments separati.

## Confronto per universo

| Universo | Configurazione | Gruppi | Rumore | Coppie nei gruppi | DIFFERENT con rappresentante ancora uniti | EQUIVALENT non identici uniti |
|---|---|---:|---:|---:|---:|---:|
| entity_relations | baseline_step11b | 25 | 569/800 | 1186 | 71/71 | 5/5 |
| entity_relations | baseline_split_0.60 | 148 | 569/800 | 125 | 6/71 | 2/5 |
| entity_relations | baseline_split_0.70 | 196 | 569/800 | 44 | 4/71 | 2/5 |
| entity_relations | hdbscan_leaf3_pca24 | 54 | 496/800 | 940 | 28/71 | 3/5 |
| entity_relations | hdbscan_leaf5_pca32 | 20 | 603/800 | 1041 | 48/71 | 5/5 |
| event_arguments | baseline_step11b | 24 | 493/800 | 2816 | 158/158 | 7/7 |
| event_arguments | baseline_split_0.60 | 171 | 493/800 | 274 | 20/158 | 5/7 |
| event_arguments | baseline_split_0.70 | 237 | 493/800 | 90 | 7/158 | 4/7 |
| event_arguments | hdbscan_leaf3_pca24 | 50 | 497/800 | 1151 | 50/158 | 6/7 |
| event_arguments | hdbscan_leaf5_pca32 | 22 | 511/800 | 2881 | 118/158 | 5/7 |

## Come interpretare
- Molto rumore/singleton puÃ² indicare under-merge, non necessariamente buona qualitÃ .
- Le 261 decisioni LLM sono tutte sui 15 gruppi prioritari: sono un campione selezionato, non rappresentativo.
- La conservazione delle coppie EQUIVALENT non Ã¨ prova di accuratezza; 12 coppie non banali sono tuttora da verificare.
- Non determinare una soglia finale usando solo accordo con il giudice LLM: rischio di circolaritÃ .
- Il risultato Ã¨ sul pilot, non sul corpus intero; nessun compression ratio finale.

## Prossima decisione
- Ispezionare qualitativamente gruppi piccoli, hard negatives e la diversa copertura dei due universi.
- Confrontare stabilitÃ , rumore e qualitÃ  delle coppie: selezionare una strategia in modo esplicito, poi eventuale validazione held-out.
- Non lanciare `src/week4b_clustering_candidates.py --full` e non modificare il layer 1.
