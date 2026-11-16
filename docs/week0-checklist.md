# Week 0 â€” Completion checklist

Source plan objective: environment ready before the experimental clock starts.

## A. Prerequisites
- [ ] Python 3.11+ available
- [ ] Git available
- [ ] Docker Desktop/Engine running

## B. Repository
- [ ] Git repository initialized
- [ ] Required directories present: corpus, src, configs, outputs, gold, notebooks, docs
- [ ] Original corpus is treated as read-only
- [ ] Experiment config has a fixed seed

## C. Neo4j Community
- [ ] Neo4j container starts from pinned image `neo4j:2026.07.1`
- [ ] Browser opens at http://localhost:7474
- [ ] Bolt is reachable at bolt://localhost:7687
- [ ] `python src/neo4j_smoke.py` prints `NEO4J_SMOKE_OK`
- [ ] Cypher query `MATCH (n:Week0Smoke) RETURN n;` returns the smoke node

## D. Azure / Microsoft Foundry
- [ ] One Global Standard deployment exists
- [ ] One Global-Batch deployment exists
- [ ] Access to at least one open-weight model from the catalog has been verified
- [ ] Exact model/deployment names are recorded
- [ ] Secrets are stored only in `.env` and `.env` is ignored by Git

## E. Structured Outputs
- [ ] `python src/structured_output_smoke.py` prints `STRUCTURED_OUTPUT_SMOKE_OK`
- [ ] Output is parsed by Pydantic and contains exactly `nome` and `tipo`
- [ ] `tipo` remains free-form (no STIX/MITRE ontology imposed)

## F. Reproducibility
- [ ] `pip freeze > requirements-lock.txt`
- [ ] `git status` contains no `.env`
- [ ] First commit created
- [ ] Commit hash recorded in `docs/week0-result.md`

## Week 0 deliverable
Week 0 is complete only when all three are true:
1. repository initialized;
2. Neo4j reachable;
3. first structured LLM call works.
