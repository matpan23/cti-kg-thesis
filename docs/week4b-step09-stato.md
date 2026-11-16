# Week 4b â€” Diario di avanzamento (10 novembre 2026)

STEP 1â€“5: inventory, normalizzazione, input freeze, 33.044 vettori giÃ  prodotti e QA SHA256 PASS. Nel corpus esistono 33.046 righe di inventario iniziale, non altrettante richieste di embedding.

STEP 6â€“8 full: `entity_relations` 12.689 embedding, 768 gruppi, 3.942 assegnati, 8.747 noise; `event_arguments` 20.355 embedding, 1.075 gruppi, 5.680 assegnati, 14.675 noise. Refinement agglomerativo completo non ha unito sottocluster alla soglia centroidi 0.995.

STEP 9: workspace giÃ  preparato e verificato con `--prepare-definitions`; i 1.843 gruppi rimangono proposte. Pacchetto per pilot di definizione e naming (4 gruppi, 2 per universo), checkpoint e controllo conservative su tutti i membri. Nessuna chiamata compiuta dal pacchetto fino a `--pilot`.

STEP 10â€“13: non ancora iniziati. Gold della Week 4a separato. Provenance del Layer 1 non certificata al 100% sui raw predicates; ricordare il Cancello 2 prima del freeze.
