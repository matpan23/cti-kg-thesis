# Week 4b: metodo dello STEP 11D.3.2

Il problema precedente era un errore di schema: la tabella `review_members.csv` usa la chiave `embedding_request_id`,
non `predicate_id`. Il nuovo controllo recupera l'identitÃ  dei predicati esattamente tramite la catena:

`(universe, embedding_request_id) â†’ embedding_requests_*_v1.csv[predicate_ids] â†’ embedding_input_*_v1.csv[predicate_id]`

Il join Ã¨ esatto, con verifica della corrispondenza `embedding_text`, dell'unicitÃ  degli identificativi e delle dimensioni del set atteso (538 membri, 49 gruppi). In caso di inconsistenza si ferma senza output nuovi.

Questo ripristina **lineage verso l'input raw dei predicati**, non verso le asserzioni nei report CTI.
Un rapporto `evidence_text` non segue logicamente dal solo ID di predicato.

I 2 contesti emersi nello STEP 11D.3.1 erano **candidati diagnostici**, non legami certificati; la loro validitÃ  rimane da verificare.

Regole: nessuna similaritÃ  fuzzy, nessuna fusione, nessuna chiamata ad Azure, nessuna modifica a Gold Standard o matrici embedding.

La revisione semantica dei cluster resta separata dalla ricostruzione della provenance dei report. Le decisioni manuali sono possibili anche senza fonti certificate, ma devono essere esplicitamente marcate come *label-only* e non valgono come verifica nel contesto originale.
