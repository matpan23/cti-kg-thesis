from __future__ import annotations
import importlib.util
import sys
import unittest
from pathlib import Path

def load():
    p = Path(__file__).with_name("week4b_v2_step4_repair_llm.py")
    spec = importlib.util.spec_from_file_location("repair_llm_v2", p)
    m = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m

m = load()

def q():
    return {
        "canonical_id": "C1",
        "canonical_name": "x",
        "founder_norm_key": "a",
        "members": [
            {"norm_key":"a","n_assertions":1,"definition":"","subject_role":"","object_role":"","example_1":"","example_2":""},
            {"norm_key":"b","n_assertions":1,"definition":"","subject_role":"","object_role":"","example_1":"","example_2":""},
            {"norm_key":"c","n_assertions":1,"definition":"","subject_role":"","object_role":"","example_1":"","example_2":""},
        ],
        "constraints": [],
    }

class Tests(unittest.TestCase):
    def test_missing_diagnostic(self):
        qq=q()
        p=m.Partition(groups=[m.Group(members=["a","b"],reason="valid reason")], cluster_reason="valid cluster reason")
        e=m.partition_errors(qq,p)
        self.assertTrue(any("missing norm_key(s): c" in x for x in e))

    def test_duplicate_diagnostic(self):
        qq=q()
        p=m.Partition(groups=[
            m.Group(members=["a","b"],reason="valid reason"),
            m.Group(members=["b","c"],reason="valid reason"),
        ], cluster_reason="valid cluster reason")
        e=m.partition_errors(qq,p)
        self.assertTrue(any("duplicate norm_key(s): b" in x for x in e))

    def test_fallback_different(self):
        qq=q()
        qq["constraints"]=[{"pair_id":"P1","a":"a","b":"b","label":"DIFFERENT"}]
        p=m.conservative_fallback(qq)
        m.validate(qq,p)
        gid={x:i for i,g in enumerate(p.groups) for x in g.members}
        self.assertNotEqual(gid["a"],gid["b"])

    def test_fallback_same(self):
        qq=q()
        qq["constraints"]=[{"pair_id":"P1","a":"a","b":"b","label":"SAME"}]
        p=m.conservative_fallback(qq)
        m.validate(qq,p)
        gid={x:i for i,g in enumerate(p.groups) for x in g.members}
        self.assertEqual(gid["a"],gid["b"])
        self.assertNotEqual(gid["a"],gid["c"])

    def test_contradiction_rejected(self):
        qq=q()
        qq["constraints"]=[
            {"pair_id":"P1","a":"a","b":"b","label":"SAME"},
            {"pair_id":"P2","a":"a","b":"b","label":"DIFFERENT"},
        ]
        with self.assertRaises(ValueError):
            m.conservative_fallback(qq)

if __name__ == "__main__":
    unittest.main(verbosity=2)
