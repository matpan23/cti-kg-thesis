# STEP 11I â€” Protocollo e conclusioni preliminari

## PerchÃ© serve

Il semplice numero di sentinelle `DIFFERENT` non piÃ¹ nel medesimo gruppo sovrastima la capacitÃ  di separazione del reclustering: puÃ² indicare rumore. Inoltre una nuova configurazione HDBSCAN puÃ² creare **nuove** coppie non presenti nella baseline. Entrambi i fenomeni vanno analizzati separatamente.

## Regole

1. Le unitÃ  sono gli embedding_request_id, con universo e indice originali verificati.
2. `SAME_GROUP` richiede che entrambi gli elementi siano assegnati allo stesso gruppo.
3. `DIFFERENT_GROUPS` richiede due cluster diversi e nessun rumore.
4. `MEMBER_NOISE`, `REPRESENTATIVE_NOISE` e `BOTH_NOISE` non dimostrano qualitÃ  del modello.
5. Confrontare tutte le coppie nei nuovi cluster con `origin_group_id` della baseline: originale uguale, originale diverso, un noise, entrambi noise.
6. Nessuna decisione di merge viene prodotta dall'audit; nessuna metrica P/R/F1 Ã¨ calcolabile da etichette LLM non validate.
7. `entity_relations` e `event_arguments` restano universi separati.

## Punto di controllo

Il passo successivo consigliato Ã¨ un controllo qualitativo limitato sulle 11 coppie tra gruppi baseline distinti e un campione delle altre coppie nuove, poi passare alla fase semantica *Define â†’ Canonicalize*, invece di effettuare ulteriori sweep indiscriminati di HDBSCAN.

Prima di scrivere il grafo canonico, verificare indipendentemente la provenance al 100% richiesta dal Cancello 2, attualmente non attestata per il collegamento dei predicati ai contesti sorgenti.
