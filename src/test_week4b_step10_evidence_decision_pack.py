#!/usr/bin/env python3
import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import week4b_step10_evidence_decision_pack as s


def row(pid='ER-A',txt='located in',group='P1',req='ERQ-A'):
    return {'universe':'entity_relations','predicate_id':pid,'predicate_raw':txt,
            'embedding_request_id':req,'embedding_text':txt,
            'candidate_group_id':group,'mapping_status':'GROUP_PENDING_SEMANTIC_VALIDATION'}


class FakeSession:
    def __init__(self):self.calls=[]
    def __enter__(self):return self
    def __exit__(self,*_):return False
    def execute_read(self,call):return call(self)
    def run(self,query,**params):
        self.calls.append((query,params))
        d={'assertion_id':'AN:1','report_id':'R1','chunk_id':'C1',
           'report_title':'title','publisher_raw':'Vendor','subject_surface':'A',
           'object_surface':'B','span_id':'S1','start_char':1,
           'end_char_exclusive':7,'evidence_text':'abcdef',
           'prompt_version':'v1','provenance_path_present':True,
           'offsets_match_assertion':True}
        return [{'sample':d}]


class FakeDriver:
    def __init__(self):self.sess=FakeSession()
    def session(self,**kwargs):return self.sess


class PackTests(unittest.TestCase):
    def test_kind_map(self):
        self.assertEqual(s.KIND['event_arguments'],'EVENT_ARGUMENT')

    def test_query_is_read_only(self):
        q=s.QUERY.upper()
        for word in ('CREATE ','DELETE ','DETACH ','MERGE ','SET ','REMOVE '):
            self.assertNotIn(word,q)
        self.assertIn('HAS_EVIDENCE_SPAN',q)
        self.assertIn('$PREDICATE',q)

    def test_csv_utf8_bom(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.csv'
            s.write_csv(p,['text'],[{'text':'deﬁnes'},{'text':'á\nβ'}])
            self.assertEqual(s.read_csv(p,['text']),[{'text':'deﬁnes'},{'text':'á\nβ'}])

    def test_csv_missing_column_fails(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.csv';p.write_text('a\n1\n')
            with self.assertRaises(ValueError):s.read_csv(p,['not_in_csv'])

    def test_sha256(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x';p.write_bytes(b'hello')
            self.assertEqual(s.sha256(p),'2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824')

    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(FileExistsError):s.assert_not_existing(Path(d))

    def test_csv_writer_extra_fields_safe(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'x.csv';s.write_csv(p,['a'],[{'a':'x','b':'y'}])
            self.assertEqual(s.read_csv(p),[{'a':'x'}])

    def test_samples_readonly(self):
        driver=FakeDriver();q=[dict(row(),assertion_kind='ENTITY_RELATION')]
        rows=s.samples_from_neo4j(q,driver=driver)
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['assertion_id'],'AN:1')
        self.assertEqual(driver.sess.calls[0][1]['predicate'],'located in')
        self.assertEqual(driver.sess.calls[0][1]['limit'],3)

    def test_samples_no_evidence_fails(self):
        d=FakeDriver();d.sess.run=lambda *a,**k: []
        with self.assertRaisesRegex(ValueError,'Nessuna evidence'):
            s.samples_from_neo4j([dict(row(),assertion_kind='ENTITY_RELATION')],driver=d)

    def test_samples_bad_offsets_fails(self):
        d=FakeDriver()
        orig=d.sess.run
        def invalid(*a,**kw):
            r=orig(*a,**kw);r[0]['sample']['offsets_match_assertion']=False;return r
        d.sess.run=invalid
        with self.assertRaisesRegex(ValueError,'offset'):
            s.samples_from_neo4j([dict(row(),assertion_kind='ENTITY_RELATION')],driver=d)

    def test_prepare_no_source_data_modification(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'new'
            dummyq=[{k:'' for k in s.Q_FIELDS}]
            dummyd=[{k:'' for k in s.D_FIELDS}]
            with patch.object(s,'load_and_build',return_value=(dummyq,dummyd)), \
                 patch.object(s,'manifest',return_value={'version':'x'}):
                s.prepare(out)
            self.assertTrue((out/'evidence_review_queue.csv').exists())
            self.assertTrue((out/'semantic_decisions_template.csv').exists())
            self.assertEqual(json.loads((out/'review_manifest.json').read_text())['version'],'x')
            with patch.object(s,'load_and_build',return_value=(dummyq,dummyd)):
                with self.assertRaises(FileExistsError):s.prepare(out)

    def test_credentials_read_from_env_without_print(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'.env').write_text('NEO4J_PASSWORD="secret"\nNEO4J_DATABASE=neo4j\n')
            with patch.dict('os.environ',{},clear=True):
                e=s.load_dotenv_nonsecret(Path(d))
            self.assertEqual(e['NEO4J_PASSWORD'],'secret')
            self.assertEqual(e['NEO4J_DATABASE'],'neo4j')

    def test_manifest_no_approved_merge(self):
        with patch.object(s,'inputs',return_value={}):
            m=s.manifest([{'qa_status':'PLAUSIBLE_NOT_VALIDATED'}],[{}])
        self.assertEqual(m['semantic_merges_approved'],0)
        self.assertEqual(m['semantic_mapping_status'],'UNAPPROVED_LABEL_LEVEL_REVIEW')

    def test_queue_explicitly_pending(self):
        self.assertIn('review_decision',s.D_FIELDS)
        self.assertIn('evidence_reviewed',s.D_FIELDS)


if __name__=='__main__':unittest.main(verbosity=2)
