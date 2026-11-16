from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

STEP = "Week 4b - STEP 11D.3.1"
INPUT_BASE = Path("outputs/week4/week4b/week4b-embedding-input-v1")
INPUTS = {
    "entity_relations": INPUT_BASE / "embedding_input_entity_relations_v1.csv",
    "event_arguments": INPUT_BASE / "embedding_input_event_arguments_v1.csv",
}
MEMBER_CANDIDATES = [
    Path("outputs/week4/week4b/week4b-semantic-audit-v1/members_review_template_538.csv"),
    Path("outputs/week4/week4b/week4b-semantic-review-v1/review_members.csv"),
]
OUT_REL = Path("outputs/week4/week4b/week4b-context-bridge-v2")

PREDICATE_SOURCES = [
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
KEY_FIELDS = ("report_id", "chunk_id", "local_id", "document_id", "doc_id", "assertion_id",
              "relation_candidate_id", "candidate_id", "relation_id", "event_id")
MAX_CONTEXTS_PER_PREDICATE = 10


def root_dir() -> Path:
    for root in (Path.cwd(), Path(__file__).resolve().parent.parent):
        if all((root / rel).is_file() for rel in INPUTS.values()):
            return root
    raise SystemExit("Root progetto non trovata oppure input Week 4b mancanti.")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def clean(v) -> str:
    if pd.isna(v):
        return ""
    return str(v).strip()


def choose_evidence(columns) -> str | None:
    by_lower = {str(c).lower(): c for c in columns}
    for c in EVIDENCE_FIELDS:
        if c in by_lower:
            return by_lower[c]
    return None


def load_inputs(root: Path):
    out = {}
    for scope, rel in INPUTS.items():
        p = root / rel
        df = pd.read_csv(p, dtype=str, keep_default_na=False)
        need = {"predicate_id", "predicate_raw"}
        miss = need - set(df.columns)
        if miss:
            raise SystemExit(f"{p}: mancano {sorted(miss)}")
        if df["predicate_id"].duplicated().any():
            raise SystemExit(f"{p}: predicate_id duplicati.")
        out[scope] = df
        print(f"INPUT PASS {scope}: {len(df):,} predicati | SHA256={sha256_file(p)[:16]}...")
    return out


def load_members(root: Path):
    for rel in MEMBER_CANDIDATES:
        p = root / rel
        if not p.is_file():
            continue
        df = pd.read_csv(p, dtype=str, keep_default_na=False)
        if "predicate_id" not in df.columns:
            continue
        if "universe" in df.columns:
            return p, df
        if "scope" in df.columns:
            df = df.copy()
            df["universe"] = df["scope"]
            return p, df
    return None, None


def load_predicate_sources(root: Path):
    result = []
    for priority, (scope, rel, pred_col) in enumerate(PREDICATE_SOURCES, start=1):
        p = root / rel
        if not p.is_file():
            continue
        df = pd.read_csv(p, dtype=str, keep_default_na=False)
        if pred_col not in df.columns:
            continue
        keys = [k for k in KEY_FIELDS if k in df.columns]
        result.append({
            "priority": priority,
            "scope": scope,
            "path": p,
            "relative": rel,
            "predicate_col": pred_col,
            "keys": keys,
            "df": df,
        })
    return result


def discover_evidence_sources(root: Path):
    roots = [root / "outputs/week2", root / "outputs/week4/week4a"]
    result = []
    seen = set()
    for rr in roots:
        if not rr.is_dir():
            continue
        for p in rr.rglob("*.csv"):
            rp = str(p.resolve()).lower()
            if rp in seen:
                continue
            seen.add(rp)
            try:
                df = pd.read_csv(p, dtype=str, keep_default_na=False)
            except Exception:
                continue
            ev = choose_evidence(df.columns)
            if not ev:
                continue
            keys = [k for k in KEY_FIELDS if k in df.columns]
            if not keys:
                continue
            result.append({
                "path": p,
                "relative": p.relative_to(root),
                "evidence_col": ev,
                "keys": keys,
                "df": df,
            })
    return result


def best_join_keys(source_keys, evidence_keys):
    common = [k for k in KEY_FIELDS if k in source_keys and k in evidence_keys]
    # Preferiamo il set più informativo disponibile. Sono comunque solo context candidates.
    preferred = [
        ["report_id", "chunk_id", "local_id"],
        ["report_id", "chunk_id", "relation_candidate_id"],
        ["report_id", "chunk_id", "assertion_id"],
        ["report_id", "chunk_id"],
        ["report_id", "local_id"],
        ["document_id", "chunk_id"],
        ["report_id", "assertion_id"],
        ["report_id", "relation_candidate_id"],
    ]
    for combo in preferred:
        if all(k in common for k in combo):
            return combo
    # una sola chiave è troppo debole: non la usiamo automaticamente
    return []


def make_index(df: pd.DataFrame, keys: list[str]):
    idx = defaultdict(list)
    for i, row in df.iterrows():
        vals = tuple(clean(row[k]) for k in keys)
        if all(vals):
            idx[vals].append(i)
    return idx


def build_bridge(inputs, pred_sources, ev_sources):
    detail = []
    summary = []

    # cache indici evidence per (file, keys)
    ev_index_cache = {}

    for scope, inp in inputs.items():
        sources = [s for s in pred_sources if s["scope"] == scope]
        # predicate -> source rows
        by_pred = []
        for s in sources:
            mapping = defaultdict(list)
            for i, row in s["df"].iterrows():
                pred = clean(row[s["predicate_col"]])
                if pred:
                    mapping[pred].append(i)
            by_pred.append((s, mapping))

        for _, pr in inp.iterrows():
            pid = clean(pr["predicate_id"])
            raw = clean(pr["predicate_raw"])
            candidate_rows = []
            seen_contexts = set()

            for s, pred_map in by_pred:
                for source_i in pred_map.get(raw, []):
                    sr = s["df"].loc[source_i]
                    for evs in ev_sources:
                        join_keys = best_join_keys(s["keys"], evs["keys"])
                        if not join_keys:
                            continue
                        cache_key = (str(evs["path"]), tuple(join_keys))
                        if cache_key not in ev_index_cache:
                            ev_index_cache[cache_key] = make_index(evs["df"], join_keys)
                        vals = tuple(clean(sr[k]) for k in join_keys)
                        if not all(vals):
                            continue
                        matches = ev_index_cache[cache_key].get(vals, [])
                        for ei in matches:
                            er = evs["df"].loc[ei]
                            evidence = clean(er[evs["evidence_col"]])
                            if not evidence:
                                continue
                            dedup_key = (str(evs["relative"]), tuple(vals), evidence)
                            if dedup_key in seen_contexts:
                                continue
                            seen_contexts.add(dedup_key)
                            candidate_rows.append({
                                "universe": scope,
                                "predicate_id": pid,
                                "predicate_raw": raw,
                                "predicate_source_priority": s["priority"],
                                "predicate_source_file": str(s["relative"]),
                                "evidence_source_file": str(evs["relative"]),
                                "join_keys": ";".join(join_keys),
                                "join_values_json": json.dumps(dict(zip(join_keys, vals)), ensure_ascii=False, sort_keys=True),
                                "evidence_text_candidate": evidence,
                                "provenance_certified": "NO",
                            })

            kept = candidate_rows[:MAX_CONTEXTS_PER_PREDICATE]
            detail.extend(kept)

            n = len(candidate_rows)
            if n == 0:
                status = "NO_KEYED_CONTEXT"
            elif n == 1:
                status = "UNIQUE_KEYED_CONTEXT_CANDIDATE"
            else:
                status = "MULTI_KEYED_CONTEXT_CANDIDATES"

            summary.append({
                "universe": scope,
                "predicate_id": pid,
                "predicate_raw": raw,
                "context_status": status,
                "keyed_context_candidates_total": n,
                "exported_context_candidates": len(kept),
                "context_example_1": kept[0]["evidence_text_candidate"] if len(kept) > 0 else "",
                "context_example_2": kept[1]["evidence_text_candidate"] if len(kept) > 1 else "",
                "context_example_3": kept[2]["evidence_text_candidate"] if len(kept) > 2 else "",
                "provenance_certified": "NO",
            })

    return pd.DataFrame(summary), pd.DataFrame(detail)


def build_cluster_review(members, summary):
    if members is None:
        return pd.DataFrame()
    cols = set(members.columns)
    if "universe" not in cols and "scope" in cols:
        members = members.copy()
        members["universe"] = members["scope"]
    return members.merge(summary, on=["universe", "predicate_id"], how="left", suffixes=("", "_bridge"))


def write_report(out: Path, inputs, psources, esources, summary, details, members_path, cluster_review):
    vc = summary["context_status"].value_counts().to_dict()
    lines = [
        "# Week 4b — STEP 11D.3.1: keyed context bridge",
        "",
        "**Stato:** contesti candidati ricostruiti tramite chiavi strutturali; NON provenance certificata; nessun merge.",
        "",
        "## Perché questo step",
        "",
        "Lo STEP 11D.3 diretto ha prodotto zero contesti perché i file con i predicati autorevoli non contengono `evidence_text`.",
        "Questi file conservano però `report_id`, `chunk_id`, `local_id` o chiavi equivalenti. Questo step usa un secondo join verso CSV con evidenza.",
        "",
        "## Vincoli",
        "",
        "- `predicate_raw` deve coincidere esattamente con il label della sorgente (solo trim).",
        "- Il secondo join richiede almeno una coppia di chiavi strutturali compatibili.",
        "- Nessun fuzzy matching, casefold, embedding similarity o LLM.",
        "- Tutti i collegamenti restano `provenance_certified=NO`.",
        "",
        "## Input",
        "",
    ]
    for s, df in inputs.items():
        lines.append(f"- `{s}`: **{len(df)}** predicati.")
    lines += [
        f"- Sorgenti predicato trovate: **{len(psources)}**.",
        f"- Sorgenti con evidenza + chiavi trovate: **{len(esources)}**.",
        f"- File membri STEP11C: `{members_path}`." if members_path else "- File membri STEP11C: NON trovato.",
        "",
        "## Risultati",
        "",
        f"- `UNIQUE_KEYED_CONTEXT_CANDIDATE`: **{vc.get('UNIQUE_KEYED_CONTEXT_CANDIDATE',0)}**.",
        f"- `MULTI_KEYED_CONTEXT_CANDIDATES`: **{vc.get('MULTI_KEYED_CONTEXT_CANDIDATES',0)}**.",
        f"- `NO_KEYED_CONTEXT`: **{vc.get('NO_KEYED_CONTEXT',0)}**.",
        f"- Righe di contesto candidate esportate: **{len(details)}**.",
        f"- Righe in `cluster_context_review.csv`: **{len(cluster_review)}**.",
        "",
        "## Interpretazione",
        "",
        "Il file `cluster_context_review.csv` serve a mostrare ai revisori i membri dei cluster insieme a esempi di frasi reali.",
        "Non autorizza canonicalizzazione automatica: le chiavi potrebbero provenire da versioni diverse della pipeline e vanno trattate come ponte diagnostico.",
        "",
        "## Prossimo passo",
        "",
        "Revisionare prima i 15 gruppi prioritari e i 24 controesempi già individuati. In base all'esito si decide se modificare il clustering o procedere alla definizione/canonicalizzazione dei predicati.",
    ]
    (out/"step11d3_1_results.md").write_text("\n".join(lines), encoding="utf-8")


def export(root, inputs, psources, esources):
    out = root / OUT_REL
    out.mkdir(parents=True, exist_ok=True)

    summary, details = build_bridge(inputs, psources, esources)
    member_path, members = load_members(root)
    cluster_review = build_cluster_review(members, summary)

    summary.to_csv(out/"context_bridge_summary.csv", index=False, encoding="utf-8-sig")
    details.to_csv(out/"context_bridge_candidates.csv", index=False, encoding="utf-8-sig")
    # IMPORTANT: scriviamo sempre il file, anche se vuoto, così è chiaro cosa è successo.
    cluster_review.to_csv(out/"cluster_context_review.csv", index=False, encoding="utf-8-sig")

    pd.DataFrame([{
        "scope": s["scope"], "file": str(s["relative"]), "predicate_column": s["predicate_col"],
        "keys": ";".join(s["keys"]), "rows": len(s["df"])
    } for s in psources]).to_csv(out/"predicate_source_inventory.csv", index=False, encoding="utf-8-sig")

    pd.DataFrame([{
        "file": str(s["relative"]), "evidence_column": s["evidence_col"],
        "keys": ";".join(s["keys"]), "rows": len(s["df"])
    } for s in esources]).to_csv(out/"evidence_source_inventory.csv", index=False, encoding="utf-8-sig")

    write_report(
        out, inputs, psources, esources, summary, details,
        str(member_path.relative_to(root)) if member_path else None, cluster_review
    )

    manifest = {
        "step": STEP,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "provenance_certified": False,
        "method": "exact predicate label + exact structural-key bridge; no fuzzy/casefold/embedding similarity",
        "outputs": {
            "summary_rows": len(summary),
            "context_candidate_rows": len(details),
            "cluster_context_review_rows": len(cluster_review),
        }
    }
    (out/"manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"EXPORT PASS: {out}")
    print(f"  summary={len(summary)} | context candidates={len(details)} | cluster review={len(cluster_review)}")
    if member_path:
        print(f"  members source={member_path.relative_to(root)}")
    else:
        print("  WARNING: nessun file membri STEP11C riconosciuto; cluster_context_review.csv sarà vuoto.")
    print("STOP: contesti diagnostici, NON provenance certificata, NON merge automatici.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-only", action="store_true")
    ap.add_argument("--discover", action="store_true")
    ap.add_argument("--export", action="store_true")
    args = ap.parse_args()

    root = root_dir()
    inputs = load_inputs(root)
    psources = load_predicate_sources(root)
    esources = discover_evidence_sources(root)
    member_path, members = load_members(root)

    if args.check_only:
        print(f"CHECK-ONLY PASS: predicate sources={len(psources)} | evidence sources={len(esources)} | members={'SI' if members is not None else 'NO'}")
        print("Nessun output scritto; zero Azure.")
        return

    if args.discover:
        print(f"DISCOVERY predicate sources: {len(psources)}")
        for s in psources:
            print(f'  PRED {s["scope"]} | {s["relative"]} | keys={";".join(s["keys"]) or "-"}')
        print(f"DISCOVERY evidence sources: {len(esources)}")
        for s in esources[:40]:
            print(f'  EVID {s["relative"]} | evidence={s["evidence_col"]} | keys={";".join(s["keys"])}')
        if len(esources) > 40:
            print(f"  ... altre {len(esources)-40} sorgenti evidence")
        print("MEMBERS:", member_path.relative_to(root) if member_path else "NON TROVATO")
        print("DISCOVER PASS: nessun output scritto.")
        return

    if args.export:
        export(root, inputs, psources, esources)
        return

    ap.print_help()


if __name__ == "__main__":
    main()
