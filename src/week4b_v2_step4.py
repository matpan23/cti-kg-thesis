from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Literal

try:
    import numpy as np
except Exception as exc:  # pragma: no cover
    raise SystemExit(
        "Missing dependency: numpy. Install requirements-week4b-v2-step4.txt"
    ) from exc

try:
    from dotenv import load_dotenv
except Exception:  # pragma: no cover
    load_dotenv = None

try:
    from pydantic import BaseModel, Field
except Exception as exc:  # pragma: no cover
    raise SystemExit(
        "Missing dependency: pydantic. Install requirements-week4b-v2-step4.txt"
    ) from exc


PATCH_VERSION = "week4b-v2-step4-v1-20261117"
PROMPT_VERSION = "week4b-v2-step4-canonicalize-v1"

DEFAULT_CONFIG = Path("configs/week4b_v2_step4.json")
DEFAULT_DEFINITIONS = Path(
    "outputs/week4/week4b/week4b-v2-step3-qa/definitions_validated.csv"
)
DEFAULT_HEAD = Path(
    "outputs/week4/week4b/week4b-v2-step2/head_norm_keys.csv"
)
DEFAULT_NORMALIZED = Path(
    "outputs/week4/week4b/week4b-v2-step0-1/predicate_normalized.csv"
)
DEFAULT_OUTPUT_DIR = Path(
    "outputs/week4/week4b/week4b-v2-step4"
)


SYSTEM_PROMPT = """You canonicalize relation predicates for a schema-free Cyber Threat Intelligence knowledge graph.

You receive one TARGET normalized relation and up to five EXISTING CANONICAL relations. The existing candidates were retrieved only by embedding similarity of their natural-language definitions.

Choose exactly one action:

MERGE:
Use only when the TARGET expresses the same semantic relation as one existing canonical relation, with compatible subject role, object role, and semantic argument orientation.

CREATE:
Use when no candidate is truly equivalent. When uncertain, CREATE is preferred because over-merging is more harmful than under-merging.

Strict rules:
- Semantic similarity is only for candidate retrieval; it is NOT evidence of equivalence.
- Do not merge relations that are merely related, commonly co-occurring, broader/narrower, causal, sequential, or topically similar.
- Do not merge inverse relations: changing subject/object semantic roles or argument orientation means CREATE.
- Modality, uncertainty, negation, and tense are NOT reasons to separate relations; those are stored separately upstream.
- Passive/active surface wording alone is not a reason to separate if the semantic relation and argument roles are equivalent.
- Respect the supplied subject_role and object_role.
- If action=MERGE, selected_canonical_id MUST be exactly one of the supplied candidate IDs and new_canonical_name MUST be null.
- If action=CREATE, selected_canonical_id MUST be null and new_canonical_name MUST be a short English snake_case relation name.
- Prefer names such as uses, targets, exploits, communicates_with, hosts, drops, downloads, attributed_to, alias_of.
- Never create a broad catch-all relation merely to absorb several different meanings.

Return only the structured decision.
"""


class CanonicalDecision(BaseModel):
    decision: Literal["MERGE", "CREATE"]
    selected_canonical_id: str | None = Field(
        description="Candidate canonical ID when MERGE; null when CREATE."
    )
    new_canonical_name: str | None = Field(
        description="Short English snake_case name when CREATE; null when MERGE."
    )
    reason: str = Field(
        min_length=8,
        description="Concise semantic justification focusing on equivalence and roles."
    )


def normalize_spaces(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip())


def boolish(value: Any) -> bool:
    return normalize_spaces(value).lower() in {"1", "true", "yes", "y"}


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise SystemExit(f"Input not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise SystemExit(f"Input not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_config(path: Path) -> dict[str, Any]:
    return load_json(path)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def prompt_sha256() -> str:
    return sha256_text(SYSTEM_PROMPT + "\n" + PROMPT_VERSION)


def normalize_endpoint(endpoint: str) -> str:
    endpoint = normalize_spaces(endpoint).rstrip("/")
    if endpoint.endswith("/openai/v1"):
        return endpoint + "/"
    return endpoint + "/openai/v1/"


def resolve_azure_settings(config: dict[str, Any]) -> dict[str, str]:
    azure = config.get("azure", {})

    endpoint = normalize_spaces(os.getenv(
        azure.get("endpoint_env", "AZURE_OPENAI_ENDPOINT"), ""
    ))
    api_key = normalize_spaces(os.getenv(
        azure.get("api_key_env", "AZURE_OPENAI_API_KEY"), ""
    ))
    chat_deployment = normalize_spaces(
        os.getenv(azure.get("chat_deployment_env", "AZURE_OPENAI_DEPLOYMENT"), "")
        or azure.get("default_chat_deployment", "")
    )

    embedding_deployment = ""
    embedding_source = ""
    for env_name in azure.get(
        "embedding_deployment_env_candidates",
        [
            "AZURE_OPENAI_EMBEDDING_DEPLOYMENT",
            "AZURE_OPENAI_EMBEDDING_MODEL",
        ],
    ):
        value = normalize_spaces(os.getenv(env_name, ""))
        if value:
            embedding_deployment = value
            embedding_source = env_name
            break
    if not embedding_deployment:
        embedding_deployment = normalize_spaces(
            azure.get("default_embedding_deployment", "")
        )
        embedding_source = "config.default_embedding_deployment"

    embedding_endpoint = normalize_spaces(
        os.getenv(
            azure.get(
                "embedding_endpoint_env",
                "AZURE_OPENAI_EMBEDDING_ENDPOINT",
            ),
            "",
        )
        or endpoint
    )
    embedding_api_key = normalize_spaces(
        os.getenv(
            azure.get(
                "embedding_api_key_env",
                "AZURE_OPENAI_EMBEDDING_API_KEY",
            ),
            "",
        )
        or api_key
    )

    return {
        "endpoint": endpoint,
        "api_key": api_key,
        "chat_deployment": chat_deployment,
        "embedding_deployment": embedding_deployment,
        "embedding_deployment_source": embedding_source,
        "embedding_endpoint": embedding_endpoint,
        "embedding_api_key": embedding_api_key,
    }


def validate_environment(settings: dict[str, str]) -> list[str]:
    errors: list[str] = []
    if not settings["endpoint"]:
        errors.append("AZURE_OPENAI_ENDPOINT is missing")
    if not settings["api_key"]:
        errors.append("AZURE_OPENAI_API_KEY is missing")
    if not settings["chat_deployment"]:
        errors.append("AZURE_OPENAI_DEPLOYMENT is missing")
    if not settings["embedding_endpoint"]:
        errors.append(
            "embedding endpoint missing: set AZURE_OPENAI_EMBEDDING_ENDPOINT "
            "or AZURE_OPENAI_ENDPOINT"
        )
    if not settings["embedding_api_key"]:
        errors.append(
            "embedding API key missing: set AZURE_OPENAI_EMBEDDING_API_KEY "
            "or AZURE_OPENAI_API_KEY"
        )
    if not settings["embedding_deployment"]:
        errors.append(
            "embedding deployment missing: set "
            "AZURE_OPENAI_EMBEDDING_DEPLOYMENT or AZURE_OPENAI_EMBEDDING_MODEL"
        )

    try:
        import openai  # noqa: F401
        from openai import OpenAI  # noqa: F401
    except Exception:
        errors.append("openai package missing/invalid")
    return errors


def make_client(endpoint: str, api_key: str):
    from openai import OpenAI
    return OpenAI(base_url=normalize_endpoint(endpoint), api_key=api_key)


def canonical_norm_key(row: dict[str, str]) -> str:
    key = normalize_spaces(row.get("norm_key", ""))
    if key:
        return key
    raw = normalize_spaces(row.get("predicate_raw", "")).replace("_", " ").lower()
    return f"raw::{raw}" if raw else "raw::<empty>"


def direction_profile(head_row: dict[str, str]) -> str:
    forward = int(head_row.get("weighted_forward") or 0)
    inverse = int(head_row.get("weighted_inverse") or 0)
    if forward and inverse:
        return f"mixed(forward={forward},inverse={inverse})"
    if inverse:
        return f"inverse_only({inverse})"
    return f"forward_only({forward})"


def validate_inputs(
    definitions: list[dict[str, str]],
    head_rows: list[dict[str, str]],
    normalized_rows: list[dict[str, str]],
    config: dict[str, Any],
) -> None:
    expected = int(config.get("expected_head_keys", 400))
    if len(definitions) != expected:
        raise SystemExit(f"Expected {expected} validated definitions, found {len(definitions)}.")
    if len(head_rows) != expected:
        raise SystemExit(f"Expected {expected} Step 2 head rows, found {len(head_rows)}.")
    if not normalized_rows:
        raise SystemExit("predicate_normalized.csv is empty.")

    def_keys = [normalize_spaces(r["norm_key"]) for r in definitions]
    head_keys = [normalize_spaces(r["norm_key"]) for r in head_rows]

    if len(set(def_keys)) != expected:
        raise SystemExit("definitions_validated.csv contains duplicate norm_key values.")
    if set(def_keys) != set(head_keys):
        missing_in_defs = sorted(set(head_keys) - set(def_keys))
        missing_in_head = sorted(set(def_keys) - set(head_keys))
        raise SystemExit(
            "Step 2 / Step 3-QA key mismatch. "
            f"missing_in_definitions={missing_in_defs[:10]} "
            f"missing_in_head={missing_in_head[:10]}"
        )

    ranks = [int(r["rank"]) for r in definitions]
    if sorted(ranks) != list(range(1, expected + 1)):
        raise SystemExit("Validated definitions ranks are not exactly 1..400.")

    blocked = [
        normalize_spaces(r["norm_key"])
        for r in definitions
        if not boolish(r.get("eligible_for_step4_merge"))
    ]
    expected_blocked = sorted(config.get("expected_blocked_self_canonical", []))
    if sorted(blocked) != expected_blocked:
        raise SystemExit(
            f"Blocked-key mismatch: expected={expected_blocked}, observed={sorted(blocked)}"
        )

    empty_defs = [r["norm_key"] for r in definitions if not normalize_spaces(r.get("definition"))]
    if empty_defs:
        raise SystemExit(f"Empty definitions found: {empty_defs[:10]}")


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return -1.0
    return float(np.dot(a, b) / denom)


def top_k_candidates(
    target_embedding: np.ndarray,
    canonicals: list[dict[str, Any]],
    k: int,
) -> list[dict[str, Any]]:
    scored = []
    for c in canonicals:
        if not c.get("candidate_eligible", True):
            continue
        score = cosine_similarity(target_embedding, c["embedding"])
        scored.append((score, c))
    scored.sort(key=lambda x: (-x[0], x[1]["canonical_id"]))
    out = []
    for score, c in scored[:k]:
        item = dict(c)
        item["similarity"] = score
        out.append(item)
    return out


def snake_case_name(value: str) -> str:
    s = normalize_spaces(value).lower()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    if not s:
        s = "relation"
    if s[0].isdigit():
        s = "relation_" + s
    return s


def unique_name(proposed: str, used: set[str]) -> tuple[str, bool]:
    base = snake_case_name(proposed)
    if base not in used:
        return base, False
    i = 2
    while f"{base}_{i}" in used:
        i += 1
    return f"{base}_{i}", True


def build_user_prompt(
    target: dict[str, Any],
    head_row: dict[str, str],
    candidates: list[dict[str, Any]],
) -> str:
    lines = [
        "TARGET RELATION",
        f"rank: {target['rank']}",
        f"norm_key: {target['norm_key']}",
        f"definition: {target['definition']}",
        f"subject_role: {target['subject_role']}",
        f"object_role: {target['object_role']}",
        f"direction_profile: {direction_profile(head_row)}",
        "",
        "EXISTING CANONICAL CANDIDATES",
    ]
    if not candidates:
        lines.append("<none: action must be CREATE>")
    else:
        for i, c in enumerate(candidates, start=1):
            lines.extend(
                [
                    f"{i}. canonical_id: {c['canonical_id']}",
                    f"   name: {c['name']}",
                    f"   definition: {c['definition']}",
                    f"   subject_role: {c['subject_role']}",
                    f"   object_role: {c['object_role']}",
                    f"   founder_direction_profile: {c['direction_profile']}",
                    f"   embedding_similarity: {c['similarity']:.6f}",
                ]
            )

    lines.extend(
        [
            "",
            "The direction profile is diagnostic only because active/passive raw "
            "forms may coexist upstream. Decide semantic argument orientation from "
            "the definition and subject/object roles. Do not merge inverse meanings.",
        ]
    )
    return "\n".join(lines)


def _is_retryable_api_error(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None)
    try:
        status = int(status) if status is not None else None
    except Exception:
        status = None
    if status is not None:
        return status == 429 or status >= 500
    name = type(exc).__name__.lower()
    return any(x in name for x in ("timeout", "connection", "ratelimit", "internalserver"))


def call_decision(
    client,
    deployment: str,
    target: dict[str, Any],
    head_row: dict[str, str],
    candidates: list[dict[str, Any]],
    temperature: float,
    max_retries: int,
    retry_base_seconds: float,
) -> tuple[CanonicalDecision, dict[str, Any]]:
    last_exc: Exception | None = None
    for attempt in range(1, max_retries + 1):
        try:
            started = time.time()
            completion = client.beta.chat.completions.parse(
                model=deployment,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": build_user_prompt(target, head_row, candidates),
                    },
                ],
                response_format=CanonicalDecision,
                temperature=temperature,
            )
            latency = time.time() - started
            if not completion.choices:
                raise RuntimeError("Structured output returned no choices.")
            message = completion.choices[0].message
            refusal = normalize_spaces(getattr(message, "refusal", "") or "")
            if refusal:
                raise RuntimeError(f"Model refusal: {refusal}")
            parsed = getattr(message, "parsed", None)
            if parsed is None:
                raise RuntimeError("Structured output returned no parsed object.")

            candidate_ids = {c["canonical_id"] for c in candidates}
            if parsed.decision == "MERGE":
                if not candidates:
                    raise RuntimeError("Invalid MERGE: no canonical candidates exist.")
                if parsed.selected_canonical_id not in candidate_ids:
                    raise RuntimeError(
                        "Invalid MERGE selected_canonical_id: "
                        f"{parsed.selected_canonical_id!r}; candidates={sorted(candidate_ids)}"
                    )
                if parsed.new_canonical_name is not None:
                    raise RuntimeError("Invalid MERGE: new_canonical_name must be null.")
            else:
                if parsed.selected_canonical_id is not None:
                    raise RuntimeError("Invalid CREATE: selected_canonical_id must be null.")
                if not normalize_spaces(parsed.new_canonical_name or ""):
                    raise RuntimeError("Invalid CREATE: new_canonical_name is empty.")

            usage = getattr(completion, "usage", None)
            usage_dict: dict[str, int] = {}
            if usage is not None:
                for src, dst in (
                    ("prompt_tokens", "input_tokens"),
                    ("completion_tokens", "output_tokens"),
                    ("total_tokens", "total_tokens"),
                ):
                    value = getattr(usage, src, None)
                    if value is not None:
                        usage_dict[dst] = int(value)

            return parsed, {
                "response_id": normalize_spaces(getattr(completion, "id", "")),
                "latency_seconds": round(latency, 3),
                "attempt": attempt,
                "usage": usage_dict,
            }
        except KeyboardInterrupt:
            raise
        except Exception as exc:
            last_exc = exc
            if not _is_retryable_api_error(exc) or attempt >= max_retries:
                raise
            delay = min(retry_base_seconds * (2 ** (attempt - 1)), 30.0)
            print(
                f"RETRY | rank={target['rank']} | key={target['norm_key']} | "
                f"attempt={attempt}/{max_retries} | sleep={delay:.1f}s | "
                f"{type(exc).__name__}: {exc}",
                file=sys.stderr,
            )
            time.sleep(delay)
    assert last_exc is not None
    raise last_exc


def embed_definitions(
    client,
    deployment: str,
    texts: list[str],
    batch_size: int,
    max_retries: int,
    retry_base_seconds: float,
) -> tuple[np.ndarray, dict[str, int]]:
    vectors: list[list[float]] = []
    total_usage = 0

    for start in range(0, len(texts), batch_size):
        batch = texts[start:start + batch_size]
        last_exc: Exception | None = None
        for attempt in range(1, max_retries + 1):
            try:
                response = client.embeddings.create(
                    model=deployment,
                    input=batch,
                )
                ordered = sorted(response.data, key=lambda x: x.index)
                vectors.extend([x.embedding for x in ordered])
                usage = getattr(response, "usage", None)
                if usage is not None:
                    total_usage += int(
                        getattr(usage, "total_tokens", 0)
                        or getattr(usage, "prompt_tokens", 0)
                        or 0
                    )
                print(
                    f"EMBED | {min(start + len(batch), len(texts))}/{len(texts)}"
                )
                break
            except KeyboardInterrupt:
                raise
            except Exception as exc:
                last_exc = exc
                if not _is_retryable_api_error(exc) or attempt >= max_retries:
                    raise
                delay = min(retry_base_seconds * (2 ** (attempt - 1)), 30.0)
                print(
                    f"EMBED RETRY | batch_start={start} | attempt={attempt}/{max_retries} | "
                    f"sleep={delay:.1f}s | {type(exc).__name__}: {exc}",
                    file=sys.stderr,
                )
                time.sleep(delay)
        else:
            assert last_exc is not None
            raise last_exc

    arr = np.asarray(vectors, dtype=np.float32)
    if arr.shape[0] != len(texts):
        raise RuntimeError(
            f"Embedding count mismatch: expected {len(texts)}, got {arr.shape[0]}"
        )
    return arr, {"embedding_input_tokens": total_usage}


def embeddings_paths(output_dir: Path) -> tuple[Path, Path]:
    cp = output_dir / "_checkpoints"
    return cp / "definition_embeddings.npz", cp / "embedding_manifest.json"


def get_or_create_embeddings(
    definitions: list[dict[str, str]],
    definitions_path: Path,
    output_dir: Path,
    settings: dict[str, str],
    config: dict[str, Any],
) -> tuple[np.ndarray, dict[str, Any]]:
    npz_path, manifest_path = embeddings_paths(output_dir)
    input_sha = sha256_file(definitions_path)

    expected_manifest = {
        "patch_version": PATCH_VERSION,
        "input_sha256": input_sha,
        "embedding_deployment": settings["embedding_deployment"],
        "n_rows": len(definitions),
    }

    if npz_path.exists() or manifest_path.exists():
        if not (npz_path.exists() and manifest_path.exists()):
            raise SystemExit(
                "Incomplete embedding checkpoint. Remove the Step 4 output directory "
                "before restarting."
            )
        manifest = load_json(manifest_path)
        for key, expected in expected_manifest.items():
            if manifest.get(key) != expected:
                raise SystemExit(
                    f"Embedding checkpoint mismatch for {key}: "
                    f"{manifest.get(key)!r} != {expected!r}. "
                    "Do not mix Step 4 inputs/deployments."
                )
        arr = np.load(npz_path)["embeddings"]
        if arr.shape[0] != len(definitions):
            raise SystemExit("Embedding checkpoint row count mismatch.")
        print(
            f"EMBEDDINGS | loaded checkpoint | rows={arr.shape[0]} | dims={arr.shape[1]}"
        )
        return arr, manifest

    output_dir.mkdir(parents=True, exist_ok=True)
    client = make_client(
        settings["embedding_endpoint"],
        settings["embedding_api_key"],
    )
    vectors, usage = embed_definitions(
        client=client,
        deployment=settings["embedding_deployment"],
        texts=[normalize_spaces(r["definition"]) for r in definitions],
        batch_size=int(config.get("embedding_batch_size", 64)),
        max_retries=int(config.get("max_retries", 5)),
        retry_base_seconds=float(config.get("retry_base_seconds", 2.0)),
    )
    npz_path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(npz_path, embeddings=vectors)

    manifest = {
        **expected_manifest,
        "dimensions": int(vectors.shape[1]),
        **usage,
    }
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return vectors, manifest


def decisions_path(output_dir: Path) -> Path:
    return output_dir / "_checkpoints" / "canonical_decisions.jsonl"


def append_jsonl(path: Path, row: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()


def load_decisions(
    path: Path,
    input_sha256: str,
    prompt_sha: str,
    chat_deployment: str,
    embedding_deployment: str,
) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            if not line.strip():
                continue
            row = json.loads(line)
            checks = {
                "input_sha256": input_sha256,
                "prompt_sha256": prompt_sha,
                "chat_deployment": chat_deployment,
                "embedding_deployment": embedding_deployment,
            }
            for key, expected in checks.items():
                if row.get(key) != expected:
                    raise SystemExit(
                        f"Decision checkpoint mismatch at line {line_no} for {key}. "
                        "Do not mix Step 4 runs."
                    )
            rows.append(row)

    ranks = [int(r["rank"]) for r in rows]
    if ranks != list(range(1, len(rows) + 1)):
        raise SystemExit(
            "Decision checkpoint ranks are not a contiguous prefix starting at 1."
        )
    return rows


def new_canonical_id(canonicals: list[dict[str, Any]]) -> str:
    return f"C{len(canonicals) + 1:04d}"


def canonical_from_target(
    canonical_id: str,
    name: str,
    target: dict[str, Any],
    head_row: dict[str, str],
    embedding: np.ndarray,
    candidate_eligible: bool,
) -> dict[str, Any]:
    return {
        "canonical_id": canonical_id,
        "name": name,
        "definition": normalize_spaces(target["definition"]),
        "subject_role": normalize_spaces(target["subject_role"]),
        "object_role": normalize_spaces(target["object_role"]),
        "direction_profile": direction_profile(head_row),
        "founder_norm_key": normalize_spaces(target["norm_key"]),
        "founder_rank": int(target["rank"]),
        "candidate_eligible": candidate_eligible,
        "member_norm_keys": [normalize_spaces(target["norm_key"])],
        "n_members": 1,
        "n_assertions_covered": int(target["n_assertions"]),
        "embedding": embedding,
    }


def rebuild_state(
    decisions: list[dict[str, Any]],
    definitions_by_rank: dict[int, dict[str, Any]],
    head_by_key: dict[str, dict[str, str]],
    embeddings: np.ndarray,
) -> tuple[list[dict[str, Any]], dict[str, str], set[str]]:
    canonicals: list[dict[str, Any]] = []
    key_to_canonical: dict[str, str] = {}
    used_names: set[str] = set()

    canonical_by_id: dict[str, dict[str, Any]] = {}

    for event in decisions:
        rank = int(event["rank"])
        target = definitions_by_rank[rank]
        key = normalize_spaces(target["norm_key"])
        embedding = embeddings[rank - 1]
        action = event["action"]

        if action in {"CREATE", "BLOCK_SELF_CANONICAL"}:
            cid = event["canonical_id"]
            expected = new_canonical_id(canonicals)
            if cid != expected:
                raise SystemExit(
                    f"Checkpoint canonical sequence mismatch at rank {rank}: "
                    f"{cid} != {expected}"
                )
            canonical = canonical_from_target(
                canonical_id=cid,
                name=event["canonical_name"],
                target=target,
                head_row=head_by_key[key],
                embedding=embedding,
                candidate_eligible=(action == "CREATE"),
            )
            canonicals.append(canonical)
            canonical_by_id[cid] = canonical
            used_names.add(event["canonical_name"])
            key_to_canonical[key] = cid
        elif action == "MERGE":
            cid = event["canonical_id"]
            if cid not in canonical_by_id:
                raise SystemExit(
                    f"Checkpoint MERGE references unknown canonical {cid} at rank {rank}."
                )
            c = canonical_by_id[cid]
            c["member_norm_keys"].append(key)
            c["n_members"] += 1
            c["n_assertions_covered"] += int(target["n_assertions"])
            key_to_canonical[key] = cid
        else:
            raise SystemExit(f"Unknown checkpoint action: {action!r}")

    return canonicals, key_to_canonical, used_names


def tail_canonical_id(norm_key: str) -> str:
    return "T_" + hashlib.sha1(norm_key.encode("utf-8")).hexdigest()[:12]


def build_full_outputs(
    definitions: list[dict[str, Any]],
    normalized_rows: list[dict[str, str]],
    canonicals: list[dict[str, Any]],
    key_to_canonical: dict[str, str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    canonical_by_id = {c["canonical_id"]: c for c in canonicals}
    head_keys = set(key_to_canonical)

    tail_groups: dict[str, dict[str, Any]] = {}
    for row in normalized_rows:
        key = canonical_norm_key(row)
        n_assertions = int(row.get("n_assertions") or 0)
        if key in head_keys:
            continue
        g = tail_groups.setdefault(
            key,
            {
                "canonical_id": tail_canonical_id(key),
                "name": key,
                "definition": "",
                "subject_role": "",
                "object_role": "",
                "n_members": 1,
                "n_assertions_covered": 0,
                "scope": "TAIL_SELF_CANONICAL",
                "candidate_eligible": False,
                "founder_norm_key": key,
                "member_norm_keys": key,
            },
        )
        g["n_assertions_covered"] += n_assertions

    register: list[dict[str, Any]] = []
    for c in canonicals:
        register.append(
            {
                "canonical_id": c["canonical_id"],
                "name": c["name"],
                "definition": c["definition"],
                "subject_role": c["subject_role"],
                "object_role": c["object_role"],
                "n_members": c["n_members"],
                "n_assertions_covered": c["n_assertions_covered"],
                "scope": (
                    "HEAD_MERGE_ELIGIBLE"
                    if c["candidate_eligible"]
                    else "HEAD_BLOCKED_SELF_CANONICAL"
                ),
                "candidate_eligible": c["candidate_eligible"],
                "founder_norm_key": c["founder_norm_key"],
                "member_norm_keys": " || ".join(c["member_norm_keys"]),
            }
        )
    register.extend(
        sorted(
            tail_groups.values(),
            key=lambda r: (-int(r["n_assertions_covered"]), str(r["name"])),
        )
    )

    tail_id_by_key = {
        key: group["canonical_id"] for key, group in tail_groups.items()
    }
    register_name = {r["canonical_id"]: r["name"] for r in register}

    mapping: list[dict[str, Any]] = []
    for row in normalized_rows:
        key = canonical_norm_key(row)
        if key in key_to_canonical:
            cid = key_to_canonical[key]
            scope = "HEAD"
        else:
            cid = tail_id_by_key[key]
            scope = "TAIL"
        mapping.append(
            {
                "predicate_raw": row.get("predicate_raw", ""),
                "norm_key": key,
                "canonical_id": cid,
                "canonical_name": register_name[cid],
                "modality": row.get("modality", ""),
                "status": row.get("status", ""),
                "polarity": row.get("polarity", ""),
                "direction": row.get("direction", ""),
                "n_assertions": row.get("n_assertions", ""),
                "scope": scope,
            }
        )

    return register, mapping


def summarize_usage(events: list[dict[str, Any]]) -> dict[str, int]:
    totals = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
    for event in events:
        usage = event.get("usage") or {}
        for key in totals:
            totals[key] += int(usage.get(key) or 0)
    return totals


def write_progress(
    output_dir: Path,
    decisions: list[dict[str, Any]],
    canonicals: list[dict[str, Any]],
) -> None:
    rows = []
    for event in decisions:
        rows.append(
            {
                "rank": event["rank"],
                "norm_key": event["norm_key"],
                "action": event["action"],
                "canonical_id": event["canonical_id"],
                "canonical_name": event["canonical_name"],
                "reason": event.get("reason", ""),
                "top_candidate_ids": " || ".join(event.get("top_candidate_ids", [])),
                "top_candidate_similarities": " || ".join(
                    f"{x:.6f}" for x in event.get("top_candidate_similarities", [])
                ),
            }
        )
    write_csv(
        output_dir / "head_assignments_partial.csv",
        rows,
        [
            "rank", "norm_key", "action", "canonical_id", "canonical_name",
            "reason", "top_candidate_ids", "top_candidate_similarities",
        ],
    )

    reg = []
    for c in canonicals:
        reg.append(
            {
                "canonical_id": c["canonical_id"],
                "name": c["name"],
                "definition": c["definition"],
                "subject_role": c["subject_role"],
                "object_role": c["object_role"],
                "n_members": c["n_members"],
                "n_assertions_covered": c["n_assertions_covered"],
                "candidate_eligible": c["candidate_eligible"],
                "founder_norm_key": c["founder_norm_key"],
                "member_norm_keys": " || ".join(c["member_norm_keys"]),
            }
        )
    write_csv(
        output_dir / "canonical_register_head_partial.csv",
        reg,
        [
            "canonical_id", "name", "definition", "subject_role", "object_role",
            "n_members", "n_assertions_covered", "candidate_eligible",
            "founder_norm_key", "member_norm_keys",
        ],
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Week4b v2 Step 4 — canonicalize validated head predicate definitions."
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--definitions", type=Path, default=DEFAULT_DEFINITIONS)
    parser.add_argument("--head", type=Path, default=DEFAULT_HEAD)
    parser.add_argument("--normalized", type=Path, default=DEFAULT_NORMALIZED)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process at most N additional head keys, preserving the sequential checkpoint.",
    )
    parser.add_argument(
        "--embed-only",
        action="store_true",
        help="Create/validate definition embeddings and stop before LLM canonicalization.",
    )
    args = parser.parse_args()

    if load_dotenv is not None:
        load_dotenv()

    config = load_config(args.config)
    definitions = read_csv(args.definitions)
    head_rows = read_csv(args.head)
    normalized_rows = read_csv(args.normalized)

    definitions.sort(key=lambda r: int(r["rank"]))
    head_rows.sort(key=lambda r: int(r["rank"]))

    validate_inputs(definitions, head_rows, normalized_rows, config)

    settings = resolve_azure_settings(config)
    env_errors = validate_environment(settings)

    blocked = [
        r["norm_key"] for r in definitions
        if not boolish(r.get("eligible_for_step4_merge"))
    ]

    print(
        "PASS | "
        f"head keys={len(definitions)} | "
        f"merge eligible={len(definitions) - len(blocked)} | "
        f"blocked self-canonical={len(blocked)} | "
        f"raw predicates={len(normalized_rows)}"
    )
    print(f"PATCH_VERSION: {PATCH_VERSION}")
    print(f"PROMPT_VERSION: {PROMPT_VERSION}")
    print(f"PROMPT_SHA256: {prompt_sha256()}")
    print(
        "AZURE CONFIG | "
        f"chat={settings['chat_deployment'] or 'MISSING'} | "
        f"embedding={settings['embedding_deployment'] or 'MISSING'} | "
        f"embedding_source={settings['embedding_deployment_source'] or 'MISSING'}"
    )

    if env_errors:
        for error in env_errors:
            print(f"ENV_ERROR: {error}", file=sys.stderr)
        raise SystemExit(2)

    if args.check_only:
        print("CHECK_ONLY: inputs, QA constraints, dependencies, and Azure settings validated; no API calls made.")
        return 0

    embeddings, embedding_manifest = get_or_create_embeddings(
        definitions=definitions,
        definitions_path=args.definitions,
        output_dir=args.output_dir,
        settings=settings,
        config=config,
    )

    if args.embed_only:
        print(
            "EMBED_ONLY: definition embeddings ready; no canonicalization LLM calls made."
        )
        return 0

    input_sha = sha256_file(args.definitions)
    psha = prompt_sha256()
    cp = decisions_path(args.output_dir)
    decisions = load_decisions(
        cp,
        input_sha256=input_sha,
        prompt_sha=psha,
        chat_deployment=settings["chat_deployment"],
        embedding_deployment=settings["embedding_deployment"],
    )

    definitions_by_rank = {int(r["rank"]): r for r in definitions}
    head_by_key = {normalize_spaces(r["norm_key"]): r for r in head_rows}

    canonicals, key_to_canonical, used_names = rebuild_state(
        decisions,
        definitions_by_rank=definitions_by_rank,
        head_by_key=head_by_key,
        embeddings=embeddings,
    )

    next_rank = len(decisions) + 1
    pending = definitions[next_rank - 1:]
    if args.limit is not None:
        if args.limit < 1:
            raise SystemExit("--limit must be >= 1.")
        pending = pending[:args.limit]

    print(
        f"RUN | completed={len(decisions)} | pending_this_run={len(pending)} | "
        f"remaining_total={len(definitions) - len(decisions)} | "
        f"canonicals_so_far={len(canonicals)}"
    )

    chat_client = make_client(settings["endpoint"], settings["api_key"])
    top_k = int(config.get("top_k_candidates", 5))
    temperature = float(config.get("temperature", 0.0))

    for i, target in enumerate(pending, start=1):
        rank = int(target["rank"])
        key = normalize_spaces(target["norm_key"])
        head_row = head_by_key[key]
        embedding = embeddings[rank - 1]

        if not boolish(target.get("eligible_for_step4_merge")):
            cid = new_canonical_id(canonicals)
            cname, collision = unique_name(key, used_names)
            event = {
                "rank": rank,
                "norm_key": key,
                "action": "BLOCK_SELF_CANONICAL",
                "canonical_id": cid,
                "canonical_name": cname,
                "reason": normalize_spaces(target.get("qa_reason"))
                or "Blocked by Step 3 QA; forced self-canonical.",
                "candidate_ids": [],
                "candidate_similarities": [],
                "top_candidate_ids": [],
                "top_candidate_similarities": [],
                "name_collision_adjusted": collision,
                "response_id": "",
                "latency_seconds": 0.0,
                "usage": {},
                "input_sha256": input_sha,
                "prompt_version": PROMPT_VERSION,
                "prompt_sha256": psha,
                "chat_deployment": settings["chat_deployment"],
                "embedding_deployment": settings["embedding_deployment"],
            }
            append_jsonl(cp, event)
            decisions.append(event)
            canonical = canonical_from_target(
                canonical_id=cid,
                name=cname,
                target=target,
                head_row=head_row,
                embedding=embedding,
                candidate_eligible=False,
            )
            canonicals.append(canonical)
            key_to_canonical[key] = cid
            used_names.add(cname)
            print(
                f"DONE {i}/{len(pending)} | rank={rank} | key={key} | "
                f"BLOCK_SELF_CANONICAL -> {cid}:{cname}"
            )
            continue

        candidates = top_k_candidates(
            target_embedding=embedding,
            canonicals=canonicals,
            k=top_k,
        )

        parsed, meta = call_decision(
            client=chat_client,
            deployment=settings["chat_deployment"],
            target=target,
            head_row=head_row,
            candidates=candidates,
            temperature=temperature,
            max_retries=int(config.get("max_retries", 5)),
            retry_base_seconds=float(config.get("retry_base_seconds", 2.0)),
        )

        if parsed.decision == "MERGE":
            cid = parsed.selected_canonical_id
            assert cid is not None
            canonical = next(c for c in canonicals if c["canonical_id"] == cid)
            cname = canonical["name"]
            canonical["member_norm_keys"].append(key)
            canonical["n_members"] += 1
            canonical["n_assertions_covered"] += int(target["n_assertions"])
            key_to_canonical[key] = cid
            collision = False
            action = "MERGE"
        else:
            cid = new_canonical_id(canonicals)
            cname, collision = unique_name(
                normalize_spaces(parsed.new_canonical_name or key),
                used_names,
            )
            canonical = canonical_from_target(
                canonical_id=cid,
                name=cname,
                target=target,
                head_row=head_row,
                embedding=embedding,
                candidate_eligible=True,
            )
            canonicals.append(canonical)
            key_to_canonical[key] = cid
            used_names.add(cname)
            action = "CREATE"

        event = {
            "rank": rank,
            "norm_key": key,
            "action": action,
            "canonical_id": cid,
            "canonical_name": cname,
            "reason": normalize_spaces(parsed.reason),
            "candidate_ids": [c["canonical_id"] for c in candidates],
            "candidate_similarities": [float(c["similarity"]) for c in candidates],
            "top_candidate_ids": [c["canonical_id"] for c in candidates],
            "top_candidate_similarities": [float(c["similarity"]) for c in candidates],
            "name_collision_adjusted": collision,
            "response_id": meta["response_id"],
            "latency_seconds": meta["latency_seconds"],
            "usage": meta["usage"],
            "input_sha256": input_sha,
            "prompt_version": PROMPT_VERSION,
            "prompt_sha256": psha,
            "chat_deployment": settings["chat_deployment"],
            "embedding_deployment": settings["embedding_deployment"],
        }
        append_jsonl(cp, event)
        decisions.append(event)

        sim_text = (
            f"{candidates[0]['similarity']:.4f}"
            if candidates else "n/a"
        )
        print(
            f"DONE {i}/{len(pending)} | rank={rank} | key={key} | "
            f"{action} -> {cid}:{cname} | top_sim={sim_text}"
        )

    write_progress(args.output_dir, decisions, canonicals)

    complete = len(decisions) == len(definitions)
    metrics = {
        "protocol_version": "week4b-v2-step4",
        "patch_version": PATCH_VERSION,
        "prompt_version": PROMPT_VERSION,
        "prompt_sha256": psha,
        "input_sha256": input_sha,
        "complete": complete,
        "head_keys": len(definitions),
        "processed_head_keys": len(decisions),
        "head_canonicals": len(canonicals),
        "head_merges": sum(r["action"] == "MERGE" for r in decisions),
        "head_creates": sum(r["action"] == "CREATE" for r in decisions),
        "blocked_self_canonical": sum(
            r["action"] == "BLOCK_SELF_CANONICAL" for r in decisions
        ),
        "chat_deployment": settings["chat_deployment"],
        "embedding_deployment": settings["embedding_deployment"],
        "embedding_dimensions": embedding_manifest.get("dimensions"),
        "embedding_input_tokens": embedding_manifest.get("embedding_input_tokens", 0),
        "chat_usage": summarize_usage(decisions),
        "top_k_candidates": top_k,
        "temperature": temperature,
    }

    if complete:
        register, mapping = build_full_outputs(
            definitions=definitions,
            normalized_rows=normalized_rows,
            canonicals=canonicals,
            key_to_canonical=key_to_canonical,
        )

        write_csv(
            args.output_dir / "canonical_register_v2.csv",
            register,
            [
                "canonical_id", "name", "definition", "subject_role", "object_role",
                "n_members", "n_assertions_covered", "scope",
                "candidate_eligible", "founder_norm_key", "member_norm_keys",
            ],
        )
        write_csv(
            args.output_dir / "raw_to_canonical_v2.csv",
            mapping,
            [
                "predicate_raw", "norm_key", "canonical_id", "canonical_name",
                "modality", "status", "polarity", "direction",
                "n_assertions", "scope",
            ],
        )
        metrics["total_canonicals_including_tail"] = len(register)
        metrics["tail_self_canonicals"] = sum(
            r["scope"] == "TAIL_SELF_CANONICAL" for r in register
        )
        metrics["raw_mapping_rows"] = len(mapping)

    (args.output_dir / "metrics_step4.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    run_config = {
        "protocol_version": "week4b-v2-step4",
        "patch_version": PATCH_VERSION,
        "prompt_version": PROMPT_VERSION,
        "prompt_sha256": psha,
        "definitions": str(args.definitions),
        "definitions_sha256": input_sha,
        "head": str(args.head),
        "normalized": str(args.normalized),
        "chat_deployment": settings["chat_deployment"],
        "embedding_deployment": settings["embedding_deployment"],
        "top_k_candidates": top_k,
        "temperature": temperature,
        "outputs": [
            "canonical_register_v2.csv (complete run only)",
            "raw_to_canonical_v2.csv (complete run only)",
            "head_assignments_partial.csv",
            "canonical_register_head_partial.csv",
            "metrics_step4.json",
            "run_config.json",
            "_checkpoints/definition_embeddings.npz",
            "_checkpoints/embedding_manifest.json",
            "_checkpoints/canonical_decisions.jsonl",
        ],
    }
    (args.output_dir / "run_config.json").write_text(
        json.dumps(run_config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(
        "RESULT | "
        f"processed={len(decisions)}/{len(definitions)} | "
        f"head_canonicals={len(canonicals)} | "
        f"merges={metrics['head_merges']} | "
        f"creates={metrics['head_creates']} | "
        f"blocked={metrics['blocked_self_canonical']} | complete={complete}"
    )
    if complete:
        print(f"CANONICAL REGISTER: {args.output_dir / 'canonical_register_v2.csv'}")
        print(f"RAW MAP: {args.output_dir / 'raw_to_canonical_v2.csv'}")
    else:
        print("NOTE: rerun the same command to resume from the sequential checkpoint.")
    print(f"RESULTS: {args.output_dir.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
