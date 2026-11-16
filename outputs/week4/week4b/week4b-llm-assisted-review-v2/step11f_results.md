# Week 4b â€” STEP 11F.1: LLM-assisted calibrated pilot review

**Risultati esplorativi, non annotazioni umane o gold standard. Nessun merge.**

- Gruppi valutati: **15/49**.
- Membri valutati: **261/538**.
- Cluster flags: SPLIT_REQUIRED=15
- Decisioni membro: DIFFERENT=229, EQUIVALENT=27, INVERSE=1, UNCERTAIN=4
- Membri nella coda di revisione: **246**.

## Limiti
- Giudizio basato solo sulle etichette dei predicati, senza contesto sorgente certificato.
- Le decisioni LLM non sostituiscono il Gold Standard della Week 4a.
- Nessun compression ratio finale: i 49 gruppi provengono solo dal pilot HDBSCAN.
- Occorre ispezionare gruppi e casi contrari prima di calibrare ed eseguire il clustering completo.
- La provenance del Layer 1 resta una verifica separata del Cancello 2.
