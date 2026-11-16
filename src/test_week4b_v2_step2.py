from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).with_name("week4b_v2_step2.py")
spec = importlib.util.spec_from_file_location("week4b_v2_step2", MODULE_PATH)
m = importlib.util.module_from_spec(spec)
assert spec and spec.loader
sys.modules[spec.name] = m
spec.loader.exec_module(m)


class Week4bV2Step2Tests(unittest.TestCase):
    def test_patch_version(self):
        self.assertEqual(m.PATCH_VERSION, "week4b-v2-step2-v1-20261116")

    def test_aggregation(self):
        rows = [
            {
                "predicate_raw": "uses",
                "norm_key": "use",
                "n_assertions": "10",
                "direction": "forward",
                "polarity": "positive",
                "status": "asserted",
                "modality": "asserted",
            },
            {
                "predicate_raw": "used",
                "norm_key": "use",
                "n_assertions": "5",
                "direction": "forward",
                "polarity": "positive",
                "status": "asserted",
                "modality": "asserted",
            },
            {
                "predicate_raw": "targeted",
                "norm_key": "target",
                "n_assertions": "8",
                "direction": "forward",
                "polarity": "positive",
                "status": "hedged",
                "modality": "asserted",
            },
        ]
        agg, diag = m.aggregate_norm_keys(rows)
        self.assertEqual(diag["total_assertions"], 23)
        use = next(r for r in agg if r["norm_key"] == "use")
        self.assertEqual(use["n_assertions"], 15)
        self.assertEqual(use["n_raw_predicates"], 2)

    def test_empty_key_identity_fallback(self):
        rows = [
            {
                "predicate_raw": "not",
                "norm_key": "",
                "n_assertions": "1",
                "direction": "forward",
                "polarity": "positive",
                "status": "asserted",
                "modality": "asserted",
            }
        ]
        agg, diag = m.aggregate_norm_keys(rows)
        self.assertEqual(agg[0]["norm_key"], "raw::not")
        self.assertTrue(agg[0]["fallback_identity_key"])
        self.assertEqual(diag["empty_norm_key_assertions"], 1)

    def test_coverage(self):
        rows = [
            {"norm_key": "a", "n_assertions": 50},
            {"norm_key": "b", "n_assertions": 30},
            {"norm_key": "c", "n_assertions": 20},
        ]
        out = m.add_coverage(rows, 100)
        self.assertAlmostEqual(out[0]["coverage"], 0.5)
        self.assertAlmostEqual(out[1]["coverage"], 0.8)
        self.assertAlmostEqual(out[2]["coverage"], 1.0)

    def test_select_target(self):
        rows = [
            {"rank": 1, "coverage": 0.50},
            {"rank": 2, "coverage": 0.80},
            {"rank": 3, "coverage": 0.90},
        ]
        selected, metrics = m.select_head(rows, 0.85, 400)
        self.assertEqual(len(selected), 3)
        self.assertTrue(metrics["target_reached_with_cap"])
        self.assertFalse(metrics["cap_binding"])

    def test_cap_binding(self):
        rows = [
            {"rank": i, "coverage": i / 500}
            for i in range(1, 501)
        ]
        selected, metrics = m.select_head(rows, 0.85, 400)
        self.assertEqual(len(selected), 400)
        self.assertTrue(metrics["cap_binding"])
        self.assertFalse(metrics["target_reached_with_cap"])
        self.assertAlmostEqual(metrics["selected_coverage"], 0.8)


if __name__ == "__main__":
    unittest.main(verbosity=2)
