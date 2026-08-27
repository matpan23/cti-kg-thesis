from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import statistics
import zipfile
from collections import Counter, defaultdict, deque
from pathlib import Path

import pymupdf
import yaml
from rapidfuzz import fuzz


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"Missing required file: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [dict(r) for r in csv.DictReader(f)]


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def collapse_ws(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha1_bytes(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


class DSU:
    def __init__(self, items):
        self.parent = {x: x for x in items}
        self.rank = {x: 0 for x in items}

    def find(self, x):
        p = self.parent[x]
        if p != x:
            self.parent[x] = self.find(p)
        return self.parent[x]

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self.rank[ra] < self.rank[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rank[ra] == self.rank[rb]:
            self.rank[ra] += 1


class AhoCorasick:
    """
    Small pure-Python Aho-Corasick automaton.

    Patterns are lower-cased alias strings. It emits every pattern ending at
    each character, so overlapping actor aliases are preserved.
    """
    def __init__(self, patterns: list[str]):
        self.next = [dict()]
        self.fail = [0]
        self.out = [[]]

        for pattern in patterns:
            state = 0
            for ch in pattern:
                nxt = self.next[state].get(ch)
                if nxt is None:
                    nxt = len(self.next)
                    self.next[state][ch] = nxt
                    self.next.append({})
                    self.fail.append(0)
                    self.out.append([])
                state = nxt
            self.out[state].append(pattern)

        q = deque()
        for ch, state in self.next[0].items():
            q.append(state)
            self.fail[state] = 0

        while q:
            r = q.popleft()
            for ch, s in self.next[r].items():
                q.append(s)
                f = self.fail[r]
                while f and ch not in self.next[f]:
                    f = self.fail[f]
                self.fail[s] = self.next[f].get(ch, 0)
                self.out[s].extend(self.out[self.fail[s]])

    def iter(self, text_lower: str):
        state = 0
        for i, ch in enumerate(text_lower):
            while state and ch not in self.next[state]:
                state = self.fail[state]
            state = self.next[state].get(ch, 0)
            for pattern in self.out[state]:
                yield i, pattern


def boundary_ok(text: str, start: int, end: int, alias: str) -> bool:
    """
    Conservative token-style boundary check.

    If the alias begins/ends with an alphanumeric character, do not allow it
    to be embedded in a larger alphanumeric token.
    """
    if not alias:
        return False
    if alias[0].isalnum() and start > 0 and text[start - 1].isalnum():
        return False
    if alias[-1].isalnum() and end < len(text) and text[end].isalnum():
        return False
    return True


def windows_extended_path(path: Path) -> str:
    absolute = path if path.is_absolute() else (Path.cwd() / path)
    absolute = absolute.resolve(strict=False)
    value = str(absolute)

    if os.name != "nt":
        return value
    if value.startswith("\\\\?\\"):
        return value
    if value.startswith("\\\\"):
        return "\\\\?\\UNC\\" + value.lstrip("\\")
    return "\\\\?\\" + value


def read_bytes_robust(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as first_error:
        if os.name != "nt":
            raise
        try:
            with open(windows_extended_path(path), "rb") as f:
                return f.read()
        except OSError:
            raise first_error


def decode_panza(raw: bytes) -> str:
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="strict")
    try:
        return raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace")


def reconstruct_pdf_text(raw: bytes) -> str:
    doc = pymupdf.open(stream=raw)
    try:
        fmt = (doc.metadata or {}).get("format", "")
        if not bool(getattr(doc, "is_pdf", False)) and not str(fmt).upper().startswith("PDF"):
            raise RuntimeError(f"raw document is not recognized as PDF: {fmt!r}")

        parts = []
        sep = "\n\f\n"
        for page_no, page in enumerate(doc, start=1):
            if page_no > 1:
                parts.append(sep)
            parts.append(page.get_text("text", sort=False) or "")
        return "".join(parts)
    finally:
        doc.close()


def reconstruct_text(row: dict, panza_zip: zipfile.ZipFile) -> str:
    """
    Expanded V2 reconstruction.

    Important: do not reopen the final manifest's .txt snapshots. Reconstruct
    from immutable raw sources exactly as in expanded dedup V2 and verify the
    authoritative source_text_sha256 before alias matching.
    """
    collection = (row["collection"] or "").strip().casefold()
    expected_text_sha = (row.get("source_text_sha256") or "").strip().lower()

    if collection == "panza":
        archive_path = (row.get("source_archive_path") or "").replace("\\", "/")
        raw = panza_zip.read(archive_path)
        expected_raw = (row.get("source_document_sha256") or "").strip().lower()
        actual_raw = sha256_bytes(raw)
        if expected_raw and actual_raw != expected_raw:
            raise RuntimeError(
                f"Panza raw SHA-256 mismatch for {row['canonical_input_id']}"
            )
        text = decode_panza(raw)

    elif collection in {"aptnotes", "cybermonitor"}:
        raw_path = Path((row.get("raw_locator") or "").strip())
        raw = read_bytes_robust(raw_path)

        expected_sha1 = (row.get("source_document_sha1") or "").strip().lower()
        if expected_sha1 and sha1_bytes(raw) != expected_sha1:
            raise RuntimeError(
                f"{collection} raw SHA-1 mismatch for {row['canonical_input_id']}"
            )

        text = reconstruct_pdf_text(raw)

    else:
        raise RuntimeError(f"Unknown collection: {collection}")

    actual_text_sha = sha256_bytes(text.encode("utf-8"))
    if expected_text_sha and actual_text_sha != expected_text_sha:
        raise RuntimeError(
            f"Text SHA-256 mismatch for {row['canonical_input_id']}: "
            f"expected {expected_text_sha}, got {actual_text_sha}"
        )

    return text


def build_reference_clusters(alias_inventory: list[dict], min_alias_chars: int):
    # Keep only human-readable names. Malpedia Gxxxx identifiers were marked separately.
    names = [
        r for r in alias_inventory
        if (r.get("alias_kind") or "").strip() == "name"
        and collapse_ws(r.get("alias", ""))
    ]

    nodes = sorted({
        f"{r['source']}::{r['source_cluster_id']}"
        for r in names
    })
    dsu = DSU(nodes)

    by_alias_source = defaultdict(lambda: defaultdict(set))
    rows_by_node = defaultdict(list)

    for row in names:
        alias = collapse_ws(row["alias"])
        key = alias.lower()
        node = f"{row['source']}::{row['source_cluster_id']}"
        by_alias_source[key][row["source"]].add(node)
        rows_by_node[node].append(row)

    bridge_rows = []
    ambiguous_bridge_rows = []

    for alias_key, source_map in sorted(by_alias_source.items()):
        mitre_nodes = source_map.get("MITRE_ATT&CK", set())
        malpedia_nodes = source_map.get("Malpedia", set())

        if not mitre_nodes or not malpedia_nodes:
            continue

        if len(mitre_nodes) == 1 and len(malpedia_nodes) == 1:
            m = next(iter(mitre_nodes))
            p = next(iter(malpedia_nodes))
            dsu.union(m, p)
            bridge_rows.append({
                "alias_casefold": alias_key,
                "mitre_node": m,
                "malpedia_node": p,
                "decision": "UNION",
                "reason": "exact alias unique within each source",
            })
        else:
            ambiguous_bridge_rows.append({
                "alias_casefold": alias_key,
                "mitre_nodes": ";".join(sorted(mitre_nodes)),
                "malpedia_nodes": ";".join(sorted(malpedia_nodes)),
                "decision": "DO_NOT_UNION",
                "reason": "alias maps to multiple clusters within at least one source",
            })

    components = defaultdict(list)
    for node in nodes:
        components[dsu.find(node)].append(node)

    component_list = sorted(
        components.values(),
        key=lambda members: tuple(sorted(members))
    )

    cluster_rows = []
    alias_rows = []
    node_to_ref = {}

    for idx, members in enumerate(component_list, start=1):
        ref_id = f"REF-{idx:04d}"
        member_rows = [r for n in members for r in rows_by_node[n]]

        mitre_names = sorted({
            collapse_ws(r["canonical_name"])
            for r in member_rows
            if r["source"] == "MITRE_ATT&CK" and collapse_ws(r["canonical_name"])
        })
        malpedia_names = sorted({
            collapse_ws(r["canonical_name"])
            for r in member_rows
            if r["source"] == "Malpedia" and collapse_ws(r["canonical_name"])
        })
        canonical = mitre_names[0] if mitre_names else (malpedia_names[0] if malpedia_names else ref_id)

        aliases_by_key = defaultdict(list)
        for r in member_rows:
            alias = collapse_ws(r["alias"])
            aliases_by_key[alias.lower()].append(r)

        unique_aliases = []
        for key in sorted(aliases_by_key):
            variants = sorted({collapse_ws(r["alias"]) for r in aliases_by_key[key]})
            # Stable display spelling: shortest then lexical.
            display = sorted(variants, key=lambda x: (len(x), x.casefold(), x))[0]
            unique_aliases.append(display)

        cluster_rows.append({
            "reference_cluster_id": ref_id,
            "canonical_name": canonical,
            "member_source_clusters": ";".join(sorted(members)),
            "has_mitre": "YES" if any(n.startswith("MITRE_ATT&CK::") for n in members) else "NO",
            "has_malpedia": "YES" if any(n.startswith("Malpedia::") for n in members) else "NO",
            "alias_count": len(unique_aliases),
            "aliases": " || ".join(unique_aliases),
        })

        for node in members:
            node_to_ref[node] = ref_id

        for alias in unique_aliases:
            alias_rows.append({
                "reference_cluster_id": ref_id,
                "canonical_name": canonical,
                "alias": alias,
                "alias_lower": alias.lower(),
                "alias_length": len(alias),
                "eligible_for_gate_matching": "YES" if len(alias) >= min_alias_chars else "NO",
            })

    # If an alias remains attached to multiple reference components, it is ambiguous
    # and excluded from the primary Gate-1 matching metric.
    refs_by_alias = defaultdict(set)
    for row in alias_rows:
        if row["eligible_for_gate_matching"] == "YES":
            refs_by_alias[row["alias_lower"]].add(row["reference_cluster_id"])

    ambiguous_final_aliases = {
        alias: refs
        for alias, refs in refs_by_alias.items()
        if len(refs) > 1
    }

    for row in alias_rows:
        if row["alias_lower"] in ambiguous_final_aliases:
            row["eligible_for_gate_matching"] = "NO"

    ambiguous_final_rows = [
        {
            "alias_lower": alias,
            "reference_cluster_ids": ";".join(sorted(refs)),
            "reason": "same exact alias belongs to multiple final reference clusters",
        }
        for alias, refs in sorted(ambiguous_final_aliases.items())
    ]

    return (
        cluster_rows,
        alias_rows,
        bridge_rows,
        ambiguous_bridge_rows,
        ambiguous_final_rows,
    )


def canonical_vendor(row: dict, cfg: dict) -> tuple[str, str]:
    """
    Conservative publisher normalization for Gate 1.

    - Panza domains use the explicit domain->brand map.
    - A small explicit global alias map merges only clear publisher-name variants.
    - Fallback is case-insensitive identity: it merges case-only variants but does
      not guess that differently-worded organizations are the same.
    """
    raw = collapse_ws(row.get("publisher_raw", ""))
    collection = (row.get("collection", "") or "").strip().casefold()

    if collection == "panza":
        mapping = {
            k.casefold(): v
            for k, v in cfg["vendor_normalization"].get("panza_domain_map", {}).items()
        }
        key = raw.casefold()
        if key in mapping:
            raw = mapping[key]
            panza_rule = "panza_domain_map"
        else:
            domain = key
            if domain.startswith("www."):
                domain = domain[4:]
            raw = domain
            panza_rule = "panza_domain_fallback"
    else:
        panza_rule = None

    global_map = {
        k.casefold(): v
        for k, v in cfg["vendor_normalization"].get("global_alias_map", {}).items()
    }
    key = collapse_ws(raw).casefold()

    if key in global_map:
        return global_map[key], "global_alias_map"

    # Safe fallback: merge only capitalization variants.
    # Returning casefold keeps the counting key deterministic.
    if panza_rule:
        return key, f"{panza_rule}+casefold_identity"

    return key, "casefold_identity"


def generate_trap_cases(alias_rows: list[dict], threshold: float, limit: int):
    eligible = [
        r for r in alias_rows
        if r["eligible_for_gate_matching"] == "YES"
        and len(r["alias"]) >= 4
    ]

    # Deduplicate identical alias text within the same reference cluster.
    seen = set()
    unique = []
    for row in eligible:
        key = (row["reference_cluster_id"], row["alias_lower"])
        if key not in seen:
            seen.add(key)
            unique.append(row)

    traps = []
    for i, a in enumerate(unique):
        for b in unique[i + 1:]:
            if a["reference_cluster_id"] == b["reference_cluster_id"]:
                continue
            if a["alias_lower"] == b["alias_lower"]:
                continue

            score = float(fuzz.ratio(a["alias_lower"], b["alias_lower"]))
            if score < threshold:
                continue

            traps.append({
                "alias_a": a["alias"],
                "cluster_a": a["reference_cluster_id"],
                "canonical_a": a["canonical_name"],
                "alias_b": b["alias"],
                "cluster_b": b["reference_cluster_id"],
                "canonical_b": b["canonical_name"],
                "string_similarity_ratio": round(score, 3),
                "regression_expected": "DISTINCT_FROM",
            })

    traps.sort(
        key=lambda r: (
            -float(r["string_similarity_ratio"]),
            r["alias_a"].casefold(),
            r["alias_b"].casefold(),
        )
    )
    return traps[:limit]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    args = ap.parse_args()

    cfg_path = Path(args.config)
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    seed = int(cfg["experiment"]["seed"])

    output_dir = Path(cfg["paths"]["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)

    manifest = read_csv(Path(cfg["paths"]["final_manifest"]))
    expected_reports = int(cfg["validation"]["expected_reports"])
    if len(manifest) != expected_reports:
        raise SystemExit(
            f"Expected {expected_reports} final reports, found {len(manifest)}."
        )

    alias_inventory = read_csv(Path(cfg["paths"]["alias_inventory"]))
    min_alias_chars = int(cfg["matching"]["minimum_alias_characters"])

    (
        ref_clusters,
        ref_aliases,
        bridge_rows,
        ambiguous_bridge_rows,
        ambiguous_final_rows,
    ) = build_reference_clusters(alias_inventory, min_alias_chars)

    ref_by_id = {r["reference_cluster_id"]: r for r in ref_clusters}

    eligible_alias_rows = [
        r for r in ref_aliases
        if r["eligible_for_gate_matching"] == "YES"
    ]
    alias_to_refs = defaultdict(set)
    alias_display = defaultdict(list)
    for row in eligible_alias_rows:
        alias_to_refs[row["alias_lower"]].add(row["reference_cluster_id"])
        alias_display[row["alias_lower"]].append(row["alias"])

    # build_reference_clusters already excludes ambiguous final aliases, so exactly one ref.
    alias_to_ref = {
        alias: next(iter(refs))
        for alias, refs in alias_to_refs.items()
        if len(refs) == 1
    }
    patterns = sorted(alias_to_ref)
    automaton = AhoCorasick(patterns)

    panza_zip_path = Path(cfg["paths"]["panza_zip"])

    matches = []
    reports_by_cluster = defaultdict(set)
    aliases_by_cluster = defaultdict(set)
    raw_publishers_by_cluster = defaultdict(set)
    vendors_by_cluster = defaultdict(set)
    vendor_report_pairs = defaultdict(set)
    publisher_audit = {}

    with zipfile.ZipFile(panza_zip_path, "r") as panza_zip:
        for idx, row in enumerate(manifest, start=1):
            text = reconstruct_text(row, panza_zip)
            lower = text.lower()

            vendor, vendor_rule = canonical_vendor(row, cfg)
            publisher_raw = collapse_ws(row.get("publisher_raw", ""))

            pa_key = (row["collection"], publisher_raw, vendor)
            if pa_key not in publisher_audit:
                publisher_audit[pa_key] = {
                    "collection": row["collection"],
                    "publisher_raw": publisher_raw,
                    "canonical_vendor": vendor,
                    "vendor_normalization_rule": vendor_rule,
                    "reports_in_final_corpus": 0,
                    "alias_matches": 0,
                    "matched_reference_clusters": set(),
                }
            publisher_audit[pa_key]["reports_in_final_corpus"] += 1

            report_seen = set()
            for end_inclusive, pattern in automaton.iter(lower):
                start = end_inclusive - len(pattern) + 1
                end = end_inclusive + 1

                if not boundary_ok(text, start, end, pattern):
                    continue

                ref_id = alias_to_ref[pattern]
                occurrence_key = (ref_id, pattern, start, end)
                if occurrence_key in report_seen:
                    continue
                report_seen.add(occurrence_key)

                display_alias = sorted(
                    set(alias_display[pattern]),
                    key=lambda x: (len(x), x.casefold(), x)
                )[0]

                context_left = max(0, start - int(cfg["matching"]["context_radius_chars"]))
                context_right = min(len(text), end + int(cfg["matching"]["context_radius_chars"]))

                matches.append({
                    "report_id": row["canonical_input_id"],
                    "collection": row["collection"],
                    "publisher_raw": publisher_raw,
                    "canonical_vendor": vendor,
                    "date": row.get("date", ""),
                    "title": row.get("title", ""),
                    "reference_cluster_id": ref_id,
                    "reference_canonical_name": ref_by_id[ref_id]["canonical_name"],
                    "matched_alias": display_alias,
                    "matched_text": text[start:end],
                    "start_offset": start,
                    "end_offset": end,
                    "context": text[context_left:context_right]
                        .replace("\r", "\\r")
                        .replace("\n", "\\n"),
                })

                reports_by_cluster[ref_id].add(row["canonical_input_id"])
                aliases_by_cluster[ref_id].add(pattern)
                raw_publishers_by_cluster[ref_id].add(publisher_raw)
                vendors_by_cluster[ref_id].add(vendor)
                vendor_report_pairs[(ref_id, vendor)].add(row["canonical_input_id"])

                publisher_audit[pa_key]["alias_matches"] += 1
                publisher_audit[pa_key]["matched_reference_clusters"].add(ref_id)

            print(
                f"[{idx:03d}/{len(manifest):03d}] "
                f"{row['canonical_input_id']} actor_alias_matches={len(report_seen)}"
            )

    matches.sort(
        key=lambda r: (
            r["reference_cluster_id"],
            r["report_id"],
            int(r["start_offset"]),
            r["matched_alias"].casefold(),
        )
    )

    match_fields = [
        "report_id", "collection", "publisher_raw", "canonical_vendor", "date", "title",
        "reference_cluster_id", "reference_canonical_name", "matched_alias",
        "matched_text", "start_offset", "end_offset", "context",
    ]
    write_csv(output_dir / "alias_matches.csv", matches, match_fields)

    cluster_stats = []
    for ref in ref_clusters:
        rid = ref["reference_cluster_id"]
        reports = reports_by_cluster.get(rid, set())
        aliases = aliases_by_cluster.get(rid, set())
        raw_publishers = raw_publishers_by_cluster.get(rid, set())
        vendors = vendors_by_cluster.get(rid, set())

        cluster_stats.append({
            "reference_cluster_id": rid,
            "canonical_name": ref["canonical_name"],
            "reference_alias_count": ref["alias_count"],
            "attested": "YES" if reports else "NO",
            "distinct_aliases_attested": len(aliases),
            "distinct_reports": len(reports),
            "distinct_publishers_raw": len(raw_publishers),
            "distinct_vendors_canonical": len(vendors),
            "attested_aliases": " || ".join(sorted(aliases)),
            "canonical_vendors": " || ".join(sorted(vendors, key=str.casefold)),
            "report_ids": ";".join(sorted(reports)),
            "multi_alias_case": "YES" if len(aliases) >= 2 else "NO",
        })

    write_csv(
        output_dir / "cluster_attestation.csv",
        cluster_stats,
        [
            "reference_cluster_id", "canonical_name", "reference_alias_count", "attested",
            "distinct_aliases_attested", "distinct_reports", "distinct_publishers_raw",
            "distinct_vendors_canonical", "attested_aliases", "canonical_vendors",
            "report_ids", "multi_alias_case",
        ],
    )

    # Entity x vendor long and wide matrices.
    long_rows = []
    vendors_all = sorted(
        {v for vals in vendors_by_cluster.values() for v in vals},
        key=str.casefold,
    )
    for (rid, vendor), report_ids in sorted(
        vendor_report_pairs.items(),
        key=lambda x: (x[0][0], x[0][1].casefold()),
    ):
        long_rows.append({
            "reference_cluster_id": rid,
            "canonical_name": ref_by_id[rid]["canonical_name"],
            "canonical_vendor": vendor,
            "report_count": len(report_ids),
            "report_ids": ";".join(sorted(report_ids)),
        })

    write_csv(
        output_dir / "entity_vendor_matrix_long.csv",
        long_rows,
        [
            "reference_cluster_id", "canonical_name", "canonical_vendor",
            "report_count", "report_ids",
        ],
    )

    wide_rows = []
    for ref in ref_clusters:
        rid = ref["reference_cluster_id"]
        if not reports_by_cluster.get(rid):
            continue
        out = {
            "reference_cluster_id": rid,
            "canonical_name": ref["canonical_name"],
        }
        for vendor in vendors_all:
            out[vendor] = len(vendor_report_pairs.get((rid, vendor), set()))
        wide_rows.append(out)

    write_csv(
        output_dir / "entity_vendor_matrix_wide.csv",
        wide_rows,
        ["reference_cluster_id", "canonical_name"] + vendors_all,
    )

    publisher_rows = []
    for _, entry in sorted(
        publisher_audit.items(),
        key=lambda kv: (kv[1]["collection"], kv[1]["publisher_raw"].casefold()),
    ):
        if entry["alias_matches"] == 0:
            continue
        publisher_rows.append({
            "collection": entry["collection"],
            "publisher_raw": entry["publisher_raw"],
            "canonical_vendor": entry["canonical_vendor"],
            "vendor_normalization_rule": entry["vendor_normalization_rule"],
            "reports_in_final_corpus": entry["reports_in_final_corpus"],
            "alias_matches": entry["alias_matches"],
            "matched_reference_clusters": len(entry["matched_reference_clusters"]),
        })

    write_csv(
        output_dir / "publisher_normalization_audit.csv",
        publisher_rows,
        [
            "collection", "publisher_raw", "canonical_vendor",
            "vendor_normalization_rule", "reports_in_final_corpus",
            "alias_matches", "matched_reference_clusters",
        ],
    )

    write_csv(
        output_dir / "reference_clusters.csv",
        ref_clusters,
        [
            "reference_cluster_id", "canonical_name", "member_source_clusters",
            "has_mitre", "has_malpedia", "alias_count", "aliases",
        ],
    )
    write_csv(
        output_dir / "reference_cluster_aliases.csv",
        ref_aliases,
        [
            "reference_cluster_id", "canonical_name", "alias", "alias_lower",
            "alias_length", "eligible_for_gate_matching",
        ],
    )
    write_csv(
        output_dir / "reference_union_bridges.csv",
        bridge_rows,
        ["alias_casefold", "mitre_node", "malpedia_node", "decision", "reason"],
    )
    write_csv(
        output_dir / "ambiguous_reference_bridges.csv",
        ambiguous_bridge_rows,
        ["alias_casefold", "mitre_nodes", "malpedia_nodes", "decision", "reason"],
    )
    write_csv(
        output_dir / "ambiguous_final_aliases.csv",
        ambiguous_final_rows,
        ["alias_lower", "reference_cluster_ids", "reason"],
    )

    traps = generate_trap_cases(
        ref_aliases,
        float(cfg["trap_cases"]["similarity_threshold"]),
        int(cfg["trap_cases"]["max_cases"]),
    )
    write_csv(
        output_dir / "trap_cases.csv",
        traps,
        [
            "alias_a", "cluster_a", "canonical_a",
            "alias_b", "cluster_b", "canonical_b",
            "string_similarity_ratio", "regression_expected",
        ],
    )

    attested = [r for r in cluster_stats if r["attested"] == "YES"]
    multi_alias = [r for r in attested if int(r["distinct_aliases_attested"]) >= 2]
    raw_vendor_counts = [int(r["distinct_publishers_raw"]) for r in attested]
    canonical_vendor_counts = [int(r["distinct_vendors_canonical"]) for r in attested]
    multi_alias_vendor_counts = [
        int(r["distinct_vendors_canonical"]) for r in multi_alias
    ]

    gate_median = (
        statistics.median(canonical_vendor_counts)
        if canonical_vendor_counts else 0
    )

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": seed,
        "final_corpus_reports": len(manifest),
        "reference_construction": {
            "reference_clusters_total": len(ref_clusters),
            "eligible_name_aliases_for_matching": sum(
                1 for r in ref_aliases if r["eligible_for_gate_matching"] == "YES"
            ),
            "cross_source_union_bridges": len(bridge_rows),
            "ambiguous_cross_source_bridges_not_unioned": len(ambiguous_bridge_rows),
            "ambiguous_final_aliases_excluded_from_gate_matching": len(ambiguous_final_rows),
            "minimum_alias_characters": min_alias_chars,
        },
        "matching": {
            "exact_case_insensitive_occurrences": len(matches),
            "attested_reference_clusters": len(attested),
            "multi_alias_attested_clusters": len(multi_alias),
            "coverage_multi_alias_over_all_reference_clusters": (
                len(multi_alias) / len(ref_clusters) if ref_clusters else 0
            ),
            "coverage_multi_alias_over_attested_clusters": (
                len(multi_alias) / len(attested) if attested else 0
            ),
            "clusters_with_at_least_2_canonical_vendors": sum(
                1 for r in attested if int(r["distinct_vendors_canonical"]) >= 2
            ),
            "median_raw_publishers_per_attested_cluster": (
                statistics.median(raw_vendor_counts) if raw_vendor_counts else 0
            ),
            "median_canonical_vendors_per_attested_cluster": gate_median,
            "median_canonical_vendors_per_multi_alias_cluster": (
                statistics.median(multi_alias_vendor_counts)
                if multi_alias_vendor_counts else 0
            ),
        },
        "trap_cases": {
            "similarity_threshold": float(cfg["trap_cases"]["similarity_threshold"]),
            "cases_written": len(traps),
        },
        "gate1": {
            "report_count_requirement": 300,
            "report_count_actual": len(manifest),
            "report_count_pass": len(manifest) >= 300,
            "median_vendor_requirement": 2,
            "median_canonical_vendors_actual": gate_median,
            "median_vendor_pass_provisional": gate_median >= 2,
            "overall_status": (
                "PROVISIONAL_PASS_PENDING_PUBLISHER_AUDIT"
                if len(manifest) >= 300 and gate_median >= 2
                else "FAIL_OR_REVIEW_REQUIRED"
            ),
        },
        "non_contamination_rule": (
            "OPTION_A: reference aliases are used only for this verification/evaluation "
            "and must not become resolver input features."
        ),
        "important_note": (
            "The expanded Gate-1 vendor result is provisional until publisher_normalization_audit.csv "
            "has been inspected for accidental splitting/merging of the same publisher."
        ),
    }

    write_json(output_dir / "summary.json", summary)

    print("\nWEEK1_CROSS_VENDOR_MATCH_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {output_dir}")
    print(
        "\nNEXT_ACTION: inspect publisher_normalization_audit.csv and the provisional "
        "Gate-1 density before declaring the gate final."
    )


if __name__ == "__main__":
    main()
