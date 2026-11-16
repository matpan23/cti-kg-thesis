# Week4b STEP9 - LLM naming + definition (full candidates)

**Solo proposte LLM su etichette, non Gold, non canoniche, senza provenance certificata.**

- Gruppi con risposta valida: **16/1843**.
- Membri con giudizio LLM: **219/9622 assegnati**.
- Flags gruppi: COHESIVE=0, SPLIT_REQUIRED=16, UNCERTAIN=0
- Giudizi membri: DIFFERENT=150, EQUIVALENT=58, INVERSE=2, UNCERTAIN=9
- Nomi LLM non-cohesive scartati deterministicamente: **10**.
- Casi non-self-match da ispezionare: **203**.
- Token registrati (se forniti dall API): completion_tokens=14757, prompt_tokens=17269, total_tokens=32026

## Interpretazione e vincoli
- Nessun nome e automaticamente approvato: neppure un cluster COHESIVE.
- Solo i membri assegnati a cluster sono candidati; 23.422 restano noise/non assegnati.
- I 1.843 gruppi non sono ancora predicati canonici.
- Non calcolare compression ratio finale e non fare mapping raw->canonical ora.
- Il giudice vede le label e non i report. Nessun gold e nessuna modifica a Layer1/Neo4j.

## Successivo
- Ispezionare questo pilot prima di usare --batch. Non promuovere nomi arbitrariamente.
