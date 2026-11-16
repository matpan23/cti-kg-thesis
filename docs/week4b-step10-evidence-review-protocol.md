# Week 4b STEP 10 â€” Protocollo di revisione dei nuclei semantici

## Obiettivo

Decidere **quali singole forme predicative possono condividere una rappresentazione canonica**, con criteri conservativi su evidenze originali. Il risultato NON deve essere preso dalla coesione HDBSCAN, dal giudizio LLM label-only o dal solo match Unicode.

## UnitÃ  di analisi e prioritÃ

Sono stati scelti i 7 nuclei giÃ  documentati nello STEP 9:

- 4 `PLAUSIBLE_NOT_VALIDATED`, 11 predicati;
- 3 `REJECT_AS_PROPOSED`, 9 predicati usati come hard negatives.

Nessun altro membro, inclusi i 35 `UNRESOLVED` del pilot e gli altri 33.026 raw non inclusi nella coda, riceve una decisione semantica da questo audit.

## Procedura

1. Controllare per ogni riga `assertion_kind`, `predicate_raw`, `predicate_id` e tutte le evidenze recuperate.
2. Controllare soggetto, oggetto/ruolo, direzione, negazione, modalitÃ  (`can`, `might`, `possibly`), temporalitÃ  e specificitÃ . Una relazione tematicamente correlata non Ã¨ necessariamente un sinonimo.
3. Se le evidenze sono insufficienti o mostrano polisemia, lasciare `PENDING` o proporre `DEFER` nel registro separato; non forzare un nome canonico.
4. Solo a fronte di evidenza e revisione motivata si potrÃ  decidere `APPROVE_EQUIVALENCE`; una decisione deve riportare la motivazione, la versione, il revisore e la data. Questo pacchetto non contiene alcun comando che approvi o scriva merge.
5. I nuclei giÃ  respinti devono restare rifiutati **nella forma proposta**; eventuali sottoinsiemi corretti richiedono nuove decisioni esplicite, senza riutilizzare l'ID di sottogruppo improprio.

## Interpretazione delle evidenze

Il `gate2_audit.json` della Week 3 certifica il percorso all'evidenza per le 87.850 asserzioni. L'inventario Week 4b rappresenta 33.046 **etichette distinte**, non 33.046 asserzioni. Il join per `assertion_kind + predicate` serve a recuperare le occorrenze pertinenti; **non** deduce un `predicate_id â†’ assertion_id` univoco.

## Risultati attesi

- Un pacchetto di evidenze e decisioni inizialmente pendenti.
- Zero merge semantici automatici.
- Una verifica contestualizzata su un sottoinsieme limitato, con limiti dichiarati.

Non calcolare ancora il compression ratio semantico finale e non modificare il layer 1 o il gold standard Week 4a.
