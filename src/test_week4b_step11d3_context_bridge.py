from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
MOD_PATH = HERE / "week4b_step11d3_context_bridge.py"
spec = importlib.util.spec_from_file_location("step11d3", MOD_PATH)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class ContextBridgeTests(unittest.TestCase):
    def test_exact_key_trim_only(self):
        self.assertEqual(m.exact_key(" uses "), "uses")
        self.assertNotEqual(m.exact_key("Uses"), m.exact_key("uses"))

    def test_choose_evidence(self):
        self.assertEqual(m.choose_evidence_col(["x", "evidence_text"]), "evidence_text")
        self.assertIsNone(m.choose_evidence_col(["x", "y"]))

    def _source(self, rows, scope="entity_relations"):
        return [{
            "priority": 1,
            "scope": scope,
            "relative": Path("fake.csv"),
            "predicate_col": "relation_label",
            "evidence_col": "evidence_text",
            "key_cols": ["report_id"],
            "df": pd.DataFrame(rows),
        }]

    def test_unique_exact_context(self):
        inp = {"entity_relations": pd.DataFrame([{"predicate_id":"P1","predicate_raw":"uses"}])}
        s = self._source([{"relation_label":"uses","evidence_text":"APT28 uses X","report_id":"R1"}])
        summary, detail = m.build_bridge(inp, s)
        self.assertEqual(summary.iloc[0]["context_status"], "UNIQUE_EXACT_CONTEXT_CANDIDATE")
        self.assertEqual(len(detail), 1)
        self.assertEqual(detail.iloc[0]["provenance_certified"], "NO")

    def test_multi_exact_context(self):
        inp = {"entity_relations": pd.DataFrame([{"predicate_id":"P1","predicate_raw":"uses"}])}
        s = self._source([
            {"relation_label":"uses","evidence_text":"A uses X","report_id":"R1"},
            {"relation_label":"uses","evidence_text":"B uses Y","report_id":"R2"},
        ])
        summary, _ = m.build_bridge(inp, s)
        self.assertEqual(summary.iloc[0]["context_status"], "MULTI_EXACT_CONTEXT_CANDIDATES")

    def test_no_fuzzy_or_casefold(self):
        inp = {"entity_relations": pd.DataFrame([{"predicate_id":"P1","predicate_raw":"uses"}])}
        s = self._source([{"relation_label":"Uses","evidence_text":"A Uses X","report_id":"R1"}])
        summary, detail = m.build_bridge(inp, s)
        self.assertEqual(summary.iloc[0]["context_status"], "NO_EXACT_CONTEXT")
        self.assertTrue(detail.empty)

    def test_empty_evidence_not_positive(self):
        inp = {"entity_relations": pd.DataFrame([{"predicate_id":"P1","predicate_raw":"uses"}])}
        s = self._source([{"relation_label":"uses","evidence_text":"","report_id":"R1"}])
        summary, _ = m.build_bridge(inp, s)
        self.assertEqual(summary.iloc[0]["context_status"], "NO_EXACT_CONTEXT")

    def test_cluster_review_left_join(self):
        members = pd.DataFrame([{"universe":"entity_relations","predicate_id":"P1","candidate_group_id":"G1"}])
        summary = pd.DataFrame([{"universe":"entity_relations","predicate_id":"P1","context_status":"NO_EXACT_CONTEXT"}])
        out = m.build_cluster_review(members, summary)
        self.assertEqual(len(out), 1)
        self.assertEqual(out.iloc[0]["candidate_group_id"], "G1")


if __name__ == "__main__":
    unittest.main(verbosity=2)
