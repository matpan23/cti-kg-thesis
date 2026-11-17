# Week4b v2 — Step 5 metrics

Protocol: `week4b-v2-step5`  
Patch: `week4b-v2-step5-v1-20261117`

## Universe

- Entity-relation assertions: **32,079**
- Distinct raw predicates: **12,690**
- Effective normalized keys: **5,916**
- Validated canonical IDs: **5,770**

## Three levels

| Level | Input | Output | Compression | Reduction | Assertions on shared units | 80% coverage | 90% coverage |
|---|---:|---:|---:|---:|---:|---:|---:|
| Normalization only | 12,690 | 5,916 | 2.145x | 53.38% | 77.80% | 1,232 | 2,709 |
| Canonicalization increment | 5,916 | 5,770 | 1.025x | 2.47% | 48.00% | 1,086 | 2,563 |
| Total raw → canonical | 12,690 | 5,770 | 2.199x | 54.53% | 80.05% | 1,086 | 2,563 |

### Operationalization of "shared"

- **Normalization only:** a normalized key is shared when it contains at least 2 distinct raw predicates.
- **Canonicalization increment:** a canonical ID is shared when it contains at least 2 distinct normalized keys.
- **Total raw → canonical:** a canonical ID is shared when at least 2 distinct raw predicates map to it.

This keeps the three levels comparable without conflating deterministic normalization
with LLM canonicalization.

## Interpretation

Deterministic normalization contributes the large majority of distinct-string
compression: 12,690 → 5,916.
The validated EDC canonicalization then reduces 5,916
normalized keys to 5,770 canonical IDs. The total
raw-to-canonical compression is **2.199x**.

After the final validated mapping, **80.05%**
of assertions land on a canonical ID shared by at least two raw predicate strings.
The most frequent **1,086** canonical IDs cover at least 80%
of all assertions, and **2,563** cover at least 90%.

## QA notes

Canonical identity is `canonical_id`, not the human-readable `name`.
Duplicate canonical names are therefore warnings, not identity collisions.

Duplicate names observed: {"decrypts": ["C0078", "T_77bd1b53755b"], "maintains": ["C0157", "T_261a0ce7aa22"]}
