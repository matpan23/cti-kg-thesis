# Annotazione E1 dei 22 report rimanenti â€” Week4 v1.2

Questo helper serve solo a ridurre errori meccanici. Le decisioni restano umane.

## Carico

5306 candidati PER annotatore.
I 22 report restano tutti nel Gold: i batch non sono campionamento.

Batch bilanciati:
- B1: G22, G03, G01, G13 â€” 1058
- B2: G16, G18, G08, G02 â€” 1071
- B3: G14, G04, G17, G07 â€” 1067
- B4: G20, G10, G19, G25, G06 â€” 1075
- B5: G12, G21, G05, G15, G23 â€” 1035

A e B devono usare gli stessi report/candidate universe ma lavorare in workspace separati.

## Setup Annotatore A

Estrarre:
`Week4_Gold25_Remaining22_v1_2_Entity_E1_Annotator_A.zip`

ad esempio in:
`annotation_remaining22_A/input`

Poi dalla root repo:

```powershell
python src/annotatore_tool_remaining22.py `
  --input-dir .\annotation_remaining22_A\input `
  --workspace .\annotation_remaining22_A `
  status
```

## Preparare un report

Esempio G22:

```powershell
python src/annotatore_tool_remaining22.py `
  --input-dir .\annotation_remaining22_A\input `
  --workspace .\annotation_remaining22_A `
  prepara G22
```

Produce:
`annotation_remaining22_A/lavoro/G22_contesti.txt`

L'annotatore deve comunque leggere anche `input/G22.txt`.

## File decisioni

Creare:
`annotation_remaining22_A/lavoro/G22_decisioni.jsonl`

Una riga per candidato:

```json
{"id":"G22-MC0001","decision":"PRESENT","rule":"Q3","doubt":false,"note":"","why":"specific named/formal referent"}
```

oppure:

```json
{"id":"G22-MC0002","decision":"ABSENT","rule":"Q4","doubt":false,"note":"","why":"generic technical concept"}
```

Le sole decisioni ammesse sono PRESENT / ABSENT.

## Mention mancanti

Se, leggendo l'intero report, l'annotatore trova una mention valida non presente nei candidati base,
creare opzionalmente:
`annotation_remaining22_A/lavoro/G22_proposte.jsonl`

Esempio:

```json
{"pid":"P1","surface":"ExampleName","prima":"context immediately before ","why":"specific CTI referent missed by base proposals"}
```

`prima + surface` deve identificare UNA sola occorrenza esatta nel testo.
Lo script calcola gli offset e blocca proposte ambigue o duplicate.

## Costruire il JSON finale del report

```powershell
python src/annotatore_tool_remaining22.py `
  --input-dir .\annotation_remaining22_A\input `
  --workspace .\annotation_remaining22_A `
  costruisci G22
```

Produce:
- `output/G22_annotation.json`
- `log/G22_rationale.csv`

## Regole fondamentali

Usare esclusivamente `WEEK4_SCHEMAFREE_ANNOTATION_GUIDELINES_V1_2.md`.

Ordine decisionale:
1. scaffolding -> ABSENT
2. fragment of fuller referent -> ABSENT
3. concrete named/formal referent -> PRESENT
4. generic concept/class -> ABSENT
5. explicit bounded target/policy exception -> PRESENT

Non usare fonti esterne.
Non confrontarsi con l'altro annotatore.
Non vedere le sue decisioni.
Non annotare relazioni in E1.
Non aggiungere tipi semantici.

Se incerti: scegliere comunque PRESENT/ABSENT e aggiungere una nota.

## Annotatore B

Procedura identica, ma estrarre il pacchetto B in:
`annotation_remaining22_B/input`

e usare:
`--workspace .\annotation_remaining22_B`

I workspace A e B non devono essere condivisi finchÃ© entrambi non hanno finito E1.

## Dopo ciascun batch

Eseguire `status`.
Non calcolare A-vs-B durante la campagna: evitare contaminazione.
Il confronto viene fatto solo dopo che E1 di entrambi Ã¨ completamente congelato.

## STOP

Quando A e B hanno tutti e 22 gli output validi, non costruire E2 manualmente.
Consegnare/conservare separatamente le due cartelle `output`.
Il coordinatore costruirÃ  il supplemento E2 anonimizzato comune.
