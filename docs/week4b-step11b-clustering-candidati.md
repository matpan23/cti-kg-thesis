# Week 4b â€” STEP 11B: HDBSCAN + agglomerativo a soglia conservativa

## 1. Contesto

La Week 4b della tesi sviluppa un layer di **predicate canonicalization schema-free**. Il piano esecutivo prevede: (i) embedding dei predicati distinti, (ii) clustering con HDBSCAN e agglomerativo, (iii) definizione/naming dei cluster con LLM e revisione umana, (iv) compression ratio sul registro definitivo.

Gli STEP 09â€“10 hanno giÃ  prodotto il pilot (10/10) e **33.044 embedding** (12.689 Entity Relations + 20.355 Event Arguments) da `embedding_text`, con vettori `float32` di 3072 dimensioni. Lo STEP 11A ha validato hash, allineamento, norme e vicini campionari; ha rilevato 12.637 e 20.319 testi distinti per confronto `casefold`, rispettivamente.

## 2. Input e tracciabilitÃ

Gli input sono **immutabili**:

- `outputs/week4/week4b/week4b-embedding-full-v1/embeddings_<universe>_v1.npz` (array `embeddings`);
- `.../embedding_metadata_<universe>_v1.csv` (contiene `embedding_index`, `embedding_request_id`, `embedding_text`, `assertion_kind`);
- `.../manifest_<universe>_v1.json`;
- i CSV congelati in `week4b-embedding-input-v1`.

Lo script verifica che SHA-256 dei tre file corrispondano ai valori del manifest STEP 10, controlla sequenzialitÃ  degli indici, cardinalitÃ  e unicitÃ  degli ID. Se fallisce, **non modifica niente**.

## 3. Metodologia e motivazioni

1. **Separazione per universo**. Non mescolare Entity Relations con Event Arguments, perchÃ© rappresentano fenomeni diversi.
2. **Protezione per `assertion_kind`**. HDBSCAN si esegue distintamente per ogni valore di `assertion_kind`; nessun raggruppamento tra kind diversi.
3. **Normalizzazione L2** degli embedding per utilizzare una geometria compatibile con la similaritÃ  coseno.
4. **PCA randomizzata (24 dimensioni per default)** con seed fisso `20261108`. La riduzione Ã¨ un compromesso computazionale ed Ã¨ una decisione sperimentale che puÃ² distorcere le distanze. Si registra la quota di varianza spiegata e si deve valutarne la sensibilitÃ .
5. **HDBSCAN** con `cluster_selection_method='leaf'`, `min_cluster_size=5`, `min_samples=4`, distanza euclidea nello spazio PCA normalizzato. `leaf` privilegia gruppi locali piÃ¹ granulari; le etichette `-1` rimangono noise e non vengono automaticamente unite.
6. **Agglomerativo complete-linkage su centroidi** (non sui singoli 20.355 vettori): solo tra sottocluster HDBSCAN dello stesso kind, usando cosine nello spazio **originale a 3072 dimensioni**. La soglia dinamica Ã¨ ricavata dal 90Â° percentile dei migliori vicini fra centroidi (fino a 256 campioni), con limite inferiore `0.97` e superiore `0.995`. `complete-linkage` evita in parte le fusioni a catena, ma non garantisce equivalenza semantica.
7. **Review queue**. Per ogni gruppo candidato si forniscono rappresentante vicino al centro, outlier, dimensione, dispersione e sottocluster originali. Nessun nome o definizione canonica viene generato in questo STEP.

Questa scelta segue l'impostazione del piano: *Extract â†’ Define â†’ Canonicalize* (EDC) e clustering ibrido con controlli anti-overmerge. **Non** presume che `uses`, `deploys`, `leverages` siano intercambiabili in qualunque contesto. Un gruppo semanticamente incoerente va diviso o lasciato non canonicalizzato.

## 4. Limiti metodologici (da riportare nella tesi)

- Due predicati con embedding simili possono essere **opposti, direzionali o temporalmente incompatibili** (`exploits` vs `patches`, `infects` vs `is infected by`). La semplice similaritÃ  coseno non dimostra equivalenza.
- HDBSCAN su embedding ridotti puÃ² trovare cluster ampi, o classificare gran parte dei dati come noise. **Entrambi sono esiti diagnostici**, non errori da correggere a forza.
- La soglia dinamica considera i centroidi, non ogni coppia di predicati originali. La review deve includere i casi piÃ¹ distanti.
- Il pilot seleziona un campione, quindi **le statistiche pilot non si estrapolano automaticamente** al corpus completo.
- Precision/recall del clustering e compression ratio richiedono un riferimento umano e un registro dei predicati canonici versionato; non vengono calcolati qui.

## 5. Output e schema

Per ogni universo, il pilot salva:

```
outputs/week4/week4b/week4b-clustering-candidates-v1/pilot/<universe>/
  candidate_assignments.csv
  candidate_review_queue.csv
  statistics.json
  manifest.json
```

Campi salienti `candidate_assignments.csv`: `source_embedding_index` (riga originale, zero-based), `embedding_request_id`, `assertion_kind`, `embedding_text`, `hdbscan_cluster_id`, `candidate_group_id`, `hdbscan_membership_probability`, `review_required`.

Campi salienti `candidate_review_queue.csv`: `candidate_group_id`, `assertion_kind`, `members`, `hdbscan_subclusters`, `centroid_cosine_min`, `member_cosine_min`, `sample_representative`, `sample_outliers`, `review_status` (inizialmente `PENDING`). **I campi numerici sono diagnostiche, non confidence di equivalenza.**

## 6. Sequenza di esecuzione

```powershell
python -m pip install -r requirements-week4b-clustering-step11b.txt
python -m unittest discover -s tests -p "test_week4b_clustering_candidates.py" -v
python src/week4b_clustering_candidates.py --check-only
python src/week4b_clustering_candidates.py --pilot
```

Solo dopo aver esaminato le distribuzioni dei gruppi proposti e gli outlier:

```powershell
python src/week4b_clustering_candidates.py --full
```

## 7. Validazione svolta prima della consegna

- Compilazione Python superata.
- 5 test sintetici: selezione deterministica, PCA/norme, separazione dei kind e proposte non canoniche, controllo SHA e idempotenza, protezione da formule CSV.
- **Non** eseguito sul corpus reale dell'utente, che risiede sul suo PC: le misure di clustering sono da acquisire attraverso gli output PowerShell.

## 8. Cosa registrare per la tesi

Versioni di `numpy` e `scikit-learn`, seed, iperparametri, hash dei file, distribuzione dei cluster e noise, valori PCA, annotazione di incoerenze (es. fusioni inappropriate). Successivamente documentare l'adjudication e la definizione dei predicati con LLM, e misurare l'effettivo compression ratio **solo sul registro finale revisionato**.
