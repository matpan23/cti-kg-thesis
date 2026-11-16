"""Week 4b — PILOT per gli embedding dei predicati CTI.

Esecuzione dalla root del progetto (PowerShell, con .venv attivo):
    python -m pip install --upgrade openai numpy
    python src/week4b_embedding_pilot.py

Questo script NON modifica i CSV di input e NON elabora l'intero corpus.
Fa 2 chiamate Azure: 5 predicati ENTITY_RELATION e 5 EVENT_ARGUMENT.
I file del pilot sono salvati in outputs/week4/week4b/week4b-embedding-pilot-v1/.
La chiave API viene letta tramite getpass e NON salvata su disco.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path

try:
    import numpy as np
    from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI
except ImportError as exc:
    raise SystemExit(
        f"Dipendenza mancante: {exc}. Esegui: python -m pip install --upgrade openai numpy"
    ) from exc

BASE_URL = "https://mpanza13-8786-resource.services.ai.azure.com/openai/v1/"
DEPLOYMENT = "text-embedding-3-large"
DIMENSIONS = 3072
PILOT_SIZE = 5  # Numero di righe per ciascun universo; NON aumentare a 33.044.
INPUT_RELATIVE = Path("outputs/week4/week4b/week4b-embedding-input-v1")
OUTPUT_RELATIVE = Path("outputs/week4/week4b/week4b-embedding-pilot-v1")

INPUTS = (
    ("entity_relations", "embedding_requests_entity_relations_v1.csv", 12689),
    ("event_arguments", "embedding_requests_event_arguments_v1.csv", 20355),
)


def project_root() -> Path:
    """Accetta esecuzione dalla root oppure da una qualsiasi directory."""
    candidates = (Path.cwd(), Path(__file__).resolve().parent.parent)
    for root in candidates:
        if (root / INPUT_RELATIVE).is_dir():
            return root
    raise SystemExit(
        "Cartella CSV non trovata. Metti questo script in src/ del progetto "
        "ed eseguilo dalla root cti-kg-thesis-starter."
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_and_check(path: Path, expected_rows: int) -> tuple[list[str], list[dict], str]:
    if not path.is_file():
        raise SystemExit(f"File mancante: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        header = reader.fieldnames or []
        if "embedding_text" not in header:
            raise SystemExit(
                f"Colonna 'embedding_text' non trovata in {path.name}.\n"
                f"Colonne effettive: {header}\n"
                "Nessuna chiamata a Azure eseguita. Inviami solo le intestazioni CSV."
            )
        total = 0
        selected: list[dict] = []
        empty = 0
        for row in reader:
            total += 1
            value = (row.get("embedding_text") or "").strip()
            if not value:
                empty += 1
            elif len(selected) < PILOT_SIZE:
                # La numerazione parte dalla prima riga dati (non dall'header).
                selected.append({"source_row": total, "text": value, "original": row})

    if total != expected_rows:
        raise SystemExit(
            f"Numero righe inatteso in {path.name}: {total} (attese {expected_rows}). "
            "Nessuna chiamata ad Azure. Verificare di usare i CSV V1 congelati."
        )
    if empty:
        raise SystemExit(
            f"Rilevate {empty} righe senza embedding_text in {path.name}. "
            "Nessuna chiamata ad Azure. Serve verificare il dataset prima del pilot."
        )
    if len(selected) < PILOT_SIZE:
        raise SystemExit(f"Solo {len(selected)} righe utilizzabili in {path.name}.")

    checksum = sha256_file(path)
    print(f"  - {path.name}: {total:,} righe; SHA256={checksum[:16]}...")
    print(f"    Colonne: {', '.join(header)}")
    print("    Campo inviato a Azure: embedding_text (testo preparato per l\'embedding)")
    return header, selected, checksum


def create_embeddings(client: OpenAI, samples: list[dict]) -> tuple[np.ndarray, int]:
    response = client.embeddings.create(
        model=DEPLOYMENT,
        input=[s["text"] for s in samples],
        dimensions=DIMENSIONS,
        encoding_format="float",
    )
    ordered = sorted(response.data, key=lambda item: item.index)
    if [item.index for item in ordered] != list(range(len(samples))):
        raise ValueError("Gli indici degli embedding restituiti non corrispondono al batch.")
    matrix = np.asarray([item.embedding for item in ordered], dtype=np.float32)
    if matrix.shape != (len(samples), DIMENSIONS):
        raise ValueError(f"Shape inattesa: {matrix.shape} anziche' ({len(samples)}, {DIMENSIONS})")
    if not np.isfinite(matrix).all():
        raise ValueError("Gli embedding contengono NaN o infiniti.")
    tokens = response.usage.total_tokens if response.usage else -1
    return matrix, tokens


def save_outputs(
    output_dir: Path,
    universe: str,
    source_path: Path,
    source_hash: str,
    header: list[str],
    samples: list[dict],
    matrix: np.ndarray,
    tokens: int,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    matrix_path = output_dir / f"embeddings_{universe}_pilot_v1.npz"
    metadata_path = output_dir / f"embedding_metadata_{universe}_pilot_v1.csv"
    manifest_path = output_dir / f"manifest_{universe}_pilot_v1.json"

    np.savez_compressed(matrix_path, embeddings=matrix)
    extra_fields = ["embedding_index", "source_row", "predicate_sha256", "embedding_dimensions"]
    with metadata_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=extra_fields + [h for h in header if h not in extra_fields])
        writer.writeheader()
        for i, sample in enumerate(samples):
            writer.writerow(
                {
                    **sample["original"],
                    "embedding_index": i,
                    "source_row": sample["source_row"],
                    "predicate_sha256": hashlib.sha256(sample["text"].encode("utf-8")).hexdigest(),
                    "embedding_dimensions": DIMENSIONS,
                }
            )

    manifest = {
        "stage": "week4b_embedding_pilot_v1",
        "universe": universe,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "model_deployment": DEPLOYMENT,
        "base_url": BASE_URL,
        "dimensions": DIMENSIONS,
        "encoding_format": "float",
        "embedding_source_column": "embedding_text",
        "matrix_storage_dtype": "float32",
        "source_csv": str(source_path),
        "source_csv_sha256": source_hash,
        "pilot_count": len(samples),
        "source_rows": [s["source_row"] for s in samples],
        "tokens_reported": tokens,
        "matrix_file": matrix_path.name,
        "metadata_file": metadata_path.name,
        "matrix_sha256": sha256_file(matrix_path),
        "metadata_sha256": sha256_file(metadata_path),
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"  PASS {universe}: shape={matrix.shape}, tokens={tokens}")
    print(f"  Matrice: {matrix_path}")
    print(f"  Metadati: {metadata_path}")
    print(f"  Manifest: {manifest_path}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Week 4b — verifica CSV congelati e pilot embedding 5+5"
    )
    parser.add_argument(
        "--check-only", action="store_true",
        help="Controlla entrambi i CSV e gli SHA256 senza effettuare richieste Azure.",
    )
    args = parser.parse_args()
    print("=== WEEK 4B - PILOT EMBEDDING (5 + 5) ===")
    root = project_root()
    input_dir = root / INPUT_RELATIVE
    output_dir = root / OUTPUT_RELATIVE
    # Controlliamo ENTRAMBI i file PRIMA di richiedere la chiave o fatturare API.
    checks = []
    for universe, filename, expected_rows in INPUTS:
        source = input_dir / filename
        header, samples, checksum = load_and_check(source, expected_rows)
        checks.append((universe, source, header, samples, checksum))

    if args.check_only:
        print("\nCHECK-ONLY PASS: 2 CSV validati. Nessuna richiesta ad Azure. Nessun output scritto.")
        return

    key = os.environ.get("AZURE_EMBEDDING_API_KEY", "").strip()
    if not key:
        key = getpass("Incolla la chiave API del deployment (non sara' mostrata): ").strip()
    if not key:
        raise SystemExit("Chiave API vuota, interrotto.")

    client = OpenAI(base_url=BASE_URL, api_key=key, timeout=60.0, max_retries=2)
    for universe, source, header, samples, checksum in checks:
        print(f"\nChiamata Azure: {universe} ({len(samples)} testi)")
        try:
            matrix, tokens = create_embeddings(client, samples)
            if sha256_file(source) != checksum:
                raise ValueError(
                    f"CSV {source.name} modificato durante il pilot: stop per sicurezza."
                )
            save_outputs(output_dir, universe, source, checksum, header, samples, matrix, tokens)
        except APIStatusError as exc:
            raise SystemExit(f"Azure HTTP {exc.status_code}: {exc.message}") from None
        except (APIConnectionError, APITimeoutError) as exc:
            raise SystemExit(f"Errore rete o timeout Azure: {exc}") from None
        except (ValueError, OSError) as exc:
            raise SystemExit(f"Errore nella validazione/scrittura: {exc}") from None

    print("\nPILOT COMPLETATO: 10 embedding validati e salvati. NON e' stato eseguito il batch completo.")


if __name__ == "__main__":
    main()
