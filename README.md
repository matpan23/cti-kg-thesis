# CTI Knowledge Graph Thesis â€” Starter Repository

This scaffold implements the thesis plan's **Week 0 (environment)** requirements.

## 1. Create local secrets file

PowerShell:

```powershell
Copy-Item .env.example .env
notepad .env
```

Set a strong `NEO4J_PASSWORD`. Leave Azure placeholders until the Azure deployment step.

## 2. Check prerequisites

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\check_prereqs.ps1
```

Expected final line: `PREREQUISITES_OK`.

## 3. Create Python environment

```powershell
.\scripts\bootstrap_python.ps1
```

Expected final line from the checker: `ENVIRONMENT_VERSION_CHECK_OK`.

## 4. Start Neo4j

```powershell
docker compose up -d neo4j
docker compose ps
```

Open `http://localhost:7474` and log in with:
- user: `neo4j`
- password: the value in `.env`

Then run:

```cypher
MERGE (n:Week0ManualTest {id: 'week0'})
SET n.message = 'Cypher OK'
RETURN n;
```

Now test from Python:

```powershell
.\.venv\Scripts\Activate.ps1
python src\neo4j_smoke.py
```

Expected marker: `NEO4J_SMOKE_OK`.

## 5. Configure Azure OpenAI / Microsoft Foundry

Create/record:
- one **Global Standard** deployment;
- one **Global-Batch** deployment;
- access to one **open-weight** model from the Foundry catalog.

Put the Standard endpoint, key and deployment name in `.env`.

## 6. Run Structured Outputs smoke test

```powershell
python src\structured_output_smoke.py
```

Expected marker: `STRUCTURED_OUTPUT_SMOKE_OK` followed by Pydantic-validated JSON with `nome` and `tipo`.

## 7. Freeze and commit

```powershell
pip freeze > requirements-lock.txt
git init
git add .
git status
git commit -m "week0: initialize reproducible thesis environment"
git rev-parse HEAD
```

Verify `.env` is **not** staged.

Complete `docs/week0-result-template.md` and rename it to `docs/week0-result.md`.
