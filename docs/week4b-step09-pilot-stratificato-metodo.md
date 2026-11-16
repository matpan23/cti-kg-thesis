# Nota metodologica STEP 9 â€” rappresentativitÃ  del pilot

Il primo pilot ha valutato 4 gruppi, tutti marcati SPLIT_REQUIRED: entity P000038 (30), entity P000155 (27), event P000044 (33), event P000209 (30). Si trattava dei **due gruppi piÃ¹ numerosi per universo**, perciÃ² non Ã¨ lecito generalizzare l'esito agli altri 1.839. Il report reale indicava 101 DIFFERENT, 12 EQUIVALENT (4 self-match), 7 UNCERTAIN e 8 equivalenze non identiche. Tutti sono solo giudizi LLM su label.

## Controllo successivo: un secondo pilot bilanciato

Campionare 2 gruppi per ogni fascia di numerositÃ  `3â€“4`, `5â€“8`, `9+`, per entrambi gli universi (12 gruppi), escludendo soltanto i 4 giÃ  svolti, con seed fissato. Confrontare frequenza di COHESIVE / SPLIT_REQUIRED / UNCERTAIN per fascia, percentuale di membri EQUIVALENT non identici, e ispezionare alcuni casi critici. Non calcolare significativitÃ , accuracy o F1 da 12 cluster. Se anche i piccoli risultano sistematicamente eterogenei, non estendere ingenuamente a tutte le 1.843 chiamate: pianificare una suddivisione semantica prima della definizione finale (senza fondere automaticamente).

La verifica con contesto di report e provenance rimane distinta; nessun risultato del giudice equivale a un Gold Standard.
