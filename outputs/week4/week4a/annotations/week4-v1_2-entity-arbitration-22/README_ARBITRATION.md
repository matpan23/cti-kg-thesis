# Week 4 v1.2 â€” Entity Arbitration

Questa cartella contiene **solo i 22 disagreement finali dopo E2**.

## Regola fondamentale

L'arbitro non deve ricalcolare o modificare Cohen's kappa. La kappa finale Ã¨ giÃ  stata
calcolata sulle annotazioni indipendenti A e B prima dell'arbitraggio.

L'arbitraggio serve esclusivamente a stabilire quale label entra nel gold finale.

## Procedura per ogni riga

1. Leggi `surface` e soprattutto `context`.
2. Guarda `decision_A` e `decision_B`, ma non scegliere in base a maggioranza: sono 1 contro 1.
3. Applica di nuovo le linee guida v1.2, nello stesso ordine:
   - scaffolding -> ABSENT
   - frammento di referent piÃ¹ completo -> ABSENT
   - referent concreto/nominato o identificatore formale -> PRESENT
   - concetto/classe generica -> ABSENT
   - target/vittima/policy delimitata nella claim -> PRESENT
4. Compila `arbitrator_decision` con `PRESENT` o `ABSENT`.
5. Compila sempre `arbitrator_rationale` con una motivazione breve e legata a una regola.
6. Non modificare nessun altro campo.
7. Non aggiungere nuove mention durante l'arbitraggio.

## Cosa NON fare

- non chiedere ad A o B di cambiare la loro decisione;
- non usare il valore di kappa per decidere;
- non cercare di "far combaciare" i due annotatori;
- non usare ATT&CK, STIX, Malpedia o ricerche web;
- non correggere i casi su cui A e B erano giÃ  d'accordo;
- non introdurre nuove candidate.

## Esempio di rationale

`ABSENT â€” Q2: la candidate Ã¨ solo un frammento di un identificatore piÃ¹ completo.`

oppure:

`PRESENT â€” Q5: settore target esplicitamente delimitato nella threat claim.`

## Fine

Quando tutte le 22 righe sono state arbitrate, imposta nel JSON:

`"complete": true`

Poi il file puÃ² essere usato per produrre il gold entity inventory definitivo.
