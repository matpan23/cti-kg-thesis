# Week 4b â€” Diario di avanzamento â€” 2026-11-08

## Confermato da output PowerShell forniti

- STEP 08: test Azure `text-embedding-3-large`: embedding 3072D, 12 token, PASS.
- STEP 09: pilot 5+5: PASS, 10 embedding validati (13 token).
- STEP 10: 33.044 embedding; checkpoint entity 199/199 ed event 319/319; `--verify-only` PASS.
- STEP 11A: preflight 12.689 + 20.355 matrici, dimensione 3072; PASS.
- STEP 11B: pilot 800+800, candidati 25+24; 569+493 non assegnati; PASS tecnico.
- STEP 11B-QA: 5+3 test OK; review report esportato.
- STEP 11C: forniti e analizzati `review_priority_first.csv`, `review_members.csv`; audit semantico preliminare: 49 gruppi misti da suddividere/riverificare, nessuna canonicalizzazione applicata.

## Stato dei gate

- IntegritÃ  degli embedding: **PASS**.
- IntegritÃ  dei dati pilota e test: **PASS**.
- QualitÃ  semantica per fusione automatica: **NON APPROVATA**.
- Clustering completo: **NON ESEGUIRE** con la configurazione del pilot.

## Da fare

1. Validazione di coppie su contesti originali (soggetto, oggetto e frase fonte), mantenendo due universi separati.
2. Rivedere la generazione dei candidati: precisione prima della copertura; usare riduzione dimensionale solo per discovery, non per convalidare equivalenze.
3. Definire protocollo di annotazione e criterio di scelta della soglia senza leakage dalla valutazione.
4. Nuovo pilot (STEP 11D), confronto semantico, quindi eventuale full.

**Non modificare** i CSV congelati, gli embedding full, i risultati STIX o il Gold Standard.
