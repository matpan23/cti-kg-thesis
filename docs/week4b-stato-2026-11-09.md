# Stato Week 4b â€” 9 novembre 2026

- STEP 09/10: embedding full verificati (12.689 + 20.355 richieste; 33.044 complessive).
- STEP 11B: pilot HDBSCAN su 800+800; 49 gruppi e 538 membri; restanti 1062 noise.
- STEP 11C/11D: individuati gruppi eterogenei e limite della provenance; recuperata la lineage interna dei 538 ID.
- STEP 11F v1: 3 gruppi, 45 membri; 3 SPLIT_REQUIRED.
- STEP 11F.1 v2: 3 gruppi, 45 membri; 3 SPLIT_REQUIRED; 39 DIFFERENT, 5 EQUIVALENT, 1 UNCERTAIN.
- STEP 11F.2: audit QA e valutazione incrementale dei restanti 12 gruppi prioritari.

## Limitazioni

La v2 ha ancora due equivalenze non banali sospette: non usarle per merge.
La validazione della provenance del layer 1 (cancello 2) e separata e ancora da verificare.
Non calcolare compression ratio finale dai soli 49 gruppi candidati pilot.
Il contributo centrale della tesi resta la ER cross-report (settimane 6â€“8).
