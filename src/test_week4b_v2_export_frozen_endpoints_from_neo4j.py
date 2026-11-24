from __future__ import annotations
import csv
import tempfile
import unittest
from pathlib import Path
import importlib.util
import sys

P = Path(__file__).with_name("week4b_v2_export_frozen_endpoints_from_neo4j.py")
spec = importlib.util.spec_from_file_location("m", P)
m = importlib.util.module_from_spec(spec)
sys.modules["m"] = m
spec.loader.exec_module(m)

class TestEndpointExport(unittest.TestCase):
    def test_read_ids_deduplicates(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"k.csv"
            with p.open("w",encoding="utf-8-sig",newline="") as f:
                w=csv.DictWriter(f,fieldnames=["assertion_id_a","assertion_id_b"])
                w.writeheader()
                w.writerow({"assertion_id_a":"A1","assertion_id_b":"A2"})
                w.writerow({"assertion_id_a":"A1","assertion_id_b":"A3"})
            ids, meta=m.read_ids([p])
            self.assertEqual(ids,["A1","A2","A3"])
            self.assertEqual(meta[str(p)]["rows"],2)
            self.assertEqual(meta[str(p)]["distinct_assertion_ids"],3)

    def test_batching(self):
        self.assertEqual(list(m.batched(list(range(7)),3)), [[0,1,2],[3,4,5],[6]])

if __name__=="__main__":
    unittest.main(verbosity=2)
