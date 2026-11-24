import unittest
from week4b_v2_step4_repair_common import *
class T(unittest.TestCase):
 def test_version(self):self.assertEqual(PATCH_VERSION,'week4b-v2-step4-targeted-repair-v1-20261117')
 def test_members(self):self.assertEqual(parse_members('a || b|| c'),['a','b','c'])
 def test_snake(self):self.assertEqual(snake('Execute Via'),'execute_via')
 def test_unique(self):
  u={'x'};self.assertEqual(unique_name('x',u),'x_2')
 def test_cnum(self):self.assertEqual(cnum('C0254'),254);self.assertIsNone(cnum('T_x'))
if __name__=='__main__':unittest.main(verbosity=2)
