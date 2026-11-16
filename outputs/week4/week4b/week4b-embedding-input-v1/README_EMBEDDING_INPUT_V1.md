# Week 4b â€” Predicate Embedding Input v1

Marker: `WEEK4B_EMBEDDING_INPUT_V1_FROZEN`

## Frozen predicate universe
- ENTITY_RELATION raw predicates: 12690
- EVENT_ARGUMENT raw predicates: 20356
- Total raw predicate universe: 33046

## Assertion occurrences represented
- ENTITY_RELATION: 32079
- EVENT_ARGUMENT: 55771
- Total: 87850

## Embedding request count
Technical normalization uses only Unicode NFKC plus whitespace cleanup.
No semantic rewriting, stemming, lemmatization, ontology mapping, or manual synonym merging is performed.

- ENTITY_RELATION embedding requests: 12689
- EVENT_ARGUMENT embedding requests: 20355
- Total actual embedding requests: 33044

The raw universe remains 33046 rows. Only 2 calls are saved because two pairs collapse under technical Unicode normalization.

## Important
Use the `embedding_requests_*.csv` files to call the embedding model.
After embedding, map vectors back to all raw predicate IDs using the `predicate_ids` column.

Keep ENTITY_RELATION and EVENT_ARGUMENT separate throughout embedding and clustering.
