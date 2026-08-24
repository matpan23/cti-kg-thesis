import os
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
user = os.getenv("NEO4J_USER", "neo4j")
password = os.getenv("NEO4J_PASSWORD")

if not password or password.startswith("CHANGE_ME"):
    raise RuntimeError("Set NEO4J_PASSWORD in .env before running this script.")

query = """
MERGE (n:Week0Smoke {id: $id})
SET n.message = $message,
    n.updated_at = datetime()
RETURN n.id AS id, n.message AS message, n.updated_at AS updated_at
"""

with GraphDatabase.driver(uri, auth=(user, password)) as driver:
    driver.verify_connectivity()
    record = driver.execute_query(
        query,
        id="week0",
        message="Neo4j connectivity OK",
        database_="neo4j",
    ).records[0]

print("NEO4J_SMOKE_OK")
print(dict(record))
