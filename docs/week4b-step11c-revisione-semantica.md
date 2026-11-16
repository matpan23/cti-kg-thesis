# Week 4b â€” STEP 11C | Protocollo di revisione semantica

## Motivazione

La pipeline di costruzione del Knowledge Graph mantiene predicati estratti in modo aperto (schema-free) e tenta successivamente una canonicalizzazione. Gli embedding catturano somiglianza semantica e tematica, ma non sempre equivalenza logica. La soglia agglomerativa dello STEP 11B limita il merge **tra centroidi di sottocluster HDBSCAN**, non vincola la somiglianza di ogni membro rispetto al suo gruppo. Questo rende essenziale una revisione prima dell'eventuale run full.

## Risultati del pilot giÃ  verificati

- Entity Relations: 800 vettori, 25 candidati, 231 assegnati e 569 non assegnati (71,12%).
- Event Arguments: 800 vettori, 24 candidati, 307 assegnati e 493 non assegnati (61,62%).
- 8 test automatici su 8 superati; SHA-256 degli output verificati.
- I gruppi restano `PENDING` e non vengono nÃ© rinominati nÃ© inseriti nel KG.

## Esempi di possibile sovra-generalizzazione

- `used by` / `includes technique` / `is primary tool`: possibili ruoli argomentali e significati diversi.
- `associated exclusively with` / `is a sub-group of`: appartenenza gerarchica diversa da associazione.
- `object replaced` / `phase` / `comparison industry sector`: vicinanza tematica non chiaramente motivata.
- `encrypted file` / `public key` / `algorithm used for decryption`: concetti di crittografia, non predicati equivalenti.

**Non** considerare questi esempi come etichette finali: le relazioni devono essere esaminate con la frase sorgente e i due argomenti.

## Protocollo di annotazione

1. Aprire `review_priority_first.csv` per i 15 gruppi piÃ¹ dispersi.
2. Filtrare `review_members.csv` per `universe` e `candidate_group_id`.
3. Leggere rappresentante e ogni membro, incluse le differenze di direzione, di soggetto/oggetto, di negazione, temporalitÃ  e modalitÃ .
4. Annotare `SAME` solo con equivalenza, `DIFFERENT` con evidenza di distinzione, `UNCERTAIN` se manca il contesto.
5. Solo dopo valutare il gruppo nel complesso: `ACCEPT`, `SPLIT`, `REJECT`, `UNCERTAIN`.
6. Controllare anche `review_noise_sample.csv` per possibili falsi negativi.
7. Salvare le revisioni come documentazione indipendente; non modificare `candidate_assignments.csv` o i bundle.

## Gate sperimentale

Fino alla revisione, **STOP** al `--full`. Se le fusioni erronee sono frequenti, rivedere feature, procedure HDBSCAN o strategia Define (EDC) e ripetere il pilot versionando l'esperimento. Qualunque percentuale di precisione richiede etichette umane, non puÃ² essere derivata dal solo report numerico.

## Output

`outputs/week4/week4b/week4b-semantic-review-v1/` contiene i file indicati nel README e il manifest. Zero chiamate Azure.
