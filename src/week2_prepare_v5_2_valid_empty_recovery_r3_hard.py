from __future__ import annotations
import argparse, json
from pathlib import Path

HARD_IDS = {
    "AN:42917d2bb4535fc6369cdd68bf82b7e7d28ebadf::chunk-00001",
    "AN:821e2036f0c3d06c508ad8c3442ef789d86d5bd6::chunk-00029",
    "AN:c9534efcbf1a9c020ba864ee090e0c0b03d32181::chunk-00013",
}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="outputs/week2/test20_v5_2_valid_empty_recovery/recovery_chunks.jsonl")
    ap.add_argument("--output", default="outputs/week2/test20_v5_2_valid_empty_recovery/recovery_r3_hard_residual_smoke.jsonl")
    args = ap.parse_args()

    inp = Path(args.input)
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)

    selected = []
    for line in inp.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        if obj.get("chunk_id") in HARD_IDS:
            selected.append(obj)

    found = {x["chunk_id"] for x in selected}
    missing = sorted(HARD_IDS - found)
    if missing:
        raise SystemExit(f"Missing hard residual chunks: {missing}")
    if len(selected) != 3:
        raise SystemExit(f"Expected exactly 3 hard residual chunks, found {len(selected)}")

    with out.open("w", encoding="utf-8") as f:
        for obj in selected:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")

    print("WEEK2_V5_2_VALID_EMPTY_RECOVERY_R3_HARD_PREPARE_OK")
    print(json.dumps({
        "selected_chunk_count": len(selected),
        "selected_chunk_ids": [x["chunk_id"] for x in selected],
        "azure_calls_made": 0,
        "output": str(out).replace("\\\\", "/")
    }, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
