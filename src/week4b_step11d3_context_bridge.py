from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

STEP = "Week 4b - STEP 11D.3"
INPUT_BASE = Path("outputs/week4/week4b/week4b-embedding-input-v1")
INPUTS = {
    "entity_relations": INPUT_BASE / "embedding_input_entity_relations_v1.csv",
    "event_arguments": INPUT_BASE / "embedding_input_event_arguments_v1.csv",
}
MEMBER_CANDIDATES = [
    Path("outputs/week4/week4b/week4b-semantic-audit-v1/members_review_template_538.csv"),
    Path("outputs/week4/week4b/week4b-semantic-review-v1/review_members.csv"),
]
OUT_REL = Path("outputs/week4/week4b/week4b-context-bridge-v1")

# Ordine conservativo: prima l'output autorevole combinato, poi le varianti grounding/test.
SOURCE_PRIORITY = [
    ("entity_relations", Path("outputs/week2/extraction_test20_v5_2_authoritative_combined/entity_relations.csv"), "relation_label"),
    ("event_arguments", Path("outputs/week2/extraction_test20_v5_2_authoritative_combined/event_arguments.csv"), "role_label"),
    ("entity_relations", Path("outputs/week2/extraction_test20_v5_2_grounding_r1/entity_relations.csv"), "relation_label"),
    ("event_arguments", Path("outputs/week2/extraction_test20_v5_2_grounding_r1/event_arguments.csv"), "role_label"),
    ("entity_relations", Path("outputs/week2/extraction_test20_v5_2/entity_relations.csv"), "relation_label"),
    ("event_arguments", Path("outputs/week2/extraction_test20_v5_2/event_arguments.csv"), "role_label"),
    ("entity_relations", Path("outputs/week2/extraction_test20_v4_grounding_r1/relation_assertions.csv"), "relation_label"),
    ("event_arguments", Path("outputs/week2/extraction_test20_v4_grounding_r1/relation_assertions.csv"), "relation_label"),
    ("entity_relations", Path("outputs/week2/extraction_test20_v4/relation_assertions.csv"), "relation_label"),
    ("event_arguments", Path("outputs/week2/extraction_test20_v4/relation_assertions.csv"), "relation_label"),
]

EVIDENCE_FIELDS = ("evidence_text", "context", "sentence", "source_text", "span_text", "text")
KEY_FIELDS = (
    "report_id", "document_id", "doc_id", "chunk_id", "local_id", "relation_id",
    "event_id", "relation_candidate_id", "candidate_id", "assertion_id", "assertion_index",
)
MAX_CONTEXTS_PER_PREDICATE_PER_SOURCE = 5


def root_dir() -> Path:
    candidates = (Path.cwd(), Path(__file__).resolve().parent.parent)
    for root in candidates:
        if all((root/p).is_file() for p in INPUTS.values()):
            return root
    raise SystemExit("Root progetto non trovata o input Week 4b mancanti.")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def clean_text(v) -> str:
    if pd.isna(v):
        return ""
    return str(v).strip()


def exact_key(v) -> str:
    # SOLO exact matching dopo trim. Nessun casefold/fuzzy/embedding.
    return clean_text(v)


def choose_evidence_col(columns) -> str | None:
    lower = {str(c).lower(): c for c in columns}
    for name in EVIDENCE_FIELDS:
        if name in lower:
            return lower[name]
    return None


def load_inputs(root: Path):
    frames = {}
    for scope, rel in INPUTS.items():
        path = root / rel
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        required = {"predicate_id", "predicate_raw"}
        missing = required - set(df.columns)
        if missing:
            raise SystemExit(f"{path}: colonne mancanti {sorted(missing)}")
        if df["predicate_id"].duplicated().any():
            raise SystemExit(f"{path}: predicate_id duplicati.")
        frames[scope] = df
        print(f"INPUT PASS {scope}: {len(df):,} predicati | SHA256={sha256_file(path)[:16]}...")
    return frames


def find_members(root: Path):
    for rel in MEMBER_CANDIDATES:
        p = root / rel
        if p.is_file():
            df = pd.read_csv(p, dtype=str, keep_default_na=False)
            if {"predicate_id", "universe"}.issubset(df.columns):
                return p, df
    return None, None


def inspect_sources(root: Path):
    found = []
    for priority, (scope, rel, pred_col) in enumerate(SOURCE_PRIORITY, start=1):
        p = root / rel
        if not p.is_file():
            continue
        df = pd.read_csv(p, dtype=str, keep_default_na=False)
        if pred_col not in df.columns:
            continue
        evidence = choose_evidence_col(df.columns)
        key_cols = [c for c in KEY_FIELDS if c in df.columns]
        found.append({
            "priority": priority, "scope": scope, "path": p, "relative": rel,
            "predicate_col": pred_col, "evidence_col": evidence, "key_cols": key_cols, "df": df,
        })
    return found


def build_bridge(inputs, sources):
    detail_rows = []
    summary_rows = []

    for scope, inp in inputs.items():
        srcs = [s for s in sources if s["scope"] == scope]
        for _, r in inp.iterrows():
            pid = clean_text(r["predicate_id"])
            raw = exact_key(r["predicate_raw"])
            total_exact = 0
            total_with_evidence = 0
            evidence_examples = []
            source_hits = []

            for s in srcs:
                sdf = s["df"]
                mask = sdf[s["predicate_col"]].map(exact_key) == raw
                hit = sdf.loc[mask]
                if hit.empty:
                    continue

                exact_count = len(hit)
                evcol = s["evidence_col"]
                if evcol:
                    with_ev = hit[hit[evcol].map(clean_text) != ""]
                else:
                    with_ev = hit.iloc[0:0]

                total_exact += exact_count
                total_with_evidence += len(with_ev)
                source_hits.append(f'{s["relative"]}:{exact_count}')

                for source_row, (_, hr) in enumerate(with_ev.head(MAX_CONTEXTS_PER_PREDICATE_PER_SOURCE).iterrows(), start=1):
                    ev = clean_text(hr[evcol])
                    key_data = {k: clean_text(hr[k]) for k in s["key_cols"]}
                    detail_rows.append({
                        "universe": scope,
                        "predicate_id": pid,
                        "predicate_raw": raw,
                        "source_priority": s["priority"],
                        "source_file": str(s["relative"]),
                        "source_predicate_column": s["predicate_col"],
                        "source_evidence_column": evcol or "",
                        "source_exact_matches": exact_count,
                        "source_matches_with_evidence": len(with_ev),
                        "candidate_context_rank": source_row,
                        "evidence_text_candidate": ev,
                        "available_keys_json": json.dumps(key_data, ensure_ascii=False, sort_keys=True),
                        "provenance_certified": "NO",
                    })
                    if len(evidence_examples) < 3:
                        evidence_examples.append(ev)

            if total_with_evidence == 0:
                status = "NO_EXACT_CONTEXT"
            elif total_with_evidence == 1:
                status = "UNIQUE_EXACT_CONTEXT_CANDIDATE"
            else:
                status = "MULTI_EXACT_CONTEXT_CANDIDATES"

            summary_rows.append({
                "universe": scope,
                "predicate_id": pid,
                "predicate_raw": raw,
                "context_status": status,
                "exact_rows_all_sources": total_exact,
                "exact_rows_with_evidence": total_with_evidence,
                "source_hits": " || ".join(source_hits),
                "context_example_1": evidence_examples[0] if len(evidence_examples) > 0 else "",
                "context_example_2": evidence_examples[1] if len(evidence_examples) > 1 else "",
                "context_example_3": evidence_examples[2] if len(evidence_examples) > 2 else "",
                "provenance_certified": "NO",
            })

    return pd.DataFrame(summary_rows), pd.DataFrame(detail_rows)


def build_cluster_review(members, summary):
    if members is None:
        return pd.DataFrame()
    m = members.copy()
    # Gestisce nomi usati negli step precedenti.
    if "universe" not in m.columns and "scope" in m.columns:
        m["universe"] = m["scope"]
    keep = ["universe", "predicate_id"]
    s = summary.copy()
    out = m.merge(s, on=keep, how="left", suffixes=("", "_bridge"))
    return out


def write_report(out: Path, inputs, sources, summary, details, members_path):
    counts = summary["context_status"].value_counts().to_dict()
    lines = [
        "# Week 4b — STEP 11D.3: context bridge conservativo",
        "",
        "**Stato:** contesti candidati per revisione semantica; NON provenance certificata; nessun merge.",
        "",
        "## Regole metodologiche",
        "",
        "- Join SOLO per uguaglianza esatta di `predicate_raw` dopo trim.",
        "- Nessun casefold, fuzzy matching, embedding similarity o sinonimia.",
        "- Un match testuale serve solo a mostrare contesti reali in revisione.",
        "- Anche `UNIQUE_EXACT_CONTEXT_CANDIDATE` resta NON certificato finché non esiste una chiave di asserzione/report derivata dalla pipeline.",
        "",
        "## Input",
        "",
    ]
    for scope, df in inputs.items():
        lines.append(f"- `{scope}`: **{len(df)}** predicati.")
    lines += [
        f"- Sorgenti Week 2 effettivamente trovate: **{len(sources)}**.",
        f"- File membri STEP 11C: `{members_path}`." if members_path else "- File membri STEP 11C: non trovato.",
        "",
        "## Copertura dei contesti candidati",
        "",
    ]
    for k in ("UNIQUE_EXACT_CONTEXT_CANDIDATE", "MULTI_EXACT_CONTEXT_CANDIDATES", "NO_EXACT_CONTEXT"):
        lines.append(f"- `{k}`: **{counts.get(k,0)}** predicati.")
    lines += [
        "",
        f"- Righe di contesto candidate esportate: **{len(details)}**.",
        "",
        "## Interpretazione",
        "",
        "Questo step non risolve la provenance. Rende però disponibile il testo reale degli output di estrazione per controllare se i gruppi HDBSCAN stanno unendo relazioni semanticamente equivalenti o solo tematicamente vicine.",
        "",
        "## Prossimo passo",
        "",
        "Usare `cluster_context_review.csv` per la revisione dei 538 membri del pilot. Prima si valutano i gruppi prioritari e i controesempi già individuati; solo dopo si decide se ritoccare i parametri del clustering o passare alla canonicalizzazione assistita.",
    ]
    (out/"step11d3_results.md").write_text("\n".join(lines), encoding="utf-8")


def export(root: Path, inputs, sources):
    out = root / OUT_REL
    out.mkdir(parents=True, exist_ok=True)
    summary, details = build_bridge(inputs, sources)
    members_path, members = find_members(root)
    cluster_review = build_cluster_review(members, summary)

    summary.to_csv(out/"context_bridge_summary.csv", index=False, encoding="utf-8-sig")
    details.to_csv(out/"context_bridge_candidates.csv", index=False, encoding="utf-8-sig")
    if not cluster_review.empty:
        cluster_review.to_csv(out/"cluster_context_review.csv", index=False, encoding="utf-8-sig")

    source_inventory = pd.DataFrame([{
        "priority": s["priority"], "universe": s["scope"], "source_file": str(s["relative"]),
        "predicate_column": s["predicate_col"], "evidence_column": s["evidence_col"] or "",
        "key_columns": ";".join(s["key_cols"]), "rows": len(s["df"]),
    } for s in sources])
    source_inventory.to_csv(out/"context_source_inventory.csv", index=False, encoding="utf-8-sig")

    write_report(out, inputs, sources, summary, details, str(members_path.relative_to(root)) if members_path else None)

    manifest = {
        "step": STEP,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "method": "exact predicate_raw text bridge; trim only; no fuzzy/casefold/embedding similarity",
        "provenance_certified": False,
        "inputs": {scope: {
            "file": str(INPUTS[scope]), "rows": len(df),
            "sha256": sha256_file(root/INPUTS[scope])
        } for scope, df in inputs.items()},
        "outputs": {
            "context_bridge_summary_rows": len(summary),
            "context_bridge_candidates_rows": len(details),
            "cluster_context_review_rows": len(cluster_review),
        }
    }
    (out/"manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"EXPORT PASS: {out}")
    print("  summary =", len(summary), "| context candidates =", len(details), "| cluster review =", len(cluster_review))
    print("STOP: questi sono contesti candidati, NON provenance certificata e NON autorizzano merge automatici.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-only", action="store_true")
    ap.add_argument("--discover", action="store_true")
    ap.add_argument("--export", action="store_true")
    args = ap.parse_args()

    root = root_dir()
    inputs = load_inputs(root)
    sources = inspect_sources(root)

    if args.check_only:
        print(f"CHECK-ONLY PASS: {len(sources)} sorgenti prioritarie trovate; nessun output scritto; zero Azure.")
        return

    if args.discover:
        print(f"DISCOVERY: {len(sources)} sorgenti prioritarie disponibili.")
        for s in sources:
            print(f'  [{s["priority"]}] {s["scope"]} | {s["relative"]} | pred={s["predicate_col"]} | evidence={s["evidence_col"] or "-"} | keys={";".join(s["key_cols"]) or "-"}')
        print("DISCOVER PASS: nessun output scritto.")
        return

    if args.export:
        export(root, inputs, sources)
        return

    ap.print_help()


if __name__ == "__main__":
    main()
