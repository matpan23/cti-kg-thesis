from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any


PATCH_VERSION = "week4b-v2-step4-qa-v1-20261117"
DEFAULT_CONFIG = Path("configs/week4b_v2_step4_qa.json")


def norm(v: Any) -> str:
    return re.sub(r"\s+", " ", str(v or "").strip())


def truthy(v: Any) -> bool:
    return norm(v).lower() in {"1", "true", "yes", "y"}


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        raise SystemExit(f"Input not found: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def snake(v: str) -> str:
    s = norm(v).lower()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    return s or "relation"


def unique_name(name: str, used: set[str]) -> str:
    base = snake(name)
    if base not in used:
        return base
    i = 2
    while f"{base}_{i}" in used:
        i += 1
    return f"{base}_{i}"


def parse_member_keys(value: str) -> list[str]:
    return [norm(x) for x in str(value or "").split("||") if norm(x)]


def next_head_canonical_number(register: list[dict[str, str]]) -> int:
    nums = []
    for row in register:
        cid = norm(row.get("canonical_id"))
        m = re.fullmatch(r"C(\d+)", cid)
        if m:
            nums.append(int(m.group(1)))
    return max(nums, default=0) + 1


def validate(
    cfg: dict[str, Any],
    metrics: dict[str, Any],
    assignments: list[dict[str, str]],
    register: list[dict[str, str]],
    definitions: list[dict[str, str]],
) -> None:
    if bool(metrics.get("complete")) is not bool(cfg["expected_step4_complete"]):
        raise SystemExit("Step 4 is not marked complete.")
    checks = {
        "head_keys": cfg["expected_head_keys"],
        "head_canonicals": cfg["expected_original_head_canonicals"],
        "head_merges": cfg["expected_original_head_merges"],
        "blocked_self_canonical": cfg["expected_original_blocked"],
    }
    for key, expected in checks.items():
        if int(metrics.get(key, -1)) != int(expected):
            raise SystemExit(
                f"Unexpected Step 4 metric {key}: {metrics.get(key)} != {expected}"
            )

    by_key = {norm(r["norm_key"]): r for r in assignments}
    defs_by_key = {norm(r["norm_key"]): r for r in definitions}
    reg_by_id = {norm(r["canonical_id"]): r for r in register}

    for d in cfg["decisions"]:
        key = norm(d["norm_key"])
        if key not in by_key:
            raise SystemExit(f"QA key missing from head assignments: {key}")
        if key not in defs_by_key:
            raise SystemExit(f"QA key missing from validated definitions: {key}")
        assignment = by_key[key]
        if norm(assignment.get("action")) != "MERGE":
            raise SystemExit(
                f"QA expected original MERGE for {key}, got {assignment.get('action')}"
            )
        cid = norm(assignment.get("canonical_id"))
        if cid not in reg_by_id:
            raise SystemExit(f"Original canonical missing for {key}: {cid}")
        actual_name = norm(reg_by_id[cid].get("name"))
        expected_name = norm(d["expected_canonical_name"])
        if actual_name != expected_name:
            raise SystemExit(
                f"Canonical-name mismatch for {key}: {actual_name!r} != {expected_name!r}"
            )


def apply_qa(
    cfg: dict[str, Any],
    assignments: list[dict[str, str]],
    register: list[dict[str, str]],
    mapping: list[dict[str, str]],
    definitions: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    assignments_out = [dict(r) for r in assignments]
    register_out = [dict(r) for r in register]
    mapping_out = [dict(r) for r in mapping]

    assignment_by_key = {norm(r["norm_key"]): r for r in assignments_out}
    def_by_key = {norm(r["norm_key"]): r for r in definitions}
    reg_by_id = {norm(r["canonical_id"]): r for r in register_out}
    used_names = {norm(r["name"]) for r in register_out}
    next_num = next_head_canonical_number(register_out)

    audit: list[dict[str, Any]] = []

    for d in sorted(cfg["decisions"], key=lambda x: int(x["rank"])):
        key = norm(d["norm_key"])
        assignment = assignment_by_key[key]
        old_cid = norm(assignment["canonical_id"])
        old_name = norm(assignment["canonical_name"])

        audit_row = {
            "rank": d["rank"],
            "norm_key": key,
            "decision": d["decision"],
            "reason": d["reason"],
            "original_canonical_id": old_cid,
            "original_canonical_name": old_name,
            "validated_canonical_id": old_cid,
            "validated_canonical_name": old_name,
        }

        if d["decision"] == "KEEP_MERGE":
            audit.append(audit_row)
            continue

        if d["decision"] != "SPLIT_SELF_CANONICAL":
            raise SystemExit(f"Unsupported QA decision: {d['decision']}")

        old_reg = reg_by_id[old_cid]
        members = parse_member_keys(old_reg.get("member_norm_keys", ""))
        if key not in members:
            raise SystemExit(
                f"{key} is not present in member list of original canonical {old_cid}"
            )
        members.remove(key)

        definition = def_by_key[key]
        n_assertions = int(definition.get("n_assertions") or 0)
        if n_assertions <= 0:
            raise SystemExit(f"Missing/invalid n_assertions for {key}")

        old_members_count = int(old_reg.get("n_members") or 0)
        old_assertions = int(old_reg.get("n_assertions_covered") or 0)
        if old_members_count <= 1:
            raise SystemExit(
                f"Cannot split {key}: source canonical {old_cid} would become empty."
            )
        if old_assertions < n_assertions:
            raise SystemExit(
                f"Assertion-count mismatch splitting {key} from {old_cid}"
            )

        old_reg["n_members"] = str(old_members_count - 1)
        old_reg["n_assertions_covered"] = str(old_assertions - n_assertions)
        old_reg["member_norm_keys"] = " || ".join(members)

        new_cid = f"C{next_num:04d}"
        next_num += 1
        preferred = d.get("new_canonical_name") or key
        new_name = unique_name(preferred, used_names)
        used_names.add(new_name)

        new_reg = {
            "canonical_id": new_cid,
            "name": new_name,
            "definition": definition.get("definition", ""),
            "subject_role": definition.get("subject_role", ""),
            "object_role": definition.get("object_role", ""),
            "n_members": "1",
            "n_assertions_covered": str(n_assertions),
            "scope": "HEAD_QA_SELF_CANONICAL",
            "candidate_eligible": "False",
            "founder_norm_key": key,
            "member_norm_keys": key,
        }
        register_out.append(new_reg)
        reg_by_id[new_cid] = new_reg

        assignment["original_action"] = assignment.get("action", "")
        assignment["original_canonical_id"] = old_cid
        assignment["original_canonical_name"] = old_name
        assignment["action"] = "QA_SPLIT_SELF_CANONICAL"
        assignment["canonical_id"] = new_cid
        assignment["canonical_name"] = new_name
        assignment["qa_reason"] = d["reason"]

        changed_mapping = 0
        for row in mapping_out:
            if norm(row.get("norm_key")) == key:
                if norm(row.get("canonical_id")) != old_cid:
                    raise SystemExit(
                        f"Raw mapping mismatch for {key}: found canonical {row.get('canonical_id')}, expected {old_cid}"
                    )
                row["canonical_id"] = new_cid
                row["canonical_name"] = new_name
                row["qa_status"] = "QA_SPLIT_SELF_CANONICAL"
                changed_mapping += 1

        if changed_mapping == 0:
            raise SystemExit(f"No raw mapping rows changed for {key}")

        audit_row["validated_canonical_id"] = new_cid
        audit_row["validated_canonical_name"] = new_name
        audit_row["n_assertions"] = n_assertions
        audit_row["raw_mapping_rows_changed"] = changed_mapping
        audit.append(audit_row)

    return assignments_out, register_out, mapping_out, audit


def main() -> int:
    ap = argparse.ArgumentParser(description="Week4b v2 Step 4 post-hoc QA repair layer.")
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--check-only", action="store_true")
    args = ap.parse_args()

    cfg = load_json(args.config)
    input_dir = Path(cfg["input_dir"])
    out_dir = Path(cfg["output_dir"])

    metrics = load_json(input_dir / "metrics_step4.json")
    assignments = read_csv(input_dir / "head_assignments_partial.csv")
    register = read_csv(input_dir / "canonical_register_v2.csv")
    mapping = read_csv(input_dir / "raw_to_canonical_v2.csv")
    definitions = read_csv(Path(cfg["definitions_validated"]))

    validate(cfg, metrics, assignments, register, definitions)

    split_count = sum(d["decision"] == "SPLIT_SELF_CANONICAL" for d in cfg["decisions"])
    keep_count = sum(d["decision"] == "KEEP_MERGE" for d in cfg["decisions"])

    print(
        "PASS | "
        f"reviewed={len(cfg['decisions'])} | "
        f"split={split_count} | keep={keep_count} | "
        f"original_head_canonicals={metrics['head_canonicals']} | "
        f"validated_head_canonicals={int(metrics['head_canonicals']) + split_count}"
    )
    print(f"PATCH_VERSION: {PATCH_VERSION}")

    if args.check_only:
        print("CHECK_ONLY: Step 4 outputs and all expected QA assignments validated; no files written.")
        return 0

    assignments_v, register_v, mapping_v, audit = apply_qa(
        cfg, assignments, register, mapping, definitions
    )

    out_dir.mkdir(parents=True, exist_ok=True)

    assignment_fields = list(assignments_v[0].keys())
    for extra in ["original_action", "original_canonical_id", "original_canonical_name", "qa_reason"]:
        if extra not in assignment_fields:
            assignment_fields.append(extra)
    write_csv(
        out_dir / "head_assignments_validated.csv",
        assignments_v,
        assignment_fields,
    )

    register_fields = list(register[0].keys())
    write_csv(
        out_dir / "canonical_register_v2_validated.csv",
        register_v,
        register_fields,
    )

    mapping_fields = list(mapping[0].keys())
    if "qa_status" not in mapping_fields:
        mapping_fields.append("qa_status")
    write_csv(
        out_dir / "raw_to_canonical_v2_validated.csv",
        mapping_v,
        mapping_fields,
    )

    audit_fields = [
        "rank", "norm_key", "decision", "reason",
        "original_canonical_id", "original_canonical_name",
        "validated_canonical_id", "validated_canonical_name",
        "n_assertions", "raw_mapping_rows_changed",
    ]
    write_csv(out_dir / "step4_qa_decisions.csv", audit, audit_fields)

    validated_head_canonicals = int(metrics["head_canonicals"]) + split_count
    validated_head_merges = int(metrics["head_merges"]) - split_count
    validated_total = int(metrics["total_canonicals_including_tail"]) + split_count

    metrics_qa = {
        "protocol_version": "week4b-v2-step4-qa-v1",
        "patch_version": PATCH_VERSION,
        "source_step4_patch_version": metrics.get("patch_version"),
        "source_prompt_version": metrics.get("prompt_version"),
        "source_prompt_sha256": metrics.get("prompt_sha256"),
        "reviewed_merges": len(cfg["decisions"]),
        "kept_merges": keep_count,
        "split_merges": split_count,
        "original_head_canonicals": int(metrics["head_canonicals"]),
        "validated_head_canonicals": validated_head_canonicals,
        "original_head_merges": int(metrics["head_merges"]),
        "validated_head_merges": validated_head_merges,
        "head_creates_original": int(metrics["head_creates"]),
        "blocked_self_canonical_original": int(metrics["blocked_self_canonical"]),
        "qa_self_canonicals_added": split_count,
        "tail_self_canonicals": int(metrics["tail_self_canonicals"]),
        "original_total_canonicals_including_tail": int(metrics["total_canonicals_including_tail"]),
        "validated_total_canonicals_including_tail": validated_total,
        "raw_mapping_rows": len(mapping_v),
        "policy": {
            "original_step4_outputs_preserved": True,
            "over_merge_preferred_error": False,
            "under_merge_preferred_over_over_merge": True,
            "qa_splits_are_posthoc_and_audited": True,
        },
    }
    (out_dir / "metrics_step4_qa.json").write_text(
        json.dumps(metrics_qa, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (out_dir / "run_config.json").write_text(
        json.dumps(
            {
                "protocol_version": "week4b-v2-step4-qa-v1",
                "patch_version": PATCH_VERSION,
                "input_dir": str(input_dir),
                "definitions_validated": cfg["definitions_validated"],
                "output_dir": str(out_dir),
                "step5_register_input": str(out_dir / "canonical_register_v2_validated.csv"),
                "step5_mapping_input": str(out_dir / "raw_to_canonical_v2_validated.csv"),
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )

    print(
        "RESULT | "
        f"head_canonicals={validated_head_canonicals} | "
        f"head_merges={validated_head_merges} | "
        f"qa_self_canonicals_added={split_count} | "
        f"total_canonicals={validated_total} | raw_mapping_rows={len(mapping_v)}"
    )
    print(f"RESULTS: {out_dir.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
