# STEP 11F.2 â€” QA conservativa e ampliamento prioritario

**Stato:** diagnostica sulle sole etichette; non Gold Standard e non provenance certificata.

- Giudizi v2: **261**.
- Gruppi prioritari completati: **15/15**, rimanenti **0**.
- Predicati v2 EQUIVALENT: **27**, di cui **15** identitÃ  testuali e **12** equivalenze non banali da verificare.
- DIFFERENT: **229**, INVERSE: **1**, UNCERTAIN: **4**.
- Confronti v1/v2 effettuati: **45**; giudizi modificati: **10**.

## Vincoli

- I self-match servono solo da controlli di identitÃ , non misurano la precisione del clustering.
- Ogni EQUIVALENT tra testi diversi Ã¨ una proposta da controllare, non una autorizzazione al merge.
- Il giudice non dispone di soggetti, oggetti o evidence span.
- Non calcolare precisione, F1 o compression ratio finale usando queste etichette LLM.
- Non eseguire il clustering full; non modificare il layer 1/Gold.

## Prossima decisione

Completare prima i 15 gruppi prioritari in piccoli batch, ispezionare hard negatives e quindi decidere se estendere agli altri 34 gruppi del PILOT.
