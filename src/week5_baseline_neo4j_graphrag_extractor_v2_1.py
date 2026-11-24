"""Week 5 baseline v2.1 — Neo4j GraphRAG schema-FREE extraction, writer bypassed.

The v2 run with SimpleKGPipeline(schema="FREE") on Neo4j 2026.07 stored 2,216 entity nodes
but ZERO relationships (not even the lexical Chunk/Document links), so nothing could be
exported. Instead of patching the library's writer, this script calls the SAME extraction
component that SimpleKGPipeline uses, `LLMEntityRelationExtractor`, with its default prompt
(ERExtractionTemplate) and an empty schema (= FREE), and reads the extracted graph in memory.
No Neo4j database is needed. Same chunking as v2 (4,000 chars, 200 overlap, word-boundary
adjustment), same model (Azure deployment via the OpenAI-compatible v1 endpoint), temperature 0.
Conversion to the neutral scorer schema is unchanged (week5_baseline_common_v2).
"""
from __future__ import annotations
import argparse, asyncio, json, os
from pathlib import Path

from week5_baseline_common_v2 import (ENT_FIELDS, REL_FIELDS, PROTOCOL_VERSION, dedupe_relations,
    entities_from_relations, load_manifest, package_versions, relation_to_neutral, report_text,
    split_text_chars, write_csv, write_json)

SYSTEM = "NEO4J_GRAPHRAG_FREE"

async def run(a):
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    from neo4j_graphrag.components.entity_relation_extractor import LLMEntityRelationExtractor, OnError
    from neo4j_graphrag.components.schema import GraphSchema
    from neo4j_graphrag.components.types import TextChunk
    from neo4j_graphrag.llm import OpenAILLM

    endpoint = os.environ["AZURE_OPENAI_ENDPOINT"].rstrip("/")
    deployment = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT") or os.environ["AZURE_OPENAI_DEPLOYMENT"]
    llm = OpenAILLM(model_name=deployment, model_params={"temperature": 0},
                    base_url=f"{endpoint}/openai/v1/", api_key=os.environ["AZURE_OPENAI_API_KEY"])
    extractor = LLMEntityRelationExtractor(llm=llm, create_lexical_graph=False, on_error=OnError.IGNORE)
    schema = GraphSchema(node_types=())
    rel_rows, failures, stats = [], [], []
    sem = asyncio.Semaphore(a.concurrency)

    async def one(chunk):
        async with sem:
            return await extractor.extract_for_chunk(schema, "", TextChunk(text=chunk.text, index=chunk.index))

    for item in load_manifest(Path(a.manifest)):
        rid, text = item["report_id"], report_text(item["path"])
        chunks = split_text_chars(text, a.chunk_size, a.chunk_overlap)
        graphs = await asyncio.gather(*[one(c) for c in chunks])
        n = 0
        for c, g in zip(chunks, graphs):
            names = {nd.id: str(nd.properties.get("name") or nd.id) for nd in g.nodes}
            for k, r in enumerate(g.relationships):
                s, o = names.get(r.start_node_id, r.start_node_id), names.get(r.end_node_id, r.end_node_id)
                row, fail = relation_to_neutral(report_id=rid, full_text=text, chunk=c, subject=s, predicate=r.type,
                                                object_=o, system=SYSTEM, relation_key=f"{c.index}:{k}")
                rel_rows.append(row); failures.extend(fail); n += 1
        stats.append({"report_id": rid, "chars": len(text), "chunks": len(chunks), "raw_exported_relations": n})
        print(f"{rid}: chunks={len(chunks)} relations={n}", flush=True)
    rel_rows = dedupe_relations(rel_rows)
    ent_rows = entities_from_relations(rel_rows, SYSTEM)
    out = Path(a.output_dir); out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "pred_relations.csv", rel_rows, REL_FIELDS)
    write_csv(out / "pred_entities.csv", ent_rows, ENT_FIELDS)
    write_csv(out / "localization_failures.csv", failures, sorted({k for r in failures for k in r}) if failures else ["report_id", "error"])
    write_csv(out / "per_report_counts.csv", stats, ["report_id", "chars", "chunks", "raw_exported_relations"])
    write_json(out / "run_config.json", {"protocol_version": PROTOCOL_VERSION, "variant": "v2.1-extractor-component-writer-bypassed",
        "system": SYSTEM, "component": "LLMEntityRelationExtractor(default ERExtractionTemplate, schema=GraphSchema(node_types=()), create_lexical_graph=False, on_error=IGNORE)",
        "chunk_size_chars": a.chunk_size, "chunk_overlap_chars": a.chunk_overlap, "chat_deployment": deployment, "temperature": 0,
        "reports": len(stats), "relations_exported": len(rel_rows), "entities_exported": len(ent_rows), "localization_failures": len(failures),
        "versions": package_versions(["neo4j-graphrag", "openai"])})
    print(f"PASS | system={SYSTEM} | relations={len(rel_rows)} | entities={len(ent_rows)} | localization_failures={len(failures)}")

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--manifest", default="outputs/week5/baseline_inputs/full_gold_reports.csv")
    p.add_argument("--output-dir", default="outputs/week5/baseline-neo4j-graphrag-free-v2_1")
    p.add_argument("--chunk-size", type=int, default=4000)
    p.add_argument("--chunk-overlap", type=int, default=200)
    p.add_argument("--concurrency", type=int, default=3)
    asyncio.run(run(p.parse_args()))
