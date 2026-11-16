# Week 4b â€” STEP 10/11: vista ortografica e metriche baseline

**Non e canonicalizzazione semantica e non chiude lo STEP 11 finale.**

- Input raw: **33,046**; richieste embedding: **33,044**.
- Mapping identita (1:1): **33,046** chiavi; ratio **1,0x**.
- Vista NFKC: **33,044** chiavi; **2** classi ortografiche duplicate, **2** duplicati eliminabili dalla vista.
- Rapporto di riduzione *solo ortografico*: **1.00006053x**; riduzione **0.006052%**.
- Gruppi HDBSCAN: **1,843 candidati**, non predicati canonici approvati.
- Fusioni semantiche approvate: **0**. Compression ratio canonico finale: **non disponibile**.
- Provenance certificate nel registro staging: **0**. Questa vista NON verifica gli archi del Layer 1.

### Cosa resta prima della chiusura Week 4b

1. Definire il registro di decisioni di canonicalizzazione con equivalenze non banali giustificate da evidenze testuali verificabili.
2. Verificare separatamente, sul Layer 1, che ogni arco osservato sia riconducibile a un report, chunk, frase e offset coerenti (Cancello 2).
3. Eseguire valutazione con Gold ove compatibile, riportare le metriche finali e congelare configurazioni/output.
