from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import random
import re
import statistics
import unicodedata
import zipfile
from collections import defaultdict
from pathlib import Path

import yaml

TOKEN_RE = re.compile(r"[a-z0-9]+(?:[._:/-][a-z0-9]+)*", re.IGNORECASE)
PRIME_64 = 18446744073709551557  # largest prime < 2^64


def load_config(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def decode_text(raw: bytes) -> str:
    return raw.decode("utf-8", errors="replace")


def normalize_text(text: str) -> list[str]:
    """Generic normalization for duplicate detection; does not alter source files."""
    text = html.unescape(text)
    text = unicodedata.normalize("NFKC", text).lower()
    return TOKEN_RE.findall(text)


def shingles(tokens: list[str], k: int) -> set[str]:
    if not tokens:
        return set()
    if len(tokens) < k:
        return {" ".join(tokens)}
    return {" ".join(tokens[i : i + k]) for i in range(len(tokens) - k + 1)}


def stable_hash64(value: str) -> int:
    digest = hashlib.blake2b(value.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, byteorder="big", signed=False) % PRIME_64


def make_permutations(num_perm: int, seed: int) -> list[tuple[int, int]]:
    rng = random.Random(seed)
    return [
        (rng.randrange(1, PRIME_64), rng.randrange(0, PRIME_64))
        for _ in range(num_perm)
    ]


def minhash_signature(shingle_set: set[str], permutations: list[tuple[int, int]]) -> tuple[int, ...]:
    if not shingle_set:
        return tuple([PRIME_64] * len(permutations))
    base_hashes = [stable_hash64(s) for s in shingle_set]
    return tuple(
        min((a * x + b) % PRIME_64 for x in base_hashes)
        for a, b in permutations
    )


def minhash_similarity(sig_a: tuple[int, ...], sig_b: tuple[int, ...]) -> float:
    if not sig_a or len(sig_a) != len(sig_b):
        return 0.0
    equal = sum(1 for a, b in zip(sig_a, sig_b) if a == b)
    return equal / len(sig_a)


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def choose_exact_representatives(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """Keep exactly one report from each exact-duplicate group."""
    kept: list[dict] = []
    dropped: list[dict] = []
    seen_groups: set[str] = set()

    for row in sorted(rows, key=lambda r: r["archive_path"]):
        group = (row.get("exact_duplicate_group") or "").strip()
        is_dup = str(row.get("exact_duplicate", "")).strip().lower() == "true"
        if is_dup and group:
            if group in seen_groups:
                dropped.append(row)
                continue
            seen_groups.add(group)
        kept.append(row)
    return kept, dropped


def connected_components(nodes: list[str], edges: list[tuple[str, str]]) -> list[list[str]]:
    graph: dict[str, set[str]] = defaultdict(set)
    for n in nodes:
        graph[n]
    for a, b in edges:
        graph[a].add(b)
        graph[b].add(a)

    visited: set[str] = set()
    comps: list[list[str]] = []
    for start in nodes:
        if start in visited:
            continue
        stack = [start]
        comp: list[str] = []
        visited.add(start)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for nxt in sorted(graph[cur]):
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append(nxt)
        if len(comp) > 1:
            comps.append(sorted(comp))
    return sorted(comps, key=lambda c: (-len(c), c))


def main() -> None:
    parser = argparse.ArgumentParser(description="Week 1 near-duplicate detection using word shingles + MinHash")
    parser.add_argument("--config", default="configs/week1_near_duplicates.yaml")
    args = parser.parse_args()

    cfg = load_config(Path(args.config))
    seed = int(cfg["experiment"]["seed"])
    source_zip = Path(cfg["input"]["source_zip"])
    inventory_csv = Path(cfg["input"]["inventory_csv"])
    output_dir = Path(cfg["output"]["directory"])

    k = int(cfg["method"]["shingle_size_words"])
    num_perm = int(cfg["method"]["num_minhash_permutations"])
    candidate_threshold = float(cfg["thresholds"]["candidate_jaccard"])
    likely_threshold = float(cfg["thresholds"]["likely_near_duplicate_jaccard"])
    strong_threshold = float(cfg["thresholds"]["strong_near_duplicate_jaccard"])
    review_top_n = int(cfg["output"].get("manual_review_top_n", 30))

    if not source_zip.exists():
        raise SystemExit(f"Input ZIP not found: {source_zip}")
    if not inventory_csv.exists():
        raise SystemExit(
            f"Inventory not found: {inventory_csv}\n"
            "Run: python src\\week1_inventory.py"
        )

    inventory_rows = read_csv(inventory_csv)
    unique_rows, exact_dropped = choose_exact_representatives(inventory_rows)

    permutations = make_permutations(num_perm, seed)
    docs: dict[str, dict] = {}

    with zipfile.ZipFile(source_zip) as zf:
        for row in unique_rows:
            path = row["archive_path"]
            raw = zf.read(path)
            text = decode_text(raw)
            tokens = normalize_text(text)
            shingle_set = shingles(tokens, k)
            docs[row["report_id"]] = {
                "row": row,
                "tokens": tokens,
                "shingles": shingle_set,
                "signature": minhash_signature(shingle_set, permutations),
            }

    report_ids = sorted(docs)
    pair_rows: list[dict] = []
    all_exact_scores: list[float] = []

    for i, a_id in enumerate(report_ids):
        for b_id in report_ids[i + 1 :]:
            a = docs[a_id]
            b = docs[b_id]
            est = minhash_similarity(a["signature"], b["signature"])
            exact = jaccard(a["shingles"], b["shingles"])
            all_exact_scores.append(exact)

            if exact < candidate_threshold and est < candidate_threshold:
                continue

            arow, brow = a["row"], b["row"]
            if exact >= strong_threshold:
                classification = "STRONG_NEAR_DUPLICATE"
            elif exact >= likely_threshold:
                classification = "LIKELY_NEAR_DUPLICATE"
            else:
                classification = "CANDIDATE"

            pair_rows.append(
                {
                    "report_id_a": a_id,
                    "vendor_a": arow["vendor"],
                    "date_a": arow["path_date"],
                    "title_a": arow["title_candidate"],
                    "archive_path_a": arow["archive_path"],
                    "report_id_b": b_id,
                    "vendor_b": brow["vendor"],
                    "date_b": brow["path_date"],
                    "title_b": brow["title_candidate"],
                    "archive_path_b": brow["archive_path"],
                    "minhash_similarity": round(est, 6),
                    "exact_jaccard": round(exact, 6),
                    "classification": classification,
                }
            )

    pair_rows.sort(key=lambda r: (-float(r["exact_jaccard"]), -float(r["minhash_similarity"]), r["report_id_a"], r["report_id_b"]))

    likely_pairs = [r for r in pair_rows if float(r["exact_jaccard"]) >= likely_threshold]
    strong_pairs = [r for r in pair_rows if float(r["exact_jaccard"]) >= strong_threshold]

    edges = [(r["report_id_a"], r["report_id_b"]) for r in likely_pairs]
    components = connected_components(report_ids, edges)
    cluster_rows = []
    for idx, comp in enumerate(components, start=1):
        cluster_rows.append(
            {
                "cluster_id": f"near-{idx:03d}",
                "size": len(comp),
                "report_ids": comp,
                "reports": [
                    {
                        "report_id": rid,
                        "vendor": docs[rid]["row"]["vendor"],
                        "path_date": docs[rid]["row"]["path_date"],
                        "title_candidate": docs[rid]["row"]["title_candidate"],
                        "archive_path": docs[rid]["row"]["archive_path"],
                    }
                    for rid in comp
                ],
            }
        )

    review_source = pair_rows[:review_top_n]
    manual_review = [
        {
            **row,
            "human_decision": "",
            "notes": "",
        }
        for row in review_source
    ]

    summary = {
        "experiment_id": cfg["experiment"]["id"],
        "seed": seed,
        "source_zip": str(source_zip),
        "inventory_csv": str(inventory_csv),
        "input_reports_from_inventory": len(inventory_rows),
        "exact_duplicate_extra_files_excluded": len(exact_dropped),
        "reports_compared_after_exact_dedup": len(unique_rows),
        "pairwise_comparisons": len(report_ids) * (len(report_ids) - 1) // 2,
        "method": {
            "normalization": "NFKC + lowercase + generic tokenization",
            "shingle_size_words": k,
            "minhash_permutations": num_perm,
            "exact_jaccard_used_for_final_candidate ranking": True,
        },
        "thresholds": {
            "candidate_jaccard": candidate_threshold,
            "likely_near_duplicate_jaccard": likely_threshold,
            "strong_near_duplicate_jaccard": strong_threshold,
        },
        "candidate_pairs": len(pair_rows),
        "likely_near_duplicate_pairs": len(likely_pairs),
        "strong_near_duplicate_pairs": len(strong_pairs),
        "likely_near_duplicate_clusters": len(components),
        "manual_review_pairs_written": len(manual_review),
        "exact_jaccard_all_pairs": {
            "median": statistics.median(all_exact_scores) if all_exact_scores else 0.0,
            "mean": statistics.mean(all_exact_scores) if all_exact_scores else 0.0,
            "max": max(all_exact_scores) if all_exact_scores else 0.0,
        },
        "important_note": (
            "Near-duplicate candidates are not removed automatically. "
            "Manual review is required before producing the cleaned corpus manifest."
        ),
    }

    fields = [
        "report_id_a", "vendor_a", "date_a", "title_a", "archive_path_a",
        "report_id_b", "vendor_b", "date_b", "title_b", "archive_path_b",
        "minhash_similarity", "exact_jaccard", "classification",
    ]
    write_csv(output_dir / "near_duplicate_pairs.csv", pair_rows, fields)
    write_csv(output_dir / "manual_near_duplicate_review.csv", manual_review, fields + ["human_decision", "notes"])
    write_json(output_dir / "near_duplicate_clusters.json", cluster_rows)
    write_json(output_dir / "summary.json", summary)

    # Keep a manifest of the 96 exact-deduplicated reports used in this stage.
    write_csv(
        output_dir / "exact_deduplicated_manifest.csv",
        unique_rows,
        list(inventory_rows[0].keys()) if inventory_rows else [],
    )

    print("WEEK1_NEAR_DUPLICATES_OK")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"Outputs written to: {output_dir}")
    print("\nNEXT_ACTION: open manual_near_duplicate_review.csv and review the candidate pairs before removing anything.")


if __name__ == "__main__":
    main()
