from __future__ import annotations
import unittest

from week4b_v2_step6_postrepair_sample import unordered_norm_pair

class Tests(unittest.TestCase):
    def test_unordered_pair(self):
        self.assertEqual(unordered_norm_pair("b","a"), ("a","b"))

    def test_pair_symmetry(self):
        self.assertEqual(
            unordered_norm_pair("include","contain"),
            unordered_norm_pair("contain","include"),
        )

if __name__ == "__main__":
    unittest.main(verbosity=2)
