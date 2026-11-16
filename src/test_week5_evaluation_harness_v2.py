from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("w5v2", HERE / "week5_evaluation_harness_v2.py")
m = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = m
assert SPEC.loader is not None
SPEC.loader.exec_module(m)


class Week5HarnessV2UnitTests(unittest.TestCase):
    def test_entity_exact_and_partial(self):
        g = [
            {"id": "g1", "report_id": "R", "surface": "APT", "span": m.Span(10, 13)},
            {"id": "g2", "report_id": "R", "surface": "tool", "span": m.Span(20, 24)},
        ]
        p = [
            {"id": "p1", "report_id": "R", "surface": "APT", "span": m.Span(10, 13), "valid": True},
            {"id": "p2", "report_id": "R", "surface": "toolx", "span": m.Span(19, 24), "valid": True},
        ]
        self.assertEqual(len(m.entity_matches(g, p, "exact")), 1)
        self.assertEqual(len(m.entity_matches(g, p, "partial")), 2)

    def test_partial_greatest_overlap_one_to_one(self):
        g = [
            {"id": "g1", "report_id": "R", "surface": "x", "span": m.Span(0, 5)},
            {"id": "g2", "report_id": "R", "surface": "y", "span": m.Span(5, 10)},
        ]
        p = [{"id": "p", "report_id": "R", "surface": "z", "span": m.Span(3, 8), "valid": True}]
        ms = m.entity_matches(g, p, "partial")
        self.assertEqual(len(ms), 1)
        self.assertEqual(ms[0]["gold_id"], "g2")  # g2 has the greatest character overlap

    def test_unique_surface_localization(self):
        text = "xx APT15 used RemoteExec here yy"
        sp, status = m.locate_unique_surface(text, "RemoteExec", m.Span(3, 29))
        self.assertEqual(status, "LOCALIZED_UNIQUE")
        self.assertEqual(text[sp.start:sp.end], "RemoteExec")

    def test_ambiguous_surface_localization(self):
        text = "APT15 used tool; APT15 used other tool"
        sp, status = m.locate_unique_surface(text, "APT15", m.Span(0, len(text)))
        self.assertIsNone(sp)
        self.assertEqual(status, "AMBIGUOUS_SURFACE_IN_EVIDENCE")

    def predicate_map(self):
        return {
            "uses": m.PredicateInfo("uses", "use", "use", "FORWARD"),
            "used tool": m.PredicateInfo("used tool", "use tool", "use", "FORWARD"),
            "used by": m.PredicateInfo("used by", "use by", "use", "INVERSE"),
        }

    def rel(self, rid, sid, oid, pred, status="ASSERTED"):
        return {
            "id": rid, "report_id": "R", "subject_surface": "S", "object_surface": "O",
            "subject_span": sid, "object_span": oid, "predicate": pred,
            "assertion_status": status, "valid_endpoints": True,
        }

    def test_relation_exact_ignores_direction(self):
        g = [self.rel("g", m.Span(0, 2), m.Span(10, 12), "uses")]
        p = [self.rel("p", m.Span(10, 12), m.Span(0, 2), "uses")]
        ms, st = m.relation_matches(g, p, self.predicate_map(), "exact")
        self.assertEqual(st["status"], "ASSESSED")
        self.assertEqual(len(ms), 1)
        self.assertEqual(ms[0]["orientation"], "REVERSED")

    def test_relation_partial_shared_lemma(self):
        pm = self.predicate_map()
        g = [self.rel("g", m.Span(0, 4), m.Span(10, 14), "uses")]
        p = [self.rel("p", m.Span(1, 4), m.Span(10, 13), "used tool")]
        ms, _ = m.relation_matches(g, p, pm, "partial")
        self.assertEqual(len(ms), 1)

    def test_strict_inverse_requires_reversed_endpoints(self):
        pm = self.predicate_map()
        g = [self.rel("g", m.Span(0, 2), m.Span(10, 12), "uses")]
        p = [self.rel("p", m.Span(10, 12), m.Span(0, 2), "used by")]
        ms, st = m.relation_matches(g, p, pm, "strict")
        self.assertEqual(st["status"], "ASSESSED")
        self.assertEqual(len(ms), 1)

    def test_missing_map_disables_official_relation_metrics(self):
        g = [self.rel("g", m.Span(0, 2), m.Span(10, 12), "uses")]
        p = [self.rel("p", m.Span(0, 2), m.Span(10, 12), "uses")]
        for mode in ("exact", "partial", "strict"):
            ms, st = m.relation_matches(g, p, {}, mode)
            self.assertEqual(ms, [])
            self.assertEqual(st["status"], "NOT_ASSESSED")
        pair, st = m.relation_matches(g, p, {}, "pair")
        self.assertEqual(st["status"], "ASSESSED")
        self.assertEqual(len(pair), 1)

    def test_negated_is_not_filtered(self):
        pm = self.predicate_map()
        g = [self.rel("g", m.Span(0, 2), m.Span(10, 12), "uses", "NEGATED")]
        p = [self.rel("p", m.Span(0, 2), m.Span(10, 12), "uses")]
        ms, _ = m.relation_matches(g, p, pm, "partial")
        self.assertEqual(len(ms), 1)
        self.assertEqual(ms[0]["gold_status"], "NEGATED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
