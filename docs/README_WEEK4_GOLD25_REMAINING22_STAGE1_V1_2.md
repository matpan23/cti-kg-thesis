# Week 4 / Week 5 â€” Remaining 22 Gold campaign, Stage 1

Questo pacchetto NON modifica il pilot G09/G11/G24 e NON ricalcola Gate 3.

Prerequisiti giÃ  verificati nel progetto:

- Gold25 congelato;
- pilot v1.2 entity Gate PASS;
- pilot v1.2 relation Gate PASS;
- guidelines v1.2;
- Week-3 Report.text come autoritÃ  testuale.

## Installazione

Estrarre il contenuto dello ZIP nella root:

`D:\Matteo2\Scuola\UNI\TesiMagistrale\cti-kg-thesis-starter`

I file nuovi sono:

- `configs/week4_gold25_remaining22_stage1_v1_2.yaml`
- `src/week4_prepare_gold25_remaining22_v1_2.py`
- `src/week4_gliner_remaining22_preannotate_v1_2.py`
- `src/week4_build_remaining22_e1_packages_v1_2.py`

Non sovrascrivono gli artefatti pilot.

## 1. Freeze/read-only check dei 22 report

Con `.venv` attivo:

```powershell
python src/week4_prepare_gold25_remaining22_v1_2.py --check-only
```

Output atteso:

- Gold25 = 25
- pilot esclusi = G09/G11/G24
- remaining = 22
- 22 Report.text trovati in Neo4j
- hash/authority/coverage/slice PASS
- zero graph writes
- zero Azure calls

Se PASS:

```powershell
python src/week4_prepare_gold25_remaining22_v1_2.py --run
```

Produce:

`outputs/week4/week4a/annotations/gold25_remaining22_v1_2/`

con:

- `input/*.txt`
- `campaign_manifest.csv`
- `setup_receipt.json`

## 2. Pre-annotazione GLiNER

Lo script legge il CONFIG ORIGINALE giÃ  presente nel repo:

`configs/week4_gliner_pilot_preannotation_v1.yaml`

Quindi riusa esattamente modello, soglia, finestre, overlap e lista interna di label del pilot.

Prima:

```powershell
python src/week4_gliner_remaining22_preannotate_v1_2.py --check-only
```

Poi:

```powershell
python src/week4_gliner_remaining22_preannotate_v1_2.py --run
```

I file annotator-facing NON contengono label GLiNER nÃ© confidence score.

## 3. Creazione dei pacchetti E1 A/B

Prima:

```powershell
python src/week4_build_remaining22_e1_packages_v1_2.py --check-only
```

Poi:

```powershell
python src/week4_build_remaining22_e1_packages_v1_2.py --run
```

Output:

`outputs/week4/week4a/annotations/gold25_remaining22_v1_2/packages/entity_E1/`

I due ZIP sono separati e partono con tutte le decisioni `UNREVIEWED`.

## STOP obbligatorio dopo Stage 1

NON costruire E2.
NON costruire il relation universe.
NON calcolare F1.
NON modificare Neo4j.
NON modificare i Gold finali pilot.

Prima devono essere completati e congelati i due pacchetti E1 indipendenti.

## Regole annotatori

A e B:

- lavorano indipendentemente;
- non vedono le decisioni dell'altro;
- leggono l'intero report;
- per ogni candidato scelgono PRESENT o ABSENT;
- eventuali mention mancanti vanno in `new_mention_proposals`;
- non usano web, STIX, ATT&CK, Malpedia o conoscenza esterna;
- non assegnano tipi semantici;
- non annotano relazioni durante E1.

Al termine di E1, i JSON compilati saranno usati per generare E2 con supplemento anonimo comune.
