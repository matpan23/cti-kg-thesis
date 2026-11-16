# Week 4b â€” STEP 11G: calibrazione offline dei gruppi prioritari

**Esplorazione diagnostica, non ground truth.** Nessun nuovo embedding, Azure o merge.

## Input

- 538 membri nel pilot HDBSCAN; 49 gruppi originali.
- 261 valutazioni LLM v2; 15 gruppi prioritari (tutti marcati SPLIT_REQUIRED).
- Matrici originali STEP10, validate tramite SHA-256 e metadati di riga.

## Confronto fra soglie di similaritÃ  membro-membro (complete linkage)

| Soglia | Sottogruppi | Singleton | Coppie conservate | DIFFERENT con rappresentante rimaste unite | EQUIVALENT non identiche rimaste unite |
|---:|---:|---:|---:|---:|---:|
| 0.70 | 211 | 175 | 69/2818 | 11 | 6 |
| 0.80 | 251 | 241 | 10/2818 | 0 | 2 |
| 0.90 | 259 | 257 | 2/2818 | 0 | 1 |
| 0.97 | 261 | 261 | 0/2818 | 0 | 0 |

## Interpretazione obbligatoria

- Il clustering iniziale usa un threshold 0.97 **tra centroidi**, che NON garantisce similaritÃ  membro-membro 0.97.
- Questo step Ã¨ un **post-split** sperimentale di soli 15 gruppi, non una riesecuzione di HDBSCAN nÃ© un benchmark sul corpus.
- I giudizi LLM v2 sono usati esclusivamente come sentinelle diagnostiche; non costituiscono ground truth.
- `llm_different_to_rep_still_together` non Ã¨ un false-merge rate misurato su gold.
- I 12 EQUIVALENT non-identici richiedono ancora revisione semantica; conservarli non implica correttezza.
- PiÃ¹ singleton non significa automaticamente migliore: puÃ² aumentare il rischio di under-merge.
- I gruppi NON sono predicati canonici, e non si calcola il compression ratio finale.

## Decisione successiva

Confrontare le soglie, ispezionare gli esempi in `manual_review_queue.csv` e
discutere la scelta di una configurazione **solo dopo un controllo qualitativo**.
Il passo successivo sarÃ  un pilot HDBSCAN/agglomerativo ricalibrato, mantenendo
separati entity_relations ed event_arguments, senza toccare il Layer 1.

## TracciabilitÃ

- Metodo: `cosine_complete_linkage`.
- Seed documentato: `20261110` (nessuna componente randomizzata in questo post-split).
- Gruppi analizzati: 15.
- Casi non identici EQUIVALENT/INVERSE/UNCERTAIN per revisione: 17.
