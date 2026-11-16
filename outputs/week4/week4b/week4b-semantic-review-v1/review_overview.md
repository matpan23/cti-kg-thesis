# Week 4b â€” STEP 11C: schede per revisione semantica

**Stato:** generazione schede, non ancora giudizio umano. Nessun cluster canonico approvato.

| Universo | Gruppi candidati | Menzioni da rivedere | Noise campionato |
|---|---:|---:|---:|
| entity_relations | 25 | 231 | 20 |
| event_arguments | 24 | 307 | 20 |

## PrioritÃ  iniziali â€” solo euristica numerica

Le prioritÃ  non sono valutazioni di equivalenza. Coseno minimo basso = maggiore dispersione.

| # | Universo | Gruppo | Membri | Coseno minimo | Rappresentante |
|---:|---|---|---:|---:|---|
| 1 | event_arguments | P000001 | 15 | 0.368872 | object replaced |
| 2 | event_arguments | P000015 | 22 | 0.519935 | network accessed |
| 3 | entity_relations | P000001 | 8 | 0.53394 | owned by |
| 4 | entity_relations | P000017 | 16 | 0.542905 | associated exclusively with |
| 5 | event_arguments | P000022 | 10 | 0.548166 | supporting organizations |
| 6 | event_arguments | P000008 | 17 | 0.550918 | installed software |
| 7 | event_arguments | P000010 | 28 | 0.553037 | file used |
| 8 | event_arguments | P000004 | 47 | 0.554511 | malware used in operation |
| 9 | event_arguments | P000011 | 17 | 0.564156 | execution argument |
| 10 | entity_relations | P000007 | 20 | 0.567086 | runs via executable |
| 11 | event_arguments | P000007 | 9 | 0.574357 | API call |
| 12 | event_arguments | P000002 | 11 | 0.580022 | accused person |
| 13 | entity_relations | P000010 | 15 | 0.58361 | used in targeted attacks against |
| 14 | entity_relations | P000002 | 17 | 0.587892 | used by |
| 15 | entity_relations | P000006 | 9 | 0.590081 | placed at |

## Metodo e limiti

- Confrontare membro, rappresentante, soggetto/oggetto e frase sorgente. Il CSV attuale contiene etichette, **non** contesto testuale completo.
- `SAME`: equivalenza semantica **e** stessa direzione; `DIFFERENT`: distinto; `UNCERTAIN`: contesto insufficiente.
- `ACCEPT` solo se ogni membro del gruppo Ã¨ equivalente; `SPLIT` se esistono sottoinsiemi distinti; `REJECT` se il gruppo Ã¨ incoerente; `UNCERTAIN` se mancano prove.
- Valutare anche esempi noise, non eliminarli: HDBSCAN puÃ² produrre falsi negativi.
- Se il solo predicato non basta, lasciare `UNCERTAIN` e reperire il contesto dal livello immutabile della pipeline.
- Non modificare input congelati, matrici, gold set o output del pilot; non assegnare ora nomi canonici.

## Prossimo gate

Revisionare prima i 15 gruppi prioritari in `review_priority_first.csv`, poi gruppi restanti e noise. Solo dopo scegliere se correggere clustering/feature o passare alla definizione con LLM, registrando cambi di versione.
