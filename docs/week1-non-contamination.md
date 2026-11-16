# Week 1 â€” Regola di non-contaminazione

## Decisione

**Opzione A â€” nessuna lista esterna di alias viene usata come input dell'entity resolver.**

Le fonti esterne di alias (ad esempio MITRE ATT&CK Groups, Malpedia, HiP, ETDA/MISP quando usate) sono riservate alla costruzione/validazione del ground truth e alla valutazione sperimentale.

## Motivazione

Questa scelta evita contaminazione tra dati usati per far funzionare il resolver e dati usati per misurarlo. Il resolver dovrÃ  quindi scoprire le equivalenze cross-report a partire dalle evidenze presenti nel corpus e da segnali generici (similaritÃ  stringa, embedding, contesto di grafo, compatibilitÃ  temporale ed eventuale adjudication LLM), senza effettuare lookup diretto nelle liste usate per la valutazione.

## Claim consentito

Se la valutazione held-out confermerÃ  i risultati, il claim sarÃ  del tipo: **"il sistema scopre alias cross-report dal testo e dal contesto del grafo"**, non "il sistema estende una lista di alias giÃ  nota".

## Vincolo

Questa decisione viene fissata nella Settimana 1 e non deve essere cambiata retroattivamente dopo aver osservato i risultati finali.
