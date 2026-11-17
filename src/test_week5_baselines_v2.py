from __future__ import annotations

import importlib.util
import sys
import tempfile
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

common = load("week5_baseline_common_v2", "week5_baseline_common_v2.py")


class BaselineTests(unittest.TestCase):
    def test_version(self):
        self.assertEqual(common.PATCH_VERSION, "week5-baselines-v2-v1-20261117")

    def test_split_basic(self):
        text = "word " * 2000
        chunks = common.split_text_chars(text, 400, 50)
        self.assertGreater(len(chunks), 1)
        self.assertEqual(chunks[0].start, 0)
        for c in chunks:
            self.assertEqual(c.text, text[c.start:c.end])

    def test_split_reproducible(self):
        text = ("alpha beta gamma delta " * 1000).strip()
        a = [(c.start, c.end, c.text) for c in common.split_text_chars(text, 4000, 200)]
        b = [(c.start, c.end, c.text) for c in common.split_text_chars(text, 4000, 200)]
        self.assertEqual(a, b)

    def test_unique_surface(self):
        text = "aaa Subject relates Object zzz"
        a, b, mode = common.locate_unique_surface(text, "Subject", 0, len(text))
        self.assertEqual(text[a:b], "Subject")
        self.assertTrue(mode.startswith("UNIQUE"))

    def test_ambiguous_surface(self):
        text = "x A y A z"
        a, b, mode = common.locate_unique_surface(text, "A", 0, len(text))
        self.assertIsNone(a)
        self.assertEqual(mode, "AMBIGUOUS_OR_MISSING")

    def test_neutral_relation(self):
        text = "Malware uses PowerShell."
        c = common.Chunk(0, 0, len(text), text)
        row, failures = common.relation_to_neutral(
            report_id="G01", full_text=text, chunk=c,
            subject="Malware", predicate="USES", object_="PowerShell",
            system="TEST", relation_key="1",
        )
        self.assertEqual(row["subject_start_char"], 0)
        self.assertEqual(row["object_start_char"], 13)
        self.assertEqual(failures, [])

    def test_entities_from_relations(self):
        rows = [{
            "report_id":"G01","source_chunk_index":0,
            "subject_surface":"A","subject_start_char":0,"subject_end_char_exclusive":1,
            "object_surface":"B","object_start_char":2,"object_end_char_exclusive":3,
        }]
        ents = common.entities_from_relations(rows, "TEST")
        self.assertEqual(len(ents), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
