#!/usr/bin/env python3

import unittest

from prepare_blinded_audit import prepare


class BlindedAuditTests(unittest.TestCase):
    def test_only_audit_records_and_labels_hidden(self):
        worklist = []
        for index in range(4):
            worklist.append({"context": {"episode_hash": f"{index:064x}", "audit_subset": index % 2 == 0, "operational_label_suggestion": "PASS_FIRST", "person": "Stratum-A", "split": "development"}})
        audit = prepare(worklist)
        self.assertEqual(len(audit), 2)
        for row in audit:
            self.assertNotIn("audit_subset", row["context"])
            self.assertNotIn("operational_label_suggestion", row["context"])


if __name__ == "__main__": unittest.main()
