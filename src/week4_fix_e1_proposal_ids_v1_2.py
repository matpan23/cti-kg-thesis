from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(
        description="Aggiunge proposal_local_id N001... alle new_mention_proposals E1 senza cambiare decisioni/span."
    )
    ap.add_argument("--dir", required=True, help="Cartella contenente i *_annotation.json")
    args = ap.parse_args()

    root = Path(args.dir)
    if not root.exists():
        raise FileNotFoundError(root)

    files = sorted(root.glob("*_annotation.json"))
    if not files:
        raise RuntimeError(f"Nessun *_annotation.json trovato in {root}")

    changed_files = 0

    for path in files:
        obj = json.loads(path.read_text(encoding="utf-8-sig"))
        props = obj.get("new_mention_proposals", [])

        if not isinstance(props, list):
            raise RuntimeError(f"{path.name}: new_mention_proposals non è una lista")

        changed = False

        for i, p in enumerate(props, start=1):
            expected = f"N{i:03d}"
            current = p.get("proposal_local_id")

            if current is None or current == "":
                # Inserimento deterministico del solo identificativo locale.
                # Non modifica decisioni, span, surface, notes o altri contenuti.
                p["proposal_local_id"] = expected
                changed = True
            elif current != expected:
                raise RuntimeError(
                    f"{path.name}: proposta {i} ha proposal_local_id={current!r}, atteso {expected!r}. "
                    "Non correggo automaticamente un ID esistente ma incoerente."
                )

        if changed:
            backup = path.with_suffix(path.suffix + ".pre_id_patch.bak")
            if not backup.exists():
                shutil.copy2(path, backup)

            path.write_text(
                json.dumps(obj, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            changed_files += 1
            print(f"PATCHED {path.name}: {len(props)} proposal_local_id verificati/assegnati")
        else:
            print(f"OK      {path.name}: {len(props)} proposal_local_id già validi")

    print(f"\nPASS: files={len(files)} patched={changed_files}")
    print("Nessuna decisione PRESENT/ABSENT o span è stata modificata.")


if __name__ == "__main__":
    main()
