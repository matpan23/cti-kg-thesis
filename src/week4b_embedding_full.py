"""Week 4b / STEP 10: full Azure embeddings batch with resumable checkpoints.

Run from cti-kg-thesis-starter (PowerShell, .venv activated):
    python src/week4b_embedding_full.py --check-only
    python src/week4b_embedding_full.py --max-new-batches 1
    python src/week4b_embedding_full.py
    python src/week4b_embedding_full.py --verify-only

This script ONLY READS the frozen input CSVs. It does not modify the pilot,
Gold Standard, Neo4j database, existing .env settings, or prior deliverables.
The Azure API key is requested via getpass, or AZURE_EMBEDDING_API_KEY.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import sys
import time
from collections import deque
from datetime import datetime, timezone
from getpass import getpass
from pathlib import Path
from types import SimpleNamespace

try:
    import numpy as np
    from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI
except ImportError as exc:
    raise SystemExit(
        f"Dipendenza mancante: {exc}. Esegui: "
        "python -m pip install -r requirements-week4b-embedding.txt"
    ) from exc

BASE_URL = os.environ.get(
    "AZURE_EMBEDDING_BASE_URL",
    "https://mpanza13-8786-resource.services.ai.azure.com/openai/v1/",
).strip().rstrip("/") + "/"
DEPLOYMENT = "text-embedding-3-large"
DIMENSIONS = 3072
DEFAULT_BATCH_SIZE = 64
SAFE_TPM = 100_000  # prudente: il deployment ha 120.000 TPM, come da screenshot
MIN_REQUEST_INTERVAL = 0.35  # max ~171 RPM lato client (deployment: 720 RPM)
MAX_ATTEMPTS = 6
INPUT_RELATIVE = Path("outputs/week4/week4b/week4b-embedding-input-v1")
OUTPUT_RELATIVE = Path("outputs/week4/week4b/week4b-embedding-full-v1")
INPUTS = (
    ("entity_relations", "embedding_requests_entity_relations_v1.csv", 12689),
    ("event_arguments", "embedding_requests_event_arguments_v1.csv", 20355),
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_values(values: list[str]) -> str:
    digest = hashlib.sha256()
    for value in values:
        # prefix by byte length: unambiguous even when values contain newlines
        raw = value.encode("utf-8")
        digest.update(len(raw).to_bytes(8, "big"))
        digest.update(raw)
    return digest.hexdigest()


def atomic_json(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".writing")
    with tmp.open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(obj, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


def atomic_npz(path: Path, matrix: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".writing")
    with tmp.open("wb") as stream:
        np.savez_compressed(stream, embeddings=matrix)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


def root_dir() -> Path:
    possibilities = (Path.cwd(), Path(__file__).resolve().parent.parent)
    for root in possibilities:
        if (root / INPUT_RELATIVE).is_dir():
            return root.resolve()
    raise ValueError(
        "Cartella dei CSV non trovata: esegui dalla root cti-kg-thesis-starter "
        "e inserisci lo script in src/."
    )


def load_input(path: Path, expected: int) -> tuple[list[str], list[dict[str, str]], str]:
    if not path.is_file():
        raise ValueError(f"File mancante: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        header = reader.fieldnames or []
        required = ("embedding_request_id", "assertion_kind", "embedding_text")
        missing = [field for field in required if field not in header]
        if missing:
            raise ValueError(f"Colonne mancanti in {path.name}: {missing}. Trovate: {header}")
        records: list[dict[str, str]] = []
        seen_ids: set[str] = set()
        for i, record in enumerate(reader, start=1):
            if None in record:
                raise ValueError(f"Riga CSV {i}: numero di colonne inatteso in {path.name}")
            request_id = (record.get("embedding_request_id") or "").strip()
            embedding_text = (record.get("embedding_text") or "").strip()
            if not request_id or not embedding_text:
                raise ValueError(f"Riga CSV {i}: embedding_request_id o embedding_text vuoto")
            if request_id in seen_ids:
                raise ValueError(f"embedding_request_id duplicato: {request_id}")
            seen_ids.add(request_id)
            records.append(record)
    if len(records) != expected:
        raise ValueError(f"{path.name}: {len(records)} righe; ne erano attese {expected}. Nessuna chiamata Azure.")
    checksum = sha256_file(path)
    print(f"OK: {path.name} | righe={len(records):,} | SHA256={checksum[:16]}...", flush=True)
    return header, records, checksum


def config_for(universe: str, source: Path, sha: str, n: int, batch_size: int) -> dict:
    return {
        "stage": "week4b_embedding_full_v1",
        "universe": universe,
        "source_filename": source.name,
        "source_csv_sha256": sha,
        "total_rows": n,
        "batch_size": batch_size,
        "embedding_source_column": "embedding_text",
        "embedding_request_id_column": "embedding_request_id",
        "model_deployment": DEPLOYMENT,
        "base_url": BASE_URL,
        "dimensions": DIMENSIONS,
        "encoding_format": "float",
        "matrix_dtype": "float32",
    }


def ensure_config(checkpoints: Path, config: dict) -> None:
    path = checkpoints / "_run_config.json"
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        if old != config:
            raise ValueError(
                f"Checkpoint incompatibili in {checkpoints}: CSV, batch size o deployment cambiati. "
                "Non cancellare dati esistenti; salva una copia e verifica prima di ripartire."
            )
    else:
        atomic_json(path, config)


def batch_paths(checkpoints: Path, start: int, stop: int) -> tuple[Path, Path]:
    name = f"batch_{start:06d}_{stop - 1:06d}"
    return checkpoints / f"{name}.npz", checkpoints / f"{name}.json"


def verify_batch(
    checkpoints: Path, rows: list[dict[str, str]], config: dict, start: int, stop: int
) -> dict | None:
    matrix_path, meta_path = batch_paths(checkpoints, start, stop)
    if not matrix_path.exists() and not meta_path.exists():
        return None
    if not matrix_path.exists() or not meta_path.exists():
        raise ValueError(
            f"Checkpoint incompleto: {matrix_path.name}. Una parte e' mancante. "
            "Sposta entrambi i file del batch in una cartella di backup, poi ripeti."
        )
    info = json.loads(meta_path.read_text(encoding="utf-8"))
    expected_ids = sha256_values([r["embedding_request_id"] for r in rows[start:stop]])
    expected_texts = sha256_values([r["embedding_text"].strip() for r in rows[start:stop]])
    for key, expected in (
        ("source_csv_sha256", config["source_csv_sha256"]),
        ("universe", config["universe"]),
        ("model_deployment", DEPLOYMENT),
        ("dimensions", DIMENSIONS),
        ("start_index", start),
        ("stop_index_exclusive", stop),
        ("request_ids_sha256", expected_ids),
        ("embedding_texts_sha256", expected_texts),
    ):
        if info.get(key) != expected:
            raise ValueError(f"Checkpoint {meta_path.name}: campo {key} non corrispondente")
    if sha256_file(matrix_path) != info.get("matrix_sha256"):
        raise ValueError(f"Checkpoint alterato: SHA256 non corrisponde a {matrix_path}")
    with np.load(matrix_path, allow_pickle=False) as stored:
        matrix = stored["embeddings"]
        if matrix.shape != (stop - start, DIMENSIONS):
            raise ValueError(f"Checkpoint {matrix_path.name}: shape inattesa {matrix.shape}")
        if matrix.dtype != np.float32 or not np.isfinite(matrix).all():
            raise ValueError(f"Checkpoint {matrix_path.name}: dtype/valori non validi")
    return info


class RateGuard:
    """Conservative rolling 60s budget based on approximate tokens and request pacing."""

    def __init__(self, safe_tpm: int = SAFE_TPM, min_interval: float = MIN_REQUEST_INTERVAL):
        self.events: deque[tuple[float, int]] = deque()
        self.safe_tpm = safe_tpm
        self.min_interval = min_interval
        self.last_request = 0.0

    def before_request(self, inputs: list[str]) -> None:
        # len/3 intentionally over-estimates most English CTI phrases.
        estimate = sum(max(1, math.ceil(len(text.encode("utf-8")) / 3)) for text in inputs)
        if estimate > self.safe_tpm:
            raise ValueError("Singolo batch troppo lungo per il budget prudente: riduci --batch-size")
        while True:
            now = time.monotonic()
            while self.events and now - self.events[0][0] >= 60:
                self.events.popleft()
            used = sum(amount for _, amount in self.events)
            delay_rate = max(0.0, self.min_interval - (now - self.last_request))
            delay_tpm = 0.0
            if used + estimate > self.safe_tpm and self.events:
                delay_tpm = max(0.0, 60.05 - (now - self.events[0][0]))
            wait = max(delay_rate, delay_tpm)
            if wait <= 0:
                break
            time.sleep(wait)
        self.last_request = time.monotonic()
        self.events.append((self.last_request, estimate))


def make_request(client: OpenAI, texts: list[str], guard: RateGuard) -> tuple[np.ndarray, int]:
    for attempt in range(1, MAX_ATTEMPTS + 1):
        guard.before_request(texts)
        try:
            result = client.embeddings.create(
                model=DEPLOYMENT,
                input=texts,
                dimensions=DIMENSIONS,
                encoding_format="float",
            )
            ordered = sorted(result.data, key=lambda item: item.index)
            if [e.index for e in ordered] != list(range(len(texts))):
                raise ValueError("Indici degli embedding Azure mancanti o fuori ordine")
            matrix = np.asarray([item.embedding for item in ordered], dtype=np.float32)
            if matrix.shape != (len(texts), DIMENSIONS):
                raise ValueError(f"Shape inattesa: {matrix.shape}, attesa {(len(texts), DIMENSIONS)}")
            if not np.isfinite(matrix).all():
                raise ValueError("Embedding non finiti (NaN/inf)")
            if not np.any(np.abs(matrix) > 0):
                raise ValueError("Tutti i vettori risultano nulli")
            token_count = result.usage.total_tokens if result.usage is not None else -1
            return matrix, token_count
        except APIStatusError as exc:
            if exc.status_code not in (408, 409, 429, 500, 502, 503, 504):
                raise ValueError(
                    f"Azure HTTP {exc.status_code}: {exc.message}. Non riprovo automaticamente."
                ) from None
            message = f"Azure HTTP {exc.status_code}"
        except (APIConnectionError, APITimeoutError) as exc:
            message = f"Connessione/timeout Azure: {type(exc).__name__}"
        if attempt == MAX_ATTEMPTS:
            raise ValueError(f"{message}. Dopo {MAX_ATTEMPTS} tentativi interrompo: checkpoint salvi.")
        delay = min(60.0, 2.0 ** (attempt - 1))
        print(f"  {message}; tentativo {attempt}/{MAX_ATTEMPTS}, attendo {delay:.0f}s", flush=True)
        time.sleep(delay)
    raise RuntimeError("Percorso non raggiungibile")


def write_checkpoint(
    checkpoints: Path, rows: list[dict[str, str]], config: dict,
    start: int, stop: int, matrix: np.ndarray, tokens: int,
) -> None:
    matrix_path, meta_path = batch_paths(checkpoints, start, stop)
    atomic_npz(matrix_path, matrix)
    info = {
        "stage": "week4b_embedding_checkpoint_v1",
        "created_utc": utc_now(),
        "universe": config["universe"],
        "source_csv_sha256": config["source_csv_sha256"],
        "model_deployment": DEPLOYMENT,
        "dimensions": DIMENSIONS,
        "start_index": start,
        "stop_index_exclusive": stop,
        "count": stop - start,
        "request_ids_sha256": sha256_values([r["embedding_request_id"] for r in rows[start:stop]]),
        "embedding_texts_sha256": sha256_values([r["embedding_text"].strip() for r in rows[start:stop]]),
        "tokens_reported": tokens,
        "matrix_filename": matrix_path.name,
        "matrix_sha256": sha256_file(matrix_path),
    }
    atomic_json(meta_path, info)  # JSON published last -> checkpoint completed


def atomic_metadata(path: Path, header: list[str], records: list[dict[str, str]]) -> None:
    tmp = path.with_name(path.name + ".writing")
    extras = ["embedding_index", "source_row", "predicate_sha256", "embedding_dimensions"]
    fields = extras + [h for h in header if h not in extras]
    with tmp.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for i, record in enumerate(records):
            writer.writerow({
                **record,
                "embedding_index": i,
                "source_row": i + 1,
                "predicate_sha256": hashlib.sha256(record["embedding_text"].strip().encode("utf-8")).hexdigest(),
                "embedding_dimensions": DIMENSIONS,
            })
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


def final_paths(output_dir: Path, universe: str) -> tuple[Path, Path, Path]:
    return (
        output_dir / f"embeddings_{universe}_v1.npz",
        output_dir / f"embedding_metadata_{universe}_v1.csv",
        output_dir / f"manifest_{universe}_v1.json",
    )


def verify_final(output_dir: Path, config: dict) -> bool:
    matrix_path, meta_path, manifest_path = final_paths(output_dir, config["universe"])
    if not manifest_path.exists():
        return False
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for key, value in config.items():
        if manifest.get("config", {}).get(key) != value:
            raise ValueError(f"Manifest finale {manifest_path.name} incompatibile: {key}")
    for f, key in ((matrix_path, "matrix_sha256"), (meta_path, "metadata_sha256")):
        if not f.exists() or sha256_file(f) != manifest.get(key):
            raise ValueError(f"File finale mancante o alterato: {f.name}")
    with np.load(matrix_path, allow_pickle=False) as data:
        matrix = data["embeddings"]
        if matrix.shape != (config["total_rows"], DIMENSIONS):
            raise ValueError(f"Matrice finale {matrix_path.name}: shape inattesa")
        if not np.isfinite(matrix).all():
            raise ValueError(f"Matrice finale {matrix_path.name}: valori non finiti")
    return True


def assemble(
    output_dir: Path, checkpoint_dir: Path, header: list[str],
    rows: list[dict[str, str]], config: dict,
) -> None:
    if verify_final(output_dir, config):
        print(f"  OUTPUT FINALE GIA' VALIDO: {config['universe']} (nessuna nuova richiesta).", flush=True)
        return
    n = len(rows)
    batch_size = config["batch_size"]
    matrix_path, metadata_path, manifest_path = final_paths(output_dir, config["universe"])
    temp_matrix_path = output_dir / f"._assembling_{config['universe']}.npy"
    output_dir.mkdir(parents=True, exist_ok=True)
    mm = np.lib.format.open_memmap(temp_matrix_path, mode="w+", dtype=np.float32, shape=(n, DIMENSIONS))
    batch_infos: list[dict] = []
    try:
        for start in range(0, n, batch_size):
            stop = min(n, start + batch_size)
            info = verify_batch(checkpoint_dir, rows, config, start, stop)
            if info is None:
                raise ValueError(f"Batch {start}:{stop} mancante in assemblaggio")
            chunk_file, _ = batch_paths(checkpoint_dir, start, stop)
            with np.load(chunk_file, allow_pickle=False) as stored:
                mm[start:stop, :] = stored["embeddings"]
            batch_infos.append(info)
        mm.flush()
        if not np.isfinite(mm).all():
            raise ValueError("Matrice aggregata contiene NaN/inf")
        atomic_npz(matrix_path, mm)
    finally:
        del mm
        if temp_matrix_path.exists():
            temp_matrix_path.unlink()
    atomic_metadata(metadata_path, header, rows)
    manifest = {
        "stage": "week4b_embedding_full_v1",
        "created_utc": utc_now(),
        "config": config,
        "input_frozen_csv_sha256": config["source_csv_sha256"],
        "total_vectors": n,
        "shape": [n, DIMENSIONS],
        "number_of_batches": len(batch_infos),
        "total_tokens_reported": sum(max(0, b["tokens_reported"]) for b in batch_infos),
        "number_of_batches_without_token_usage": sum(b["tokens_reported"] < 0 for b in batch_infos),
        "matrix_file": matrix_path.name,
        "matrix_sha256": sha256_file(matrix_path),
        "metadata_file": metadata_path.name,
        "metadata_sha256": sha256_file(metadata_path),
        "checkpoint_directory": str(checkpoint_dir.relative_to(output_dir)),
        "request_ids_sha256": sha256_values([r["embedding_request_id"] for r in rows]),
        "embedding_texts_sha256": sha256_values([r["embedding_text"].strip() for r in rows]),
    }
    atomic_json(manifest_path, manifest)  # commit final artifact last
    if not verify_final(output_dir, config):
        raise ValueError("La verifica finale non ha trovato il manifest")
    print(f"  COMPLETATO: {config['universe']}, matrice={(n, DIMENSIONS)}", flush=True)
    print(f"  Matrice: {matrix_path}", flush=True)
    print(f"  Metadati: {metadata_path}", flush=True)
    print(f"  Manifest: {manifest_path}", flush=True)


def run_universe(
    universe: str, source: Path, header: list[str], rows: list[dict[str, str]],
    sha: str, output_dir: Path, batch_size: int,
    client: OpenAI | None, guard: RateGuard | None,
    max_new_batches: int | None, verify_only: bool,
) -> tuple[int, int]:
    checkpoint_dir = output_dir / "_checkpoints" / universe
    config = config_for(universe, source, sha, len(rows), batch_size)
    if verify_only:
        cfg_file = checkpoint_dir / "_run_config.json"
        if not cfg_file.exists():
            print(f"  Nessun checkpoint presente per {universe}")
            return 0, math.ceil(len(rows) / batch_size)
        old_cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
        if old_cfg != config:
            raise ValueError(f"Configurazione salvata incompatibile per {universe}")
    else:
        ensure_config(checkpoint_dir, config)
    total = math.ceil(len(rows) / batch_size)
    completed = 0
    new_created = 0
    for batch_idx, start in enumerate(range(0, len(rows), batch_size), start=1):
        stop = min(start + batch_size, len(rows))
        info = verify_batch(checkpoint_dir, rows, config, start, stop)
        if info is not None:
            completed += 1
            continue
        if verify_only or (max_new_batches is not None and new_created >= max_new_batches):
            continue
        if client is None or guard is None:
            raise RuntimeError("Client Azure mancante")
        texts = [row["embedding_text"].strip() for row in rows[start:stop]]
        matrix, tokens = make_request(client, texts, guard)
        if sha256_file(source) != sha:
            raise ValueError(f"CSV {source.name} modificato durante il batch. Stop prima del salvataggio")
        write_checkpoint(checkpoint_dir, rows, config, start, stop, matrix, tokens)
        completed += 1
        new_created += 1
        if new_created == 1 or new_created % 10 == 0 or completed == total:
            print(
                f"  {universe}: checkpoint {completed}/{total} | nuovi in questa esecuzione={new_created} | "
                f"ultimo {start + 1}-{stop} | token ultimo batch={tokens}",
                flush=True,
            )
    print(f"  STATO {universe}: {completed}/{total} checkpoint validati ({new_created} nuovi)")
    if completed == total:
        if sha256_file(source) != sha:
            raise ValueError("File di input cambiato: assemblaggio annullato")
        if verify_only:
            if verify_final(output_dir, config):
                print(f"  VERIFY PASS: {universe} | matrice finale valida")
            else:
                print(f"  Checkpoint completi ma output finale da assemblare: {universe}")
        else:
            assemble(output_dir, checkpoint_dir, header, rows, config)
    return completed, total


def main() -> None:
    parser = argparse.ArgumentParser(description="Week 4b — embedding completi con checkpoint e ripresa")
    parser.add_argument("--check-only", action="store_true", help="Solo controllo CSV congelati: zero chiamate Azure e zero output")
    parser.add_argument("--verify-only", action="store_true", help="Controlla checkpoint e file finali: zero chiamate Azure")
    parser.add_argument("--max-new-batches", type=int, default=None, metavar="N", help="Massimo N nuovi batch PER universo in questa esecuzione")
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE, help="Testi per chiamata (default: 64). Non cambiarlo durante lo stesso run")
    parser.add_argument("--universe", choices=("all", "entity_relations", "event_arguments"), default="all")
    args = parser.parse_args()
    if args.check_only and args.verify_only:
        parser.error("--check-only e --verify-only non sono compatibili")
    if args.max_new_batches is not None and args.max_new_batches < 1:
        parser.error("--max-new-batches deve essere >= 1")
    if not 1 <= args.batch_size <= 128:
        parser.error("--batch-size deve essere compreso fra 1 e 128")

    print("=== WEEK 4B - STEP 10: EMBEDDING COMPLETI CON CHECKPOINT ===", flush=True)
    root = root_dir()
    selected = [item for item in INPUTS if args.universe in ("all", item[0])]
    checked = []
    # BOTH inputs validated before any API requests, when selected=all.
    for universe, filename, expected in selected:
        source = root / INPUT_RELATIVE / filename
        header, rows, sha = load_input(source, expected)
        checked.append((universe, source, header, rows, sha))
    if args.check_only:
        print("CHECK-ONLY PASS: input validati; zero richieste Azure; zero output scritto.")
        return

    client = None
    guard = None
    if not args.verify_only:
        key = os.environ.get("AZURE_EMBEDDING_API_KEY", "").strip()
        if not key:
            key = getpass("Incolla la chiave API Azure EMBEDDING (non sara' mostrata): ").strip()
        if not key:
            raise ValueError("Chiave API vuota. Nessuna richiesta inviata")
        client = OpenAI(base_url=BASE_URL, api_key=key, timeout=120.0, max_retries=0)
        guard = RateGuard()

    out = root / OUTPUT_RELATIVE
    ok = True
    for universe, source, header, rows, sha in checked:
        print(f"\n--- {universe}: {len(rows):,} testi ---", flush=True)
        count, total = run_universe(
            universe, source, header, rows, sha, out, args.batch_size,
            client, guard, args.max_new_batches, args.verify_only,
        )
        if count < total:
            ok = False
    if ok:
        print("\nSTEP 10: CHECKPOINT COMPLETI PER TUTTI GLI UNIVERSI SELEZIONATI.", flush=True)
        if not args.verify_only:
            print("STEP 10 COMPLETATO: matrici, metadati e manifest finali creati/verificati.", flush=True)
    else:
        print("\nSTEP 10 PARZIALE: checkpoint salvati. Riesegui SENZA --max-new-batches per continuare.", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"\nERRORE CONTROLLATO: {exc}", file=sys.stderr, flush=True)
        raise SystemExit(1) from None
    except KeyboardInterrupt:
        print("\nInterrotto dall'utente. I checkpoint gia' salvati sono riutilizzabili.", file=sys.stderr)
        raise SystemExit(130) from None
