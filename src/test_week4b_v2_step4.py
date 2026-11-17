from __future__ import annotations

import importlib.util
import sys
import unittest
import numpy as np
from pathlib import Path


MODULE_PATH = Path(__file__).with_name("week4b_v2_step4.py")
spec = importlib.util.spec_from_file_location("week4b_v2_step4", MODULE_PATH)
m = importlib.util.module_from_spec(spec)
assert spec and spec.loader
sys.modules[spec.name] = m
spec.loader.exec_module(m)


class Step4Tests(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(m.PATCH_VERSION, "week4b-v2-step4-v1-20261117")
        self.assertEqual(m.PROMPT_VERSION, "week4b-v2-step4-canonicalize-v1")
        self.assertEqual(len(m.prompt_sha256()), 64)

    def test_snake_case(self):
        self.assertEqual(m.snake_case_name("Communicates With"), "communicates_with")
        self.assertEqual(m.snake_case_name("  used-by "), "used_by")
        self.assertEqual(m.snake_case_name("123 relation"), "relation_123_relation")

    def test_unique_name_does_not_silently_merge(self):
        name, changed = m.unique_name("uses", {"uses"})
        self.assertEqual(name, "uses_2")
        self.assertTrue(changed)

    def test_blocked_canonical_excluded_from_candidates(self):
        canonicals = [
            {
                "canonical_id": "C0001",
                "candidate_eligible": False,
                "embedding": np.asarray([1.0, 0.0], dtype=np.float32),
            },
            {
                "canonical_id": "C0002",
                "candidate_eligible": True,
                "embedding": np.asarray([0.8, 0.2], dtype=np.float32),
            },
        ]
        got = m.top_k_candidates(
            np.asarray([1.0, 0.0], dtype=np.float32),
            canonicals,
            5,
        )
        self.assertEqual([x["canonical_id"] for x in got], ["C0002"])

    def test_top_k_similarity_order(self):
        canonicals = [
            {
                "canonical_id": "C0001",
                "candidate_eligible": True,
                "embedding": np.asarray([1.0, 0.0], dtype=np.float32),
            },
            {
                "canonical_id": "C0002",
                "candidate_eligible": True,
                "embedding": np.asarray([0.0, 1.0], dtype=np.float32),
            },
        ]
        got = m.top_k_candidates(
            np.asarray([0.9, 0.1], dtype=np.float32),
            canonicals,
            1,
        )
        self.assertEqual(got[0]["canonical_id"], "C0001")

    def test_direction_profile(self):
        self.assertEqual(
            m.direction_profile({"weighted_forward": "10", "weighted_inverse": "0"}),
            "forward_only(10)",
        )
        self.assertEqual(
            m.direction_profile({"weighted_forward": "3", "weighted_inverse": "2"}),
            "mixed(forward=3,inverse=2)",
        )

    def test_tail_id_is_deterministic(self):
        self.assertEqual(m.tail_canonical_id("x"), m.tail_canonical_id("x"))
        self.assertNotEqual(m.tail_canonical_id("x"), m.tail_canonical_id("y"))

    def test_build_full_outputs_keeps_tail_self_canonical(self):
        normalized = [
            {
                "predicate_raw": "uses",
                "norm_key": "use",
                "modality": "asserted",
                "status": "asserted",
                "polarity": "positive",
                "direction": "forward",
                "n_assertions": "10",
            },
            {
                "predicate_raw": "weird relation",
                "norm_key": "weird relation",
                "modality": "asserted",
                "status": "asserted",
                "polarity": "positive",
                "direction": "forward",
                "n_assertions": "2",
            },
        ]
        canonicals = [{
            "canonical_id": "C0001",
            "name": "uses",
            "definition": "d",
            "subject_role": "s",
            "object_role": "o",
            "n_members": 1,
            "n_assertions_covered": 10,
            "candidate_eligible": True,
            "founder_norm_key": "use",
            "member_norm_keys": ["use"],
        }]
        register, mapping = m.build_full_outputs(
            definitions=[],
            normalized_rows=normalized,
            canonicals=canonicals,
            key_to_canonical={"use": "C0001"},
        )
        tail = next(r for r in register if r["scope"] == "TAIL_SELF_CANONICAL")
        self.assertEqual(tail["name"], "weird relation")
        mapped = next(r for r in mapping if r["predicate_raw"] == "weird relation")
        self.assertEqual(mapped["canonical_id"], tail["canonical_id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
