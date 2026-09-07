from __future__ import annotations
import json
from pathlib import Path

TARGET_ID = 'AN:42917d2bb4535fc6369cdd68bf82b7e7d28ebadf::chunk-00001'

def main():
    inp = Path("outputs/week2/test20_v5_2_valid_empty_recovery/recovery_chunks.jsonl")
    out = Path("outputs/week2/test20_v5_2_valid_empty_recovery/recovery_r3_2_entity_verbatim_smoke.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)

    matches = []
    for line in inp.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        if obj.get("chunk_id") == TARGET_ID:
            matches.append(obj)

    if len(matches) != 1:
        raise SystemExit(f"Expected exactly 1 target chunk, found {len(matches)}")

    out.write_text(json.dumps(matches[0], ensure_ascii=False) + "\n", encoding="utf-8")

    print("WEEK2_V5_2_VALID_EMPTY_RECOVERY_R3_2_ENTITY_PREPARE_OK")
    print(json.dumps({
        "selected_chunk_count": 1,
        "selected_chunk_id": TARGET_ID,
        "azure_calls_made": 0,
        "output": str(out).replace("\\", "/")
    }, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    main()
