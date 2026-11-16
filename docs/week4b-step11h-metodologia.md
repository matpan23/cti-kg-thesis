# STEP 11H â€” Metodo e criteri di interpretazione

## Punto di partenza

La revisione dei 15 gruppi prioritari (261 membri) con LLM v2 Ã¨ una **diagnostica selezionata**: 229 `DIFFERENT`, 27 `EQUIVALENT` (15 self-match, 12 non identici), 1 `INVERSE` e 4 `UNCERTAIN`. Non esistono provenance della frase per questi 261 predicati. I 49 gruppi del pilot restano ipotesi.

Nello STEP 11G il solo post-split a cosine 0.80 ha lasciato 241 singleton su 261. Per evitare di interpretare un semplice aumento dei singleton come una vittoria, lo STEP 11H confronta **strategie differenti sul medesimo pilot**.

## Disegno sperimentale

- Il campione HDBSCAN viene selezionato in modo riproducibile con lo stesso seed e gli stessi 800 ID per universo dello STEP 11B.
- La baseline Ã¨ caricata dagli output congelati; i nuovi cluster hanno nuovi identificativi separati. Nessun cambiamento allo STEP 11B.
- Le due simulazioni post-split non raggruppano mai membri che erano in gruppi originari diversi, nÃ© aggiungono il noise originario.
- I due nuovi HDBSCAN ricalcolano PCA e gruppi sullo stesso campione, separati per universo.
- Le sentinelle `DIFFERENT` ed `EQUIVALENT` non identiche sono confrontate al rappresentante originale, con due numeri distinti: quante coppie rimangono nello stesso cluster e quante diventano separate/non raggruppate.
- Gli stati `INVERSE` e `UNCERTAIN` non sono forzati a sinonimi.

## Interpretazione

1. **Noise/singleton** elevati possono aumentare under-merge e ridurre utilitÃ  del layer 2.
2. **Co-grouping** con `DIFFERENT` Ã¨ solo una possibile fusione errata secondo LLM, non un errore verificato rispetto a un gold set.
3. **EQUIVALENT** non identici sono 12 casi ancora da controllare: non sono etichette positive affidabili per ottimizzare iperparametri.
4. **Compression ratio** finale e precisione sono sospesi fino alla canonicalizzazione sul corpus e a una valutazione indipendente.
5. Un LLM label-only non puÃ² stabilire il verso di una relazione senza argomenti, nÃ© la provenance di un'asserzione.

## Decisione di go/no-go

**Non** decidere sulla sola metrica LLM. Dopo lo STEP 11H esaminare: densitÃ  di gruppi, stabilitÃ  dei campioni, esempi qualitativi, potenziali over/under-merge. Se nessuna variante offre gruppi coerenti, cambiare rappresentazione (definizioni dei predicati in stile EDC, dove possibile) anzichÃ© aumentare indefinitamente le soglie cosine.

Questo non modifica il Layer 1, il Gold della Week 4a, gli embedding STEP10 o Neo4j.
