from __future__ import annotations
import csv
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path
import week5_g24_review_audit as m

class ReviewAuditTests(unittest.TestCase):
    def test_01_inputs(self):
        a,g,i,c=m.check()
        self.assertEqual((len(a),len(g),len(c)), (14,87,14))

    def test_02_review_final_12_yes_2_no(self):
        a,_,_,_=m.check()
        keyed={(r['chunk_id'].rsplit('chunk-',1)[-1],r['local_id']):r['reviewer_decision'] for r in a}
        self.assertEqual(Counter(keyed.values()), Counter({'YES':12,'NO':2}))
        self.assertEqual({k for k,v in keyed.items() if v=='NO'}, {('00005','R3'),('00005','R4')})

    def test_03_reviewer_reasons_preserved_without_invention(self):
        a,_,_,c=m.check()
        # The checker/export must preserve submitted reasons, including empty values.
        src=Path(m.__file__).read_text(encoding='utf-8')
        self.assertIn("'original_reviewer_reason':r['reviewer_reason']",src)
        self.assertTrue(all('reviewer_reason' in r for r in a))

    def test_04_gold_matches_provisional_only(self):
        self.assertEqual(sum(x[0]=='PLAUSIBLE_GOLD_MATCH' for x in m.AUDIT.values()),10)

    def test_05_review_concerns(self):
        self.assertEqual(sum(x[0]=='SOURCE_MEANING_CONCERN' for x in m.AUDIT.values()),2)

    def test_06_no_direct_matches(self):
        self.assertEqual(sum(x[0]=='SOURCE_SUPPORTED_NO_DIRECT_GOLD_PAIR' for x in m.AUDIT.values()),2)

    def test_07_no_result_write_check_only(self):
        p=m.RESULT/'review_vs_gold_provisional_audit_14.csv'
        before=p.read_bytes() if p.exists() else None
        proc=subprocess.run([sys.executable,str(Path(m.__file__)),'--check-only'],capture_output=True,text=True,encoding='utf-8',env={'PYTHONIOENCODING':'utf-8'})
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertEqual(before,p.read_bytes() if p.exists() else None)

    def test_08_no_score_code(self):
        src=Path(m.__file__).read_text(encoding='utf-8')
        self.assertNotIn('openai',src.lower())
        self.assertNotIn('import neo4j',src.lower())
        self.assertNotIn('f1_score(',src)

if __name__=='__main__': unittest.main(verbosity=2)
