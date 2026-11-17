from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).with_name("week4b_v2_step5.py")
spec = importlib.util.spec_from_file_location("week4b_v2_step5", MODULE_PATH)
m = importlib.util.module_from_spec(spec)
assert spec and spec.loader
sys.modules[spec.name] = m
spec.loader.exec_module(m)


class Step5Tests(unittest.TestCase):
    def test_version(self):
        self.assertEqual(m.PATCH_VERSION, "week4b-v2-step5-v1-20261117")

    def test_effective_norm_key_normal(self):
        self.assertEqual(m.effective_norm_key("used", "use"), "use")

    def test_effective_norm_key_fallback(self):
        self.assertEqual(m.effective_norm_key("not", ""), "raw::not")

    def test_ratio(self):
        self.assertEqual(m.ratio(10, 5), 2.0)

    def test_group_normalized(self):
        rows = [
            {"predicate_raw": "uses", "norm_key": "use", "n_assertions": "2"},
            {"predicate_raw": "used", "norm_key": "use", "n_assertions": "3"},
            {"predicate_raw": "not", "norm_key": "", "n_assertions": "1"},
        ]
        out = {r["label"]: r for r in m.group_normalized(rows)}
        self.assertEqual(out["use"]["n_assertions"], 5)
        self.assertEqual(out["use"]["n_members"], 2)
        self.assertEqual(out["raw::not"]["n_members"], 1)

    def test_group_canonical_member_units(self):
        rows = [
            {"predicate_raw": "uses", "norm_key": "use", "canonical_id": "C1", "canonical_name": "uses", "n_assertions": "2"},
            {"predicate_raw": "used", "norm_key": "use", "canonical_id": "C1", "canonical_name": "uses", "n_assertions": "3"},
            {"predicate_raw": "employs", "norm_key": "employ", "canonical_id": "C1", "canonical_name": "uses", "n_assertions": "4"},
        ]
        by_norm = m.group_canonical(rows, "normalized_keys")[0]
        by_raw = m.group_canonical(rows, "raw_predicates")[0]
        self.assertEqual(by_norm["n_members"], 2)
        self.assertEqual(by_raw["n_members"], 3)
        self.assertEqual(by_norm["n_assertions"], 9)

    def test_coverage_minimum_units(self):
        groups = [
            {"label": "a", "n_assertions": 6, "n_members": 1},
            {"label": "b", "n_assertions": 3, "n_members": 1},
            {"label": "c", "n_assertions": 1, "n_members": 1},
        ]
        result = m.coverage_stats(groups, 10, [0.8, 0.9])
        self.assertEqual(result["thresholds"]["cover_80_pct"]["n_units"], 2)
        self.assertEqual(result["thresholds"]["cover_90_pct"]["n_units"], 2)

    def test_level_metrics_shared(self):
        groups = [
            {"label": "a", "n_assertions": 7, "n_members": 2},
            {"label": "b", "n_assertions": 3, "n_members": 1},
        ]
        metric, _ = m.level_metrics("x", 4, groups, 10, "test", [0.8, 0.9])
        self.assertEqual(metric["output_distinct_units"], 2)
        self.assertEqual(metric["assertions_on_shared_units"], 7)
        self.assertAlmostEqual(metric["assertion_share_on_shared_units"], 0.7)


if __name__ == "__main__":
    unittest.main(verbosity=2)
