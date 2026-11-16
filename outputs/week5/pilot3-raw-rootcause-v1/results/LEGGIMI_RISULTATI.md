# Risultati del diagnostico Week 5 â€” G09 + G11

- 45 relazioni grezze dell'LLM, 17 presenti nella baseline Neo4j, 28 rifiutate.
- Motivi di rifiuto: 20 dipendenze da endpoint non accettati; 8 evidenze oltre il limite di closure.
- Recupero strutturale conservativo: 12 candidate (`human_review_template_12.csv`), 16 irrisolte.
- Event arguments: 53 G09/G11 + 4 G24 = 57; eventi verificati: 42, non 41.
- Il vecchio `G11-EF0020` comprendeva due veri eventi, EV1 ed EV4, ora separati.
- 72 relazioni Gold senza match per G09/G11: solo indizi testuali, nessuna causa semantica assegnata.

Per i comandi, gli avvisi metodologici e la **compilazione delle sole tre colonne della revisione**, leggere `docs/README_WEEK5_G09_G11_ROOTCAUSE_RECOVERY.md`.

Nessun aggiornamento alla F1: 0,1075 (originale) e 0,2020 (esperimento G24), Cancello 4 NON valutato.
