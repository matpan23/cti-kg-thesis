"""Offline regression tests. NEVER call Azure."""
from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import numpy as np

# For offline test environments without the OpenAI package, stub imports only.
# These tests pass a FakeEmbeddings client and NEVER make network calls.
try:
    from openai import OpenAI as _OpenAI
except ImportError:
    openai_stub = types.ModuleType("openai")
    for name in ("APIConnectionError", "APIStatusError", "APITimeoutError"):
        setattr(openai_stub, name, type(name, (Exception,), {}))
    openai_stub.OpenAI = object
    sys.modules["openai"] = openai_stub

MODULE_PATH = Path(__file__).resolve().parents[1] / "src" / "week4b_embedding_full.py"
spec = importlib.util.spec_from_file_location("week4b_embedding_full", MODULE_PATH)
batch = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(batch)


class FakeEmbeddings:
    def __init__(self):
        self.calls = 0

    def create(self, *, model, input, dimensions, encoding_format):
        assert model == batch.DEPLOYMENT
        assert dimensions == batch.DIMENSIONS
        assert encoding_format == "float"
        self.calls += 1
        items = []
        for i, text in enumerate(input):
            vector = np.zeros(dimensions, dtype=np.float32)
            vector[0] = float(len(text))
            vector[1] = float(i + 1)
            items.append(SimpleNamespace(index=i, embedding=vector.tolist()))
        return SimpleNamespace(data=items, usage=SimpleNamespace(total_tokens=len(input) * 2))


class Week4BBatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.output = self.dir / "output"
        self.source = self.dir / "fake.csv"
        self.header = ["embedding_request_id", "assertion_kind", "embedding_text", "raw_predicate_count", "frequency_sum", "predicate_ids"]
        self.rows = [
            {"embedding_request_id": f"E-{i}", "assertion_kind": "entity_relation", "embedding_text": f"predicate test {i}", "raw_predicate_count": "1", "frequency_sum": "2", "predicate_ids": f"P-{i}"}
            for i in range(5)
        ]
        import csv
        with self.source.open("w", encoding="utf-8", newline="") as file:
            w = csv.DictWriter(file, fieldnames=self.header)
            w.writeheader()
            w.writerows(self.rows)
        self.sha = batch.sha256_file(self.source)
        self.embeddings = FakeEmbeddings()
        self.client = SimpleNamespace(embeddings=self.embeddings)
        self.guard = batch.RateGuard(safe_tpm=1000000, min_interval=0)

    def run_universe(self, limit=None, verify=False):
        return batch.run_universe(
            "entity_relations", self.source, self.header, self.rows, self.sha, self.output,
            batch_size=2, client=None if verify else self.client,
            guard=None if verify else self.guard, max_new_batches=limit, verify_only=verify,
        )

    def test_resume_and_final_matrix(self):
        c, total = self.run_universe(limit=1)
        self.assertEqual((c, total), (1, 3))
        self.assertEqual(self.embeddings.calls, 1)
        matrix_path, meta_path, manifest_path = batch.final_paths(self.output, "entity_relations")
        self.assertFalse(manifest_path.exists())
        c, total = self.run_universe()
        self.assertEqual((c, total), (3, 3))
        self.assertEqual(self.embeddings.calls, 3)
        self.assertTrue(batch.verify_final(self.output, batch.config_for("entity_relations", self.source, self.sha, 5, 2)))
        with np.load(matrix_path, allow_pickle=False) as arr:
            self.assertEqual(arr["embeddings"].shape, (5, 3072))
            self.assertAlmostEqual(arr["embeddings"][4, 0], float(len("predicate test 4")))
        with meta_path.open("r", encoding="utf-8") as stream:
            self.assertEqual(sum(1 for _ in stream) - 1, 5)
        self.assertEqual(json.loads(manifest_path.read_text(encoding="utf-8"))["total_tokens_reported"], 10)
        c, total = self.run_universe()
        self.assertEqual((c, total), (3, 3))
        self.assertEqual(self.embeddings.calls, 3, "Resume must not repeat paid calls")
        c, total = self.run_universe(verify=True)
        self.assertEqual((c, total), (3, 3))
        self.assertEqual(self.embeddings.calls, 3)

    def test_event_arguments_second_universe(self):
        from copy import deepcopy
        args_rows = deepcopy(self.rows[:3])
        for r in args_rows:
            r["assertion_kind"] = "event_argument"
        self.rows = args_rows
        self.run_universe = lambda limit=None, verify=False: batch.run_universe(
            "event_arguments", self.source, self.header, self.rows, self.sha,
            self.output, batch_size=2, client=None if verify else self.client,
            guard=None if verify else self.guard, max_new_batches=limit, verify_only=verify,
        )
        c, total = self.run_universe()
        self.assertEqual((c, total), (2, 2))
        with np.load(self.output / "embeddings_event_arguments_v1.npz", allow_pickle=False) as data:
            self.assertEqual(data["embeddings"].shape, (3, 3072))
        self.assertTrue(batch.verify_final(self.output, batch.config_for("event_arguments", self.source, self.sha, 3, 2)))

    def test_input_change_does_not_mix_checkpoints(self):
        self.run_universe(limit=1)
        new_rows = [r.copy() for r in self.rows]
        new_rows[0]["embedding_text"] = "changed text"
        with self.assertRaisesRegex(ValueError, "Checkpoint .* non corrispondente"):
            batch.verify_batch(self.output / "_checkpoints" / "entity_relations", new_rows, batch.config_for("entity_relations", self.source, self.sha, 5, 2), 0, 2)

    def test_checkpoint_tamper_detection(self):
        self.run_universe(limit=1)
        checkpoints = self.output / "_checkpoints" / "entity_relations"
        npz, js = batch.batch_paths(checkpoints, 0, 2)
        with npz.open("ab") as stream:
            stream.write(b"altered")
        with self.assertRaisesRegex(ValueError, "SHA256"):
            batch.verify_batch(checkpoints, self.rows, batch.config_for("entity_relations", self.source, self.sha, 5, 2), 0, 2)


if __name__ == "__main__":
    unittest.main()
