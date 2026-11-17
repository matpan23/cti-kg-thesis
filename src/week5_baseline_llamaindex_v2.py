from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

from week5_baseline_common_v2 import (
    ENT_FIELDS, REL_FIELDS, PATCH_VERSION, PROTOCOL_VERSION, Chunk,
    dedupe_relations, entities_from_relations, load_manifest, package_versions,
    relation_to_neutral, report_text, required_env, split_text_chars, write_csv, write_json,
)

SYSTEM = "LLAMAINDEX_DYNAMIC_LLM_PATH"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Week5 baseline: LlamaIndex DynamicLLMPathExtractor, schema emergent.")
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--output-dir", type=Path, default=Path("outputs/week5/baseline-llamaindex-dynamic-v2"))
    p.add_argument("--chunk-size", type=int, default=4000)
    p.add_argument("--chunk-overlap", type=int, default=200)
    p.add_argument("--max-triplets-per-chunk", type=int, default=20)
    p.add_argument("--num-workers", type=int, default=4)
    p.add_argument("--check-only", action="store_true")
    return p.parse_args()


def preflight(args: argparse.Namespace) -> dict[str, Any]:
    manifest = load_manifest(args.manifest)
    env_names = [
        "AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_API_VERSION",
        "AZURE_OPENAI_CHAT_DEPLOYMENT",
    ]
    missing = required_env(env_names)
    versions = package_versions(["llama-index-core", "llama-index-llms-azure-openai"])
    ok = not missing and versions["llama-index-core"] != "NOT_INSTALLED" and versions["llama-index-llms-azure-openai"] != "NOT_INSTALLED"
    return {
        "ok": ok,
        "reports": len(manifest),
        "missing_env": missing,
        "versions": versions,
        "allowed_entity_types": None,
        "allowed_relation_types": None,
        "embed_kg_nodes": False,
        "chunk_size_chars": args.chunk_size,
        "chunk_overlap_chars": args.chunk_overlap,
        "max_triplets_per_chunk": args.max_triplets_per_chunk,
    }


def run_baseline(args: argparse.Namespace) -> None:
    # Lazy imports so --check-only/testing does not require baseline dependencies.
    from llama_index.core import PropertyGraphIndex
    from llama_index.core.graph_stores import SimplePropertyGraphStore
    from llama_index.core.graph_stores.types import TRIPLET_SOURCE_KEY
    from llama_index.core.indices.property_graph import DynamicLLMPathExtractor
    from llama_index.core.schema import TextNode
    from llama_index.llms.azure_openai import AzureOpenAI

    manifest = load_manifest(args.manifest)
    endpoint = os.environ["AZURE_OPENAI_ENDPOINT"]
    api_key = os.environ["AZURE_OPENAI_API_KEY"]
    api_version = os.environ["AZURE_OPENAI_API_VERSION"]
    chat_deployment = os.environ["AZURE_OPENAI_CHAT_DEPLOYMENT"]
    chat_model = os.getenv("AZURE_OPENAI_CHAT_MODEL", "gpt-4.1-mini")

    llm = AzureOpenAI(
        model=chat_model,
        engine=chat_deployment,
        deployment_name=chat_deployment,
        api_key=api_key,
        azure_endpoint=endpoint,
        api_version=api_version,
        temperature=0.0,
    )

    relation_rows = []
    failures = []
    report_stats = []

    for item in manifest:
        rid = item["report_id"]
        text = report_text(item["path"])
        chunks = split_text_chars(text, args.chunk_size, args.chunk_overlap)

        # One independent store per report avoids cross-report deduplication changing extraction metrics.
        store = SimplePropertyGraphStore()
        nodes = [
            TextNode(
                text=c.text,
                metadata={
                    "report_id": rid,
                    "chunk_index": c.index,
                    "chunk_start": c.start,
                    "chunk_end": c.end,
                },
            )
            for c in chunks
        ]

        extractor = DynamicLLMPathExtractor(
            llm=llm,
            max_triplets_per_chunk=args.max_triplets_per_chunk,
            num_workers=args.num_workers,
            allowed_entity_types=None,
            allowed_relation_types=None,
            allowed_relation_props=[],
            allowed_entity_props=[],
        )

        PropertyGraphIndex(
            nodes=nodes,
            llm=llm,
            kg_extractors=[extractor],
            property_graph_store=store,
            use_async=True,
            embed_kg_nodes=False,
            transformations=[],
            show_progress=True,
        )

        source_nodes = {n.id_: n for n in nodes}
        triplets = store.get_triplets()
        n_raw = 0
        for subj, rel, obj in triplets:
            n_raw += 1
            source_id = str(rel.properties.get(TRIPLET_SOURCE_KEY, "") or "")
            source_node = source_nodes.get(source_id)
            if source_node is None:
                fetched = store.get_llama_nodes([source_id]) if source_id else []
                source_node = fetched[0] if fetched else None
            if source_node is None:
                failures.append({
                    "report_id": rid,
                    "error": "SOURCE_CHUNK_NOT_FOUND",
                    "subject_surface": getattr(subj, "name", str(subj)),
                    "predicate": getattr(rel, "label", str(rel)),
                    "object_surface": getattr(obj, "name", str(obj)),
                })
                continue

            md = source_node.metadata or {}
            idx = int(md.get("chunk_index", 0))
            chunk = Chunk(
                index=idx,
                start=int(md["chunk_start"]),
                end=int(md["chunk_end"]),
                text=source_node.text,
            )
            subject = getattr(subj, "name", str(subj))
            predicate = getattr(rel, "label", str(rel))
            object_ = getattr(obj, "name", str(obj))
            row, loc_fail = relation_to_neutral(
                report_id=rid,
                full_text=text,
                chunk=chunk,
                subject=str(subject),
                predicate=str(predicate),
                object_=str(object_),
                system=SYSTEM,
                relation_key=f"{source_id}:{n_raw}",
            )
            relation_rows.append(row)
            failures.extend(loc_fail)

        report_stats.append({
            "report_id": rid,
            "chars": len(text),
            "chunks": len(chunks),
            "raw_exported_relations": n_raw,
        })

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
        "allowed_entity_types": None,
        "allowed_relation_types": None,
        "embed_kg_nodes": False,
        "chunk_size_chars": args.chunk_size,
        "chunk_overlap_chars": args.chunk_overlap,
        "max_triplets_per_chunk": args.max_triplets_per_chunk,
        "num_workers": args.num_workers,
        "chat_deployment": chat_deployment,
        "chat_model": chat_model,
        "reports": len(manifest),
        "relations_exported": len(relation_rows),
        "entities_exported": len(entity_rows),
        "localization_failures": len(failures),
        "versions": package_versions(["llama-index-core", "llama-index-llms-azure-openai"]),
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
    run_baseline(args)


if __name__ == "__main__":
    main()
