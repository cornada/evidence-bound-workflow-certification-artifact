#!/usr/bin/env python3

import copy
import unittest

from verify_outcome import validate


H = "a" * 64


def valid_record():
    return {
        "episode_hash": H,
        "parent_session_hash": "b" * 64,
        "person": "Stratum-B",
        "split": "development",
        "disposition": "KEEP_ONE",
        "y_task": "PASS",
        "y_op": "RECOVERED_PASS",
        "y_claim": "SUPPORTED",
        "max_evidence_grade": "E3",
        "evidence_event_hashes": ["c" * 64],
        "recovery_linked": True,
        "adjudication_status": "PRIMARY",
    }


class OutcomeVerifierTests(unittest.TestCase):
    def test_valid_record(self):
        self.assertEqual(validate(valid_record()), [])

    def test_recovered_requires_link(self):
        record = valid_record()
        record["recovery_linked"] = False
        self.assertTrue(any("recovery_linked" in error for error in validate(record)))

    def test_certified_task_requires_evidence(self):
        record = valid_record()
        record["evidence_event_hashes"] = []
        self.assertTrue(any("y_task requires evidence" in error for error in validate(record)))

    def test_excluded_record_cannot_be_pass(self):
        record = valid_record()
        record["disposition"] = "EXCLUDE_DUPLICATE"
        self.assertTrue(any("excluded records" in error for error in validate(record)))

    def test_unknown_field_fails_closed(self):
        record = valid_record()
        record["confidence"] = 0.99
        self.assertTrue(any("unknown fields" in error for error in validate(record)))

    def test_invalid_enum_fails(self):
        record = valid_record()
        record["y_task"] = "LIKELY_PASS"
        self.assertTrue(any("invalid enum" in error for error in validate(record)))


if __name__ == "__main__":
    unittest.main()
