# Week4b V2 — export frozen assertion endpoints from Week3 Neo4j

This patch is **read-only with respect to Neo4j**.

It reads the frozen assertion IDs already selected in:

- deterministic-v2 calibration private key;
- deterministic-v2 evaluation private key;

and resolves them against the frozen Week3 `RelationAssertion` layer.

Expected Neo4j properties:

- `assertion_id`
- `report_id`
- `chunk_id`
- `local_id`
- `assertion_kind`
- `subject_surface`
- `predicate`
- `object_surface`
- `evidence_absolute_start_char`
- `evidence_absolute_end_char_exclusive`
- `evidence_text_original`

Connection uses the repository `.env`:

```text
NEO4J_URI        default bolt://localhost:7687
NEO4J_USER       default neo4j
NEO4J_PASSWORD   required
NEO4J_DATABASE   optional, default neo4j
```

## Commands

Extract at repository root.

Test:

```powershell
python src/test_week4b_v2_export_frozen_endpoints_from_neo4j.py
```

Connectivity/read-only preflight:

```powershell
python src/week4b_v2_export_frozen_endpoints_from_neo4j.py --check-only
```

Full export:

```powershell
python src/week4b_v2_export_frozen_endpoints_from_neo4j.py
```

Required success condition:

```text
found=378/378
missing=0
empty_subject=0
empty_object=0
empty_predicate=0
empty_evidence=0
wrong_assertion_kind=0
PASS ENDPOINT BRIDGE
```

Output:

```text
outputs/week4/week4b/week4b-v2-endpoint-bridge-v1/
  assertion_endpoints_frozen.csv
  endpoint_bridge_receipt.json
```

No graph writes are performed.
