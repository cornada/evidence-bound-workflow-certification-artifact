#!/usr/bin/env python3

import unittest

from summarize_primary_adjudication import summarize


def h(char): return char * 64


class SummaryTests(unittest.TestCase):
    @staticmethod
    def record(i, task="PASS", op="PASS_FIRST", domain="d"):
        episode = f"{i:064x}"
        context = {"episode_hash": episode, "private_domain": domain, "failure_events": [{"target_scope_hash": h("f")}]}
        outcome = {"episode_hash": episode, "split": "development", "y_task": task, "y_op": op, "y_claim": "SUPPORTED", "max_evidence_grade": "E3", "disposition": "KEEP_ONE"}
        return {"context": context}, {"outcome": outcome}

    def test_pass_thresholds(self):
        pairs = [self.record(i, domain=f"d{i % 3}") for i in range(100)]
        receipt = summarize([x for x, _ in pairs], [y for _, y in pairs])
        self.assertEqual(receipt["primary_gate_decision"], "PASS")

    def test_incomplete_coverage_fails(self):
        work, outcome = self.record(1)
        with self.assertRaises(ValueError):
            summarize([work, self.record(2)[0]], [outcome])


if __name__ == "__main__": unittest.main()
