# Knowledge Graph CTI text-first, LLM-native
## Analisi tecnica e piano di esecuzione in 13 settimane

**Versione 2 — 15 novembre 2026.** Aggiornata dopo il pilot di annotazione (Week 4a) e la prima canonicalizzazione dei predicati (Week 4b). **Se hai già letto la versione 1, parti dalla sezione "Cosa cambia in questa versione" qui sotto e poi dalla sezione 0.13 "Dove siamo e cosa fare adesso".**

**Destinatario:** il tesista.
**Impostazione:** costruzione di un Knowledge Graph a partire dal testo grezzo di report CTI pubblici, **senza ontologia imposta a priori**. Tipi di entità e relazioni emergono dal corpus. STIX 2.1 e MITRE ATT&CK non sono lo schema: compaiono solo come vista di export opzionale e come metro di valutazione esterno.
**Obiettivo:** un prototipo funzionante **e** una valutazione difendibile in sede di discussione.
**Risorse:** centinaia di report testuali da fonti multiple; qualunque modello cloud disponibile su Azure; PC locale.
**Durata:** 3 mesi.

---

## Cosa cambia in questa versione

| # | Cosa cambia | Dove | Perché |
|---|---|---|---|
| 1 | Il gold set è annotato da **due annotatori LLM di famiglie diverse**, con **arbitraggio umano** e calibrazione obbligatoria | §0.7, §5.2, §6, Settimana 4a | Non erano disponibili due annotatori umani. Il protocollo rende la scelta difendibile, se i limiti sono dichiarati |
| 2 | La settimana 4b è **riscritta da zero** (versione 2, "4b v2") con passi precisi | Settimana 4b, Appendice A | La v1 ha prodotto un compression ratio di 1,11×: i predicati restano quasi tutti separati |
| 3 | **Tentativo, incertezza, negazione e direzione** diventano **attributi dell'arco**, non predicati diversi | §3 Layer 2, Settimana 4b | È il modo di unire `connect to` e `attempted to connect to` senza perdere informazione |
| 4 | Il compression ratio si riporta in **due forme**: sulle stringhe distinte e **pesato sulle asserzioni** | §6, Settimana 4b | Con una coda lunga di predicati unici, il rapporto sulle stringhe distinte da solo non dice nulla |
| 5 | Gli **argomenti di evento** (20.356 frasi come "command output", "targeted directories") sono separati dai predicati e rimandati alla **settimana 9** | Settimane 4b e 9 | Non sono predicati: gonfiavano il conteggio |
| 6 | La settimana 5 spiega **esattamente come confrontare** le triple estratte con il gold set | Settimana 5 | Il gold set è senza tipi: il criterio *strict* della v1 non era calcolabile così com'era scritto |
| 7 | **Regola di semplicità**: niente firme, stati di approvazione, ricevute di freeze. Bastano CSV versionati, un JSON di metriche, config e seed in Git | §0.10, §3 | La 4b v1 ha speso tempo nel meccanismo di approvazione invece che nel passaggio di base |
| 8 | Nuova sezione **0.13** con lo stato del progetto e l'ordine dei lavori da qui alla fine | §0.13 | Per sapere sempre cosa viene prima |

---

# PARTE 0 — LEGGI QUESTA PRIMA DI TUTTO

*Questa parte è scritta per chi non ha mai lavorato con threat intelligence né con knowledge graph. Non serve alcuna conoscenza preliminare di cybersecurity. Se qualcosa nelle parti successive non è chiaro, quasi certamente la spiegazione è qui.*

## 0.1 Il problema in tre minuti

Le aziende di sicurezza informatica (Microsoft, Kaspersky, Mandiant, ESET, CrowdStrike e decine di altre) pubblicano continuamente dei documenti chiamati **threat report**: articoli tecnici in cui raccontano un attacco informatico che hanno osservato. Un report tipico dice, in prosa, cose come:

> *"A partire da marzo 2024 abbiamo osservato il gruppo APT28 condurre una campagna di spear-phishing contro organizzazioni governative europee. Il gruppo ha utilizzato il malware HeadLace, distribuito tramite allegati Word malevoli, e ha sfruttato la vulnerabilità CVE-2023-38831 per l'esecuzione di codice. L'infrastruttura di comando e controllo includeva il dominio evil-c2[.]com."*

Ce ne sono migliaia, pubblicati da fonti diverse, ognuno scritto in modo diverso. **Tu ne hai qualche centinaio, già convertiti in file di testo.**

Il problema è questo: **questi documenti sono testo libero.** Un essere umano che li legge tutti costruisce mentalmente una mappa di chi attacca chi, con quali strumenti, sfruttando quali vulnerabilità. Ma un computer no: per lui sono solo stringhe di caratteri. E nessun analista umano riesce a leggerne migliaia e a ricordare i collegamenti.

**L'obiettivo della tesi è costruire automaticamente quella mappa.** In gergo tecnico, un **Knowledge Graph**.

## 0.2 Cos'è un Knowledge Graph

Un knowledge graph è semplicemente un grafo — nodi collegati da archi — in cui:

- i **nodi** sono cose del mondo reale (un gruppo di attaccanti, un malware, una vulnerabilità, un dominio, un'organizzazione vittima);
- gli **archi** sono relazioni fra queste cose (*usa*, *sfrutta*, *colpisce*, *comunica con*).

Dal paragrafo dell'esempio sopra un knowledge graph estrarrebbe qualcosa come:

```
(APT28) --[conduce]--> (campagna di spear-phishing)
(APT28) --[usa]--> (HeadLace)
(HeadLace) --[distribuito tramite]--> (allegati Word malevoli)
(APT28) --[sfrutta]--> (CVE-2023-38831)
(APT28) --[colpisce]--> (organizzazioni governative europee)
(HeadLace) --[comunica con]--> (evil-c2[.]com)
```

Ogni riga è una **tripla**: *soggetto — predicato — oggetto*. È l'unità elementare con cui lavorerai per tutta la tesi.

Una volta che hai il grafo puoi fare domande che sul testo grezzo sarebbero impossibili: *quali gruppi usano lo stesso malware?* *quali vulnerabilità sono sfruttate da più attori?* *dato questo nuovo report, quali dei report che ho già visto sono collegati?*

## 0.3 Il vero problema: lo stesso gruppo ha dieci nomi

Ecco dove sta la difficoltà, e il cuore della tua tesi.

Ogni azienda di sicurezza dà **nomi propri diversi allo stesso gruppo di attaccanti**. Non esiste un registro anagrafico degli hacker: ogni vendor osserva delle attività, le raggruppa, e le battezza come vuole. Il risultato è che lo stesso gruppo si chiama:

| Chi lo dice | Come lo chiama |
|---|---|
| Mandiant / MITRE | APT28 |
| CrowdStrike | Fancy Bear |
| ESET | Sednit |
| Kaspersky | Sofacy |
| Microsoft (vecchio nome) | STRONTIUM |
| Microsoft (nome attuale) | Forest Blizzard |
| Trend Micro | Pawn Storm |

…e almeno altri otto. Lo stesso vale per i malware (`Poison Ivy`, `PoisonIvy`, `Poison Ivy RAT`, `poisonivy.exe`) e per le campagne.

**Conseguenza pratica:** se costruisci il grafo unendo le entità che hanno lo stesso nome scritto identico — che è quello che fanno quasi tutti gli strumenti esistenti — ottieni **quindici nodi separati dove ce n'è uno solo**. Il grafo è formalmente corretto ma inutile: non collega niente, e collegare report diversi era esattamente l'obiettivo.

Risolvere questo problema si chiama **entity resolution** (risoluzione delle entità): capire che due menzioni testuali diverse si riferiscono alla stessa cosa del mondo reale. Quando le due menzioni stanno in documenti diversi, si parla di **entity resolution cross-documento**.

**Questo è il contributo scientifico della tua tesi.** Tutto il resto è infrastruttura per arrivarci e per misurare se ha funzionato.

## 0.4 Cosa significa "senza schema" (schema-free)

C'è un bivio metodologico che devi capire bene, perché condiziona ogni scelta successiva.

**Approccio con schema (schema-first).** Decidi *prima* quali tipi di cose esistono: `MalwareFamily`, `ThreatActor`, `Vulnerability`, `Domain`… e quali relazioni sono ammesse: `uses`, `exploits`, `targets`. Poi chiedi al sistema di riempire quelle caselle. Esistono standard già fatti per questo (STIX 2.1, MITRE ATT&CK). È l'approccio più comune.

**Approccio senza schema (schema-free).** Non decidi niente in anticipo. Dai il testo al sistema e gli chiedi di estrarre *qualunque* entità e *qualunque* relazione trovi, usando le parole che gli sembrano giuste. I tipi **emergono dal corpus** invece di essere imposti.

**Noi facciamo il secondo.** Le ragioni:

1. **Scoperta.** Uno schema fisso vede solo ciò che è già previsto. Se nei report c'è un concetto ricorrente che nessuno standard ha codificato, lo schema fisso lo butta via silenziosamente.
2. **Evidenza sperimentale.** Il lavoro *Anchor* (arXiv:2606.01208) mostra che infilare ontologie grandi nel prompt **peggiora** i risultati: con l'ontologia UCO (419 classi) l'approccio schema-agnostic guadagna il 62,5% rispetto al baseline. È il fenomeno "lost in the middle": i modelli linguistici perdono informazione al centro di prompt lunghi.
3. **Interesse scientifico.** "Riempire caselle predefinite con un LLM" è ingegneria. "Far emergere una struttura coerente dal testo e dimostrare che è coerente" è ricerca.

**Il prezzo da pagare — e va capito subito.** Senza schema, il sistema produrrà predicati ridondanti: `uses`, `leverages`, `deploys`, `employs`, `utilizes` per dire la stessa cosa. E tipi ridondanti: `malware`, `malicious software`, `malware family`. Il grafo grezzo sarà disordinato.

Per questo la pipeline ha una fase di **canonicalizzazione**: prima si estrae liberamente, poi si raggruppano le forme equivalenti. È il pattern **Extract → Define → Canonicalize (EDC)** che vedrai citato ovunque nel documento. Estrarre prima e normalizzare dopo, invece di vincolare in partenza.

**Nota importante che eviterà confusione più avanti:** STIX e MITRE ATT&CK compaiono comunque nel documento. Ma **mai come schema**. Compaiono solo (a) come possibile formato di export finale, per dimostrare che il grafo è interoperabile, e (b) come *metro esterno* per misurare quanto lo schema emerso somiglia a uno costruito da esperti umani. Sono il righello, non lo stampo.

## 0.5 L'idea architetturale centrale: non distruggere mai il dato

Questa è la decisione di design più importante di tutto il progetto e vale la pena capirla prima di scrivere codice.

Il sistema è organizzato in **quattro layer sovrapposti**. Il primo è **immutabile**.

**Layer 1 — Cosa dice il testo.** Per ogni frase da cui hai estratto qualcosa, salvi: il testo esatto, la posizione precisa nel documento (offset di carattere), quale report, quale modello e quale versione di prompt l'ha estratta. Questo layer **non si modifica mai**. Non si fondono nodi, non si cancella nulla.

**Layer 2 — Che tipi esistono.** Qui raggruppi i predicati e i tipi equivalenti e costruisci lo schema emerso.

**Layer 3 — Cosa esiste nel mondo reale.** Qui crei le entità canoniche: un solo nodo "APT28" con tutti i suoi alias, collegato a tutte le menzioni originali da cui è stato costruito.

**Layer 4 — Cosa puoi scoprirci.** Community detection, correlazioni fra campagne, retrieval.

**Perché l'immutabilità del layer 1 è così importante.** Immagina di fondere direttamente i nodi: "Fancy Bear" e "APT28" diventano un nodo solo, e le menzioni originali spariscono. Ora ti accorgi che la soglia di somiglianza era troppo aggressiva e hai fuso per errore due cose diverse. Per correggere devi **ri-estrarre tutto da capo**, pagando di nuovo tutte le chiamate all'LLM.

Con il layer 1 immutabile, invece, l'entity resolution è un *layer di interpretazione sovrapposto*: cambi soglia, ricalcoli i layer 3-4 in pochi minuti, e il dato sottostante è intatto. Su una tesi da tre mesi in cui devi provare quattro configurazioni diverse di entity resolution, questa scelta ti fa risparmiare settimane.

Corollario dello stesso principio: le decisioni di fusione sono **reversibili e tipizzate**. Non scrivi "questi due nodi sono uno solo": scrivi un arco `SAME_AS` (o `POSSIBLY_SAME_AS`, o `DISTINCT_FROM`) con un punteggio e una versione. Puoi sempre tornare indietro, e — cosa che serve per la valutazione — puoi contare separatamente gli errori dei due tipi.

## 0.6 I due tipi di errore, e perché non sono equivalenti

Nell'entity resolution puoi sbagliare in due modi opposti:

- **Over-merge (falso positivo):** fondi due entità che erano diverse. Es. unisci `CVE-2023-38831` e `CVE-2023-38832` perché si somigliano.
- **Under-merge / missed merge (falso negativo):** non fondi due entità che erano la stessa. Es. lasci `APT28` e `Fancy Bear` separati.

**In sicurezza informatica il primo errore è molto più grave del secondo.** Un analista che non vede un collegamento perde un'informazione; un analista che vede un collegamento falso prende una decisione sbagliata su dati inventati. Due CVE diverse fuse in una producono un grafo che *mente*.

Da qui due conseguenze concrete che troverai nel piano:
- una **guard sugli IoC** (indicatori tecnici: CVE, hash, IP, domini) che impedisce categoricamente la fusione — questi si confrontano solo per uguaglianza esatta dopo normalizzazione;
- la richiesta di riportare i due errori **separatamente**, con una curva che mostra come variano al cambiare della soglia. Non un singolo F1 aggregato, che nasconderebbe l'asimmetria.

Questa asimmetria non è mai stata quantificata in letteratura: è uno dei punti pubblicabili della tesi.

## 0.7 Come si dimostra che ha funzionato

Una tesi non può concludere "il grafo sembra buono". Serve misurare. E qui c'è una difficoltà specifica dell'approccio schema-free che devi avere chiara.

**Con uno schema fisso** la valutazione è relativamente semplice: controlli se il sistema ha messo le cose nelle caselle giuste.

**Senza schema** non ci sono caselle. Se il sistema estrae `(APT28, leverages, HeadLace)` e nel tuo riferimento manuale c'è `(APT28, uses, HeadLace)`, è giusto o sbagliato? Dipende dal criterio.

La soluzione adottata in letteratura (EDC) è misurare con **tre criteri diversi** e riportarli tutti:
- **exact** — la tripla coincide, ignorando i ruoli;
- **partial** — coincidenza parziale;
- **strict** — coincidenza completa, tipi inclusi (nel nostro caso, dato che il gold set non ha tipi: ruoli e direzione inclusi; vedi settimana 5).

Un sistema schema-free perderà sul criterio *strict* rispetto a uno schema-first — è previsto, e va **dichiarato in anticipo** nella tesi. Ammettere un limite prima che te lo contestino è molto più forte che subirlo in sede di discussione.

Servono poi tre livelli di misura:
1. **Estrazione** — le triple estratte sono corrette? (confronto con un insieme di report annotati a mano)
2. **Entity resolution** — i raggruppamenti sono corretti? (metriche prese in prestito dalla linguistica computazionale: B³, MUC, CEAF)
3. **Utilità** — il grafo serve davvero a rispondere a domande che il testo grezzo non permetteva?

E infine il **gold standard**: un piccolo insieme di report annotati, che è il metro di paragone.

**Come lo costruiamo (decisione presa in settimana 4).** L'ideale sarebbero due annotatori umani. Non essendo disponibili, il gold set è annotato da **due modelli linguistici** con un protocollo che limita il rischio di "misurare un modello con se stesso":

1. **Famiglie diverse.** L'annotatore A è Claude (Anthropic). L'annotatore B è un modello di un'altra famiglia. Nessuno dei due è della stessa famiglia del modello usato nell'estrazione che verrà valutata. *Eccezione già nota*: nel pilot B è un modello OpenAI, come l'estrattore. Va dichiarato e misurato (vedi settimana 5, analisi di sensibilità).
2. **Calibrazione obbligatoria.** Ogni annotatore supera lo stesso test di calibrazione richiesto a un umano (≥22/24, ≥3/4 per famiglia di regole) prima di annotare.
3. **Indipendenza.** Ogni report in una sessione separata e senza memoria; prompt fissi e versionati; nessun annotatore vede il lavoro dell'altro.
4. **Arbitro umano.** Tu decidi i disaccordi, **solo dopo** aver calcolato il kappa e senza vedere le motivazioni di uno solo dei due.
5. **Nessuna correzione manuale** delle decisioni degli annotatori da parte di chi li gestisce.

Il kappa che ottieni è un **accordo tra modelli**, non tra umani: in tesi va chiamato così e non va confrontato alla pari con i kappa umani della letteratura. Due modelli tendono ad andare d'accordo più di due persone.

## 0.8 La trappola metodologica da evitare assolutamente

Questa è sottile e ti fa perdere la tesi se ci caschi. Leggila due volte.

Esistono liste pubbliche che dicono quali alias corrispondono a quale gruppo (MITRE ATT&CK Groups, Malpedia, ETDA). Sono ovviamente utilissime.

**Ma non puoi usare la stessa lista sia per far funzionare il sistema sia per valutarlo.**

Se dai a MITRE in pasto al tuo resolver ("se due nomi sono nella stessa riga di MITRE, fondili") e poi valuti il resolver confrontandolo con MITRE, il risultato sarà quasi perfetto — ma non avrai misurato nulla. Avrai misurato quanto bene il tuo codice sa fare un lookup in una tabella. È come dare a uno studente le risposte prima dell'esame e poi congratularsi per il voto.

Le due opzioni pulite (§4.1 spiega quale scegliere e come):
- **A** — nessuna lista in input, tutte le liste in valutazione. Claim risultante: *"il sistema scopre gli alias dal testo"*. Molto più forte.
- **B** — una fonte in input, un'altra fonte **held-out** (mai vista dal sistema) in valutazione. Accettabile, claim più debole.

**Devi scegliere nella settimana 1, scriverlo nel repository, e non cambiare idea dopo.**

## 0.9 Il vocabolario minimo

Termini che incontrerai continuamente. Torna qui quando serve.

**Dominio sicurezza**
| Termine | Significato |
|---|---|
| **CTI** | Cyber Threat Intelligence — informazione strutturata sulle minacce informatiche |
| **Threat report / writeup** | Documento in cui un'azienda di sicurezza descrive un attacco osservato |
| **Threat actor / APT** | Gruppo di attaccanti. APT = *Advanced Persistent Threat*, tipicamente sponsorizzato da uno stato |
| **Malware family** | Famiglia di software malevolo (es. Emotet, Cobalt Strike) |
| **CVE** | Identificativo univoco di una vulnerabilità nota (es. CVE-2023-38831) |
| **IoC** | *Indicator of Compromise* — dato tecnico che segnala una compromissione: hash di file, indirizzo IP, dominio, URL |
| **Defanged IoC** | IoC scritto in forma innocua per evitare click accidentali: `evil[.]com` invece di `evil.com`. "Refang" è l'operazione inversa |
| **TTP** | *Tactics, Techniques and Procedures* — il "come" di un attacco |
| **MITRE ATT&CK** | Catalogo standard di tecniche di attacco, con identificativi (es. T1566 = Phishing) |
| **STIX 2.1** | Standard per rappresentare CTI in formato strutturato |
| **Campagna** | Insieme coordinato di attacchi attribuiti allo stesso attore in un periodo |

**Dominio knowledge graph e NLP**
| Termine | Significato |
|---|---|
| **Tripla** | *(soggetto, predicato, oggetto)* — unità elementare del grafo |
| **Property graph** | Modello di grafo in cui nodi e archi hanno proprietà. È il modello di Neo4j |
| **Cypher** | Linguaggio di query di Neo4j (l'equivalente di SQL per i grafi) |
| **Ontologia / schema** | Definizione formale dei tipi ammessi e delle relazioni possibili |
| **OpenIE** | *Open Information Extraction* — estrarre triple senza vocabolario predefinito |
| **NER** | *Named Entity Recognition* — individuare le entità nominate nel testo |
| **Canonicalizzazione** | Ridurre forme superficiali diverse a una forma unica |
| **Entity resolution / coreference** | Capire che menzioni diverse indicano la stessa entità |
| **Mention** | Singola occorrenza testuale di un'entità in un punto preciso |
| **Canonical entity** | L'entità del mondo reale, costruita fondendo più mention |
| **Provenance** | Tracciamento dell'origine: da quale frase, report, modello viene un dato |
| **Span / offset** | Posizione esatta (inizio, fine) di un testo dentro un documento |
| **Chunk / chunking** | Spezzare un documento lungo in pezzi gestibili dall'LLM |
| **Embedding** | Rappresentazione numerica del significato di un testo; testi simili → vettori vicini |
| **Similarità coseno** | Misura di vicinanza fra due embedding (0 = diversi, 1 = identici) |
| **Clustering** | Raggruppare automaticamente elementi simili. **HDBSCAN** è un algoritmo che non richiede di dire quanti gruppi vuoi |
| **Community detection** | Trovare gruppi densamente connessi in un grafo. **Leiden** è l'algoritmo standard |
| **RAG** | *Retrieval-Augmented Generation* — recuperare documenti rilevanti e passarli all'LLM |
| **GraphRAG** | RAG in cui il recupero avviene su un grafo invece che su testo |
| **Structured output** | Funzione che obbliga l'LLM a produrre JSON conforme a uno schema |
| **Few-shot / in-context learning** | Mettere esempi nel prompt per insegnare il compito senza riaddestrare |
| **Zero-shot** | Chiedere il compito senza esempi |
| **Ablation study** | Esperimento in cui rimuovi un componente per misurare quanto contribuiva |
| **Baseline** | Sistema di confronto rispetto al quale dimostri di aver migliorato |
| **Gold standard / gold set** | Insieme di dati annotati a mano, usato come verità di riferimento |
| **Hard negative** | Esempio negativo difficile: due cose molto simili che però sono diverse |
| **Inter-annotator agreement / Cohen's kappa** | Quanto due annotatori umani sono d'accordo. >0,70 = accordo sostanziale |
| **Precision / Recall / F1** | Precisione (quanto di ciò che ho trovato è giusto), recall (quanto di ciò che c'era ho trovato), F1 (media armonica) |
| **B³, MUC, CEAF** | Metriche standard per valutare raggruppamenti di entità |
| **Held-out** | Dato tenuto da parte, mai usato durante lo sviluppo, riservato alla valutazione finale |

**Strumenti**
| Nome | Cos'è |
|---|---|
| **Neo4j** | Database a grafo. Sarà il tuo storage principale |
| **Azure OpenAI / Azure AI Foundry** | Piattaforma cloud da cui chiami i modelli linguistici |
| **Batch API** | Modalità asincrona: mandi migliaia di richieste insieme, costa il 50% in meno, risposta entro 24h |
| **Pydantic** | Libreria Python per definire strutture dati validate. La userai per gli structured output |
| **GLiNER** | Modello di NER zero-shot, leggero, gira su CPU. Gli passi le etichette a runtime |
| **iocsearcher / iocextract** | Librerie che estraggono IoC dal testo con regole deterministiche |
| **HDBSCAN, igraph, leidenalg** | Librerie di clustering e analisi di grafi |
| **MLflow** | Tracciamento degli esperimenti |

## 0.10 Come usare questo documento

**La Parte I** spiega *perché* il progetto è impostato così: cosa esiste in letteratura, cosa manca, quali sono le scelte architetturali e come si valuta. Leggila **una volta tutta all'inizio**, anche se qualcosa non è chiaro al primo passaggio, e poi torna sui singoli paragrafi quando il piano ti ci rimanda.

**La Parte II** è il piano operativo settimana per settimana. È quello che segui giorno per giorno.

**Come è strutturata ogni settimana:** obiettivo → attività concrete → deliverable verificabile. Alcune settimane finiscono con un **cancello go/no-go** (⛔): una condizione numerica che deve essere soddisfatta prima di proseguire.

**I cancelli non sono burocrazia: sono la cosa che salva la tesi.** Il fallimento tipico di un progetto come questo è accorgersi al mese tre che qualcosa fatto al mese uno era rotto. Ogni cancello è un punto in cui verifichi che le fondamenta reggano prima di costruirci sopra. Se un cancello non passa, **fermati e torna indietro** — la tentazione di andare avanti sperando che si aggiusti è forte e sempre sbagliata.

**Le letture** indicate a fine settimana vanno fatte *durante* quella settimana, non prima. Servono a capire cosa stai facendo mentre lo fai. Non leggere tutti i paper all'inizio: non li capiresti e li dimenticheresti.

**Come leggere un paper senza perderci giorni.** Per la maggior parte dei riferimenti ti bastano abstract + introduzione + la sezione specifica indicata + le conclusioni. Le sezioni di *related work* si saltano al primo passaggio. Se un paper ha il codice su GitHub, spesso il README chiarisce in dieci minuti quello che il paper spiega in dieci pagine.

**Regola operativa non negoziabile:** tutto va in Git. Ogni esperimento ha un file di configurazione versionato e un seed fissato. **Un risultato che non sai riprodurre non esiste** — e in sede di discussione ti verrà chiesto di riprodurne almeno uno.

**Regola di semplicità (nuova nella v2).** Per ogni passo bastano: i file di output (CSV o JSONL) versionati in Git, **un** file JSON con le metriche, la config e il seed. **Non** servono stati di approvazione (CANDIDATE, HOLD, SIGNED…), ricevute di freeze o manifest di hash per ogni file. Git è già il registro versionato. Se una cosa non serve a produrre o a riprodurre un numero della tesi, non farla.

## 0.11 Cosa fare quando ti blocchi

Situazioni prevedibili e cosa fare:

**"L'LLM estrae troppe cose / troppo poche."** Non cambiare modello: cambia il prompt e ispeziona 10 output a mano. Il 90% dei problemi di estrazione sono problemi di prompt. Il chunking è il secondo sospettato: chunk troppo lunghi fanno perdere informazione al centro.

**"Il clustering mette insieme cose che non c'entrano."** Alza la soglia e guarda cosa succede. Se predicati opposti finiscono insieme è il problema noto della sovra-generalizzazione (CESI lo faceva): l'LLM deve *definire* prima che tu raggruppi.

**"Il clustering non mette insieme quasi niente."** È quello che è successo nella 4b v1: il 71% dei predicati è finito nel rumore di HDBSCAN. Prima di toccare i parametri, controlla di aver fatto la **normalizzazione deterministica** (minuscole, ausiliari tolti, lemma del verbo): se `targets` e `targeted` sono ancora due stringhe diverse, il problema è lì, non nel clustering. Poi lavora sulla testa della distribuzione (settimana 4b, passo 2).

**"Sto costruendo un sistema di approvazione, firme, stati."** Fermati. Per tre mesi bastano file versionati in Git. Ogni ora spesa sulla burocrazia del dato è un'ora tolta al risultato.

**"Non so se un risultato è buono."** Confrontalo con una baseline, sempre. Un numero da solo non dice niente; un numero contro un'alternativa dice tutto.

**"Il job batch non torna tutti i risultati."** È un problema noto, non un tuo errore: vedi la nota nella settimana 2. Batch piccoli, `custom_id`, verifica del conteggio.

**"Sono in ritardo."** Priorità di taglio, in ordine: prima le ablation opzionali, poi il layer 2 avanzato, poi la riduzione dei gold set. **Le settimane 6–8 non si toccano mai**: sono il contributo.

**"Non capisco un concetto del documento."** Cerca il termine nel glossario §0.9. Se non c'è o non basta, il concetto è spiegato per esteso nella sezione della Parte I richiamata dal piano.

## 0.12 Il risultato finale, in concreto

Alla fine dei tre mesi avrai:

1. **Un database Neo4j** contenente un grafo costruito automaticamente dai tuoi report, in cui "APT28" e "Fancy Bear" sono un nodo solo, e ogni affermazione risale alla frase esatta che la sostiene.
2. **Una demo di venti query**, di cui almeno cinque che collegano report diversi — la dimostrazione visibile che l'obiettivo è raggiunto.
3. **Una serie di tabelle** che dimostrano numericamente che il tuo metodo di consolidamento funziona meglio delle alternative esistenti.
4. **Un repository riproducibile** con codice, dati annotati e configurazioni.
5. **La tesi**, e potenzialmente un paper.

La frase che dovresti riuscire a dire alla fine, e che riassume tutto:

> *"Ho costruito un knowledge graph di threat intelligence senza imporre alcuna ontologia, facendo emergere la struttura dal testo, e ho dimostrato con metriche standard che il mio metodo di risoluzione delle entità collega report di vendor diversi meglio degli strumenti esistenti — mantenendo per ogni affermazione la tracciabilità alla frase originale."*

## 0.13 Dove siamo e cosa fare adesso (aggiornato al 15 novembre 2026)

### Stato

| Fase | Stato | Risultato |
|---|---|---|
| Settimane 0–3 | ✅ Completate | Evidence graph caricato, Cancello 2 superato |
| 4a – Calibrazione annotatori | ✅ Completata | A (Claude) e B: 24/24 |
| 4a – Pilot entità (G09, G11, G24), fasi E1 + E2 | ✅ Completato | Kappa pooled **0,899** su 448 candidati → **Cancello 3 entità superato**. 22 disaccordi arbitrati, inventario delle entità congelato |
| 4a – Pilot relazioni (R1) | ⏳ In corso | Kappa relazioni da calcolare dopo la consegna di A e B |
| 4a – Campagna sui report restanti del gold set | ⏳ Da completare | Stesso protocollo del pilot (vedi settimana 4a) |
| 4b v1 – Canonicalizzazione dei predicati | ⚠️ Chiusa come risultato negativo | 33.046 → 29.654 unità (1,11×), 0 fusioni validate. Da riportare in tesi come motivazione della v2 |
| 4b v2 | ⏳ Da fare | Settimana 4b di questo documento |
| Settimane 5–13 | ⏳ Da fare | |

### Ordine dei lavori da qui in avanti

Segui quest'ordine. I punti sulla stessa riga si possono fare in parallelo.

1. **Chiudi il pilot R1.** Kappa sulle relazioni (Cancello 3 relazioni, ≥ 0,70), poi arbitraggio dei disaccordi, poi congelamento del gold set del pilot.
2. **Sistema la documentazione in Git:** versione di GLiNER, etichette passate e soglia usate per generare i candidati; questo piano v2 al posto della v1.
3. **In parallelo:**
   - **campagna di annotazione** sui report restanti del gold set (settimana 4a, "Campagna");
   - **4b v2, passi 0–5**, che sono solo calcolo e prompt (settimana 4b);
   - **harness di valutazione** della settimana 5, sviluppato e provato sui 3 report del pilot.
4. **Settimana 5** sul gold set completo, con il **Cancello 4**. Durante la settimana 5 si annota il campione della 4b v2 (passi 6–7).
5. **Settimane 6–8: entity resolution.** Non si tagliano mai.
6. Settimane 9–13 come da piano.

### Se sei in ritardo: cosa si taglia, in quest'ordine

1. LightRAG e le ablation opzionali;
2. A1 (closed vs open schema);
3. la stabilità dello schema con bootstrap (settimana 9);
4. il set di QA della settimana 11 ridotto a 40 domande;
5. il gold set ridotto a **minimo 12 report** (i 3 del pilot più 9), da concordare con il relatore e dichiarare nei limiti.

**Le settimane 6–8 non si toccano.**

---

# PARTE I — ANALISI

## 1. La domanda di ricerca

> In che misura l'induzione dinamica dello schema e un'entity resolution *provenance-aware* migliorano qualità, correlazione cross-report e utilità di retrieval di un Knowledge Graph CTI costruito direttamente dal testo, rispetto a una pipeline LLM→grafo senza consolidamento?

Due precisazioni che determinano tutto il resto del lavoro.

**Il contributo non è "usare un LLM per produrre triple".** Quella è tecnologia disponibile, non ricerca. Il contributo è dimostrare che un grafo completamente emergente può essere trasformato in una rappresentazione coerente **senza perdere la ricchezza originaria del testo** — e misurare quanto ciascun layer di consolidamento contribuisce.

**Il problema centrale è il collegamento fra report distinti.** È il requisito dichiarato, ed è anche — non per caso — il punto debole documentato di tutti i sistemi esistenti. Lì si concentra il valore scientifico.

---

## 2. Perché il problema è difficile (e perché nessuno l'ha risolto bene)

### 2.1 L'esplosione degli alias

MITRE elenca per il solo gruppo G0007: APT28, IRON TWILIGHT, SNAKEMACKEREL, Swallowtail, Group 74, Sednit, Sofacy, Pawn Storm, Fancy Bear, STRONTIUM, Tsar Team, TG-4127, Forest Blizzard, FROZENLAKE, GruesomeLarch. Per APT29 si contano circa quindici nomi noti.

Il fenomeno è quantificato: nel dataset di **ADAPT it!** (RAID 2024) il 35,01% dei campioni ha più di un nome o alias, il 3,7% ne ha cinque o più, con un massimo di quindici. **APT-ClaritySet** (arXiv:2512.15039) riporta che la normalizzazione riconcilia circa l'11,22% dei nomi inconsistenti e che unificando MITRE, Malpedia e altre fonti si identificano 934 entità APT uniche.

Un grafo che unisce le entità per corrispondenza esatta del nome produce quindici nodi dove ce n'è uno. Questo è precisamente ciò che fa GraphRAG.

### 2.2 Cosa fanno — e non fanno — i sistemi esistenti

| Sistema | Entity resolution | Limite rispetto al nostro obiettivo |
|---|---|---|
| **Microsoft GraphRAG** | Exact-string matching | Il paper originale riconosce la possibilità di strategie più morbide ma non le implementa. Il flag `GRAPHRAG_ENTITY_RESOLUTION_ENABLED` è residuo e non fa nulla; i manutentori dichiarano di stare ancora ricercando approcci. **Inoltre il repository è in maintenance mode e non accetta nuove feature.** |
| **CTINexus** (EuroS&P 2025) | Hierarchical entity alignment, F1 ~99,8% sul merging fine-grained | Il merging è **intra-report**: canonicalizza dentro un documento, non fra vendor diversi. Inoltre non è schema-free: adatta l'estrazione a ontologie fornite via esempi (default MALOnt, 33 tipi + 27 relazioni) |
| **CTIKG** (COLM 2024) | *Merger agent* euristico multi-agente | Fa estrazione multi-documento, ma la fusione non è valutata separatamente. Precision del KG 86,88%, recall 70,86% su 30 articoli, ≥30% meglio dei confronti |
| **LightRAG** | Interna, non documentata come contributo | Retrieval-centric: il grafo è mezzo, non fine |
| **EDC** (EMNLP 2024) | Canonicalizza soprattutto **relazioni** | Richiede componenti separati per coreference e canonicalizzazione delle mention di entità |
| **AutoSchemaKG** (ACL 2026) | Parziale | General-domain: non progettato per provenance, alias CTI e precisione investigativa |

**La conclusione operativa:** esiste un buco preciso — *entity resolution cross-documento, provenance-aware, su schema emergente, nel dominio CTI, valutata con metriche standard*. Quel buco è la tesi.

### 2.3 Il monito da citare obbligatoriamente

Il **SoK "Automated TTP Extraction from CTI Reports — Are We There Yet?"** (USENIX Security 2025, pp. 4621–4641; artefatto su Zenodo 15608556) analizza oltre 40 lavori e conclude tre cose:

1. esiste un limite prestazionale che gli approcci attuali non superano;
2. gli approcci NLP tradizionali **superano** spesso quelli generativi in scenari realistici;
3. i lavori esistenti sono **largamente incomparabili** perché usano ontologie custom e dataset inaccessibili.

Conseguenze dirette per la tesi: (a) serve almeno una baseline **non generativa**, altrimenti il punto 2 è un'obiezione scoperta in sede di discussione; (b) l'harness di valutazione riproducibile risponde al punto 3 ed è di per sé un contributo.

### 2.4 Nessun vincitore universale nel retrieval

**GraphRAG-Bench** mostra che i risultati cambiano fra fact retrieval, complex reasoning, contextual summarization e creative generation, e che in alcune condizioni il RAG vettoriale con reranking resta competitivo o migliore. Nel paper GraphRAG originale gli autori stessi precisano che i test coprono due dataset da circa un milione di token e che servono valutazioni su domini diversi.

Non si può quindi assumere che il grafo vinca: va dimostrato, sui propri dati, con un confronto onesto.

---

## 3. Architettura target: quattro layer

È l'impianto portante del progetto. La regola d'oro: **il layer 1 è immutabile**.

### Layer 1 — Evidence graph (ciò che il testo dice)

Nodi e archi:
- `Report`, `Chunk`, `EvidenceSpan`
- `EntityMention`, `EventMention`
- `RelationAssertion`

Ogni elemento porta: testo originale, offset di carattere, ID del report, extractor usato, versione di prompt e modello, confidence.

**Niente merge distruttivi.** Ogni mention resta immutabile e verificabile.

> **Perché questa regola è la decisione più importante del progetto.** Se il layer 1 è immutabile, l'entity resolution diventa un *layer interpretativo sovrapposto*, non una trasformazione irreversibile del dato. Puoi ri-eseguire la ER con soglie e algoritmi diversi senza ricostruire nulla. L'ablation sulla soglia di merge — che altrimenti richiederebbe una ri-estrazione completa a pagamento per ogni valore — diventa un ricalcolo locale di pochi minuti. Su una tesi da tre mesi, questa singola scelta vale settimane.

### Layer 2 — Schema emergente

- normalizzazione dei tipi e dei predicati emersi;
- embedding e clustering **separati** per entity type e relation type;
- un LLM nomina e definisce ciascun cluster;
- registro versionato dei `SchemaCandidate`.

Questo estende EDC su **tre dimensioni** invece di una: non solo predicati, ma anche entity type ed event type. È un delta reale rispetto all'implementazione pubblica di EDC, che canonicalizza principalmente le relazioni — e quindi è materiale da paper.

*Semplificazione accettata per i 3 mesi:* niente promotion gate con stati Candidate/Accepted/Review/Rejected. Si tiene il versioning dei cluster, non il workflow di approvazione.

**Principio nuovo nella v2: il predicato dice *cosa*, gli attributi dicono *come*.** Un predicato canonico rappresenta il tipo di relazione. Tutto quello che modifica la relazione senza cambiarne il tipo va in un **attributo dell'arco**:

| Nel testo | Predicato canonico | Attributi |
|---|---|---|
| "attempted to connect to" | `connects_to` | `modality = attempted` |
| "may have used", "is believed to use" | `uses` | `status = hedged` |
| "did not exploit" | `exploits` | `polarity = negated` |
| "is hosted on" (Y ospita X) | `hosts` | `direction = inverse`: soggetto e oggetto si scambiano |
| "has been using", "used", "uses" | `uses` | nessuno: il tempo verbale non conta |

Così il grafo ha pochi predicati canonici e non perde informazione. È anche coerente con il gold set, dove HEDGED e NEGATED sono valori di `assertion_status`, non predicati diversi.

La regola opposta vale per i **ruoli**: se cambia il tipo di cosa che sta da una parte o dall'altra (chi ospita e chi è ospitato, chi esfiltra e da dove), i predicati **non** si fondono.

### Layer 3 — Canonical knowledge

- `CanonicalEntity`, `CanonicalEvent`;
- arco `RESOLVES_TO` da mention a canonical;
- **`OBSERVED_RELATION` separata da `INFERRED_RELATION`**;
- temporalità, confidence, provenance.

> **Perché la separazione observed/inferred è importante.** CTINexus include un modulo di *long-distance relation prediction* che collega sottografi disgiunti: utile, ma introduce archi **non osservati nel testo**. Se li mescoli agli archi osservati, il grafo non è più verificabile e la metrica di grounding perde senso. Tenendoli su tipi distinti puoi riportare tutte le metriche in due varianti — con e senza archi inferiti — che è una delle tabelle più informative della tesi.

Le decisioni di merge sono **reversibili e tipizzate**: `SAME_AS`, `POSSIBLY_SAME_AS`, `DISTINCT_FROM`, ciascuna con score e versione.

> **Perché `DISTINCT_FROM` esplicito.** Registra i *non-merge decisi attivamente*. Serve a due cose: alimentare il test di regressione anti-over-merge, e misurare separatamente i due tipi di errore. In sicurezza l'asimmetria è forte — fondere due CVE diverse è un errore ben più grave che mancare un alias — e questa asimmetria non è mai stata quantificata in letteratura.

### Layer 4 — Discovery e retrieval

- community detection (Leiden) e graph analytics;
- correlazione fra campagne;
- Cypher esatto, espansione vector+graph, retrieval globale.

---

## 4. Entity resolution cross-report: la cascade

Sette stadi, ciascuno attivabile/disattivabile (ognuno diventa una riga della tabella di ablation).

1. **Blocking deterministico** — tipo compatibile; CVE, hash, IP, dominio normalizzati.
2. **Alias e string similarity** — acronimi, translitterazioni, naming dei vendor. Riferimento implementativo: APT-ClaritySet usa Levenshtein + token sort ratio, accetta ≥95%, manda 80–95% a revisione.
3. **Embedding similarity** — su nome **+ descrizione contestuale**, non solo sul nome.
4. **Graph-context similarity** — overlap di TTP, malware, target, infrastruttura, vicini nel grafo.
5. **Compatibilità temporale** — evita merge fra infrastrutture o campagne temporalmente incompatibili. Filtro a costo quasi nullo, buon potere discriminante.
6. **LLM adjudication vincolata** — solo sui top candidate, con le evidenze affiancate. Il giudice deve poter **spezzare** un cluster generato algoritmicamente quando le entità sono correlate ma concettualmente distinte.
7. **Decisione reversibile** con score e versione.

**Guard obbligatoria:** protezione anti-merge sugli IoC (due CVE diverse, due hash simili, due IP vicini non si fondono mai). CTINexus lo fa con una regex; va replicato e testato.

**Sulla soglia:** CTINexus usa 0,6 con `text-embedding-3-large`. **Non riusarla.** Va ricalibrata sul corpus — e soprattutto va riportata la *curva* over-merge vs under-merge al variare della soglia. È il grafico che dimostra di aver capito il problema invece di aver ereditato un iperparametro.

### 4.1 La regola di non-contaminazione — leggere due volte

Le liste di alias esterne (MITRE ATT&CK Groups, Malpedia, ETDA/ThaiCERT, MISP Galaxy) possono essere usate **o** come input al sistema **o** come ground truth per valutarlo. **Mai entrambe le cose sulla stessa fonte.** Altrimenti non stai misurando quanto risolve il tuo sistema: stai misurando quanto bene hai fatto un lookup.

**Decisione da prendere nella settimana 1 e da dichiarare in tesi.** Due opzioni pulite:

- **Opzione A (più forte, raccomandata):** nessuna lista di alias in input. Lo stadio 2 usa solo similarità stringa generica. Tutte le liste esterne restano per la valutazione. Il claim che ne esce — "il sistema scopre gli alias dal testo" — è molto più interessante.
- **Opzione B (più permissiva):** Malpedia come input, cluster **HiP** come valutazione held-out. Accettabile, ma il claim si indebolisce a "il sistema estende le liste note".

**Risorsa chiave per il ground truth: HiP** — *"Hesperus is Phosphorus: Mapping Threat Actor Naming Taxonomies at Scale"* (arXiv:2512.00857). Costruisce cluster di alias da 12(+3) fonti strutturate — ORKL con 13.371 report, MISP, Malpedia, APTGO — ed espone una **search API** che restituisce il cluster di alias di un dato nome **con pesi** che indicano da quante fonti è supportato ciascun collegamento. I pesi permettono di distinguere link solidi da link fragili: una lista piatta non lo consente.

Altre fonti: MITRE ATT&CK Groups (via `mitreattack-python`), Malpedia (>2.600 famiglie, API con registrazione), ETDA Threat Group Cards (504 gruppi; alias elencati solo se verificabili — copertura conservativa, qualità alta).

**Avvertenza da riportare in tesi:** questi dataset registrano *ciò che il reporting pubblico afferma*, non verità accertate. Il campo `aliases` appiattisce ma non risolve le dispute di attribuzione. L'incertezza va modellata nel grafo (provenance + confidence), non nascosta.

---

## 5. Stack tecnologico

### 5.1 Il problema GraphRAG e la sua soluzione

Microsoft GraphRAG è dichiarato dal repository stesso come research project non supportato, oggi **prevalentemente in maintenance mode**, con avviso esplicito che l'indicizzazione può essere costosa. Salva tabelle Parquet e vector embeddings, non un Property Graph CTI canonico. La riconciliazione delle entità è per exact-string matching.

**Non ci si costruisce sopra.** Va usato — se si usa — solo come *baseline congelata* per il retrieval globale, installando una versione fissata e non toccandola più.

**Sostituti per ciascuna funzione:**

| Funzione | Sostituto |
|---|---|
| Estrazione schema-free pronta all'uso | **Neo4j GraphRAG** con `schema="FREE"`; **LlamaIndex** `DynamicLLMPathExtractor`; **LangChain** `LLMGraphTransformer` con whitelist vuote |
| Community detection | **Leiden** via `igraph`/`leidenalg` — algoritmo standalone, non serve GraphRAG |
| Retrieval globale | Community summaries calcolate in proprio + retriever Neo4j |
| Indicizzazione incrementale ed economica | **LightRAG** (indice duale grafo+vettore, aggiornamenti incrementali) |
| Layer temporale | **Graphiti** (bi-temporale, provenance via *episodes*, supporta Azure OpenAI e Neo4j) — come ablation, non come piattaforma |

**Nota su Neo4j GraphRAG:** la pipeline include loader, splitter, schema builder (manuale o automatico), extractor, pruner, writer ed **entity resolver** con exact match, fuzzy e semantic matching. La documentazione avverte che il KG Builder è ancora *experimental*. Perfetto come baseline; non come architettura dominante — il resolver built-in è esattamente ciò che la tesi deve battere.

### 5.2 Modelli: sfruttare il catalogo Azure, non solo Azure OpenAI

Non essere vincolati ad Azure OpenAI apre un asse sperimentale prezioso. Il catalogo di Azure AI Foundry ospita famiglie diverse (OpenAI, Llama, Mistral, Cohere, DeepSeek, Grok e altre), tutte raggiungibili con credenziali Azure.

**Ripartizione consigliata:**

| Ruolo | Modello |
|---|---|
| Estrazione bulk | Modello di fascia media in **Batch API** (–50% sul Global Standard, turnaround target 24h, quota separata che non disturba i workload online) |
| Adjudication ER | Modello più capace, in Standard (volumi bassi, qualità critica) |
| **Ablation obbligatoria** | Un modello **open-weight** dal catalogo Azure, stesso prompt |
| **Baseline non generativa** | **GLiNER** in locale su CPU |
| **Annotatori LLM del gold set** | Due modelli di **famiglie diverse tra loro e diverse dall'estrattore**, sempre con arbitro umano (§0.7) |
| **Giudice delle fusioni (4b v2, ER)** | Un modello di famiglia **diversa** da quello che ha proposto le fusioni |

> **Perché le famiglie diverse.** Un modello tende a dare ragione alle scelte di un modello della propria famiglia: stessi dati di addestramento, stesse tendenze. Se l'estrattore è GPT e il gold set lo annota un GPT, il gold set tende a "pensarla come" l'estrattore e l'F1 esce gonfiato. Se le fusioni le propone GPT-4.1 mini e le giudica ChatGPT, la precisione delle fusioni esce gonfiata. La regola è semplice: **chi valuta non è della stessa famiglia di chi è valutato.**

> **Perché la baseline non generativa non è opzionale.** Il SoK USENIX rileva che gli approcci NLP tradizionali battono spesso i generativi in scenari realistici. Senza questa riga in tabella, la tesi è scoperta. GLiNER è zero-shot, gira su CPU, si passano le label a runtime (quindi resta schema-free), e ha un secondo uso importante: **fornisce offset di carattere affidabili**, cosa che un LLM generativo non garantisce. Serve quindi anche ad ancorare la provenance del layer 1. Esiste `selfconstruct3d/AITSecNER`, fine-tuned su AnnoCTR (P 89,7% / R 74,3% / F1 80,5%).

CTIKG mostra inoltre che il meccanismo di retry rende i modelli open-source competitivi con GPT-4 nella costruzione di KG: verificarlo sul proprio corpus è un risultato pubblicabile a costo bassissimo.

### 5.3 Lo stack completo

| Componente | Scelta | Note |
|---|---|---|
| Storage | **Neo4j Community in Docker (locale)** | Cypher maturo, indice vettoriale + full-text nativi → retrieval ibrido in un solo store. *Evitare Kùzu (archiviato ott. 2025); Memgraph BSL e FalkorDB SSPL non sono OSI-open* |
| Output strutturato | **Pydantic + Structured Outputs** (`strict: true`) | Garantisce aderenza al JSON Schema, a differenza del vecchio JSON mode. Attenzione: il subset JSON Schema supportato è limitato — niente `DateTime` o `Uri`, usare stringhe |
| Pre-estrazione IoC | **`iocsearcher`** (PDF/HTML/docx, defang + rearm, estrae anche CVE e ID di tecnica ATT&CK), `iocextract` | Deterministico, **da eseguire prima dell'LLM**: garantisce recall sugli indicatori e risparmia token |
| Embedding | Uno Azure + uno locale (`bge-*`) | L'ablation costa quasi zero |
| Clustering | **HDBSCAN** (non richiede k) + agglomerativo a soglia dinamica | Pattern ibrido TF-IDF su n-gram di caratteri + embedding delle descrizioni: vedi arXiv:2509.06855 |
| Community | **Leiden** (`igraph` + `leidenalg`) | |
| Orchestrazione | Python `asyncio`, Pydantic, Polars | |
| Tracking esperimenti | **MLflow** o JSONL versionati + config in Git | Ogni run deve essere ricostruibile da seed + config |
| Valutazione LLM-judge | Evaluator di **Azure AI Foundry** (groundedness, relevance, coherence) su CSV/JSONL + evaluator custom | Le metriche strutturali del grafo restano custom |

---

## 6. Metodologia di valutazione

Senza schema imposto **non esiste conformità allo schema da misurare**. Serve una batteria a tre livelli.

### Livello 1 — Estrazione

Il problema è l'**allineamento**: confrontare triple a predicato libero con un gold set richiede un criterio di match. Si adottano i tre criteri di EDC, già standard citabile:

- **Exact** — match completo ignorando il ruolo;
- **Partial** — match parziale ignorando il ruolo;
- **Strict** — match esatto **inclusi i tipi**.

Riportare P/R/F1 con tutti e tre. È ciò che permette di confrontare schema-free e schema-guided senza barare.

**Adattamento al nostro gold set (v2).** Il nostro gold set è *schema-free*: le entità non hanno un tipo annotato. Il criterio *strict* "con i tipi" quindi non si può calcolare così com'è. Nella tesi lo sostituiamo con un criterio strict **sui ruoli**: span esatti, direzione soggetto→oggetto corretta e predicato equivalente. La definizione operativa di tutti e tre i criteri è nella settimana 5, passo 2, e va fissata per iscritto **prima** di guardare i risultati.

**Attenzione, da dichiarare in anticipo:** i sistemi schema-guided partono avvantaggiati sulla metrica *strict* proprio perché hanno tipi fissi. Dirlo prima evita che sembri una debolezza scoperta in discussione.

Aggiungere: **span precision/recall** per l'ancoraggio delle evidenze, e **unsupported edge rate** (archi non riconducibili ad alcuna frase sorgente).

### Livello 2 — Entity resolution e grafo *(il cuore)*

- **Pairwise P/R/F1**, **B³**, **MUC**, **CEAF** sui cluster. Sono lo standard della cross-document coreference: rendono i risultati comparabili anche fuori dal CTI.
- **False-merge rate** e **missed-merge rate** riportati **separatamente**, con la curva al variare della soglia.
- **Cluster purity**, **NMI**, **ARI**.
- **Compression ratio**: numero di predicati e di tipi prima/dopo la canonicalizzazione. Misura diretta di quanto il layer 2 lavora. **Va riportato in due forme**: (a) sulle stringhe distinte; (b) **pesato sulle asserzioni**, cioè la quota di archi del grafo che finiscono su un predicato canonico condiviso, più il numero di predicati canonici che coprono l'80% e il 90% degli archi. Con una coda lunga di predicati usati una volta sola, la forma (a) da sola sottovaluta il lavoro del layer 2. Accanto alla compressione va sempre la **precisione delle fusioni**, misurata su un campione annotato: comprimere tanto fondendo cose diverse non è un successo.
- **Riduzione della ridondanza**: numero di entità prima/dopo (metrica `Num_ent` di CTINexus), grado medio, nodi isolati, componenti connesse.
- **Cross-report linking rate** — frazione di entità presenti in ≥2 report correttamente unificate, valutata contro HiP/Malpedia/MITRE. *Misura direttamente l'obiettivo della tesi e non esiste in forma standardizzata: buon candidato a contributo.*

### Livello 3 — Downstream

- QA multi-hop sul grafo;
- **cross-report link discovery** (dato un report, recuperare i correlati) — Precision@k, Recall@k, MAP, MRR;
- attribuzione dell'attore dal sottografo;
- recupero di tecniche ATT&CK (task esterno, senza imporre ATT&CK come schema);
- retrieval: Recall@k, nDCG, evidence recall;
- risposte: correctness, groundedness, completeness, citation accuracy.

Benchmark esterni citabili: **CTIBench** (NeurIPS 2024 spotlight; 4.610 esempi; sotto-task CTI-MCQ, CTI-RCM, CTI-VSP, CTI-ATE, CTI-TAA; adottato da Google Sec-Gemini, Cisco Foundation-Sec-8B, Trend Cybertron) e **CTIConnect** (1.860 coppie QA verificate da esperti su 9 task).

### Livello operativo — da non dimenticare

Token/report, latenza/report, costo/report, failed extraction ratio. È spesso l'unica sezione che un revisore industriale legge davvero.

### Sui giudici LLM

Validare il giudice contro il gold set umano e **riportare la percentuale di accordo**. Mantenere il modello giudice fisso per tutta la campagna. Il giudice deve essere di una **famiglia diversa** dal sistema che giudica (§5.2). Mai usarlo come unica evidenza del risultato principale: i giudici LLM ereditano bias correlati e punti ciechi del modello sottostante. Protocolli citabili: **GraphEval** (arXiv:2407.10793, costruisce un grafo dall'output e verifica ogni tripla con NLI) e **GraphJudge** (EMNLP 2025).

### Ablation — solo queste quattro

Dieci ablation sono irrealizzabili in tre mesi. Queste portano il 90% del valore:

| # | Confronto | Cosa dimostra |
|---|---|---|
| A1 | Estrazione **closed schema** vs **open** | Che lo schema-free non costa troppo in precisione |
| A2 | Open **senza** canonicalizzazione vs **EDC-style** | Che il layer 2 serve |
| A3 | ER: **solo stringa** → **+embedding** → **+graph-context** → **+LLM adjudication** | Che il layer 3 è il contributo |
| A4 | Modello: **cloud capace** vs **open-weight** vs **GLiNER** | Copre l'obiezione del SoK |

Se avanza tempo: chunk size, few-shot vs zero-shot, con/senza feature temporali, senza provenance nel retrieval.

---

# PARTE II — PIANO DI ESECUZIONE (13 SETTIMANE)

**Come leggere questo piano.** Ogni settimana ha: obiettivo, attività concrete, deliverable verificabile, e — dove serve — un **cancello go/no-go** che va superato prima di proseguire. Le letture indicate sono da fare *durante* la settimana in cui compaiono, non prima: servono a capire cosa si sta facendo mentre lo si fa.

**Regola generale:** tutto ciò che viene prodotto va in Git. Ogni esperimento ha un file di configurazione versionato e un seed. Un risultato che non si sa riprodurre non esiste.

---

## Settimana 0 (preparatoria) — Ambiente

**Obiettivo:** avere l'ambiente pronto prima che inizi il cronometro.

**Attività**
1. Installare Python 3.11+, Git, Docker Desktop.
2. Avviare Neo4j Community in Docker. Verificare l'accesso a Neo4j Browser e creare un nodo di prova con Cypher.
3. Creare il repository con questa struttura:
   ```
   /corpus         file di testo originali (read-only, mai modificati)
   /src            codice
   /configs        un YAML per esperimento
   /outputs        artefatti prodotti (JSONL, Parquet)
   /gold           annotazioni manuali
   /notebooks      analisi
   /docs           note di tesi
   ```
4. Creare le risorse Azure: un deployment **Global-Batch** e uno **Global Standard**. Verificare l'accesso a un modello open-weight dal catalogo.
5. Primo script di prova: una chiamata con Structured Outputs che estrae `{nome, tipo}` da una frase, usando Pydantic.

**Deliverable:** repo inizializzato, Neo4j raggiungibile, prima chiamata LLM strutturata funzionante.

**Letture:** documentazione Azure OpenAI Structured Outputs; tutorial base Cypher (Neo4j Graph Academy, ~2h).

---

## Settimana 1 — Il corpus e la verifica preliminare

**Obiettivo:** sapere *se* il problema che vogliamo risolvere esiste davvero nei nostri dati. Non è una formalità.

**Attività**

1. **Inventario.** Contare i file, misurare lunghezze, estrarre vendor/data/titolo dai metadati o dal nome file. Se i metadati mancano, estrarli con un LLM ma **rivedere a campione 20 casi a mano**.
2. **Deduplicazione.** Hash esatto per i duplicati identici; MinHash/shingling per i near-duplicate (stesso report ripubblicato con formattazione diversa).
3. **Pipeline IoC deterministica.** Far girare `iocsearcher` su tutto il corpus. Salvare gli IoC con offset. Questo è il primo stadio della pipeline, prima di qualsiasi LLM.
4. **La verifica cross-vendor** — l'attività più importante della settimana:
   - scaricare le liste di alias (MITRE ATT&CK Groups + Malpedia);
   - cercare ogni alias in ogni report con matching **esatto** case-insensitive;
   - produrre tre statistiche:
     - **copertura** — quanti cluster di alias noti sono attestati nel corpus con **almeno due nomi diversi** (sono i casi che il resolver deve prendere);
     - **densità cross-vendor** — per ogni cluster attestato, da quanti vendor distinti provengono le menzioni;
     - **casi trappola** — coppie di alias con alta similarità stringa appartenenti a cluster **diversi**. Vanno subito nel test di regressione anti-over-merge, prima ancora che esista un resolver.
5. **Decidere e scrivere nel repo la scelta A o B** della regola di non-contaminazione (§4.1).

**Deliverable:** corpus pulito con statistiche descrittive; matrice entità×vendor; lista dei casi trappola; documento di una pagina che fissa la regola di non-contaminazione.

> **⛔ CANCELLO 1 (fine settimana 1).** Devono valere: ≥300 report utilizzabili dopo deduplica; **mediana ≥2 vendor distinti** per i cluster di alias attestati. Se la densità cross-vendor è bassa, il problema centrale della tesi non è presente nei dati: **fermarsi e integrare il corpus** da APTnotes, CyberMonitor APT Campaign Collection od ORKL prima di procedere. *Il matching esatto sottostima (non cattura "Poison Ivy" vs "PoisonIvy"): va bene, qui serve un lower bound difendibile. La differenza fra questo lower bound e ciò che il resolver finale troverà è essa stessa un risultato da riportare.*

**Letture:** SoK USENIX Security 2025 (§1 e conclusioni — 45 min); *The CTI Echo Chamber* (arXiv:2602.17458) per la frammentazione degli alias e come fonte di corpus aggiuntivo.

---

## Settimana 2 — Estrazione aperta, prima versione

**Obiettivo:** trasformare testo in triple con provenance.

**Attività**

1. **Chunking.** Splitter ricorsivo che rispetta i confini semantici (paragrafi, sezioni). Partire da ~1.500 caratteri con 200 di overlap. **Conservare gli offset assoluti nel documento originale** — senza questi la provenance è impossibile da ricostruire dopo.
2. **Schema di output Pydantic.** Attenzione alla distinzione concettuale più importante della settimana: si vincola il **formato** dell'output, non i **tipi** delle entità.
   ```python
   class Mention(BaseModel):
       surface: str        # testo esatto come appare
       start: int          # offset nel chunk
       end: int
       emergent_type: str  # LIBERO: lo decide il modello
       description: str    # descrizione contestuale (servirà per l'ER)

   class Assertion(BaseModel):
       subject_idx: int
       predicate: str      # LIBERO
       object_idx: int
       evidence_sentence: str
       confidence: float
   ```
3. **Prompt di estrazione.** Deve chiedere esplicitamente: nessuna categoria predefinita; ogni asserzione deve essere sostenuta da una frase del testo; non inferire ciò che il testo non dice.
4. Far girare su **20 report** in Standard, ispezionare l'output **a mano**, iterare sul prompt.
5. Solo dopo, preparare il job Batch (JSONL) per il resto del corpus.

**Insidia da gestire subito:** batch Azure grandi possono completare **parzialmente senza errore esplicito**. Mitigazione: batch da ~200 righe, `custom_id` univoco per ogni richiesta, verifica del conteggio righe in output, retry idempotente. Implementarlo ora, non dopo aver perso un run.

**Deliverable:** JSONL di mention/assertion con span, per l'intero corpus.

**Letture:** EDC — arXiv:2404.03868, §1–3 (l'idea di estrarre prima e normalizzare dopo); CTINexus — arXiv:2410.21060, sezione sull'in-context learning.

---

## Settimana 3 — Evidence graph in Neo4j

**Obiettivo:** il layer 1, immutabile e verificabile.

**Attività**

1. Modello dati Neo4j:
   ```
   (:Report)-[:HAS_CHUNK]->(:Chunk)-[:HAS_MENTION]->(:EntityMention)
   (:EntityMention)-[:ASSERTS {predicate, confidence}]->(:EntityMention)
   (:EntityMention)-[:EVIDENCED_BY]->(:EvidenceSpan)
   ```
   Ogni nodo porta `extractor`, `model_version`, `prompt_version`.
2. Loader idempotente (rieseguibile senza duplicare).
3. Indici su chiavi e full-text sui nomi.
4. **Query di verifica della provenance:** per ogni arco, risalire alla frase sorgente. Deve funzionare per il **100%** degli archi.
5. Statistiche descrittive: numero di mention, di asserzioni, di predicati **distinti** (aspettarsi centinaia — è normale e motiva la settimana 4), di tipi emergenti distinti.

**Deliverable:** grafo delle evidenze caricato e interrogabile; report di statistiche.

> **⛔ CANCELLO 2 (fine settimana 3).** 100% degli archi risalgono a una frase sorgente. Se non è così, il problema è nell'estrazione o nel chunking: **si torna alla settimana 2**. Tutto il resto della tesi poggia su questa proprietà.

**Letture:** Neo4j Cypher — pattern MERGE e vincoli di unicità.

---

## Settimana 4 — Gold set (inizio) e canonicalizzazione dei predicati

Due attività in parallelo: l'annotazione è lenta e va avviata subito.

### 4a — Gold set di estrazione

*Stato al 15 novembre: protocollo definito e validato sul pilot di 3 report (G09, G11, G24). Entità chiuse con kappa 0,899; relazioni (R1) in corso. Resta la campagna sugli altri report.*

**Cosa resta valido della v1**

1. **Guidelines senza tipi predefiniti.** Si annota *cosa è un'entità* e *cosa è una relazione asserita nel testo*, **non** quali tipi. Le linee guida v1.2 (entità) e R1 v1.2 (relazioni) sono scritte e validate dal pilot. **Durante la campagna non si cambiano**: se cambiassero, i report annotati prima e dopo non sarebbero confrontabili.
2. Selezione **stratificata** di 25 report: bilanciati per vendor, sovracampionati sui cluster multi-alias identificati nella settimana 1. *Non a caso: altrimenti si annota molto testo che non contribuisce alla metrica centrale.*
3. GLiNER propone i candidati per ridurre il carico; **ogni candidato è poi giudicato da entrambi gli annotatori**. Documenta in Git la versione di GLiNER, le etichette passate e la soglia: servono a chi vuole riprodurre il gold set.

*Riferimento:* CTINexus riporta kappa 0,80 (triple), 0,78 (allineamento entità), 0,61 (relazioni), media 0,73 — "substantial agreement".

**Il protocollo (quello del pilot, da riusare identico)**

| Ruolo | Chi |
|---|---|
| Annotatore A | Claude, gestito dal relatore |
| Annotatore B | Un modello di un'altra famiglia, gestito da te (vedi §0.7 sulla famiglia) |
| Arbitro | Tu, solo sui disaccordi e solo dopo il calcolo del kappa |
| Coordinatore (prepara i pacchetti, calcola il kappa) | Tu |

Per ogni report le fasi sono sempre queste, in quest'ordine:

1. **Calibrazione** (una volta sola per annotatore): 24 item, soglia ≥ 22/24 e ≥ 3/4 per famiglia. Si ripete solo se cambia il modello di un annotatore.
2. **E1 – Entità.** Ogni annotatore decide PRESENT/ABSENT su ogni candidato di GLiNER e propone le mention valide che mancano.
3. **E2 – Mention aggiunte.** Raccogli le proposte di A e B, togli l'indicazione di chi le ha proposte, deduplica solo per span esatto e accodale come candidati `HUMAN_ADDED`, con gli stessi ID nei pacchetti di A e B. Ognuno parte dal **proprio** file E1. Entrambi giudicano solo le aggiunte; le decisioni E1 non si toccano.
4. **Kappa entità** sull'universo completo (GLiNER + aggiunte) → Cancello 3 entità.
5. **Arbitraggio entità**, solo dopo il kappa → inventario delle entità congelato.
6. **R1 – Relazioni.** Per ogni coppia di entità nella stessa unità di evidenza: PRESENT/ABSENT; se PRESENT anche soggetto, predicato, oggetto, status (ASSERTED/HEDGED/NEGATED) ed evidenza.
7. **Kappa relazioni**, sulla sola decisione PRESENT/ABSENT → Cancello 3 relazioni.
8. **Arbitraggio relazioni** → gold set del report congelato.

Per controllare il formato dei file e calcolare il kappa usa lo script `validate_annotatoreA.py` (modi `e1`, `e2`, `r1`, `compare`), già nel repository.

**Campagna sui report restanti — passo per passo**

1. **Lotti di 5–6 report.** Prepara i pacchetti E1 (testo, candidati, file di annotazione, linee guida) con la stessa struttura del pilot.
2. Mandi il lotto ad A e B, ricevi i file, controlli il formato con lo script.
3. Costruisci i pacchetti E2 e li rimandi. Ricevi, controlli.
4. Calcoli il kappa entità **del lotto** e quello **cumulativo**. Se il lotto scende sotto 0,70, fermati: guarda i disaccordi per tipo prima di mandare il lotto successivo. Le decisioni già prese non si cambiano.
5. Arbitraggio entità, poi pacchetti R1, poi kappa relazioni e arbitraggio, come nel pilot.
6. A fine campagna: gold set in `/gold`, con un README che riporta protocollo, modelli e versioni, kappa per fase e per report.

**Cosa conservare per la tesi**
- kappa per fase (E2, R1) per report e pooled;
- i disaccordi classificati per tipo. Nel pilot ne sono già emersi due: nomi di software comuni (Windows, .NET, Excel: tool nominato o concetto generico?) e voci di elenchi;
- le motivazioni degli annotatori, ricevute dopo l'arbitraggio;
- tempi e costi della campagna.

> **⛔ CANCELLO 3 (v2).** Kappa ≥ 0,70, **separatamente** per le entità (pooled, dopo E2) e per le relazioni (pooled, dopo R1). Sotto: rivedere le guidelines e ri-annotare un sottoinsieme **prima** di proseguire, senza cambiare le decisioni dopo aver visto quelle dell'altro annotatore. Un gold set debole invalida tutto ciò che viene dopo. *Con predicati liberi l'accordo sulle relazioni sarà più basso: è un risultato da riportare, non un fallimento. Se le relazioni non passano, la prima cosa da guardare sono gli elenchi strutturati del tipo "etichetta: valore", che le linee guida R1 non trattano in modo esplicito.*

### 4b — Canonicalizzazione dei predicati

**A cosa serve, in una frase.** Fare in modo che nel grafo la stessa relazione abbia un solo nome. Se un report dice "APT28 uses X-Agent" e un altro "APT28 deployed X-Agent", vogliamo un solo arco `uses`. Senza questo, le query del Cancello 6 ("cosa usa APT28?") trovano solo una parte delle risposte, e l'ablation A2 non ha niente da misurare.

#### Cosa è successo nella v1 (da riportare in tesi)

La v1 seguiva la ricetta originale: embedding di tutti i predicati distinti, HDBSCAN con raffinamento agglomerativo, naming dei cluster con GPT-4.1 mini. Risultato:

| Misura | Valore |
|---|---|
| "Predicati" in ingresso | 33.046, di cui **12.690 relazioni tra entità** e **20.356 argomenti di evento** |
| Predicati finiti nel rumore di HDBSCAN | 23.422 (71%) |
| Unità dopo la revisione | 29.654, di cui 27.864 singole; il gruppo più grande ha 11 membri |
| Compression ratio | **1,11×** |
| Proposte di fusione revisionate | 35 su 1.814: 20 respinte, 6 sospese, 9 candidate |

**L'esempio guida del piano non passa**: `uses`, `used`, `deploys`, `deployed`, `leverages`, `utilizes`, `employs`, `makes use of` restano 11 unità diverse; `targets`, `targeted`, `target`, `Target` restano separati, perché non c'è neppure il passaggio alle minuscole.

**Le cause:**
1. manca la normalizzazione lessicale prima degli embedding (minuscole, ausiliari, lemma);
2. su frasi di due o tre parole HDBSCAN non trova zone dense e lascia quasi tutto nel rumore;
3. il conteggio mescola predicati veri e argomenti di evento, che sono frasi nominali;
4. l'LLM ha dato un nome a gruppi già formati, alcuni formati male: le fusioni respinte sono sovra-generalizzazioni tipo CESI ("hosted on/by/as", "connect to" insieme a "attempted to connect to").

**Come presentarlo in tesi:** come **risultato negativo** che motiva la v2. Il clustering per embedding su predicati liberi lascia fuori la maggior parte dei predicati, e le poche fusioni che fa tendono alla sovra-generalizzazione. È proprio il problema che EDC risolve facendo *definire* prima di *raggruppare*.

#### 4b v2 — Cosa fare, passo per passo (massimo 3 giorni di lavoro, più l'annotazione)

**L'obiettivo** è un layer 2 che funzioni sui predicati che contano, con una precisione misurata. **Non** un registro perfetto di tutti i 12.690 predicati.

**Ambito:** solo le **relazioni tra entità**. Gli argomenti di evento si rimandano alla settimana 9.

**Passo 0 — Esporta i conteggi (mezz'ora).**
Da Neo4j esporta `predicate_counts.csv` con una riga per predicato raw e queste colonne:
- `predicate_raw`;
- `n_assertions`: quanti archi del grafo usano quel predicato;
- `n_reports`: in quanti report compare;
- tre `assertion_id` di esempio, ciascuno con la frase sorgente.

Senza `n_assertions` non puoi fare il passo 2 né la metrica pesata.

**Passo 1 — Normalizzazione deterministica (solo codice, niente LLM).**
Per ogni predicato:
1. minuscole e spazi uniformati;
2. ausiliari tolti: is, are, was, were, be, been, being, has, have, had, will;
3. verbo ridotto al lemma con spaCy (`en_core_web_sm`), **tenendo la preposizione**: "connected to" → `connect to`, "targeted" → `target`;
4. modalità estratta come attributo: `modality = attempted` per "attempted to", "tried to", "try to"; `status = hedged` per "may", "might", "could", "likely", "possibly", "believed to", "suspected", "reportedly"; `polarity = negated` per "not", "never", "no longer";
5. passivo riconosciuto (forma di *essere* + participio: "is hosted on", "was dropped by") e marcato con `direction = inverse`. Quando scriverai nel grafo, soggetto e oggetto si scambiano.

Output: `predicate_normalized.csv` con le colonne `predicate_raw, norm_key, lemma, preposition, modality, status, polarity, direction`.

**Controllo a mano obbligatorio** prima di andare avanti:
- `uses`, `used`, `has used`, `are using`, `may have used` → tutti nella chiave `use` (l'ultimo con `status = hedged`);
- `targets`, `targeted`, `target`, `Target`, `is targeting` → tutti nella chiave `target`;
- `is hosted on` → chiave `host on` con `direction = inverse`.
Se uno di questi fallisce, correggi il codice prima di proseguire.

**Passo 2 — Scegli la testa della distribuzione.**
1. Somma `n_assertions` per `norm_key`.
2. Ordina dalla chiave più frequente.
3. Calcola la copertura cumulativa: quota di archi coperti dalle prime *k* chiavi.
4. Prendi le chiavi che coprono l'**85% degli archi**, con un tetto di circa **400 chiavi**.
5. Il resto è la **coda**: resta com'è, una chiave per unità.

Riporta la **curva di copertura** (asse x: numero di chiavi, asse y: % di archi): è una figura da tesi.

**Passo 3 — Definisci (la "D" di EDC).**
Per ogni chiave della testa, chiama l'LLM con la chiave e le tre frasi di esempio. Output strutturato (Pydantic), temperatura 0:
- `definition`: una riga in inglese;
- `subject_role`: il tipo di cosa che sta tipicamente a sinistra ("threat actor or malware");
- `object_role`: il tipo di cosa che sta tipicamente a destra ("tool or malware").

Output: `definitions.csv`. Controlla a mano 20 definizioni a caso: se sono vaghe ("relazione tra due entità"), migliora il prompt prima del passo 4.

**Passo 4 — Canonicalizza (la "C" di EDC).**
1. Procedi **in ordine di frequenza**: le chiavi più comuni diventano canoniche per prime e le altre si agganciano a loro.
2. Per ogni chiave calcola l'embedding della **definizione** (non della stringa) e trova le 5 definizioni canoniche già esistenti più vicine.
3. Dai all'LLM la definizione della chiave e quelle 5 candidate. Deve scegliere: agganciare la chiave a un canonico esistente, oppure crearne uno nuovo.

Regole da mettere nel prompt:
- nome canonico breve, in inglese, in snake_case: `uses`, `targets`, `exploits`, `communicates_with`, `hosts`, `drops`, `downloads`, `attributed_to`, `alias_of`;
- **non** si fondono due chiavi se cambiano `subject_role` o `object_role`, o se cambia la direzione;
- modalità, incertezza, negazione e tempo verbale **non** sono motivi per separare: sono già attributi (passo 1).

Output:
- `canonical_register_v2.csv`: `canonical_id, name, definition, subject_role, object_role, n_members, n_assertions_covered`;
- `raw_to_canonical_v2.csv`: `predicate_raw, norm_key, canonical_id, modality, status, polarity, direction`. Le chiavi della coda hanno come canonico la propria chiave.

**Passo 5 — Metriche** in `metrics_v2.json`, su tre livelli: (a) solo normalizzazione; (b) normalizzazione + canonicalizzazione; (c) totale rispetto ai raw. Per ciascuno:
- compression ratio sulle stringhe distinte;
- quota di archi che finiscono su un canonico con almeno 2 membri;
- numero di canonici che coprono l'80% e il 90% degli archi.

Il confronto tra (a) e (b) dice quanto contribuisce la parte deterministica e quanto quella LLM.

**Passo 6 — Campione per la valutazione.**
Prepara un pacchetto di **300 coppie di predicati raw della testa**:
- **200 coppie fuse**: due raw diversi finiti nello stesso canonico, estratti a caso;
- **100 coppie non fuse ma vicine**: raw con definizioni simili finiti su canonici diversi.

Per ogni coppia: i due predicati e una frase sorgente ciascuno. Le coppie vanno **mescolate**, e il pacchetto **non** dice se la coppia è stata fusa né quale canonico è stato scelto. Le 100 coppie non fuse servono a misurare anche le fusioni **mancate**, non solo quelle sbagliate.

**Passo 7 — Annotazione e criteri, da fissare per iscritto prima di vedere i risultati.**
Domanda per gli annotatori: *"I due predicati esprimono la stessa relazione, con gli stessi ruoli e la stessa direzione, a prescindere da tempo, modalità e incertezza?"* Risposta: `SAME` o `DIFFERENT`.

| Ruolo | Chi |
|---|---|
| Annotatore A | Il relatore con Claude |
| Annotatore B | Tu, oppure un modello **non OpenAI** (le fusioni le propone GPT-4.1 mini: un GPT tenderebbe a darle per buone) |
| Arbitro | Tu, solo sui disaccordi e dopo il kappa |

Criteri:
- kappa A–B ≥ 0,70;
- **precisione delle fusioni ≥ 0,85** = quota di SAME tra le 200 coppie fuse, riportata con l'intervallo di confidenza al 95%;
- **tasso di fusioni mancate** = quota di SAME tra le 100 coppie non fuse, riportata senza soglia.

Se la precisione è sotto 0,85: rifai il passo 4 **una sola volta** e solo sui canonici con errori, poi chiudi comunque e riporta entrambi i numeri.

**Cosa NON fare nella v2:** stati di approvazione, firme, freeze, manifest di hash. Bastano i file sopra, la config e il seed in Git (regola di semplicità, §0.10).

**Tempi:** giorno 1 passi 0–2; giorno 2 passi 3–5; giorno 3 passo 6. L'annotazione (1–2 ore per annotatore) si fa durante la settimana 5.

**Deliverable della settimana 4:** gold set annotato + report IAA (kappa entità e relazioni); `canonical_register_v2.csv` e `raw_to_canonical_v2.csv`; `metrics_v2.json` con compressione distinta e pesata e precisione delle fusioni; un report di una pagina sulla 4b che include il risultato negativo della v1.

**Letture:** CESI — arXiv:1902.00172 (abstract e metodo, 30 min); EDC §4 sulla canonicalizzazione.

---

## Settimana 5 — Prima valutazione dell'estrazione e baseline

**Obiettivo:** sapere dove si è, con numeri.

**Quando si fa.** L'harness (passi 1–3) si sviluppa e si prova **subito sui 3 report del pilot**, in parallelo alla campagna di annotazione. I numeri ufficiali e il Cancello 4 si calcolano solo sul gold set completo.

**Attività, passo per passo**

**Passo 1 — Scrivi le regole del confronto prima di scrivere il codice.**
Crea `docs/eval_spec.md` con le definizioni del passo 2 e fai il commit **prima** di calcolare qualsiasi numero. Cambiare i criteri dopo aver visto i risultati invalida la valutazione.

**Passo 2 — Le definizioni.**
Per ogni report hai due cose da confrontare:
- il **gold**: le mention congelate (span con offset) e le relazioni PRESENT, ciascuna con soggetto, predicato, oggetto, status ed evidenza;
- la **predizione**: le mention e le asserzioni della tua estrazione, con offset assoluti nel report.

*a) Entità (mention).*
- **Exact:** stesso inizio e stessa fine dello span.
- **Partial:** gli span si sovrappongono di almeno un carattere.

L'abbinamento è **uno a uno**: ogni mention gold si abbina al massimo a una predetta, scegliendo la sovrapposizione maggiore. Una mention predetta senza offset valido conta come falso positivo.

*b) Relazioni (triple).* Una tripla predetta (s, p, o) si abbina a una relazione gold se:

| Criterio | Soggetto e oggetto | Direzione | Predicato |
|---|---|---|---|
| **Exact** | span identici agli endpoint gold | ignorata | stessa chiave normalizzata (4b v2, passo 1) |
| **Partial** | span sovrapposti agli endpoint gold | ignorata | stessa chiave normalizzata **oppure** stesso canonico (4b v2) **oppure** almeno un lemma di contenuto in comune |
| **Strict** (nostro adattamento, §6) | span identici | corretta: soggetto con soggetto, tenendo conto di `direction = inverse` | **stesso canonico** (4b v2) |

Per il predicato del gold usa la stessa normalizzazione e lo stesso mapping canonico che usi per il predicato estratto.

*c) Rilevamento delle coppie.* Come *partial*, ma **senza** guardare il predicato. Dice se l'estrattore trova le coppie giuste, indipendentemente da come chiama la relazione. È il numero direttamente confrontabile con la decisione PRESENT/ABSENT di R1.

*d) Status.* Le relazioni gold NEGATED restano nel gold. Riporta a parte quante triple predette cadono su una relazione negata: sono casi in cui l'estrattore afferma qualcosa che il testo nega.

**Passo 3 — Implementa l'harness** (2 giorni). Input: cartella del gold, JSONL delle predizioni. Output: P/R/F1 per report e pooled, per entità (exact, partial), triple (exact, partial, strict) e coppie, più un CSV con ogni abbinamento e ogni errore. **Testalo** su 2–3 casi costruiti a mano, di cui conosci il risultato, prima di usarlo sui dati veri.

**Passo 4 — Valuta la tua estrazione** sul gold set completo.

**Passo 5 — Baseline** sugli stessi report:
- **Neo4j GraphRAG** con `schema="FREE"`;
- **LlamaIndex** `DynamicLLMPathExtractor`;
- *(opzionale, se il tempo lo permette)* **LightRAG**.

Le baseline non danno offset: per ottenerli cerca il testo della mention nel report (nel chunk da cui viene, prima occorrenza) e scrivi in `eval_spec.md` che hai fatto così.

**Passo 6 — Analisi di sensibilità sul gold** (nuova nella v2). Ricalcola l'F1 partial delle triple usando come riferimento:
1. il gold arbitrato (numero ufficiale);
2. le sole etichette dell'annotatore A, prima dell'arbitraggio;
3. le sole etichette dell'annotatore B, prima dell'arbitraggio.

Se il risultato contro B è nettamente più alto che contro A, è il segnale che B, della stessa famiglia dell'estrattore, lo favorisce. Riporta i tre numeri in tesi: il bias è misurato invece che ignorato.

**Passo 7 — Analisi degli errori.** Prendi 50 falsi positivi e 50 falsi negativi a caso e classificali: span sbagliato, predicato troppo generico, relazione inventata, relazione mancata, errore del gold. Servono per decidere cosa correggere se il Cancello 4 non passa.

**Deliverable:** `docs/eval_spec.md` (con commit precedente ai risultati); harness con test; tabella P/R/F1 (entità ×2 criteri, triple ×3 criteri, coppie) propria pipeline vs baseline; analisi di sensibilità; analisi degli errori.

> **⛔ CANCELLO 4 (fine settimana 5) — il più importante.** **F1 partial sulle triple ≥ 0,75**, pooled sul gold set arbitrato. Sotto questa soglia il problema è nei prompt o nel chunking, **non** nell'entity resolution: si torna a iterare sull'estrazione, guidati dall'analisi degli errori del passo 7. *Costruire entity resolution su un estrattore debole è tempo perso: la ER può solo consolidare ciò che l'estrazione ha trovato, non recuperare ciò che ha perso.*

**Letture:** EDC §5 (criteri di valutazione); documentazione Neo4j GraphRAG (pipeline e `schema="FREE"`).

---

## Settimane 6–8 — Entity resolution cross-report *(il cuore della tesi)*

Tre settimane, la fase più densa.

### Settimana 6 — Costruzione della cascade

1. **Gold set di ER**: 400–600 coppie (ridotto rispetto alle 600–1.000 ideali, per stare nei tempi), includendo **hard negatives** — coppie molto simili come stringa ma appartenenti a entità diverse, prese dai casi trappola della settimana 1. **Annotazione con lo stesso protocollo della 4a** (§0.7): A e B di famiglie diverse, arbitro tu, kappa ≥ 0,70. In più: nessuno dei due annotatori deve essere della stessa famiglia del modello che userai come giudice nello stadio 6 della cascade. Prepara le coppie in modo che gli annotatori non vedano punteggi né decisioni del sistema.
2. Implementare gli stadi 1–3 della cascade (blocking, string similarity, embedding).
3. **Guard IoC**: due CVE, hash o IP diversi non si fondono mai. Test di regressione dedicato.
4. Prima misura: pairwise P/R/F1.

### Settimana 7 — Contesto, tempo, adjudication

1. Stadio 4 — **graph-context similarity**: overlap di vicini, TTP, target, infrastruttura.
2. Stadio 5 — **compatibilità temporale**.
3. Stadio 6 — **LLM adjudication** sui top candidate, con evidenze affiancate. Il prompt deve permettere di **spezzare** il cluster.
4. Stadio 7 — scrittura di `SAME_AS` / `POSSIBLY_SAME_AS` / `DISTINCT_FROM` con score e versione.

### Settimana 8 — Valutazione e calibrazione

1. Metriche complete: pairwise, **B³**, **MUC**, **CEAF**, purity, NMI/ARI.
2. **Sweep della soglia** e **curva over-merge vs under-merge**.
3. **Ablation A3**: solo stringa → +embedding → +graph-context → +LLM adjudication.
4. **Cross-report linking rate** contro HiP/Malpedia/MITRE (usando la fonte held-out decisa nella settimana 1).
5. Analisi qualitativa degli errori: casi in cui il giudice spezza correttamente, casi in cui sbaglia. Servono per la discussione in tesi.

**Deliverable:** modulo di ER valutato; tabella comparativa completa; curva di calibrazione; analisi degli errori.

> **⛔ CANCELLO 5 (fine settimana 8).** Il resolver deve battere in modo apprezzabile (a) l'exact-match di GraphRAG e (b) il resolver built-in di Neo4j GraphRAG **sui link cross-report**. Se non lo fa: **non riscrivere il resolver da capo** — riformulare il contributo spostandolo sul benchmark e sull'analisi comparativa, che restano pubblicabili in autonomia. Questa è la decisione strategica del progetto e va presa qui, non a fine tesi.

**Letture:** APT-ClaritySet arXiv:2512.15039 §IV (regole di normalizzazione); HiP arXiv:2512.00857 (costruzione dei cluster e uso dei pesi); arXiv:2509.06855 §D.2.2 (clustering ibrido + adjudication LLM — la descrizione implementativa più chiara disponibile).

---

## Settimana 9 — Schema emergente e grafo canonico

**Obiettivo:** completare i layer 2 e 3.

**Attività**

1. Clustering e concettualizzazione dei **tipi di entità** emersi (finora si erano canonicalizzati solo i predicati). **Usa lo stesso metodo della 4b v2**, non quello della v1: normalizzazione deterministica, testa della distribuzione, definizione con LLM, canonicalizzazione in ordine di frequenza, valutazione su un campione.
   - **Argomenti di evento.** Le 20.356 frasi separate nella 4b ("command output", "targeted directories"…) si trattano qui con lo stesso metodo: sono ruoli e tipi di evento, non predicati. Se il tempo non basta, si limitano alla testa della distribuzione e lo si dichiara.
2. **Stabilità dello schema**: quanti tipi emergono; come varia il numero al variare del sottoinsieme di corpus (bootstrap su 3 sottoinsiemi).
3. **Allineamento semantico** con un'ontologia esterna — misura stile AutoSchemaKG. *Qui, e solo qui, STIX/ATT&CK rientrano: come metro, non come schema.* AutoSchemaKG riporta 92% di allineamento con schemi costruiti da esperti senza intervento manuale: è il termine di paragone.
4. Costruzione del layer 3: `CanonicalEntity`, `RESOLVES_TO`, e la separazione **`OBSERVED_RELATION` / `INFERRED_RELATION`**.
5. Statistiche di qualità del grafo: duplicate rate, nodi isolati, unsupported edges, connettività.

**Deliverable:** grafo canonico completo; statistiche dello schema indotto; misura di allineamento.

**Letture:** AutoSchemaKG arXiv:2505.23628 §3 (conceptualization) — anche solo per replicare la metrica di allineamento.

---

## Settimana 10 — Discovery e retrieval

**Obiettivo:** il layer 4 e la dimostrazione di utilità.

**Attività**

1. **Leiden** su `igraph`/`leidenalg`; ispezione delle community — corrispondono a campagne o famiglie di attori riconoscibili?
2. **Correlazione fra campagne**: dato un report, recuperare i correlati. Valutare con Precision@k, Recall@k, MAP, MRR su 50 coppie annotate.
3. Retrieval ibrido in Neo4j: indice vettoriale + full-text.
4. Set di **20 query di prova**, di cui almeno 5 multi-hop cross-report.
5. *(Opzionale)* export a posteriori verso STIX 2.1 come **vista**, da presentare come dimostrazione di interoperabilità — chiarendo in tesi che non è lo schema.

**Deliverable:** community; motore di correlazione valutato; interfaccia di query.

> **⛔ CANCELLO 6.** Il grafo risponde correttamente alle 20 query, incluse le 5 multi-hop cross-report. Queste sono la dimostrazione visibile che l'obiettivo della tesi è raggiunto: **vanno in demo alla discussione**.

---

## Settimana 11 — Ablation e QA

**Attività**

1. Set di QA: 60–80 domande (ridotto dalle 80–120 ideali) suddivise in *exact*, *local multi-hop*, *cross-report*, *global*, *temporal*.
2. Confronto retrieval: vector RAG puro vs grafo locale vs ibrido.
3. **Ablation A1** (closed vs open schema), **A2** (con/senza canonicalizzazione), **A4** (cloud vs open-weight vs GLiNER). A3 è già fatta. Per A2 usa **tre** configurazioni: senza canonicalizzazione, solo normalizzazione deterministica (4b v2 passo 1), normalizzazione + canonicalizzazione EDC (4b v2 passo 4). La v1 si cita come risultato negativo, non come configurazione.
4. Valutazione delle risposte con gli evaluator di Azure AI Foundry (groundedness, relevance, coherence) + **validazione del giudice contro il gold set umano**, riportando la percentuale di accordo.
5. Metriche operative: token/report, latenza, costo, failed extraction ratio.

**Deliverable:** tutte le tabelle e figure della tesi.

---

## Settimane 12–13 — Scrittura e rilascio

- **Settimana 12:** stesura. Struttura consigliata: introduzione e research question · stato dell'arte · architettura a quattro layer · entity resolution (capitolo più lungo) · metodologia di valutazione · risultati e ablation · discussione dei limiti · conclusioni.
- **Settimana 13:** repository pubblico (codice, gold set, configurazioni, seed), README riproducibile, preparazione della discussione con la demo delle query multi-hop. Se i risultati della settimana 8 reggono: bozza del paper.

**Da scrivere esplicitamente nei limiti** — anticipare le obiezioni è più forte che subirle:
- i numeri dei diversi paper non sono confrontabili fra loro (il SoK USENIX lo afferma esplicitamente);
- i sistemi schema-guided partono avvantaggiati sul criterio *strict*;
- il gold set è piccolo (25 report, o il numero effettivo raggiunto) ed è annotato da **due modelli linguistici con arbitro umano**: il kappa è un accordo tra modelli; il vincolo "nessuna conoscenza esterna" non si può garantire per un LLM; nel pilot l'annotatore B è della stessa famiglia dell'estrattore (riportare l'analisi di sensibilità della settimana 5);
- l'universo dei candidati è proposto da GLiNER, che è anche una baseline: la sua recall sul gold set dipende dalle sole mention aggiunte in E1/E2 e va letta con cautela;
- la prima canonicalizzazione dei predicati (4b v1) ha dato un risultato negativo, riportato come tale;
- i dataset di alias registrano il reporting pubblico, non verità accertate;
- alcune cifre di costo citate provengono da blog e preprint e sono indicative.

---

## 7. Rischi e mitigazioni

| Rischio | Mitigazione |
|---|---|
| **Il gold set richiede più tempo del previsto** | Candidati da GLiNER; annotatori LLM con procedura e script già pronti; campagna a lotti di 5–6 report; minimo accettabile 12 report, da concordare con il relatore |
| **Batch Azure parzialmente completati senza errore** | Batch da ~200 righe, `custom_id`, verifica conteggio, retry idempotente |
| **Esplosione dei predicati** | È attesa: la canonicalizzazione è progettata per questo. Normalizzazione deterministica prima di tutto, lavoro sulla testa della distribuzione, modalità come attributi (4b v2). Riportare il compression ratio distinto **e** pesato, con la precisione delle fusioni |
| **Annotatori LLM che "la pensano come" il sistema** | Famiglie diverse tra annotatori, estrattore e giudice; arbitro umano; analisi di sensibilità A-only / B-only (settimana 5) |
| **Burocrazia del dato** (stati, firme, freeze) che consuma tempo | Regola di semplicità §0.10: file versionati in Git, un JSON di metriche, config e seed |
| **Over-merging catastrofico su IoC** | Guard fin dalla prima versione + test di regressione dai casi trappola della settimana 1 |
| **Ontology drift** | Versioning dei cluster di schema; ispezione manuale a ogni rebuild |
| **Relazioni allucinate** | Separazione `OBSERVED`/`INFERRED` sempre attiva; unsupported edge rate misurato |
| **Costi fuori controllo** | Dev set congelato di 50 report; cache su hash del chunk; rebuild completi solo ai cancelli; modelli diversi per estrazione e adjudication |
| **Bias del giudice LLM** | Validazione contro gold umano; modello giudice fisso; mai unica evidenza |
| **La tesi sembra un "confronto fra framework"** | Il contributo è il **metodo di consolidamento e la sua valutazione**, non l'integrazione di librerie. Tenerlo al centro di ogni capitolo |
| **Slittamento oltre i 3 mesi** | Priorità in caso di ritardo: tagliare prima il layer 2 avanzato e le ablation opzionali. **Mai** tagliare le settimane 6–8 |

---

## 8. Dove sta il contributo pubblicabile

In ordine di solidità:

1. **Entity resolution cross-documento provenance-aware su schema emergente nel dominio CTI**, con decisioni reversibili e tipizzate e valutazione con metriche di coreference standard. Nessun sistema esistente lo fa: GraphRAG usa exact matching, CTINexus risolve solo intra-report, CTIKG usa un merger euristico non valutato separatamente.
2. **Un benchmark cross-report riproducibile** (corpus + gold set alias derivato da HiP/Malpedia/MITRE con regola di non-contaminazione + harness), che risponde direttamente alla critica di incomparabilità del SoK USENIX 2025.
3. **EDC esteso a tre dimensioni** — canonicalizzazione di relazioni, entity type ed event type — laddove l'implementazione pubblica copre soprattutto le relazioni.
4. **La metrica di *cross-report linking rate*** come misura di dominio standardizzabile.
5. **L'analisi asimmetrica over-merge / under-merge** per la sicurezza, mai quantificata prima.

---

## 9. Bibliografia essenziale

**Da leggere per intero**
- SoK: Automated TTP Extraction from CTI Reports — Are We There Yet? — USENIX Security 2025, pp. 4621–4641 · artefatto: Zenodo 15608556
- EDC: Extract, Define, Canonicalize — arXiv:2404.03868 · EMNLP 2024 · aclanthology.org/2024.emnlp-main.548
- CTINexus — arXiv:2410.21060 · IEEE EuroS&P 2025 · ctinexus.github.io · codice MIT: github.com/peng-gao-lab/CTINexus

**Da leggere a sezioni**
- AutoSchemaKG — arXiv:2505.23628 · ACL 2026 · github.com/HKUST-KnowComp/AutoSchemaKG
- CTIKG — COLM 2024 · openreview.net/forum?id=DOMP5AgwQz · github.com/ctikgresearch/GTIKGResearch
- GraphRAG (Edge et al.) — microsoft.github.io/graphrag · github.com/microsoft/graphrag
- HiP: Hesperus is Phosphorus — arXiv:2512.00857
- APT-ClaritySet — arXiv:2512.15039
- Anchor (KG schema-agnostic per CTI) — arXiv:2606.01208
- LightRAG — EMNLP 2025
- Graphiti / Zep — arXiv:2501.13956
- CESI — arXiv:1902.00172
- GraphEval — arXiv:2407.10793
- CTIBench — NeurIPS 2024 · github.com/maveryn/cti-bench
- GLiNER — arXiv:2311.08526 · NAACL 2024 · github.com/urchade/GLiNER
- Clustering ibrido + adjudication LLM — arXiv:2509.06855 §D.2.2
- The CTI Echo Chamber — arXiv:2602.17458
- GraphRAG-Bench — graphrag-bench.github.io
- LLM-empowered KG construction: a survey — arXiv:2510.20345

**Documentazione**
- Azure OpenAI Structured Outputs · Global Batch · Azure AI Foundry evaluators — learn.microsoft.com
- Neo4j GraphRAG Python · LlamaIndex PropertyGraphIndex · LangChain LLMGraphTransformer
- MITRE ATT&CK Groups · Malpedia · ETDA Threat Group Cards · MISP Galaxy
- iocsearcher · iocextract

---

## 10. Appendice A — La pipeline su un esempio concreto

*Questa appendice segue un singolo paragrafo attraverso tutti i layer. Serve a rendere tangibile ciò che le sezioni precedenti descrivono in astratto. Torna qui ogni volta che una fase del piano non ti è chiara.*

### Input — due frammenti da due report diversi

**Report A** (vendor: Mandiant, marzo 2024):
> *"APT28 has been observed deploying the HeadLace backdoor against European government entities, exploiting CVE-2023-38831 for initial code execution."*

**Report B** (vendor: Microsoft, maggio 2024):
> *"Forest Blizzard continued to leverage HEADLACE malware in campaigns targeting government organizations in Europe. The actor's infrastructure included the domain evil-c2[.]com."*

Un lettore umano capisce immediatamente che si parla dello stesso gruppo. Un sistema basato su corrispondenza di stringhe no.

### Passo 0 — Estrazione deterministica degli IoC (settimana 1)

Prima di qualunque LLM, `iocsearcher` estrae:
```
Report A: CVE-2023-38831   [tipo: cve, offset 118-132]
Report B: evil-c2.com      [tipo: domain, offset 156-169, refanged da "evil-c2[.]com"]
```
Perché prima: è deterministico, garantisce il recall al 100% su questi elementi (l'LLM potrebbe dimenticarne), e risparmia token.

### Passo 1 — Estrazione aperta con LLM (settimana 2)

Nessun tipo predefinito. Il modello sceglie sia i tipi sia i predicati:

```json
// Report A
{"mentions": [
  {"surface":"APT28","start":0,"end":5,"emergent_type":"threat group",
   "description":"gruppo di attaccanti osservato distribuire backdoor contro enti governativi europei"},
  {"surface":"HeadLace","start":32,"end":40,"emergent_type":"backdoor",
   "description":"backdoor distribuito da APT28"},
  {"surface":"CVE-2023-38831","start":118,"end":132,"emergent_type":"vulnerability"}],
 "assertions": [
  {"subject_idx":0,"predicate":"deploys","object_idx":1,
   "evidence_sentence":"APT28 has been observed deploying the HeadLace backdoor...","confidence":0.95},
  {"subject_idx":0,"predicate":"exploits","object_idx":2, "...":"..."}]}

// Report B
{"mentions": [
  {"surface":"Forest Blizzard","start":0,"end":15,"emergent_type":"threat actor",
   "description":"attore che usa malware HEADLACE contro organizzazioni governative in Europa"},
  {"surface":"HEADLACE","start":41,"end":49,"emergent_type":"malware", "...":"..."}],
 "assertions": [
  {"subject_idx":0,"predicate":"leverages","object_idx":1, "...":"..."}]}
```

**Osserva già i tre problemi che i layer successivi devono risolvere:**
- stesso concetto, tipi diversi: `threat group` vs `threat actor`; `backdoor` vs `malware`;
- stesso concetto, predicati diversi: `deploys` vs `leverages`;
- stessa entità, nomi diversi: `APT28` vs `Forest Blizzard`.

Nota anche il campo `description`: non serve all'estrazione, serve **all'entity resolution**. È il contesto su cui calcolerai gli embedding nella settimana 6. Chiederlo qui costa pochi token e ti salva dopo.

### Passo 2 — Evidence graph, immutabile (settimana 3)

```cypher
(:Report {id:"A", vendor:"Mandiant", date:"2024-03"})
  -[:HAS_CHUNK]->(:Chunk {id:"A#1"})
  -[:HAS_MENTION]->(:EntityMention {surface:"APT28", type:"threat group",
                                    start:0, end:5, model:"...", prompt_v:"v3"})
(m_apt28)-[:ASSERTS {predicate:"deploys", confidence:0.95}]->(m_headlace)
(m_apt28)-[:EVIDENCED_BY]->(:EvidenceSpan {text:"APT28 has been observed deploying..."})
```

Quattro mention distinte per due entità reali. **È corretto così**: questo layer registra cosa dice il testo, non cosa esiste nel mondo. Non si tocca più.

Query di verifica del Cancello 2 — deve restituire zero righe:
```cypher
MATCH ()-[a:ASSERTS]->() WHERE NOT EXISTS {(a)-[:EVIDENCED_BY]->()} RETURN count(*)
```

### Passo 3 — Canonicalizzazione dei predicati (settimana 4)

*(Riscritto nella v2. La versione 1 immaginava 847 predicati distinti; sul corpus reale le relazioni tra entità sono 12.690, con una coda lunghissima di predicati usati una volta sola.)*

**3a — Normalizzazione deterministica.** Prima di qualsiasi embedding:

```
"deploying"                 → chiave "deploy"
"has been deploying"        → chiave "deploy"            (ausiliari tolti)
"leverage" / "leverages"    → chiave "leverage"
"attempted to connect to"   → chiave "connect to",  modality = attempted
"may have used"             → chiave "use",         status   = hedged
"is hosted on"              → chiave "host on",     direction = inverse
```

**3b — Definisci, poi canonicalizza (EDC).** Per le chiavi più frequenti l'LLM scrive una definizione, poi le chiavi con la stessa definizione si uniscono:

```
uses     ← {use, leverage, deploy, employ, utilize, make use of}
           def: "subject (actor or malware) employs object (tool or malware) to carry out activity"
exploits ← {exploit, abuse, take advantage of, weaponize}
           def: "subject takes advantage of object (vulnerability or software flaw)"
```

**3c — Le misure da mettere in tesi.**
- Compression ratio sulle stringhe distinte (sarà moderato per via della coda);
- **quota di archi** del grafo che finiscono su un predicato canonico condiviso, e quanti canonici coprono l'80% e il 90% degli archi;
- **precisione delle fusioni** su un campione annotato (obiettivo ≥ 0,85).

Controllo manuale obbligatorio: `exploits` e `patches` **non** devono finire nello stesso canonico (ruoli diversi). Né `hosted on` con `hosted by` se cambia chi ospita chi. È la sovra-generalizzazione tipo CESI di cui parla EDC.

### Passo 4 — Entity resolution cross-report (settimane 6–8)

La coppia `APT28` / `Forest Blizzard` attraversa la cascade:

| Stadio | Esito | Note |
|---|---|---|
| 1. Blocking | ✓ passa | `threat group` e `threat actor` sono tipi compatibili dopo la canonicalizzazione dei tipi |
| 2. String similarity | ✗ 0.08 | Nessuna somiglianza lessicale. *Con l'opzione A (nessuna lista in input) questo stadio non aiuta: è il caso difficile che rende interessante il resto* |
| 3. Embedding delle description | ~0.71 | "gruppo che distribuisce backdoor contro enti governativi europei" vs "attore che usa malware contro organizzazioni governative in Europa" — semanticamente molto vicine |
| 4. Graph context | forte | Entrambi collegati a HeadLace/HEADLACE (già risolti fra loro), entrambi a target governativi europei |
| 5. Compatibilità temporale | ✓ | marzo e maggio 2024, compatibili |
| 6. LLM adjudication | **SAME_AS 0.89** | Le due description e le frasi di evidenza vengono passate affiancate al modello, che conferma |
| 7. Scrittura | `SAME_AS` versionato | Reversibile |

Contro-esempio che la guard deve bloccare — `CVE-2023-38831` vs `CVE-2023-38832`: similarità stringa 0.97, altissima. **La guard IoC impedisce categoricamente il merge**: gli identificatori tecnici si confrontano solo per uguaglianza esatta dopo normalizzazione. Questo caso va nel test di regressione fin dalla settimana 1.

### Passo 5 — Grafo canonico (settimana 9)

```cypher
(:CanonicalEntity {id:"ce_001", canonical_name:"APT28",
                   aliases:["APT28","Forest Blizzard"],
                   source_reports:["A","B"], n_mentions:2})
(m_apt28_A)-[:RESOLVES_TO {method:"llm_adjudication", score:0.89}]->(ce_001)
(m_forestblizzard_B)-[:RESOLVES_TO {score:0.89}]->(ce_001)

(ce_001)-[:OBSERVED_RELATION {predicate:"uses",
                              evidence:["A#1","B#1"], confidence:0.95}]->(ce_002)
```

Un nodo dove prima ce n'erano due, **senza aver perso nulla**: le mention originali esistono ancora e sono raggiungibili. E la relazione è di tipo `OBSERVED_RELATION`: proviene dal testo. Se in seguito un modulo di link prediction inferisse un collegamento non scritto in nessun report, sarebbe `INFERRED_RELATION` — tipo distinto, contato a parte.

### Passo 6 — La query che dimostra la tesi (settimana 10)

```cypher
MATCH (ce:CanonicalEntity {canonical_name:"APT28"})
      -[r:OBSERVED_RELATION]->(target)
MATCH (mention)-[:RESOLVES_TO]->(ce)
MATCH (report:Report)-[:HAS_CHUNK]->(:Chunk)-[:HAS_MENTION]->(mention)
RETURN target.canonical_name, r.predicate,
       collect(DISTINCT report.vendor) AS vendors_che_lo_riportano
```

Restituisce ciò che nessun singolo report contiene: la vista unificata su vendor diversi, con la lista delle fonti che sostengono ciascuna affermazione.

**Questa è la query da mostrare alla discussione.** Vale più di dieci slide di architettura.

### Passo 7 — Cosa misuri su questo esempio

| Livello | Domanda | Metrica |
|---|---|---|
| Estrazione | Le triple sono corrette? | P/R/F1 exact/partial/strict vs gold set |
| Grounding | Ogni arco risale a una frase? | Unsupported edge rate (target: 0) |
| Entity resolution | APT28≡Forest Blizzard è stata trovata? | Pairwise P/R/F1, B³, CEAF |
| Errori asimmetrici | Le due CVE sono rimaste separate? | False-merge rate, riportato a parte |
| Schema | La canonicalizzazione unisce le forme giuste e solo quelle? | Compression ratio distinto e pesato + precisione delle fusioni su campione |
| Cross-report | Quante entità multi-report sono unificate? | Cross-report linking rate vs fonte held-out |
| Utilità | La query sopra funziona? | Precision@k sulla correlazione |

---

## 11. Checklist di consegna

- [ ] Corpus deduplicato con statistiche e verifica cross-vendor
- [ ] Regola di non-contaminazione dichiarata per iscritto
- [ ] Evidence graph con provenance al 100%
- [ ] Gold set di estrazione (25 report, minimo 12) con kappa ≥ 0,70 su entità e su relazioni, protocollo LLM documentato
- [ ] Documentazione di GLiNER per i candidati (versione, etichette, soglia)
- [ ] 4b v2: registro canonico, compressione distinta e pesata, precisione delle fusioni ≥ 0,85 su campione annotato
- [ ] Risultato negativo della 4b v1 descritto in tesi
- [ ] Gold set di ER (400–600 coppie con hard negatives)
- [ ] `eval_spec.md` committato prima dei risultati; harness con criteri exact/partial/strict e test
- [ ] Analisi di sensibilità del gold (arbitrato vs solo A vs solo B)
- [ ] Baseline: Neo4j GraphRAG FREE, LlamaIndex, GraphRAG congelato
- [ ] Cascade di ER a 7 stadi con guard IoC
- [ ] Metriche B³/MUC/CEAF + curva over/under-merge
- [ ] Cross-report linking rate contro fonte held-out
- [ ] Schema emergente con misura di stabilità e allineamento
- [ ] Grafo canonico con separazione observed/inferred
- [ ] 20 query di prova, di cui 5 multi-hop cross-report
- [ ] Ablation A1–A4
- [ ] Metriche operative (token, latenza, costo, failure rate)
- [ ] Repository riproducibile con seed e configurazioni
- [ ] Capitolo dei limiti scritto con onestà
