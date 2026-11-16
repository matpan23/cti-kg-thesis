# Stato Week 4b al 10 novembre 2026

## Verificato

- STEP10: 12.689 embedding entity relations + 20.355 event arguments, matrici verificate SHA-256.
- STEP11B: 800 campioni per universo, 49 gruppi candidati, 538 membri assegnati.
- STEP11F.2: 15/15 gruppi prioritari (261 membri) valutati con LLM v2: 15 SPLIT_REQUIRED; nessun merge.
- STEP11G: complete-linkage su 15 gruppi, soglie 0.70/0.80/0.90/0.97; a 0.80 241/261 singleton e solo 10/2.818 coppie originarie conservate.
- 17 casi da ispezionare (12 equivalenze non identiche, 1 inversa, 4 incerti), tutti senza provenance certificata.

## Step attuale

STEP 11H â€” confronto offline su stesso pilot di HDBSCAN/PCA con due post-split alternativi. Risultati **solo diagnostici**, non gold, non canonicalizzazione.

## Da non fare ancora

- `src/week4b_clustering_candidates.py --full`;
- fusione automatica di predicati;
- scrittura nel Layer 1 o modifica Gold;
- misure finali di precision/F1/compression ratio basate su valutazioni LLM non indipendenti.

## Successivo (dopo revisione 11H)

Valutare se introdurre definizioni LLM in stile EDC e una seconda fase di raggruppamento basata su tali definizioni, eventualmente con un piccolo campione di verifica manuale mirata.
