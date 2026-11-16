# Week 0 result

Date: 24/08/2026
Git: OK
Docker: OK

## Environment
- OS: Windows11
- Python: 3.11.9
- Git: 2.47.1.windows.2
- Docker: 29.6.2, build dfc4efb
- Neo4j image: neo4j:2026.07.1

## Neo4j
- Community
- Docker
- Browser: OK
- Bolt/Python: OK
- smoke test: NEO4J_SMOKE_OK

## Azure
- modello: gpt-4.1-mini
- deployment: cti-gpt41mini-standard
- tipo: Global Standard
- quota: 100K TPM
- Structured Outputs: OK

### Embedding
- text-embedding-3-large disponibile

### Global Batch
- NON DISPONIBILE
- motivo: limitazione della sottoscrizione Azure for Students

## Structured Output smoke test
Input sentence:
`APT28 deployed the HeadLace backdoor against European government organizations.`

Parsed output:
{
  "nome": "HeadLace",
  "tipo": "malicious software (backdoor)"
}
## Open-weight:
- verificato
- Publisher: Mistral AI
- Model: mistralai-mistral-nemo-instruct-2407
- Licenza: Apache 2.0
- Visibile in Microsoft Foundry: sÃ¬
- Deployment effettuato: no
- Uso previsto: ablation A4 nelle fasi sperimentali successive

## Notes / issues encountered

## Final status
- [OK] WEEK_0_COMPLETE
