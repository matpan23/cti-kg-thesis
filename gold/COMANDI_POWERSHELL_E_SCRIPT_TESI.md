**Scopo:**

# 0. Obiettivo metodologico della Week



# 1. WEEK X â€” TITOLO

## 1.1 TITOLO


---

## 1.2 Caso Script

Script:

```text
src/week1_inventory.py
```

Config:

```text
configs/week1_inventory.yaml
```

Esecuzione:

```powershell
python src\week1_inventory.py --config configs\week1_inventory.yaml
```

Il parametro `--config` ha giÃ  come default lo stesso file, quindi funzionerebbe anche:

```powershell
python src\week1_inventory.py
```

### A cosa serve

Esegue:

- scansione di `reports-Panza.zip`;
- conteggio report;
- estrazione metadata disponibili;
- lunghezze;
- vendor;
- data;
- titolo;
- hash esatti;
- gruppi di duplicati byte-identici;
- selezione deterministica di 20 righe per revisione manuale metadata.

Output principale:

```text
outputs/week1/inventory/
```

Marker:

```text
WEEK1_INVENTORY_OK
```

### Risultato ottenuto

```text
99 directory report
98 report raw primari
1 report primario mancante
56 vendor
2 gruppi di exact duplicate
2 copie extra duplicate
96 report dopo exact dedup
```

Report senza primary raw:

```text
Aikido 982bed19-...
```

Decisione:

```text
non sostituire con artefatti derivati
```

---


# . Tabella riassuntiva degli script Week X

| Script | Comando | Scopo | Stato |
|--------|---------|-------|-------|
| `scripts/check_prereqs.ps1` | `.\scripts\check_prereqs.ps1` | Verifica Python/Git/Docker | completato |
| `scripts/bootstrap_python.ps1` | `.\scripts\bootstrap_python.ps1` | Crea `.venv` e installa Week 0 | completato |
| `src/check_environment.py` | eseguito dal bootstrap | Verifica versioni ambiente | completato |
| `src/neo4j_smoke.py` | `python src\neo4j_smoke.py` | Test Python -> Neo4j | completato |
| `src/structured_output_smoke.py` | `python src\structured_output_smoke.py` | Test Azure Structured Outputs + Pydantic | completato |
| `src/week1_inventory.py` | `python src\week1_inventory.py --config configs\week1_inventory.yaml` | Inventario Panza + exact dedup + metadata sample | completato |
| `src/week1_near_duplicates.py` | `python src\week1_near_duplicates.py --config configs\week1_near_duplicates.yaml` | Near duplicate MinHash/Jaccard | completato |
| `src/week1_ioc_extraction.py` | `python src\week1_ioc_extraction.py` | IoC solo Panza | storico/superato |
| `src/week1_aptnotes_prepare.py` | `python src\week1_aptnotes_prepare.py` | Selezione APTnotes V1 | completato ma superato da V2 |
| `src/week1_aptnotes_prepare_v2.py` | `python src\week1_aptnotes_prepare_v2.py` | Selezione APTnotes corretta per source casefold | completato/autorevole |
| `src/week1_aptnotes_download.py` | `python ... --config ...smoke.yaml` | Download smoke 5 report | completato |
| `src/week1_aptnotes_download.py` | `python ... --config ...full.yaml` | Download full 260 report | completato |
| `src/week1_aptnotes_text_extract.py` | `python ... --config configs\week1_aptnotes_text_extract.yaml` | PDF -> text snapshot | completato |
| `src/week1_aptnotes_text_repair.py` | `python ... --config configs\week1_aptnotes_text_repair.yaml` | Repair 3 PDF problematici | completato |
| `src/week1_combined_dedup.py` | `python ... --config configs\week1_combined_dedup.yaml` | Dedup Panza + APTnotes | completato V6 |
| `src/week1_combined_dedup_finalize.py` | `python ... --config configs\week1_combined_dedup.yaml` | Produce manifest finale corpus | completato |
| `src/week1_combined_ioc_extraction.py` | `python ... --config ...smoke.yaml` | IoC smoke corpus combinato | completato |
| `src/week1_combined_ioc_extraction.py` | `python ... --config ...full.yaml` | IoC full 353 report | completato/autorevole |
| `src/week1_ioc_review_summary.py` | `python ... --config configs\week1_ioc_review_summary.yaml` | Riassunto QA manuale 30 IoC | completato |
| `src/week1_alias_sources_prepare.py` | `python ... --config configs\week1_alias_sources.yaml` | Snapshot MITRE/Malpedia + alias inventory | completato |
| `src/week1_cross_vendor_exact_match.py` | `python ... --config configs\week1_cross_vendor.yaml` | Exact alias match + vendor density + trap cases | completato, Gate da auditare |
| `src/week1_cybermonitor_prepare.py` | `python ... --config configs\week1_cybermonitor_prepare.yaml` | Preparazione del Corpus di CyberMonitor | completato |
| `src/week1_cybermonitor_download.py` | `python ... --config configs\week1_cybermonitor_download_smoke.yaml` | Download smoke 5 report | completato |
| `src/week1_cybermonitor_download.py` | `python ... --config configs\week1_cybermonitor_download_full.yaml` | Download full 700 report | completato |
| `src/week1_cybermonitor_text_extract.py`| `python ... --config configs\week1_cybermonitor_text_extract.yaml` | PDF -> text snapshot | completato |
| `src\week1_expanded_combined_dedup.py` | `python ... --config configs\week1_expanded_combined_dedup.yaml` | Dedup Panza + APTnotes + CyberMonitor | completato V2
| `src/week1_expanded_combined_dedup_finalize.py` | `python ... --config configs\week1_expanded_combined_dedup.yaml` | Produce manifest finale corpus | completato |
| `src\week1_cross_vendor_exact_match_expanded_v2.py` | `python ... --config configs\week1_cross_vendor_expanded_v2.yaml` | Exact alias match + vendor density + trap cases | completato |

---

# . Output autorevoli da non perdere

## Corpus

```text
corpus/source/reports-Panza.zip
corpus/source/aptnotes/raw/
corpus/source/reference_aliases/
corpus/source/cybermonitor/raw/
```

## Manifest finale

```text
outputs/week1/combined_dedup/final_cleaned_corpus_manifest.csv
outputs/week1/expanded_dedup_v2/final_expanded_cleaned_corpus_manifest.csv
```

Conteggio:

```text
988
```

## IoC finali

```text
outputs/week1/iocs/
```

## IoC review

```text
outputs/week1/iocs_review/
```

## Alias reference

```text
outputs/week1/alias_sources/
```

## Cross-vendor

```text
outputs/week1/cross_vendor/
outputs/week1/cross_vendor_expanded_v2/
```

---

# . Comandi utili di controllo

## Contare file

```powershell
(Get-ChildItem -Recurse -File).Count
```

## Controllare esistenza di un file

```powershell
Test-Path <percorso>
```

Esempio:

```powershell
Test-Path outputs\week1\combined_dedup\final_cleaned_corpus_manifest.csv
```

## Vedere ultimi output

```powershell
Get-ChildItem outputs\week1 -Recurse | Sort-Object LastWriteTime -Descending | Select-Object -First 30
```

## Cercare un marker in output salvato

```powershell
Select-String -Path <file> -Pattern "WEEK1_"
```

## Verificare ambiente Python

```powershell
python --version
pip --version
pip list
```

## Aggiornare lock

```powershell
pip freeze > requirements-lock.txt
```

## Git

```powershell
git status
git diff
git log --oneline --decorate -10
```

---
