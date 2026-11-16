import unittest, tempfile
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import week4b_step11d2_lineage_discovery as m

class Tests(unittest.TestCase):
    def test_casefold(self): self.assertEqual(m.norm_casefold('  Used   By '),'used by')
    def test_sha(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a'; p.write_text('x',encoding='utf-8')
            self.assertEqual(len(m.sha256(p)),64)
    def test_candidate_columns(self):
        p,e,k=m.candidate_columns(['report_id','predicate','evidence_text'])
        self.assertIn('predicate',p); self.assertIn('evidence_text',e); self.assertIn('report_id',k)
    def test_no_fuzzy_function(self):
        self.assertFalse(hasattr(m,'fuzzy_match'))
    def test_markers(self): self.assertIn('predicate_id',m.MARKERS)
    def test_evidence_hints(self): self.assertIn('evidence_text',m.EVIDENCE_COL_HINTS)

if __name__=='__main__': unittest.main(verbosity=2)
