# Week 4b â€” Freeze del registro delle proposte revisionate

**Versione:** `week4b-reviewed-freeze-v1`
**Stato:** `FROZEN_REVIEWED_PROPOSALS_NOT_SEMANTIC_APPROVED`
**Timestamp UTC:** `2026-11-13T20:03:31+00:00`

## Oggetto del freeze

Questo freeze conserva **le proposte LLM e il mapping revisionato**, non dichiara completata
una validazione semantica globale e non pubblica predicati canonici approvati.

| Indicatore | Valore |
|---|---:|
| Predicati raw | 33.046 |
| Cluster LLM completati | 1.843/1.843 |
| Proposte di fusione nell'inventario | 1.814 |
| UnitÃ  LLM proposte prima della revisione | 29.522 |
| UnitÃ  LLM proposte dopo la revisione | **29.654** |
| Compression ratio delle proposte revisionate | **1,11438592Ã—** |
| Decisioni firmate | 35 (20 reject, 6 hold, 9 candidate) |
| Riduzioni LLM escluse dai blocchi firmati | 132 |
| UnitÃ  baseline lessicale firmata | 33.043 |
| Fusioni semantiche approvate | **0** |
| Compression ratio semantico approvato | **Non disponibile** |
| F1 equivalenza canonica | **Non disponibile** |

## TracciabilitÃ

La cartella `reviewed/` contiene i risultati originali, le decisioni firmate, i
report e il manifest dell'esperimento; `source/` contiene il mapping LLM precedente
alla revisione. `freeze_receipt.json` registra SHA-256 di ciascun file conservato;
`freeze_manifest_sha256.csv` registra anche hash e dimensioni delle copie interne.
Il programma `src/week4b_freeze_reviewed_proposals.py --verify` controlla
questi hash e verifica che le copie congelate corrispondano alle sorgenti originali,
quando ancora presenti nel progetto.

## Limiti dichiarati

- Le 35 revisioni coprono solo parte delle 1.814 proposte. Non rappresentano una
  validazione esaustiva nÃ© una stima statistica della precisione globale.
- `CANDIDATE_FOR_MERGE` non autorizza fusioni; `REJECT_AS_PROPOSED` e
  `HOLD_TYPED_REVIEW` impediscono l'adozione automatica della fusione globale.
- Gli eventuali sottogruppi indicati negli appunti umani sono raccomandazioni non
  applicate automaticamente al mapping.
- Alcune firme non hanno motivazioni o assertion ID completi: non sono stati
  aggiunti dati mancanti.
- Il Gold Week 4a e il Gate 2 Week 3 restano congelamenti separati; questa
  ricevuta non ne sostituisce gli audit.
- Il Knowledge Graph originale non Ã¨ stato scritto o modificato.

**Uso nella tesi:** chiamare il dato **compression ratio delle proposte
canoniche revisionate**; non chiamarlo compression ratio semantico validato.
