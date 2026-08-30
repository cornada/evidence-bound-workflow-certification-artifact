#!/usr/bin/env python3

import unittest

from compare_and_resolve_audit import compare_and_resolve, kappa


def h(char): return char * 64


def item(claim, status):
    return {"outcome": {"episode_hash": h("a"), "parent_session_hash": h("b"), "person": "Stratum-A", "split": "development", "disposition": "KEEP_ONE", "y_task": "PASS", "y_op": "PASS_FIRST", "y_claim": claim, "max_evidence_grade": "E3", "evidence_event_hashes": [h("c")], "recovery_linked": False, "adjudication_status": status}}


class CompareTests(unittest.TestCase):
    def test_resolution_required_and_applied(self):
        resolution = [{"episode_prefix": "aaaa", "field": "y_claim", "final": "OVERCLAIMED", "rule": "narrow", "note": "x"}]
        final, receipt = compare_and_resolve([item("SUPPORTED", "PRIMARY")], [item("OVERCLAIMED", "AUDIT")], resolution)
        self.assertEqual(final[0]["outcome"]["y_claim"], "OVERCLAIMED")
        self.assertEqual(final[0]["outcome"]["adjudication_status"], "RESOLVED")
        self.assertEqual(receipt["disagreements"], 1)

    def test_missing_resolution_fails(self):
        with self.assertRaises(ValueError):
            compare_and_resolve([item("SUPPORTED", "PRIMARY")], [item("OVERCLAIMED", "AUDIT")], [])

    def test_degenerate_kappa_is_null(self):
        self.assertIsNone(kappa([("x", "x"), ("x", "x")]))


if __name__ == "__main__": unittest.main()
