from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import re
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

try:
    from dotenv import load_dotenv
except Exception:  # pragma: no cover
    load_dotenv = None

try:
    from pydantic import BaseModel, Field
except Exception as exc:  # pragma: no cover
    raise SystemExit(
        "Missing dependency: pydantic. Install with "
        "`pip install -r requirements-week4b-v2-step3.txt`."
    ) from exc


PATCH_VERSION = "week4b-v2-step3-v3-20261116"
PROMPT_VERSION = "week4b-v2-step3-define-v1"

DEFAULT_HEAD = Path(
    "outputs/week4/week4b/week4b-v2-step2/head_norm_keys.csv"
)
DEFAULT_NORMALIZED = Path(
    "outputs/week4/week4b/week4b-v2-step0-1/predicate_normalized.csv"
)
DEFAULT_COUNTS = Path(
    "outputs/week4/week4b/week4b-v2-step0-1/predicate_counts.csv"
)
DEFAULT_CONFIG = Path("configs/week4b_v2_step3.json")
DEFAULT_OUTPUT_DIR = Path(
    "outputs/week4/week4b/week4b-v2-step3"
)


SYSTEM_PROMPT = """You are defining relation predicates extracted from Cyber Threat Intelligence (CTI) reports.

This is the DEFINE stage only. Do NOT canonicalize, merge, rename, or map the predicate to another relation.

Given:
1. one normalized relation key;
2. exactly three source sentences in which raw variants of that relation occur;

produce:
- definition: one concise English sentence defining the relation expressed by the key;
- subject_role: a short English phrase describing the typical semantic role/type of the relation subject;
- object_role: a short English phrase describing the typical semantic role/type of the relation object.

Rules:
- Ground the answer only in the normalized key and the three source sentences.
- Do not invent named entities, facts, or CTI claims not supported by the evidence.
- subject_role and object_role describe semantic argument roles, not the specific entity names in the examples.
- Passive wording in a source sentence must not swap the semantic meaning of the relation.
- Preserve meaningful distinctions such as actor/tool, malware/file, infrastructure/domain/IP, vulnerability/software, organization/country, etc., when the evidence supports them.
- Be conservative when the examples are heterogeneous.
- Avoid vacuous wording such as "relationship between two entities" when a more informative description is supported.
- Do not mention that you are an AI, the prompt, or the examples.
"""


class PredicateDefinition(BaseModel):
    definition: str = Field(
        min_length=8,
        description="One concise English sentence defining the relation."
    )
    subject_role: str = Field(
        min_length=2,
        description="Typical semantic subject role/type, concise English phrase."
    )
    object_role: str = Field(
        min_length=2,
        description="Typical semantic object role/type, concise English phrase."
    )


def normalize_spaces(value: str) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip())


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise SystemExit(f"Input not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def read_config(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise SystemExit(f"Config not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def prompt_sha256() -> str:
    return sha256_text(SYSTEM_PROMPT + "\n" + PROMPT_VERSION)


def canonical_norm_key(row: dict[str, str]) -> str:
    key = normalize_spaces(row.get("norm_key", ""))
    if key:
        return key
    raw = normalize_spaces(row.get("predicate_raw", "")).replace("_", " ").lower()
    return f"raw::{raw}" if raw else "raw::<empty>"


def build_examples_by_raw(count_rows: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    out: dict[str, list[dict[str, str]]] = {}
    for row in count_rows:
        raw = normalize_spaces(row.get("predicate_raw", ""))
        examples: list[dict[str, str]] = []
        i = 1
        while f"example_{i}_evidence_text" in row:
            assertion_id = normalize_spaces(row.get(f"example_{i}_assertion_id", ""))
            evidence = normalize_spaces(row.get(f"example_{i}_evidence_text", ""))
            if evidence:
                examples.append(
                    {
                        "assertion_id": assertion_id,
                        "evidence_text": evidence,
                    }
                )
            i += 1
        out[raw] = examples
    return out


def prepare_definition_inputs(
    head_rows: list[dict[str, str]],
    normalized_rows: list[dict[str, str]],
    count_rows: list[dict[str, str]],
    examples_per_key: int = 3,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if examples_per_key != 3:
        raise ValueError("Step 3 protocol requires exactly 3 source sentences per key.")

    raw_by_key: dict[str, list[tuple[str, int]]] = defaultdict(list)
    for row in normalized_rows:
        key = canonical_norm_key(row)
        raw = normalize_spaces(row.get("predicate_raw", ""))
        n_assertions = int(row.get("n_assertions") or 0)
        raw_by_key[key].append((raw, n_assertions))

    counts_by_raw = {
        normalize_spaces(r.get("predicate_raw", "")): r
        for r in count_rows
    }
    examples_by_raw = build_examples_by_raw(count_rows)

    prepared: list[dict[str, Any]] = []
    missing_keys: list[str] = []
    short_keys: list[dict[str, Any]] = []
    count_mismatches: list[dict[str, Any]] = []

    for h in head_rows:
        rank = int(h["rank"])
        key = normalize_spaces(h["norm_key"])
        expected_assertions = int(h["n_assertions"])
        expected_raws = int(h["n_raw_predicates"])

        variants = sorted(
            raw_by_key.get(key, []),
            key=lambda x: (-x[1], x[0].lower()),
        )

        if not variants and key.startswith("raw::"):
            fallback_raw = key[len("raw::"):]
            variants = [(fallback_raw, expected_assertions)]

        if not variants:
            missing_keys.append(key)
            continue

        observed_assertions = sum(n for _, n in variants)
        if observed_assertions != expected_assertions or len(variants) != expected_raws:
            count_mismatches.append(
                {
                    "norm_key": key,
                    "expected_assertions": expected_assertions,
                    "observed_assertions": observed_assertions,
                    "expected_raw_predicates": expected_raws,
                    "observed_raw_predicates": len(variants),
                }
            )

        # Round-robin across raw variants, preferring the most frequent variants.
        # This gives semantically diverse evidence instead of taking three examples
        # from only the most frequent raw surface form.
        chosen: list[dict[str, str]] = []
        seen_assertions: set[str] = set()
        seen_evidence: set[str] = set()

        max_slots = max((len(examples_by_raw.get(raw, [])) for raw, _ in variants), default=0)
        for slot in range(max_slots):
            for raw, _ in variants:
                exs = examples_by_raw.get(raw, [])
                if slot >= len(exs):
                    continue
                ex = exs[slot]
                aid = ex["assertion_id"]
                evidence = ex["evidence_text"]
                dedup_id = aid or f"text::{evidence.lower()}"
                if dedup_id in seen_assertions or evidence.lower() in seen_evidence:
                    continue
                chosen.append(
                    {
                        "raw_variant": raw,
                        "assertion_id": aid,
                        "evidence_text": evidence,
                    }
                )
                seen_assertions.add(dedup_id)
                seen_evidence.add(evidence.lower())
                if len(chosen) == examples_per_key:
                    break
            if len(chosen) == examples_per_key:
                break

        if len(chosen) < examples_per_key:
            short_keys.append(
                {
                    "rank": rank,
                    "norm_key": key,
                    "n_examples": len(chosen),
                    "n_assertions": expected_assertions,
                }
            )

        prepared.append(
            {
                "rank": rank,
                "norm_key": key,
                "n_assertions": expected_assertions,
                "n_raw_predicates": expected_raws,
                "raw_variants": [raw for raw, _ in variants],
                "examples": chosen,
                "example_selection_mode": (
                    "predicate_counts" if len(chosen) == examples_per_key else "needs_backfill"
                ),
            }
        )

    prepared.sort(key=lambda r: r["rank"])

    diagnostics = {
        "head_keys": len(head_rows),
        "prepared_keys": len(prepared),
        "missing_keys": missing_keys,
        "count_mismatches": count_mismatches,
        "keys_with_fewer_than_3_distinct_csv_sentences": short_keys,
        "keys_with_exactly_3_examples": sum(len(r["examples"]) == 3 for r in prepared),
    }
    return prepared, diagnostics


def build_user_prompt(item: dict[str, Any]) -> str:
    examples = item["examples"]
    if len(examples) != 3:
        raise ValueError(
            f"{item['norm_key']}: expected 3 examples, found {len(examples)}"
        )
    lines = [
        f"Normalized relation key: {item['norm_key']}",
        "",
        "Source sentences:",
    ]
    for i, ex in enumerate(examples, start=1):
        lines.append(f"{i}. {ex['evidence_text']}")
    return "\n".join(lines)



def resolve_neo4j_settings(config: dict[str, Any]) -> dict[str, str]:
    neo = config.get("neo4j", {})
    uri_env = neo.get("uri_env", "NEO4J_URI")
    user_env = neo.get("user_env", "NEO4J_USER")
    password_env = neo.get("password_env", "NEO4J_PASSWORD")
    database_env = neo.get("database_env", "NEO4J_DATABASE")

    return {
        "uri_env": uri_env,
        "user_env": user_env,
        "password_env": password_env,
        "database_env": database_env,
        "uri": normalize_spaces(os.getenv(uri_env, "") or neo.get("default_uri", "bolt://localhost:7687")),
        "user": normalize_spaces(os.getenv(user_env, "") or neo.get("default_user", "neo4j")),
        "password": normalize_spaces(os.getenv(password_env, "")),
        "database": normalize_spaces(os.getenv(database_env, "") or neo.get("default_database", "neo4j")),
    }


BACKFILL_NODE_QUERY = """
MATCH (a)
WHERE a.assertion_kind = 'ENTITY_RELATION'
  AND a.predicate IN $predicates
RETURN
  a.assertion_id AS assertion_id,
  a.report_id AS report_id,
  a.predicate AS predicate_raw,
  a.evidence_text_original AS evidence_text
"""

BACKFILL_REL_QUERY = """
MATCH ()-[a]->()
WHERE a.assertion_kind = 'ENTITY_RELATION'
  AND a.predicate IN $predicates
RETURN
  a.assertion_id AS assertion_id,
  a.report_id AS report_id,
  a.predicate AS predicate_raw,
  a.evidence_text_original AS evidence_text
"""


def _assertion_identity(row: dict[str, Any]) -> str:
    aid = normalize_spaces(row.get("assertion_id", ""))
    if aid:
        return f"id::{aid}"
    return "fallback::" + "||".join(
        normalize_spaces(row.get(k, ""))
        for k in ("report_id", "predicate_raw", "evidence_text")
    )


def fetch_backfill_rows(
    neo4j_settings: dict[str, str],
    predicates: list[str],
) -> tuple[list[dict[str, str]], dict[str, int]]:
    if not predicates:
        return [], {"node_rows": 0, "relationship_rows": 0, "dedup_rows": 0}

    if not neo4j_settings["password"]:
        raise SystemExit(
            f"{neo4j_settings['password_env']} is missing. "
            "It is required only because some Step 3 keys need evidence backfill."
        )

    try:
        from neo4j import GraphDatabase
    except Exception as exc:
        raise SystemExit(
            "Missing dependency 'neo4j'. Run: "
            "pip install -r requirements-week4b-v2-step3.txt"
        ) from exc

    rows: list[dict[str, Any]] = []
    query_counts = {"node_rows": 0, "relationship_rows": 0}

    driver = GraphDatabase.driver(
        neo4j_settings["uri"],
        auth=(neo4j_settings["user"], neo4j_settings["password"]),
    )
    try:
        with driver.session(database=neo4j_settings["database"]) as session:
            for name, query in (
                ("node_rows", BACKFILL_NODE_QUERY),
                ("relationship_rows", BACKFILL_REL_QUERY),
            ):
                part = [
                    dict(r)
                    for r in session.run(query, predicates=sorted(set(predicates)))
                ]
                query_counts[name] = len(part)
                rows.extend(part)
    finally:
        driver.close()

    unique: dict[str, dict[str, str]] = {}
    for row in rows:
        raw = normalize_spaces(row.get("predicate_raw", ""))
        evidence = normalize_spaces(row.get("evidence_text", ""))
        if not raw or not evidence:
            continue
        clean = {
            "assertion_id": normalize_spaces(row.get("assertion_id", "")),
            "report_id": normalize_spaces(row.get("report_id", "")),
            "predicate_raw": raw,
            "evidence_text": evidence,
        }
        unique[_assertion_identity(clean)] = clean

    out = sorted(
        unique.values(),
        key=lambda r: (
            r["predicate_raw"].lower(),
            r["report_id"],
            r["assertion_id"],
            r["evidence_text"],
        ),
    )
    query_counts["dedup_rows"] = len(out)
    return out, query_counts


def supplement_examples_from_backfill(
    prepared: list[dict[str, Any]],
    backfill_rows: list[dict[str, str]],
    examples_per_key: int = 3,
) -> dict[str, Any]:
    by_raw: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in backfill_rows:
        by_raw[normalize_spaces(row["predicate_raw"])].append(row)

    used_distinct_backfill = 0
    used_repeat_sentence_fallback = 0
    still_short: list[dict[str, Any]] = []

    for item in prepared:
        if len(item["examples"]) >= examples_per_key:
            item["example_selection_mode"] = "predicate_counts"
            continue

        existing_ids = {
            normalize_spaces(x.get("assertion_id", ""))
            for x in item["examples"]
            if normalize_spaces(x.get("assertion_id", ""))
        }
        existing_texts = {
            normalize_spaces(x.get("evidence_text", "")).lower()
            for x in item["examples"]
            if normalize_spaces(x.get("evidence_text", ""))
        }

        candidates: list[dict[str, str]] = []
        for raw in item["raw_variants"]:
            for row in by_raw.get(raw, []):
                candidates.append(
                    {
                        "raw_variant": raw,
                        "assertion_id": row["assertion_id"],
                        "evidence_text": row["evidence_text"],
                    }
                )

        # Pass 1: maximize source-sentence diversity.
        for ex in candidates:
            if len(item["examples"]) >= examples_per_key:
                break
            aid = normalize_spaces(ex["assertion_id"])
            text_key = normalize_spaces(ex["evidence_text"]).lower()
            if aid and aid in existing_ids:
                continue
            if text_key in existing_texts:
                continue
            item["examples"].append(ex)
            if aid:
                existing_ids.add(aid)
            existing_texts.add(text_key)
            used_distinct_backfill += 1

        # Pass 2: if the corpus genuinely reuses the same evidence sentence,
        # accept a different assertion_id with repeated sentence text.
        for ex in candidates:
            if len(item["examples"]) >= examples_per_key:
                break
            aid = normalize_spaces(ex["assertion_id"])
            if aid and aid in existing_ids:
                continue
            if not aid:
                continue
            item["examples"].append(ex)
            existing_ids.add(aid)
            used_repeat_sentence_fallback += 1

        if len(item["examples"]) >= examples_per_key:
            item["examples"] = item["examples"][:examples_per_key]
            item["example_selection_mode"] = (
                "neo4j_repeat_sentence_fallback"
                if used_repeat_sentence_fallback
                else "neo4j_distinct_backfill"
            )
        else:
            still_short.append(
                {
                    "rank": item["rank"],
                    "norm_key": item["norm_key"],
                    "n_examples": len(item["examples"]),
                    "n_assertions": item["n_assertions"],
                }
            )

    return {
        "backfill_rows": len(backfill_rows),
        "distinct_sentence_examples_added": used_distinct_backfill,
        "repeat_sentence_assertion_examples_added": used_repeat_sentence_fallback,
        "still_short": still_short,
        "keys_with_exactly_3_examples": sum(
            len(item["examples"]) == examples_per_key for item in prepared
        ),
    }

def normalize_endpoint(endpoint: str) -> str:
    endpoint = normalize_spaces(endpoint).rstrip("/")
    if endpoint.endswith("/openai/v1"):
        return endpoint + "/"
    return endpoint + "/openai/v1/"


def resolve_azure_settings(config: dict[str, Any]) -> dict[str, str]:
    azure = config.get("azure", {})
    endpoint_env = azure.get("endpoint_env", "AZURE_OPENAI_ENDPOINT")
    api_key_env = azure.get("api_key_env", "AZURE_OPENAI_API_KEY")
    deployment_env = azure.get("deployment_env", "AZURE_OPENAI_DEPLOYMENT")

    endpoint = normalize_spaces(os.getenv(endpoint_env, ""))
    api_key = normalize_spaces(os.getenv(api_key_env, ""))
    deployment = normalize_spaces(
        os.getenv(deployment_env, "") or azure.get("default_deployment", "")
    )

    return {
        "endpoint_env": endpoint_env,
        "api_key_env": api_key_env,
        "deployment_env": deployment_env,
        "endpoint": endpoint,
        "api_key": api_key,
        "deployment": deployment,
    }


def validate_environment(settings: dict[str, str]) -> list[str]:
    errors = []
    if not settings["endpoint"]:
        errors.append(f"missing environment variable {settings['endpoint_env']}")
    if not settings["api_key"]:
        errors.append(f"missing environment variable {settings['api_key_env']}")
    if not settings["deployment"]:
        errors.append(
            f"missing {settings['deployment_env']} and no default deployment configured"
        )

    try:
        import openai  # noqa: F401
        from openai import OpenAI  # noqa: F401
    except Exception:
        errors.append(
            "missing/invalid openai package; install requirements-week4b-v2-step3.txt"
        )

    return errors


def make_client(settings: dict[str, str]):
    from openai import OpenAI

    return OpenAI(
        base_url=normalize_endpoint(settings["endpoint"]),
        api_key=settings["api_key"],
    )


def _is_retryable_api_error(exc: Exception) -> bool:
    """Retry only transient/network/provider errors, never deterministic 4xx bugs."""
    status = getattr(exc, "status_code", None)
    if status is not None:
        try:
            status = int(status)
        except Exception:
            status = None

    if status is not None:
        return status == 429 or status >= 500

    name = type(exc).__name__.lower()
    transient_markers = (
        "timeout",
        "connection",
        "apiconnection",
        "ratelimit",
        "internalserver",
    )
    return any(marker in name for marker in transient_markers)


def call_definition(
    client,
    deployment: str,
    item: dict[str, Any],
    temperature: float,
    max_retries: int,
    retry_base_seconds: float,
) -> tuple[PredicateDefinition, dict[str, Any]]:
    """Call Azure OpenAI Structured Outputs through Chat Completions.

    Azure documents Pydantic Structured Outputs for GPT-4.1-mini through
    beta.chat.completions.parse(messages=..., response_format=...).
    """
    last_exc: Exception | None = None

    for attempt in range(1, max_retries + 1):
        try:
            started = time.time()
            completion = client.beta.chat.completions.parse(
                model=deployment,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": build_user_prompt(item)},
                ],
                response_format=PredicateDefinition,
                temperature=temperature,
            )
            elapsed = time.time() - started

            if not completion.choices:
                raise RuntimeError("Structured output returned no choices.")

            message = completion.choices[0].message
            refusal = normalize_spaces(getattr(message, "refusal", "") or "")
            if refusal:
                raise RuntimeError(f"Model refusal: {refusal}")

            parsed = getattr(message, "parsed", None)
            if parsed is None:
                raise RuntimeError(
                    "Structured output returned no parsed Pydantic object."
                )

            usage = getattr(completion, "usage", None)
            usage_dict: dict[str, Any] = {}
            if usage is not None:
                mapping = {
                    "prompt_tokens": "input_tokens",
                    "completion_tokens": "output_tokens",
                    "total_tokens": "total_tokens",
                }
                for src_attr, dst_attr in mapping.items():
                    value = getattr(usage, src_attr, None)
                    if value is not None:
                        usage_dict[dst_attr] = int(value)

            return parsed, {
                "response_id": str(getattr(completion, "id", "") or ""),
                "latency_seconds": round(elapsed, 3),
                "usage": usage_dict,
                "attempt": attempt,
                "api_transport": "chat.completions.parse",
            }

        except KeyboardInterrupt:
            raise
        except Exception as exc:
            last_exc = exc

            # A 400 is deterministic for this request shape; retrying only
            # wastes time and quota. Retry 429/5xx/network failures only.
            retryable = _is_retryable_api_error(exc)
            if (not retryable) or attempt >= max_retries:
                raise

            delay = min(retry_base_seconds * (2 ** (attempt - 1)), 30.0)
            print(
                f"RETRY | rank={item['rank']} | key={item['norm_key']} | "
                f"attempt={attempt}/{max_retries} | sleep={delay:.1f}s | "
                f"error={type(exc).__name__}: {exc}",
                file=sys.stderr,
            )
            time.sleep(delay)

    assert last_exc is not None
    raise last_exc


def checkpoint_path(output_dir: Path) -> Path:
    return output_dir / "_checkpoints" / "definitions.jsonl"


def load_checkpoint(
    path: Path,
    expected_prompt_sha: str,
    deployment: str,
) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}

    completed: dict[str, dict[str, Any]] = {}
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("prompt_sha256") != expected_prompt_sha:
                raise SystemExit(
                    f"Checkpoint prompt mismatch at line {line_no}. "
                    "Do not mix prompt versions. Move/delete the old Step 3 output "
                    "directory before restarting with a changed prompt."
                )
            if row.get("deployment") != deployment:
                raise SystemExit(
                    f"Checkpoint deployment mismatch at line {line_no}: "
                    f"{row.get('deployment')!r} != {deployment!r}. "
                    "Do not mix models in one official Step 3 run."
                )
            completed[row["norm_key"]] = row
    return completed


def append_checkpoint(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()


def is_vague(definition: str, subject_role: str, object_role: str) -> bool:
    text = " ".join(
        [
            normalize_spaces(definition).lower(),
            normalize_spaces(subject_role).lower(),
            normalize_spaces(object_role).lower(),
        ]
    )
    patterns = [
        r"\brelationship between (?:two )?entities\b",
        r"\brelates? (?:one )?entity to (?:another|an? other) entity\b",
        r"\bentity or object\b",
        r"\bsource entity\b",
        r"\btarget entity\b",
    ]
    return any(re.search(p, text) for p in patterns)


def build_definitions_rows(
    prepared: list[dict[str, Any]],
    completed: dict[str, dict[str, Any]],
) -> list[dict[str, Any]]:
    rows = []
    for item in prepared:
        record = completed.get(item["norm_key"])
        if not record:
            continue

        ex = item["examples"]
        row = {
            "rank": item["rank"],
            "norm_key": item["norm_key"],
            "n_assertions": item["n_assertions"],
            "n_raw_predicates": item["n_raw_predicates"],
            "definition": record["definition"],
            "subject_role": record["subject_role"],
            "object_role": record["object_role"],
            "auto_vague_flag": record["auto_vague_flag"],
            "example_selection_mode": item.get("example_selection_mode", ""),
            "example_1_assertion_id": ex[0]["assertion_id"],
            "example_1_evidence_text": ex[0]["evidence_text"],
            "example_2_assertion_id": ex[1]["assertion_id"],
            "example_2_evidence_text": ex[1]["evidence_text"],
            "example_3_assertion_id": ex[2]["assertion_id"],
            "example_3_evidence_text": ex[2]["evidence_text"],
            "deployment": record["deployment"],
            "prompt_version": record["prompt_version"],
            "prompt_sha256": record["prompt_sha256"],
        }
        rows.append(row)
    rows.sort(key=lambda r: int(r["rank"]))
    return rows


DEFINITION_FIELDS = [
    "rank",
    "norm_key",
    "n_assertions",
    "n_raw_predicates",
    "definition",
    "subject_role",
    "object_role",
    "auto_vague_flag",
    "example_selection_mode",
    "example_1_assertion_id",
    "example_1_evidence_text",
    "example_2_assertion_id",
    "example_2_evidence_text",
    "example_3_assertion_id",
    "example_3_evidence_text",
    "deployment",
    "prompt_version",
    "prompt_sha256",
]


def write_manual_review(
    output_dir: Path,
    definition_rows: list[dict[str, Any]],
    sample_size: int,
    seed: int,
) -> list[dict[str, Any]]:
    if len(definition_rows) < sample_size:
        return []

    rng = random.Random(seed)
    sampled = rng.sample(definition_rows, sample_size)
    sampled.sort(key=lambda r: int(r["rank"]))

    out = []
    for row in sampled:
        out.append(
            {
                "rank": row["rank"],
                "norm_key": row["norm_key"],
                "definition": row["definition"],
                "subject_role": row["subject_role"],
                "object_role": row["object_role"],
                "example_1_evidence_text": row["example_1_evidence_text"],
                "example_2_evidence_text": row["example_2_evidence_text"],
                "example_3_evidence_text": row["example_3_evidence_text"],
                "manual_ok": "",
                "manual_issue": "",
                "manual_notes": "",
            }
        )

    write_csv(
        output_dir / "manual_review_20.csv",
        out,
        [
            "rank",
            "norm_key",
            "definition",
            "subject_role",
            "object_role",
            "example_1_evidence_text",
            "example_2_evidence_text",
            "example_3_evidence_text",
            "manual_ok",
            "manual_issue",
            "manual_notes",
        ],
    )
    return out


def summarize_usage(completed: dict[str, dict[str, Any]]) -> dict[str, Any]:
    total_input = 0
    total_output = 0
    total_tokens = 0
    with_usage = 0
    for row in completed.values():
        usage = row.get("usage") or {}
        if usage:
            with_usage += 1
        total_input += int(usage.get("input_tokens") or 0)
        total_output += int(usage.get("output_tokens") or 0)
        total_tokens += int(usage.get("total_tokens") or 0)
    return {
        "records_with_usage": with_usage,
        "input_tokens": total_input,
        "output_tokens": total_output,
        "total_tokens": total_tokens,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Week4b v2 Step 3 — DEFINE: structured LLM definitions for the 400-head predicates."
    )
    parser.add_argument("--head", type=Path, default=DEFAULT_HEAD)
    parser.add_argument("--normalized", type=Path, default=DEFAULT_NORMALIZED)
    parser.add_argument("--counts", type=Path, default=DEFAULT_COUNTS)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process at most N not-yet-completed keys; useful for a small smoke run.",
    )
    args = parser.parse_args()

    if load_dotenv is not None:
        load_dotenv()

    config = read_config(args.config)
    expected_head_keys = int(config.get("expected_head_keys", 400))
    examples_per_key = int(config.get("examples_per_key", 3))
    temperature = float(config.get("temperature", 0.0))
    max_retries = int(config.get("max_retries", 5))
    retry_base_seconds = float(config.get("retry_base_seconds", 2.0))
    review_sample_size = int(config.get("manual_review_sample_size", 20))
    seed = int(config.get("seed", 42))

    head_rows = read_csv(args.head)
    normalized_rows = read_csv(args.normalized)
    count_rows = read_csv(args.counts)

    prepared, diagnostics = prepare_definition_inputs(
        head_rows,
        normalized_rows,
        count_rows,
        examples_per_key=examples_per_key,
    )

    if len(head_rows) != expected_head_keys:
        raise SystemExit(
            f"Expected {expected_head_keys} Step 2 head keys, found {len(head_rows)}."
        )
    if diagnostics["missing_keys"]:
        raise SystemExit(
            f"Missing normalized mappings for {len(diagnostics['missing_keys'])} keys: "
            f"{diagnostics['missing_keys'][:10]}"
        )
    if diagnostics["count_mismatches"]:
        raise SystemExit(
            "Head/Step0-1 count mismatch. First mismatch: "
            + json.dumps(diagnostics["count_mismatches"][0], ensure_ascii=False)
        )
    short_csv = diagnostics["keys_with_fewer_than_3_distinct_csv_sentences"]
    backfill_metrics = {
        "needed": bool(short_csv),
        "query_counts": {"node_rows": 0, "relationship_rows": 0, "dedup_rows": 0},
        "distinct_sentence_examples_added": 0,
        "repeat_sentence_assertion_examples_added": 0,
        "still_short": [],
        "keys_with_exactly_3_examples": diagnostics["keys_with_exactly_3_examples"],
    }

    if short_csv:
        short_keys = {row["norm_key"] for row in short_csv}
        predicates_needed = sorted(
            {
                raw
                for item in prepared
                if item["norm_key"] in short_keys
                for raw in item["raw_variants"]
            }
        )
        neo_settings = resolve_neo4j_settings(config)
        backfill_rows, query_counts = fetch_backfill_rows(
            neo_settings,
            predicates_needed,
        )
        supplement = supplement_examples_from_backfill(
            prepared,
            backfill_rows,
            examples_per_key=examples_per_key,
        )
        backfill_metrics.update(supplement)
        backfill_metrics["query_counts"] = query_counts

        if supplement["still_short"]:
            raise SystemExit(
                "Protocol violation after Neo4j backfill: some head keys still "
                "have fewer than 3 assertion examples. First cases: "
                + json.dumps(supplement["still_short"][:10], ensure_ascii=False)
            )

    settings = resolve_azure_settings(config)
    env_errors = validate_environment(settings)

    total_assertions = sum(int(r["n_assertions"]) for r in head_rows)

    print(
        "PASS | "
        f"head keys={len(head_rows)} | "
        f"head assertions={total_assertions} | "
        f"keys with 3 examples={backfill_metrics['keys_with_exactly_3_examples']}"
    )
    print(
        "EVIDENCE BACKFILL | "
        f"needed={backfill_metrics['needed']} | "
        f"neo4j_rows={backfill_metrics['query_counts']['dedup_rows']} | "
        f"distinct_added={backfill_metrics['distinct_sentence_examples_added']} | "
        f"repeat_sentence_added={backfill_metrics['repeat_sentence_assertion_examples_added']}"
    )
    print(f"PATCH_VERSION: {PATCH_VERSION}")
    print(f"PROMPT_VERSION: {PROMPT_VERSION}")
    print(f"PROMPT_SHA256: {prompt_sha256()}")
    print(
        "AZURE CONFIG | "
        f"endpoint={'SET' if settings['endpoint'] else 'MISSING'} | "
        f"api_key={'SET' if settings['api_key'] else 'MISSING'} | "
        f"deployment={settings['deployment'] or 'MISSING'}"
    )

    if env_errors:
        for err in env_errors:
            print(f"ENV_ERROR: {err}", file=sys.stderr)
        raise SystemExit(2)

    if args.check_only:
        print("CHECK_ONLY: inputs, evidence examples, dependencies, Neo4j backfill (if needed), and Azure settings validated; no LLM API call made.")
        return 0

    args.output_dir.mkdir(parents=True, exist_ok=True)

    psha = prompt_sha256()
    cp = checkpoint_path(args.output_dir)
    completed = load_checkpoint(cp, psha, settings["deployment"])

    client = make_client(settings)

    pending = [item for item in prepared if item["norm_key"] not in completed]
    if args.limit is not None:
        if args.limit < 1:
            raise SystemExit("--limit must be >= 1.")
        pending = pending[: args.limit]

    print(
        f"RUN | completed={len(completed)} | pending_this_run={len(pending)} | "
        f"remaining_total={len(prepared) - len(completed)}"
    )

    for idx, item in enumerate(pending, start=1):
        parsed, meta = call_definition(
            client=client,
            deployment=settings["deployment"],
            item=item,
            temperature=temperature,
            max_retries=max_retries,
            retry_base_seconds=retry_base_seconds,
        )

        definition = normalize_spaces(parsed.definition)
        subject_role = normalize_spaces(parsed.subject_role)
        object_role = normalize_spaces(parsed.object_role)

        record = {
            "rank": item["rank"],
            "norm_key": item["norm_key"],
            "n_assertions": item["n_assertions"],
            "definition": definition,
            "subject_role": subject_role,
            "object_role": object_role,
            "auto_vague_flag": is_vague(definition, subject_role, object_role),
            "deployment": settings["deployment"],
            "prompt_version": PROMPT_VERSION,
            "prompt_sha256": psha,
            "response_id": meta["response_id"],
            "latency_seconds": meta["latency_seconds"],
            "usage": meta["usage"],
            "attempt": meta["attempt"],
            "api_transport": meta.get("api_transport", "chat.completions.parse"),
        }

        append_checkpoint(cp, record)
        completed[item["norm_key"]] = record

        print(
            f"DONE {idx}/{len(pending)} | rank={item['rank']} | "
            f"key={item['norm_key']} | vague={record['auto_vague_flag']}"
        )

    definition_rows = build_definitions_rows(prepared, completed)
    write_csv(
        args.output_dir / "definitions.csv",
        definition_rows,
        DEFINITION_FIELDS,
    )

    complete = len(definition_rows) == len(prepared)
    manual_review = []
    if complete:
        manual_review = write_manual_review(
            args.output_dir,
            definition_rows,
            sample_size=review_sample_size,
            seed=seed,
        )

    vague_count = sum(
        str(r["auto_vague_flag"]).lower() == "true"
        or r["auto_vague_flag"] is True
        for r in definition_rows
    )

    metrics = {
        "protocol_version": "week4b-v2-step3",
        "patch_version": PATCH_VERSION,
        "prompt_version": PROMPT_VERSION,
        "prompt_sha256": psha,
        "scope": "STEP2_HEAD_ONLY",
        "expected_head_keys": expected_head_keys,
        "defined_keys": len(definition_rows),
        "complete": complete,
        "head_assertions": total_assertions,
        "examples_per_key": examples_per_key,
        "temperature": temperature,
        "deployment": settings["deployment"],
        "api_transport": "chat.completions.parse",
        "auto_vague_flag_count": vague_count,
        "manual_review_sample_size": len(manual_review),
        "manual_review_seed": seed,
        "usage": summarize_usage(completed),
        "input_diagnostics": diagnostics,
        "evidence_backfill": backfill_metrics,
    }
    (args.output_dir / "metrics_step3.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    run_config = {
        "protocol_version": "week4b-v2-step3",
        "patch_version": PATCH_VERSION,
        "prompt_version": PROMPT_VERSION,
        "prompt_sha256": psha,
        "seed": seed,
        "temperature": temperature,
        "examples_per_key": examples_per_key,
        "deployment": settings["deployment"],
        "api_transport": "chat.completions.parse",
        "head_input": str(args.head),
        "normalized_input": str(args.normalized),
        "counts_input": str(args.counts),
        "outputs": [
            "definitions.csv",
            "manual_review_20.csv (only when complete)",
            "metrics_step3.json",
            "run_config.json",
            "_checkpoints/definitions.jsonl",
        ],
    }
    (args.output_dir / "run_config.json").write_text(
        json.dumps(run_config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        "RESULT | "
        f"defined={len(definition_rows)}/{len(prepared)} | "
        f"complete={complete} | "
        f"auto_vague={vague_count}"
    )
    if complete:
        print(
            f"MANUAL REVIEW: {args.output_dir / 'manual_review_20.csv'} "
            f"(seed={seed}, n={len(manual_review)})"
        )
    else:
        print("NOTE: rerun the same command to resume from checkpoint.")
    print(f"RESULTS: {args.output_dir.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
