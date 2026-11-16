import importlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import week4b_step09_stratified_pilot as p


def make_queue():
    q=[]
    for u in p.UNIVERSES:
        for s, members in enumerate([3,4,5,6,9,10]):
            for index in range(5):
                q.append({'universe':u,'candidate_group_id':f'P{s:02d}{index:03d}',
                          'members':str(members),'assertion_kind':'ENTITY_RELATION',
                          'sample_representative':'testing'})
    return q


class StratifiedPilotTests(unittest.TestCase):
    def test_buckets(self):
        self.assertEqual([p.stratum_for_size(n) for n in [3,4,5,8,9,33]],
                         ['3-4','3-4','5-8','5-8','9+','9+'])
    def test_buckets_below_min_fails(self):
        with self.assertRaises(ValueError):p.stratum_for_size(2)
    def test_twelve_unique(self):
        a=p.select_stratified(make_queue())
        self.assertEqual(len(a),12)
        self.assertEqual(len({(r['universe'],r['candidate_group_id']) for r in a}),12)
    def test_exact_strata(self):
        a=p.select_stratified(make_queue())
        from collections import Counter
        c=Counter((r['universe'],p.stratum_for_size(int(r['members']))) for r in a)
        self.assertEqual(sorted(c.values()),[2]*6)
    def test_replay(self):
        self.assertEqual(p.select_stratified(make_queue()),p.select_stratified(make_queue()))
    def test_queue_order_independence(self):
        q=make_queue()
        self.assertEqual(p.select_stratified(q),p.select_stratified(list(reversed(q))))
    def test_exclusion_fixed(self):
        q=make_queue()
        excluded={(q[0]['universe'],q[0]['candidate_group_id'])}
        a=p.select_stratified(q,excluded=excluded)
        self.assertTrue(all((r['universe'],r['candidate_group_id']) not in excluded for r in a))
    def test_too_few_fails(self):
        with self.assertRaisesRegex(ValueError,'Troppi pochi'):
            p.select_stratified([r for r in make_queue() if int(r['members'])==3][:1])
    def test_duplicate_fails(self):
        q=make_queue()
        with self.assertRaisesRegex(ValueError,'duplicato'):p.select_stratified(q+[q[0]])
    def test_config_ok_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);c=root/p.CONFIG;c.parent.mkdir()
            c.write_text(json.dumps({'protocol':'week4b-step09-stratified-pilot-v1','seed':20261112,
                    'per_stratum_per_universe':2,'max_new_groups_per_batch':4}),encoding='utf-8')
            self.assertEqual(p.read_config(root)['seed'],20261112)
            c.write_text(c.read_text().replace('20261112','20261113'),encoding='utf-8')
            with self.assertRaises(ValueError):p.read_config(root)
    def test_report_write(self):
        q=p.select_stratified(make_queue())
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            cp={}
            key=(q[0]['universe'],q[0]['candidate_group_id'])
            cp[key]={'answer':{'cluster_flag':'SPLIT_REQUIRED'}}
            n,r=p.report(root,q,cp,write=True)
            self.assertEqual(n,1)
            dest=root/p.OUTPUT
            self.assertTrue((dest/'stratified_selection.csv').is_file())
            self.assertEqual(json.loads((dest/'stratified_manifest.json').read_text())['remaining'],11)
    def test_report_dry_run(self):
        q=p.select_stratified(make_queue())
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            n,_=p.report(root,q,{},write=False)
            self.assertEqual(n,0)
            self.assertFalse((root/p.OUTPUT).exists())
    def test_existing_reads_validated_checkpoint(self):
        q=p.select_stratified(make_queue())
        key=(q[0]['universe'],q[0]['candidate_group_id'])
        cp={key:{'answer':{'cluster_flag':'SPLIT_REQUIRED'}}}
        with patch.object(p.step9,'group_payload',return_value={'items':[]}):
            with patch.object(p.step9,'read_checkpoint',return_value=cp[key]) as read:
                got=p.existing(Path('.'),q,{key:[]}, {},cp)
        self.assertEqual(len(got),12)
        self.assertIs(got[key],cp[key]);read.assert_called_once()


if __name__=='__main__':unittest.main(verbosity=2)
