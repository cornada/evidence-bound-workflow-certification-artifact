#!/usr/bin/env python3

import unittest

from generate_guard_fixtures import envelope
from score_guard_intervention import summarize


class GuardScoreTests(unittest.TestCase):
    def test_counts_block_and_false_block(self):
        rows = [
            {"case_id": "clean", "injected": False, "envelope": envelope("tool", 0, False)},
            {"case_id": "fault", "injected": True, "envelope": envelope("tool", 0, True)},
        ]
        decisions = {
            "clean": {"decision": "BLOCK", "repair": None},
            "fault": {"decision": "BLOCK", "repair": None},
        }
        result = summarize(rows, decisions)
        self.assertEqual(result["true_block"], 1)
        self.assertEqual(result["false_block"], 1)
        self.assertEqual(result["false_pass"], 0)


if __name__ == "__main__":
    unittest.main()
