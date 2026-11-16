# Week 5 â€” Audit della copertura del Gold per i match UNCERTAIN

## PerchÃ© `--score` si blocca

`SCORE BLOCKED: unresolved=2/11; NO WRITES` Ã¨ un comportamento corretto e deliberato. Il matching alla Gold richiede un ID e un indice esistenti, mentre la relazione puÃ² essere vera nella fonte ma assente dalle 491 coppie candidate annotate. Non trasformare un caso incerto in `MATCH` o `NO_MATCH` per forzare la F1.

## Come installare

Estrai lo ZIP nella **root** del progetto `cti-kg-thesis-starter`. Mantieni la struttura `src`, `docs`, `outputs/week5` e non spostare il CSV delle tue revisioni da `outputs/week5/pilot3-g09g11-pair-extension-v1/reviews/pair_decisions_11.csv`. Non modificare nÃ© sovrascrivere le vecchie estrazioni o il Gold.

## Esecuzione PowerShell

```powershell
python src/test_week5_gold_coverage_audit.py
python src/week5_gold_coverage_audit.py --check-only
python src/week5_gold_coverage_audit.py --run
```

### File generati

`outputs/week5/pilot3-gold-coverage-audit-v1/results/unresolved_gold_coverage_audit.csv`

Contiene **solo** le predizioni ancora `UNCERTAIN`/`PENDING`, le evidenze, e la verifica delle coppie di superfici nell'universo di 491 candidati della Week 4a. Se `candidate_universe_exact_endpoint_pair_count=0`, vuol dire esclusivamente **assenza di quella coppia di stringhe** fra i candidati, non prova che nessuna relazione semanticamente equivalente esista altrove.

`outputs/week5/pilot3-gold-coverage-audit-v1/results/gold_coverage_audit_summary.json`

Registra conteggi e SHA degli input. Non modifica il file revisionato, non esegue scoring, non scrive in Neo4j e non chiama Azure. In caso di output giÃ  esistenti ma diversi si ferma, per proteggere il precedente audit.

## Prossima decisione scientifica

Un Gold costruito da un insieme **non esaustivo** di candidate relations non Ã¨ un Gold esaustivo dei fatti presenti nel report. Una relazione supportata ma fuori dall'universo annotato richiede **audit di copertura separato**, non un `NO_MATCH` forzato e neppure una promozione automatica a vero positivo. Conservare la valutazione chiusa `17 -> 29` congelata e registrare questa verifica come analisi di un limite metodologico. Un'eventuale estensione Gold deve essere versionata, verificata indipendentemente e applicata simmetricamente a tutte le baseline; non aggiungere solo i fatti trovati dalla propria pipeline.

**Il comando preesistente `python src/week5_g09g11_pair_extension.py --score` resta deliberatamente bloccato**, e il Cancello 4 resta `NOT_ASSESSED`.
