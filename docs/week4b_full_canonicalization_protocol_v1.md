# Protocollo Week 4b â€” Predicate canonicalization, version 1

## Input e chiave di join

Usa i dati congelati delle Week 3 e 4b. L'associazione fra etichette e asserzioni Ã¨ verificabile a livello `(assertion_kind, predicate)` e non implica un identificativo univoco `predicate_id -> assertion_id`. Ogni predicato puÃ² corrispondere a molte asserzioni in report differenti.

Le etichette provenienti dai due universi (`ENTITY_RELATION` e `EVENT_ARGUMENT`) sono sempre elaborate separatamente.

## Campionamento e raggruppamento

Per ciascuna delle 9.622 label assegnate, preleva fino a due evidence span provenienti da report distinti, selezionati tramite hash deterministico. Gli span includono soggetto, oggetto, report e offset di provenienza. L'audit Gate 2 giÃ  esistente conferma la validitÃ  della provenance su 87.850 asserzioni.

L'LLM ha il compito di **nominare e definire** ogni cluster, oppure dichiararlo `SPLIT_REQUIRED` e proporre sottogruppi con nomi e definizioni specifici. Usa `UNRESOLVED` quando le evidenze non permettono una decisione. I membri devono costituire una partizione esatta dei membri originali, verificata da codice Python. Non Ã¨ ammessa una fusione fra cluster differenti in questa fase.

## Validazione automatica

Lo script controlla presenza delle evidenze, copertura dei membri senza duplicati, compatibilitÃ  schema JSON, SHA-256 di prompt/campione/input, versioni e checkpoint. Non approva semanticamente una fusione. Blocca le operazioni che coinvolgono membri giÃ  protetti dalle decisioni umane HOLD/REJECT/CASE_ONLY.

## Indicatori

1. Copertura cluster LLM (`completed / 1843`).
2. Cluster coesi, misti/split, irrisolti.
3. Numero e definizioni dei sottogruppi proposti.
4. Numero di predicati proposti dopo la canonicalizzazione (compresi singleton e outlier).
5. Compression ratio **proposto** (`33046 / units_proposed`), solo quando il modello ha completato l'intero inventario.
6. Compression ratio **approvato** distinto e non disponibile finchÃ© non ci sono fusioni validate.
7. Casi a rischio di over-merge da ispezionare prima di eventuali autorizzazioni.

## Limiti del metodo

Due evidenze per etichetta non dimostrano l'equivalenza di tutte le occorrenze nel corpus. Il LLM lavora su campioni e puÃ² produrre errori di interpretazione dei ruoli, modalitÃ  e direzione. Il campionamento non Ã¨ un Gold indipendente. Le proposte, pur complete, devono essere presentate come **automatiche/non validate** e non come canonicalizzazione semantica certificata. La F1 della canonicalizzazione non si ricava dal Gold delle relazioni Week 4a.

## Impatto sul progetto

L'estrazione Week 2, Neo4j Week 3, i Gold Week 4a, gli embedding e i cluster Week 4b rimangono immutati. Nessun dato viene scritto su Azure a parte le normali richieste al modello e nessuna proprietÃ  del grafo viene aggiornata.
