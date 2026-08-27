from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import time
from pathlib import Path
from typing import Any

import requests
import yaml


MITRE_ID_RE = re.compile(r"^G\d{4}$", re.IGNORECASE)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def normalize_alias(value: str) -> str:
    # Exact matching later is case-insensitive only. Whitespace collapse here merely
    # normalizes source formatting, while the raw spelling is retained separately.
    return re.sub(r"\s+", " ", (value or "").strip())


def dedupe_aliases(values: list[str]) -> list[str]:
    seen = set()
    result = []
    for value in values:
        value = normalize_alias(value)
        if not value:
            continue
        key = value.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(value)
    return result


def mitre_external_id(obj: dict) -> str:
    for ref in obj.get("external_references", []) or []:
        ext = (ref.get("external_id") or "").strip()
        if ext.startswith("G") and ext[1:].isdigit():
            return ext
    return ""


def parse_mitre_clusters(bundle: dict) -> tuple[list[dict], list[dict]]:
    clusters = []
    alias_rows = []

    for obj in bundle.get("objects", []):
        if obj.get("type") != "intrusion-set":
            continue
        if obj.get("revoked") is True or obj.get("x_mitre_deprecated") is True:
            continue

        name = normalize_alias(obj.get("name", ""))
        if not name:
            continue

        aliases = dedupe_aliases([name] + list(obj.get("aliases", []) or []))
        external_id = mitre_external_id(obj)
        cluster_id = external_id or obj.get("id", "")

        clusters.append({
            "source": "MITRE_ATT&CK",
            "source_cluster_id": cluster_id,
            "source_object_id": obj.get("id", ""),
            "canonical_name": name,
            "alias_count": len(aliases),
            "aliases": " || ".join(aliases),
        })

        for alias in aliases:
            alias_rows.append({
                "source": "MITRE_ATT&CK",
                "source_cluster_id": cluster_id,
                "canonical_name": name,
                "alias": alias,
                "alias_casefold": alias.casefold(),
                "alias_kind": "name",
            })

    clusters.sort(key=lambda r: (r["canonical_name"].casefold(), r["source_cluster_id"]))
    alias_rows.sort(key=lambda r: (r["canonical_name"].casefold(), r["alias"].casefold()))
    return clusters, alias_rows


def extract_malpedia_records(payload: Any) -> list[tuple[str, dict]]:
    """
    Support plausible public /api/get/actors response shapes.

    Known actor records contain:
      value, meta.synonyms, description, uuid, ...

    Fallback for an ID-only response is handled by the caller.
    """
    if isinstance(payload, dict):
        # Some APIs wrap the records.
        for wrapper in ("actors", "data", "values", "results"):
            if wrapper in payload and isinstance(payload[wrapper], (list, dict)):
                return extract_malpedia_records(payload[wrapper])

        # Most useful shape: actor_id -> metadata dict.
        if payload and all(isinstance(v, dict) for v in payload.values()):
            return [(str(k), v) for k, v in payload.items()]

        # Single actor record.
        if any(k in payload for k in ("value", "common_name", "meta", "uuid")):
            actor_id = str(payload.get("id") or payload.get("uuid") or "actor")
            return [(actor_id, payload)]

    if isinstance(payload, list):
        if payload and all(isinstance(v, dict) for v in payload):
            out = []
            for idx, rec in enumerate(payload):
                actor_id = str(rec.get("id") or rec.get("name") or rec.get("uuid") or idx)
                out.append((actor_id, rec))
            return out

    return []


def request_json(session: requests.Session, url: str, timeout: int, retries: int) -> tuple[Any, bytes]:
    last_exc = None
    for attempt in range(1, retries + 1):
        try:
            response = session.get(url, timeout=timeout)
            response.raise_for_status()
            raw = response.content
            return response.json(), raw
        except Exception as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(2 ** (attempt - 1))
    raise RuntimeError(f"Failed GET {url}: {type(last_exc).__name__}: {last_exc}")


def parse_malpedia_clusters(records: list[tuple[str, dict]]) -> tuple[list[dict], list[dict]]:
    clusters = []
    alias_rows = []

    for actor_id, rec in records:
        canonical = normalize_alias(
            rec.get("value")
            or rec.get("common_name")
            or rec.get("name")
            or actor_id
        )
        if not canonical:
            continue

        meta = rec.get("meta") or {}
        synonyms = meta.get("synonyms") or rec.get("synonyms") or rec.get("aliases") or []
        if isinstance(synonyms, str):
            synonyms = [synonyms]

        all_aliases = dedupe_aliases([canonical] + list(synonyms))
        name_aliases = []
        identifier_aliases = []

        for alias in all_aliases:
            if MITRE_ID_RE.fullmatch(alias):
                identifier_aliases.append(alias)
            else:
                name_aliases.append(alias)

        source_cluster_id = str(
            actor_id
            or rec.get("uuid")
            or canonical
        )

        clusters.append({
            "source": "Malpedia",
            "source_cluster_id": source_cluster_id,
            "source_object_uuid": rec.get("uuid", ""),
            "canonical_name": canonical,
            "name_alias_count": len(name_aliases),
            "identifier_alias_count": len(identifier_aliases),
            "name_aliases": " || ".join(name_aliases),
            "identifier_aliases": " || ".join(identifier_aliases),
        })

        for alias in name_aliases:
            alias_rows.append({
                "source": "Malpedia",
                "source_cluster_id": source_cluster_id,
                "canonical_name": canonical,
                "alias": alias,
                "alias_casefold": alias.casefold(),
                "alias_kind": "name",
            })

        for alias in identifier_aliases:
            alias_rows.append({
                "source": "Malpedia",
                "source_cluster_id": source_cluster_id,
                "canonical_name": canonical,
                "alias": alias,
                "alias_casefold": alias.casefold(),
                "alias_kind": "mitre_external_id",
            })

    clusters.sort(key=lambda r: (r["canonical_name"].casefold(), r["source_cluster_id"]))
    alias_rows.sort(key=lambda r: (r["canonical_name"].casefold(), r["alias"].casefold()))
    return clusters, alias_rows


def fetch_malpedia_actors_with_fallback(
    session: requests.Session,
    base_url: str,
    timeout: int,
    retries: int,
    pause_seconds: float,
) -> tuple[Any, bytes, str]:
    all_url = f"{base_url.rstrip('/')}/get/actors"
    payload, raw = request_json(session, all_url, timeout, retries)
    records = extract_malpedia_records(payload)
    if records:
        return payload, raw, "get_actors_bulk"

    # Fallback: list IDs, then retrieve each actor.
    list_url = f"{base_url.rstrip('/')}/list/actors"
    ids_payload, _ = request_json(session, list_url, timeout, retries)

    if isinstance(ids_payload, dict):
        actor_ids = list(ids_payload.keys())
    elif isinstance(ids_payload, list):
        actor_ids = [str(x) for x in ids_payload]
    else:
        raise RuntimeError(
            "Malpedia /get/actors response was not parseable and /list/actors "
            "did not return a list/dict."
        )

    combined = {}
    for idx, actor_id in enumerate(actor_ids, start=1):
        url = f"{base_url.rstrip('/')}/get/actor/{actor_id}"
        actor_payload, _ = request_json(session, url, timeout, retries)
        combined[actor_id] = actor_payload
        if idx % 50 == 0:
            print(f"  Malpedia fallback: {idx}/{len(actor_ids)} actors")
        if pause_seconds:
            time.sleep(pause_seconds)

    raw_combined = json.dumps(combined, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return combined, raw_combined, "list_plus_get_actor_fallback"


def cross_source_exact_overlaps(mitre_aliases: list[dict], malpedia_aliases: list[dict]) -> list[dict]:
    m_by_alias = {}
    p_by_alias = {}

    for row in mitre_aliases:
        if row["alias_kind"] != "name":
            continue
        m_by_alias.setdefault(row["alias_casefold"], []).append(row)

    for row in malpedia_aliases:
        if row["alias_kind"] != "name":
            continue
        p_by_alias.setdefault(row["alias_casefold"], []).append(row)

    overlaps = []
    for alias_key in sorted(set(m_by_alias) & set(p_by_alias)):
        for m in m_by_alias[alias_key]:
            for p in p_by_alias[alias_key]:
                overlaps.append({
                    "shared_alias": m["alias"],
                    "shared_alias_casefold": alias_key,
                    "mitre_cluster_id": m["source_cluster_id"],
                    "mitre_canonical_name": m["canonical_name"],
                    "malpedia_cluster_id": p["source_cluster_id"],
                    "malpedia_canonical_name": p["canonical_name"],
                })
    return overlaps


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg_path = Path(args.config)
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    raw_root = Path(cfg["paths"]["raw_reference_dir"])
    output_dir = Path(cfg["paths"]["output_dir"])
    raw_root.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    timeout = int(cfg["network"]["timeout_seconds"])
    retries = int(cfg["network"]["retries"])
    pause = float(cfg["network"]["malpedia_fallback_pause_seconds"])

    session = requests.Session()
    session.headers.update({
        "User-Agent": "cti-kg-thesis/1.0 (+academic research; reference alias snapshot)"
    })

    print("Downloading pinned MITRE ATT&CK Enterprise snapshot...")
    mitre_url = cfg["sources"]["mitre_enterprise_url"]
    mitre_payload, mitre_raw = request_json(session, mitre_url, timeout, retries)
    mitre_path = raw_root / "mitre" / Path(mitre_url).name
    mitre_path.parent.mkdir(parents=True, exist_ok=True)
    mitre_path.write_bytes(mitre_raw)
    mitre_clusters, mitre_aliases = parse_mitre_clusters(mitre_payload)

    print("Downloading Malpedia public version metadata...")
    malpedia_base = cfg["sources"]["malpedia_api_base"].rstrip("/")
    version_payload, version_raw = request_json(
        session, f"{malpedia_base}/get/version", timeout, retries
    )
    malpedia_dir = raw_root / "malpedia"
    malpedia_dir.mkdir(parents=True, exist_ok=True)
    (malpedia_dir / "version.json").write_bytes(version_raw)

    print("Downloading Malpedia public actor metadata...")
    actors_payload, actors_raw, malpedia_method = fetch_malpedia_actors_with_fallback(
        session, malpedia_base, timeout, retries, pause
    )
    (malpedia_dir / "actors.json").write_bytes(actors_raw)

    records = extract_malpedia_records(actors_payload)
    if not records:
        raise SystemExit("Malpedia actor metadata was downloaded but could not be parsed.")

    malpedia_clusters, malpedia_aliases = parse_malpedia_clusters(records)
    overlaps = cross_source_exact_overlaps(mitre_aliases, malpedia_aliases)

    write_csv(
        output_dir / "mitre_actor_clusters.csv",
        mitre_clusters,
        [
            "source", "source_cluster_id", "source_object_id",
            "canonical_name", "alias_count", "aliases",
        ],
    )
    write_csv(
        output_dir / "malpedia_actor_clusters.csv",
        malpedia_clusters,
        [
            "source", "source_cluster_id", "source_object_uuid", "canonical_name",
            "name_alias_count", "identifier_alias_count",
            "name_aliases", "identifier_aliases",
        ],
    )

    alias_inventory = mitre_aliases + malpedia_aliases
    write_csv(
        output_dir / "alias_inventory.csv",
        alias_inventory,
        [
            "source", "source_cluster_id", "canonical_name",
            "alias", "alias_casefold", "alias_kind",
        ],
    )
    write_csv(
        output_dir / "cross_source_exact_overlap.csv",
        overlaps,
        [
            "shared_alias", "shared_alias_casefold",
            "mitre_cluster_id", "mitre_canonical_name",
            "malpedia_cluster_id", "malpedia_canonical_name",
        ],
    )

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": cfg["experiment"]["seed"],
        "sources": {
            "mitre": {
                "url": mitre_url,
                "sha256": sha256_bytes(mitre_raw),
                "active_intrusion_set_clusters": len(mitre_clusters),
                "name_alias_rows": len(mitre_aliases),
            },
            "malpedia": {
                "api_base": malpedia_base,
                "version_response": version_payload,
                "version_sha256": sha256_bytes(version_raw),
                "actors_sha256": sha256_bytes(actors_raw),
                "acquisition_method": malpedia_method,
                "actor_clusters": len(malpedia_clusters),
                "alias_rows_total": len(malpedia_aliases),
                "name_alias_rows": sum(
                    1 for r in malpedia_aliases if r["alias_kind"] == "name"
                ),
                "mitre_identifier_alias_rows": sum(
                    1 for r in malpedia_aliases
                    if r["alias_kind"] == "mitre_external_id"
                ),
            },
        },
        "cross_source_exact_alias_overlap_rows": len(overlaps),
        "non_contamination_rule": (
            "OPTION_A: MITRE/Malpedia aliases are reference/evaluation data only and "
            "must not be fed to the final entity resolver as input features."
        ),
        "important_note": (
            "No corpus report is searched in this step. This step freezes and audits "
            "the two external alias reference sources before exact matching."
        ),
    }
    (output_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\nWEEK1_ALIAS_SOURCES_PREPARE_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {output_dir}")
    print("\nNEXT_ACTION: inspect source counts and overlap before corpus matching.")


if __name__ == "__main__":
    main()
