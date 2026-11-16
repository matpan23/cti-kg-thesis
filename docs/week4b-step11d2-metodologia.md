# STEP 11D.2 â€” Metodologia

Lo STEP 11D.1 ha mostrato che i file con evidenza testuale non condividono gli ID dei 538 predicati in revisione. Il problema viene quindi trattato come **lineage reconstruction**, non come semantic matching.

La procedura:
1. cerca negli script `src/` i riferimenti ai file/campi della Week 4b;
2. inventaria i CSV con colonne predicate-like, evidence e chiavi;
3. misura solo corrispondenze testuali esatte come diagnostica;
4. non seleziona una frase quando il match Ã¨ one-to-many;
5. cerca il producer che ha eventualmente scartato `report_id`/assertion ID.

Se il producer Ã¨ identificato, il passo successivo sarÃ  rigenerare una tabella di lineage dagli **input congelati**, senza rifare gli embedding.
