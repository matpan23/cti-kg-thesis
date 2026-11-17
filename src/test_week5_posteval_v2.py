from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

def load(name: str, filename: str):
    p = Path(__file__).with_name(filename)
    spec = importlib.util.spec_from_file_location(name, p)
    m = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m

s = load("sens", "week5_sensitivity_summary_v2.py")
e = load("err", "week5_error_analysis_sample_v2.py")


class PostEvalTests(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(s.PATCH_VERSION, "week5-posteval-v2-v1-20261117")
        self.assertEqual(e.PATCH_VERSION, "week5-posteval-v2-v1-20261117")

    def test_sensitivity_extract(self):
        m = {
            "scope": "FULL_GOLD",
            "counts": {"reports": 25, "gold_relations": 100, "pred_relations": 90},
            "relation_partial": {
                "status": "ASSESSED", "tp": 70, "fp": 20, "fn": 30,
                "precision": 70/90, "recall": .7, "f1": .736842105,
            },
        }
        r = s.extract("X", m)
        self.assertEqual(r["reference"], "X")
        self.assertEqual(r["tp"], 70)

    def test_categories_frozen(self):
        self.assertEqual(
            e.ERROR_CATEGORIES,
            ["SPAN_WRONG", "PREDICATE_TOO_GENERIC", "HALLUCINATED_RELATION", "MISSING_RELATION", "GOLD_ERROR"],
        )

    def test_error_sampling_stratified(self):
        rows = []
        for i in range(60):
            rows.append({"error_type": "FP", "report_id": "R", "id": f"F{i}"})
            rows.append({"error_type": "FN", "report_id": "R", "id": f"N{i}"})
        out = e.sample_errors(rows, 50, 42)
        self.assertEqual(len(out), 100)
        self.assertEqual(sum(r["error_type"] == "FP" for r in out), 50)
        self.assertEqual(sum(r["error_type"] == "FN" for r in out), 50)

    def test_error_sampling_reproducible(self):
        rows = []
        for i in range(60):
            rows.append({"error_type": "FP", "report_id": "R", "id": f"F{i}"})
            rows.append({"error_type": "FN", "report_id": "R", "id": f"N{i}"})
        a = [r["id"] for r in e.sample_errors(rows, 50, 42)]
        b = [r["id"] for r in e.sample_errors(rows, 50, 42)]
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main(verbosity=2)
