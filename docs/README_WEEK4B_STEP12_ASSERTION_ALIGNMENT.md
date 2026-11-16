# Week4b â€” STEP 12: Gold / Neo4j assertion diagnostic

Questo pacchetto contiene un audit **giÃ  calcolato** a partire da `week4a.zip` e dal CSV Neo4j dei tre report G09/G11/G24. **Non assegna F1 canonica**, perchÃ© la valutazione di equivalenza semantica tra predicati non Ã¨ presente nel Gold umano.

## Struttura
- `src/week4b_step12_assertion_alignment.py` â€” script offline opzionale, per ricalcolare l'audit se vuoi.
- `src/test_week4b_step12_assertion_alignment.py` â€” 5 test unitari.
- `docs/week4b_step12_scoring_protocol.md` â€” limiti metodologici e passi necessari.
- `outputs/week4/week4b/week4b-step12-assertion-alignment-v1/` â€” audit, 7 match candidati e relativi SHA.

Nessuna cartella `data`; nessun file in `configs`; nessun cambiamento alla struttura della root del progetto.

## Uso
Estrai lo ZIP nella root `cti-kg-thesis-starter`. I risultati sono **giÃ  presenti**, non devi eseguire alcuno script.

Per riprodurre, con `week4a.zip` e il CSV esportato in un percorso di tua scelta:

```powershell
python src/test_week4b_step12_assertion_alignment.py
python src/week4b_step12_assertion_alignment.py --gold-zip "C:\percorso\week4a.zip" --neo4j-csv "C:\percorso\neo4j_gold3.csv" --check-only
python src/week4b_step12_assertion_alignment.py --gold-zip "C:\percorso\week4a.zip" --neo4j-csv "C:\percorso\neo4j_gold3.csv" --export
```

Lo script legge solamente i file passati come input. Il suo controllo non interroga Neo4j o Azure e non riscrive nÃ© gli originali nÃ© le decisioni canoniche. Non rieseguire il confronto se non hai necessitÃ : i file forniti sono giÃ  verificati.
