# Week 5 â€” consolidamento della revisione G24 (12 YES / 2 NO)

La versione precedente dello script di audit legge `outputs/week5/g24-semantic-review-v1/inputs/reviewer_submitted_14.csv`, **non** il file `human_review_template_14.csv` aggiornato dall'annotatore. Per questo il vecchio `test_02_review_yes_preserved` passava ancora con 14 YES.

Questa patch contiene due nuovi file in `src/`: un nuovo script di sincronizzazione e il test aggiornato. **Non contiene e non sovrascrive alcun CSV di revisione**: i giudizi rimangono quelli forniti dall'annotatore, da copiare solo dopo controllo.

1. Estrarre lo ZIP nella root `cti-kg-thesis-starter`, sovrascrivendo soltanto `src/test_week5_g24_review_audit.py`.
2. Verificare che il CSV revisionato sia `outputs/week5/g24-recovery-v1/results/human_review_template_14.csv`. Deve contenere 12 YES e 2 NO alle chiavi `chunk-00005 / R3` e `chunk-00005 / R4`. Se il file Ã¨ altrove, passare `--source "percorso\revisionato.csv"` ai comandi di sincronizzazione.
3. Eseguire:

```powershell
python src/week5_g24_sync_review.py --check-only
python src/week5_g24_sync_review.py --run
python src/test_week5_g24_review_audit.py
python src/week5_g24_review_audit.py --check-only
python src/week5_g24_review_audit.py --run
```

La sincronizzazione confronta soggetto, predicato, oggetto, chunk, report ed evidenza con l'input audit precedente e **rifiuta qualsiasi modifica** a tali campi. Salva l'input preesistente una sola volta in `outputs/week5/g24-semantic-review-v1/results/reviewer_submitted_14_original_backup.csv`. Non tocca Week 2/3/4, Gold o Neo4j.

L'output dell'audit avrÃ  `user_review_decisions: {"YES": 12, "NO": 2}`, mentre il conteggio `PLAUSIBLE_GOLD_MATCH=10 SOURCE_MEANING_CONCERN=2 SOURCE_SUPPORTED_NO_DIRECT_GOLD_PAIR=2` rimarrÃ  invariato: quest'ultimo misura le categorie del controllo esperto, non le decisioni umane nÃ© una F1.

Anche dopo questa sincronizzazione la F1 `partial`/`strict` e il Gate 4 **non** sono stati valutati. Le 10 corrispondenze Gold sono provvisorie e non 10 veri positivi approvati.
