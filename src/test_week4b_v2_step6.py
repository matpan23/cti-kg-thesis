from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

import numpy as np

MODULE_PATH = Path(__file__).with_name("week4b_v2_step6.py")
spec = importlib.util.spec_from_file_location("week4b_v2_step6", MODULE_PATH)
m = importlib.util.module_from_spec(spec)
assert spec and spec.loader
sys.modules[spec.name] = m
spec.loader.exec_module(m)


class Step6Tests(unittest.TestCase):
    def test_version(self):
        self.assertEqual(m.PATCH_VERSION, "week4b-v2-step6-v1-20261117")

    def test_evidence_first_nonempty(self):
        row = {
            "example_1_assertion_id": "",
            "example_1_evidence_text": "",
            "example_2_assertion_id": "a2",
            "example_2_evidence_text": "context",
        }
        self.assertEqual(m.evidence_for_count_row(row), ("a2", "context"))

    def test_normalized_embedding_matrix(self):
        x = np.array([[3.0, 4.0], [1.0, 0.0]], dtype=np.float32)
        y = m.normalized_embedding_matrix(x)
        self.assertAlmostEqual(float(np.linalg.norm(y[0])), 1.0, places=6)
        self.assertAlmostEqual(float(np.linalg.norm(y[1])), 1.0, places=6)

    def test_fused_candidates_distinct_norm_keys(self):
        meta = {
            "a": {"canonical_id": "C1"},
            "b": {"canonical_id": "C1"},
            "c": {"canonical_id": "C1"},
            "d": {"canonical_id": "C2"},
        }
        out = m.fused_norm_pair_candidates(meta)
        self.assertEqual(len(out), 3)
        self.assertIn(("C1", "a", "b"), out)

    def test_nonfused_excludes_same_canonical(self):
        defs = [
            {"norm_key": "a"},
            {"norm_key": "b"},
            {"norm_key": "c"},
        ]
        meta = {
            "a": {"canonical_id": "C1"},
            "b": {"canonical_id": "C1"},
            "c": {"canonical_id": "C2"},
        }
        emb = m.normalized_embedding_matrix(
            np.array([[1.0, 0.0], [0.9, 0.1], [0.8, 0.2]], dtype=np.float32)
        )
        out = m.nonfused_similarity_candidates(defs, meta, emb)
        pairs = {(a, b) for _, a, b in out}
        self.assertNotIn(("a", "b"), pairs)
        self.assertIn(("a", "c"), pairs)
        self.assertIn(("b", "c"), pairs)

    def test_nonfused_sorted_descending_similarity(self):
        defs = [{"norm_key": "a"}, {"norm_key": "b"}, {"norm_key": "c"}]
        meta = {k: {"canonical_id": f"C{i}"} for i, k in enumerate(["a", "b", "c"], start=1)}
        emb = m.normalized_embedding_matrix(
            np.array([[1.0, 0.0], [0.99, 0.01], [0.0, 1.0]], dtype=np.float32)
        )
        out = m.nonfused_similarity_candidates(defs, meta, emb)
        self.assertEqual((out[0][1], out[0][2]), ("a", "b"))

    def test_flip_pair(self):
        p = {
            "predicate_a": "x", "predicate_b": "y",
            "norm_key_a": "nx", "norm_key_b": "ny",
            "canonical_id_a": "C1", "canonical_id_b": "C2",
            "canonical_name_a": "cx", "canonical_name_b": "cy",
            "direction_a": "forward", "direction_b": "inverse",
            "assertion_id_a": "a1", "assertion_id_b": "a2",
            "evidence_a": "e1", "evidence_b": "e2",
        }
        m.flip_pair(p)
        self.assertEqual(p["predicate_a"], "y")
        self.assertEqual(p["norm_key_a"], "ny")
        self.assertEqual(p["evidence_a"], "e2")

    def test_blind_schema_has_no_private_metadata(self):
        forbidden = {
            "system_pair_type", "norm_key_a", "canonical_id_a",
            "definition_cosine_similarity"
        }
        self.assertFalse(forbidden & set(m.BLIND_FIELDS))

    def test_annotation_instructions_labels(self):
        txt = m.annotation_instructions()
        self.assertIn("SAME", txt)
        self.assertIn("DIFFERENT", txt)
        self.assertIn("same direction", txt)

    def test_private_fields_include_pair_type(self):
        self.assertIn("system_pair_type", m.PRIVATE_FIELDS)
        self.assertIn("canonical_id_a", m.PRIVATE_FIELDS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
