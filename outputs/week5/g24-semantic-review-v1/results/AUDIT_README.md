# Week 5 â€” Audit preliminare delle 14 revisioni di G24

* Annotatore: 14 YES / 14; tutte le motivazioni originarie sono vuote. Nessun giudizio originale viene modificato.
* Associazioni a una specifica asserzione Gold: **10 plausibili** (non adjudicate), con mapping e status nel CSV.
* 2 fatti citati nel report non hanno la stessa struttura di una coppia Gold: intrusiontruthâ†’Boyusec e intrusiontruthâ†’MSS; non sono automaticamente sbagliati, ma non equivalgono alle triple Gold APT3â†’Boyusec o APT3â†’contractor.
* 2 relazioni richiedono revisione critica: `MSS composed of provincial-level governments` e `MSS composed of local offices`. Il testo parla soltanto di Â«national, provincial, and local elementsÂ». Il revisore dovrebbe riconsiderare YES (NO suggerito), oppure motivare con evidenza ulteriore.
* Due Gold match sono **HEDGED**: APT3 attributed to MSS e Boyusec asset of MSS. Preservare il qualificatore nella valutazione.

## Stato delle metriche

**Precision/Recall/F1 partial/strict, TP/FP/FN e Gate4 non vengono calcolati.** Il Gold di 87 asserzioni potrebbe avere multiple istanze dello stesso fatto, la comparabilitÃ  tra rappresentazioni Ã¨ ancora da definire e il pairing deve essere deciso da un revisore indipendente.
Non inserire il Gold nel grafo delle predizioni. Non considerare le 14 YES come 14 true positive.

## File

- `review_vs_gold_provisional_audit_14.csv`: CSV completo, contiene risposte originali, suggerimenti motivati e Gold-ID provvisori.
- `review_vs_gold_summary.json`: riepilogo, SHA256 input e dichiarazione esplicita delle metriche non valutate.
