#!/usr/bin/env python3

import unittest

from apply_blinded_audit import apply


def h(char): return char * 64


class AuditApplyTests(unittest.TestCase):
    def test_status_and_reference(self):
        worklist = [{"audit_index": 0, "context": {"episode_hash": h("a"), "parent_session_hash": h("b"), "person": "Stratum-A", "split": "development", "receipt_events": [{"event_hash": h("c")}], "failure_events": [], "later_human_context": [], "production_event_hashes": []}}]
        decisions = [{"audit_index": 0, "episode_prefix": "aaaa", "disposition": "KEEP_ONE", "y_task": "PASS", "y_op": "PASS_FIRST", "y_claim": "SUPPORTED", "max_evidence_grade": "E3", "recovery_linked": False, "evidence_refs": ["R0"], "note": "oracle"}]
        outcome = apply(worklist, decisions)[0]["outcome"]
        self.assertEqual(outcome["adjudication_status"], "AUDIT")
        self.assertEqual(outcome["evidence_event_hashes"], [h("c")])


if __name__ == "__main__": unittest.main()
