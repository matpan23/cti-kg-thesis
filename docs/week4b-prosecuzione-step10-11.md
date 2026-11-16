# Week 4b â€” Nota per il diario sperimentale (12 novembre 2026)

La baseline senza consolidamento collega 33.046 predicati raw a 33.044 richieste di embedding, con 1.843 gruppi **candidati**. Le due richieste condivise corrispondono alle grafie `defines/deï¬nes` ed `exfiltrated file/exï¬ltrated file` (normalizzazione Unicode NFKC). Gli output non perdono ID raw.

Con la vista ortografica si ottengono 33.044 forme distinte: il solo ratio NFKC Ã¨ 33.046/33.044 â‰ˆ 1,0000605x. Il rapporto della baseline identitÃ  Ã¨ esattamente 1,0x. Nessuna di queste cifre Ã¨ il *compression ratio canonico* della Week 4b.

Le equivalenze LLM e i nuclei plausibili restano proposte, non fusioni validate. La mancanza di provenance certificata nel mapping impedisce di associare automaticamente tali equivalenze a asserzioni contestuali. Serve un audit **delle asserzioni** nel Layer 1, distinto dal numero di predicati raw; il Cancello 2 richiede che ciascun arco osservato risalga alla frase sorgente.

Il lavoro di clustering/LLM resta materiale diagnostico; il contributo principale della tesi Ã¨ l'entity resolution cross-documento. Nessuna nuova ricerca di iperparametri Ã¨ necessaria per consolidare la baseline.
