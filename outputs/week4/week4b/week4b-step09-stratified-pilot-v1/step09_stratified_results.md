# Week4b STEP9 â€” Pilot stratificato per dimensione dei gruppi

**Diagnostica su sole label; non Gold, non canonicalizzazione.**

- Gruppi selezionati: 12 (2 Ã— 3 fasce Ã— 2 universi)
- Completati: 12/12
- Flags LLM: {'SPLIT_REQUIRED': 12}

| Universo / fascia | Completati | Selezionati |
|---|---:|---:|
| entity_relations / 3-4 | 2 | 2 |
| entity_relations / 5-8 | 2 | 2 |
| entity_relations / 9+ | 2 | 2 |
| event_arguments / 3-4 | 2 | 2 |
| event_arguments / 5-8 | 2 | 2 |
| event_arguments / 9+ | 2 | 2 |

## Vincoli
- I 4 gruppi grandi dello STEP9 originale restano salvati e invariati.
- I gruppi campionati sono fissi tra esecuzioni: i checkpoint non cambiano la selezione.
- Non eseguire tutti i 1.843 gruppi prima di valutare la coesione per fascia.
- Rumore e non assegnati non possono essere fusi automaticamente.
- Nessun mapping canonico o metriche finali prima del controllo dei giudizi.
