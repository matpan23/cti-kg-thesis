# Week 4b â€” Audit globale proposte di canonicalizzazione (v1)

## Esito

**Elaborazione LLM completata, ma canonicalizzazione semantica non ancora approvata.** L'audit Ã¨ condotto esclusivamente sui quattro file esportati il 13 novembre 2026, senza ulteriori chiamate Azure o Neo4j e senza modificare gli artefatti esistenti.

| Controllo | Risultato |
|---|---:|
| Cluster con checkpoint | 1843/1843 |
| ID raw nel mapping | 33046 |
| Membri embedding nei cluster | 9622 |
| Cluster COHESIVE | 372 |
| Cluster SPLIT_REQUIRED | 1429 |
| Cluster UNRESOLVED (fallback) | 42 |
| Risposte `METADATA_SPLIT_TITLE_ONLY` | 1218 |
| Sottogruppi QA sospesi | 41 (139 membri) |
| Sottogruppi proposti con 2+ membri | 1814 |
| UnitÃ  proposte totali | 29.522 |
| Compression ratio **proposto**, 33.046/29.522 | 1.11936861Ã— |
| Riduzione proposta | 3524 unitÃ , 10.6639% |
| Fusioni semantiche approvate | 0 |

**IntegritÃ  strutturale**: 1.843 ID (universe, candidate_group_id) distinti; 1.843 SHA di checkpoint distinti; 33.046 `predicate_id` distinti; nessun campo canonico approvato riempito; i conteggi dei gruppi LLM sono internamente coerenti. Nel mapping raw si osservano due righe in piÃ¹ rispetto ai 33.044 embedding distinti, giÃ  spiegate dalle coppie Unicode NFKC.

## Allerta scientifica: fusioni sospette NON intercettate dal QA

Il QA blocca 41 sottogruppi, ma diverse altre proposte possono perdere differenze rilevanti; alcuni esempi sono:

| Cluster | Nome proposto | Problema da verificare |
|---|---|---|
| `event_arguments P000506` | `operation_named_linked_analyzed_attributed_described` | Sposta insieme azioni non equivalenti: named, attributed, conducted, analyzed, disclosed, discovered. Separare atti e ruoli. |
| `entity_relations P000024` | `hosted on/by/in/at/as` | Mescola preposizioni con ruoli potenzialmente diversi (hosted on vs by vs as): verificare direzione e tipi degli endpoint. |
| `entity_relations P000175` | `connect to` | Include connessioni tentate e realizzate: modality/stato diverso. |
| `event_arguments P000083` | `Acquisizione o raccolta di credenziali da parte degli attori minacciosi` | credentials analysed o accessed non equivale necessariamente a credentials harvested/obtained. |
| `event_arguments P000043` | `Data Sent or Transmitted` | data sent by e data sent to possono indicare ruoli/direzioni differenti. |
| `event_arguments P000285` | `Shellcode as malware payload or component` | Etichette con shellcode loaded/written/extracted aggiungono azioni rispetto al ruolo generico. |
| `event_arguments P000041` | `malware downloaded/dropped/deployed/loaded and executed` | Download, drop, deploy, load ed execute sono fasi potenzialmente diverse. |
| `entity_relations P000364` | `uses or specifies User-Agent string` | mentions/includes/specifies User-Agent non equivale sempre a uses User-Agent. |
| `entity_relations P000064` | `direct implementation relation` | implemented in/as/using/with possono riflettere relazione diversa. |

Questi sono *segnali di rischio basati sulle etichette*, non giudizi di equivalenza validati sulle evidenze. In particolare, i controlli a pattern non rilevano tutte le differenze di direzione, temporalitÃ , tipo di endpoint, intensionalitÃ  o specificitÃ .

## Cosa costituisce il deliverable della Week 4b

- La componente di embedding e clustering Ã¨ giÃ  completata.
- Il terzo punto (LLM naming/definition) ha elaborato **tutti** i 1.843 cluster; **42** hanno solo una definizione conservativa di fallback e vanno segnalati esplicitamente come unresolved.
- Il mapping versionato **PROPOSED_NOT_APPROVED** e il compression ratio **proposto** sono disponibili.
- Non deve essere presentato come risultato validato il rapporto 1,1194Ã— senza distinguerlo dalla baseline lessicale e dalla canonicalizzazione umanamente approvata.

## Raccomandazione di chiusura

1. Conservare come output completo della pipeline gli attuali checkpoint e i quattro CSV/JSON; **non** rieseguire `--all` nÃ© HDBSCAN.
2. Revisionare con evidence originale le 11 proposte nominate in `manual_priority_examples.csv`, soprattutto i 9 gruppi CRITICAL/HIGH; registrare decisione, motivazione, ruolo degli endpoint e riferimenti alle evidenze. Usare `merge_proposals_review_inventory.csv` per prioritÃ  successive.
3. Fare un controllo manuale stratificato su altri sottogruppi (diverse frequenze, universi e dimensioni), evitando di trattare l'assenza di un flag QA come prova di correttezza.
4. Pubblicare due viste con metriche distinte: **proposte automatiche** (29.522 unitÃ ; 1,11936861Ã—) e **merge semantici approvati** (al momento zero; rapporto semantico validato indisponibile).
5. Solo dopo decidere se congelare una release **proposed/experimental** oppure approvare un sottoinsieme delle fusioni mediante revisione, senza applicare tutte le proposte al grafo.

## Nota sugli input

`cluster_proposal_status.csv` registra descrizioni a livello di cluster; le proposte a livello di sottogruppo e i relativi nomi sono nel mapping completo. L'audit **non** contiene le 12.254 frasi di evidenza: per la validazione semantica vanno aperti i riferimenti nel Layer 1/artefatto `evidence_contexts` preesistente.
