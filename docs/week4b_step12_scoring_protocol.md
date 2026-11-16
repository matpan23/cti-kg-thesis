# Protocollo di valutazione: limiti del Gold Week 4a per Week 4b

## UnitÃ  di confronto

Il Gold finale Week 4a comprende 169 asserzioni semantiche associate a 166 coppie di relazione Gold PRESENT su 491 candidati. Il modello Neo4j comprende sia `ENTITY_RELATION` sia `EVENT_ARGUMENT`: per i tre report annotati, rispettivamente 17 e 57 asserzioni.

Non Ã¨ corretto valutare automaticamente l'intero export modello contro le 169 relazioni Gold: gli argomenti di evento hanno ruoli e semantica differenti dalle coppie di entitÃ . Il confronto esatto dei nomi delle relazioni Ã¨ insufficiente per predicati schema-free. L'intersezione degli span testuali non equivale ad equivalenza semantica e non definisce un TP.

## Cosa certifica questo audit

1. IdentitÃ  dei tre report su cui sono state prodotte le annotazioni.
2. Gold v1.2 congelato, SHA-256 del Gold semantico coincidente con il freeze receipt.
3. Offsets e porzioni di testo della fonte verificati per tutte le 169 asserzioni Gold e tutte le 74 del modello.
4. Conteggi delle etichette, confronto diagnostico degli span e individuazione delle `ENTITY_RELATION` con endpoint direzionali corrispondenti e span sovrapposto.

La normalizzazione minima del confronto strutturale Ã¨ `NFKC + casefold + compressione spazi`; **non** Ã¨ una canonicalizzazione semantica.

## Cosa NON certifica

- Precision, recall o F1 dell'estrazione o della canonicalizzazione.
- Una stessa semantica quando due predicati hanno nomi simili o quando hanno gli stessi endpoint.
- Il Gold di equivalenza fra coppie di etichette predicative. Il Gold Week 4a valuta le asserzioni e non la relazione metalinguistica di sinonimia dei predicati.
- La qualitÃ  su tutti i 988 report, perchÃ© il Gold semantico valutato riguarda solo G09/G11/G24.

## Per ottenere metriche oneste

Per le relazioni estratte, definire uno schema di valutazione con matching di coppie candidate, direzione, evidenza e compatibilitÃ  semantica, sottoporre i casi ambigui a revisione e documentare la gestione di `EVENT_ARGUMENT`. Per il consolidamento di etichette, serve un campione di coppie positive e negative con giudizi di equivalenza indipendenti dal modello.

Questo lavoro puÃ² essere pianificato come protocollo aggiuntivo per STEP12, non come ricostruzione del Gold Week4a giÃ  congelato. In alternativa, congelare la Week4b come baseline conservativa con **F1 semantica non disponibile**, senza dichiarare validata la canonicalizzazione globale.
