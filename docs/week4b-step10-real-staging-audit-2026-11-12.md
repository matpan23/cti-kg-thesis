# Audit del registro reale â€” Week4b STEP10

Input ricevuto: `raw_to_candidate_qa_staging.csv` (SHA-256 `854e2ccc3d1db3151ab2701fa68b66db81f94e333bcc4d10394e83df76f8eda5`).

| Voce | Risultato |
|---|---:|
| Raw predicate ID unici | 33.046 |
| Richieste embedding distinte | 33.044 |
| Raw senza embedding | 0 |
| Gruppi candidati (chiave `universe,candidate_group_id`) | 1.843 |
| Rumore / non assegnati | 23.422 |
| In attesa di validazione | 9.569 |
| Plausibili, non validati | 11 |
| Respinti nella forma proposta | 9 |
| Non risolti | 35 |
| Predicati canonici semantici approvati | 0 |

## Due richieste condivise (non errori di cardinalitÃ )

| Universo | Request ID | Originali | Uguali dopo NFKC |
|---|---|---|---|
| entity_relations | `ERQ-00799` | `defines` / `deï¬nes` | sÃ¬, `defines` |
| event_arguments | `EAQ-03523` | `exfiltrated file` / `exï¬ltrated file` | sÃ¬, `exfiltrated file` |

Nel file **tutti i valori `predicate_raw` sono distinti per universo**. L'uguaglianza dopo normalizzazione di compatibilitÃ  Unicode produce precisamente 2 classi duplicate; sono proposte di pulizia ortografica, NON prove di fusione delle asserzioni semantiche. L'identitÃ  baseline conserva ogni raw in modo distinto.

## Decisione metodologica

Non esiste nel registro un'asserzione con provenance certificata, nÃ© una decisione di equivalenza semantica approvata. Quindi il campo `canonical_predicate_id` deve rimanere vuoto; non si calcola il compression ratio finale. La baseline senza merge puÃ² perÃ² essere congelata e impiegata per ablation, con ratio identity = 1.0 e copertura raw = 100%.
