# Week 4b â€” Registro delle proposte dopo revisione umana (week4b-reviewed-proposals-v1)

## Esito

- Predicati raw preservati: **33,046**.
- Checkpoint LLM giÃ  completi: **1.843/1.843**, non ripetuti.
- UnitÃ  proposte prima della revisione: **29,522**; compression ratio **1.11936861Ã—**.
- UnitÃ  proposte dopo aver applicato i blocchi firmati: **29,654**; compression ratio **1.11438592Ã—**.
- Baseline solo lessicale firmata: **33,043**; compression ratio **1.00009079Ã—**.
- Fusioni/riduzioni candidate annullate: **132**. Le decisioni non cancellano i checkpoint originari.

## Decisioni firmate

- **20 REJECT_AS_PROPOSED**, **6 HOLD_TYPED_REVIEW**, **9 CANDIDATE_FOR_MERGE**.
- **186** predicate ID distinti esaminati nei **35** sottogruppi.
- Per REJECT/HOLD ogni membro torna alla propria signed lexical baseline, non al predicato canonico proposto dall'LLM.
- CANDIDATE_FOR_MERGE rimane un candidato; non costituisce l'approvazione della fusione.
- Le suddivisioni suggerite nei registri sono note di revisione, non decisioni member-to-subgroup verificabili e applicate.

## Limitazioni e provenance

- Le **1,779** proposte rimanenti nell'inventario non sono state firmate in questi due cicli.
- **33** delle 35 righe firmate non riportano una motivazione e **35** non riportano ID delle asserzioni; i dati non vengono inventati o completati automaticamente.
- Le 24 scelte stratificate sono un campione con quote uguali tra strati, non una stima non distorta della precision globale.
- La provenance Week 3 era stata verificata separatamente (Gate 2 PASS): qui non Ã¨ eseguito un nuovo audit del database.
- Questo registro documenta **proposte di predicati canonici** e blocchi umani. Il rapporto semantico *approvato* rimane non disponibile.
- I campi `canonical_predicate_id`, `canonical_predicate_name` e `human_merge_approved` originali NON sono promossi.

## File

- `raw_to_canonical_REVIEWED_PROPOSAL_v1.csv`: una riga per predicato raw; colonne originali mantenute, piÃ¹ vista di proposta rivista.
- `reviewed_proposal_register_v1.csv`: le 35 decisioni con ambito, autore, data ed effetto del consolidamento.
- `review_consolidation_metrics_v1.json`: statistiche e caveat leggibili da macchina.
- `inputs/*`: copie congelate di decisioni, inventario 1814 proposte e metriche LLM.

## Formula

`compression_ratio_proposto_rivisto = 33046 / 29654 = 1.11438592x`.

Questo valore non Ã¨ una F1 semantica e non Ã¨ una compressione approvata sul KG.
