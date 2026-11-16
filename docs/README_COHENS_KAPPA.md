# Week 4 â€” Deterministic Cohen's Îº tool

Lo script `week4_compute_cohens_kappa.py` confronta due output di annotazione indipendenti con matching esatto su `report_id` e `candidate_id`.

Calcola per ogni report e in modalitÃ  pooled:

- `n11`: A PRESENT, B PRESENT
- `n10`: A PRESENT, B ABSENT
- `n01`: A ABSENT, B PRESENT
- `n00`: A ABSENT, B ABSENT
- `Po`
- `Pe`
- Cohen's Îº
- positive Dice
- Jaccard
- prevalenza PRESENT di A e B

Non esegue fuzzy matching.

## Input accettati

Per `--a` e `--b` puoi passare:

- un singolo JSON;
- una cartella contenente piÃ¹ JSON;
- uno ZIP contenente piÃ¹ JSON.

Lo script ignora JSON non pertinenti quando legge una cartella/ZIP, ma richiede che i file di annotazione abbiano `report_id` e `mentions`.

Fallisce se:

- A e B non hanno gli stessi report;
- i candidate ID non coincidono;
- gli hash del candidate universe differiscono;
- esistono duplicati;
- resta anche un solo `UNREVIEWED`;
- una decisione non Ã¨ `PRESENT` o `ABSENT`.

## Comando consigliato

Dalla root del repository:

```powershell
python .\src\week4_compute_cohens_kappa.py `
  --a .\outputs\week4\annotations\pilot_v1_2\final_A `
  --b .\outputs\week4\annotations\pilot_v1_2\final_B `
  --out-dir .\outputs\week4\annotations\pilot_v1_2\iaa
```

Oppure direttamente due ZIP:

```powershell
python .\src\week4_compute_cohens_kappa.py `
  --a .\Annotator_A.zip `
  --b .\Annotator_B.zip `
  --out-dir .\outputs\week4\annotations\pilot_v1_2\iaa
```

Output:

```text
cohens_kappa_summary.json
cohens_kappa_per_report.csv
```

Il Gate predefinito Ã¨ `Îº >= 0.70`. Puoi cambiarlo con `--gate`.

## Exit code

- `0`: calcolo valido, Gate PASS
- `2`: calcolo valido, Gate FAIL
- `1`: errore nei file/protocollo
