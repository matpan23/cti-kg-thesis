# Protocollo sperimentale â€” STEP 11F

## Collocazione nel piano ufficiale

- Week 4a: gold set di estrazione; **due annotatori + arbitro + Cohen's Îº â‰¥ 0,70**.
- Week 4b: **embedding â†’ clustering â†’ naming/definition LLM â†’ compression ratio**, con **ispezione manuale delle fusioni incoerenti**. Non Ã¨ prescritto un secondo protocollo a due annotatori.

Lo STEP 11F Ã¨ una *revisione preliminare* dei cluster HDBSCAN giÃ  ottenuti su un pilot di 800 item per universo: usa il modello per **definire e potenzialmente dividere** i gruppi troppo eterogenei. La definizione precede ogni accettazione del cluster canonico, coerentemente con la cautela metodologica su CESI/EDC nel piano.

## Input e livello epistemico

- Il modello riceve soltanto etichette `embedding_text` e rappresentanti dei 49 gruppi; non legge evidenze originali certificate e non riceve il Gold Standard di Week 4a.
- Ogni decisione Ã¨ `PREDICATE_ONLY_LLM_PROPOSAL_NOT_GOLD`.
- Vietato descrivere gli esiti come equivalenze scientificamente provate, predicati canonici definitivi o provenance.
- Vietato modificare evidence graph, Gold Standard, matrici embedding e clustering candidato.

## Classi per item

- `EQUIVALENT`: testo apparentemente interscambiabile **mantenendo soggetto, oggetto, direzione e livello semantico**.
- `INVERSE`: la relazione ha direzione invertita; non equivale per la stessa direzione.
- `DIFFERENT`: significa un altro fatto, anche se tratta lo stesso ambito CTI.
- `UNCERTAIN`: senza contesto o ruoli non si puÃ² concludere.

## Flag di gruppo

- `COHESIVE`: proposta di nucleo semantico omogeneo (resta diagnostica).
- `SPLIT_REQUIRED`: gruppo eterogeneo, richiede divisione o revisione algoritmica.
- `UNCERTAIN`: contesto insufficiente.

Il nome e la definizione suggeriti non vengono adottati direttamente nel KG.

## Validazione

I controlli deterministici rifiutano risposte incomplete, ID mancanti/duplicati e classi sconosciute. Tutto Ã¨ conservato con hash, versione prompt, modello e numero token. Il giudice va confrontato con un controllo umano su un campione **prima** di usarlo per selezionare la configurazione definitiva; il giudice non fornisce etichette di riferimento indipendenti.

PrioritÃ  della revisione: gruppi eterogenei, controesempi dello STEP 11C, negazioni, relazioni inverse e differenze tra `ENTITY_RELATION` e `EVENT_ARGUMENT`.

## Limiti e vincoli futuri

- Nessun IAA di nuovi annotatori: non richiesto per Week 4b.
- L'LLM Ã¨ diagnostico, **non validazione finale**.
- `compression ratio` richiede input/output sull'intero corpus e uno schema accettato; non Ã¨ stimabile correttamente dai soli 49 cluster pilot.
- Il piano prevede il gate provenance 100% del Layer 1. La scoperta di bridge predicate-only non dimostra che il gate sia passato: verificare separatamente Week 3 in Neo4j.
- Futuri esperimenti: configurazione YAML versionata, ID e SHA-256 input, caching, checkpoint, commit Git.
