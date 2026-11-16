# Week 4b â€” STEP 11B: pilot, controllo e shortlist di revisione

**Stato:** controlli tecnici superati. I gruppi restano CANDIDATI, non sono canonicalizzati.

## Risultati osservati

| Universo | Righe | Gruppi candidati | Assegnati | Non assegnati | % non assegnati |
|---|---:|---:|---:|---:|---:|
| entity_relations | 800 | 25 | 231 | 569 | 71.12% |
| event_arguments | 800 | 24 | 307 | 493 | 61.62% |

## Shortlist: gruppi piu numerosi (non valutati semanticamente)

Selezione deterministica dei primi 10 gruppi per universo, ordinati per dimensione decrescente.
Una similarita numerica elevata NON dimostra equivalenza semantica.

| Universo | Gruppo | Tipo | N. elementi | Coseno minimo con centroide | Testo rappresentativo | Outlier esemplificativi |
|---|---|---|---:|---:|---|---|
| entity_relations | P000007 | ENTITY_RELATION | 20 | 0.567086 | runs via executable | hosts DLL executable \|\| loads and executes software component \|\| run |
| entity_relations | P000002 | ENTITY_RELATION | 17 | 0.587892 | used by | includes technique \|\| is primary tool \|\| ç”¨é€” |
| entity_relations | P000005 | ENTITY_RELATION | 17 | 0.637281 | hosts command and control server at IP | start of IP range for \|\| edited by attacker to include C2 IP addresses \|\| ISP of IP address 190.2.136.90 |
| entity_relations | P000017 | ENTITY_RELATION | 16 | 0.542905 | associated exclusively with | is a combination of \|\| is considered to be among \|\| is a sub-group of |
| entity_relations | P000010 | ENTITY_RELATION | 15 | 0.58361 | used in targeted attacks against | designed to make victims download and install \|\| participated in intrusion into \|\| suspects campaign targets |
| entity_relations | P000013 | ENTITY_RELATION | 12 | 0.623709 | accesses via port | uses authentication protocol \|\| communicates on \|\| has external port |
| entity_relations | P000016 | ENTITY_RELATION | 11 | 0.610712 | notifies of | collects financial information of \|\| notification indicates login from \|\| obtains information for |
| entity_relations | P000004 | ENTITY_RELATION | 9 | 0.604203 | renamed to | labeled by \|\| abbreviated as \|\| maintains original name in |
| entity_relations | P000006 | ENTITY_RELATION | 9 | 0.590081 | placed at | lapped \|\| restored \|\| relocated |
| entity_relations | P000014 | ENTITY_RELATION | 9 | 0.659944 | used filename | associated PDB filename is \|\| is file of \|\| filename translates to |
| event_arguments | P000004 | EVENT_ARGUMENT | 47 | 0.554511 | malware used in operation | example banking Trojan \|\| spyware product revealed \|\| monitored surveillanceware family |
| event_arguments | P000010 | EVENT_ARGUMENT | 28 | 0.553037 | file used | temporary directory \|\| pivoted on image file \|\| file extensions |
| event_arguments | P000015 | EVENT_ARGUMENT | 22 | 0.519935 | network accessed | communication medium \|\| application layer protocol \|\| communication device |
| event_arguments | P000008 | EVENT_ARGUMENT | 17 | 0.550918 | installed software | package to uninstall \|\| download initiator \|\| cryptominer software |
| event_arguments | P000011 | EVENT_ARGUMENT | 17 | 0.564156 | execution argument | command shell \|\| function invoked \|\| third execution method |
| event_arguments | P000009 | EVENT_ARGUMENT | 16 | 0.613831 | detected event | control code sent \|\| detection rules provided \|\| activity demonstrated |
| event_arguments | P000001 | EVENT_ARGUMENT | 15 | 0.368872 | object replaced | comparison industry sector \|\| arrangement \|\| phase |
| event_arguments | P000012 | EVENT_ARGUMENT | 15 | 0.606086 | payload served | decoded script \|\| script decoded \|\| decoded content |
| event_arguments | P000017 | EVENT_ARGUMENT | 14 | 0.677421 | placement target | ê³µê²© ëŒ€ìƒ \|\| é‡å®šå‘ç›®æ ‡ \|\| target account type |
| event_arguments | P000005 | EVENT_ARGUMENT | 13 | 0.600186 | encrypted file | public key \|\| algorithm used for decryption \|\| temporary encrypted file path |

## Checklist per la revisione umana

- Verificare se rappresentante e outlier esprimono davvero lo stesso predicato nel contesto.
- Distinguere direzione e ruoli argomentali (es. usa vs e usato da).
- Non confondere vicinanza tematica con sinonimia; controllare negazioni e relazioni opposte.
- I record non assegnati rimangono nel corpus: NON eliminarli.
- Non generare ancora nomi canonici, non fondere i nodi del Knowledge Graph.
- Sottoporre anche gruppi piccoli e punti non assegnati a valutazione a campione prima del full.

## Tracciabilita

Questo report e derivato dai file `candidate_assignments.csv`, `candidate_review_queue.csv` e
`statistics.json` del pilot. La pipeline non modifica gli output originali.
Le metriche sono descrittive, non precision/recall o Gold Standard.
