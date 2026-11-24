from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).with_name("week4b_v2_step0_1.py")
spec = importlib.util.spec_from_file_location("week4b_v2_step0_1", MODULE_PATH)
m = importlib.util.module_from_spec(spec)
assert spec and spec.loader
sys.modules[spec.name] = m
spec.loader.exec_module(m)


class Week4bV2Step01Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nlp = m._load_nlp("en_core_web_sm")

    def test_patch_version(self):
        self.assertEqual(m.PATCH_VERSION, "week4b-v2-step0-1-v6-20261116")

    def test_required_protocol_checks(self):
        checks = m.required_normalization_checks(self.nlp)
        self.assertTrue(checks["pass"], checks)

    def test_use_variants(self):
        variants = ["uses", "used", "has used", "are using", "may have used"]
        rows = [m.normalize_predicate(v, self.nlp) for v in variants]
        self.assertEqual({r.norm_key for r in rows}, {"use"})
        self.assertEqual(rows[-1].status, "hedged")

    def test_target_variants(self):
        variants = ["targets", "targeted", "target", "Target", "is targeting"]
        rows = [m.normalize_predicate(v, self.nlp) for v in variants]
        self.assertEqual({r.norm_key for r in rows}, {"target"})

    def test_passive(self):
        r = m.normalize_predicate("is hosted on", self.nlp)
        self.assertEqual(r.norm_key, "host on")
        self.assertEqual(r.direction, "inverse")

    def test_attempted(self):
        r = m.normalize_predicate("attempted to exploit", self.nlp)
        self.assertEqual(r.norm_key, "exploit")
        self.assertEqual(r.modality, "attempted")

    def test_negated_do_support(self):
        r = m.normalize_predicate("did not target", self.nlp)
        self.assertEqual(r.polarity, "negated")
        self.assertEqual(r.norm_key, "target")

    def test_snake_case(self):
        self.assertEqual(m.normalize_predicate("located_in", self.nlp).norm_key, "locate in")
        self.assertEqual(m.normalize_predicate("associated_with", self.nlp).norm_key, "associate with")

    def test_copula(self):
        self.assertEqual(m.normalize_predicate("is", self.nlp).norm_key, "be")
        self.assertEqual(m.normalize_predicate("is a", self.nlp).norm_key, "be")
        self.assertEqual(m.normalize_predicate("is part of", self.nlp).norm_key, "part of")

    def test_lexical_have_preserves_cti_complement(self):
        expected = {
            "has ASN": "have asn",
            "has MD5 hash": "have md5 hash",
            "has SHA256 hash": "have sha256 hash",
            "has IP address": "have ip address",
            "have IP address": "have ip address",
            "has updated IP resolution": "have updated ip resolution",
        }
        for raw, norm in expected.items():
            with self.subTest(raw=raw):
                self.assertEqual(m.normalize_predicate(raw, self.nlp).norm_key, norm)

    def test_counts(self):
        rows = [
            {"assertion_id": "a1", "report_id": "r1", "predicate_raw": "uses", "evidence_text": "e1"},
            {"assertion_id": "a2", "report_id": "r1", "predicate_raw": "uses", "evidence_text": "e2"},
            {"assertion_id": "a3", "report_id": "r2", "predicate_raw": "uses", "evidence_text": "e3"},
            {"assertion_id": "a4", "report_id": "r2", "predicate_raw": "targets", "evidence_text": "e4"},
        ]
        out = m.build_predicate_counts(rows, examples_per_predicate=3)
        uses = next(r for r in out if r["predicate_raw"] == "uses")
        self.assertEqual(uses["n_assertions"], 3)
        self.assertEqual(uses["n_reports"], 2)
        self.assertEqual(uses["example_1_assertion_id"], "a1")
        self.assertEqual(uses["example_3_assertion_id"], "a3")


if __name__ == "__main__":
    unittest.main(verbosity=2)
