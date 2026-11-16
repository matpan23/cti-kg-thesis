# Protocollo Week 4b â€” STEP 11F.2

Obiettivo: ampliare il giudizio LLM sui 15 gruppi prioritari del pilot e gestire il rischio di over-merge.

## Passaggio dal pilot v1 al v2

- 45 predicati valutati; 3 gruppi da suddividere in entrambe le versioni.
- 10 decisioni modificate dopo l'aggiornamento del prompt.
- Rimangono due equivalenze non identiche discutibili.
- Gli 8 `UNCERTAIN -> DIFFERENT` sono valutazioni del modello, non nuove etichette gold.

## Regola di sicurezza

Nessun giudizio LLM viene promosso automaticamente a predicato canonico. In particolare:

1. Stringhe identiche (`SELF_MATCH`) non valgono come prova del clustering.
2. Equivalenze non identiche e `INVERSE` necessitano controllo contestuale, quando disponibile.
3. Il modello non ha accesso a subject/object, argument roles, report e evidence span certificati.
4. Il corpus integrale e le feature del clustering non vengono alterati.

## Obiettivo del gate

Dopo 15 gruppi prioritari si analizzano mix semantici, false equivalences e rappresentativita
dei giudizi prima di decidere una revisione del clustering o un'estensione agli altri 34 gruppi.

Questo non sostituisce la revisione umana del gold della Week 4a.
