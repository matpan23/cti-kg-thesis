from __future__ import annotations
import importlib.util,sys,unittest
from pathlib import Path

def load(name,file):
    p=Path(__file__).with_name(file)
    spec=importlib.util.spec_from_file_location(name,p)
    m=importlib.util.module_from_spec(spec); sys.modules[name]=m; spec.loader.exec_module(m)
    return m

prep=load("prep","week4b_v2_step7_deterministic_v2_prepare.py")
fin=load("fin","week4b_v2_step7_deterministic_v2_finalize.py")

class T(unittest.TestCase):
    def test_pair_key_unordered(self):
        self.assertEqual(prep.pair_key("a","b"),prep.pair_key("b","a"))
    def test_reservoir_exclusion(self):
        groups={("use","direct"):["a","b","c","d"],("target","direct"):["e","f","g"]}
        counts={x:{"example_1_evidence_text":"ev","example_1_assertion_id":"id"} for vals in groups.values() for x in vals}
        excluded={prep.pair_key("a","b"),prep.pair_key("e","f")}
        out,pool=prep.reservoir(groups,counts,3,123,excluded)
        self.assertEqual(pool,7)
        self.assertEqual(len(out),3)
        for _,a,b in out:
            self.assertNotIn(prep.pair_key(a,b),excluded)
    def test_disjoint_sampling(self):
        groups={("use","direct"):[f"u{i}" for i in range(30)]}
        counts={x:{"example_1_evidence_text":"ev","example_1_assertion_id":"id"} for x in groups[("use","direct")]}
        r1,_=prep.reservoir(groups,counts,20,42,set())
        old={prep.pair_key(a,b) for _,a,b in r1}
        cal,_=prep.reservoir(groups,counts,10,43,old)
        calk={prep.pair_key(a,b) for _,a,b in cal}
        ev,_=prep.reservoir(groups,counts,20,44,old|calk)
        evk={prep.pair_key(a,b) for _,a,b in ev}
        self.assertFalse(old & calk)
        self.assertFalse(old & evk)
        self.assertFalse(calk & evk)
    def test_wilson(self):
        lo,hi=fin.wilson(170,200)
        self.assertLess(lo,.85); self.assertGreater(hi,.85)

if __name__=="__main__":
    unittest.main(verbosity=2)
