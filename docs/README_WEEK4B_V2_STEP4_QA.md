# Week4b v2 — Step 4 QA / over-merge repair

## Scopo

Il run Step 4 originale resta immutato.

Questo layer registra un controllo manuale mirato di 20 fusioni sospette e
applica una policy conservativa:

- 1 fusione mantenuta;
- 19 fusioni spezzate in canonici propri;
- nessuna nuova chiamata LLM;
- nessun raw predicate eliminato;
- tutti i 12.690 raw predicate restano mappati.

## Decisione mantenuta

```text
usage -> hosts
```

La definizione validata descrive esplicitamente un IP/network infrastructure
usato per ospitare o operare un tool/payload, quindi la semantica è compatibile
con `hosts`.

## Fusioni spezzate

```text
attack -> targets
store in -> includes
have -> owns
member of -> affiliate_with
base on -> variant_of
control -> operated_by
publish -> reveal_of
enable -> supports
drop to -> located_in
instal in -> located_in
identify by -> discovers
replace with -> replaces
report -> provide_to
find -> observes
work at -> affiliate_with
check for -> discovers
phishe -> targets
decode -> decrypts
read -> retrieves_from
```

Motivo generale: equivalenza richiesta dallo Step 4, non semplice vicinanza
semantica. Relazioni broader/narrower, azione vs stato, e direzioni diverse non
vanno fuse.

## Comandi

```powershell
python src/test_week4b_v2_step4_qa.py
python src/week4b_v2_step4_qa.py --check-only
python src/week4b_v2_step4_qa.py
```

## Output

```text
outputs/week4/week4b/week4b-v2-step4-qa/
├── head_assignments_validated.csv
├── canonical_register_v2_validated.csv
├── raw_to_canonical_v2_validated.csv
├── step4_qa_decisions.csv
├── metrics_step4_qa.json
└── run_config.json
```

## Input ufficiale per Step 5

Usare:

```text
canonical_register_v2_validated.csv
raw_to_canonical_v2_validated.csv
```

e non sovrascrivere gli output Step 4 originali.

## Freeze Git

```powershell
git add src/week4b_v2_step4_qa.py
git add src/test_week4b_v2_step4_qa.py
git add configs/week4b_v2_step4_qa.json
git add docs/README_WEEK4B_V2_STEP4_QA.md

git commit -m "week4b-v2: add audited Step 4 over-merge QA layer"
```
