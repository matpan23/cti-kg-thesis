# Week 5 â€” Stato scientifico e prossimi gate

**Baseline congelata:** 988 report, 24.570 chunk, 87.850 `RelationAssertion` con tracciabilitÃ  verificata nella Week 3.

**Gold pilota:** 169 relazioni manuali in G09, G11, G24; non confondere la selezione Gold di 25 report con 25 report giÃ  annotati.

**Diagnosi G24:** 30 proposte `ENTITY_RELATION` originali, 0 sopravvissute al validatore; riprocessamento offline conservativo ha prodotto 14 candidate localizzate. L'annotazione di source support Ã¨ 12 YES e 2 NO, non una valutazione di recall.

**Nuovo confronto:** la baseline relazionale Ã¨ composta da 17 `ENTITY_RELATION` (2 G09, 15 G11, 0 G24). L'esperimento corretto conserva le 17 e aggiunge 12 relazioni G24. I 57 `EVENT_ARGUMENT` del confronto originale sono esclusi dal denominatore relazione-relazione, ma conservati per un benchmark dedicato.

**Match Gold:** 10 candidati G24 da un audit motivato, non adjudicati; altre proposte per G09/G11 da ispezione del testo. Nessuna proposta Ã¨ una decisione definitiva senza revisore.

**Exact lessicale operativo (non F1 semantica):** baseline 0/17 match, sperimentale 2/29 match; Gold 169. Misura volutamente conservativa e insensibile a sinonimia, inversione e coreferenza.

**Per la partial semantica:** usare revisione dei 29 output e abbinamento uno-a-uno, con un solo Gold-ID per predizione, senza doppio conteggio. Un fatto presente nel testo ma assente nel Gold puÃ² risultare `NO_MATCH` nel benchmark closed-world senza essere semanticamente falso nel mondo reale.

**Per la strict:** servono anche tipi/ruoli e attributi di incertezza allineati in gold e prediction; non imputare un tipo non estratto.

**Gate4:** ancora NOT_ASSESSED. Non interpretare miglioramenti apparenti su G24, il report usato per la diagnosi, come verifica indipendente. Completare il set di valutazione, protocollo per eventi, baseline GraphRAG e LlamaIndex, e report finale con P/R/F1 a pari condizioni prima di confrontarsi con la soglia 0,75.
