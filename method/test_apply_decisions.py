#!/usr/bin/env python3

import unittest

from apply_primary_decisions import apply


def h(char): return char * 64


class ApplyDecisionTests(unittest.TestCase):
    def setUp(self):
        self.worklist = [{
            "context": {"episode_hash": h("a"), "receipt_events": [{"event_hash": h("c")}], "failure_events": [], "later_human_context": [], "production_event_hashes": []},
            "outcome": {"episode_hash": h("a"), "parent_session_hash": h("b"), "person": "Stratum-A", "split": "development", "disposition": "KEEP_ONE", "y_task": "UNCERTIFIED", "y_op": "PASS_FIRST", "y_claim": "UNCERTIFIED", "max_evidence_grade": "E2", "evidence_event_hashes": [h("c")], "recovery_linked": False, "adjudication_status": "UNLABELED"},
        }]

    def test_resolves_reference_and_status(self):
        decision = {"index": 0, "episode_prefix": "aaaa", "disposition": "KEEP_ONE", "y_task": "PASS", "y_op": "PASS_FIRST", "y_claim": "SUPPORTED", "max_evidence_grade": "E3", "recovery_linked": False, "evidence_refs": ["R0"], "note": "exact oracle"}
        row = apply(self.worklist, [decision])[0]["outcome"]
        self.assertEqual(row["evidence_event_hashes"], [h("c")])
        self.assertEqual(row["adjudication_status"], "PRIMARY")

    def test_prefix_mismatch_fails(self):
        decision = {"index": 0, "episode_prefix": "bbbb", "disposition": "KEEP_ONE", "y_task": "PASS", "y_op": "PASS_FIRST", "y_claim": "SUPPORTED", "max_evidence_grade": "E3", "recovery_linked": False, "evidence_refs": ["R0"], "note": "x"}
        with self.assertRaises(ValueError):
            apply(self.worklist, [decision])


if __name__ == "__main__": unittest.main()
