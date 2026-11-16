# Week 4b â€” STEP 11F: LLM-assisted pilot cluster review

**Risultati esplorativi, non annotazioni umane o gold standard. Nessun merge.**

- Gruppi valutati: **3/49**.
- Membri valutati: **45/538**.
- Cluster flags: SPLIT_REQUIRED=3
- Decisioni membro: DIFFERENT=30, EQUIVALENT=6, INVERSE=1, UNCERTAIN=8
- Membri nella coda di revisione: **39**.

## Limiti
- Giudizio basato solo sulle etichette dei predicati, senza contesto sorgente certificato.
- Le decisioni LLM non sostituiscono il Gold Standard della Week 4a.
- Nessun compression ratio finale: i 49 gruppi provengono solo dal pilot HDBSCAN.
- Occorre ispezionare gruppi e casi contrari prima di calibrare ed eseguire il clustering completo.
- La provenance del Layer 1 resta una verifica separata del Cancello 2.
