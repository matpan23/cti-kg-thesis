# Week 5 â€” G24: recupero sperimentale delle menzioni non contigue (v1)

## Scopo e decisione metodologica

Il grafo **Week 3 resta congelato**. Il Gold Standard Week 4a **non viene utilizzato per scegliere i recuperi**. Questo pacchetto crea soltanto **candidati strutturalmente verificabili**, da valutare semanticamente in seguito. Non inserisce nuove predizioni in Neo4j e non riscrive i risultati delle Week 2, 3 o 4.

Baseline G24: 7 chunk elaborati, 131 item proposti, 48 accettati, 83 rifiutati. Nello specifico: 30 `ENTITY_RELATION` proposte, **0** accettate; 28 `EVENT_ARGUMENT` proposti, **4** accettati. La ricostruzione della baseline usa il **validatore originale** `src/week2_revalidate_v5_2_grounding_r1_generic.py`, con `max_adjacent_mention_expansion_units=2` e `max_assertion_endpoint_closure_extra_units=2`. I due CSV della baseline sono comparati **riga per riga**, inclusi i motivi degli 83 rifiuti: se differiscono, lo script interrompe la valutazione.

Nel primo esperimento G24: **14/30 candidati strutturalmente localizzabili**, 6 ambigui e 10 non risolti. **Non si tratta di 14 nuovi veri positivi** e non si puÃ² dedurre alcun valore di F1 (exact, partial o strict): serve controllo semantico umano e un protocollo di comparazione comparabile al Gold. Non si modifica `EVENT_ARGUMENT` in questo esperimento.

## Istruzioni Windows PowerShell

Estrarre lo ZIP nella **root** di `cti-kg-thesis-starter`, mantenendo la struttura interna. Non serve creare cartelle nuove nella root e non bisogna sovrascrivere alcun file della Week 2.

Dalla root, con ambiente `.venv` attivo:

```powershell
python src/test_week5_g24_grounding_recovery.py
python src/week5_g24_grounding_recovery.py --check-only
python src/week5_g24_grounding_recovery.py --run
```

`--check-only` legge e verifica SHA degli input, gli hash dei 7 chunk e la versione del validatore: nessuna modifica agli output. `--run` riproduce la baseline e genera i risultati in `outputs/week5/g24-recovery-v1/`. Il pacchetto include giÃ  i risultati di collaudo, cosÃ¬ puoi ispezionarli subito.

**Dipendenze**: quelle giÃ  usate nel progetto, in particolare `pyyaml`. Nessuna chiamata Azure, nessuna connessione Neo4j.

## Come leggere gli output

- `outputs/week5/g24-recovery-v1/baseline_r1_replay/`: risultati del validatore originale, ricostruiti dai dati congelati.
- `outputs/week5/g24-recovery-v1/results/all_proposed_entity_relations_30.csv`: tutte le proposte relazionali, comprese quelle senza recupero.
- `outputs/week5/g24-recovery-v1/results/structural_candidates_for_human_review.csv`: 14 proposte con endpoint univoci ed evidence span verificabile.
- `outputs/week5/g24-recovery-v1/results/unresolved_or_ambiguous.csv`: i restanti 16 casi con motivo.
- `outputs/week5/g24-recovery-v1/results/human_review_template_14.csv`: la tabella **da compilare**. Questo file non viene sovrascritto da un successivo `--run`.
- `outputs/week5/g24-recovery-v1/results/experiment_summary.json` e `README_results.md`: audit del run.

## Protocollo di revisione delle 14 proposte

Compilare `reviewer_decision` con `YES`, `NO` o `UNCERTAIN`. Nella colonna `reviewer_reason` riportare il motivo. Il revisore deve controllare **(1)** menzione corretta del soggetto, **(2)** menzione corretta dell'oggetto, **(3)** direzione, **(4)** significato del predicato, **(5)** sostegno esplicito della frase di evidence, **(6)** eventuali negazioni, incertezze o attribuzioni a terzi.

Una relazione come `Wu Shizhong â€” self-identifies as â€” MSS` puÃ² essere lessicalmente presente, ma richiede comunque attenzione alla frase intera e al significato di `self-identifies`; non va approvata solo perchÃ© gli span coincidono. Anche le relazioni `composed of` hanno bisogno di verifica delle classi e del significato originale.

Per una valutazione della F1 *partial* va prima definita in modo stabile e indipendente dal Gold una corrispondenza semantica uno-a-uno, tenendo separati `ENTITY_RELATION` e `EVENT_ARGUMENT` quando non confrontabili. Le annotazioni umane devono restare la fonte indipendente di riferimento, non essere importate come predizioni automatiche.

## Vincoli di sicurezza dell'esperimento

- Vengono utilizzati solo il testo G24 e il raw JSONL Week 2 giÃ  registrati, con SHA-256.
- Le menzioni non contigue sono interpretate come **possibili occorrenze distinte**, non come uno span artificiale contenente linee lontane.
- Un endpoint candidato deve sovrapporsi a una `mention_unit_id` e a una `evidence_unit_id` originariamente citate, oltre alla evidenza dell'asserzione.
- Al massimo una linea adiacente puÃ² aiutare a recuperare una menzione spezzata da PDF; niente ricerca indiscriminata del nome nel documento.
- Match lessicale esatto, normalizzazione degli spazi e legature tipografiche PDF: niente fuzzy match o correzioni inventate.
- Devono essere univoci **entrambi** gli endpoint; se due occorrenze sono possibili, il caso Ã¨ ambiguo.
- Evidenza di relazione contigua e verificata sul testo immutabile, con al massimo **2** linee aggiunte in chiusura.
- Le 14 proposte restano **candidate**, non entrano nel grafo e non rappresentano miglioramenti della F1 prima della revisione.

## File inclusi

La struttura del progetto resta invariata:

```
src/week5_g24_grounding_recovery.py
src/test_week5_g24_grounding_recovery.py
configs/week5_g24_baseline_r1.yaml
docs/README_WEEK5_G24_RECOVERY.md
outputs/week5/g24-recovery-v1/inputs/
outputs/week5/g24-recovery-v1/baseline_r1_replay/
outputs/week5/g24-recovery-v1/results/
```

La configurazione Ã¨ YAML, non si introducono `data/`, nuove cartelle in root o modifiche ai risultati congelati. Il pacchetto non contiene nÃ© sostituisce `src/week2_revalidate_v5_2_grounding_r1_generic.py`: utilizza quello giÃ  presente nel tuo progetto.

## Hotfix Windows e test di configurazione (2026-11-14, revisione 1)

Questa revisione corregge **solo** due problemi dell'ambiente di esecuzione, senza modificare la politica di recupero, i risultati sperimentali o il validatore congelato:

1. Il test 13 e `--run` avviano il validatore originale in un sottoprocesso con `PYTHONIOENCODING=utf-8` e `PYTHONUTF8=1`, in modo che la stampa di caratteri Unicode (come le legature PDF `ï¬€`) non fallisca su Windows con console cp1252. Il sorgente `src/week2_revalidate_v5_2_grounding_r1_generic.py` resta intatto e verificato tramite hash.
2. Il test 16 controlla **esclusivamente** il file YAML appartenente al pacchetto Week5 (`configs/week5_g24_baseline_r1.yaml`). Non presume che ogni altro file preesistente in `configs/` debba essere YAML. Se la directory contiene altri file non-YAML, questa correzione non li elimina e non dichiara che siano conformi ai vincoli complessivi del progetto.

**Installazione della patch:** estrarre lo ZIP di correzione nella root sostituendo i due file Python di Week5 e questa guida. La patch non contiene Gold, CSV, output, input o file della Week 2 e **non sovrascrive** `human_review_template_14.csv` se hai giÃ  iniziato ad annotarlo. Non serve ripetere l'estrazione nÃ© aggiornare Neo4j.

**Collaudo:** eseguire i tre comandi della sezione *Istruzioni Windows PowerShell*. Tutti i test devono passare prima di considerare confermata la paritÃ  della baseline; i numeri 14/30 restano candidati strutturali, non metriche F1.
