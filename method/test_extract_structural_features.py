#!/usr/bin/env python3

import copy
import unittest

from extract_structural_features import episode_rows, primary


def h(char):
    return char * 64


def packet():
    return {
        "parent_session_hash": h("a"),
        "split": "development",
        "audit_subset": False,
        "person": "must-not-be-read",
        "private_domain": "must-not-be-read",
        "record_graph": [
            {"record_node_hash": h("1"), "parent_node_hash": None},
            {"record_node_hash": h("2"), "parent_node_hash": h("1")},
            {"record_node_hash": h("3"), "parent_node_hash": h("2")},
            {"record_node_hash": h("4"), "parent_node_hash": h("3")},
        ],
        "events": [
            {"index": 0, "kind": "human_request", "event_hash": h("b"), "record_node_hash": h("1"), "parent_node_hash": None, "text": "SECRET-A"},
            {"index": 1, "kind": "tool_use", "event_hash": h("c"), "record_node_hash": h("2"), "parent_node_hash": h("1"), "production": True, "target_scope_hash": h("e"), "input": "SECRET-B"},
            {"index": 2, "kind": "tool_result", "event_hash": h("d"), "record_node_hash": h("3"), "parent_node_hash": h("2"), "failed": True, "receipt_class": None, "target_scope_hash": h("e"), "content": "SECRET-C"},
            {"index": 3, "kind": "tool_result", "event_hash": h("f"), "record_node_hash": h("4"), "parent_node_hash": h("3"), "failed": False, "receipt_class": "test", "target_scope_hash": h("e"), "content": "SECRET-D"},
        ],
    }


class StructuralFeatureTests(unittest.TestCase):
    def test_content_changes_do_not_change_features(self):
        left = packet()
        right = copy.deepcopy(left)
        right["person"] = "different"
        right["private_domain"] = "different"
        right["events"][0]["text"] = "CHANGED"
        right["events"][1]["input"] = "CHANGED"
        right["events"][2]["content"] = "CHANGED"
        self.assertEqual(episode_rows(left), episode_rows(right))

    def test_recovery_and_admission(self):
        row = episode_rows(packet())[0]
        self.assertTrue(row["m2_admitted"])
        self.assertEqual(row["n_linked_recoveries"], 1)
        self.assertEqual(row["n_failures"], 1)
        self.assertEqual(row["strongest_receipt_rank"], 5)

    def test_no_scoped_evidence_abstains(self):
        item = packet()
        item["events"][2]["target_scope_hash"] = None
        item["events"][3]["target_scope_hash"] = None
        self.assertFalse(episode_rows(item)[0]["m2_admitted"])

    def test_primary_prefers_stronger_receipt(self):
        weak = episode_rows(packet())[0]
        strong = copy.deepcopy(weak)
        weak["strongest_receipt_rank"] = 2
        weak["episode_hash"] = h("7")
        strong["episode_hash"] = h("8")
        self.assertEqual(primary([weak, strong])[0]["episode_hash"], h("8"))


if __name__ == "__main__":
    unittest.main()
