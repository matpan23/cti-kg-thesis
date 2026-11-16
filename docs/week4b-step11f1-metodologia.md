# Week 4b â€” STEP 11F.1: calibrazione del giudice LLM

## Osservazioni del pilot v1

- 3/3 gruppi esaminati richiedono uno split, ma erano selezionati per rischio.
- 45 decisioni: DIFFERENT 30, EQUIVALENT 6, INVERSE 1, UNCERTAIN 8.
- 3 delle 6 EQUIVALENT sono confronti banali del rappresentante con se stesso.
- Tutte e 3 le equivalenze non banali meritano verifica: `has ownership stakes in`,
  `is owned and controlled by`, `è¿žæŽ¥çš„IP åœ°å€`.
- `accessed network` vs `network accessed` non dimostra da solo inversione dei ruoli.

## Revisioni al prompt

1. Equivalenza solo con significato sostituibile in entrambe le direzioni.
2. Differenziare relazioni correlate, sottotipi, condizioni aggiunte e sinonimi.
3. INVERSE solo se direzione e argomenti sono inequivocabilmente scambiati;
   riformulazioni di una stessa etichetta non sono automaticamente inverse.
4. `event_arguments` sono ruoli/argomenti e non necessariamente eventi.
5. Traduzione letterale di etichette multilingue.
6. Per cluster misti il nome proposto e `NO_UNIFIED_CANONICAL_PREDICATE`.
7. Nessun giudizio diventa Gold Standard; nessun merge.

## Sperimentazione

Rieseguire SOLO i medesimi 3 gruppi prioritari con nuova versione di prompt,
confrontando v1 e v2. Output in directory differente.

## Interpretazione

I match identici al rappresentante sono controlli di identita, non veri positivi
non banali della canonicalizzazione. La validation qualitativa resta predicate-only
per mancanza di provenienza certificata del testo dei report.
