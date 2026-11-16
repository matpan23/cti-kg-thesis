# Week 5 â€“ G24: conservatively grounded relation candidates

## Risultati (diagnostica, NON metriche Gold)

- Week 2 frozen: **0/30 `ENTITY_RELATION`** accettate; 4 `EVENT_ARGUMENT` accettati.
- Nuovo esperimento offline: **14/30** relazioni sono *candidati strutturalmente localizzati*.
- Ambigue: **6**; non risolte: **10**; invalide: **0**.

Le nuove righe NON sono state importate nel grafo e NON sono automaticamente vere.
Il Gold Standard NON viene letto da questo esperimento. Partial/strict F1 e Cancello 4 restano NON valutati.

## Politica

- Recupero solo dentro le linee citate dal modello per menzione, entitÃ  e asserzione.
- Ricerca lessicale exact â†’ whitespace â†’ legature PDF, con offset sul testo originale.
- Menzioni non contigue trattate come possibili occorrenze distinte, non come uno span unico.
- Scarto se non câ€™Ã¨ esattamente **un** match per ciascun endpoint nellâ€™evidenza citata.
- Evidenza originale contigua con chiusura bounded (max 2 nuove righe).
- Un reviewer deve ancora verificare predicato, soggetto, oggetto, direzione e frase di supporto.

## Output

- `all_proposed_entity_relations_30.csv`: universo completo delle 30 proposte.
- `structural_candidates_for_human_review.csv`: candidate localizzate, da approvare o respingere.
- `unresolved_or_ambiguous.csv`: ragioni dei rifiuti residui.
- `per_chunk_summary.csv`: diagnostica per ciascun chunk.
- `human_review_template_14.csv`: YES/NO/UNCERTAIN + ragione; mai sovrascritto da `--run`.
- `experiment_summary.json`: politiche e conteggi machine-readable.

Nessun file nelle cartelle congelate `outputs/week2`, `outputs/week3`, `outputs/week4` Ã¨ stato modificato.
