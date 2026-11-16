# Week 5 â€” G24: diagnosi delle perdite di estrazione e grounding

## Perimetro

Verifica offline sui quattro estratti originali relativi ai 7 chunk di G24. Non sono state effettuate chiamate Azure/Neo4j e non Ã¨ stato modificato il corpus congelato.

## Risultati

| Tipo di elemento | LLM proposti | Grounding accettati | Rifiutati |
|---|---:|---:|---:|
| Entity | 56 | 29 | 27 |
| Event | 17 | 15 | 2 |
| Entity relation | 30 | **0** | **30** |
| Event argument | 28 | 4 | 24 |
| **Totale** | **131** | **48** | **83** |

23 delle 27 entitÃ  rigettate sono marcate `mention_unit_ids is not contiguous`; 4 sono rigettate per occorrenza testuale esatta ambigua. Tutte le 30 `entity_relation` vengono rigettate per endpoint non accettato (24 soggetto, 6 oggetto), non per un giudizio indipendente sulla veridicitÃ  semantica della relazione.

La prima validazione registrava 89 rifiuti. Il grounding R1 ne registra 83: sei elementi precedentemente rifiutati non risultano piÃ¹ rifiutati (tre entitÃ  e tre eventi). Non Ã¨ stata recuperata alcuna entity relation.

## Interpretazione

C'Ã¨ una incompatibilitÃ  operativa tra alcune menzioni proposte con piÃ¹ `mention_unit_ids` non contigui (possibili riferimenti a occorrenze ripetute della stessa entitÃ  nel chunk) e la regola di validazione della **singola menzione**, che richiede unitÃ  contigue e localizzazione non ambigua. I rifiuti delle entitÃ  si propagano alle relazioni che le referenziano. L'ipotesi sul comportamento dell'LLM Ã¨ supportata dalle liste `mention_unit_ids`, ma richiede di verificare il prompt e il codice del validatore per essere dimostrata come causa di design.

## Intervento raccomandato â€” esperimento separato e reversibile

1. Conservare gli output Week 2/Week 3 congelati invariati.
2. Verificare le 30 relazioni proposte nella tabella allegata e le loro menzioni sorgente sui 7 chunk originali, inclusi gli `evidence_unit_ids` e gli offset assoluti.
3. Testare in una directory nuova un recupero *solo quando* ciascun endpoint puÃ² essere ancorato in modo univoco e verificabile a una singola occorrenza contigua all'interno dell'evidenza pertinente; non accettare automaticamente liste multi-occorrenza, contesti ambigui o relazioni plausibili ma non supportate.
4. Confrontare: completezza delle relazioni grounded, precisione manuale del recupero, effetto sulla F1 semantica rispetto al Gold sullo stesso criterio di matching. Non attribuire F1 al solo aumento di conteggi.
5. Estendere l'intervento su un dev set indipendente prima di ricalcolare l'eventuale Gate 4.

## Limiti

- Le 30 `entity_relation` sono proposte del modello, **non** 30 relazioni Gold sicuramente corrette.
- L'audit del Gate 2 al 100% riguarda le **asserzioni accettate** nel grafo congelato, non quelle rifiutate.
- L'insieme Gold di G24 contiene 87 annotazioni, ma il task di annotazione non coincide necessariamente uno-a-uno con tutte le categorie dello schema estratto.
- Questi estratti non contengono il testo completo dei chunk o il codice del validator: non consentono di dichiarare una strategia di recovery giÃ  validata.

## Artefatti

- `rejected_entity_relations_G24.csv`: 30 proposte rifiutate, endpoint originali, label, evidence unit IDs, motivo del rifiuto; revisione semantica lasciata `PENDING`.
- `per_chunk_loss_G24.csv`: distribuzione delle perdite.
- `recovered_items_G24.csv`: 6 elementi non piÃ¹ rifiutati dopo il grounding.
- `g24_diagnostic_summary.json`: riepilogo e SHA-256 delle fonti.
