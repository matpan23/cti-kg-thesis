# Week 5 â€” Registro di pairing semantico, 3 report pilota

Gold=169 | baseline ENTITY_RELATION=17 | recuperate G24 YES=12 | sperimentale ENTITY_RELATION=29 | EVENT_ARGUMENT separati=57.

Exact *lessicale* baseline: TP=0, F1=0.0000. Exact *lessicale* sperimentale: TP=2, F1=0.0202. Exact lessicale non equivale a semantic F1.

Le 10 associazioni G24 e le proposte su G09/G11 sono suggerimenti non firmati; nulla viene auto-approvato. La revisione source-support 12 YES / 2 NO non eÌ€ un giudizio di matching Gold.

**Stato partial: NOT_ASSESSED; strict: NOT_ASSESSED; Gate4: NOT_ASSESSED.**

Compilare `reviews/pair_decisions_29.csv` senza toccare le colonne delle predizioni; per MATCH inserire gold_relation_candidate_id + gold_assertion_index, ragione e revisore; per NO_MATCH lasciare vuoti i riferimenti Gold. Per Gold HEDGED compilare modality_review.

I suggerimenti per le 17 relazioni originali sono classificati da una euristica di testo e overlap, non sono classificazioni semantiche. Lanciare `--score` solo dopo 29 decisioni definitive.

La metrica da `--score` eÌ€ un confronto chiuso rispetto al Gold limitato dei tre report: non dimostra l'accuratezza generale neÌ il superamento del Gate4 sui 25 report.
