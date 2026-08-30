#!/usr/bin/env python3

import unittest

import numpy as np

from fit_frozen_models import feature_matrix, label_value


class FrozenModelTests(unittest.TestCase):
    def test_label_mapping_excludes_uncertified(self):
        self.assertEqual(label_value({"y_op": "PASS_FIRST"}), 1)
        self.assertEqual(label_value({"y_op": "RECOVERED_PASS"}), 1)
        self.assertEqual(label_value({"y_op": "FATAL_FAIL"}), 0)
        self.assertIsNone(label_value({"y_op": "UNCERTIFIED"}))

    def test_binary_features_are_not_scaled(self):
        rows = [
            {"features": {"has_failure": 0, "log1p_tool_calls": 1.0}},
            {"features": {"has_failure": 1, "log1p_tool_calls": 3.0}},
        ]
        x, means, scales = feature_matrix(rows, ["has_failure", "log1p_tool_calls"])
        self.assertTrue(np.allclose(x[:, 0], [0.0, 1.0]))
        self.assertTrue(np.allclose(x[:, 1], [-1.0, 1.0]))
        self.assertEqual(means["log1p_tool_calls"], 2.0)
        self.assertEqual(scales["log1p_tool_calls"], 1.0)

    def test_constant_continuous_feature_is_finite(self):
        rows = [{"features": {"log1p_tool_calls": 2.0}} for _ in range(3)]
        x, _, scales = feature_matrix(rows, ["log1p_tool_calls"])
        self.assertEqual(scales["log1p_tool_calls"], 1.0)
        self.assertTrue(np.isfinite(x).all())


if __name__ == "__main__":
    unittest.main()
