# STEP 11A â€” Verifica preliminare delle matrici prima del clustering

## PerchÃ© Ã¨ necessario

Il piano esecutivo Week 4b richiede il clustering dei predicati tramite HDBSCAN e agglomerativo dopo la costruzione degli embedding. Il passaggio intermedio consente di accertare l'allineamento tra vettori, metadati e sorgenti prima di eseguire procedure di clustering costose, e di stimare ripetizioni e differenze fra universi.

## Input

Due triple Step 10, ciascuna composta da:

- `embeddings_<universe>_v1.npz`: array `embeddings` di forma `(N,3072)` e dtype `float32`.
- `embedding_metadata_<universe>_v1.csv`: colonne `embedding_index`, `embedding_request_id`, `embedding_text`, `assertion_kind` e altre colonne originali.
- `manifest_<universe>_v1.json`: hash SHA-256, record di input e configurazione.

Sono richiesti anche i due CSV congelati `embedding_requests_<universe>_v1.csv` per controllo SHA-256; non vengono riscritti.

## Controlli

1. Presenza di tutti i file necessari e integritÃ  degli hash dei manifest.
2. Controlli dimensione, dtype, finitezza e norma L2 non nulla.
3. Allineamento ordine metadati/matrice e unicitÃ  degli ID delle richieste.
4. Conteggi delle occorrenze identiche di `embedding_text` dopo `strip` e `casefold` e distribuzione `assertion_kind`.
5. Estrazione di tre vicini per un massimo di 64 anchor casuali da un pool di 512 punti per universo, con seed fisso 20261108.

Le similaritÃ  sono calcolate sui vettori normalizzati; gli esempi **non rappresentano i vicini globali** ma solo quelli del campione. Il metodo non fissa soglie di clustering e non implica che due predicati simili siano sinonimi. L'importanza della verifica manuale anti-overmerge Ã¨ coerente con i rischi documentati in CESI/EDC.

## RiproducibilitÃ

I seed, nomi delle colonne, dimensioni, hash e quantitÃ  del campione sono salvati nei JSON. I nuovi output stanno in una cartella separata `week4b-clustering-preflight-v1`. Il tool non ha accesso a chiavi nÃ© chiama API esterne.

## Successivo STEP 11B

Clustering candidato per universo e, dopo verifica dei tipi `assertion_kind` e delle similaritÃ , definizione di una strategia prudente HDBSCAN + agglomerativo. Prima di rendere canonici i gruppi serve la revisione qualitativa, soprattutto delle coppie di predicati che hanno direzioni o significati incompatibili. Nomina e definizione sono un task LLM separato. Compression ratio solo dopo la canonicalizzazione verificata.
