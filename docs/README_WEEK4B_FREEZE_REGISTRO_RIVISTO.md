# Week 4b â€” Freeze riproducibile delle proposte canoniche revisionate

Questo pacchetto **non** dichiara approvata la canonicalizzazione semantica globale. Congela la vista delle *proposte LLM revisionate*, incluso il mapping raw completo, il sorgente LLM non revisionato, le 35 decisioni firmate, le metriche e i rispettivi SHA-256.

## Dove mettere i file

Estrarre lo ZIP nella root `cti-kg-thesis-starter`. Lo ZIP contiene soltanto:

- `src/week4b_freeze_reviewed_proposals.py`
- `src/test_week4b_freeze_reviewed_proposals.py`
- `docs/README_WEEK4B_FREEZE_REGISTRO_RIVISTO.md`
- `outputs/week4/week4b/week4b-reviewed-freeze-v1/` (snapshot congelato, ricevuta e SHA-256 giÃ  pronti)

**Non** crea directory root `data`, **non** modifica `configs` e **non** sovrascrive il registro esistente.

## Esecuzione Windows PowerShell

```powershell
python src/test_week4b_freeze_reviewed_proposals.py
python src/week4b_freeze_reviewed_proposals.py --check-only
python src/week4b_freeze_reviewed_proposals.py --freeze
python src/week4b_freeze_reviewed_proposals.py --verify
```

Serve il pacchetto precedente `Week4b_Registro_Canonico_Proposto_Rivisto_2026-11-13.zip` giÃ  estratto, con tutti gli output della cartella `outputs/week4/week4b/week4b-reviewed-proposals-v1/`, oltre al mapping originario in `outputs/week4/week4b/week4b-full-canonicalization-v1/raw_to_canonical_PROPOSED_NOT_APPROVED.csv`.

`--check-only` legge i 10 file, controlla gli hash e i conteggi e non scrive nulla.
`--freeze` crea la sottocartella `outputs/week4/week4b/week4b-reviewed-freeze-v1/` se manca. **In questo ZIP la sottocartella Ã¨ giÃ  inclusa**, quindi il comando deve restituire `ALREADY_FROZEN_VERIFIED` e non sovrascrive nulla. La cartella conserva copie dei 10 file sorgenti, una ricevuta, manifest e report.
`--verify` ricontrolla i SHA-256 delle copie congelate **e** delle sorgenti locali. Nessun comando usa Azure o Neo4j.

## Risultato ufficiale da presentare

- Predicati raw: **33.046**.
- Cluster processati GPT-4.1 mini: **1.843/1.843**.
- UnitÃ  proposte LLM prima della revisione: **29.522**.
- UnitÃ  proposte dopo 35 decisioni umane: **29.654**.
- **Compression ratio delle proposte revisionate: 1,11438592Ã—.**
- 20 fusioni globali rifiutate, 6 sospese, 9 soltanto candidate.
- **Fusioni semantiche approvate: 0**; metriche canoniche semanticamente validate non disponibili.

L'audit documenta limiti: 35/1.814 proposte revisionate; la revisione si basa su evidenze campionate; la maggior parte delle proposte non Ã¨ firmata; alcune firme non hanno rationale o assertion IDs. Non chiamare queste misure Â«precisione canonicaÂ» o Â«compressione semantica validataÂ».

## Convenzione dei file

La ricevuta Ã¨ `outputs/week4/week4b/week4b-reviewed-freeze-v1/freeze_receipt.json`.
I file realmente congelati sono in `reviewed/` e `source/` nella medesima cartella, con SHA in `freeze_manifest_sha256.csv`.
