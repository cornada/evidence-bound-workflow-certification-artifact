#!/usr/bin/env python3

import unittest

import numpy as np

from score_frozen_models import ece, metrics, target_primary, wilson


class FrozenScoreTests(unittest.TestCase):
    def test_perfect_metrics(self):
        result = metrics(np.asarray([0.0, 1.0]), np.asarray([0.0, 1.0]))
        self.assertEqual(result["brier"], 0.0)
        self.assertEqual(result["ece_5_equal_width"], 0.0)

    def test_primary_target_excludes_uncertified(self):
        self.assertEqual(target_primary({"y_op": "RECOVERED_PASS"}), 1)
        self.assertEqual(target_primary({"y_op": "FATAL_FAIL"}), 0)
        self.assertIsNone(target_primary({"y_op": "UNCERTIFIED"}))

    def test_wilson_is_bounded(self):
        low, high = wilson(5, 10)
        self.assertGreaterEqual(low, 0.0)
        self.assertLessEqual(high, 1.0)
        self.assertLess(low, 0.5)
        self.assertGreater(high, 0.5)

    def test_ece_bin_boundary(self):
        value = ece(np.asarray([0.0, 1.0]), np.asarray([0.2, 0.8]))
        self.assertAlmostEqual(value, 0.2)


if __name__ == "__main__":
    unittest.main()
