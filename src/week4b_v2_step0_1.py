from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

try:
    from neo4j import GraphDatabase
except ImportError as exc:
    raise SystemExit(
        "Missing dependency 'neo4j'. Install project requirements or run: pip install neo4j"
    ) from exc

try:
    import spacy
except ImportError as exc:
    raise SystemExit(
        "Missing dependency 'spacy'. Install project requirements or run: pip install spacy"
    ) from exc


PATCH_VERSION = "week4b-v2-step0-1-v6-20261116"


DEFAULT_OUTPUT_DIR = Path("outputs/week4/week4b/week4b-v2-step0-1")
DEFAULT_CONFIG = Path("configs/week4b_v2_step0_1.json")

AUXILIARY_DEPS = {"aux", "auxpass"}
GENERIC_MAIN_LEMMAS = {"be", "have", "do"}

HEDGE_SINGLE = {
    "may", "might", "could", "likely", "possibly", "reportedly",
}

NEGATION_SINGLE = {"not", "never"}
NEGATION_PHRASES = ("no longer",)

ATTEMPT_PATTERNS = (
    r"\battempted\s+to\b",
    r"\btries?\s+to\b",
    r"\btried\s+to\b",
)

HEDGE_PATTERNS = (
    r"\bbelieved\s+to\b",
    r"\bsuspected\s+to\b",
)

# Only grammatical/prepositional particles are retained in norm_key.
# Keeping these is important for distinctions such as "connect to" vs "connect from".
PREP_POS = {"ADP", "PART"}

SPACE_RE = re.compile(r"\s+")


@dataclass(frozen=True)
class NormalizedPredicate:
    predicate_raw: str
    norm_key: str
    lemma: str
    preposition: str
    modality: str
    status: str
    polarity: str
    direction: str


def normalize_spaces(value: str) -> str:
    return SPACE_RE.sub(" ", (value or "").strip())


def _load_nlp(model_name: str):
    try:
        return spacy.load(model_name, disable=["ner"])
    except OSError as exc:
        raise SystemExit(
            f"spaCy model '{model_name}' is not installed.\n"
            f"Run: python -m spacy download {model_name}"
        ) from exc


def _strip_markers(text: str) -> tuple[str, str, str, str]:
    """Return cleaned text + modality/status/polarity.

    Markers are preserved as attributes instead of being allowed to split the
    deterministic relation key.
    """
    s = normalize_spaces(text).lower()
    modality = "asserted"
    status = "asserted"
    polarity = "positive"

    if any(re.search(p, s) for p in ATTEMPT_PATTERNS):
        modality = "attempted"
        for p in ATTEMPT_PATTERNS:
            s = re.sub(p, " ", s)

    if any(tok in s.split() for tok in HEDGE_SINGLE) or any(
        re.search(p, s) for p in HEDGE_PATTERNS
    ):
        status = "hedged"

    for p in HEDGE_PATTERNS:
        s = re.sub(p, " ", s)
    for tok in HEDGE_SINGLE:
        s = re.sub(rf"\b{re.escape(tok)}\b", " ", s)

    if any(re.search(rf"\b{re.escape(tok)}\b", s) for tok in NEGATION_SINGLE) or any(
        phrase in s for phrase in NEGATION_PHRASES
    ):
        polarity = "negated"

    for phrase in NEGATION_PHRASES:
        s = s.replace(phrase, " ")
    for tok in NEGATION_SINGLE:
        s = re.sub(rf"\b{re.escape(tok)}\b", " ", s)

    s = normalize_spaces(s)
    return s, modality, status, polarity


def _detect_passive(original_lower: str, doc) -> bool:
    """Conservative passive marker required by the v2 protocol.

    Primary signal: spaCy passive dependencies.
    Fallback: a BE auxiliary before a past participle (VBN).
    """
    for token in doc:
        if token.dep_ in {"auxpass", "nsubjpass"}:
            return True

    words = original_lower.split()
    has_be = any(w in {"is", "are", "was", "were", "be", "been", "being"} for w in words)
    has_vbn = any(getattr(t, "tag_", "") == "VBN" for t in doc)
    return bool(has_be and has_vbn)


def _lemma(token) -> str:
    value = (token.lemma_ or token.lower_).lower().strip()
    return token.lower_ if value == "-pron-" else value


def _prepositions_after(tokens, head_i: int) -> list[str]:
    out = []
    for token in tokens:
        if token.i <= head_i:
            continue
        if token.pos_ in PREP_POS:
            value = _lemma(token)
            if value and value not in out:
                out.append(value)
    return out


def _generic_have_complement_from_text(cleaned: str, head_text: str) -> list[str]:
    """Preserve lexical HAVE complements directly from the surface string.

    This avoids losing CTI tokens such as MD5, SHA256, IP, ASN, CVE IDs, etc.
    because of POS/tagging choices made by spaCy.
    """
    lower = cleaned.lower()
    head_lower = head_text.lower()
    m = re.match(rf"^{re.escape(head_lower)}\b(.*)$", lower)
    if not m:
        return []

    tail = normalize_spaces(m.group(1))
    tail = re.sub(r"^(?:a|an|the)\s+", "", tail)
    tail = re.sub(r"[^\w./:+-]+", " ", tail, flags=re.UNICODE)
    tail = normalize_spaces(tail)
    if not tail:
        return []
    return tail.split()


def normalize_predicate(predicate_raw: str, nlp) -> NormalizedPredicate:
    original = normalize_spaces(predicate_raw)
    if not original:
        return NormalizedPredicate(
            predicate_raw="",
            norm_key="",
            lemma="",
            preposition="",
            modality="asserted",
            status="asserted",
            polarity="positive",
            direction="forward",
        )

    # Treat snake_case as an orthographic variant of whitespace, but preserve
    # predicate_raw exactly in the exported record.
    parse_text = normalize_spaces(original.replace("_", " "))
    original_lower = parse_text.lower()
    cleaned, modality, status, polarity = _strip_markers(original_lower)

    # English do-support is grammatical, not semantic:
    # "did not target" -> after removing negation -> "did target" -> "target".
    cleaned = re.sub(r"^(?:do|does|did)\s+(?=\S+)", "", cleaned)
    cleaned = normalize_spaces(cleaned)

    passive_doc = nlp(cleaned or original_lower)
    direction = "inverse" if _detect_passive(original_lower, passive_doc) else "forward"

    doc = nlp(cleaned)
    tokens = [t for t in doc if not t.is_space and not t.is_punct]

    # HAVE: conservative surface-first disambiguation.
    #
    # Treat HAVE as grammatical auxiliary only when the tail is essentially
    # a verbal construction (e.g. "has used", "has been used", "have targeted",
    # optionally followed only by ADP/PART such as "used by").
    #
    # If nominal/content material follows the verbal-looking token, preserve
    # HAVE and the complete complement:
    #   has IP address          -> have ip address
    #   has MD5 hash            -> have md5 hash
    #   has updated IP resolution -> have updated ip resolution
    #
    # This is deliberately conservative: false merges are worse than leaving
    # two relation phrases separate at deterministic-normalization time.
    have_match = re.match(r"^(has|have|had)\b", cleaned, flags=re.IGNORECASE)
    if have_match:
        tail = normalize_spaces(cleaned[have_match.end():])
        tail_doc = nlp(tail) if tail else nlp("")
        tail_tokens = [t for t in tail_doc if not t.is_space and not t.is_punct]

        allowed_aux_words = {"been", "being"}
        lexical_verbs = [
            t for t in tail_tokens
            if t.pos_ == "VERB" and t.lower_ not in allowed_aux_words
        ]

        verbal_only = False
        if len(lexical_verbs) == 1:
            v = lexical_verbs[0]
            # Everything before the lexical verb may only be an auxiliary
            # chain; everything after may only be a particle/preposition.
            before_ok = all(
                (t.lower_ in allowed_aux_words)
                or t.dep_ in AUXILIARY_DEPS
                or t.pos_ == "AUX"
                for t in tail_tokens
                if t.i < v.i
            )
            after_ok = all(
                t.pos_ in {"ADP", "PART", "AUX"}
                or t.dep_ in AUXILIARY_DEPS
                for t in tail_tokens
                if t.i > v.i
            )
            verbal_only = before_ok and after_ok

        if not verbal_only:
            lemma = "have"
            prep = ""
            tail_surface = re.sub(r"^(?:a|an|the)\s+", "", tail)
            tail_surface = re.sub(r"[^\w./:+-]+", " ", tail_surface, flags=re.UNICODE)
            tail_surface = normalize_spaces(tail_surface)
            norm_key = normalize_spaces(
                " ".join(x for x in ["have", tail_surface] if x)
            )
            return NormalizedPredicate(
                predicate_raw=original,
                norm_key=norm_key,
                lemma=lemma,
                preposition=prep,
                modality=modality,
                status=status,
                polarity=polarity,
                direction=direction,
            )

    if not tokens:
        lemma = ""
        prep = ""
        norm_key = ""
    else:
        # Prefer lexical verbs that are not grammatical auxiliaries.
        verb_candidates = [
            t for t in tokens
            if t.pos_ == "VERB" and t.dep_ not in AUXILIARY_DEPS
        ]
        head = next((t for t in verb_candidates if t.dep_ == "ROOT"), None)
        if head is None and verb_candidates:
            head = verb_candidates[0]

        root = next((t for t in tokens if t.dep_ == "ROOT"), None)

        if head is None and root is not None and root.pos_ == "AUX":
            root_lemma = _lemma(root)

            # For copular BE, use an informative complement when present:
            # "is part of" -> "part of"; "is a" -> "be".
            if root_lemma == "be":
                complement = next(
                    (
                        t for t in tokens
                        if t.i > root.i
                        and t.dep_ not in AUXILIARY_DEPS
                        and t.pos_ in {"NOUN", "PROPN", "VERB"}
                    ),
                    None,
                )
                if complement is None:
                    complement = next(
                        (
                            t for t in tokens
                            if t.i > root.i
                            and t.dep_ not in AUXILIARY_DEPS
                            and t.pos_ == "ADJ"
                        ),
                        None,
                    )
                head = complement if complement is not None else root
            else:
                head = root

        if head is None:
            head = next(
                (
                    t for t in tokens
                    if t.dep_ not in AUXILIARY_DEPS
                    and t.pos_ in {"NOUN", "PROPN", "ADJ"}
                ),
                None,
            )

        if head is None:
            head = tokens[0]

        lemma = _lemma(head)
        preps = _prepositions_after(tokens, head.i)
        prep = " ".join(preps)

        # Lexical HAVE is semantically too generic to discard its complement.
        # Keep the complement to avoid irreversible deterministic over-merges.
        if lemma == "have" and head.dep_ not in AUXILIARY_DEPS:
            complement = _generic_have_complement_from_text(cleaned, head.text)
            norm_key = normalize_spaces(" ".join([lemma] + complement))
        else:
            norm_key = normalize_spaces(" ".join(x for x in [lemma, prep] if x))

    return NormalizedPredicate(
        predicate_raw=original,
        norm_key=norm_key,
        lemma=lemma,
        preposition=prep,
        modality=modality,
        status=status,
        polarity=polarity,
        direction=direction,
    )


def required_normalization_checks(nlp) -> dict:
    cases = [
        ("uses", "use", "asserted", "positive", "forward"),
        ("used", "use", "asserted", "positive", "forward"),
        ("has used", "use", "asserted", "positive", "forward"),
        ("are using", "use", "asserted", "positive", "forward"),
        ("may have used", "use", "hedged", "positive", "forward"),
        ("targets", "target", "asserted", "positive", "forward"),
        ("targeted", "target", "asserted", "positive", "forward"),
        ("target", "target", "asserted", "positive", "forward"),
        ("Target", "target", "asserted", "positive", "forward"),
        ("is targeting", "target", "asserted", "positive", "forward"),
        ("is hosted on", "host on", "asserted", "positive", "inverse"),
        ("did not target", "target", "asserted", "negated", "forward"),
        ("located_in", "locate in", "asserted", "positive", "forward"),
        ("is", "be", "asserted", "positive", "forward"),
        ("is a", "be", "asserted", "positive", "forward"),
        ("is part of", "part of", "asserted", "positive", "forward"),
        ("has ASN", "have asn", "asserted", "positive", "forward"),
        ("has MD5 hash", "have md5 hash", "asserted", "positive", "forward"),
        ("has IP address", "have ip address", "asserted", "positive", "forward"),
        ("have IP address", "have ip address", "asserted", "positive", "forward"),
        ("has updated IP resolution", "have updated ip resolution", "asserted", "positive", "forward"),
    ]

    rows = []
    all_ok = True
    for raw, expected_key, expected_status, expected_polarity, expected_direction in cases:
        row = asdict(normalize_predicate(raw, nlp))
        ok = (
            row["norm_key"] == expected_key
            and row["status"] == expected_status
            and row["polarity"] == expected_polarity
            and row["direction"] == expected_direction
        )
        rows.append({
            "input": raw,
            "expected_norm_key": expected_key,
            "expected_status": expected_status,
            "expected_polarity": expected_polarity,
            "expected_direction": expected_direction,
            "row": row,
            "pass": ok,
        })
        all_ok = all_ok and ok

    return {"cases": rows, "pass": all_ok}


def read_config(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_environment() -> None:
    if load_dotenv is not None:
        load_dotenv()


def neo4j_credentials(config: dict) -> tuple[str, str, str, str]:
    uri = os.getenv("NEO4J_URI") or config.get("neo4j_uri") or "bolt://localhost:7687"
    user = os.getenv("NEO4J_USER") or config.get("neo4j_user") or "neo4j"
    password = os.getenv("NEO4J_PASSWORD") or config.get("neo4j_password")
    database = os.getenv("NEO4J_DATABASE") or config.get("neo4j_database") or "neo4j"
    if not password:
        raise SystemExit(
            "NEO4J_PASSWORD is missing. Put it in .env; do not commit the secret."
        )
    return uri, user, password, database


NODE_QUERY = """
MATCH (a)
WHERE a.assertion_kind = 'ENTITY_RELATION'
  AND a.predicate IS NOT NULL
RETURN
  a.assertion_id AS assertion_id,
  a.report_id AS report_id,
  a.predicate AS predicate_raw,
  a.evidence_text_original AS evidence_text
"""

REL_QUERY = """
MATCH ()-[a]->()
WHERE a.assertion_kind = 'ENTITY_RELATION'
  AND a.predicate IS NOT NULL
RETURN
  a.assertion_id AS assertion_id,
  a.report_id AS report_id,
  a.predicate AS predicate_raw,
  a.evidence_text_original AS evidence_text
"""


def _row_identity(row: dict) -> str:
    aid = normalize_spaces(str(row.get("assertion_id") or ""))
    if aid:
        return f"id::{aid}"
    return "fallback::" + "||".join(
        normalize_spaces(str(row.get(k) or ""))
        for k in ("report_id", "predicate_raw", "evidence_text")
    )


def fetch_entity_relations(driver, database: str) -> tuple[list[dict], dict]:
    rows: list[dict] = []
    query_counts = {"node_rows": 0, "relationship_rows": 0}

    with driver.session(database=database) as session:
        for key, query in (("node_rows", NODE_QUERY), ("relationship_rows", REL_QUERY)):
            result = session.run(query)
            part = [dict(r) for r in result]
            query_counts[key] = len(part)
            rows.extend(part)

    # The evidence graph has historically changed representation. Querying both
    # node and relationship properties makes this read-only export resilient.
    unique = {}
    for row in rows:
        predicate = normalize_spaces(str(row.get("predicate_raw") or ""))
        if not predicate:
            continue
        row["predicate_raw"] = predicate
        row["assertion_id"] = str(row.get("assertion_id") or "")
        row["report_id"] = str(row.get("report_id") or "")
        row["evidence_text"] = str(row.get("evidence_text") or "")
        unique[_row_identity(row)] = row

    return list(unique.values()), query_counts


def build_predicate_counts(rows: Iterable[dict], examples_per_predicate: int = 3) -> list[dict]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        grouped[row["predicate_raw"]].append(row)

    out = []
    for predicate_raw, items in grouped.items():
        reports = {r["report_id"] for r in items if r["report_id"]}
        examples = sorted(
            items,
            key=lambda r: (
                r.get("report_id", ""),
                r.get("assertion_id", ""),
                r.get("evidence_text", ""),
            ),
        )[:examples_per_predicate]

        record = {
            "predicate_raw": predicate_raw,
            "n_assertions": len(items),
            "n_reports": len(reports),
        }
        for i in range(1, examples_per_predicate + 1):
            if i <= len(examples):
                ex = examples[i - 1]
                record[f"example_{i}_assertion_id"] = ex.get("assertion_id", "")
                record[f"example_{i}_evidence_text"] = ex.get("evidence_text", "")
            else:
                record[f"example_{i}_assertion_id"] = ""
                record[f"example_{i}_evidence_text"] = ""
        out.append(record)

    out.sort(key=lambda r: (-int(r["n_assertions"]), r["predicate_raw"].lower()))
    return out


def build_normalized_rows(count_rows: list[dict], nlp) -> list[dict]:
    out = []
    for row in count_rows:
        normalized = asdict(normalize_predicate(row["predicate_raw"], nlp))
        normalized["n_assertions"] = int(row["n_assertions"])
        normalized["n_reports"] = int(row["n_reports"])
        out.append(normalized)
    out.sort(key=lambda r: (-r["n_assertions"], r["predicate_raw"].lower()))
    return out


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def compute_metrics(
    assertion_rows: list[dict],
    count_rows: list[dict],
    normalized_rows: list[dict],
    query_counts: dict,
    checks: dict,
    model_name: str,
) -> dict:
    raw_distinct = len(count_rows)
    norm_keys = {r["norm_key"] for r in normalized_rows if r["norm_key"]}
    n_norm = len(norm_keys)
    total_assertions = len(assertion_rows)

    def weighted_count(field: str, value: str) -> int:
        return sum(r["n_assertions"] for r in normalized_rows if r[field] == value)

    return {
        "protocol_version": "week4b-v2-step0-1",
        "scope": "ENTITY_RELATION_ONLY",
        "event_arguments_included": False,
        "spacy_model": model_name,
        "source_query_counts_before_dedup": query_counts,
        "n_entity_relation_assertions": total_assertions,
        "n_reports": len({r["report_id"] for r in assertion_rows if r["report_id"]}),
        "n_predicate_raw_distinct": raw_distinct,
        "n_norm_keys_distinct": n_norm,
        "n_empty_norm_key_raw_predicates": sum(1 for r in normalized_rows if not r["norm_key"]),
        "n_empty_norm_key_assertions": sum(r["n_assertions"] for r in normalized_rows if not r["norm_key"]),
        "deterministic_compression_ratio_raw_to_norm": (
            round(raw_distinct / n_norm, 6) if n_norm else None
        ),
        "weighted_assertions": {
            "attempted": weighted_count("modality", "attempted"),
            "hedged": weighted_count("status", "hedged"),
            "negated": weighted_count("polarity", "negated"),
            "inverse": weighted_count("direction", "inverse"),
        },
        "mandatory_manual_checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Week4b v2 Step 0-1: predicate counts + deterministic normalization."
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()

    config = read_config(args.config)
    model_name = config.get("spacy_model", "en_core_web_sm")
    examples_per_predicate = int(config.get("examples_per_predicate", 3))

    nlp = _load_nlp(model_name)
    checks = required_normalization_checks(nlp)
    if not checks["pass"]:
        print(json.dumps(checks, ensure_ascii=False, indent=2))
        raise SystemExit(
            "MANDATORY_NORMALIZATION_CHECK_FAILED: fix normalization before proceeding."
        )

    load_environment()
    uri, user, password, database = neo4j_credentials(config)

    driver = GraphDatabase.driver(uri, auth=(user, password))
    try:
        driver.verify_connectivity()
        assertion_rows, query_counts = fetch_entity_relations(driver, database)
    finally:
        driver.close()

    if not assertion_rows:
        raise SystemExit(
            "No ENTITY_RELATION assertions found in Neo4j. "
            "Check that the Week3 evidence graph is running and that .env points to it."
        )

    count_rows = build_predicate_counts(assertion_rows, examples_per_predicate)
    normalized_rows = build_normalized_rows(count_rows, nlp)
    metrics = compute_metrics(
        assertion_rows,
        count_rows,
        normalized_rows,
        query_counts,
        checks,
        model_name,
    )

    print(
        "PASS | "
        f"ENTITY_RELATION assertions={metrics['n_entity_relation_assertions']} | "
        f"reports={metrics['n_reports']} | "
        f"raw predicates={metrics['n_predicate_raw_distinct']} | "
        f"norm keys={metrics['n_norm_keys_distinct']} | "
        f"compression={metrics['deterministic_compression_ratio_raw_to_norm']}"
    )
    print(f"PATCH_VERSION: {PATCH_VERSION}")
    print(
        "MANDATORY CHECKS: morphology=PASS | negation=PASS | passive=PASS | "
        "snake_case=PASS | copula=PASS | lexical_have=PASS"
    )

    if args.check_only:
        print("CHECK_ONLY: no output files written.")
        return 0

    out_dir = args.output_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    count_fields = ["predicate_raw", "n_assertions", "n_reports"]
    for i in range(1, examples_per_predicate + 1):
        count_fields.extend(
            [f"example_{i}_assertion_id", f"example_{i}_evidence_text"]
        )
    write_csv(out_dir / "predicate_counts.csv", count_rows, count_fields)

    normalized_fields = [
        "predicate_raw",
        "norm_key",
        "lemma",
        "preposition",
        "modality",
        "status",
        "polarity",
        "direction",
        "n_assertions",
        "n_reports",
    ]
    write_csv(out_dir / "predicate_normalized.csv", normalized_rows, normalized_fields)

    (out_dir / "metrics_step0_1.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    run_config = {
        "protocol_version": "week4b-v2-step0-1",
        "seed": int(config.get("seed", 42)),
        "spacy_model": model_name,
        "examples_per_predicate": examples_per_predicate,
        "neo4j_database": database,
        "scope": "ENTITY_RELATION_ONLY",
        "outputs": [
            "predicate_counts.csv",
            "predicate_normalized.csv",
            "metrics_step0_1.json",
        ],
    }
    (out_dir / "run_config.json").write_text(
        json.dumps(run_config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"RESULTS: {out_dir.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
