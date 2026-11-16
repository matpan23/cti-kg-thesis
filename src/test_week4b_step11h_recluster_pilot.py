"""Test offline, nessuna risorsa Azure, script Python solo in src/."""
from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

import numpy as np
import week4b_step11h_recluster_pilot as step


class Step11HTests(unittest.TestCase):
    def test_config_valid(self):
        config = step.load_config(Path(__file__).resolve().parent.parent / step.CONFIG)
        self.assertEqual(config['pilot_size'], 800)
        self.assertEqual(len(config['variants']), 2)

    def test_config_duplicate_names_rejected(self):
        import yaml
        conf = step.load_config(Path(__file__).resolve().parent.parent / step.CONFIG)
        conf['variants'][1]['name'] = conf['variants'][0]['name']
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'config.yaml'
            path.write_text(yaml.safe_dump(conf), encoding='utf-8')
            with self.assertRaises(ValueError):
                step.load_config(path)

    def test_post_split_preserves_noise(self):
        x = np.array([[1,0],[.99,.01],[-1,0]],dtype=float)
        ids = ['A','A','']
        result = step.post_split(ids,x,0.6)
        self.assertEqual(result[-1], '')
        self.assertEqual(result[0],result[1])

    def test_post_split_breaks_opposites(self):
        x = np.array([[1,0],[-1,0],[1,0]],dtype=float)
        res = step.post_split(['A','A','A'],x,0.7)
        self.assertEqual(res[0],res[2]); self.assertNotEqual(res[0],res[1])

    def test_post_split_never_joins_origin_groups(self):
        x = np.array([[1,0],[1,0]], dtype=float)
        res = step.post_split(['A','B'],x,0.6)
        self.assertNotEqual(res[0],res[1])

    def test_post_split_singleton(self):
        x = np.array([[1,0]], dtype=float)
        self.assertEqual(step.post_split(['A'],x,0.7),['A_S001'])

    def test_build_assignments_shapes(self):
        d = [{'embedding_request_id':'E1','embedding_text':'uses'}]
        a = step.build_assignments('entity_relations','baseline',d,np.array([0]),['G1'],['G1'])
        self.assertEqual(a[0]['is_noise'],'NO')
        self.assertEqual(a[0]['embedding_request_id'],'E1')
        with self.assertRaises(ValueError):
            step.build_assignments('entity_relations','base',d,np.array([]),[],[])

    def test_evaluate_sentinels(self):
        a = [
            {'embedding_request_id':'rep','candidate_group_id':'G1'},
            {'embedding_request_id':'d','candidate_group_id':'G1'},
            {'embedding_request_id':'e','candidate_group_id':'G2'},
            {'embedding_request_id':'n','candidate_group_id':''},
        ]
        j = [
            {'universe':'entity_relations','candidate_group_id':'P01','embedding_request_id':'rep', 'embedding_text':'owns','group_representative':'owns','judgement':'EQUIVALENT'},
            {'universe':'entity_relations','candidate_group_id':'P01','embedding_request_id':'d', 'embedding_text':'heads','group_representative':'owns','judgement':'DIFFERENT'},
            {'universe':'entity_relations','candidate_group_id':'P01','embedding_request_id':'e', 'embedding_text':'possesses','group_representative':'owns','judgement':'EQUIVALENT'},
        ]
        stats, detail = step.evaluate('entity_relations','test',a,{('entity_relations','P01'):'rep'},j)
        self.assertEqual(stats['sentinel_different_cogrouped'],1)
        self.assertEqual(stats['sentinel_equivalent_nonidentical_total'],1)
        self.assertEqual(stats['sentinel_equivalent_nonidentical_cogrouped'],0)
        self.assertEqual(stats['candidate_groups'],2)
        self.assertEqual(stats['noise'],1)
        self.assertEqual(len(detail),2)

    def test_evaluate_different_universe_not_mixed(self):
        a = [{'embedding_request_id':'e','candidate_group_id':'P01'}]
        jud = [{'universe':'event_arguments','candidate_group_id':'P01','embedding_request_id':'e','embedding_text':'x','group_representative':'y','judgement':'DIFFERENT'}]
        stats, detail = step.evaluate('entity_relations','cfg',a,{},jud)
        self.assertEqual(stats['sentinel_different_total'],0)
        self.assertEqual(detail,[])

    def test_existing_dir_without_manifest_fails(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                step.check_existing(Path(d),{}, {})

    def test_no_gold_assumed(self):
        self.assertNotIn('precision',step.COMP_FIELDS)
        self.assertNotIn('f1',step.COMP_FIELDS)

    def test_reviewer_csv_consistent(self):
        # Controlled toy input verifies self-match logic, independent of user data.
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name in (step.REVIEW, step.JUDGEMENTS):
                (root/name).parent.mkdir(parents=True,exist_ok=True)
            with (root/step.REVIEW).open('w',encoding='utf-8',newline='') as f:
                w=csv.DictWriter(f,fieldnames=['universe','candidate_group_id','embedding_request_id','embedding_text','group_representative'])
                w.writeheader()
                w.writerow({'universe':'entity_relations','candidate_group_id':'P1','embedding_request_id':'E1','embedding_text':'x','group_representative':'x'})
            with (root/step.JUDGEMENTS).open('w',encoding='utf-8',newline='') as f:
                w=csv.DictWriter(f,fieldnames=['universe','candidate_group_id','embedding_request_id','embedding_text','group_representative','judgement','provenance_certified','evaluation_scope'])
                w.writeheader()
                w.writerow({'universe':'entity_relations','candidate_group_id':'P1','embedding_request_id':'E1','embedding_text':'x','group_representative':'x','judgement':'EQUIVALENT','provenance_certified':'NO','evaluation_scope':'PREDICATE_ONLY'})
            with self.assertRaises(ValueError):
                step.validate_judgements(root)  # 538/261 expected, rejects incomplete files


if __name__=='__main__':
    unittest.main(verbosity=2)
