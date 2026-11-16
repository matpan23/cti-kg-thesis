"""Test offline senza dati o credenziali reali; eseguire come file."""
import sys
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import week4b_clustering_preflight as mod


def test_neighbors():
    n = 10
    rng = np.random.default_rng(4)
    arr = rng.normal(size=(n, mod.DIMENSIONS)).astype(np.float32)
    arr /= np.linalg.norm(arr, axis=1)[:, None]
    rows = [
        {"embedding_request_id": f"id{i}", "embedding_text": f"phrase {i}",
         "assertion_kind": "relation"}
        for i in range(n)
    ]
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "matrix.npz"
        np.savez_compressed(path, embeddings=arr)
        summary, pairs = mod.analyze_universe(path, rows, "entity_relations", 4, 8)
    assert summary["vectors"] == n
    assert summary["dimensions"] == mod.DIMENSIONS
    assert len(pairs) == 12
    assert all(p["anchor_embedding_index"] != p["candidate_embedding_index"] for p in pairs)


def test_csv_safety():
    assert mod.safe_spreadsheet("=SUM(A1:A2)").startswith("'")
    assert mod.safe_spreadsheet("regular predicate") == "regular predicate"


if __name__ == "__main__":
    test_neighbors()
    test_csv_safety()
    print("TEST PASS: diagnosi e protezione output CSV")
