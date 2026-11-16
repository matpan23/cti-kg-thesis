# Week 4b â€” STEP 9: Audit qualitativo dei nuclei semantici (pilot)

**Data:** 12 novembre 2026
**Ambito:** 4 gruppi candidati analizzati con LLM; **non** un nuovo step della pipeline.

## IntegritÃ  e copertura

- Gruppi analizzati: **4/1.843**.
- Membri coperti dal pilot: **55/9.622** giÃ  assegnati al clustering.
- Sottogruppi proposti dall'LLM: **7**.
- Membri con proposta di nucleo: **20**.
- Membri `UNRESOLVED` nei file originali: **35**.
- ID duplicati nei 55 record: **0**.
- Sottogruppi giudicati **plausibili ma non validati** da audit su sole etichette: **4** (11 membri).
- Sottogruppi **da respingere nella forma proposta**: **3** (9 membri).

**Nota**: se si respingono integralmente i tre nuclei problematici, i membri senza proposta utilizzabile passano da 35 a **44**; Ã¨ soltanto uno scenario prudenziale di QA, non un mapping.

## Problemi semantici rilevati

1. `entity_relations/P000001/SG004` â€” `are situated in` non equivale a `are located on`. Separare le etichette; l'eventuale `located on` con `are located on` Ã¨ una *nuova ipotesi*, non una fusione approvata.
2. `entity_relations/P000004/SG001` â€” `contains` non equivale a `can contain`: la modalitÃ  cambia l'affermazione.
3. `event_arguments/P000021/SG001` â€” `campaigns increased` e `launched campaigns` non equivalgono a `campaign`. Si puÃ² verificare separatamente il nucleo semplice `campaign`, `Campaign`, `campaigns`.

I nuclei `located in`, `located at`, `located within`, `actor` restano plausibili **solo dal testo delle etichette**. Nessuno Ã¨ validato contro i report sorgente.

## Implicazioni operative per lo STEP 9

- **Non avviare per ora `--batch` su tutta la coda**: la validazione degli ID controlla la partizione ma non sinonimia, direzione, modalitÃ , ruolo o fase dell'evento.
- Integrare nel protocollo del giudice esempi negativi specifici: `contains` vs `can contain`; `located in` vs `located on`; `campaign` vs `launched campaigns`.
- Aggiungere un secondo stato di QA, indipendente dalla validitÃ  della partizione: `SEMANTIC_REVIEW_REQUIRED`, anche per un nucleo con partizione tecnicamente valida.
- Preservare checkpoint e risposte originali; produrre eventuali revisioni in artefatti separati e versionati, senza sostituire il giudizio originale.
- La Phase 9 richiede naming e definition dei gruppi per procedere alla Phase 10; il pilot **non costituisce** una canonicalizzazione completa.

## Limiti metodologici

La QA Ã¨ un'analisi qualitativa assistita su etichette isolate; **non Ã¨ una annotazione indipendente, non Ã¨ Gold Standard**, non prova la correttezza degli archi e non autorizza merge. Il layer 1 e la provenance certificata restano fuori dall'ambito di questo pilot.

## SHA-256 degli input caricati

- `semantic_subgroup_proposals.csv`: `9de2a7e4686bdaba4964cbf0389774c49bba758b63489d3e57d29bfb064c48fb`
- `member_subgroup_proposals.csv`: `a342b93ef95343c949596270d3bd6e3bf55ed4588753f9b3892ae22db129b0de`
- `step09_subgroups_results.md`: `4969a434a4867bf94fae620b336a66a9834a43bcdacd99797a7453cae209f357`
