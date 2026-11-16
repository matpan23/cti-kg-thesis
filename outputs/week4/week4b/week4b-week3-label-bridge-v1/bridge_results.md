# Week 3 â†” Week 4b â€” Verifica globale delle etichette

**Stato: PASS per il collegamento tipo + etichetta esatta (inventari completi).**

## Risultati

| Metrica | ENTITY_RELATION | EVENT_ARGUMENT | Totale |
|---|---:|---:|---:|
| Etichette distinte nel grafo | 12.690 | 20.356 | 33.046 |
| Etichette distinte Week 4b | 12.690 | 20.356 | 33.046 |
| Match esatti (tipo + testo) | 12.690 | 20.356 | 33.046 |
| Asserzioni rappresentate | 32.079 | 55.771 | 87.850 |
| Etichette non abbinate | 0 | 0 | 0 |

- Il file Neo4j nuovo contiene **33.046** righe, non le 5.000 della precedente esportazione troncata.
- Le due coppie ortografiche Unicode NFKC (`defines/deï¬nes`, `exfiltrated file/exï¬ltrated file`) sono **entrambe** preservate nel join esatto. Non Ã¨ stato necessario applicare NFKC per abbinare le etichette.
- Ogni `(assertion_kind,predicate)` compare una sola volta in entrambi gli inventari. Ogni `predicate_id` Week 4b Ã¨ unico.
- Tutti i valori `occurrences`, `report_count` e `example_assertion_id` sono presenti e coerenti; la somma delle occorrenze Ã¨ 87.850, identica al totale del Gate 2 Week 3.
- Non Ã¨ stato effettuato alcun merge, naming canonico o cambiamento al database.

## Portata della prova

La chiave `(assertion_kind, predicate)` permette di trovare in modo deterministico l'etichetta Week 4b corrispondente a una asserzione Neo4j, e viceversa tutte le occorrenze **candidate** di quella etichetta. Il CSV aggregato, perÃ², fornisce un solo `example_assertion_id` per etichetta, non l'elenco degli ID di tutte le 87.850 occorrenze. Pertanto **non certifica in modo indipendente la derivazione `predicate_id â†’ assertion_id` per ogni asserzione**, nÃ© l'equivalenza semantica di predicati differenti.

Il Gate 2 di Week 3 resta PASS sulla provenance di tutte le 87.850 asserzioni, in base al suo audit congelato. Il presente controllo dimostra **la copertura esatta degli inventari lessicali**. Il campo `provenance_certified=NO` nello staging Week 4b non va reinterpretato come assenza di evidenza nel Layer 1.

## RiproducibilitÃ

Il file `bridge_summary.json` contiene gli SHA-256 delle due sorgenti e di `raw_label_bridge_complete.csv`. Conservare i risultati in `outputs/week4/week4b/week4b-week3-label-bridge-v1/`, mantenendo immutati gli inventari upstream.
