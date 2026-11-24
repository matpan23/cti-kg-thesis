from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

from pydantic import BaseModel, Field

from week4b_v2_step4_repair_common import *

DEFAULT_CONFIG = Path("configs/week4b_v2_step4_targeted_repair.json")
PROMPT_VERSION = "week4b-v2-step4-targeted-repair-partition-v2"

SYSTEM_PROMPT = """You repair over-merged relation predicates in a schema-free Cyber Threat Intelligence knowledge graph.

Partition ALL supplied normalized predicates into semantically equivalent relation groups.

A SAME group requires:
1. the same semantic relation;
2. compatible subject/object roles;
3. the same argument direction.

Related, broader/narrower, causal, sequential, topical, or inverse relations MUST be separated.
Tense, modality, uncertainty, and negation alone are not reasons to separate because they are upstream attributes.

HARD SAME constraints are human-adjudicated and MUST remain together.
HARD DIFFERENT constraints are human-adjudicated and MUST be separated.

When uncertain, SPLIT: over-merging is more harmful than under-merging.

CRITICAL OUTPUT RULES:
- Cover EVERY supplied norm_key exactly once.
- NEVER invent a norm_key.
- NEVER rename a norm_key.
- NEVER omit a norm_key.
- NEVER duplicate a norm_key.
"""


class Group(BaseModel):
    members: list[str] = Field(min_length=1)
    reason: str = Field(min_length=8)


class Partition(BaseModel):
    groups: list[Group] = Field(min_length=1)
    cluster_reason: str = Field(min_length=8)


def ep(x: str) -> str:
    x = s(x).rstrip("/")
    return x + "/" if x.endswith("/openai/v1") else x + "/openai/v1/"


def prompt(q: dict, feedback: str | None = None, previous: dict | None = None) -> str:
    lines = [
        f"CANONICAL {q['canonical_id']} / {q['canonical_name']}",
        f"founder: {q['founder_norm_key']}",
        "MEMBERS:",
    ]
    for m in q["members"]:
        lines += [
            f"- {m['norm_key']} | assertions={m['n_assertions']}",
            f"  definition: {m['definition']}",
            f"  subject_role: {m['subject_role']}",
            f"  object_role: {m['object_role']}",
            f"  example_1: {m['example_1']}",
            f"  example_2: {m['example_2']}",
        ]
    lines += ["HARD CONSTRAINTS:"]
    lines += [
        f"- {c['pair_id']}: {c['a']} <-> {c['b']} = {c['label']}"
        for c in q["constraints"]
    ]

    if feedback:
        lines += [
            "",
            "YOUR PREVIOUS PARTITION WAS INVALID.",
            "You must return a completely corrected partition.",
            f"VALIDATION ERRORS: {feedback}",
        ]
        if previous is not None:
            lines += [
                "PREVIOUS INVALID PARTITION:",
                json.dumps(previous, ensure_ascii=False),
            ]
        lines += [
            "Re-read the exact member list and hard constraints above.",
            "Return every input norm_key exactly once and satisfy every hard constraint.",
        ]

    return "\n".join(lines)


def partition_errors(q: dict, part: Partition) -> list[str]:
    expected_list = [m["norm_key"] for m in q["members"]]
    expected = set(expected_list)
    flat = [x for g in part.groups for x in g.members]
    counts = Counter(flat)

    errors: list[str] = []

    duplicates = sorted(k for k, n in counts.items() if n > 1)
    missing = sorted(expected - set(flat))
    extra = sorted(set(flat) - expected)

    if duplicates:
        errors.append("duplicate norm_key(s): " + ", ".join(duplicates))
    if missing:
        errors.append("missing norm_key(s): " + ", ".join(missing))
    if extra:
        errors.append("invented/renamed extra norm_key(s): " + ", ".join(extra))

    # Only evaluate pair constraints whose members both appear exactly once.
    if not duplicates and not missing and not extra:
        gid = {k: i for i, g in enumerate(part.groups) for k in g.members}
        for c in q["constraints"]:
            same = gid[c["a"]] == gid[c["b"]]
            if c["label"] == "SAME" and not same:
                errors.append(
                    f"Hard SAME violated: {c['pair_id']} ({c['a']} vs {c['b']})"
                )
            if c["label"] == "DIFFERENT" and same:
                errors.append(
                    f"Hard DIFFERENT violated: {c['pair_id']} ({c['a']} vs {c['b']})"
                )

    return errors


def validate(q: dict, part: Partition) -> None:
    errors = partition_errors(q, part)
    if errors:
        raise ValueError(" | ".join(errors))


class DSU:
    def __init__(self, items: list[str]):
        self.parent = {x: x for x in items}

    def find(self, x: str) -> str:
        p = self.parent[x]
        if p != x:
            self.parent[x] = self.find(p)
        return self.parent[x]

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def conservative_fallback(q: dict) -> Partition:
    """Safe deterministic fallback.

    Preserve only human HARD SAME merges. Everything else becomes singleton.
    This maximizes precision and guarantees no unconstrained semantic over-merge.
    """
    ordered = [m["norm_key"] for m in q["members"]]
    dsu = DSU(ordered)

    for c in q["constraints"]:
        if c["label"] == "SAME":
            dsu.union(c["a"], c["b"])

    # Detect contradictory human constraints.
    for c in q["constraints"]:
        if c["label"] == "DIFFERENT" and dsu.find(c["a"]) == dsu.find(c["b"]):
            raise ValueError(
                f"Contradictory hard constraints: DIFFERENT {c['pair_id']} "
                f"falls inside a HARD SAME component ({c['a']} / {c['b']})"
            )

    comps: dict[str, list[str]] = {}
    for k in ordered:
        comps.setdefault(dsu.find(k), []).append(k)

    groups = []
    seen_roots = set()
    for k in ordered:
        r = dsu.find(k)
        if r in seen_roots:
            continue
        seen_roots.add(r)
        members = comps[r]
        if len(members) > 1:
            reason = "Conservative fallback: retained only human-adjudicated HARD SAME constraints."
        else:
            reason = "Conservative fallback singleton: no validated semantic merge is assumed."
        groups.append(Group(members=members, reason=reason))

    part = Partition(
        groups=groups,
        cluster_reason=(
            "Deterministic conservative fallback after repeated invalid LLM partitions; "
            "only human HARD SAME merges are retained and all other members are split."
        ),
    )
    validate(q, part)
    return part


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    ap.add_argument("--check-only", action="store_true")
    ap.add_argument(
        "--max-attempts",
        type=int,
        default=6,
        help="Maximum LLM attempts per unresolved cluster before conservative fallback.",
    )
    a = ap.parse_args()

    cfg = read_json(a.config)
    p = cfg["paths"]
    az = cfg["azure"]

    qp = Path(p["prepare_output_dir"]) / "repair_cluster_queue.jsonl"
    if not qp.exists():
        raise SystemExit("Run repair_prepare first")

    queue = [
        json.loads(x)
        for x in qp.read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]

    endpoint = s(os.getenv(az["endpoint_env"]))
    key = s(os.getenv(az["api_key_env"]))
    dep = s(os.getenv(az["chat_deployment_env"])) or az["default_chat_deployment"]

    if a.check_only:
        ok = bool(endpoint and key and dep)
        print(
            f"{'PASS' if ok else 'FAIL'} CHECK | clusters={len(queue)} | "
            f"endpoint={'SET' if endpoint else 'MISSING'} | "
            f"key={'SET' if key else 'MISSING'} | "
            f"deployment={dep or 'MISSING'} | max_attempts={a.max_attempts}"
        )
        return 0 if ok else 2

    if not (endpoint and key and dep):
        raise SystemExit("Missing Azure settings")

    from openai import OpenAI

    client = OpenAI(base_url=ep(endpoint), api_key=key)
    out = Path(p["decision_output_dir"])
    chk = out / "checkpoints"
    chk.mkdir(parents=True, exist_ok=True)

    dec = []
    n_cached = 0
    n_fallback = 0
    n_retry_clusters = 0

    for i, q in enumerate(queue, 1):
        cp = chk / f"{q['canonical_id']}.json"

        if cp.exists():
            item = read_json(cp)
            validate(q, Partition.model_validate(item["partition"]))
            dec.append(item)
            n_cached += 1
            print(f"CACHE {i}/{len(queue)} {q['canonical_id']}")
            continue

        previous = None
        feedback = None
        total_usage = {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}
        success = False

        for attempt in range(1, a.max_attempts + 1):
            try:
                c = client.beta.chat.completions.parse(
                    model=dep,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": prompt(q, feedback, previous)},
                    ],
                    response_format=Partition,
                    temperature=cfg["llm"]["temperature"],
                )
                part = c.choices[0].message.parsed
                if part is None:
                    raise RuntimeError("No parsed output")

                u = getattr(c, "usage", None)
                total_usage["input_tokens"] += int(getattr(u, "prompt_tokens", 0) or 0)
                total_usage["output_tokens"] += int(getattr(u, "completion_tokens", 0) or 0)
                total_usage["total_tokens"] += int(getattr(u, "total_tokens", 0) or 0)

                errors = partition_errors(q, part)
                if errors:
                    previous = part.model_dump()
                    feedback = " | ".join(errors)
                    raise ValueError(feedback)

                item = {
                    "canonical_id": q["canonical_id"],
                    "partition": part.model_dump(),
                    "deployment": dep,
                    "prompt_version": PROMPT_VERSION,
                    "attempt": attempt,
                    "fallback_used": False,
                    "usage": total_usage,
                }
                write_json(cp, item)
                dec.append(item)
                if attempt > 1:
                    n_retry_clusters += 1
                print(
                    f"DONE {i}/{len(queue)} {q['canonical_id']} "
                    f"groups={len(part.groups)} attempt={attempt}"
                )
                success = True
                break

            except Exception as e:
                if attempt < a.max_attempts:
                    print(
                        f"RETRY {q['canonical_id']} attempt={attempt}/{a.max_attempts} "
                        f"{type(e).__name__}: {e}",
                        file=sys.stderr,
                    )
                    time.sleep(cfg["llm"]["retry_seconds"])
                    continue

                # The LLM failed repeatedly. Do not abort the 45-cluster run.
                # Use the precision-first deterministic fallback.
                part = conservative_fallback(q)
                item = {
                    "canonical_id": q["canonical_id"],
                    "partition": part.model_dump(),
                    "deployment": dep,
                    "prompt_version": PROMPT_VERSION,
                    "attempt": attempt,
                    "fallback_used": True,
                    "fallback_reason": str(e),
                    "usage": total_usage,
                }
                write_json(cp, item)
                dec.append(item)
                n_fallback += 1
                n_retry_clusters += 1
                print(
                    f"FALLBACK {i}/{len(queue)} {q['canonical_id']} "
                    f"groups={len(part.groups)} reason={type(e).__name__}: {e}"
                )
                success = True
                break

        if not success:
            raise RuntimeError(f"Unexpected unresolved cluster: {q['canonical_id']}")

    out.mkdir(parents=True, exist_ok=True)

    with (out / "repair_partition_decisions.jsonl").open(
        "w", encoding="utf-8"
    ) as f:
        for x in dec:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")

    rows = [
        {
            "canonical_id": x["canonical_id"],
            "group_index": i + 1,
            "n_members": len(g["members"]),
            "member_norm_keys": " || ".join(g["members"]),
            "reason": g["reason"],
            "fallback_used": bool(x.get("fallback_used", False)),
        }
        for x in dec
        for i, g in enumerate(x["partition"]["groups"])
    ]

    write_csv(
        out / "repair_partition_summary.csv",
        rows,
        [
            "canonical_id",
            "group_index",
            "n_members",
            "member_norm_keys",
            "reason",
            "fallback_used",
        ],
    )

    write_json(
        out / "repair_llm_metrics.json",
        {
            "protocol_version": PROTOCOL_VERSION,
            "patch_version": PATCH_VERSION,
            "prompt_version": PROMPT_VERSION,
            "clusters": len(dec),
            "groups_total": len(rows),
            "deployment": dep,
            "constraints_enforced": True,
            "cached_clusters": n_cached,
            "clusters_requiring_retry": n_retry_clusters,
            "fallback_clusters": n_fallback,
            "max_attempts": a.max_attempts,
            "fallback_policy": (
                "After repeated invalid LLM output: preserve HARD SAME components, "
                "split every other member to singleton; HARD DIFFERENT remains separated."
            ),
        },
    )

    print(
        f"PASS LLM REPAIR | clusters={len(dec)} | groups={len(rows)} | "
        f"cached={n_cached} | retried={n_retry_clusters} | fallback={n_fallback}"
    )
    print(f"RESULTS: {out.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
