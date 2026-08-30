#!/usr/bin/env python3

import unittest

from segment_packets import reconstruct


def h(char):
    return char * 64


class SegmentTests(unittest.TestCase):
    def test_nearest_human_branching_and_recovery(self):
        packet = {
            "parent_session_hash": h("a"),
            "person": "Stratum-A",
            "private_domain": "x",
            "split": "development",
            "audit_subset": False,
            "record_graph": [
                {"record_node_hash": h("1"), "parent_node_hash": None},
                {"record_node_hash": h("2"), "parent_node_hash": h("1")},
                {"record_node_hash": h("3"), "parent_node_hash": h("2")},
                {"record_node_hash": h("4"), "parent_node_hash": h("3")},
                {"record_node_hash": h("5"), "parent_node_hash": h("4")},
            ],
            "events": [
                {"index": 0, "kind": "human_request", "event_hash": h("b"), "record_node_hash": h("1"), "parent_node_hash": None, "text": {"excerpt": "fix", "full_text_sha256": h("c"), "full_chars": 3, "truncated": False}},
                {"index": 1, "kind": "tool_use", "event_hash": h("d"), "record_node_hash": h("2"), "parent_node_hash": h("1"), "production": True, "target_scope_hash": h("e")},
                {"index": 2, "kind": "tool_result", "event_hash": h("f"), "record_node_hash": h("3"), "parent_node_hash": h("2"), "failed": True, "receipt_class": None, "target_scope_hash": h("e"), "content": {"excerpt": "bad"}},
                {"index": 3, "kind": "tool_result", "event_hash": h("0"), "record_node_hash": h("4"), "parent_node_hash": h("3"), "failed": False, "receipt_class": "readback", "target_scope_hash": h("e"), "content": {"excerpt": "ok"}},
                {"index": 4, "kind": "human_request", "event_hash": h("9"), "record_node_hash": h("5"), "parent_node_hash": h("4"), "text": {"excerpt": "looks good", "full_text_sha256": h("8"), "full_chars": 10, "truncated": False}},
            ],
        }
        episodes = reconstruct(packet)
        self.assertEqual(len(episodes), 1)
        self.assertEqual(episodes[0]["operational_label_suggestion"], "RECOVERED_PASS")
        self.assertEqual(len(episodes[0]["linked_recoveries"]), 1)
        self.assertEqual(len(episodes[0]["later_human_context"]), 1)
        self.assertTrue(episodes[0]["later_human_context"][0]["branch_continuation"])


if __name__ == "__main__":
    unittest.main()
