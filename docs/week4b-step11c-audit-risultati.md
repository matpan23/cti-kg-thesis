# Week 4b â€” STEP 11C: audit semantico su 2 CSV

**Data:** 8 novembre 2026
**Stato:** controllo preliminare concluso; nessun cluster promosso a canonico.
**Fonte:** `review_priority_first.csv` e `review_members.csv` forniti dal tesista. Nessun report originale, frase contestuale o argomento STIX disponibile in questi due CSV.

## Esito

- 49 gruppi candidati (25 Entity Relations, 24 Event Arguments); 538 membri assegnati (231 + 307).
- 15 gruppi prioritari contengono 261 membri (85 Entity Relations, 176 Event Arguments).
- Nel pilot completo di 800 elementi per universo, i non assegnati erano 569 + 493 = 1.062. Non sono stati eliminati.
- Tutti i **49 gruppi**, considerati come unitÃ  di equivalenza unica, contengono almeno un esempio lessicalmente/semanticamente incompatibile con il rappresentante o che richiede ruoli diversi. Esito: **SPLIT_REQUIRED_BEFORE_CANONICALIZATION**, non una valutazione di precision/recall.
- Nessuno dei 538 record Ã¨ stato verificato sul testo sorgente: un gruppo puÃ² contenere **sottogruppi validi**, ma non Ã¨ corretto fondere automaticamente tutti i suoi membri.

## Controesempi con identificativi

| Universo / gruppo | ID e testo | ID e testo | PerchÃ© non equivalenti |
|---|---|---|---|
| Entity P000001 | ERQ-00008 `owned by` | ERQ-04493 `chief executive officer at` | ProprietÃ  vs ruolo aziendale |
| Entity P000004 | ERQ-00117 `renamed to` | ERQ-00413 `renamed from` | Direzione inversa |
| Entity P000011 | ERQ-08555 `looks very similar with` | ERQ-02102 `differs from` | SimilaritÃ  vs differenza |
| Entity P000016 | ERQ-02705 `notifies of` | ERQ-05538 `does not notify` | Negazione esplicita |
| Entity P000017 | ERQ-03925 `associated exclusively with` | ERQ-11246 `unrelated to` | PolaritÃ  opposta |
| Event P000001 | EAQ-14379 `object replaced` | EAQ-00637 `time period` | Ruolo oggetto vs tempo |
| Event P000004 | EAQ-03985 `malware used in operation` | EAQ-13147 `malware behavior` | Uso vs categoria comportamentale |
| Event P000015 | EAQ-00611 `network accessed` | EAQ-00863 `application layer protocol` | EntitÃ  rete vs protocollo |

L'elenco completo di **24 coppie illustrative** si trova in `counterexample_pairs_24.csv`.

## Limiti di interpretazione

1. `embedding_text` Ã¨ una breve etichetta: manca il contesto (soggetto, oggetto, frasi di origine e direzione).
2. Le probabilitÃ  di HDBSCAN rappresentano appartenenza a un cluster di densitÃ , **non** confidenza di equivalenza semantica.
3. La similaritÃ  coseno o la riduzione PCA non certificano che due relazioni siano intercambiabili.
4. I gruppi di `event_arguments` sono spesso ruoli nominali, **non predicati soggettoâ€“verboâ€“oggetto**. Occorre una valutazione diversa dalla canonicalizzazione delle relazioni Entity.
5. I 1.062 non assegnati non vanno interpretati come errori nÃ© cancellati; servono eventuali controlli a campione.
6. Questo audit non produce etichette Gold Standard nÃ© decisioni di merge applicabili al Knowledge Graph.

## Decisione sperimentale proposta

**Non eseguire `--full` con i parametri attuali e non canonizzare i 49 gruppi in blocco.**

Prossimo passo consigliato (STEP 11D, solo dopo revisione dell'impostazione metodologica): separare `ENTITY_RELATION` da `EVENT_ARGUMENT`; proporre candidati con cosine similarity sui vettori originali 3072D e/o mutual nearest neighbors, senza considerarli automaticamente equivalenti; per ogni coppia usare le menzioni e i ruoli contestuali originali e valutare direzione, negazione, modalitÃ  e specificitÃ ; scegliere le soglie su un sottoinsieme annotato indipendente, non sul Gold Standard usato anche per configurare il metodo. Eseguire un nuovo pilot e confrontarlo a quello corrente prima del full.

## File consegnati

- `group_assessment_49.csv`: giudizio preliminare e ipotesi di suddivisione per ogni gruppo.
- `priority_assessment_15.csv`: stessi giudizi, limitati ai gruppi a maggior prioritÃ .
- `counterexample_pairs_24.csv`: controesempi identificati dai `embedding_request_id` originali.
- `members_review_template_538.csv`: copia delle 538 righe con colonne aggiuntive; i campi di giudizio umano rimangono vuoti.
- `audit_manifest.json`: SHA-256 degli input e conteggi.

**Nota per il capitolo metodologico:** specificare che il pilot di clustering ha mostrato *topic grouping* anzichÃ© *semantic equivalence* e ha quindi motivato una revisione della pipeline prima della fase di canonicalizzazione. Non riportare metriche di precision senza annotazioni indipendenti.
