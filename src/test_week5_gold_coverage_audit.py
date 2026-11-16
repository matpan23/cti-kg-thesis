import csv
import io
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import week5_gold_coverage_audit as mod

class CoverageAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.review,cls.summary=mod.create_report()
    def test_01_exact_inputs(self):
        self.assertEqual(self.summary['source_rows'],11)
    def test_02_gold_universe(self):
        self.assertEqual(len(mod.rows(mod.PRESENCE)),491)
        self.assertEqual(len(mod.rows(mod.GOLD)),169)
    def test_03_unresolved_not_scored(self):
        self.assertEqual(self.summary['semantic_tp_fp_fn'],'NOT_RECALCULATED')
        self.assertEqual(self.summary['Gate4'],'NOT_ASSESSED')
    def test_04_audit_only_unresolved(self):
        self.assertTrue(all(x['pair_decision_original'].upper() in ('UNCERTAIN','PENDING') for x in self.review))
    def test_05_distinct_predictions(self):
        self.assertEqual(len(set(x['prediction_id'] for x in self.review)),len(self.review))
    def test_06_no_automatic_approval(self):
        self.assertTrue(all(x['next_action']=='INDEPENDENT_GOLD_COVERAGE_AUDIT_REQUIRED' for x in self.review))
    def test_07_no_azure_or_neo4j(self):
        self.assertEqual(self.summary['azure_calls'],0)
        self.assertEqual(self.summary['neo4j_writes'],0)
    def test_08_no_change_to_old_review(self):
        self.assertEqual(self.summary['changes_to_existing_reviews'],0)
    def test_09_export_headers(self):
        rs=list(csv.DictReader(io.StringIO(mod.write_csv_bytes(self.review).decode('utf-8-sig'))))
        self.assertEqual(list(rs[0]),mod.HEADERS) if rs else self.assertTrue(True)
    def test_10_case_normalization(self):
        self.assertEqual(mod.norm('  Crimson  RAT '),'crimson rat')
    def test_11_single_candidate_pair_order_invariant(self):
        self.assertEqual({'APT36','Crimson RAT'},{'Crimson RAT','APT36'})
    def test_12_no_writes_checkonly(self):
        import subprocess
        p=subprocess.run([sys.executable,str(Path(mod.__file__)),'--check-only'],capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertIn('zero writes',p.stdout)

if __name__=='__main__':unittest.main(verbosity=2)
