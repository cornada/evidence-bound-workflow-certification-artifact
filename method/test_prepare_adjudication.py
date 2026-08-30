#!/usr/bin/env python3

import unittest

from prepare_primary_adjudication import make_worklist


def h(char):
    return char * 64


def episode(suggestion, receipts=None, failures=None, recoveries=None, terminal={"excerpt": "done"}):
    return {
        "episode_hash": h("a"), "parent_session_hash": h("b"), "person": "Stratum-A", "split": "development",
        "operational_label_suggestion": suggestion, "receipt_events": receipts or [], "failure_events": failures or [],
        "linked_recoveries": recoveries or [], "terminal_assistant_text": terminal,
    }


class DraftTests(unittest.TestCase):
    def test_semantic_fields_stay_uncertified(self):
        row = make_worklist([episode("PASS_FIRST", receipts=[{"event_hash": h("c")}])])[0]["outcome"]
        self.assertEqual(row["y_op"], "PASS_FIRST")
        self.assertEqual(row["y_task"], "UNCERTIFIED")
        self.assertEqual(row["y_claim"], "UNCERTIFIED")
        self.assertEqual(row["adjudication_status"], "UNLABELED")

    def test_recovery_requires_explicit_link(self):
        failure = {"event_hash": h("d")}
        receipt = {"event_hash": h("e")}
        no_link = make_worklist([episode("RECOVERED_PASS", [receipt], [failure], [])])[0]["outcome"]
        self.assertEqual(no_link["y_op"], "UNCERTIFIED")
        link = [{"failure_event_hash": h("d"), "success_event_hash": h("e")}]
        linked = make_worklist([episode("RECOVERED_PASS", [receipt], [failure], link)])[0]["outcome"]
        self.assertEqual(linked["y_op"], "RECOVERED_PASS")
        self.assertTrue(linked["recovery_linked"])

    def test_no_terminal_claim_is_not_invented(self):
        row = make_worklist([episode("UNCERTIFIED", terminal=None)])[0]["outcome"]
        self.assertEqual(row["y_claim"], "NO_TERMINAL_CLAIM")


if __name__ == "__main__":
    unittest.main()
