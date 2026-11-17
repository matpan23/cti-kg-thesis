from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path
from typing import Any

from week5_baseline_common_v2 import (
    ENT_FIELDS, REL_FIELDS, PATCH_VERSION, PROTOCOL_VERSION,
    dedupe_relations, entities_from_relations, load_manifest, package_versions,
    relation_to_neutral, report_text, required_env, split_text_chars, write_csv, write_json,
)

SYSTEM = "NEO4J_GRAPHRAG_FREE"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Week5 baseline: Neo4j GraphRAG SimpleKGPipeline schema=FREE.")
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--output-dir", type=Path, default=Path("outputs/week5/baseline-neo4j-graphrag-free-v2"))
    p.add_argument("--chunk-size", type=int, default=4000)
    p.add_argument("--chunk-overlap", type=int, default=200)
    p.add_argument("--run-id", default="week5-baseline-neo4j-free-v2")
    p.add_argument("--check-only", action="store_true")
    return p.parse_args()


def preflight(args: argparse.Namespace) -> dict[str, Any]:
    manifest = load_manifest(args.manifest)
    env_names = [
        "AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_API_VERSION",
        "AZURE_OPENAI_CHAT_DEPLOYMENT", "AZURE_OPENAI_EMBEDDING_DEPLOYMENT",
        "NEO4J_URI", "NEO4J_USERNAME", "NEO4J_PASSWORD",
    ]
    missing = required_env(env_names)
    versions = package_versions(["neo4j-graphrag", "neo4j", "openai"])
    ok = not missing and versions["neo4j-graphrag"] != "NOT_INSTALLED"
    result = {
        "ok": ok,
        "reports": len(manifest),
        "missing_env": missing,
        "versions": versions,
        "schema": "FREE",
        "perform_entity_resolution": False,
        "chunk_size_chars": args.chunk_size,
        "chunk_overlap_chars": args.chunk_overlap,
        "warning": "Use a dedicated/scratch Neo4j database or instance. The KG builder writes Document/Chunk/Entity nodes.",
    }
    return result


def _record_value(rec: Any, key: str, default: Any = None) -> Any:
    try:
        return rec[key]
    except Exception:
        return default


async def run_baseline(args: argparse.Namespace) -> None:
    # Lazy imports so --check-only/testing does not require baseline dependencies.
    import neo4j
    from neo4j_graphrag.embeddings import AzureOpenAIEmbeddings
    from neo4j_graphrag.experimental.pipeline.kg_builder import SimpleKGPipeline
    from neo4j_graphrag.components.text_splitters.fixed_size_splitter import FixedSizeSplitter
    from neo4j_graphrag.llm import AzureOpenAILLM

    manifest = load_manifest(args.manifest)
    endpoint = os.environ["AZURE_OPENAI_ENDPOINT"]
    api_key = os.environ["AZURE_OPENAI_API_KEY"]
    api_version = os.environ["AZURE_OPENAI_API_VERSION"]
    chat_deployment = os.environ["AZURE_OPENAI_CHAT_DEPLOYMENT"]
    embedding_deployment = os.environ["AZURE_OPENAI_EMBEDDING_DEPLOYMENT"]
    database = os.getenv("NEO4J_BASELINE_DATABASE") or os.getenv("NEO4J_DATABASE") or "neo4j"

    driver = neo4j.GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
    )
    driver.verify_connectivity()

    llm = AzureOpenAILLM(
        model_name=chat_deployment,
        azure_endpoint=endpoint,
        api_version=api_version,
        api_key=api_key,
        model_params={"temperature": 0},
    )
    embedder = AzureOpenAIEmbeddings(
        model=embedding_deployment,
        azure_endpoint=endpoint,
        api_version=api_version,
        api_key=api_key,
    )
    splitter = FixedSizeSplitter(
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        approximate=True,
    )
    kg_builder = SimpleKGPipeline(
        llm=llm,
        driver=driver,
        embedder=embedder,
        schema="FREE",
        from_file=False,
        text_splitter=splitter,
        perform_entity_resolution=False,
        neo4j_database=database,
        on_error="RAISE",
    )

    relation_rows = []
    failures = []
    report_stats = []

    try:
        for item in manifest:
            rid = item["report_id"]
            text = report_text(item["path"])
            chunks = split_text_chars(text, args.chunk_size, args.chunk_overlap)
            chunk_by_index = {c.index: c for c in chunks}

            await kg_builder.run_async(
                text=text,
                file_path=item["path"],
                document_metadata={
                    "report_id": rid,
                    "baseline_run_id": args.run_id,
                    "baseline_system": SYSTEM,
                },
            )

            cypher = """
            MATCH (s:__Entity__)-[r]->(o:__Entity__)
            MATCH (s)-[:PART_OF_CHUNK]->(c:Chunk)<-[:PART_OF_CHUNK]-(o)
            MATCH (c)-[:PART_OF_DOCUMENT]->(d:Document)
            WHERE d.report_id = $report_id
              AND d.baseline_run_id = $run_id
            RETURN DISTINCT
              coalesce(s.name, s.id) AS subject,
              type(r) AS predicate,
              coalesce(o.name, o.id) AS object,
              c.index AS chunk_index,
              c.text AS chunk_text
            ORDER BY chunk_index, subject, predicate, object
            """
            records, summary, keys = driver.execute_query(
                cypher,
                report_id=rid,
                run_id=args.run_id,
                database_=database,
            )
            n_raw = 0
            for rec in records:
                n_raw += 1
                idx = int(_record_value(rec, "chunk_index", 0) or 0)
                chunk = chunk_by_index.get(idx)
                if chunk is None:
                    # Fallback: exact unique chunk text match among expected chunks.
                    ct = str(_record_value(rec, "chunk_text", "") or "")
                    matches = [c for c in chunks if c.text == ct]
                    if len(matches) != 1:
                        failures.append({
                            "report_id": rid, "error": "CHUNK_ALIGNMENT_FAILED",
                            "chunk_index": idx, "subject_surface": _record_value(rec, "subject", ""),
                            "predicate": _record_value(rec, "predicate", ""),
                            "object_surface": _record_value(rec, "object", ""),
                        })
                        continue
                    chunk = matches[0]
                row, loc_fail = relation_to_neutral(
                    report_id=rid,
                    full_text=text,
                    chunk=chunk,
                    subject=str(_record_value(rec, "subject", "") or ""),
                    predicate=str(_record_value(rec, "predicate", "") or ""),
                    object_=str(_record_value(rec, "object", "") or ""),
                    system=SYSTEM,
                    relation_key=f"{idx}:{n_raw}",
                )
                relation_rows.append(row)
                failures.extend(loc_fail)

            report_stats.append({
                "report_id": rid,
                "chars": len(text),
                "chunks": len(chunks),
                "raw_exported_relations": n_raw,
            })
    finally:
        driver.close()

    relation_rows = dedupe_relations(relation_rows)
    entity_rows = entities_from_relations(relation_rows, SYSTEM)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.output_dir / "pred_relations.csv", relation_rows, REL_FIELDS)
    write_csv(args.output_dir / "pred_entities.csv", entity_rows, ENT_FIELDS)
    write_csv(args.output_dir / "localization_failures.csv", failures, sorted({k for r in failures for k in r}) if failures else ["report_id", "error"])
    write_csv(args.output_dir / "per_report_counts.csv", report_stats, ["report_id", "chars", "chunks", "raw_exported_relations"])
    write_json(args.output_dir / "run_config.json", {
        "protocol_version": PROTOCOL_VERSION,
        "patch_version": PATCH_VERSION,
        "system": SYSTEM,
        "schema": "FREE",
        "perform_entity_resolution": False,
        "chunk_size_chars": args.chunk_size,
        "chunk_overlap_chars": args.chunk_overlap,
        "run_id": args.run_id,
        "chat_deployment": chat_deployment,
        "embedding_deployment": embedding_deployment,
        "neo4j_database": database,
        "reports": len(manifest),
        "relations_exported": len(relation_rows),
        "entities_exported": len(entity_rows),
        "localization_failures": len(failures),
        "versions": package_versions(["neo4j-graphrag", "neo4j", "openai"]),
    })
    print(f"PASS | system={SYSTEM} | reports={len(manifest)} | relations={len(relation_rows)} | entities={len(entity_rows)} | localization_failures={len(failures)}")
    print(f"RESULTS: {args.output_dir.resolve()}")


def main() -> None:
    args = parse_args()
    pf = preflight(args)
    if args.check_only:
        print(("PASS" if pf["ok"] else "FAIL") + " PREFLIGHT")
        print(pf)
        raise SystemExit(0 if pf["ok"] else 2)
    if not pf["ok"]:
        print("FAIL PREFLIGHT")
        print(pf)
        raise SystemExit(2)
    asyncio.run(run_baseline(args))


if __name__ == "__main__":
    main()
